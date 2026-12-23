"""Design-review checklist encoded as rules (Part B).

Each rule returns a record: rule id, requirement, finding (with the numbers
it used), pass/fail, comment, and the basis of the requirement - either a
verified source id from config/benchmarks.csv or 'assumption'.
"""
from __future__ import annotations

from dataclasses import replace

import numpy as np

from . import energy, topology

WATER_KJ_PER_M3K = 1000.0 * 4.19   # density x specific heat, kJ per m3 per K


def to_energy(d: dict, eta: float) -> tuple[energy.Design, energy.Cooling]:
    liquid_kw = d["liquid_racks"] * d["liquid_rack_kw"]
    des = energy.Design(
        it_design_kw=d["it_design_kw"], liquid_it_kw=liquid_kw, liquid_capture=d["liquid_capture"],
        ups_sides=d["ups_sides"], ups_rated_kw_per_side=d["ups_rated_kw_per_side"],
        ups_loss_a0=d["ups_loss_a0"], ups_loss_a1=d["ups_loss_a1"], ups_loss_a2=d["ups_loss_a2"],
        tx_count=d["tx_count"], tx_rated_kva=d["tx_rated_kva"], tx_p0_kw=d["tx_p0_kw"], tx_pk_kw=d["tx_pk_kw"],
        power_factor=d["power_factor"], dist_loss_frac=d["dist_loss_frac"], aux_fixed_kw=d["aux_fixed_kw"])
    cool = energy.Cooling(chws_c=d["chws_c"], chwr_c=d["chwr_c"], fws_c=d["fws_c"], fwr_c=d["fwr_c"],
                          chiller_carnot_eff=eta, economiser=d.get("economiser", True))
    return des, cool


def context(d: dict, bins, design_tdb: float, design_twb: float, eta: float) -> dict:
    """Loads the rules need: peak facility power and heat loads at the design
    weather point, and the annual design PUE on the feasibility weather year."""
    des, cool = to_energy(d, eta)
    peak = energy.facility_power(des, cool, np.array([design_tdb]), np.array([design_twb]), 1.0)
    p_liq = des.liquid_it_kw
    q_air = (des.it_design_kw - p_liq) + (1 - des.liquid_capture) * p_liq + float(peak["ups"][0]) \
        + float(peak["distribution"][0]) + float(peak["aux"][0])
    return {"peak_facility_kw": float(peak["total"][0]), "peak_air_heat_kw": q_air,
            "liquid_heat_kw": des.liquid_capture * p_liq,
            "design_pue": energy.pue_from_bins(des, cool, bins, 1.0)["pue"],
            "design_tdb_c": design_tdb, "design_twb_c": design_twb}


def _rec(rid, title, requirement, finding, passed, comment, basis):
    return {"rule": rid, "title": title, "requirement": requirement, "finding": finding,
            "result": "pass" if passed else "fail", "comment": comment, "basis": basis}


