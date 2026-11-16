"""Read NOAA GHCNh station files, build a gap-filled hourly series and bin it.

Processing rules (documented in docs/methods.md):
1. Keep temperature / dew point / station pressure only when the quality code
   is one of ACCEPT_QC; everything else (suspect, erroneous, any failed
   GHCNh QC letter) is dropped.
2. Snap each report to the nearest whole hour; when several reports share an
   hour keep the one closest to the hour.
3. Fill runs of up to MAX_INTERP_RUN missing hours by linear interpolation
   in time (3-hourly synoptic stations need runs of 2).
4. Fill longer gaps with the mean of the same UTC hour on the surrounding
   +/-7 days ("climatological fill"); every hour carries a flag
   0 = observed, 1 = interpolated, 2 = climatological fill.
5. Dew point is clipped to the dry bulb; missing station pressure falls back
   to the standard atmosphere at the station elevation.
Quarters are UTC calendar quarters.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from .psychro import pressure_from_elevation, wet_bulb

ACCEPT_QC = {"", "0", "1", "4", "5", "9", "A", "U", "P", "I", "M", "R"}
MAX_INTERP_RUN = 5
CLIM_WINDOW_DAYS = 7

_COLS = [
    "DATE", "ELEVATION",
    "temperature", "temperature_Quality_Code",
    "dew_point_temperature", "dew_point_temperature_Quality_Code",
    "station_level_pressure", "station_level_pressure_Quality_Code",
    "wet_bulb_temperature",
]


def read_ghcnh(path: str | Path) -> tuple[pd.DataFrame, dict]:
    """Parse one GHCNh .psv file. Returns (records, qc_counts)."""
    df = pd.read_csv(path, sep="|", usecols=_COLS, dtype=str, keep_default_na=False)
    out = pd.DataFrame({"time": pd.to_datetime(df["DATE"])})
    stats = {"records": int(len(df))}
    for col, name in (("temperature", "t"), ("dew_point_temperature", "td"),
                      ("station_level_pressure", "p")):
        val = pd.to_numeric(df[col], errors="coerce")
        qc = df[f"{col}_Quality_Code"].str.strip()
        ok = qc.isin(ACCEPT_QC) & val.notna()
        stats[f"{name}_rejected_qc"] = int((val.notna() & ~qc.isin(ACCEPT_QC)).sum())
        out[name] = val.where(ok)
    out["wb_noaa"] = pd.to_numeric(df["wet_bulb_temperature"], errors="coerce")
    elev = pd.to_numeric(df["ELEVATION"], errors="coerce")
    stats["elevation_m"] = float(elev.dropna().iloc[0]) if elev.notna().any() else 0.0
    return out, stats


def _snap(df: pd.DataFrame, cols: list[str]) -> pd.DataFrame:
    sub = df.dropna(subset=cols).copy()
    sub["hour"] = sub["time"].dt.round("h")
    sub["off"] = (sub["time"] - sub["hour"]).abs()
    sub = sub.sort_values(["hour", "off"]).drop_duplicates("hour", keep="first")
    return sub.set_index("hour")[cols]


def _nan_runs(mask: np.ndarray) -> list[tuple[int, int]]:
    """(start, length) of consecutive True runs."""
    runs, i, n = [], 0, len(mask)
    while i < n:
        if mask[i]:
            j = i
            while j < n and mask[j]:
                j += 1
            runs.append((i, j - i))
            i = j
        else:
            i += 1
    return runs


def fill_series(values: np.ndarray, max_run: int = MAX_INTERP_RUN,
                window_days: int = CLIM_WINDOW_DAYS) -> tuple[np.ndarray, np.ndarray]:
    """Gap-fill an hourly array. Returns (filled, flag)."""
    v = np.asarray(values, dtype=float).copy()
    flag = np.where(np.isnan(v), -1, 0)
    n = len(v)
    for start, length in _nan_runs(np.isnan(v)):
        end = start + length  # first index after the run
        if length <= max_run and start > 0 and end < n:
            a, b = v[start - 1], v[end]
            frac = np.arange(1, length + 1) / (length + 1)
            v[start:end] = a + (b - a) * frac
            flag[start:end] = 1
    missing = np.where(np.isnan(v))[0]
    if len(missing):
        base = v.copy()
        for idx in missing:
            neigh = [idx + 24 * k for k in range(-window_days, window_days + 1) if k != 0]
            neigh = [j for j in neigh if 0 <= j < n and not np.isnan(base[j])]
            if neigh:
                v[idx] = float(np.mean(base[neigh]))
            else:
                same_hour = base[idx % 24::24]
                same_hour = same_hour[~np.isnan(same_hour)]
                v[idx] = float(np.mean(same_hour)) if len(same_hour) else float(np.nanmean(base))
            flag[idx] = 2
    return v, flag


def hourly_series(records: pd.DataFrame, year: int, elevation_m: float) -> pd.DataFrame:
    """Gap-filled hourly dry bulb, dew point, pressure and wet bulb for one year."""
    idx = pd.date_range(f"{year}-01-01", f"{year + 1}-01-01", freq="h", inclusive="left")
    td_obs = _snap(records, ["t", "td"]).reindex(idx)
    p_obs = _snap(records, ["p"]).reindex(idx)
    wb_obs = _snap(records, ["wb_noaa"]).reindex(idx)
    t, flag_t = fill_series(td_obs["t"].to_numpy())
    td, flag_d = fill_series(td_obs["td"].to_numpy())
    td = np.minimum(td, t)
    p = p_obs["p"].interpolate(method="time", limit_direction="both").to_numpy()
    if np.isnan(p).all():
        p = np.full(len(idx), float(pressure_from_elevation(elevation_m)))
    p = np.where(np.isnan(p), float(pressure_from_elevation(elevation_m)), p)
    out = pd.DataFrame({"tdb": t, "tdp": td, "p_hpa": p,
                        "flag": np.maximum(flag_t, flag_d)}, index=idx)
    out["twb"] = wet_bulb(out["tdb"].to_numpy(), out["tdp"].to_numpy(), out["p_hpa"].to_numpy())
    out["wb_noaa"] = wb_obs["wb_noaa"].to_numpy()
    out["quarter"] = out.index.quarter
    return out


def coverage(hourly: pd.DataFrame) -> dict:
    f = hourly["flag"].to_numpy()
    return {"hours": int(len(f)), "observed": int((f == 0).sum()),
            "interpolated": int((f == 1).sum()), "climatological_fill": int((f == 2).sum()),
            "observed_share": float((f == 0).mean())}


def wetbulb_check(hourly: pd.DataFrame) -> dict:
    """Compare our wet bulb with NOAA's derived wet bulb at observed hours."""
    m = (hourly["flag"] == 0) & hourly["wb_noaa"].notna()
    if not m.any():
        return {"n": 0}
    d = (hourly.loc[m, "twb"] - hourly.loc[m, "wb_noaa"]).to_numpy()
    return {"n": int(m.sum()), "mean_abs_diff_k": float(np.mean(np.abs(d))),
            "p99_abs_diff_k": float(np.percentile(np.abs(d), 99)),
            "max_abs_diff_k": float(np.max(np.abs(d))), "bias_k": float(np.mean(d))}


def bin_hours(hourly: pd.DataFrame, step: float = 0.5) -> pd.DataFrame:
    """Hours per (quarter, dry-bulb bin, wet-bulb bin); bins are centred on multiples of step."""
    b = pd.DataFrame({
        "quarter": hourly["quarter"].to_numpy(),
        "tdb": np.round(hourly["tdb"].to_numpy() / step) * step,
        "twb": np.round(hourly["twb"].to_numpy() / step) * step,
    })
    g = b.groupby(["quarter", "tdb", "twb"]).size().rename("hours").reset_index()
    return g


def design_conditions(hourly: pd.DataFrame) -> dict:
    """Simple annual statistics: means and the 0.4 % exceedance values."""
    return {
        "tdb_mean_c": float(hourly["tdb"].mean()),
        "twb_mean_c": float(hourly["twb"].mean()),
        "tdb_p99_6_c": float(np.percentile(hourly["tdb"], 99.6)),
        "twb_p99_6_c": float(np.percentile(hourly["twb"], 99.6)),
        "twb_max_c": float(hourly["twb"].max()),
    }
