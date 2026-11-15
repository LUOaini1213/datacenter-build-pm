"""Part A: needs and feasibility for the hypothetical ~20 MW AI data centre.

Inputs: config/assumptions.json, config/benchmarks.csv, config/stations.json,
data/derived/bins (2024 = feasibility weather year), results/validation.json.
Output: results/feasibility.json
"""
from __future__ import annotations

import sys
from dataclasses import replace
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from dcpm import benchmarks, energy, finance  # noqa: E402
from dcpm.jsonio import dump_json, load_json  # noqa: E402

FEAS_YEAR = 2024
LOADS = tuple(np.round(np.arange(0.1, 1.0001, 0.05), 4))


def v(section: dict, key: str):
    return section[key]["value"]


def china_design(a: dict) -> energy.Design:
    d = a["design"]
    liquid_kw = v(d, "liquid_racks") * v(d, "liquid_rack_kw")
    air_kw = v(d, "air_racks") * v(d, "air_rack_kw")
    assert abs(liquid_kw + air_kw - v(d, "it_design_kw")) < 1e-6
    return energy.Design(
        it_design_kw=v(d, "it_design_kw"), liquid_it_kw=liquid_kw, liquid_capture=v(d, "liquid_capture"),
        ups_sides=v(d, "ups_sides"), ups_rated_kw_per_side=v(d, "ups_rated_kw_per_side"),
        ups_loss_a0=v(d, "ups_loss_a0"), ups_loss_a1=v(d, "ups_loss_a1"), ups_loss_a2=v(d, "ups_loss_a2"),
        tx_count=v(d, "tx_count"), tx_rated_kva=v(d, "tx_rated_kva"), tx_p0_kw=v(d, "tx_p0_kw"),
        tx_pk_kw=v(d, "tx_pk_kw"), power_factor=v(d, "power_factor"), dist_loss_frac=v(d, "dist_loss_frac"),
        aux_fixed_kw=v(d, "aux_fixed_kw"))


def china_cooling(a: dict, calib: dict) -> energy.Cooling:
    d = a["design"]
    # design temperatures are ours; only the chiller efficiency is taken from the calibration
    return energy.Cooling(chws_c=v(d, "chws_c"), chwr_c=v(d, "chwr_c"), fws_c=v(d, "fws_c"),
                          fwr_c=v(d, "fwr_c"), chiller_carnot_eff=calib["chiller_carnot_eff"])


def annual_bins(ghcnh_id: str, year: int) -> pd.DataFrame:
    b = pd.read_csv(ROOT / "data" / "derived" / "bins" / f"{ghcnh_id}_{year}.csv")
    return b.groupby(["tdb", "twb"], as_index=False)["hours"].sum()


def finance_inputs(a: dict, bm: dict, tariff: float, pue_values) -> finance.Inputs:
    f = a["finance"]
    return finance.Inputs(
        capex_rmb_m=bm["capex_rmb_m_per_mw"]["base"] * v(a["design"], "it_design_kw") / 1000.0,
        rent_rmb_kw_month=bm["gds_rent_rmb_per_kw_month"], tariff_rmb_kwh=tariff,
        steady_utilisation=bm["utilisation"]["base"], move_in_months=bm["move_in_months"]["base"],
        draw_factor=v(f, "draw_factor"), discount_rate=v(f, "discount_rate"),
        pue_loads=LOADS, pue_values=tuple(float(x) for x in pue_values),
        it_design_kw=v(a["design"], "it_design_kw"), phasing=tuple(v(f, "capex_phasing")),
        operating_years=v(f, "operating_years"), staff_rmb_m=v(f, "staff_rmb_m_per_year"),
        maintenance_frac=v(f, "maintenance_frac_of_capex"), insurance_frac=v(f, "insurance_frac_of_capex"),
        battery_year=v(f, "battery_replacement_year"), battery_frac=v(f, "battery_replacement_frac_of_capex"))


def verdict(pue: float, limit: float, band: float) -> str:
    if pue > limit:
        return "fail"
    return "pass" if pue + band <= limit else "marginal"


