# ProjectLibre by hand: save a baseline, enter progress

**Status: not done yet.** To be done by the author in person. Until the two files named at the end exist, nothing in this
repository may say that the schedule was baselined or updated in ProjectLibre.

What it teaches: a baseline is a frozen copy of the plan; progress moves the live plan; the gap is the delay.
Allow about an hour. The expected numbers below come from `results/projectlibre_check.json`.
Menu names may differ slightly between versions.

## 1. Open the plan

1. Install ProjectLibre 1.9.8 and start it.
2. File > Open. Choose the file type for Microsoft Project XML. Open `change_control/baseline.xml`.
3. Check three things before going on:

| Check | Expected |
|---|---|
| Number of tasks | 82 (last row: M99 Ready for service) |
| Finish of M99 | 2028-06-22 11:08 |
| Tasks on the critical path (red bars) | 21, from M00 to M99 |

If a number differs, stop and write down what was shown.

## 2. Save the baseline

1. Task tab > Save Baseline. Keep "Baseline" and "Entire project". Confirm.
2. Show the columns Baseline Start and Baseline Finish. Baseline Finish of M99 must read 2028-06-22.
3. File > Save as `dc-plan-baseline.pod`. Take a screenshot with the Gantt chart and the Baseline Finish column.

## 3. Enter one progress update

The dates are simulated. They come from the synthetic ledger (`ledger/schedule_ledger.csv`), day of finish counted in full.

1. Open C01 Site mobilisation. Actual start 2027-03-01, actual finish 2027-03-23 17:00.
2. Open C02 Earthworks. Actual start 2027-03-24 08:00, actual finish 2027-04-27 17:00.
3. Both tasks must show 100 % complete. If the program asks to recalculate, accept.

| Check | Before | After |
|---|---|---|
| Finish of C01 | 2027-03-21 | 2027-03-23 |
| Finish of C02 | 2027-04-20 | 2027-04-27 |
| Start of C03 Piling | 2027-04-20 | 2027-04-28 |
| Finish of M99 | 2028-06-22 11:08 | 2028-06-29 15:54 |

The finish moves 7.5 days: C01 and C02 are critical and took 58 days instead of 50.5.

4. Save as `dc-plan-update-1.pod`. Take a screenshot that shows Finish next to Baseline Finish.

## 4. Say it in your own words

- Why did all 7.5 days reach the finish date? (No float on C01 and C02.)
- What would have happened if E07 had slipped 7.5 days instead? (Nothing. It has 343 days of float.)
- Which number is the plan and which is the forecast? (Baseline Finish and Finish.)

## 5. Put the evidence in the repository

Put `dc-plan-baseline.pod`, `dc-plan-update-1.pod` and the two screenshots in `change_control/projectlibre/`. Check that
no screenshot shows a user name, a path or another window. Then change the status line at the top of this page.
