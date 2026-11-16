"""Validate the facility energy model against Google's published per-campus PUE.

Fixed design (written down before the hold-out sets were scored):
* points: campus x calendar quarter, 2024Q1-2025Q4, quarterly PUE from
  data/derived/google_pue_quarterly.csv (figures only, two decimals)
* weather: NOAA GHCNh station nearest each campus (config/stations.json),
  binned per UTC quarter (data/derived/bins)
* model: energy.Design archetype (air-cooled, no separate UPS/transformer
  terms) with three fitted parameters - approach_offset_k and
  chiller_carnot_eff by grid search, prop_overhead_frac in closed form
  (mean residual) - everything else at the stated defaults
* calibration set: 'calibration' campuses x 2024 quarters
* temporal hold-out: same campuses x 2025 quarters
* spatial hold-out: 'holdout' campuses x all eight quarters
* objective: root-mean-square error on the calibration set
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from dcpm import energy  # noqa: E402
from dcpm.google_pue import load_quarterly  # noqa: E402
from dcpm.jsonio import dump_json, load_json  # noqa: E402

OFFSETS = np.round(np.arange(-12.0, 6.0001, 0.25), 4)
ETAS = np.round(np.arange(0.30, 0.8001, 0.025), 4)
APRIORI = {"approach_offset_k": 0.0, "chiller_carnot_eff": 0.55, "prop_overhead_frac": 0.03}


def load_points(cfg: dict, actual: dict) -> pd.DataFrame:
    rows = []
    for c in cfg["google_campuses"]:
        names = [c["campus"]] + c.get("aliases", [])
        for year in (2024, 2025):
            bins = pd.read_csv(ROOT / "data" / "derived" / "bins" / f"{c['ghcnh_id']}_{year}.csv")
            for q in (1, 2, 3, 4):
                val = next((actual[(n, year, q)] for n in names if (n, year, q) in actual), None)
                if val is None:
                    continue
                if c["set"] == "calibration":
                    split = "calibration" if year == 2024 else "temporal_holdout"
                else:
                    split = "spatial_holdout"
                rows.append({"campus": c["campus"], "year": year, "quarter": q, "actual": val,
                             "split": split, "bins": bins[bins["quarter"] == q][["tdb", "twb", "hours"]]})
    return pd.DataFrame(rows)


def model_pue(points: pd.DataFrame, offset: float, eta: float, c0: float) -> np.ndarray:
    """Vectorised quarterly PUE for every point (archetype with overhead c0)."""
    lens = [len(b) for b in points["bins"]]
    allb = pd.concat(list(points["bins"]), ignore_index=True)
    idx = np.repeat(np.arange(len(points)), lens)
    design = energy.Design(it_design_kw=1.0, prop_overhead_frac=c0)
    cool = energy.Cooling(approach_offset_k=offset, chiller_carnot_eff=eta)
    comp = energy.facility_power(design, cool, allb["tdb"].to_numpy(), allb["twb"].to_numpy(), 1.0)
    h = allb["hours"].to_numpy(dtype=float)
    tot = np.bincount(idx, weights=np.broadcast_to(comp["total"], h.shape) * h)
    hrs = np.bincount(idx, weights=h)
    return tot / hrs


def metrics(err: np.ndarray, frame: pd.DataFrame) -> dict:
    if len(err) == 0:
        return {"n": 0}
    k = int(np.argmax(np.abs(err)))
    return {"n": int(len(err)), "mae": float(np.mean(np.abs(err))),
            "rmse": float(np.sqrt(np.mean(err ** 2))), "bias": float(np.mean(err)),
            "max_abs": float(np.abs(err[k])),
            "max_abs_point": f"{frame.iloc[k]['campus']} {frame.iloc[k]['year']}Q{frame.iloc[k]['quarter']}",
            "share_within_0_01": float(np.mean(np.abs(err) <= 0.01 + 1e-9)),
            "share_within_0_02": float(np.mean(np.abs(err) <= 0.02 + 1e-9))}


def main() -> int:
    cfg = load_json(ROOT / "config" / "stations.json")
    actual = load_quarterly(ROOT / "data" / "derived" / "google_pue_quarterly.csv")
    pts = load_points(cfg, actual)
    cal = pts["split"] == "calibration"
    a_cal = pts.loc[cal, "actual"].to_numpy()

    # grid search; prop_overhead_frac is the mean residual (closed form for RMSE)
    best = None
    surface = []
    for off in OFFSETS:
        for eta in ETAS:
            base = model_pue(pts[cal], off, eta, 0.0)
            c0 = float(np.mean(a_cal - base))
            rmse = float(np.sqrt(np.mean((a_cal - base - c0) ** 2)))
            surface.append((off, eta, rmse))
            if best is None or rmse < best["rmse"] - 1e-12:
                best = {"approach_offset_k": float(off), "chiller_carnot_eff": float(eta),
                        "prop_overhead_frac": c0, "rmse": rmse}
    surf = np.array(surface)
    near = surf[surf[:, 2] <= best["rmse"] * 1.05]
    calib = {k: best[k] for k in ("approach_offset_k", "chiller_carnot_eff", "prop_overhead_frac")}
    on_bound = {"approach_offset_k": bool(calib["approach_offset_k"] in (OFFSETS[0], OFFSETS[-1])),
                "chiller_carnot_eff": bool(calib["chiller_carnot_eff"] in (ETAS[0], ETAS[-1]))}

    pts["model"] = model_pue(pts, calib["approach_offset_k"], calib["chiller_carnot_eff"],
                             calib["prop_overhead_frac"])
    pts["apriori"] = model_pue(pts, APRIORI["approach_offset_k"], APRIORI["chiller_carnot_eff"],
                               APRIORI["prop_overhead_frac"])
    pts["err"] = pts["model"] - pts["actual"]
    pts["err_apriori"] = pts["apriori"] - pts["actual"]
    const = float(np.mean(a_cal))
    pts["err_constant"] = const - pts["actual"]

    out = {"design": {
        "period": "2024Q1-2025Q4", "quarters": "UTC calendar quarters",
        "calibration": "calibration campuses x 2024", "temporal_holdout": "calibration campuses x 2025",
        "spatial_holdout": "holdout campuses x 2024-2025",
        "grid": {"approach_offset_k": [float(OFFSETS[0]), float(OFFSETS[-1]), 0.25],
                 "chiller_carnot_eff": [float(ETAS[0]), float(ETAS[-1]), 0.025]},
        "published_pue_resolution": 0.01,
        "campuses": {c["campus"]: c["set"] for c in cfg["google_campuses"]}},
        "calibrated": calib, "calibration_rmse": best["rmse"], "on_grid_bound": on_bound,
        "near_optimal_range": {"approach_offset_k": [float(near[:, 0].min()), float(near[:, 0].max())],
                               "chiller_carnot_eff": [float(near[:, 1].min()), float(near[:, 1].max())],
                               "criterion": "RMSE within 5 % of the optimum"},
        "apriori_parameters": APRIORI, "constant_baseline_pue": const,
        "splits": {}, "per_campus": {}, "seasonal_mean_error_by_quarter": {}}
    for split in ("calibration", "temporal_holdout", "spatial_holdout"):
        f = pts[pts["split"] == split]
        out["splits"][split] = {
            "model": metrics(f["err"].to_numpy(), f),
            "apriori_model": metrics(f["err_apriori"].to_numpy(), f),
            "constant_baseline": metrics(f["err_constant"].to_numpy(), f)}
        out["seasonal_mean_error_by_quarter"][split] = {
            f"Q{q}": float(f.loc[f["quarter"] == q, "err"].mean()) for q in (1, 2, 3, 4)}
    # persistence baseline for the temporal hold-out: same quarter one year earlier
    th = pts[pts["split"] == "temporal_holdout"]
    prev = {(r.campus, r.quarter): r.actual for r in pts[pts["split"] == "calibration"].itertuples()}
    perr = np.array([prev[(r.campus, r.quarter)] - r.actual for r in th.itertuples()])
    out["splits"]["temporal_holdout"]["persistence_baseline"] = metrics(perr, th)
    for campus, f in pts.groupby("campus", sort=False):
        amp_act = float(f.groupby("year")["actual"].agg(lambda s: s.max() - s.min()).mean())
        amp_mod = float(f.groupby("year")["model"].agg(lambda s: s.max() - s.min()).mean())
        out["per_campus"][campus] = {
            "set": f["split"].iloc[0] if f["split"].iloc[0] == "spatial_holdout" else "calibration",
            "n": int(len(f)), "mae": float(f["err"].abs().mean()), "bias": float(f["err"].mean()),
            "max_abs": float(f["err"].abs().max()),
            "seasonal_amplitude_actual": amp_act, "seasonal_amplitude_model": amp_mod}
    hold = {k: v for k, v in out["per_campus"].items() if v["set"] == "spatial_holdout"}
    worst = max(hold, key=lambda k: hold[k]["mae"])
    out["worst_holdout_campus"] = {"campus": worst, **hold[worst]}
    allc = out["per_campus"]
    out["failure_rule"] = {"mae_above": 0.02, "abs_bias_above": 0.015}
    out["failures"] = sorted([k for k, v in allc.items()
                              if v["mae"] > out["failure_rule"]["mae_above"]
                              or abs(v["bias"]) > out["failure_rule"]["abs_bias_above"]])
    amp = [(v["seasonal_amplitude_actual"], v["seasonal_amplitude_model"]) for v in allc.values()]
    out["seasonal_amplitude_mean_actual"] = float(np.mean([x[0] for x in amp]))
    out["seasonal_amplitude_mean_model"] = float(np.mean([x[1] for x in amp]))
    out["points"] = [{"campus": r.campus, "year": int(r.year), "quarter": int(r.quarter), "split": r.split,
                      "actual": float(r.actual), "model": float(r.model)} for r in pts.itertuples()]
    sets = [c["set"] for c in cfg["google_campuses"]]
    out["campus_counts"] = {"calibration": sets.count("calibration"), "holdout": sets.count("holdout"),
                            "total": len(sets)}
    out["points_total"] = int(len(pts))
    dump_json(ROOT / "results" / "validation.json", out)
    s = out["splits"]
    print("calibrated", calib, "rmse", round(best["rmse"], 4), "bound", on_bound)
    for k in s:
        print(k, {m: (round(s[k][m]["mae"], 4) if s[k][m].get("n") else None) for m in s[k]})
    print("worst holdout", worst, round(hold[worst]["mae"], 4), "failures", out["failures"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
