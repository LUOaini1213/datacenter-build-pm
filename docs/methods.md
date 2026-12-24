# Methods

## 1. Weather processing (`src/dcpm/weather.py`)

1. Keep temperature, dew point and station pressure only when the GHCNh quality code is blank or one of the
   "passed" legacy codes (0, 1, 4, 5, 9, A, U, P, I, M, R). Suspect, erroneous and any lower-case GHCNh
   quality-check letter are dropped.
2. Snap reports to the nearest hour; keep the report closest to the hour.
3. Gaps of up to 5 hours are filled by linear interpolation (flag 1). Three-hourly stations therefore have about
   two thirds of their hours interpolated.
4. Longer gaps are filled with the mean of the same UTC hour on the 7 days before and after (flag 2).
5. Missing station pressure falls back to the standard atmosphere at station elevation.
6. Wet bulb is solved by bisection on the psychrometer equation (`src/dcpm/psychro.py`).
7. Hours are counted in 0.5 K bins of dry bulb and wet bulb per UTC calendar quarter.

## 2. Energy model (`src/dcpm/energy.py`)

For one weather bin (dry bulb `tdb`, wet bulb `twb`) and IT load `P_it`:

```
air-side heat   Q_air = P_air_it + (1 - capture) P_liq_it + UPS loss + distribution loss + fixed auxiliaries
liquid heat     Q_liq = capture * P_liq_it
tower water     T_wet = twb + tower approach + approach offset
free share      f = clip((CHW return - (T_wet + HX approach)) / (CHW return - CHW supply), 0, 1)
chiller COP     min(eta * T_evap[K] / (T_cond - T_evap), COP_max),  T_evap = CHW supply - 2, T_cond = T_wet + 7
chiller power   (1 - f) Q_air / COP
fans, pumps     0.04 Q_air + 0.015 Q_air ; heat rejection 0.02 (Q_air + chiller power)
liquid loop     Q_liq (0.02 + 0.015 if tdb + 8 <= FW supply else 0.02)
                + trim share * Q_liq / COP_trim,  trim share = clip((twb + 5 + offset - FW supply) / (FW return - FW supply), 0, 1)
UPS loss        sides * rating * (a0 + a1 x + a2 x^2),  x = P_it / (sides * rating)
transformers    n (P0 + Pk (S / S_rated)^2),  S = total load / (power factor * n)
PUE             sum(total power * hours) / sum(P_it * hours)
```

The validation archetype has no separate UPS, transformer or auxiliary terms; one proportional overhead stands in
for them.

## 3. Validation design (`scripts/validate_google.py`)

- Points: campus x UTC quarter, 2024Q1 to 2025Q4; target = published quarterly PUE (two decimals).
- Fitted: approach offset (grid -12 to 6 K, step 0.25), chiller efficiency eta (grid 0.30 to 0.80, step 0.025),
  proportional overhead (closed form: mean residual). Objective: RMSE on the calibration set.
- Calibration: 8 campuses x 2024. Temporal hold-out: same campuses x 2025. Spatial hold-out: 7 other campuses,
  all quarters. The campus assignment is in `config/stations.json` and was fixed before scoring (the git history adds
  the assignment and the scores in one commit, so it does not prove the order).
- Baselines: uncalibrated model (offset 0, eta 0.55, overhead 0.03), a constant equal to the calibration mean,
  and (temporal only) the same quarter one year earlier.
- An exploratory extra term (fan power rising with dry bulb) was tried on the calibration set only, improved
  calibration RMSE from 0.0142 to 0.0130, and was dropped to keep the model at three fitted parameters; it was
  never scored on the hold-out sets.

## 4. Feasibility (`scripts/run_feasibility.py`, `src/dcpm/finance.py`)

Pre-tax, constant prices, end-of-year flows, two construction years (40 % / 60 %), 15 operating years, no residual
value. Sold capacity follows a linear move-in ramp to the steady utilisation; IT load = utilisation x draw
factor; PUE is interpolated at that load from the design's PUE curve; electricity = IT energy x PUE x tariff;
revenue = sold kW x rent x 12. NPV is discounted to the start of construction. Payback is static and counted
from the start of construction. Monte Carlo draws eight inputs from triangular distributions (low, base, high as
in the tornado) with a fixed seed.

City selection rule: inside a hub-node cluster, design PUE plus the spatial hold-out MAE not above the policy
limit, then lowest breakeven rent.

## 5. Design review (`src/dcpm/review.py`, `src/dcpm/topology.py`)

Fourteen rules. Peak loads are evaluated at 100 % IT load and the 99.6th percentile dry bulb and wet bulb of the
feasibility weather year. The topology check removes each component in turn and tests whether every load is still
reachable from a live source, with utility available and in a utility outage. It does not check remaining capacity:
the loss of one generator bus in an outage leaves half of the sets (`generator_bus_loss_in_outage` in
`results/review.json`). The flawed design applies one
fault per rule; single-fault variants show each rule failing on its own (lowering the liquid capture ratio also
raises air-side heat and fails the chiller rule - recorded as a coupled failure).

## 6. Schedule and control (`src/dcpm/cpm.py`, `progress.py`, `evm.py`, `ledger.py`, `report.py`)

- CPM with FS / SS / FF relations and lags; total float from the backward pass; free float = min(project finish
  - EF, slack on each successor relation).
- Three-point durations: optimistic 0.85 x most likely; pessimistic 1.2 to 1.6 x by risk class
  (`RISK_PESSIMISTIC`); triangular sampling.
- Duration calibration: one scale factor on non-fixed activities (the utility grid connection and authority
  inspections are fixed) so that the CPM finish equals the median of four public construction periods.
- Budget: capex by system (feasibility base) spread over activities by weight (`config/wbs.csv`).
- Synthetic actuals: see the module docstring of `progress.py` for every distribution and parameter.
- Weekly report week: the baseline week with the highest labour histogram.
- Report check: facts are computed with pandas and again with the csv module; the rendered text must contain
  every fact and no other digits.

- Change matrix, full analysis of three events and recovery measures (`change_impact.py`): see
  [design-change-impact.md](design-change-impact.md). `msproject.py` writes the plan as Microsoft Project XML on a
  seven-day, eight-hour calendar, durations rounded to whole minutes. `workbook.py` writes the workbook with live formulas.

## 7. Post-evaluation (`scripts/run_posteval.py`)

Plan = feasibility base case and baseline schedule. "Actual" cost and duration = synthetic ledger at completion.
Operating PUE = same design and model on real 2025 weather. Utilisation "actual" = lowest benchmark utilisation,
slowest benchmark move-in, start delayed by the synthetic schedule slip. NPV is re-forecast with those inputs.

## 8. Mutation testing (`scripts/mutation_test.py`)

AST mutants (arithmetic, comparison, boolean operators, numeric constants) are generated for the listed modules
and a seeded sample is run against the full test suite in scratch copies of the repository. The unmodified copy
must pass and a control mutant (project NPV with its sign flipped) must be killed first, or the run aborts.
The first run is recorded before any test is written against its survivors; the final run uses the same mutants.
Survivors judged equivalent are listed with a reason in `config/mutation_equivalent.json`; they stay in the
counts and are reported separately.

The change-impact modules came later and are not in that sample. They have their own check: `tools/mutation_check.py`
plants a fixed list of faults, each chosen to break one rule of the design note, and requires a failing test for each.
