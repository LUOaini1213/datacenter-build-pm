"""Turn raw GHCNh files into committed bin tables and weather statistics.

Reads data/raw/ghcnh/*.psv (git-ignored), writes
  data/derived/bins/<GHCNh id>_<year>.csv   hours per (quarter, tdb, twb) 0.5 K bin
  results/weather.json                      coverage, wet-bulb check, design conditions,
                                            and the bin-vs-hourly PUE check
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from dcpm import energy, weather  # noqa: E402
from dcpm.jsonio import dump_json  # noqa: E402


def main() -> int:
    cfg = json.loads((ROOT / "config" / "stations.json").read_text(encoding="utf-8"))
    stations = [(s["ghcnh_id"], s.get("key") or s["campus"]) for s in cfg["china_candidates"]]
    stations += [(s["ghcnh_id"], s["campus"]) for s in cfg["google_campuses"]]
    out_dir = ROOT / "data" / "derived" / "bins"
    out_dir.mkdir(parents=True, exist_ok=True)
    archetype = energy.Design(it_design_kw=1000.0, prop_overhead_frac=0.03)
    cool = energy.Cooling()
    result = {"stations": {}, "bin_step_k": 0.5}
    worst_bin_err = 0.0
    for sid, label in stations:
        for year in cfg["years"]:
            path = ROOT / "data" / "raw" / "ghcnh" / f"GHCNh_{sid}_{year}.psv"
            recs, qc = weather.read_ghcnh(path)
            hourly = weather.hourly_series(recs, year, qc["elevation_m"])
            bins = weather.bin_hours(hourly)
            bins.to_csv(out_dir / f"{sid}_{year}.csv", index=False, lineterminator="\n")
            # bin method vs hour-by-hour for the archetype plant
            pue_hourly = energy.pue_from_bins(
                archetype, cool, hourly.assign(hours=1.0)[["tdb", "twb", "hours"]])["pue"]
            pue_bins = energy.pue_from_bins(archetype, cool, bins)["pue"]
            err = abs(pue_hourly - pue_bins)
            worst_bin_err = max(worst_bin_err, err)
            result["stations"][f"{sid}_{year}"] = {
                "label": label, "ghcnh_id": sid, "year": year, "qc": qc,
                "coverage": weather.coverage(hourly),
                "wetbulb_check": weather.wetbulb_check(hourly),
                "design_conditions": weather.design_conditions(hourly),
                "bin_vs_hourly_pue_abs_diff": err,
            }
            print(sid, year, weather.coverage(hourly), f"binerr={err:.2e}")
    wb = [v["wetbulb_check"] for v in result["stations"].values() if v["wetbulb_check"].get("n")]
    n = sum(w["n"] for w in wb)
    result["wetbulb_check_all"] = {
        "n": n,
        "mean_abs_diff_k": float(sum(w["mean_abs_diff_k"] * w["n"] for w in wb) / n),
        "max_abs_diff_k": float(max(w["max_abs_diff_k"] for w in wb)),
        "worst_station_p99_abs_diff_k": float(max(w["p99_abs_diff_k"] for w in wb)),
        "station_years_without_noaa_wetbulb": int(sum(1 for v in result["stations"].values()
                                                     if not v["wetbulb_check"].get("n"))),
    }
    result["bin_vs_hourly_pue_max_abs_diff"] = worst_bin_err
    obs = [v["coverage"] for v in result["stations"].values()]
    result["coverage_all"] = {k: int(np.sum([o[k] for o in obs])) for k in obs[0] if k != "observed_share"}
    result["coverage_all"]["observed_share"] = result["coverage_all"]["observed"] / result["coverage_all"]["hours"]
    result["station_years"] = len(result["stations"])
    dump_json(ROOT / "results" / "weather.json", result)
    return 0


if __name__ == "__main__":
    sys.exit(main())
