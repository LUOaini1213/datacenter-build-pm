"""Weekly report built from a template; every number is re-derived from the
ledger CSVs by a second, independent code path and checked.

facts()         pandas-based computation used to render the report
facts_plain()   csv-module computation used only for verification
verify()        (1) both computations agree, (2) every fact value appears in
                the text, (3) after removing all fact values no digit is
                left in the text - so the template cannot carry a number
                that is not in the ledger.
"""
from __future__ import annotations

import csv
import datetime as dt
import re
from pathlib import Path

import pandas as pd

from .evm import AMBER, RED

FMT = {"money": "{:.1f}", "index": "{:.2f}", "pct": "{:.1f}", "int": "{:d}"}


def facts(ledger_dir, week: int, start: str) -> dict:
    ledger = Path(ledger_dir)
    T = 7.0 * week
    sched = pd.read_csv(ledger / "schedule_ledger.csv")
    ev = pd.read_csv(ledger / "evm_weekly.csv").set_index("week").loc[week]
    lots = pd.read_csv(ledger / "quality_lots.csv")
    iss = pd.read_csv(ledger / "issue_log.csv")
    acc = pd.read_csv(ledger / "investment_by_account.csv")
    bac = float(sched["budget_rmb_m"].sum())
    acc["cpi"] = acc["ev_rmb_m"] / acc["ac_rmb_m"]
    worst = acc[acc["ac_rmb_m"] > 0].sort_values("cpi").iloc[0]
    behind = sched[(sched["baseline_critical"] == 1) & (sched["actual_pct"] < sched["planned_pct"])]
    failed = lots[lots["first_result"] == "fail"]
    f = {
        "week": FMT["int"].format(week),
        "status_date": (dt.date.fromisoformat(start) + dt.timedelta(days=int(T))).isoformat(),
        "bac": FMT["money"].format(bac),
        "pv": FMT["money"].format(ev["pv"]), "ev": FMT["money"].format(ev["ev"]),
        "ac": FMT["money"].format(ev["ac"]), "sv": FMT["money"].format(ev["sv"]),
        "cv": FMT["money"].format(ev["cv"]), "spi": FMT["index"].format(ev["spi"]),
        "cpi": FMT["index"].format(ev["cpi"]), "eac": FMT["money"].format(ev["eac"]),
        "vac": FMT["money"].format(ev["vac"]),
        "planned_pct": FMT["pct"].format(100 * ev["pv"] / bac), "earned_pct": FMT["pct"].format(100 * ev["ev"] / bac),
        "spi_flag": ev["spi_flag"], "cpi_flag": ev["cpi_flag"],
        "amber": FMT["index"].format(AMBER), "red": FMT["index"].format(RED),
        "n_activities": FMT["int"].format(len(sched)),
        "n_done": FMT["int"].format(int((sched["actual_pct"] >= 100).sum())),
        "n_in_progress": FMT["int"].format(int(((sched["actual_pct"] > 0) & (sched["actual_pct"] < 100)).sum())),
        "n_not_started": FMT["int"].format(int((sched["actual_pct"] <= 0).sum())),
        "n_critical_behind": FMT["int"].format(len(behind)),
        "baseline_finish_date": str(sched["baseline_finish"].max()),
        "lots_inspected": FMT["int"].format(len(lots)), "lots_failed_first": FMT["int"].format(len(failed)),
        "first_pass_rate": FMT["pct"].format(100 * (1 - len(failed) / len(lots)) if len(lots) else 100.0),
        "lots_open": FMT["int"].format(int((lots["status"] == "open").sum())),
        "issues_raised": FMT["int"].format(len(iss)),
        "issues_open": FMT["int"].format(int((iss["status"] == "open").sum())),
        "issues_overdue": FMT["int"].format(int(iss["overdue"].sum())),
        "issues_high_open": FMT["int"].format(int(((iss["status"] == "open") & (iss["severity"] == "high")).sum())),
        "worst_account": str(worst["account"]), "worst_account_cpi": FMT["index"].format(worst["cpi"]),
    }
    return f


