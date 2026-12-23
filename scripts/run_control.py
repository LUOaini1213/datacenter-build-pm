"""Part C: WBS, CPM, resource histogram, schedule risk, SYNTHETIC progress
ledger, earned value and the bilingual weekly report.

Outputs results/schedule.json, results/control.json, ledger/*.csv,
reports/weekly_report_wk<NN>_{en,zh}.md
"""
from __future__ import annotations

import statistics
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from dcpm import cpm, evm, ledger, progress, project, report  # noqa: E402
from dcpm.jsonio import dump_json, load_json, write_text  # noqa: E402

START = "2027-03-01"          # hypothetical notice-to-proceed date (assumption)
MC_TRIALS = 5000
SCHED_SEED = 20261116
LEDGER_SEED = 20261117
ZH_LABELS = {"green": "绿", "amber": "黄", "red": "红", "n/a": "无",
             "civil_structure": "土建结构", "power": "供配电", "cooling": "暖通制冷", "fire": "消防",
             "bms_low_voltage": "弱电与BMS", "fit_out": "机柜与装修", "owner_and_contingency": "建设单位费用与预备费"}


def main() -> int:
    feas = load_json(ROOT / "results" / "feasibility.json")
    bm = feas["benchmarks_derived"]
    net = cpm.load_wbs(ROOT / "config" / "wbs.csv")
    raw = cpm.passes(net)
    target = bm["construction_period_target_days"]
    k = round(cpm.calibrate_scale(net, target), 6)   # rounded so results/schedule.json reproduces it exactly
    base_d = cpm.scaled(net, k)
    res = cpm.passes(net, base_d)
    bf = cpm.longest_path_bellman_ford(net, base_d)
    crit = cpm.critical_path(net, res)
    hist = cpm.resource_histogram(net, res["es"], base_d)
    mc = cpm.monte_carlo(net, base_d, MC_TRIALS, SCHED_SEED)
    ci = sorted(mc["criticality_index"].items(), key=lambda kv: -kv[1])
    disc = {}
    for x in net.info:
        disc[x["discipline"]] = disc.get(x["discipline"], 0) + 1
    fin_hist, fin_edges = np.histogram(mc["finish_samples"], bins=30)
    sched = {
        "activities": len(net.ids), "relations": len(net.relations), "by_discipline": disc,
        "raw_finish_days": float(raw["finish"]), "calibration_target_days": target,
        "calibration_inputs_days": bm["construction_period_days"], "duration_scale": k,
        "baseline_finish_days": float(res["finish"]), "start_date": START,
        "baseline_finish_date": ledger.day_to_date(START, float(res["finish"])),
        "critical_path": crit, "critical_activities": int(np.sum(res["tf"] <= 1e-6)),
        "bellman_ford_max_abs_es_diff": float(np.max(np.abs(bf - res["es"]))),
        "resource_peak_workers": float(hist.max()), "resource_peak_day": int(np.argmax(hist)),
        "resource_mean_workers": float(hist.mean()), "resource_daily": np.round(hist, 2).tolist(),
        "monte_carlo": {kk: vv for kk, vv in mc.items() if kk not in ("finish_samples", "criticality_index")},
        "p80_minus_baseline_days": mc["p80"] - float(res["finish"]),
        "criticality_top": [{"id": a, "index": v} for a, v in ci[:10]],
        "finish_hist": {"counts": fin_hist.tolist(), "edges": fin_edges.tolist()},
        "activities_table": [{"id": net.ids[j], "name": net.info[j]["name"], "discipline": net.info[j]["discipline"],
                              "duration": float(base_d[j]), "es": float(res["es"][j]), "ef": float(res["ef"][j]),
                              "tf": float(res["tf"][j]), "ff": float(res["ff"][j])} for j in range(len(net.ids))],
    }
    periods = bm["construction_period_days"]
    loo = [statistics.median(v for q, v in periods.items() if q != left_out) for left_out in periods]
    sched["calibration_leave_one_out_days"] = {"min": min(loo), "max": max(loo)}
    dump_json(ROOT / "results" / "schedule.json", sched)

    # cost-loaded baseline: capex by system (feasibility base) spread by activity weight
    budgets = project.activity_budgets(net, feas["selected"]["capex_by_system"])
    g = progress.generate(net, base_d, budgets, LEDGER_SEED)
    # report week: the baseline week with the most workers on site (busiest point of the job)
    status_week = int(np.argmax(hist)) // 7 + 1
    led = ledger.write(net, g, status_week, START, ROOT / "ledger")
    f_r = report.facts(ROOT / "ledger", status_week, START)
    f_c = report.facts_plain(ROOT / "ledger", status_week, START)
    checks = {}
    for old in (ROOT / "reports").glob("weekly_report_wk*.md"):
        old.unlink()
    for lang, labels in (("en", None), ("zh", ZH_LABELS)):
        tpl = (ROOT / "templates" / f"weekly_report_{lang}.md").read_text(encoding="utf-8")
        text = report.render(tpl, f_r, labels)
        chk = report.verify(text, f_r, f_c, labels)
        if not chk["ok"]:
            raise SystemExit(f"weekly report check failed ({lang}): {chk}")
        write_text(ROOT / "reports" / f"weekly_report_wk{status_week:02d}_{lang}.md", text)
        checks[lang] = chk
    # full SYNTHETIC history to completion, used by the post-evaluation
    weeks_total = int(np.ceil(float(g["actual"]["finish"]) / 7.0))
    wk = progress.weekly(net, g, weeks_total)
    bac = float(budgets.sum())
    m = evm.metrics(wk["pv"], wk["ev"], wk["ac"], bac)
    st = status_week - 1
    lots = g["lots"]
    as_built = cpm.critical_path(net, g["actual"])
    control = {
        "synthetic": True, "seed": LEDGER_SEED, "start_date": START, "bac_rmb_m": bac,
        "status_week": status_week, "status_date": f_r["status_date"],
        "status": {kk: float(m[kk][st]) for kk in ("pv", "ev", "ac", "sv", "cv", "spi", "cpi", "eac",
                                                    "eac_combined", "etc", "vac", "tcpi")},
        "status_flags": {"spi": str(evm.flag(m["spi"][st])), "cpi": str(evm.flag(m["cpi"][st]))},
        "weekly_facts": f_r, "report_checks": checks,
        "weeks_flagged_red_spi": int(np.sum(evm.flag(m["spi"]) == "red")),
        "weeks_flagged_red_cpi": int(np.sum(evm.flag(m["cpi"]) == "red")),
        "s_curve": {"week": wk["week"].tolist(), "pv": np.round(wk["pv"], 3).tolist(),
                    "ev": np.round(wk["ev"], 3).tolist(), "ac": np.round(wk["ac"], 3).tolist()},
        "final": {"actual_finish_days": float(g["actual"]["finish"]),
                  "actual_finish_date": ledger.day_to_date(START, float(g["actual"]["finish"])),
                  "baseline_finish_days": float(res["finish"]),
                  "schedule_variance_days": float(g["actual"]["finish"] - res["finish"]),
                  "final_cost_rmb_m": float(np.sum(g["actual_cost"])), "bac_rmb_m": bac,
                  "cost_variance_rmb_m": float(bac - np.sum(g["actual_cost"])),
                  "lots_total": len(lots),
                  "lots_first_pass_rate": float(1 - sum(x["first_result"] == "fail" for x in lots) / len(lots)),
                  "issues_total": len(g["issues"])},
        "ledger": led,
        "activity_actuals": [{"id": net.ids[j], "account": net.info[j]["account"],
                              "budget_rmb_m": float(budgets[j]), "actual_cost_rmb_m": float(g["actual_cost"][j]),
                              "baseline_ef": float(res["ef"][j]), "actual_ef": float(g["actual"]["ef"][j]),
                              "baseline_duration": float(base_d[j]), "actual_duration": float(g["actual_d"][j]),
                              "baseline_critical": bool(res["tf"][j] <= 1e-6),
                              "as_built_critical": net.ids[j] in as_built} for j in range(len(net.ids))],
        "as_built_critical_path": as_built,
    }
    dump_json(ROOT / "results" / "control.json", control)
    print("scale", round(k, 4), "baseline", res["finish"], "P50", round(mc["p50"], 1), "P80", round(mc["p80"], 1))
    print("critical", crit)
    print("status week", status_week, control["status"], control["status_flags"])
    print("final", control["final"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
