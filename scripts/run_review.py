"""Part B (design review records) and the IST desk check of Part D.

Outputs results/review.json and results/commissioning.json.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from dcpm import commissioning, review  # noqa: E402
from dcpm.jsonio import dump_json, load_json  # noqa: E402


def base_design(a: dict, feas: dict) -> dict:
    d = {k: v["value"] for k, v in a["design"].items() if not isinstance(v["value"], str) or k.endswith("topology")}
    d["economiser"] = True
    d["steady_utilisation"] = feas["benchmarks_derived"]["utilisation"]["base"]
    d["name"] = "base"
    return d


def main() -> int:
    a = load_json(ROOT / "config" / "assumptions.json")
    feas = load_json(ROOT / "results" / "feasibility.json")
    wx = load_json(ROOT / "results" / "weather.json")
    val = load_json(ROOT / "results" / "validation.json")
    city = feas["selected_city"]
    c = feas["cities"][city]
    bins = pd.read_csv(ROOT / "data" / "derived" / "bins" / f"{c['ghcnh_id']}_{feas['weather_year']}.csv")
    bins = bins.groupby(["tdb", "twb"], as_index=False)["hours"].sum()
    dc = wx["stations"][f"{c['ghcnh_id']}_{feas['weather_year']}"]["design_conditions"]
    eta = val["calibrated"]["chiller_carnot_eff"]
    policy = {"limit": c["policy_limit"], "source": c["policy_source"], "band": feas["pue_uncertainty_band"],
              "utilisation_floor": feas["benchmarks_derived"]["policy_utilisation_floor"]}
    base = base_design(a, feas)
    bad = review.flawed(base)

    def run(d):
        ctx = review.context(d, bins, dc["tdb_p99_6_c"], dc["twb_p99_6_c"], eta)
        return ctx, review.rules(d, ctx, policy)

    ctx_b, rec_b = run(base)
    ctx_f, rec_f = run(bad)
    single = {}
    for rid, change in review.FLAWS.items():
        d = dict(base, **change, name=f"single fault {rid}")
        _, rec = run(d)
        failed = [r["rule"] for r in rec if r["result"] == "fail"]
        single[rid] = {"change": change, "failed_rules": failed, "target_failed": rid in failed,
                       "also_failed": [r for r in failed if r != rid]}
    # R11 tests connection only. The one-line topology puts half of the generator sets on each
    # bus, so in a utility outage the loss of one bus also removes half of the capacity.
    left = base["generator_count"] - base["generator_count"] // 2
    bus_loss = {"sets_left": left, "capacity_left_kw": left * base["generator_kw"],
                "facility_peak_kw": ctx_b["peak_facility_kw"], "it_design_kw": base["it_design_kw"],
                "covers_it_load": left * base["generator_kw"] >= base["it_design_kw"]}
    out = {"city": city, "weather_year": feas["weather_year"], "policy": policy,
           "generator_bus_loss_in_outage": bus_loss,
           "design_point": {"tdb_c": dc["tdb_p99_6_c"], "twb_c": dc["twb_p99_6_c"]},
           "base": {"design": base, "context": ctx_b, "records": rec_b,
                    "failed": sum(r["result"] == "fail" for r in rec_b)},
           "flawed": {"design": bad, "context": ctx_f, "records": rec_f,
                      "failed": sum(r["result"] == "fail" for r in rec_f)},
           "rules_total": len(rec_b), "single_fault_variants": single,
           "every_rule_can_fail": all(v["target_failed"] for v in single.values()),
           "coupled_failures": {k: v["also_failed"] for k, v in single.items() if v["also_failed"]},
           "rule_basis_counts": {
               "verified": sum(r["basis"].startswith("verified") for r in rec_b),
               "assumption": sum(not r["basis"].startswith("verified") for r in rec_b)}}
    dump_json(ROOT / "results" / "review.json", out)
    checklist = load_json(ROOT / "config" / "commissioning.json")
    ist_b = commissioning.ist(base, ctx_b)
    ist_f = commissioning.ist(bad, ctx_f)
    dump_json(ROOT / "results" / "commissioning.json", {
        "checklist": commissioning.checklist_summary(checklist),
        "checklist_items_total": sum(len(lv["items"]) for lv in checklist["levels"]),
        "ist_base": ist_b, "ist_flawed": ist_f,
        "ist_base_passed": sum(s["result"] == "pass" for s in ist_b),
        "ist_flawed_passed": sum(s["result"] == "pass" for s in ist_f),
        "ist_total": len(ist_b),
        "note": "desk evaluation of the design against assumed pass criteria, not a test record"})
    print("base failed", out["base"]["failed"], "flawed failed", out["flawed"]["failed"], "of", out["rules_total"])
    print("every rule can fail", out["every_rule_can_fail"], "coupled", out["coupled_failures"])
    for r in rec_b:
        print(r["rule"], r["result"], r["finding"])
    print("IST base", [s["result"] for s in ist_b], "flawed", [s["result"] for s in ist_f])
    return 0


if __name__ == "__main__":
    sys.exit(main())
