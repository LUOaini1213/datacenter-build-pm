"""Part D: post-evaluation report (feasibility estimate vs stand-in actuals).

Outputs results/posteval.json and reports/post_evaluation_{en,zh}.md.
"""
from __future__ import annotations

import sys
from dataclasses import replace
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from dcpm import energy, finance, posteval, project, report  # noqa: E402
from dcpm.jsonio import dump_json, load_json, write_text  # noqa: E402

ACTUAL_YEAR = 2025
POSTEVAL_DOC = "发改评督规〔2024〕1103号"
DAYS_PER_MONTH = 365.25 / 12.0
ZH_ACCOUNTS = {"civil_structure": "土建结构", "power": "供配电", "cooling": "暖通制冷", "fire": "消防",
               "bms_low_voltage": "弱电与BMS", "fit_out": "机柜与装修", "owner_and_contingency": "建设单位费用与预备费"}


def main() -> int:
    a = load_json(ROOT / "config" / "assumptions.json")
    feas = load_json(ROOT / "results" / "feasibility.json")
    sched = load_json(ROOT / "results" / "schedule.json")
    ctrl = load_json(ROOT / "results" / "control.json")
    rev = load_json(ROOT / "results" / "review.json")
    comm = load_json(ROOT / "results" / "commissioning.json")
    val = load_json(ROOT / "results" / "validation.json")
    bm = feas["benchmarks_derived"]
    city = feas["selected_city"]
    c = feas["cities"][city]
    sel = feas["selected"]
    design = project.china_design(a)
    cool = project.china_cooling(a, val["calibrated"])
    bins_act = project.annual_bins(ROOT, c["ghcnh_id"], ACTUAL_YEAR)
    curve_act = energy.pue_curve(design, cool, bins_act, project.LOADS)
    pue_full_act = float(np.interp(1.0, project.LOADS, curve_act))
    draw = a["finance"]["draw_factor"]["value"]
    fin = ctrl["final"]
    delay_m = max(fin["schedule_variance_days"], 0.0) / DAYS_PER_MONTH
    util_low, movein_high = bm["utilisation"]["low"], bm["move_in_months"]["high"]
    ramp_act = finance.ramp(util_low, movein_high, a["finance"]["operating_years"]["value"], delay_m)
    ramp_plan = np.array(sel["utilisation_ramp"])
    load_y1, load_st = float(ramp_act[0] * draw), float(util_low * draw)
    pue_y1 = float(np.interp(load_y1, project.LOADS, curve_act))
    pue_st = float(np.interp(load_st, project.LOADS, curve_act))
    # planned first-year PUE on the feasibility weather, to separate load and weather effects
    curve_plan = np.array(c["pue_curve"]["pue"])
    pue_y1_plan_load = float(np.interp(ramp_plan[0] * draw, project.LOADS, curve_plan))
    inp_plan = project.finance_inputs(a, bm, c["tariff_rmb_kwh"], curve_plan)
    inp_act = replace(inp_plan, capex_rmb_m=fin["final_cost_rmb_m"], steady_utilisation=util_low,
                      move_in_months=movein_high, start_delay_months=delay_m,
                      pue_values=tuple(float(x) for x in curve_act))
    ev_act = finance.evaluate(inp_act)
    ev_plan = finance.evaluate(inp_plan)
    acts = ctrl["activity_actuals"]
    budgets, actuals = {}, {}
    for r in acts:
        budgets[r["account"]] = budgets.get(r["account"], 0.0) + r["budget_rmb_m"]
        actuals[r["account"]] = actuals.get(r["account"], 0.0) + r["actual_cost_rmb_m"]
    accv = posteval.account_variances(budgets, actuals)
    w_acc, w_pct = posteval.worst(accv)
    slip_id, slip_d = posteval.largest_overrun({r["id"]: r["baseline_duration"] for r in acts},
                                               {r["id"]: r["actual_duration"] for r in acts},
                                               {r["id"] for r in acts if r["as_built_critical"]})
    names = {r["id"]: r["name"] for r in sched["activities_table"]}
    weather_delta = pue_full_act - c["design_pue"]
    load_delta = pue_y1_plan_load - c["design_pue"]
    energy_mainly_load = abs(load_delta) >= abs(weather_delta)
    out = {
        "city": city, "plan_weather_year": feas["weather_year"], "actual_weather_year": ACTUAL_YEAR,
        "stand_ins": {"cost_and_schedule": "synthetic ledger", "weather": "real GHCNh",
                      "utilisation": "stress case from real benchmarks V2 and G2"},
        "cost": {"plan_rmb_m": sel["capex_rmb_m"], "actual_rmb_m": fin["final_cost_rmb_m"],
                 "variance_pct": posteval.pct(fin["final_cost_rmb_m"], sel["capex_rmb_m"]),
                 "by_account": accv, "worst_account": w_acc, "worst_account_pct": w_pct},
        "schedule": {"plan_days": sched["baseline_finish_days"], "p80_days": sched["monte_carlo"]["p80"],
                     "actual_days": fin["actual_finish_days"], "variance_days": fin["schedule_variance_days"],
                     "variance_pct": posteval.pct(fin["actual_finish_days"], sched["baseline_finish_days"]),
                     "beyond_p80": fin["actual_finish_days"] > sched["monte_carlo"]["p80"],
                     "largest_overrun_activity": slip_id, "largest_overrun_days": slip_d,
                     "as_built_critical_path": ctrl["as_built_critical_path"],
                     "as_built_path_differs_from_baseline": ctrl["as_built_critical_path"] != sched["critical_path"]},
        "pue": {"design_plan_year": c["design_pue"], "full_load_actual_year": pue_full_act,
                "weather_effect": weather_delta, "load_effect_year1_plan": load_delta,
                "operating_plan": c["operating_pue"], "operating_plan_year1": pue_y1_plan_load,
                "operating_actual_year1": pue_y1,
                "operating_actual_steady": pue_st, "limit": c["policy_limit"],
                "steady_meets_limit": pue_st <= c["policy_limit"],
                "year1_meets_limit": max(pue_y1, pue_y1_plan_load) <= c["policy_limit"]},
        "utilisation": {"plan_ramp": ramp_plan.tolist(), "actual_ramp": ramp_act.tolist(),
                        "start_delay_months": delay_m, "move_in_months_actual": movein_high},
        "npv": {"plan_rmb_m": ev_plan["npv"], "actual_rmb_m": ev_act["npv"],
                "plan_irr": ev_plan["irr"], "actual_irr": ev_act["irr"]},
        "capability": {"it_mw": design.it_design_kw / 1000.0, "rules_passed": rev["rules_total"] - rev["base"]["failed"],
                       "rules_total": rev["rules_total"], "ist_passed": comm["ist_base_passed"],
                       "ist_total": comm["ist_total"]},
    }
    f = {
        "city_en": c["city_en"], "city_zh": c["city_zh"], "station": c["station"],
        "wx_year_actual": str(ACTUAL_YEAR), "wx_year_plan": str(feas["weather_year"]),
        "util_low_src": "V2", "movein_src": "G2", "posteval_doc": POSTEVAL_DOC, "p80_label": "P80",
        "it_mw": f"{design.it_design_kw / 1000.0:.0f}", "capex_plan": f"{sel['capex_rmb_m']:.1f}",
        "dur_plan": f"{sched['baseline_finish_days']:.0f}", "dur_p80": f"{sched['monte_carlo']['p80']:.0f}",
        "pue_design": f"{c['design_pue']:.3f}", "pue_limit": f"{c['policy_limit']}", "pue_src": c["policy_source"],
        "npv_plan": f"{ev_plan['npv']:.1f}", "irr_plan": f"{100 * ev_plan['irr']:.1f}",
        "cost_actual": f"{fin['final_cost_rmb_m']:.1f}", "cost_var_pct": f"{out['cost']['variance_pct']:.1f}",
        "worst_account": w_acc, "worst_account_zh": ZH_ACCOUNTS[w_acc], "worst_account_pct": f"{w_pct:.1f}",
        "dur_actual": f"{fin['actual_finish_days']:.0f}", "dur_var_days": f"{fin['schedule_variance_days']:.0f}",
        "dur_var_pct": f"{out['schedule']['variance_pct']:.1f}",
        "p80_position": "beyond" if out["schedule"]["beyond_p80"] else "within",
        "p80_position_zh": "超出" if out["schedule"]["beyond_p80"] else "未超出",
        "slip_activity": f"{slip_id} {names[slip_id]}", "slip_days": f"{slip_d:.0f}",
        "lots_fpr": f"{100 * fin['lots_first_pass_rate']:.1f}", "lots_total": str(fin["lots_total"]),
        "issues_total": str(fin["issues_total"]),
        "pue_full_actual": f"{pue_full_act:.3f}", "pue_weather_delta": f"{weather_delta:+.3f}",
        "pue_op_plan": f"{c['operating_pue']:.3f}", "load_plan": f"{100 * feas['operating_load']:.1f}",
        "pue_op_y1": f"{pue_y1:.3f}", "load_y1": f"{100 * load_y1:.1f}",
        "pue_op_steady": f"{pue_st:.3f}", "load_steady": f"{100 * load_st:.1f}",
        "util_plan_y1": f"{100 * ramp_plan[0]:.1f}", "util_plan_steady": f"{100 * bm['utilisation']['base']:.1f}",
        "util_act_y1": f"{100 * ramp_act[0]:.1f}", "util_act_steady": f"{100 * util_low:.1f}",
        "movein_act": f"{movein_high:.0f}", "delay_months": f"{delay_m:.1f}",
        "npv_actual": f"{ev_act['npv']:.1f}", "irr_actual": f"{100 * ev_act['irr']:.1f}",
        "pue_verdict": "meets" if out["pue"]["steady_meets_limit"] else "exceeds",
        "pue_verdict_zh": "满足" if out["pue"]["steady_meets_limit"] else "超出",
        "pue_op_y1_plan": f"{pue_y1_plan_load:.3f}",
        "pue_y1_verdict": "meets" if out["pue"]["year1_meets_limit"] else "exceeds",
        "pue_y1_verdict_zh": "满足" if out["pue"]["year1_meets_limit"] else "超出",
        "rules_passed": str(out["capability"]["rules_passed"]), "rules_total": str(rev["rules_total"]),
        "ist_passed": str(comm["ist_base_passed"]), "ist_total": str(comm["ist_total"]),
        "util_floor": f"{100 * bm['policy_utilisation_floor']:.0f}",
        "util_vs_floor": "above" if util_low >= bm["policy_utilisation_floor"] else "below",
        "util_vs_floor_zh": "高于" if util_low >= bm["policy_utilisation_floor"] else "低于",
        "energy_conclusion_en": ("the gap between design PUE and first-year PUE comes mainly from part load, "
                                 "not from the weather year; bring electrical and cooling plant into service in phases"
                                 if energy_mainly_load else
                                 "the gap between design PUE and operating PUE comes mainly from the weather year; "
                                 "state PUE targets with a weather-year range"),
        "energy_conclusion_zh": ("设计 PUE 与运营首年 PUE 的差距主要来自低负载而非气象年份，供配电与制冷设备宜分期投运"
                                 if energy_mainly_load else
                                 "设计 PUE 与运营 PUE 的差距主要来自气象年份，PUE 目标应给出气象年区间"),
    }
    out["energy_gap_mainly_from_load"] = energy_mainly_load
    checks = {}
    for lang in ("en", "zh"):
        tpl = (ROOT / "templates" / f"post_evaluation_{lang}.md").read_text(encoding="utf-8")
        f_lang = {k: f[k] for k in report.placeholders(tpl)}
        text = report.render(tpl, f_lang)
        chk = report.verify(text, f_lang, f_lang)
        if not chk["ok"]:
            raise SystemExit(f"post-evaluation report check failed ({lang}): {chk}")
        write_text(ROOT / "reports" / f"post_evaluation_{lang}.md", text)
        checks[lang] = chk
    out["facts"] = f
    out["report_checks"] = checks
    dump_json(ROOT / "results" / "posteval.json", out)
    print({k: out[k] for k in ("cost", "schedule", "pue", "npv")})
    return 0


if __name__ == "__main__":
    sys.exit(main())
