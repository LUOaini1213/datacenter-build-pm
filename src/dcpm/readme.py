"""Build README.md from results/*.json.

Rule: prose in this file contains no digits of its own. Every number in the
README is formatted from a value in results/*.json (or copied from a string
stored there), and tests/test_readme.py checks that.
"""
from __future__ import annotations

import json
from pathlib import Path

FIRST_LINE = ("This is a personal desk study on public information and a hypothetical site, "
              "not a real project or design.")


def load_results(results_dir) -> dict:
    return {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in sorted(Path(results_dir).glob("*.json"))}


def n(v, d=0):
    return f"{v:,.{d}f}"


def pc(v, d=1):
    return f"{100 * v:.{d}f} %"


def table(header, rows):
    out = ["| " + " | ".join(header) + " |", "|" + "|".join(["---"] * len(header)) + "|"]
    out += ["| " + " | ".join(str(c) for c in r) + " |" for r in rows]
    return "\n".join(out)


def _mutation(R):
    m = R.get("mutation")
    if not m or "first_run" not in m:
        return "Mutation testing has not been run yet (`scripts/mutation_test.py`)."
    f = m["first_run"]
    text = (f"Mutation testing (`scripts/mutation_test.py`): a seeded sample of AST mutants from {m['modules']} "
            f"modules, scored only after a control mutant was killed. First run: {f['killed']} of {f['mutants']} "
            f"killed with {f['tests_collected']} tests.")
    l = m.get("final_run")
    if not l:
        return text + " The final run after adding tests for the survivors has not been recorded yet."
    text += (f" Final run after adding tests aimed at the survivors: {l['killed']} of {l['mutants']} killed with "
             f"{l['tests_collected']} tests")
    if l["survived"]:
        text += (f"; of the {l['survived']} remaining survivors, {l['survivors_judged_equivalent']} are judged "
                 f"equivalent with a written reason and {l['survivors_unexplained']} are unexplained "
                 "(all listed in `results/mutation.json`)")
    return text + "."


def change_section(a, C, W, PL, MU):
    """Change matrix, full analysis and recovery (all events simulated)."""
    rt, rs, hc = C["rule_of_thumb"], C["recovery_summary"], C["hand_example"]
    top = C["full_analysis"]
    a("### Change matrix and schedule impact (simulated events)")
    a("")
    a(f"What does one change do to the finish date? I wrote {C['events_total']} simulated change and delay events, added each one "
      f"to the {C['no_event']['activities']}-activity plan and recalculated the critical path. {C['events_absorbed']} events are "
      f"absorbed (no change to the finish date) and {C['events_that_move_finish']} move the finish date. Float means the days a task can slip before the finish "
      "date moves.")
    a("")
    a(table(["Event", "Day", "What happened", "Type", "Responsible", "Float before", "Float used", "Days added to completion"],
            [[x["id"], x["day"], x["title"], x["type"], x["responsible"], n(x["float_before"]), n(x["float_used"]),
              n(x["completion_days"], 1)] for x in C["events"]]))
    a("")
    a(f"The days must not be summed: all events together add {n(C['all_together_days'], 1)} days, not "
      f"{n(C['sum_of_single_results_days'], 1)}, because they share the same path. An event with zero float before can still add "
      "nothing, when its extra work ends before the held activity was due to start. The cause and "
      "the affected activities of each event are in the workbook.")
    a("")
    a("The three largest events in full, with two ways to win days back, each on its own:")
    a("")
    rows = []
    for f in top:
        o, v = f["recovery"]["overtime"], f["recovery"]["overlap"]
        rows.append([f["id"], f["finish_before_date"], f["finish_after_date"], n(f["days_added"], 1),
                     n(o["days_won_back"], 1), n(o["labour_cost_rmb"]), n(v["days_won_back"], 1), n(v["labour_cost_rmb"])])
    a(table(["Event", "Finish before", "Finish after", "Days added", "Overtime wins back, days", "Labour cost, RMB",
             "Overlapping work wins back, days", "Labour cost, RMB"], rows))
    a("")
    hi, ef = C["recovery_checks"]["overlap_loss_high"]["days_won_back"], C["recovery_checks"]["overtime_efficiency_high"]["days_won_back"]
    big = top[0]["id"]
    a(f"- **{big} is not fully recovered by either measure.** The longest added step is {n(max(s['days'] for s in top[0]['steps']))} days "
      "in a factory, which neither measure touches. Only the held activity and the work after it can still win days back.")
    a(f"- **Overlap wins back at least as much here, on assumed rates.** With twice the overlap loss it wins back {n(hi[big]['overlap'], 1)} "
      f"instead of {n(top[0]['recovery']['overlap']['days_won_back'], 1)} days for {big}; with more efficient overtime, overtime wins back "
      f"{n(ef[big]['overtime'], 1)}. Each change alone keeps the order for {big}; both together put overtime slightly ahead.")
    late = next(f for f in top if f["recovery"]["overlap"]["labour_cost_rmb"] > f["cheapest_overlap"]["labour_cost_rmb"] + 1)
    a(f"- **The labour cost is an estimate, not the lowest possible.** It leaves out site overheads and rework material. The program "
      f"adds one measure at a time; trying all {late['cheapest_overlap']['sets_tried']} sets of overlaps for {late['id']} finds the same days for RMB "
      f"{n(late['cheapest_overlap']['labour_cost_rmb'])} instead of {n(late['recovery']['overlap']['labour_cost_rmb'])}.")
    a(f"- **The rule of thumb is not enough.** \"Extra days minus float\" gives the network's answer for {rt['same_as_network']} of "
      f"{C['events_total']} events and too many days for the other {rt['different']}, by up to {n(rt['largest_error_days'])}. It "
      "ignores work that runs in parallel.")
    a("")
    a("![Plan before and after the largest event](figures/change_gantt.png)")
    a("")
    pu = PL["progress_update"]
    a(f"**Checks.** With no event the plan is still {C['no_event']['activities']} activities and {n(C['no_event']['finish_days'])} days. A small "
      f"network worked by hand (finish day {n(hc['finish_before'])}, then {n(hc['finish_after'])}) gives the same answer. {W['program']} "
      f"recalculated all {n(W['formulas'])} formulas of the workbook; {W['different_from_python']} differ from Python, also after a "
      f"step length or the notice period was changed. A script loaded the exported plan with the scheduling code of {PL['program']} (free planning software), without opening its window: "
      f"{PL['activities']} activities, {PL['critical_activities']} critical, every finish time equal to the minute. {MU['caught']} of "
      f"{MU['mutants']} faults planted in the new code are caught by the tests; the first run caught "
      f"{MU['first_run']['caught']} of {MU['first_run']['mutants']}, and tests were added for the gaps (`results/mutation_change.json`).")
    a("")
    a(f"**Method.** {C['method']['name'].capitalize()} ([{C['method']['reference']}]({C['method']['url']})). The plan is assumed to run "
      "to plan until the event; a full time impact analysis would first update it with real progress. Rules and pass criteria were "
      "written before the code: [docs/design-change-impact.md](docs/design-change-impact.md).")
    a("")
    a("**Files.** `change_control/change_impact.xlsx` (live formulas, yellow cells can be changed), `change_control/change_impact.pdf` "
      "(one page), `change_control/baseline.xml` (Microsoft Project XML). Saving a baseline and entering progress by hand in "
      "ProjectLibre is a separate exercise that is not done yet: [docs/projectlibre-steps.md](docs/projectlibre-steps.md).")
    a("")


