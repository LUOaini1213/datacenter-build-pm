# Design note: change matrix and schedule impact

Written and committed before the code and before any result. Everything it describes runs on simulated events in a
hypothetical project.

## Who it is for and what it answers

For a project manager who gets a change request or a delay notice and has to answer three questions:

1. Which work does it hit, and how much spare time (float) does that work have?
2. Does the finish date move, and by how many days?
3. If it moves, how many days can overtime or overlapping work win back, and at what labour cost?

## Inputs

- The existing plan: 82 activities (`config/wbs.csv`), durations scaled as in `results/schedule.json`, 479 days.
- `config/change_events.json`: twelve simulated events. Each has a day, type, cause, responsible party, cost level and
  one to three added work steps. Six events borrow a number and a date from the synthetic issue log. That log holds no
  text and no link to an activity, so the content is invented. The author knew the float of the plan when writing the
  events, so the share of events that move the finish date means nothing about real projects.

## Method

The method is the "impacted as-planned" analysis described in the Society of Construction Law Delay and Disruption
Protocol, 2nd edition, February 2017, guidance part B, paragraph 11.6(a); small added networks: paragraphs 4.3 and 4.10;
float: core principle 8. Page read 2026-12-24: https://www.scl.org.uk/resources/delay-disruption-protocol. The text is
copyright and is not copied here.

For each event, one at a time:

1. Add its steps to the plan as new activities. No step starts before the event day.
2. `after` links a step to work that must finish first. `holds` links the step to work that must wait for it.
3. Recalculate the critical path with the existing `cpm.py`. Days added = new finish - old finish.

The plan is taken as running exactly to plan up to the event day. A full time impact analysis (paragraph 4.8) first
updates the plan with real progress. That is not done here, and the results must not be called a time impact analysis.

Definitions, for the held activity `j` that decides the result:

| Term | Meaning |
|---|---|
| released before | planned finish of the activity the step follows, or planned start of `j` if the step follows nothing |
| released after | finish of the last added step |
| float before | latest start of `j` - released before |
| float used | the smaller of float before and (released after - released before), never below zero |
| float left | latest start of `j` - released after, never below zero |
| days added to completion | released after - latest start of `j`, never below zero |

Rules checked when the file is read: a held activity has not started on the event day; an activity that a step follows
is not finished on the event day; every name exists; durations are positive.

## Full analysis

The three events that move the finish date most (ties: lower number) are shown in full: added steps, finish date before
and after, critical path before and after.

Two recovery measures are compared, each on its own:

- **Overtime.** Two extra hours a day at 70 % efficiency, for at most 28 days per activity. Only for labour work, not for
  factories, tests or authorities, and only for work that starts at least 14 days after the event.
- **Overlap.** Seven listed pairs may overlap by one third of the first activity. Crowding and rework add 25 % of the
  overlapped days to the second activity. Same 14-day rule.

Measures are added one at a time, lowest labour cost per day won back first, until the delay is gone or nothing helps.
Any measure that turns out not to be needed is removed. This does not prove the lowest cost. Labour cost is the extra
paid hours at an assumed rate. Site overheads, damages and material are not counted.

All recovery values are assumptions. To see whether the comparison depends on them it is repeated with an overlap loss of
50 % and with an overtime efficiency of 90 %.

## Simple method to compare with

The rule of thumb "extra days minus float of the affected activity". It ignores when the event happens and which steps
can run beside other work. For all twelve events: does it give the same days as the network, and if not, how far off?

## Hand calculation the program must match

Plan: A 5 days, then B 10 days and C 4 days side by side, then D 5 days after both. Finish day 20. C can slip 6 days.
Event on day 3: 8 days of extra work after C, before D.

- C finishes on day 9. The extra work runs from day 9 to day 17.
- D had to start by day 15. It now starts on day 17. Finish day 22: 2 days added, all 6 days of float used.
- Critical path before: A, B, D. After: A, C, extra work, D.

## What counts as right and as failed

Right: with no event the plan is still 82 activities and the committed finish. The hand calculation matches. For every
event the recalculated network and the table formula above agree. The workbook, recalculated by a spreadsheet program,
shows the same values as Python. The exported plan, read back and recalculated, gives the same finish.

Failed: any of these differs by more than 0.01 day (exported plan: one hour, because it stores whole minutes).

## Outputs

`results/change_impact.json`; in `change_control/`: a workbook with live formulas, a one-page PDF and the plan in
Microsoft Project XML; one before-and-after bar chart in `figures/`.

## Changed after the first run

- **Float left.** The first definition (latest start of `j` - released after) gave more float after CE-05 than before it,
  because the cameras arrive before they are needed. Float left is now float before - float used. The days added to
  completion did not change.
- **Recovery switches in the workbook.** "Allowed" was a typed 1 or 0, so a new notice period changed nothing. It is now a
  formula, and the workbook check also changes the notice period.
- **Lowest cost of overlap.** All sets of overlaps are now tried as a check. For CE-08 a cheaper set wins back the same days;
  the table keeps the result of the rule fixed above.