def _rows(path: Path) -> list[dict]:
    with open(path, encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def facts_plain(ledger_dir, week: int, start: str) -> dict:
    """Same facts, recomputed with the csv module and plain loops."""
    ledger = Path(ledger_dir)
    T = 7.0 * week
    sched = _rows(ledger / "schedule_ledger.csv")
    evrow = next(r for r in _rows(ledger / "evm_weekly.csv") if int(r["week"]) == week)
    lots = _rows(ledger / "quality_lots.csv")
    iss = _rows(ledger / "issue_log.csv")
    accs = _rows(ledger / "investment_by_account.csv")
    bac = sum(float(r["budget_rmb_m"]) for r in sched)
    g = {k: float(evrow[k]) for k in ("pv", "ev", "ac", "sv", "cv", "spi", "cpi", "eac", "vac")}
    best = None
    for r in accs:
        ac = float(r["ac_rmb_m"])
        if ac > 0:
            c = float(r["ev_rmb_m"]) / ac
            if best is None or c < best[1]:
                best = (r["account"], c)
    n_failed = sum(1 for r in lots if r["first_result"] == "fail")
    out = {"week": str(week),
           "status_date": (dt.date.fromisoformat(start) + dt.timedelta(days=int(T))).isoformat(),
           "bac": f"{bac:.1f}", "pv": f"{g['pv']:.1f}", "ev": f"{g['ev']:.1f}", "ac": f"{g['ac']:.1f}",
           "sv": f"{g['sv']:.1f}", "cv": f"{g['cv']:.1f}", "spi": f"{g['spi']:.2f}", "cpi": f"{g['cpi']:.2f}",
           "eac": f"{g['eac']:.1f}", "vac": f"{g['vac']:.1f}",
           "planned_pct": f"{100 * g['pv'] / bac:.1f}", "earned_pct": f"{100 * g['ev'] / bac:.1f}",
           "spi_flag": evrow["spi_flag"], "cpi_flag": evrow["cpi_flag"],
           "amber": f"{AMBER:.2f}", "red": f"{RED:.2f}", "n_activities": str(len(sched)),
           "n_done": str(sum(1 for r in sched if float(r["actual_pct"]) >= 100)),
           "n_in_progress": str(sum(1 for r in sched if 0 < float(r["actual_pct"]) < 100)),
           "n_not_started": str(sum(1 for r in sched if float(r["actual_pct"]) <= 0)),
           "n_critical_behind": str(sum(1 for r in sched if r["baseline_critical"] == "1"
                                        and float(r["actual_pct"]) < float(r["planned_pct"]))),
           "baseline_finish_date": max(r["baseline_finish"] for r in sched),
           "lots_inspected": str(len(lots)), "lots_failed_first": str(n_failed),
           "first_pass_rate": f"{100 * (1 - n_failed / len(lots)) if lots else 100.0:.1f}",
           "lots_open": str(sum(1 for r in lots if r["status"] == "open")),
           "issues_raised": str(len(iss)), "issues_open": str(sum(1 for r in iss if r["status"] == "open")),
           "issues_overdue": str(sum(int(r["overdue"]) for r in iss)),
           "issues_high_open": str(sum(1 for r in iss if r["status"] == "open" and r["severity"] == "high")),
           "worst_account": best[0], "worst_account_cpi": f"{best[1]:.2f}"}
    return out


def placeholders(template: str) -> set[str]:
    return set(re.findall(r"{(\w+)}", template))


def render(template: str, f: dict, labels: dict | None = None) -> str:
    vals = {k: (labels.get(v, v) if labels else v) for k, v in f.items()}
    return template.format_map(vals)


def verify(text: str, f_render: dict, f_check: dict, labels: dict | None = None) -> dict:
    mismatched = sorted(k for k in f_render if f_render[k] != f_check.get(k))
    shown = {k: (labels.get(v, v) if labels else v) for k, v in f_check.items()}
    missing = sorted(k for k, v in shown.items() if v not in text)
    rest = text
    for v in sorted(set(shown.values()), key=len, reverse=True):
        if re.fullmatch(r"-?\d+(\.\d+)?", v):
            rest = re.sub(rf"(?<!\d)(?<!\d\.){re.escape(v)}(?!\d)(?!\.\d)", " ", rest)
        else:
            rest = rest.replace(v, " ")
    stray = re.findall(r"\d+", rest)
    return {"ok": not mismatched and not missing and not stray, "mismatched_facts": mismatched,
            "facts_not_in_text": missing, "stray_numbers": stray, "facts_checked": len(shown)}
