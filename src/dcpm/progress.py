"""SYNTHETIC construction progress, cost, quality and issue data.

Real weekly ledgers of construction projects are confidential, so this
module generates a labelled synthetic one.  Everything is driven by one
seed (config/assumptions.json -> control.seed):

* actual duration of each activity ~ triangular(optimistic, most likely,
  pessimistic) from cpm.three_point (same distribution as the schedule
  Monte Carlo); actual dates follow from a forward pass (start as early as
  logic allows)
* actual cost of each activity = budget x exp(N(mu_account, sigma)); cost is
  incurred in proportion to physical progress
* inspection lots: one per ~10 working days of each site activity; a lot
  fails with a discipline-specific probability and is closed by
  re-inspection after 3-10 days
* issues: Poisson arrivals proportional to crew-days on site plus one
  non-conformance report (NCR) per failed lot; days-to-close lognormal
All parameters are in GENERATOR below; none are calibrated to real data
except that durations use the benchmark-calibrated baseline.
"""
from __future__ import annotations

import math

import numpy as np
import pandas as pd

from . import cpm

GENERATOR = {
    "cost_mu": {"civil_structure": 0.03, "power": 0.02, "cooling": 0.04, "fire": 0.00,
                "bms_low_voltage": 0.02, "fit_out": 0.01, "owner_and_contingency": 0.00},
    "cost_sigma": 0.05,
    "lot_days": 10.0,
    "lot_fail_p": {"civil": 0.07, "steel": 0.08, "electrical": 0.05, "mechanical": 0.06, "fire": 0.05,
                   "lv_bms": 0.04, "it_racks": 0.03},
    "rectify_days": (3, 10),
    "issues_per_crew_day": 0.0015,
    "issue_types": {"RFI": 0.40, "safety observation": 0.30, "design change": 0.15, "supply delay": 0.15},
    "severity": {"low": 0.6, "medium": 0.3, "high": 0.1},
    "close_days_median": {"low": 7.0, "medium": 12.0, "high": 20.0},
    "close_days_sigma": 0.6,
    "due_days": {"low": 14, "medium": 10, "high": 7},
}


def pct_complete(es, d, t):
    """Share of an activity complete at time t (linear progress; milestones 0/1)."""
    es = np.asarray(es, dtype=float)
    d = np.asarray(d, dtype=float)
    with np.errstate(divide="ignore", invalid="ignore"):
        frac = np.where(d > 0, np.clip((t - es) / np.where(d > 0, d, 1.0), 0.0, 1.0),
                        (t >= es).astype(float))
    return frac


def generate(net: cpm.Network, baseline: np.ndarray, budgets: np.ndarray, seed: int) -> dict:
    rng = np.random.default_rng(seed)
    o, m, p = cpm.three_point(net, baseline)
    actual_d = np.where(p > o, rng.triangular(o, m, np.maximum(p, o + 1e-9)), m)
    base = cpm.passes(net, baseline)
    act = cpm.passes(net, actual_d)
    mu = np.array([GENERATOR["cost_mu"][x["account"]] for x in net.info])
    cost_factor = np.exp(rng.normal(mu, GENERATOR["cost_sigma"]))
    actual_cost = budgets * cost_factor
    # inspection lots
    lots = []
    for k, x in enumerate(net.info):
        if x["discipline"] not in GENERATOR["lot_fail_p"] or x["risk"] == "procurement" or actual_d[k] <= 0:
            continue
        n = max(1, int(round(actual_d[k] / GENERATOR["lot_days"])))
        for q in range(n):
            day = float(act["es"][k] + actual_d[k] * (q + 1) / (n + 1))
            fail = bool(rng.random() < GENERATOR["lot_fail_p"][x["discipline"]])
            rect = float(day + rng.integers(GENERATOR["rectify_days"][0], GENERATOR["rectify_days"][1] + 1)) \
                if fail else None
            lots.append({"lot_id": f"QL-{x['id']}-{q + 1:02d}", "activity_id": x["id"],
                         "discipline": x["discipline"], "inspected_day": round(day, 1),
                         "first_result": "fail" if fail else "pass",
                         "rectified_day": round(rect, 1) if rect is not None else None})
    # issues
    finish = float(act["finish"])
    weeks = int(math.ceil(finish / 7.0))
    types = list(GENERATOR["issue_types"])
    sev = list(GENERATOR["severity"])
    issues = []
    crew = np.array([x["crew"] for x in net.info])
    for w in range(weeks):
        t0, t1 = 7.0 * w, 7.0 * (w + 1)
        active = (pct_complete(act["es"], actual_d, t1) - pct_complete(act["es"], actual_d, t0)) * actual_d
        crew_days = float(np.sum(active * crew))
        for _ in range(rng.poisson(GENERATOR["issues_per_crew_day"] * crew_days)):
            issues.append(_issue(rng, t0 + 7.0 * rng.random(), str(rng.choice(types, p=list(GENERATOR["issue_types"].values()))),
                                 str(rng.choice(sev, p=list(GENERATOR["severity"].values())))))
    for lot in lots:
        if lot["first_result"] == "fail":
            issues.append(_issue(rng, lot["inspected_day"], "NCR", "medium", ref=lot["lot_id"],
                                 closed=lot["rectified_day"]))
    issues.sort(key=lambda r: r["raised_day"])
    for i, r in enumerate(issues):
        r["issue_id"] = f"ISS-{i + 1:04d}"
    return {"baseline": base, "actual": act, "baseline_d": np.asarray(baseline, dtype=float),
            "actual_d": actual_d, "budgets": budgets, "actual_cost": actual_cost,
            "cost_factor": cost_factor, "lots": lots, "issues": issues, "seed": seed}


def _issue(rng, day, typ, severity, ref=None, closed=None):
    if closed is None:
        med = GENERATOR["close_days_median"][severity]
        closed = day + float(np.exp(rng.normal(math.log(med), GENERATOR["close_days_sigma"])))
    return {"type": typ, "severity": severity, "raised_day": round(float(day), 1),
            "due_day": round(float(day) + GENERATOR["due_days"][severity], 1),
            "closed_day": round(float(closed), 1), "ref": ref or ""}


def weekly(net: cpm.Network, g: dict, weeks: int) -> pd.DataFrame:
    """Cumulative PV / EV / AC at the end of each week (RMB million)."""
    rows = []
    for w in range(1, weeks + 1):
        t = 7.0 * w
        pp = pct_complete(g["baseline"]["es"], g["baseline_d"], t)
        ap = pct_complete(g["actual"]["es"], g["actual_d"], t)
        rows.append({"week": w, "pv": float(np.sum(g["budgets"] * pp)), "ev": float(np.sum(g["budgets"] * ap)),
                     "ac": float(np.sum(g["actual_cost"] * ap))})
    return pd.DataFrame(rows)
