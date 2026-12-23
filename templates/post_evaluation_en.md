# Post-evaluation report (desk exercise) - {city_en}

Hypothetical project. Construction cost and duration "actuals" are **SYNTHETIC** (ledger generator); operating weather is **REAL** ({wx_year_actual} NOAA GHCNh data for station {station}); the utilisation "actual" is a **stress case built from real benchmarks** ({util_low_src} and {movein_src}), not observed data. Headings follow Article fourteen of {posteval_doc} (verified); the content is my own.

## One. Overview
Planned: {it_mw} MW IT in {city_en}, capex {capex_plan} RMB million, {dur_plan} days to ready-for-service ({p80_label} {dur_p80} days).

## Two. Front-end decision review
The site was selected inside a national hub-node cluster with a design PUE of {pue_design} on {wx_year_plan} weather against the {pue_limit} limit ({pue_src}). Planned NPV {npv_plan} RMB million, IRR {irr_plan} %.

## Three. Construction and acceptance
- Cost: {cost_actual} RMB million vs {capex_plan} planned ({cost_var_pct} %). Largest overrun: {worst_account} ({worst_account_pct} %).
- Schedule: ready for service after {dur_actual} days vs {dur_plan} planned ({dur_var_days} days, {dur_var_pct} %); the synthetic outcome is {p80_position} the schedule-risk {p80_label}.
- As-built critical-path activity with the largest duration growth: {slip_activity} ({slip_days} days longer).
- Quality: first-pass rate {lots_fpr} % over {lots_total} inspection lots; {issues_total} issues logged.

## Four. Operation
- Same design on {wx_year_actual} weather at full load: PUE {pue_full_actual} (weather effect {pue_weather_delta}).
- Operating PUE: planned {pue_op_plan} at {load_plan} % IT load; first operating year {pue_op_y1} at {load_y1} % load; steady state {pue_op_steady} at {load_steady} % load.
- Utilisation: planned year-one average {util_plan_y1} %, steady {util_plan_steady} %; stress case {util_act_y1} % and {util_act_steady} % (move-in {movein_act} months, start delayed {delay_months} months).

## Five. Benefits and effects
Re-forecast NPV {npv_actual} RMB million (planned {npv_plan}); IRR {irr_actual} % (planned {irr_plan} %). Steady-state operating PUE {pue_op_steady} {pue_verdict} the {pue_limit} policy limit. First-year operating PUE {pue_y1_verdict} it because of part load: {pue_op_y1_plan} at the planned move-in and {pue_op_y1} in the stress case.

## Six. Objectives, capability and sustainability
Design review: {rules_passed} of {rules_total} rules passed. IST desk check: {ist_passed} of {ist_total} scenarios passed for {it_mw} MW of IT load. These desk checks cover connection and the loss of one unit; they do not cover the loss of a whole generator bus during a utility outage. The utilisation stress case is {util_vs_floor} the national utilisation floor of {util_floor} %.

## Seven. Conclusions and recommendations
- Cost: the overrun concentrates in {worst_account}; hold the contingency against that account in the next phase.
- Schedule: {slip_activity} grew the most on the as-built critical path; allow float for this type of activity in the next phase.
- Energy: {energy_conclusion_en}