def rules(d: dict, ctx: dict, policy: dict) -> list[dict]:
    out = []
    a = "assumption (project design basis; GB 50174-2017 clause text not verified)"
    out.append(_rec("R01", "Utility supply", ">= 2 independent 10 kV feeders",
                    f"{d['utility_feeds']} feeder(s)", d["utility_feeds"] >= 2,
                    "loss of one feeder must not need generator start", a))
    ok = d["ups_sides"] >= 2 and d["ups_rated_kw_per_side"] >= d["it_design_kw"]
    out.append(_rec("R02", "UPS redundancy", "2N: two UPS systems, each >= IT design load",
                    f"{d['ups_sides']} side(s) x {d['ups_rated_kw_per_side']:.0f} kW vs IT {d['it_design_kw']:.0f} kW",
                    ok, "dual-corded IT on independent A/B UPS", a))
    need_s = max(d["ups_autonomy_required_min"] * 60.0, 2.0 * d["generator_start_s"])
    out.append(_rec("R03", "UPS autonomy", f">= {d['ups_autonomy_required_min']} min and >= 2 x generator start",
                    f"{d['ups_autonomy_min']} min vs {need_s / 60:.1f} min required",
                    d["ups_autonomy_min"] * 60.0 >= need_s, "battery bridges generator start", a))
    n1 = (d["generator_count"] - 1) * d["generator_kw"]
    out.append(_rec("R04", "Generator redundancy", "N+1: capacity with one set lost >= facility peak",
                    f"({d['generator_count']} - 1) x {d['generator_kw']:.0f} kW = {n1:.0f} kW vs peak "
                    f"{ctx['peak_facility_kw']:.0f} kW", n1 >= ctx["peak_facility_kw"],
                    "peak at 100 % IT and the 0.4 % design weather point", a))
    out.append(_rec("R05", "Fuel storage", f">= {d['fuel_hours_required']} h at peak",
                    f"{d['fuel_hours']} h", d["fuel_hours"] >= d["fuel_hours_required"], "on-site fuel", a))
    c1 = (d["chiller_count"] - 1) * d["chiller_kw_th"]
    out.append(_rec("R06", "Chiller redundancy", "N+1: capacity with one chiller lost >= peak air-side heat",
                    f"({d['chiller_count']} - 1) x {d['chiller_kw_th']:.0f} kW = {c1:.0f} kW vs "
                    f"{ctx['peak_air_heat_kw']:.0f} kW", c1 >= ctx["peak_air_heat_kw"],
                    "air-side heat incl. residual heat of liquid racks", a))
    u1 = (d["cdu_count"] - 1) * d["cdu_kw_th"]
    out.append(_rec("R07", "CDU redundancy", "N+1: capacity with one CDU lost >= liquid heat",
                    f"({d['cdu_count']} - 1) x {d['cdu_kw_th']:.0f} kW = {u1:.0f} kW vs {ctx['liquid_heat_kw']:.0f} kW",
                    u1 >= ctx["liquid_heat_kw"], "coolant distribution units", a))
    pue, lim, band = ctx["design_pue"], policy["limit"], policy["band"]
    out.append(_rec("R08", "PUE vs policy", f"design PUE + model error band ({band:.3f}) <= {lim}",
                    f"design PUE {pue:.3f} (+{band:.3f} = {pue + band:.3f})", pue + band <= lim,
                    f"limit from {policy['source']} (verified official text)", f"verified: {policy['source']}"))
    out.append(_rec("R09", "Air-cooled rack density", f"<= {d['air_rack_limit_kw']} kW per air-cooled rack",
                    f"{d['air_rack_kw']} kW", d["air_rack_kw"] <= d["air_rack_limit_kw"],
                    "approvals C1-C5 show 6-10 kW air racks",
                    "assumption (limit); benchmark C1-C5 for typical densities"))
    resid = (1 - d["liquid_capture"]) * d["liquid_rack_kw"]
    out.append(_rec("R10", "Liquid rack residual air heat", f"<= {d['residual_air_limit_kw']} kW per liquid rack",
                    f"(1 - {d['liquid_capture']}) x {d['liquid_rack_kw']} kW = {resid:.1f} kW",
                    resid <= d["residual_air_limit_kw"], "air system per rack position", a))
    pe = topology.power_edges(d["power_topology"], d["generator_count"])
    ps = topology.single_points_of_failure(pe, topology.power_states(d["generator_count"]), {"IT_AIR", "IT_LIQ"})
    out.append(_rec("R11", "Power path SPOF", "every IT load stays connected after any single component loss (connection only, capacity not checked)",
                    f"SPOF: {', '.join(sorted(ps)) if ps else 'none'}", not ps,
                    "checked with utility available and in utility outage", a))
    ce = topology.cooling_edges(d["cooling_topology"], d["chiller_count"], d["dry_cooler_count"], d["cdu_count"])
    cs = topology.single_points_of_failure(ce, topology.cooling_states(d["chiller_count"], d["dry_cooler_count"]),
                                           {"HALL_AIR", "HALL_LIQ"})
    out.append(_rec("R12", "Cooling path SPOF", "every hall stays connected to cooling after any single component loss (connection only, capacity not checked)",
                    f"SPOF: {', '.join(sorted(cs)) if cs else 'none'}", not cs, "headers, loops, CDUs", a))
    ride = ride_through_s(d, ctx["peak_air_heat_kw"])
    need = d["ride_through_margin"] * (d["generator_start_s"] + d["chiller_restart_s"])
    out.append(_rec("R13", "Thermal ride-through", f">= {d['ride_through_margin']} x (generator start + chiller restart)",
                    f"{ride:.0f} s vs {need:.0f} s", ride >= need, "chilled-water buffer tanks", a))
    floor = policy["utilisation_floor"]
    out.append(_rec("R14", "Planned utilisation", f">= national floor {floor:.0%}",
                    f"{d['steady_utilisation']:.1%}", d["steady_utilisation"] >= floor,
                    "planning check against the 2024 action plan", "verified: P3"))
    return out


def ride_through_s(d: dict, heat_kw: float) -> float:
    return d["chw_storage_m3"] * WATER_KJ_PER_M3K * d["chw_storage_usable_dt_k"] / heat_kw


FLAWS = {
    "R01": {"utility_feeds": 1},
    "R02": {"ups_sides": 1},
    "R03": {"ups_autonomy_min": 5},
    "R04": {"generator_count": 11},
    "R05": {"fuel_hours": 6},
    "R06": {"chiller_count": 4},
    "R07": {"cdu_count": 6},
    "R08": {"economiser": False},
    "R09": {"air_rack_kw": 30},
    "R10": {"liquid_capture": 0.6},
    "R11": {"power_topology": "common_lv"},
    "R12": {"cooling_topology": "single"},
    "R13": {"chw_storage_m3": 50},
    "R14": {"steady_utilisation": 0.5},
}


def flawed(base: dict) -> dict:
    d = dict(base)
    for change in FLAWS.values():
        d.update(change)
    d["name"] = "flawed"
    return d


__all__ = ["rules", "context", "flawed", "FLAWS", "ride_through_s", "to_energy", "replace"]
