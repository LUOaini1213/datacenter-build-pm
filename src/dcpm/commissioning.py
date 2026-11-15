"""Commissioning (L1-L5) checklist handling and a desk evaluation of the
integrated-systems-test (IST) scenarios against stated pass criteria.

The IST evaluation is a pre-test desk check of the design - it predicts
whether the design can pass each scenario; it is not a test record.
Pass criteria are my own assumptions (docs/sources.md, 'could not verify').
"""
from __future__ import annotations

from . import topology
from .review import ride_through_s


def checklist_summary(checklist: dict) -> dict:
    levels = checklist["levels"]
    return {lv["level"]: {"name": lv["name"], "items": len(lv["items"])} for lv in levels}


def ist(d: dict, ctx: dict) -> list[dict]:
    peak, q_air, q_liq = ctx["peak_facility_kw"], ctx["peak_air_heat_kw"], ctx["liquid_heat_kw"]
    gens_all = d["generator_count"] * d["generator_kw"]
    gens_n = (d["generator_count"] - 1) * d["generator_kw"]
    ride = ride_through_s(d, q_air)
    outage_path = not topology.single_points_of_failure(
        topology.power_edges(d["power_topology"], d["generator_count"]),
        {"utility_outage": topology.power_states(d["generator_count"])["utility_outage"]}, {"IT_AIR", "IT_LIQ"})
    res = []

    def add(sid, title, checks):
        res.append({"scenario": sid, "title": title, "checks": checks,
                    "result": "pass" if all(c["pass"] for c in checks) else "fail"})

    add("IST-1", "Loss of both utility feeds at peak load", [
        {"criterion": "UPS autonomy >= 2 x generator start time",
         "value": f"{d['ups_autonomy_min'] * 60:.0f} s vs {2 * d['generator_start_s']:.0f} s",
         "pass": d["ups_autonomy_min"] * 60 >= 2 * d["generator_start_s"]},
        {"criterion": "all generator sets >= facility peak",
         "value": f"{gens_all:.0f} kW vs {peak:.0f} kW", "pass": gens_all >= peak},
        {"criterion": "chilled-water ride-through >= generator start + chiller restart",
         "value": f"{ride:.0f} s vs {d['generator_start_s'] + d['chiller_restart_s']:.0f} s",
         "pass": ride >= d["generator_start_s"] + d["chiller_restart_s"]},
        {"criterion": "IT reachable from generators after any single component loss",
         "value": "yes" if outage_path else "no", "pass": outage_path},
    ])
    add("IST-2", "Utility failure with one generator failing to start", [
        {"criterion": "remaining generator sets >= facility peak",
         "value": f"{gens_n:.0f} kW vs {peak:.0f} kW", "pass": gens_n >= peak},
    ])
    ch_n = (d["chiller_count"] - 1) * d["chiller_kw_th"]
    add("IST-3", "Chiller trip at peak load", [
        {"criterion": "remaining chillers >= peak air-side heat",
         "value": f"{ch_n:.0f} kW vs {q_air:.0f} kW", "pass": ch_n >= q_air},
        {"criterion": "ride-through >= standby chiller start",
         "value": f"{ride:.0f} s vs {d['chiller_restart_s']:.0f} s", "pass": ride >= d["chiller_restart_s"]},
    ])
    ups_ok = d["ups_sides"] >= 2 and d["ups_rated_kw_per_side"] >= d["it_design_kw"]
    pe = topology.power_edges(d["power_topology"], d["generator_count"])
    a_lost = {"IT_AIR", "IT_LIQ"} <= topology.reachable(
        pe, topology.power_states(d["generator_count"])["utility_available"], frozenset({"UPS_A"}))
    add("IST-4", "UPS system A failure", [
        {"criterion": "UPS B rated >= IT load", "value": f"{d['ups_sides']} side(s)", "pass": ups_ok},
        {"criterion": "IT still supplied without UPS_A", "value": "yes" if a_lost else "no", "pass": a_lost},
    ])
    cdu_n = (d["cdu_count"] - 1) * d["cdu_kw_th"]
    ce = topology.cooling_edges(d["cooling_topology"], d["chiller_count"], d["dry_cooler_count"], d["cdu_count"])
    liq_ok = "HALL_LIQ" in topology.reachable(
        ce, topology.cooling_states(d["chiller_count"], d["dry_cooler_count"])["normal"], frozenset({"CDU1"}))
    add("IST-5", "CDU failure on the liquid loop", [
        {"criterion": "remaining CDUs >= liquid heat", "value": f"{cdu_n:.0f} kW vs {q_liq:.0f} kW",
         "pass": cdu_n >= q_liq},
        {"criterion": "liquid hall still cooled without CDU1", "value": "yes" if liq_ok else "no", "pass": liq_ok},
    ])
    return res
