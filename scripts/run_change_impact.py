"""Part C, continued: change matrix, full analysis of the three largest events and
the comparison of two ways to win days back. All events are SIMULATED.

Outputs results/change_impact.json, change_control/baseline.xml and
change_control/change_impact.xlsx (needs results/schedule.json).
"""
from __future__ import annotations

import itertools
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from dcpm import change_impact as ci  # noqa: E402
from dcpm import cpm, ledger, msproject, workbook  # noqa: E402
from dcpm.jsonio import dump_json, load_json  # noqa: E402

TITLE = "Hypothetical data centre, baseline plan (study data, not a real project)"
AUTHOR = "Wenjie Luo"
METHOD = {"name": "impacted as-planned analysis",
          "reference": "Society of Construction Law, Delay and Disruption Protocol, 2nd edition, part B, paragraph 11.6(a)",
          "url": "https://www.scl.org.uk/resources/delay-disruption-protocol", "read_on": "2026-12-24"}


def baseline(sched: dict) -> ci.Plan:
    net = cpm.load_wbs(ROOT / "config" / "wbs.csv")
    return ci.Plan.of(net, cpm.scaled(net, sched["duration_scale"]))


def cheapest_overlap(after: ci.Plan, target: float, event_day: float, days: float, r: dict) -> dict:
    """Lowest labour cost of any set of overlaps that wins back `days` (tries every set)."""
    cost = ci.options(after, event_day, "overlap", r)
    sets = [c for k in range(len(cost) + 1) for c in itertools.combinations(cost, k)]
    good = [c for c in sets if after.finish - max(target, ci.apply(after, "overlap", c, r).finish) >= days - ci.TOL]
    best = min(good, key=lambda c: sum(cost[o] for o in c))
    return {"sets_tried": len(sets), "chosen": [list(o) for o in best], "labour_cost_rmb": sum(cost[o] for o in best)}


def full_analysis(plan: ci.Plan, event: dict, row: dict, r: dict, day, choice=None) -> dict:
    after = ci.insert(plan, [event])
    crit_b, crit_a = plan.zero_float(), after.zero_float()
    shown = [a for a in after.net.ids if a in set(crit_b) | set(crit_a) | set(row["affected"])]
    if choice is None:
        rec = ci.compare(plan, event, r)
    else:                                                     # keep the switches, as in the workbook; the notice rule still holds
        rec = {}
        for m, v in choice.items():
            can = ci.options(after, event["day"], m, r)
            on = [tuple(o) if m == "overlap" else o for o in v["chosen"]]
            rec[m] = ci.outcome(after, plan.finish, event["day"], m, [o for o in on if o in can], r)
    for m in rec.values():
        m["finish_after_date"] = day(m["finish_after"])
        m["share_won_back"] = m["days_won_back"] / row["completion_days"]
    steps = {s["id"]: s for s in event["steps"]}
    bars = []
    for a in shown:
        k = after.net.index(a)
        old = a in plan.net.ids
        bars.append({"id": a, "name": after.net.info[k]["name"], "step": a in steps,
                     "before": [plan.at(a, "es"), plan.at(a, "ef")] if old else None,
                     "after": [after.at(a, "es"), after.at(a, "ef")],
                     "critical_before": a in crit_b, "critical_after": a in crit_a})
    return {"id": event["id"], "title": event["title"], "finish_before_days": plan.finish,
            "finish_before_date": day(plan.finish), "finish_after_days": after.finish,
            "finish_after_date": day(after.finish), "days_added": row["completion_days"],
            "steps": [{"id": s["id"], "name": s["name"], "days": s["days"], "follows": s["after"], "holds": s["holds"],
                       "start_date": day(after.at(s["id"], "es")), "start_day": after.at(s["id"], "es"),
                       "finish_day": after.at(s["id"], "ef")} for s in event["steps"]],
            "path_before": plan.path(), "path_after": after.path(),
            "left_critical": [a for a in crit_b if a not in crit_a],
            "joined_critical": [a for a in crit_a if a not in crit_b],
            "bars": bars, "recovery": rec, "cheapest_overlap":
                cheapest_overlap(after, plan.finish, event["day"], rec["overlap"]["days_won_back"], r)}


