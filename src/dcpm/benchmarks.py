"""Load the verified benchmark table and compute the derived benchmark values.

Derived rows are recomputed here from their inputs, so the numbers used in
the feasibility study trace back to quoted figures in config/benchmarks.csv.
"""
from __future__ import annotations

import csv
import re
import statistics
from pathlib import Path

_NUM = re.compile(r"\d+(?:\.\d+)?")
DAYS_PER_MONTH = 365.25 / 12.0


def load(path) -> dict:
    with open(Path(path), encoding="utf-8") as f:
        return {r["id"]: r for r in csv.DictReader(f)}


def numbers(row: dict) -> list[float]:
    return [float(x) for x in _NUM.findall(row["value"])]


def derived(rows: dict) -> dict:
    g1 = numbers(rows["G1"])            # utilisation 2023, 2024, 2025 (%)
    g3 = numbers(rows["G3"])            # area in service end-2024, end-2025 (sqm)
    g4 = numbers(rows["G4"])[0]         # capex 2025 (RMB m)
    g5 = numbers(rows["G5"])[0]         # kW per sqm
    g8 = numbers(rows["G8"])[0]         # colocation revenue 2025 (RMB m)
    v1 = numbers(rows["V1"])            # MW, utilisation end-2024
    v2 = numbers(rows["V2"])            # MW, utilisation end-2025
    v3 = numbers(rows["V3"])[0]         # capex 2025 (RMB m)
    c7 = numbers(rows["C7"])            # 38 (亿元), 15680 racks, 8 kW, 1.2
    gds_capex_mw = g4 / ((g3[1] - g3[0]) * g5 / 1000.0)
    util_area = 0.5 * (g3[0] * g1[1] / 100.0 + g3[1] * g1[2] / 100.0)
    gds_rent = g8 * 1e6 / (util_area * g5 * 12.0)
    vnet_capex_mw = v3 / (v2[0] - v1[0])
    zw_capex_mw = c7[0] * 100.0 / (c7[1] * c7[2] / 1000.0)
    capex_set = sorted([vnet_capex_mw, zw_capex_mw, gds_capex_mw])
    v5 = numbers(rows["V5"])            # 9, 18 months
    c6 = numbers(rows["C6"])            # start within 6, operate within 24 months
    t1 = numbers(rows["T1"])[1]         # days
    t2 = numbers(rows["T2"])[1]         # days
    periods = {"V5_midpoint": 0.5 * (v5[0] + v5[1]) * DAYS_PER_MONTH,
               "C6_operate_minus_start": (c6[1] - c6[0]) * DAYS_PER_MONTH,
               "T1": t1, "T2": t2}
    return {
        "gds_capex_rmb_m_per_mw": gds_capex_mw,
        "vnet_capex_rmb_m_per_mw": vnet_capex_mw,
        "zhongwei_capex_rmb_m_per_mw": zw_capex_mw,
        "capex_rmb_m_per_mw": {"low": capex_set[0], "base": capex_set[1], "high": capex_set[2]},
        "gds_rent_rmb_per_kw_month": gds_rent,
        "gds_utilised_area_mean_sqm": util_area,
        "utilisation": {"low": v2[1] / 100.0, "base": g1[2] / 100.0, "high": numbers(rows["R1"])[0] / 100.0},
        "move_in_months": {"low": 12.0, "base": 18.0, "high": 24.0},
        "construction_period_days": periods,
        "construction_period_target_days": statistics.median(periods.values()),
        "policy_pue_hub": numbers(rows["P2"])[0],
        "policy_pue_non_hub": numbers(rows["P1"])[0],
        "policy_utilisation_floor": numbers(rows["P3"])[0] / 100.0,
        "shaoguan_2022_pue": numbers(rows["P5"])[0],
        "design_pue_approvals": {k: numbers(rows[k])[-1] for k in ("C1", "C2", "C3", "C4", "B1")},
        "operating_pue_reports": {"G9": numbers(rows["G9"])[-1], "V6": numbers(rows["V6"])[-1],
                                  "R2_liquid": numbers(rows["R2"])[0]},
    }
