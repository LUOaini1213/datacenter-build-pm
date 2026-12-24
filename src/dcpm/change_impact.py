"""What one change or delay event does to the plan (all events are SIMULATED).

Each event adds a few steps to the network of `cpm.py`.  No step starts before
the event day (a finish-to-start link from the opening milestone with the event
day as lag).  The plan is recalculated and compared with the plan before the event.
Method, definitions and limits: docs/design-change-impact.md.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, replace
from pathlib import Path

import numpy as np

from . import cpm

TYPES = ("owner change", "design change", "supply delay", "site delay")
TOL = 1e-6


@dataclass
class Plan:
    """A network, the durations in use and its forward and backward pass."""
    net: cpm.Network
    d: np.ndarray
    res: dict

    @classmethod
    def of(cls, net: cpm.Network, d) -> "Plan":
        d = np.asarray(d, dtype=float)
        return cls(net, d, cpm.passes(net, d))

    @property
    def finish(self) -> float:
        return float(self.res["finish"])

    def at(self, aid: str, key: str) -> float:
        return float(self.res[key][self.net.index(aid)])

    def zero_float(self) -> list[str]:
        return [a for a, tf in zip(self.net.ids, self.res["tf"]) if tf <= TOL]

    def path(self) -> list[str]:
        return cpm.critical_path(self.net, self.res)


def load_events(path) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def check_events(plan: Plan, events: list[dict]) -> None:
    """Refuse events that make no sense against the plan."""
    seen = set()
    for e in events:
        if e["id"] in seen:
            raise ValueError(f"{e['id']}: used twice")
        seen.add(e["id"])
        if e["type"] not in TYPES:
            raise ValueError(f"{e['id']}: unknown type {e['type']}")
        own: list[str] = []
        for s in e["steps"]:
            if s["days"] <= 0:
                raise ValueError(f"{s['id']}: days must be positive")
            for a in s["after"]:
                if a in own:
                    continue
                if a not in plan.net.ids:
                    raise ValueError(f"{s['id']}: unknown activity {a}")
                if plan.at(a, "ef") < e["day"]:
                    raise ValueError(f"{s['id']}: {a} is already finished on day {e['day']}")
            for h in s["holds"]:
                if h not in plan.net.ids:
                    raise ValueError(f"{s['id']}: unknown activity {h}")
                if plan.at(h, "es") < e["day"]:
                    raise ValueError(f"{s['id']}: {h} has already started on day {e['day']}")
            own.append(s["id"])
        if not any(s["holds"] for s in e["steps"]):
            raise ValueError(f"{e['id']}: holds no activity")


def insert(plan: Plan, events: list[dict]) -> Plan:
    """The plan with the steps of these events added and recalculated."""
    ids, d, rel, info = list(plan.net.ids), list(plan.d), list(plan.net.relations), list(plan.net.info)
    start = int(np.argmin(plan.res["es"] + plan.d))          # opening milestone: day 0, no duration
    if plan.res["es"][start] != 0 or plan.d[start] != 0:
        raise ValueError("the plan needs an opening milestone")
    for e in events:
        for s in e["steps"]:
            k = len(ids)
            ids.append(s["id"])
            d.append(float(s["days"]))
            info.append({"id": s["id"], "name": s["name"], "discipline": "change", "crew": 0.0, "weight": 0.0,
                         "account": "change", "risk": "none", "fixed": True})
            rel.append((start, k, "FS", float(e["day"])))
            rel += [(ids.index(a), k, "FS", 0.0) for a in s["after"]]
            rel += [(k, ids.index(h), "FS", 0.0) for h in s["holds"]]
    return Plan.of(cpm.Network(ids, np.array(d), rel, info), d)


def step_finishes(plan: Plan, event: dict) -> dict[str, float]:
    """Finish of each added step, worked out from planned finishes only (no network)."""
    fin: dict[str, float] = {}
    for s in event["steps"]:
        ready = [float(event["day"])] + [fin[a] if a in fin else plan.at(a, "ef") for a in s["after"]]
        fin[s["id"]] = max(ready) + s["days"]
    return fin


def holds(plan: Plan, event: dict) -> list[dict]:
    """One record per (step, held activity) with the table formula of the design note."""
    fin = step_finishes(plan, event)
    out = []
    for s in event["steps"]:
        after = [a for a in s["after"] if a not in fin]
        measured = max(after, key=lambda a: plan.at(a, "ef")) if after else None
        for h in s["holds"]:
            before = plan.at(measured, "ef") if measured else plan.at(h, "es")
            latest = plan.at(h, "ls")
            slip = max(0.0, fin[s["id"]] - before)
            used = min(latest - before, slip)
            out.append({"step": s["id"], "held": h, "float_of": measured or h, "released_before": before,
                        "released_after": fin[s["id"]], "latest_start": latest,
                        "slip": slip, "float_before": latest - before,
                        "float_used": used, "float_left": latest - before - used,
                        "completion_days": max(0.0, fin[s["id"]] - latest)})
    return out


def longest_chain(event: dict) -> float:
    """Days along the longest chain of added steps."""
    end: dict[str, float] = {}
    for s in event["steps"]:
        end[s["id"]] = s["days"] + max([end[a] for a in s["after"] if a in end], default=0.0)
    return max(end.values())


def assess(plan: Plan, event: dict) -> dict:
    """One row of the change matrix. `completion_days` comes from the recalculated network."""
    links = holds(plan, event)
    gov = max(links, key=lambda x: x["released_after"] - x["latest_start"])
    after = insert(plan, [event])
    extra = longest_chain(event)
    return {**{k: event[k] for k in ("id", "day", "type", "title", "cause", "responsible", "ledger_ref", "cost_level")},
            "affected": sorted({a for s in event["steps"] for a in s["after"] + s["holds"] if a in plan.net.ids}),
            "extra_work_days": extra, "links": links, "float_of": gov["float_of"],
            "float_before": gov["float_before"], "float_used": gov["float_used"], "float_left": gov["float_left"],
            "completion_days": after.finish - plan.finish, "formula_days": gov["completion_days"],
            "rule_of_thumb_days": max(0.0, extra - plan.at(gov["float_of"], "tf")),
            "finish_after": after.finish}


# ---------------------------------------------------------------- winning days back

def overtime_effect(d: float, r: dict) -> dict:
    """Shorter duration of one activity on overtime, days on overtime and paid overtime hours per worker."""
    gain = r["overtime_hours_per_day"] / r["normal_hours_per_day"] * r["overtime_efficiency"]
    days = min(d / (1.0 + gain), r["overtime_limit_days"])
    return {"days_on": days, "saved": days * gain}


def overtime_cost(d: float, crew: float, r: dict) -> float:
    """Extra labour cost, RMB: overtime at the higher rate less the normal hours no longer needed."""
    x = overtime_effect(d, r)
    hours = x["days_on"] * r["overtime_hours_per_day"] * r["overtime_pay_multiple"] - x["saved"] * r["normal_hours_per_day"]
    return crew * hours * r["labour_rate_rmb_per_hour"]


def overlap_effect(d_first: float, r: dict) -> dict:
    days = d_first * r["overlap_share"]
    return {"overlap": days, "extra": days * r["overlap_loss"]}


def overlap_cost(d_first: float, crew_second: float, r: dict) -> float:
    return crew_second * overlap_effect(d_first, r)["extra"] * r["normal_hours_per_day"] * r["labour_rate_rmb_per_hour"]


def options(plan: Plan, event_day: float, measure: str, r: dict) -> dict:
    """Everything the measure may touch: {key: labour cost}. Work must start after the notice period."""
    free = {a for a in plan.net.ids if plan.at(a, "es") >= event_day + r["notice_days"] - TOL}
    x = {a: i for a, i in zip(plan.net.ids, plan.net.info)}
    d = dict(zip(plan.net.ids, plan.d))
    if measure == "overtime":
        return {a: overtime_cost(d[a], x[a]["crew"], r) for a in plan.net.ids
                if a in free and x[a]["crew"] > 0 and x[a]["risk"] in r["overtime_risk_classes"]}
    if measure == "overlap":
        return {(p["first"], p["second"]): overlap_cost(d[p["first"]], x[p["second"]]["crew"], r)
                for p in r["overlap_pairs"] if p["first"] in free and p["second"] in free}
    raise ValueError(measure)


def apply(plan: Plan, measure: str, chosen, r: dict) -> Plan:
    """The plan with the chosen options in force."""
    d, rel = plan.d.copy(), list(plan.net.relations)
    if measure == "overtime":
        for a in chosen:
            k = plan.net.index(a)
            d[k] -= overtime_effect(plan.d[k], r)["saved"]
    else:
        for first, second in chosen:
            i, j = plan.net.index(first), plan.net.index(second)
            if (i, j, "FS", 0.0) not in rel:
                raise ValueError(f"no finish-to-start link {first} > {second}")
            x = overlap_effect(plan.d[i], r)
            rel[rel.index((i, j, "FS", 0.0))] = (i, j, "FS", -x["overlap"])
            rel.append((i, j, "FF", 0.0))                     # the second never finishes before the first
            d[j] += x["extra"]
    return Plan.of(replace(plan.net, relations=rel), d)


def recover(after: Plan, target: float, event_day: float, measure: str, r: dict) -> dict:
    """Add the option with the lowest cost per day won back until the finish is back at `target` or nothing helps."""
    cost = options(after, event_day, measure, r)
    chosen: list = []
    now = after.finish
    while now > target + TOL:
        gains = {}
        for o in cost:
            if o not in chosen:
                f = apply(after, measure, chosen + [o], r).finish
                if f < now - TOL:
                    gains[o] = (cost[o] / (now - max(f, target)), f)
        if not gains:
            break
        best = min(gains, key=lambda o: (gains[o][0], str(o)))
        chosen.append(best)
        now = gains[best][1]
    for o in sorted(chosen, key=lambda o: -cost[o]):          # drop what the later choices made unnecessary
        rest = [c for c in chosen if c != o]
        if apply(after, measure, rest, r).finish <= max(now, target) + TOL:
            chosen = rest
    return outcome(after, target, event_day, measure, chosen, r)


def outcome(after: Plan, target: float, event_day: float, measure: str, chosen, r: dict) -> dict:
    """Days won back and labour cost of a given choice of options."""
    cost = options(after, event_day, measure, r)
    final = apply(after, measure, chosen, r)
    won = min(after.finish - target, after.finish - final.finish)
    total = sum(cost[o] for o in chosen)
    order = {a: k for k, a in enumerate(after.net.ids)}
    chosen = sorted(chosen, key=lambda o: order[o] if measure == "overtime" else (order[o[1]], order[o[0]]))
    return {"measure": measure, "chosen": [o if measure == "overtime" else list(o) for o in chosen],
            "available": len(cost), "days_won_back": won, "days_still_late": max(0.0, final.finish - target),
            "finish_after": final.finish, "labour_cost_rmb": total,
            "cost_per_day_rmb": total / won if won > TOL else None}


def compare(plan: Plan, event: dict, r: dict) -> dict:
    """Both measures for one event, each on its own."""
    after = insert(plan, [event])
    return {m: recover(after, plan.finish, event["day"], m, r) for m in ("overtime", "overlap")}


def hand_example() -> dict:
    """The five-line hand calculation of the design note, worked by the program."""
    ids = ["START", "A", "B", "C", "D"]
    info = [{"id": i, "name": i, "discipline": "x", "crew": 1.0, "weight": 1.0, "account": "x", "risk": "civil",
             "fixed": False} for i in ids]
    rel = [(0, 1, "FS", 0.0), (1, 2, "FS", 0.0), (1, 3, "FS", 0.0), (2, 4, "FS", 0.0), (3, 4, "FS", 0.0)]
    d = np.array([0.0, 5, 10, 4, 5])
    plan = Plan.of(cpm.Network(ids, d, rel, info), d)
    event = {"id": "EV", "day": 3, "type": "design change", "title": "", "cause": "", "responsible": "",
             "ledger_ref": None, "cost_level": "low",
             "steps": [{"id": "EV.1", "name": "Extra work", "days": 8, "after": ["C"], "holds": ["D"]}]}
    row = assess(plan, event)
    after = insert(plan, [event])
    return {"finish_before": plan.finish, "finish_after": after.finish, "float_before": row["float_before"],
            "float_used": row["float_used"], "days_added": row["completion_days"],
            "path_before": plan.path()[1:], "path_after": after.path()[1:]}