def study(cfg: dict, keep: dict | None = None) -> tuple[ci.Plan, dict, dict]:
    """All results. `keep` (an earlier result) fixes which events are analysed in full and which options are on."""
    sched = load_json(ROOT / "results" / "schedule.json")
    events, r = cfg["events"], cfg["recovery"]
    start = sched["start_date"]
    day = lambda x: ledger.day_to_date(start, x + 1e-9)  # noqa: E731
    plan = baseline(sched)
    if abs(plan.finish - sched["baseline_finish_days"]) > 1e-6:
        raise SystemExit("the plan without events differs from results/schedule.json")
    ci.check_events(plan, events)
    rows = [ci.assess(plan, e) for e in events]
    for x in rows:
        x["date"], x["finish_after_date"] = day(x["day"]), day(x["finish_after"])
    worst = max(abs(x["completion_days"] - x["formula_days"]) for x in rows)
    if worst > 0.01:
        raise SystemExit("network and table formula disagree")
    top = sorted(rows, key=lambda x: (-round(x["completion_days"], 6), x["id"]))[:cfg["full_analysis"]["count"]]
    by_id = {e["id"]: e for e in events}
    choice = {}
    if keep:
        choice = {f["id"]: f["recovery"] for f in keep["full_analysis"]}
        top = [next(x for x in rows if x["id"] == i) for i in choice]
    full = [full_analysis(plan, by_id[x["id"]], x, r, day, choice.get(x["id"])) for x in top]
    checks = {}
    for name, change in (("overlap_loss_high", {"overlap_loss": r["pessimistic_overlap_loss"]}),
                         ("overtime_efficiency_high", {"overtime_efficiency": r["optimistic_overtime_efficiency"]})):
        alt = {**r, **change}
        checks[name] = {**change, "days_won_back": {
            x["id"]: {m: v["days_won_back"] for m, v in ci.compare(plan, by_id[x["id"]], alt).items()} for x in top}}
    together = ci.insert(plan, events)
    moved = [x for x in rows if x["completion_days"] > ci.TOL]
    wrong = [x for x in rows if abs(x["rule_of_thumb_days"] - x["completion_days"]) > 0.01]
    out = {
        "simulated": True, "method": METHOD, "start_date": start, "duration_scale": sched["duration_scale"], "events": rows, "events_total": len(rows),
        "no_event": {"activities": len(plan.net.ids), "finish_days": plan.finish, "finish_date": day(plan.finish)},
        "events_that_move_finish": len(moved), "events_absorbed": len(rows) - len(moved),
        "events_with_ledger_prompt": sum(x["ledger_ref"] is not None for x in rows),
        "largest_days": top[0]["completion_days"], "third_largest_days": top[-1]["completion_days"],
        "sum_of_single_results_days": sum(x["completion_days"] for x in rows),
        "all_together_days": together.finish - plan.finish,
        "network_vs_formula_max_diff_days": worst,
        "rule_of_thumb": {"rule": "longest chain of extra work minus total float of the affected activity",
                          "same_as_network": len(rows) - len(wrong), "different": len(wrong),
                          "too_high": sum(x["rule_of_thumb_days"] > x["completion_days"] for x in wrong),
                          "false_alarms": sum(x["completion_days"] <= ci.TOL for x in wrong),
                          "largest_error_days": max(abs(x["rule_of_thumb_days"] - x["completion_days"]) for x in rows)},
        "full_analysis": full, "recovery_assumptions": r, "recovery_checks": checks,
        "recovery_summary": {m: {"min_days": min(f["recovery"][m]["days_won_back"] for f in full),
                                 "max_days": max(f["recovery"][m]["days_won_back"] for f in full),
                                 "fully_recovered": sum(f["recovery"][m]["days_still_late"] <= ci.TOL for f in full),
                                 "labour_cost_total_rmb": sum(f["recovery"][m]["labour_cost_rmb"] for f in full)}
                             for m in ("overtime", "overlap")},
        "hand_example": ci.hand_example(),
    }
    return plan, out, sched


def main() -> int:
    cfg = ci.load_events(ROOT / "config" / "change_events.json")
    plan, out, sched = study(cfg)
    xml = msproject.write(ROOT / "change_control" / "baseline.xml", plan.net, plan.d, sched["start_date"], TITLE, AUTHOR)
    net2, d2 = msproject.read(ROOT / "change_control" / "baseline.xml")
    out["xml"] = {**xml, "read_back_activities": len(net2.ids),
                  "read_back_finish_days": float(np.asarray(cpm.passes(net2, d2)["finish"]))}
    dump_json(ROOT / "results" / "change_impact.json", out)
    book = workbook.write(ROOT / "change_control" / "change_impact.xlsx", plan, cfg, out)
    print("workbook", book)
    for x in out["events"]:
        print(x["id"], x["type"], "added", round(x["completion_days"], 1), "float used", round(x["float_used"], 1))
    for f in out["full_analysis"]:
        print(f["id"], f["finish_before_date"], "->", f["finish_after_date"],
              {m: round(v["days_won_back"], 1) for m, v in f["recovery"].items()})
    return 0


if __name__ == "__main__":
    sys.exit(main())