def main() -> int:
    a = load_json(ROOT / "config" / "assumptions.json")
    stations = load_json(ROOT / "config" / "stations.json")
    val = load_json(ROOT / "results" / "validation.json")
    bm = benchmarks.derived(benchmarks.load(ROOT / "config" / "benchmarks.csv"))
    calib = val["calibrated"]
    band = val["splits"]["spatial_holdout"]["model"]["mae"]
    design = china_design(a)
    cool = china_cooling(a, calib)
    archetype = energy.Design(it_design_kw=1000.0, prop_overhead_frac=calib["prop_overhead_frac"])
    arch_cool = energy.with_calibration(energy.Cooling(), calib)
    op_load = bm["utilisation"]["base"] * v(a["finance"], "draw_factor")

    cities = {}
    for c in stations["china_candidates"]:
        bins = annual_bins(c["ghcnh_id"], FEAS_YEAR)
        curve = energy.pue_curve(design, cool, bins, LOADS)
        design_pue = energy.pue_from_bins(design, cool, bins, 1.0)
        op_pue = float(np.interp(op_load, LOADS, curve))
        limit = bm["policy_pue_hub"] if c["hub_node"] else bm["policy_pue_non_hub"]
        tariff = a["tariff_rmb_per_kwh"][c["key"]]
        inp = finance_inputs(a, bm, tariff, curve)
        ev = finance.evaluate(inp)
        be_rent = finance.breakeven(inp, "rent_rmb_kw_month", 50.0, 5000.0)
        cities[c["key"]] = {
            "city_en": c["city_en"], "city_zh": c["city_zh"], "hub_node": c["hub_node"],
            "cluster_zh": c["cluster_zh"], "station": c["station"], "ghcnh_id": c["ghcnh_id"],
            "economiser_hours": energy.mode_hours(bins, cool),
            "design_pue": design_pue["pue"],
            "design_energy_share": {k: val_ / design_pue["energy_kwh"]["it"]
                                    for k, val_ in design_pue["energy_kwh"].items() if k not in ("it", "total")},
            "operating_pue": op_pue, "operating_load": op_load,
            "archetype_pue_calibrated": energy.pue_from_bins(archetype, arch_cool, bins)["pue"],
            "policy_limit": limit, "policy_source": "P2" if c["hub_node"] else "P1",
            "policy_verdict": verdict(design_pue["pue"], limit, band),
            "tariff_rmb_kwh": tariff, "npv_rmb_m": ev["npv"], "irr": ev["irr"],
            "payback_years": ev["payback_years"], "breakeven_rent_rmb_kw_month": be_rent,
            "pue_curve": {"loads": list(LOADS), "pue": curve.tolist()},
        }
    # selection: inside a hub cluster (P2 text: new large DCs should preferentially be in clusters),
    # PUE verdict 'pass', then lowest breakeven rent
    eligible = [k for k, c in cities.items() if c["hub_node"] and c["policy_verdict"] == "pass"]
    if not eligible:
        eligible = [k for k, c in cities.items() if c["hub_node"]]
    selected = min(eligible, key=lambda k: cities[k]["breakeven_rent_rmb_kw_month"])
    sel = cities[selected]

    inp = finance_inputs(a, bm, sel["tariff_rmb_kwh"], sel["pue_curve"]["pue"])
    base = finance.evaluate(inp)
    capex_mw = bm["capex_rmb_m_per_mw"]
    it_mw = v(a["design"], "it_design_kw") / 1000.0
    tf = a["tariff_low_high_factor"]["value"]
    rf = a["finance"]["rent_low_high_factor"]["value"]
    fin = a["finance"]
    pue_err = val["splits"]["spatial_holdout"]["model"]["rmse"]
    specs = [
        ("Capex per MW (benchmarks V4 / G6)", "capex_rmb_m", capex_mw["low"] * it_mw, capex_mw["high"] * it_mw),
        ("Rent (G7 x 0.85 / 1.15)", "rent_rmb_kw_month", inp.rent_rmb_kw_month * rf[0], inp.rent_rmb_kw_month * rf[1]),
        ("Tariff (x 0.8 / 1.2)", "tariff_rmb_kwh", inp.tariff_rmb_kwh * tf[0], inp.tariff_rmb_kwh * tf[1]),
        ("Steady utilisation (V2 / R1)", "steady_utilisation", bm["utilisation"]["low"], bm["utilisation"]["high"]),
        ("Move-in months (G2: 24 / 12)", "move_in_months", 24.0, 12.0),
        ("Draw factor (0.7 / 0.9)", "draw_factor", fin["draw_factor"]["low"], fin["draw_factor"]["high"]),
        ("Discount rate (8 % / 6 %)", "discount_rate", fin["discount_rate"]["high"], fin["discount_rate"]["low"]),
        ("PUE error (+/- hold-out RMSE)", "pue_delta", pue_err, -pue_err),
        ("Fixed opex (x 1.2 / 0.8)", "opex_factor", 1.2, 0.8),
    ]
    torn = finance.tornado(inp, specs)
    dists = {
        "capex_rmb_m": (capex_mw["low"] * it_mw, capex_mw["base"] * it_mw, capex_mw["high"] * it_mw),
        "rent_rmb_kw_month": (inp.rent_rmb_kw_month * rf[0], inp.rent_rmb_kw_month, inp.rent_rmb_kw_month * rf[1]),
        "tariff_rmb_kwh": (inp.tariff_rmb_kwh * tf[0], inp.tariff_rmb_kwh, inp.tariff_rmb_kwh * tf[1]),
        "steady_utilisation": (bm["utilisation"]["low"], bm["utilisation"]["base"], bm["utilisation"]["high"]),
        "move_in_months": (bm["move_in_months"]["low"], bm["move_in_months"]["base"], bm["move_in_months"]["high"]),
        "draw_factor": (fin["draw_factor"]["low"], fin["draw_factor"]["value"], fin["draw_factor"]["high"]),
        "pue_delta": (-pue_err, 0.0, pue_err),
        "opex_factor": (0.8, 1.0, 1.2),
    }
    mc = finance.monte_carlo(inp, dists, v(fin, "monte_carlo_trials"), v(fin, "seed"))
    be_util = finance.breakeven(inp, "steady_utilisation", 0.01, 1.0)
    be_rent = finance.breakeven(inp, "rent_rmb_kw_month", 50.0, 5000.0)
    shares = v(fin, "capex_shares")
    capex_by_system = {k: {"low": s * capex_mw["low"] * it_mw, "base": s * capex_mw["base"] * it_mw,
                           "high": s * capex_mw["high"] * it_mw, "share": s} for k, s in shares.items()}
    ramp = finance.ramp(inp.steady_utilisation, inp.move_in_months, inp.operating_years)
    hist, edges = np.histogram(mc["npv_samples"], bins=40)
    out = {
        "weather_year": FEAS_YEAR, "operating_load": op_load, "pue_uncertainty_band": band,
        "pue_uncertainty_source": "spatial hold-out MAE, results/validation.json",
        "design": {"it_design_kw": design.it_design_kw, "liquid_it_kw": design.liquid_it_kw,
                   "air_it_kw": design.it_design_kw - design.liquid_it_kw,
                   "liquid_racks": v(a["design"], "liquid_racks"), "liquid_rack_kw": v(a["design"], "liquid_rack_kw"),
                   "air_racks": v(a["design"], "air_racks"), "air_rack_kw": v(a["design"], "air_rack_kw"),
                   "racks_total": v(a["design"], "liquid_racks") + v(a["design"], "air_racks"),
                   "standard_racks_2_5kw": design.it_design_kw / 2.5,
                   "chws_c": cool.chws_c, "chwr_c": cool.chwr_c, "fws_c": cool.fws_c, "fwr_c": cool.fwr_c,
                   "chiller_carnot_eff_calibrated": cool.chiller_carnot_eff},
        "thresholds": energy.thresholds(cool),
        "benchmarks_derived": bm,
        "cities": cities, "selected_city": selected,
        "selection_rule": "hub-node cluster (P2), PUE verdict pass incl. hold-out MAE band, lowest breakeven rent",
        "selected": {
            "npv_rmb_m": base["npv"], "irr": base["irr"], "payback_years": base["payback_years"],
            "discounted_payback_years": base["discounted_payback_years"],
            "capex_rmb_m": inp.capex_rmb_m, "rent_rmb_kw_month": inp.rent_rmb_kw_month,
            "breakeven_utilisation": be_util, "breakeven_rent_rmb_kw_month": be_rent,
            "utilisation_ramp": ramp.tolist(), "cash_flows": base["table"],
            "tornado": torn,
            "monte_carlo": {k: val_ for k, val_ in mc.items() if k not in ("npv_samples", "draws")},
            "monte_carlo_hist": {"counts": hist.tolist(), "edges": edges.tolist()},
            "capex_by_system": capex_by_system,
        },
    }
    dump_json(ROOT / "results" / "feasibility.json", out)
    for k, c in cities.items():
        print(k, round(c["design_pue"], 3), round(c["operating_pue"], 3), round(c["archetype_pue_calibrated"], 3),
              c["policy_limit"], c["policy_verdict"], round(c["npv_rmb_m"], 1), c["irr"],
              round(c["breakeven_rent_rmb_kw_month"] or -1, 1), c["economiser_hours"])
    print("selected", selected, {k: out["selected"][k] for k in ("npv_rmb_m", "irr", "payback_years",
                                                                  "breakeven_utilisation", "breakeven_rent_rmb_kw_month")})
    print("mc", out["selected"]["monte_carlo"])
    print("tornado", [(t["label"], round(t["swing"], 1)) for t in torn])
    return 0


if __name__ == "__main__":
    sys.exit(main())
