"""Write the project ledger (SYNTHETIC data) as CSV files at a status week."""
from __future__ import annotations

import datetime as dt
from pathlib import Path

import numpy as np
import pandas as pd

from . import cpm, evm
from .progress import pct_complete, weekly


def day_to_date(start: str, day: float) -> str:
    return (dt.date.fromisoformat(start) + dt.timedelta(days=int(np.floor(day)))).isoformat()


def write(net: cpm.Network, g: dict, status_week: int, start: str, out_dir) -> dict:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    T = 7.0 * status_week
    b, a = g["baseline"], g["actual"]
    act_pct = pct_complete(a["es"], g["actual_d"], T)
    plan_pct = pct_complete(b["es"], g["baseline_d"], T)
    rows = []
    for k, x in enumerate(net.info):
        started = a["es"][k] <= T and (g["actual_d"][k] > 0 or a["es"][k] <= T)
        done = act_pct[k] >= 1.0
        rows.append({
            "activity_id": x["id"], "name": x["name"], "discipline": x["discipline"], "account": x["account"],
            "baseline_start": day_to_date(start, b["es"][k]), "baseline_finish": day_to_date(start, b["ef"][k]),
            "actual_start": day_to_date(start, a["es"][k]) if started else "",
            "actual_finish": day_to_date(start, a["ef"][k]) if done else "",
            "planned_pct": round(100 * float(plan_pct[k]), 1), "actual_pct": round(100 * float(act_pct[k]), 1),
            "baseline_total_float_days": round(float(b["tf"][k]), 1),
            "baseline_critical": int(b["tf"][k] <= 1e-6),
            "budget_rmb_m": round(float(g["budgets"][k]), 3),
            "ev_rmb_m": round(float(g["budgets"][k] * act_pct[k]), 3),
            "ac_rmb_m": round(float(g["actual_cost"][k] * act_pct[k]), 3)})
    pd.DataFrame(rows).to_csv(out / "schedule_ledger.csv", index=False, lineterminator="\n")
    lots = [dict(lot, inspected_date=day_to_date(start, lot["inspected_day"]),
                 status=("closed" if lot["first_result"] == "pass" or
                         (lot["rectified_day"] is not None and lot["rectified_day"] <= T) else "open"))
            for lot in g["lots"] if lot["inspected_day"] <= T]
    pd.DataFrame(lots, columns=["lot_id", "activity_id", "discipline", "inspected_day", "inspected_date",
                                "first_result", "rectified_day", "status"]).to_csv(
        out / "quality_lots.csv", index=False, lineterminator="\n")
    iss = []
    for r in g["issues"]:
        if r["raised_day"] > T:
            continue
        closed = r["closed_day"] <= T
        iss.append({"issue_id": r["issue_id"], "type": r["type"], "severity": r["severity"], "ref": r["ref"],
                    "raised_date": day_to_date(start, r["raised_day"]), "raised_day": r["raised_day"],
                    "due_day": r["due_day"], "closed_day": r["closed_day"] if closed else "",
                    "status": "closed" if closed else "open",
                    "overdue": int((not closed) and r["due_day"] < T)})
    pd.DataFrame(iss).to_csv(out / "issue_log.csv", index=False, lineterminator="\n")
    wk = weekly(net, g, status_week)
    bac = float(np.sum(g["budgets"]))
    m = evm.metrics(wk["pv"], wk["ev"], wk["ac"], bac)
    ev_tab = pd.DataFrame({"week": wk["week"], **{k: np.round(v, 4) for k, v in m.items()}})
    ev_tab["spi_flag"] = evm.flag(m["spi"])
    ev_tab["cpi_flag"] = evm.flag(m["cpi"])
    ev_tab.to_csv(out / "evm_weekly.csv", index=False, lineterminator="\n")
    acc = pd.DataFrame(rows).groupby("account", as_index=False)[["budget_rmb_m", "ev_rmb_m", "ac_rmb_m"]].sum()
    pv_acc = {}
    for k, x in enumerate(net.info):
        pv_acc[x["account"]] = pv_acc.get(x["account"], 0.0) + float(g["budgets"][k] * plan_pct[k])
    acc["pv_rmb_m"] = acc["account"].map(pv_acc).round(3)
    acc = acc.round(3)
    acc.to_csv(out / "investment_by_account.csv", index=False, lineterminator="\n")
    return {"status_week": status_week, "status_day": T, "bac": bac,
            "files": sorted(p.name for p in out.glob("*.csv"))}