def build(R: dict) -> str:
    V, F, W = R["validation"], R["feasibility"], R["weather"]
    RV, CM, S, C, P, B, M = (R["review"], R["commissioning"], R["schedule"], R["control"], R["posteval"],
                             R["benchmarks"], R["meta"])
    CI, rs = R["change_impact"], R["change_impact"]["recovery_summary"]
    sel_key = F["selected_city"]
    sel, city = F["selected"], F["cities"][sel_key]
    sp = V["splits"]
    cal, th, sh = sp["calibration"]["model"], sp["temporal_holdout"]["model"], sp["spatial_holdout"]["model"]
    D = F["design"]
    bd = B["derived"]
    mc = sel["monte_carlo"]
    L = []
    a = L.append
    a(FIRST_LINE)
    a("")
    a("# datacenter-build-pm")
    a("")
    a(f"A reproducible walk through the owner-side lifecycle of a hypothetical {n(D['it_design_kw'] / 1000)} MW (IT) "
      "AI computing data centre in China: needs and feasibility, design review, schedule and investment control, "
      "acceptance and post-evaluation. Inputs are real public data wherever such data exists; the weekly "
      "construction ledger is synthetic because real ledgers are confidential, and it is labelled as such everywhere.")
    a("")
    a("| Lifecycle step | What the repo does | Where |")
    a("|---|---|---|")
    a("| Needs and feasibility | energy model tested against published PUE, city comparison on real weather, "
      "policy check, NPV / IRR / payback, tornado, Monte Carlo, breakevens | `scripts/validate_google.py`, "
      "`scripts/run_feasibility.py` |")
    a("| Design review record | checklist encoded as rules, single-point-of-failure search on a one-line topology, "
      "base and deliberately flawed design | `scripts/run_review.py` |")
    a("| Ledger, schedule, investment control | WBS, CPM, resource histogram, schedule risk, earned value, CSV ledger, "
      "bilingual weekly report | `scripts/run_control.py` |")
    a("| Change control | change matrix of simulated events, days added to the finish date, two ways to win days back, "
      "plan export for project software | `scripts/run_change_impact.py`, `change_control/` |")
    a("| Acceptance and post-evaluation | commissioning checklist, integrated-systems-test desk check, "
      "post-evaluation report | `scripts/run_review.py`, `scripts/run_posteval.py` |")
    a("")
    a("## Headline results")
    a("")
    a(table(["Result", "Value", "Source file"], [
        ["Energy model error on held-out Google campuses (mean absolute error of quarterly PUE)",
         f"{n(sh['mae'], 3)} on {sh['n']} campus-quarters at campuses never used for fitting; {n(th['mae'], 3)} on "
         f"{th['n']} later quarters of the fitted campuses. Predicting one constant gives "
         f"{n(sp['spatial_holdout']['constant_baseline']['mae'], 3)} and "
         f"{n(sp['temporal_holdout']['constant_baseline']['mae'], 3)}", "`results/validation.json`"],
        [f"Design PUE at the selected site ({city['city_en']}, {F['weather_year']} weather)",
         f"{n(city['design_pue'], 3)} against the national hub-node limit of {city['policy_limit']}",
         "`results/feasibility.json`"],
        ["Chiller-free hours of the chilled-water loop at the selected site",
         f"{n(city['economiser_hours']['chw_full_free_h'])} of {n(city['economiser_hours']['hours'])} hours",
         "`results/feasibility.json`"],
        ["Feasibility at benchmark inputs",
         f"NPV {n(sel['npv_rmb_m'], 1)} RMB million, IRR {pc(sel['irr'])}, breakeven utilisation "
         f"{pc(sel['breakeven_utilisation'])}, probability of negative NPV {pc(mc['prob_npv_negative'])}",
         "`results/feasibility.json`"],
        ["Schedule", f"{S['activities']} activities; baseline {n(S['baseline_finish_days'])} days, "
         f"P50 {n(S['monte_carlo']['p50'])}, P80 {n(S['monte_carlo']['p80'])}", "`results/schedule.json`"],
        ["Change matrix (simulated events)", f"{CI['events_total']} events: {CI['events_absorbed']} absorbed, "
         f"{CI['events_that_move_finish']} move the finish date; the three largest add "
         f"{n(CI['third_largest_days'], 1)} to {n(CI['largest_days'], 1)} days", "`results/change_impact.json`"],
        ["Design review", f"{RV['rules_total']} rules; base design fails {RV['base']['failed']}, "
         f"flawed design fails {RV['flawed']['failed']}", "`results/review.json`"],
        [f"Earned value at week {C['status_week']} (synthetic ledger)",
         f"SPI {n(C['status']['spi'], 2)}, CPI {n(C['status']['cpi'], 2)}, EAC {n(C['status']['eac'], 1)} against "
         f"BAC {n(C['bac_rmb_m'], 1)} RMB million", "`results/control.json`"],
        ["Post-evaluation", f"cost {n(P['cost']['variance_pct'], 1)} % and {n(P['schedule']['variance_days'])} days "
         f"over plan (synthetic); modelled first-year PUE {n(P['pue']['operating_plan_year1'], 3)} at the planned "
         f"move-in and {n(P['pue']['operating_actual_year1'], 3)} in a slow move-in stress case, both above the "
         f"{P['pue']['limit']} limit that the full-load design value {n(P['pue']['design_plan_year'], 3)} meets",
         "`results/posteval.json`"],
    ]))
    a("")
    a("The feasibility result is not flattering and is reported as computed: at the benchmark rent and the median "
      "benchmark capex the project earns slightly less than the assumed discount rate.")
    a("")
    eq = F["equal_tariff_check"]
    bus = RV["generator_bus_loss_in_outage"]
    a("Main limits: the energy model beats a constant only narrowly. Electricity tariffs are assumed, one rent "
      f"is used for every city, and with one tariff everywhere the same rule picks {F['cities'][eq['selected_city']]['city_en']} "
      f"instead, by a very small margin (section A3). {RV['rule_basis_counts']['assumption']} of the {RV['rules_total']} review rules are my own assumptions, "
      "because the national design code could not be opened from an official source. The single-point-of-failure rules "
      "test connection only: losing a generator bus in a utility outage would leave too little capacity (section B). "
      "The construction ledger is synthetic.")
    a("")
    a("## What is real, what is calibrated, what is synthetic")
    a("")
    cov = W["coverage_all"]
    a(table(["Input", "Status", "Source"], [
        ["Hourly weather for the candidate cities and the validation campuses",
         f"**Real** - NOAA GHCNh station observations, {W['station_years']} station-years, "
         f"{pc(cov['observed_share'])} of hours observed, the rest gap-filled and flagged",
         "`data/raw_manifest.json` (hash of every raw file), `scripts/fetch_weather.py`"],
        ["Per-campus quarterly PUE used for validation", f"**Real** - {V['points_total']} campus-quarters of PUE published by Google",
         "`data/derived/google_pue_quarterly.csv` (figures only)"],
        ["Policy PUE limits and utilisation floor", "**Real** - quoted from the official text", "benchmark rows P1 to P3 (P4 to P6 are context from news reports on government sites)"],
        ["Capex per MW, rent, utilisation, move-in period, construction period",
         "**Real or derived from real** - operator filings, government approvals, public tenders",
         f"`config/benchmarks.csv` ({B['rows_with_source']} sourced rows, {B['rows_derived']} derived rows)"],
        ["Plant behaviour of the validation archetype (approach offset, chiller efficiency, proportional overhead)",
         "**Calibrated** to the published PUE of the calibration campuses", "`results/validation.json`"],
        ["Activity durations", "**Calibrated** - one scale factor so the CPM finish equals the median public "
         "construction period", "`results/schedule.json`"],
        ["Rack mix, redundancy, temperatures, loss coefficients, capex split by system, tariffs, discount rate, "
         "draw factor, review limits, IST pass criteria", "**Assumption** - labelled one by one",
         "`config/assumptions.json`"],
        ["Weekly progress, cost, inspection lots, issue log", "**Synthetic** - seeded generator, because real "
         "construction ledgers are confidential", "`src/dcpm/progress.py`, `ledger/`"],
        ["Change and delay events, added days, recovery rates", "**Synthetic and assumption** - written by the author",
         "`config/change_events.json`"],
        ["Utilisation in the post-evaluation", "**Stress case built from real benchmarks**, not observed",
         "`results/posteval.json`"],
    ]))
    a("")
    a("## A. Needs and feasibility")
    a("")
    a("### A1. Does the energy model reproduce real PUE?")
    a("")
    cc = V["campus_counts"]
    a(f"Before using the model on Chinese cities it was run on {cc['total']} Google campuses with real hourly weather "
      f"from the nearest GHCNh station, quarter by quarter for {V['design']['period']}. Three plant parameters were "
      f"fitted on {cc['calibration']} campuses using only their first year ({cal['n']} points); the second year of "
      f"those campuses and all quarters of {cc['holdout']} other campuses were held out. The split and the objective "
      "were written down in `scripts/validate_google.py` before the hold-out sets were scored; the script and the "
      "scores entered the repository in the same commit, so its history cannot prove that order.")
    a("")
    rows = []
    names = {"calibration": "Calibration", "temporal_holdout": "Temporal hold-out", "spatial_holdout": "Spatial hold-out"}
    for k in ("calibration", "temporal_holdout", "spatial_holdout"):
        m, c0, ap = sp[k]["model"], sp[k]["constant_baseline"], sp[k]["apriori_model"]
        pers = sp[k].get("persistence_baseline")
        rows.append([names[k], m["n"], n(m["mae"], 4), n(m["bias"], 4), f"{n(m['max_abs'], 3)} ({m['max_abs_point']})",
                     n(ap["mae"], 4), n(c0["mae"], 4), n(pers["mae"], 4) if pers else "n/a"])
    a(table(["Split", "Points", "Model MAE", "Mean error", "Worst point", "Uncalibrated model MAE",
             "Constant baseline MAE", "Same-quarter-last-year MAE"], rows))
    a("")
    a("![Model against published PUE](figures/validation_scatter.png)")
    a("")
    wh = V["worst_holdout_campus"]
    se = V["seasonal_mean_error_by_quarter"]["spatial_holdout"]
    a("Where the model fails, stated plainly:")
    a("")
    a(f"- **It barely beats a constant.** On the spatial hold-out the model's error is {n(sh['mae'], 4)} against "
      f"{n(sp['spatial_holdout']['constant_baseline']['mae'], 4)} for predicting one fleet-wide number. Published "
      f"PUE is rounded to {V['design']['published_pue_resolution']}, and campus-specific design differences that the "
      "model cannot see are larger than the weather signal.")
    a(f"- **It is worse than last year's value for a known campus.** On the temporal hold-out, repeating the same "
      f"quarter of the previous year gives {n(sp['temporal_holdout']['persistence_baseline']['mae'], 4)}; the model "
      f"gives {n(th['mae'], 4)}.")
    a(f"- **It under-predicts the summer rise.** Mean seasonal swing across campuses is "
      f"{n(V['seasonal_amplitude_mean_actual'], 3)} in the published data and {n(V['seasonal_amplitude_mean_model'], 3)} "
      f"in the model; the spatial hold-out error by quarter is {n(se['Q1'], 3)}, {n(se['Q2'], 3)}, {n(se['Q3'], 3)}, "
      f"{n(se['Q4'], 3)}.")
    a(f"- **Worst held-out campus:** {wh['campus']} (mean absolute error {n(wh['mae'], 3)}, mean error "
      f"{n(wh['bias'], 3)}). Campuses flagged by the failure rule (mean absolute error above "
      f"{V['failure_rule']['mae_above']} or absolute mean error above {V['failure_rule']['abs_bias_above']}): "
      f"{'; '.join(V['failures'])}. One of them published a single quarter far above its other quarters, which no "
      "weather model can follow.")
    nr = V["near_optimal_range"]
    a(f"- **The chiller efficiency is weakly identified.** Any value between {nr['chiller_carnot_eff'][0]} and "
      f"{nr['chiller_carnot_eff'][1]} is within five percent of the best fit, and the upper value is the edge of "
      "the search grid.")
    a("- **One expected failure did not happen.** Hamina is cooled with sea water, which the model does not "
      "represent, yet its error is small. In a cold climate the model simply predicts a flat PUE near the fitted "
      "constant, so that agreement is not evidence of skill.")
    a("")
    a(f"What is carried over to the Chinese design is therefore modest: the fitted chiller efficiency "
      f"({V['calibrated']['chiller_carnot_eff']}) and, more importantly, an error band - the spatial hold-out mean "
      f"absolute error of {n(F['pue_uncertainty_band'], 3)} is added to the design PUE before it is compared with a "
      "policy limit, and the hold-out root-mean-square error is one bar of the tornado. The fitted approach offset "
      "describes Google's plants, not the hypothetical design, and is not applied to it.")
    a("")
    wb = W["wetbulb_check_all"]
    a(f"Supporting checks: the wet-bulb solver agrees with NOAA's own derived wet bulb to a mean absolute difference "
      f"of {n(wb['mean_abs_diff_k'], 2)} K over {n(wb['n'])} observed hours, and the bin method differs from an "
      f"hour-by-hour run by at most {n(W['bin_vs_hourly_pue_max_abs_diff'], 4)} PUE (`results/weather.json`).")
    a("")
    a("### A2. Hypothetical design (all assumptions)")
    a("")
    a(f"{D['liquid_racks']} direct-liquid-cooled racks at {D['liquid_rack_kw']} kW and {n(D['air_racks'])} air-cooled "
      f"racks at {D['air_rack_kw']} kW ({n(D['liquid_it_kw'] / 1000)} MW and {n(D['air_it_kw'] / 1000)} MW, "
      f"{n(D['standard_racks_2_5kw'])} standard racks at the conversion used in the public approvals). Power: two "
      "utility feeders, two independent UPS systems each sized for the IT load, generators and chillers with one "
      f"spare unit. Chilled water {D['chws_c']} / {D['chwr_c']} deg C for the air-cooled halls with tower free "
      f"cooling; facility water {D['fws_c']} / {D['fwr_c']} deg C for the liquid loop with dry coolers, evaporative "
      "assist and trim chillers. The air-rack density follows the public approvals (benchmark rows C1, C2, C4, C5 and C7); the "
      "liquid-rack density is my assumption.")
    a("")
    a("### A3. Candidate cities on real weather")
    a("")
    rows = []
    for k, c in F["cities"].items():
        st = W["stations"][f"{c['ghcnh_id']}_{F['weather_year']}"]["coverage"]
        e = c["economiser_hours"]
        rows.append([c["city_en"], "yes" if c["hub_node"] else "no", c["station"], pc(st["observed_share"], 0),
                     n(e["chw_full_free_h"]), n(e["chw_mechanical_h"]), n(e["liquid_trim_chiller_h"]),
                     n(c["design_pue"], 3), n(c["operating_pue"], 3), f"{c['policy_limit']} ({c['policy_verdict']})",
                     n(c["tariff_rmb_kwh"], 2), n(c["npv_rmb_m"], 1), n(c["breakeven_rent_rmb_kw_month"])])
    a(table(["City", "Hub-node cluster", "Weather station", "Hours observed", "Chiller-free h", "Chiller-only h",
             "Liquid-loop trim-chiller h", "Design PUE", "Operating PUE", "Policy limit", "Tariff RMB/kWh (assumed)",
             "NPV RMB m", "Breakeven rent RMB/kW-month"], rows))
    a("")
    t = F["thresholds"]
    a(f"Economiser thresholds follow from the design temperatures: the chilled-water loop needs no chiller below a "
      f"wet bulb of {t['chw_full_free_max_twb_c']} deg C and no free cooling is possible above "
      f"{t['chw_partial_free_max_twb_c']} deg C; the liquid loop runs on dry coolers below a dry bulb of "
      f"{t['liquid_dry_max_tdb_c']} deg C and needs trim chillers above a wet bulb of {t['liquid_trim_min_twb_c']} "
      "deg C. Stations with a low share of observed hours report every three hours; the hours in between are "
      "interpolated.")
    a("")
    a("![City comparison](figures/city_pue.png)")
    a("")
    p1 = next(r for r in B["rows"] if r["id"] == "P1")
    p2 = next(r for r in B["rows"] if r["id"] == "P2")
    doc_no = p1["source_title"].split(" ")[-1]
    a(f"Policy check. The limits are quoted from 《数据中心绿色低碳发展专项行动计划》 ({doc_no}, "
      f"{p1['issuer']}, dated {p1['published']}, [official attachment]({p1['url']}), retrieved {p1['retrieved']}): "
      f"{p1['metric']}: {p1['value']}; {p2['metric']}: {p2['value']}. Every "
      "candidate passes at its full-load design PUE including the error band; part load in the first years is worse "
      "(section D). "
      f"For context, approved design PUE ceilings in the benchmark table range from "
      f"{min(bd['design_pue_approvals'].values())} to {max(bd['design_pue_approvals'].values())}, and two operators "
      f"report fleet operating PUE of {bd['operating_pue_reports']['G9']} and {bd['operating_pue_reports']['V6']}; the "
      "modelled design values sit below the operator averages, as a new liquid-cooled design in a cool dry climate should, "
      "but they are model outputs, not measurements.")
    a("")
    a(f"Selection rule (fixed in the script): {F['selection_rule']}. Result: **{city['city_en']}**. The ranking is "
      "driven by the assumed tariffs and by one rent for all cities; neither is verified per city. With the selected "
      f"city's tariff of {n(eq['tariff_rmb_kwh'], 2)} RMB/kWh applied to every hub city, the breakeven rent is "
      f"{n(eq['breakeven_rent_rmb_kw_month'][sel_key], 1)} here and "
      f"{n(eq['breakeven_rent_rmb_kw_month'][eq['selected_city']], 1)} RMB per kW-month in "
      f"{F['cities'][eq['selected_city']]['city_en']}, so the rule would pick the latter.")
    a("")
    a("### A4. Investment, returns and risk at the selected site")
    a("")
    cap = bd["capex_rmb_m_per_mw"]
    a(f"- Capex {n(cap['base'], 1)} RMB million per MW of IT (low {n(cap['low'], 1)}, high {n(cap['high'], 1)}): three "
      f"values derived from public disclosures (rows V4, C8, G6), total {n(sel['capex_rmb_m'], 1)} RMB million.")
    a(f"- Rent {n(sel['rent_rmb_kw_month'])} RMB per kW-month with power bundled, derived from a listed operator's "
      "colocation revenue and utilised capacity (row G7).")
    u = bd["utilisation"]
    a(f"- Steady utilisation {pc(u['base'])} (low {pc(u['low'])}, high {pc(u['high'], 0)}), move-in over "
      f"{n(bd['move_in_months']['base'])} months (rows G1, V2, R1, G2).")
    a("")
    rows = [[k.replace("_", " "), pc(v["share"], 0), n(v["low"], 1), n(v["base"], 1), n(v["high"], 1)]
            for k, v in sel["capex_by_system"].items()]
    a(table(["System", "Share (assumed)", "Low", "Base", "High"], rows))
    a("")
    a(f"Result: NPV {n(sel['npv_rmb_m'], 1)} RMB million, IRR {pc(sel['irr'])}, static payback "
      f"{n(sel['payback_years'], 1)} years from the start of construction. NPV is zero at a steady utilisation of "
      f"{pc(sel['breakeven_utilisation'])} or a rent of {n(sel['breakeven_rent_rmb_kw_month'])} RMB per kW-month "
      f"({n(sel['rent_gap_pct'], 1)} % above the benchmark). Seeded Monte Carlo ({n(mc['n'])} trials, seed "
      f"{mc['seed']}): P10 {n(mc['npv_p10'], 1)}, P50 {n(mc['npv_p50'], 1)}, P90 {n(mc['npv_p90'], 1)} RMB million, "
      f"probability of a negative NPV {pc(mc['prob_npv_negative'])}. The median is above the base case because "
      "two benchmark ranges are skewed in the project's favour, capex towards low values and utilisation towards high "
      "ones (first and third rows of the tornado table).")
    a("")
    a(table(["Tornado input (first / second value)", "NPV at first value", "NPV at second value", "Swing"],
            [[r["label"], n(r["npv_low"], 1), n(r["npv_high"], 1), n(r["swing"], 1)] for r in sel["tornado"]]))
    a("")
    a("![Tornado](figures/tornado.png)")
    a("")
    a("### A5. Benchmark table")
    a("")
    a("Every row was opened and the figure read from the source; derived rows give their formula. Retrieval date for "
      f"all rows: {B['rows'][0]['retrieved']}. Full detail with page references: `config/benchmarks.csv`.")
    a("")
    rows = []
    for r in B["rows"]:
        src = f"[{r['issuer']}]({r['url']}), {r['published']}" if r["url"] else f"derived: {r['derived_from']}"
        rows.append([r["id"], r["entity"], r["metric"], f"{r['value']} {r['unit']}", src, r["used_for"]])
    a(table(["Id", "Project or entity", "Metric", "Value", "Source", "Used for"], rows))
    a("")
    a("## B. Design review record")
    a("")
    bc = RV["rule_basis_counts"]
    a(f"{RV['rules_total']} rules; {bc['verified']} rest on verified official text, {bc['assumption']} on the "
      "project's own design basis and are labelled as assumptions (the clause text of the national design code "
      "could not be opened from an official source, see `docs/sources.md`). The base design passes all rules; the "
      f"flawed design fails {RV['flawed']['failed']}. Each rule is also failed on its own by a single-fault variant "
      "of the base design (`results/review.json`, tested in `tests/test_review_commissioning.py`). The utilisation "
      "floor in the last rule is a national aggregate target that I apply to one project as a planning check; "
      "the policy text does not set it per project.")
    a("")
    a("The two single-point-of-failure rules test whether a load is still connected, not whether enough capacity is "
      f"left. The base design has a capacity gap they do not see: if one generator bus is lost during a utility outage, "
      f"{bus['sets_left']} sets with {n(bus['capacity_left_kw'])} kW remain, less than the {n(bus['it_design_kw'])} kW IT "
      f"load and the {n(bus['facility_peak_kw'])} kW facility peak.")
    a("")
    fl = {r["rule"]: r for r in RV["flawed"]["records"]}
    rows = [[r["rule"], r["title"], r["requirement"], r["finding"], r["result"], fl[r["rule"]]["finding"],
             fl[r["rule"]]["result"], r["basis"]] for r in RV["base"]["records"]]
    a(table(["Rule", "Check", "Requirement", "Base design finding", "Base", "Flawed design finding", "Flawed", "Basis"],
            rows))
    a("")
    a("## C. Schedule, ledger and investment control")
    a("")
    ci = S["calibration_inputs_days"]
    a(f"- **WBS and CPM.** {S['activities']} activities and {S['relations']} logic links (finish-to-start, "
      "start-to-start, lags) across civil, steel, electrical, mechanical, fire, low-voltage, rack installation and "
      "five commissioning levels (`config/wbs.csv`). The forward and backward pass is cross-checked against "
      "exhaustive path enumeration on random small networks and against an edge-relaxation algorithm on the real "
      "network (the test caught a free-float error for start-to-start links, now fixed).")
    a(f"- **Durations calibrated to public data.** My first-pass durations gave {n(S['raw_finish_days'])} days. The "
      f"public construction periods are {n(ci['T2'])} and {n(ci['T1'])} days in two tenders, {n(ci['V5_midpoint'])} "
      f"days as the midpoint of an operator's stated range and {n(ci['C6_operate_minus_start'])} days implied by a "
      f"municipal notice; their median is {n(S['calibration_target_days'], 1)} days, reached with a scale factor of "
      f"{n(S['duration_scale'], 3)} on all non-fixed durations. The target is not robust: leaving out any one of the "
      f"four moves the median to between {n(S['calibration_leave_one_out_days']['min'])} and "
      f"{n(S['calibration_leave_one_out_days']['max'])} days, and the shortest one is a supervision tender for "
      "machine-room modules plus unbuilt earlier-phase work, not clearly a whole new building.")
    a(f"- **Critical path** ({S['critical_activities']} activities have zero float; driving chain): "
      f"{' > '.join(S['critical_path'])}.")
    smc = S["monte_carlo"]
    a(f"- **Schedule risk.** {n(smc['n'])} seeded trials with three-point durations: P50 {n(smc['p50'])} days, P80 "
      f"{n(smc['p80'])} days, {n(S['p80_minus_baseline_days'])} days of P80 contingency over the baseline. Peak "
      f"labour {n(S['resource_peak_workers'])} workers.")
    a("")
    a("![Schedule](figures/schedule.png)")
    a("")
    st, wf = C["status"], C["weekly_facts"]
    a(f"- **Ledger (synthetic).** `ledger/` holds five CSV files at week {C['status_week']}: schedule, inspection "
      "lots, investment by cost account, issue log and weekly earned value. The generator and all its parameters "
      "are documented in `src/dcpm/progress.py`.")
    a(f"- **Earned value at week {C['status_week']}:** PV {n(st['pv'], 1)}, EV {n(st['ev'], 1)}, AC {n(st['ac'], 1)}; "
      f"SV {n(st['sv'], 1)}, CV {n(st['cv'], 1)}; SPI {n(st['spi'], 2)}, CPI {n(st['cpi'], 2)}; EAC {n(st['eac'], 1)}, "
      f"ETC {n(st['etc'], 1)}, VAC {n(st['vac'], 1)} (RMB million). Flags turn amber below {wf['amber']} and red "
      f"below {wf['red']}.")
    a(f"- **Weekly report** in English and Chinese (`reports/`), rendered from templates that contain no digits; "
      f"{C['report_checks']['en']['facts_checked']} facts are computed twice from the ledger by two code paths and the "
      "rendered text is rejected if any number in it is not one of them.")
    a("")
    a("![S-curves](figures/s_curve.png)")
    a("")
    change_section(a, CI, R["workbook_check"], R["projectlibre_check"], R["mutation_change"])
    a("## D. Acceptance and post-evaluation")
    a("")
    a(f"- **Commissioning checklist:** {CM['checklist_items_total']} items over five levels (factory witness, "
      "installation verification, start-up, functional performance, integrated systems test) in "
      "`config/commissioning.json`. Level names follow common industry usage; items and pass criteria are my own.")
    a(f"- **Integrated-systems-test desk check:** {CM['ist_total']} scenarios (loss of both utility feeds, generator "
      "fails to start, chiller trip, UPS system failure, CDU failure) evaluated on the topology graph and on simple "
      f"energy balances; the base design passes {CM['ist_base_passed']}, the flawed design {CM['ist_flawed_passed']}. "
      "This predicts whether the design can pass; it is not a test record.")
    pu, ut = P["pue"], P["utilisation"]
    a(f"- **Post-evaluation report** in English and Chinese (`reports/`). Its seven headings follow Article "
      f"fourteen of the National Development and Reform Commission's major-project post-evaluation measures "
      f"({P['facts']['posteval_doc']}), which was opened and read; the content is my own. Findings: cost "
      f"{n(P['cost']['variance_pct'], 1)} % over plan and ready for service {n(P['schedule']['variance_days'])} days "
      f"late (both synthetic); the same design on {P['actual_weather_year']} weather gives a full-load PUE of "
      f"{n(pu['full_load_actual_year'], 3)}, so the weather year matters little, while a slow move-in "
      f"({pc(ut['actual_ramp'][0])} average utilisation in the first year) gives a first-year PUE of "
      f"{n(pu['operating_actual_year1'], 3)}, and even the planned move-in gives {n(pu['operating_plan_year1'], 3)}, "
      f"both above the {pu['limit']} limit; steady state returns to {n(pu['operating_actual_steady'], 3)}; re-forecast NPV {n(P['npv']['actual_rmb_m'], 1)} RMB million.")
    a("")
    a("## Reproduce")
    a("")
    a("```")
    a("python -m venv .venv")
    a(".venv/Scripts/python -m pip install -r requirements.txt    # Linux or macOS: .venv/bin/python")
    a(".venv/Scripts/python scripts/run_all.py --from-derived     # rebuilds results, reports, figures, README offline")
    a(".venv/Scripts/python -m pytest")
    a("```")
    a("")
    a("To start from the raw data instead, run `scripts/fetch_weather.py` and `scripts/fetch_google_pue.py` first "
      "(network needed). Weather files are checked against the hashes in `data/raw_manifest.json`; the Google page changes "
      "its bytes without changing its figures, so its figures are compared with the committed table. A mismatch stops "
      "the script and leaves the committed files alone. Then run `scripts/run_all.py`. Raw files are "
      "kept in `data/raw/`, are never executed and are not committed.")
    a("")
    a(f"Tests: {M['tests_collected']} offline tests in {M['test_files']} files (network access is blocked by a "
      "fixture), including hand-calculated cases, a regeneration check of this README and a check that every number "
      "in it is present in `results/`. " + _mutation(R))
    a("")
    a("## Limitations")
    a("")
    for line in (
        "The site, the design and the project are hypothetical. Nothing here is a design, a cost estimate or advice.",
        "The energy model is a bin-method screening model. On held-out campuses it is only slightly better than a "
        "constant and it under-predicts summer peaks; absolute PUE values carry at least the stated error band.",
        "Validation data come from one operator whose plants differ from the hypothetical design (no liquid-cooled "
        "halls are identified in the published figures), so the validation says little about the liquid loop.",
        "Electricity tariffs, the capex split by system, the discount rate, the draw factor and all redundancy "
        "requirements are assumptions. One rent, taken from a portfolio weighted towards first-tier cities, is applied "
        "to every city; western hub rents are probably lower, which would worsen the result.",
        "Capex per MW is derived from annual cash capex divided by capacity added in the same year, or from a "
        "press-level total investment; scope differs between sources (land, IT equipment, acquisitions).",
        "Two of the five Chinese stations report every three hours; intermediate hours are interpolated.",
        "The design-review requirements are a project design basis written by me. The clause text of the national "
        "data-centre design code was not available from an official source and is not quoted.",
        "The ledger, the earned-value figures and the construction outcome in the post-evaluation are synthetic.",
        "The change and delay events are invented and were written by someone who knew the float of the plan, so the share "
        "of events that move the finish date says nothing about real projects. The plan is not updated with progress "
        "before an event is added, and the recovery comparison rests on assumed rates.",
        "The cash-flow model starts operation after two full years, later than the calibrated schedule finishes; the two "
        "are not linked, and the post-evaluation adds the construction delay to the later date.",
        "Financials are pre-tax, in constant prices, with no financing structure and no residual value.",
    ):
        a(f"- {line}")
    a("")
    a("## 中文摘要")
    a("")
    a(f"本仓库是基于公开信息与假设场址的个人桌面研究，不是真实项目或设计。以一座假设的 {n(D['it_design_kw'] / 1000)} MW（IT 负荷）"
      "智算数据中心为对象，按建设单位视角走完全流程：需求与可行性、方案审查、进度与投资管控、验收与后评价。")
    a("")
    a(f"- **真实数据**：NOAA GHCNh 逐时气象（{W['station_years']} 个站年）、Google 公布的分园区季度 PUE（{V['points_total']} 个园区季度）、"
      f"国家政策原文（{doc_no}：新建大型及超大型不高于 {bd['policy_pue_non_hub']}、"
      f"枢纽节点不高于 {bd['policy_pue_hub']}）、上市公司年报与政府节能审查、招标公告共 {B['rows_with_source']} 条基准。")
    a(f"- **模型验证**：能耗模型先在 {cc['calibration']} 个园区的首年数据上标定，再对留出集评分——同园区次年平均绝对误差 {n(th['mae'], 3)}，"
      f"未参与标定的 {cc['holdout']} 个园区 {n(sh['mae'], 3)}；模型仅略优于常数基线、低估夏季峰值，这些失效之处在正文如实列出。")
    a(f"- **可行性**：五个候选城市中按规则选出{city['city_zh']}，设计 PUE {n(city['design_pue'], 3)}（限值 {city['policy_limit']}）；"
      f"基准参数下净现值 {n(sel['npv_rmb_m'], 1)} 百万元、内部收益率 {pc(sel['irr'])}，盈亏平衡上架率 {pc(sel['breakeven_utilisation'])}。")
    a(f"- **方案审查**：{RV['rules_total']} 条规则（含供电与制冷拓扑单点故障搜索），基准方案全部通过，缺陷方案 {RV['flawed']['failed']} 条不通过，每条规则均被证明可以判不合格。")
    a(f"- **进度与投资**：{S['activities']} 项作业的 WBS 与 CPM，工期按公开工期中位数标定为 {n(S['baseline_finish_days'])} 天，"
      f"蒙特卡洛 P80 为 {n(smc['p80'])} 天；台账为**合成数据**，第 {C['status_week']} 周 SPI {n(st['spi'], 2)}、CPI {n(st['cpi'], 2)}；"
      "中英文周报中的每个数字都由代码对照台账核验。")
    a(f"- **变更与工期影响**（**事件全部为模拟**）：{CI['events_total']} 条变更和延误，{CI['events_absorbed']} 条被浮时或等待时间吸收，"
      f"{CI['events_that_move_finish']} 条推迟完工，最大三条推迟 {n(CI['third_largest_days'], 1)} 至 {n(CI['largest_days'], 1)} 天；"
      f"加班可追回 {n(rs['overtime']['min_days'], 1)} 至 {n(rs['overtime']['max_days'], 1)} 天，"
      f"搭接可追回 {n(rs['overlap']['min_days'], 1)} 至 {n(rs['overlap']['max_days'], 1)} 天（效率、返工、工价均为假设）。")
    a(f"- **验收与后评价**：{CM['checklist_items_total']} 项调试清单与 {CM['ist_total']} 个联调场景桌面校核；后评价报告章节结构依据"
      f"{P['facts']['posteval_doc']}第十四条。")
    a(f"- **主要局限**：能耗模型仅略优于常数。电价为假设值，各城市共用同一租金；若各城市电价相同，同一规则会以极小差距改选{F['cities'][eq['selected_city']]['city_zh']}。"
      f"{RV['rules_total']} 条审查规则中 {RV['rule_basis_counts']['assumption']} 条是本人假设，国家标准条文未能从官方渠道取得。单点故障规则只检验连通性，不检验剩余容量："
      f"市电中断时若再失去一段发电机母线，剩余 {n(bus['capacity_left_kw'])} kW，低于 {n(bus['it_design_kw'])} kW 的 IT 负荷。"
      f"运营首年 PUE 模型值为 {n(P['pue']['operating_plan_year1'], 3)}（计划入驻）和 {n(P['pue']['operating_actual_year1'], 3)}（入驻较慢的压力情景），均高于限值 {P['pue']['limit']}。")
    a(f"- **工程质量**：{M['tests_collected']} 个离线测试；变异测试结果见正文。各项假设逐条登记在 `config/assumptions.json`。")
    a("")
    a("## Sources and licence")
    a("")
    a("All external facts, data licences, file hashes and the list of things that could not be verified are in "
      "[docs/sources.md](docs/sources.md); methods and equations are in [docs/methods.md](docs/methods.md). Weather: "
      "NOAA National Centers for Environmental Information, Global Historical Climatology Network-hourly. Code: MIT "
      "licence, see `LICENSE`.")
    a("")
    return "\n".join(L)
