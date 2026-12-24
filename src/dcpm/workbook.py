"""The change matrix as a workbook with live formulas.

Every schedule number in it is a formula: change a yellow cell and the critical
path, the float and the finish dates follow.  Next to each formula the file
stores the value worked out by Python (not by the formula), so a recalculation in
a spreadsheet program is a real comparison (tools/check_workbook.py).
"""
from __future__ import annotations

import datetime as dt

import xlsxwriter

from . import change_impact as ci
from . import cpm

STAMP = dt.datetime(2027, 1, 1)
FIRST = 6                      # first data row of the long tables (1-based)
SHEETS = {"matrix": "Change matrix", "recovery": "Recovery", "steps": "Event steps", "base": "Baseline",
          "assume": "Assumptions"}


def col(k: int) -> str:
    return xlsxwriter.utility.xl_col_to_name(k)


def serial(iso: str) -> int:
    return (dt.date.fromisoformat(iso) - dt.date(1899, 12, 30)).days


class Book:
    def __init__(self, path):
        self.wb = xlsxwriter.Workbook(str(path))
        self.wb.set_properties({"title": "Change matrix (simulated events, hypothetical project)",
                                "author": "Wenjie Luo", "created": STAMP})
        self.wb.set_calc_mode("auto")
        base = {"font_name": "Arial", "font_size": 10, "valign": "top"}
        self.fmt = {}
        for name, x in {"text": {"text_wrap": True, "indent": 1}, "plain": {"indent": 1}, "day": {"num_format": "0.0"},
                        "int": {"num_format": "0"}, "date": {"num_format": "yyyy-mm-dd"},
                        "money": {"num_format": "#,##0"}, "ratio": {"num_format": "0.0000"},
                        "title": {"bold": True, "font_size": 14}, "note": {"font_color": "#555555"},
                        "head": {"bold": True, "text_wrap": True, "bg_color": "#D9E2F3", "border": 1},
                        "bold": {"bold": True}, "bold_day": {"bold": True, "num_format": "0.0"},
                        "in_day": {"bg_color": "#FFF2CC", "num_format": "0.0"},
                        "in_int": {"bg_color": "#FFF2CC", "num_format": "0"},
                        "in_num": {"bg_color": "#FFF2CC", "num_format": "General"},
                        "in_date": {"bg_color": "#FFF2CC", "num_format": "yyyy-mm-dd"}}.items():
            self.fmt[name] = self.wb.add_format({**base, **x})
        self.red = self.wb.add_format({"font_color": "#C00000", "bold": True})
        self.formulas = 0

    def sheet(self, name, title, note, widths, landscape=True):
        ws = self.wb.add_worksheet(name)
        ws.set_row(0, 21)
        ws.write("A1", title, self.fmt["title"])
        ws.write("A2", note, self.fmt["note"])
        for k, w in enumerate(widths):
            ws.set_column(k, k, w, self.fmt["plain"])
        ws.hide_gridlines(2)
        ws.set_paper(9)
        ws.fit_to_pages(1, 0)
        if landscape:
            ws.set_landscape()
        return ws

    def put(self, ws, cell, value, fmt="plain"):
        ws.write(cell, value, self.fmt[fmt])

    def f(self, ws, cell, formula, value, fmt="day"):
        ws.write_formula(cell, formula, self.fmt[fmt], value)
        self.formulas += 1

    def head(self, ws, row, names):
        ws.set_row(row - 1, 52)
        for k, n in enumerate(names):
            ws.write(row - 1, k, n, self.fmt["head"])


def start_terms(net, k, row, S, F, D, own_d, replace=None):
    """Excel terms of the earliest start of activity k; S, F, D are column letters, own_d the cell with its days."""
    out = []
    for i, j, typ, lag in net.relations:
        if j != k:
            continue
        r = row(i)
        if replace and (i, j) in replace:
            out += replace[(i, j)]
            continue
        lag_t = "" if lag == 0 else f"{lag:+g}"
        out.append({"FS": f"{F}{r}{lag_t}", "SS": f"{S}{r}{lag_t}", "FF": f"{F}{r}{lag_t}-{own_d}"}[typ])
    return out


def latest_terms(net, k, row, L, D, finish, own_d):
    out = [f"{finish}-{own_d}"]
    for i, j, typ, lag in net.relations:
        if i != k:
            continue
        r = row(j)
        lag_t = "" if lag == 0 else f"{-lag:+g}"
        out.append({"FS": f"{L}{r}-{own_d}{lag_t}", "SS": f"{L}{r}{lag_t}",
                    "FF": f"{L}{r}+{D}{r}-{own_d}{lag_t}"}[typ])
    return out


def link_text(net, k) -> str:
    out = []
    for i, j, typ, lag in net.relations:
        if j == k:
            out.append(net.ids[i] + ("" if typ == "FS" and lag == 0 else f" {typ}{lag:+g}"))
    return ", ".join(out)


def write(path, plan: ci.Plan, cfg: dict, out: dict) -> dict:
    b = Book(path)
    r, events = cfg["recovery"], cfg["events"]
    start = out["start_date"]
    order = ["Read me", SHEETS["matrix"], SHEETS["recovery"]] + [x["id"] for x in out["full_analysis"]] + \
            [SHEETS["steps"], SHEETS["base"], SHEETS["assume"]]
    ws = {}
    # sheets are created in reading order, then filled
    long = [9, 44, 11, 11]
    spec = {
        "Read me": ("Change matrix and schedule impact", "All events are simulated. The project is hypothetical.", [110]),
        SHEETS["matrix"]: ("Change matrix: twelve simulated events",
                           "One event at a time, against the same plan. The column of days added must not be summed: "
                           "events share the same float and the same path.",
                           [9, 7, 11, 13, 30, 34, 20, 9, 11, 13, 9, 10, 9, 9, 9, 11, 12]),
        SHEETS["recovery"]: ("Winning days back: overtime against overlapping work",
                             "Each measure on its own. Labour cost only, at an assumed rate.",
                             [10, 30, 12, 13, 13, 11, 13, 13, 13, 11, 13, 13]),
        SHEETS["steps"]: ("Added steps of every event", "Yellow days may be changed. Start = the latest of the event day, "
                          "the finish of the work it follows and the finish of the steps before it.",
                          [9, 8, 10, 46, 8, 15, 8, 9, 9, 9, 11, 10, 10, 10, 9, 9, 9, 10]),
        SHEETS["base"]: ("Plan before any event", "Days = first-pass days x scale factor; fixed activities are not scaled. "
                         "All schedule columns are formulas.", long + [7, 28, 8, 9, 9, 9, 9, 9, 8, 11, 11]),
        SHEETS["assume"]: ("Assumptions", "Yellow cells may be changed.", [40, 14, 16, 70]),
    }
    for x in out["full_analysis"]:
        spec[x["id"]] = (f"{x['id']}: {x['title']} (simulated)", "Plan before the event, after it, and with each recovery "
                         "measure. Set the yellow switches to 1 or 0 to try other choices.",
                         long + [11, 11, 8, 8, 8, 8, 8, 8, 8, 9, 9, 9, 9, 8, 8, 10, 9, 8, 8])
    for name in order:
        ws[name] = b.sheet(name, *spec[name])

    # Assumptions ----------------------------------------------------------------------------------------
    s = ws[SHEETS["assume"]]
    b.head(s, 4, ["Name", "Value", "Unit", "Basis"])
    A = {}
    rows = [("start", "Start date of the project", serial(start), "date", "hypothetical", "in_date"),
            ("scale", "Scale factor on durations", out["duration_scale"], "", "results/schedule.json", "in_num"),
            ("notice", "Notice before a measure can start", r["notice_days"], "days", "assumption", "in_int"),
            ("hours", "Normal hours per day", r["normal_hours_per_day"], "hours", "assumption", "in_int"),
            ("ot_hours", "Overtime per day", r["overtime_hours_per_day"], "hours", "assumption", "in_int"),
            ("ot_eff", "Output of an overtime hour against a normal hour", r["overtime_efficiency"], "", "assumption", "in_num"),
            ("ot_limit", "Longest overtime run per activity", r["overtime_limit_days"], "days", "assumption", "in_int"),
            ("ot_pay", "Overtime pay against normal pay", r["overtime_pay_multiple"], "times", "assumption", "in_num"),
            ("rate", "Labour rate", r["labour_rate_rmb_per_hour"], "RMB per hour", "assumption", "in_num"),
            ("share", "Overlap as a share of the first activity", r["overlap_share"], "", "assumption", "in_num"),
            ("loss", "Extra days per overlapped day (crowding, rework)", r["overlap_loss"], "", "assumption", "in_num")]
    for k, (key, name, value, unit, basis, fmt) in enumerate(rows, 5):
        b.put(s, f"A{k}", name)
        b.put(s, f"B{k}", value, fmt)
        b.put(s, f"C{k}", unit)
        b.put(s, f"D{k}", basis)
        A[key] = f"Assumptions!$B${k}"

    # Baseline -------------------------------------------------------------------------------------------
    s, net = ws[SHEETS["base"]], plan.net
    n = len(net.ids)
    row = lambda k: FIRST + k  # noqa: E731
    last = FIRST + n - 1
    base_fin = "Baseline!$C$3"
    b.put(s, "A3", "Finish day", "bold")
    b.f(s, "C3", f"=MAX(I{FIRST}:I{last})", plan.finish, "bold_day")
    b.put(s, "D3", "Date", "bold")
    b.f(s, "E3", f"={A['start']}+INT(C3+0.000001)", serial(out["no_event"]["finish_date"]), "date")
    b.put(s, "F3", "Activities / with zero float", "bold")
    b.f(s, "G3", f"=COUNTA(A{FIRST}:A{last})", n, "int")
    b.f(s, "H3", f"=SUM(M{FIRST}:M{last})", len(plan.zero_float()), "int")
    b.head(s, FIRST - 1, ["ID", "Activity", "Crew", "First-pass days", "Fixed", "Follows", "Days", "Earliest start",
                          "Earliest finish", "Latest start", "Latest finish", "Total float", "Critical", "Start date",
                          "Finish date"])
    s.freeze_panes(FIRST - 1, 2)
    raw = {x["id"]: x for x in net.info}
    for k, a in enumerate(net.ids):
        q, x = row(k), raw[a]
        b.put(s, f"A{q}", a)
        b.put(s, f"B{q}", x["name"])
        b.put(s, f"C{q}", x["crew"], "int")
        b.put(s, f"D{q}", float(net.durations[k]), "in_day")
        b.put(s, f"E{q}", int(x["fixed"]), "int")
        b.put(s, f"F{q}", link_text(net, k))
        b.f(s, f"G{q}", f"=IF(E{q}=1,D{q},D{q}*{A['scale']})", float(plan.d[k]))
        b.f(s, f"H{q}", "=MAX(" + ",".join(["0"] + start_terms(net, k, row, "H", "I", "G", f"G{q}")) + ")", plan.at(a, "es"))
        b.f(s, f"I{q}", f"=H{q}+G{q}", plan.at(a, "ef"))
        b.f(s, f"J{q}", "=MIN(" + ",".join(latest_terms(net, k, row, "J", "G", "$C$3", f"G{q}")) + ")", plan.at(a, "ls"))
        b.f(s, f"K{q}", f"=J{q}+G{q}", plan.at(a, "lf"))
        b.f(s, f"L{q}", f"=J{q}-H{q}", plan.at(a, "tf"))
        b.f(s, f"M{q}", f"=IF(L{q}<0.000001,1,0)", int(plan.at(a, "tf") <= ci.TOL), "int")
        for c, src, key in (("N", "H", "es"), ("O", "I", "ef")):
            b.f(s, f"{c}{q}", f"={A['start']}+INT({src}{q}+0.000001)", serial(start) + int(plan.at(a, key) + 1e-6), "date")
    s.conditional_format(f"A{FIRST}:O{last}", {"type": "formula", "criteria": f"=$M{FIRST}=1", "format": b.red})
    B = {a: row(k) for k, a in enumerate(net.ids)}

    # Event steps ----------------------------------------------------------------------------------------
    s = ws[SHEETS["steps"]]
    b.head(s, FIRST - 1, ["Event", "Event day", "Step", "Name", "Days", "Follows", "Holds", "Start", "Finish",
                          "Chain of extra days", "Float measured on", "Released before", "Released after", "Latest start",
                          "Float before", "Float used", "Float left", "Days added to completion"])
    s.freeze_panes(FIRST - 1, 4)
    by_id = {x["id"]: x for x in out["events"]}
    step_row, hold_row, first_row = {}, {}, {}
    q = FIRST
    for e in events:
        fin = ci.step_finishes(plan, e)
        if sum(len(x["holds"]) for x in e["steps"]) != 1:
            raise ValueError(f"{e['id']}: the workbook shows one held activity per event")
        chain = {}
        for st in e["steps"]:
            i = st["id"]
            step_row[i] = q
            first_row.setdefault(e["id"], q)
            chain[i] = st["days"] + max([chain[a] for a in st["after"] if a in chain], default=0)
            b.put(s, f"A{q}", e["id"])
            if q == first_row[e["id"]]:
                b.put(s, f"B{q}", e["day"], "in_int")
            else:
                b.f(s, f"B{q}", f"=B{first_row[e['id']]}", e["day"], "int")
            b.put(s, f"C{q}", i)
            b.put(s, f"D{q}", st["name"], "text")
            b.put(s, f"E{q}", st["days"], "in_day")
            b.put(s, f"F{q}", ", ".join(st["after"]))
            b.put(s, f"G{q}", ", ".join(st["holds"]))
            terms = [f"B{q}"] + [f"I{step_row[a]}" if a in chain else f"Baseline!I{B[a]}" for a in st["after"]]
            b.f(s, f"H{q}", "=MAX(" + ",".join(terms) + ")", fin[i] - st["days"])
            b.f(s, f"I{q}", f"=H{q}+E{q}", fin[i])
            before = [f"J{step_row[a]}" for a in st["after"] if a in chain and a != i]
            b.f(s, f"J{q}", f"=E{q}" + (f"+MAX({','.join(before)})" if before else ""), chain[i])
            for h in st["holds"]:
                hold_row[e["id"]] = q
                x = next(y for y in by_id[e["id"]]["links"] if y["step"] == i and y["held"] == h)
                b.put(s, f"K{q}", x["float_of"])
                b.f(s, f"L{q}", f"=Baseline!{'H' if x['float_of'] == h else 'I'}{B[x['float_of']]}", x["released_before"])
                b.f(s, f"M{q}", f"=I{q}", x["released_after"])
                b.f(s, f"N{q}", f"=Baseline!J{B[h]}", x["latest_start"])
                b.f(s, f"O{q}", f"=N{q}-L{q}", x["float_before"])
                b.f(s, f"P{q}", f"=MIN(O{q},MAX(0,M{q}-L{q}))", x["float_used"])
                b.f(s, f"Q{q}", f"=O{q}-P{q}", x["float_left"])
                b.f(s, f"R{q}", f"=MAX(0,M{q}-N{q})", x["completion_days"], "bold_day")
            q += 1

    # Change matrix --------------------------------------------------------------------------------------
    s = ws[SHEETS["matrix"]]
    b.head(s, FIRST - 1, ["Event", "Day", "Date", "Type", "What happened", "Cause", "Responsible", "Cost level",
                          "Ledger entry used as prompt", "Work affected", "Extra work, days", "Float measured on",
                          "Float before, days", "Float used, days", "Float left, days", "Days added to completion",
                          "New finish date"])
    s.freeze_panes(FIRST - 1, 1)
    for k, e in enumerate(events):
        q, x, h, t = FIRST + k, by_id[e["id"]], hold_row[e["id"]], "'Event steps'!"
        for c, v in zip("ADEFGHIJL", (e["id"], e["type"], e["title"], e["cause"], e["responsible"], e["cost_level"],
                                      e["ledger_ref"] or "new", ", ".join(x["affected"]), x["float_of"])):
            b.put(s, f"{c}{q}", v, "text")
        b.f(s, f"B{q}", f"={t}B{h}", e["day"], "int")
        b.f(s, f"C{q}", f"={A['start']}+B{q}", serial(x["date"]), "date")
        b.f(s, f"K{q}", f"=MAX({t}J{first_row[e['id']]}:J{h})", x["extra_work_days"])
        for c, src, key in (("M", "O", "float_before"), ("N", "P", "float_used"), ("O", "Q", "float_left")):
            b.f(s, f"{c}{q}", f"={t}{src}{h}", x[key])
        b.f(s, f"P{q}", f"={t}R{h}", x["completion_days"], "bold_day")
        b.f(s, f"Q{q}", f"={A['start']}+INT({base_fin}+P{q}+0.000001)", serial(x["finish_after_date"]), "date")
    end = FIRST + len(events) - 1
    s.conditional_format(f"P{FIRST}:Q{end}", {"type": "formula", "criteria": f"=$P{FIRST}>0.05", "format": b.red})
    b.put(s, f"A{end + 2}", "Events that move the finish date", "bold")
    b.f(s, f"P{end + 2}", f'=COUNTIF(P{FIRST}:P{end},">0.000001")', out["events_that_move_finish"], "int")

    # One sheet per fully analysed event -----------------------------------------------------------------
    cells = {}
    for full in out["full_analysis"]:
        e = next(x for x in events if x["id"] == full["id"])
        cells[full["id"]] = impact_sheet(b, ws[full["id"]], plan, e, full, r, A, B, step_row, first_row, start)

    # Recovery -------------------------------------------------------------------------------------------
    s = ws[SHEETS["recovery"]]
    b.head(s, FIRST - 1, ["Event", "What happened", "Measure", "Finish before event", "Finish after event",
                          "Days added", "Finish with measure", "Days won back", "Days still late", "Labour cost, RMB",
                          "RMB per day won back", "Finish day with measure"])
    q = FIRST
    for full in out["full_analysis"]:
        for m, c in (("overtime", "E"), ("overlap", "F")):
            v, t = full["recovery"][m], f"'{full['id']}'!"
            b.put(s, f"A{q}", full["id"])
            b.put(s, f"B{q}", full["title"], "text")
            b.put(s, f"C{q}", m)
            b.f(s, f"D{q}", f"={t}C6", serial(full["finish_before_date"]), "date")
            b.f(s, f"E{q}", f"={t}D6", serial(full["finish_after_date"]), "date")
            b.f(s, f"F{q}", f"={t}D7", full["days_added"])
            b.f(s, f"G{q}", f"={t}{c}6", serial(v["finish_after_date"]), "date")
            b.f(s, f"H{q}", f"={t}{c}8", v["days_won_back"], "bold_day")
            b.f(s, f"I{q}", f"={t}{c}7", v["days_still_late"])
            b.f(s, f"J{q}", f"={t}{c}9", v["labour_cost_rmb"], "money")
            b.f(s, f"K{q}", f"=IF(H{q}>0,J{q}/H{q},0)", v["cost_per_day_rmb"] or 0, "money")
            b.f(s, f"L{q}", f"={t}{c}5", v["finish_after"])
            q += 1
    for k, text in enumerate((
            "Overtime: extra hours for labour work that starts after the notice period; not for factories, tests or authorities.",
            "Overlap: a listed activity starts before the one ahead of it is finished; crowding and rework lengthen it.",
            "Not counted: site overheads, damages for delay, material for rework. All recovery values are assumptions.",
            "Days won back count up to the delay, not beyond it. The labour cost is not proven to be the lowest possible."), q + 1):
        b.put(s, f"A{k}", text, "note")

    s = ws["Read me"]
    for k, text in enumerate((
            "The project and all twelve events are invented for study. Nothing here happened on a real site.",
            "Six events use the number and date of an entry in the project's synthetic issue log as a prompt; that log holds no text.",
            "",
            "Change matrix: each event's cause, party, affected work, float and days added to completion.",
            "Recovery: for the three largest events, what overtime and overlapping work win back, and the labour cost.",
            ", ".join(x["id"] for x in out["full_analysis"]) + ": the whole plan before the event, after it, and with each measure.",
            "Event steps: the extra work each event brings. Baseline: the plan. Assumptions: rates and limits.",
            "",
            "Yellow cells may be changed; every start, finish, float, date and cost follows by formula. Text does not.",
            "If you change a number, check again which recovery switches make sense: the switches were set by the program.",
            "Days are calendar days (seven-day week). Day 0 is the start date.",
            "Method: impacted as-planned analysis, Society of Construction Law Delay and Disruption Protocol, 2nd edition, "
            "part B, paragraph 11.6(a). The plan is not updated with progress before an event is added."), 4):
        b.put(s, f"A{k}", text, "text")
    b.wb.close()
    return {"formulas": b.formulas, "sheets": len(order)}


def impact_sheet(b: Book, s, plan, e, full, r, A, B, step_row, first_row, start):
    after = ci.insert(plan, [e])
    net = after.net
    n = len(net.ids)
    pairs = r["overlap_pairs"]
    top = 14 + len(pairs) + 2                 # header row of the long table
    row = lambda k: top + 1 + k  # noqa: E731
    last = row(n - 1)
    R = {a: row(k) for k, a in enumerate(net.ids)}
    ot = ci.apply(after, "overtime", full["recovery"]["overtime"]["chosen"], r)
    lap_on = [tuple(x) for x in full["recovery"]["overlap"]["chosen"]]
    lap = ci.apply(after, "overlap", lap_on, r)
    gain = f"{A['ot_hours']}/{A['hours']}*{A['ot_eff']}"

    # summary block (rows 4 to 9)
    for k, t in enumerate(("", "", "Before", "After event", "With overtime", "With overlap")):
        s.write(3, k, t, b.fmt["head"])
    s.set_row(3, 30)
    s.set_row(12, 44)
    for q, t in ((5, "Finish day"), (6, "Finish date"), (7, "Days late"), (8, "Days won back"), (9, "Labour cost, RMB")):
        b.put(s, f"B{q}", t, "bold")
    for c, src, p in (("C", "F", plan), ("D", "I", after), ("E", "S", ot), ("F", "W", lap)):
        b.f(s, f"{c}5", f"=MAX({src}{top + 1}:{src}{last})", p.finish, "bold_day")
        b.f(s, f"{c}6", f"={A['start']}+INT({c}5+0.000001)", serial(start) + int(p.finish + 1e-6), "date")
        b.f(s, f"{c}7", f"=MAX(0,{c}5-$C$5)", max(0.0, p.finish - plan.finish))
    for c, m in (("E", "overtime"), ("F", "overlap")):
        b.f(s, f"{c}8", f"=MIN($D$7,$D$5-{c}5)", full["recovery"][m]["days_won_back"], "bold_day")
    b.f(s, "E9", f"=SUM(T{top + 1}:T{last})", full["recovery"]["overtime"]["labour_cost_rmb"], "money")
    b.f(s, "F9", f"=SUM(H14:H{13 + len(pairs)})", full["recovery"]["overlap"]["labour_cost_rmb"], "money")
    b.put(s, "H4", "Event day", "bold")
    b.f(s, "J4", f"='Event steps'!B{first_row[e['id']]}", e["day"], "int")
    b.put(s, "H5", "Critical path after the event (text, for the values as published):", "bold")
    b.put(s, "H6", " > ".join(full["path_after"]))
    b.put(s, "H7", "No longer critical: " + ", ".join(full["left_critical"]))

    # overlap switches (rows 13 on)
    for k, t in enumerate(("First", "Reason", "Second", "Allowed", "On (1/0)", "Overlap days", "Extra days", "Labour cost, RMB")):
        s.write(12, k, t, b.fmt["head"])
    allowed = ci.options(after, e["day"], "overlap", r)
    after_notice = f">=$J$4+{A['notice']}-0.000001"
    x_of = {i: v for i, v in zip(net.ids, net.info)}
    replace, extra_terms = {}, {}
    for k, p in enumerate(pairs):
        q, key = 14 + k, (p["first"], p["second"])
        on = int(key in lap_on)
        eff = ci.overlap_effect(float(after.d[net.index(p["first"])]), r)
        b.put(s, f"A{q}", p["first"])
        b.put(s, f"B{q}", p["reason"])
        b.put(s, f"C{q}", p["second"])
        b.f(s, f"D{q}", f"=IF(AND(H{R[p['first']]}{after_notice},H{R[p['second']]}{after_notice}),1,0)", int(key in allowed), "int")
        b.put(s, f"E{q}", on, "in_int")
        b.f(s, f"F{q}", f"=D{q}*E{q}*D{R[p['first']]}*{A['share']}", on * eff["overlap"])
        b.f(s, f"G{q}", f"=F{q}*{A['loss']}", on * eff["extra"])
        b.f(s, f"H{q}", f"=G{q}*C{R[p['second']]}*{A['hours']}*{A['rate']}",
            on * ci.overlap_cost(float(after.d[net.index(p["first"])]), x_of[p["second"]]["crew"], r), "money")
        j = R[p["second"]]
        replace[(net.index(p["first"]), net.index(p["second"]))] = [
            f"W{R[p['first']]}-F{q}", f"IF(F{q}>0,W{R[p['first']]}-U{j},0)"]
        extra_terms.setdefault(p["second"], []).append(f"G{q}")

    # long table
    heads = ["ID", "Activity", "Crew", "Days", "Start before", "Finish before", "Float before", "Start after", "Finish after",
             "Latest start after", "Float after", "Start moved", "Critical after", "Overtime allowed", "Overtime on (1/0)",
             "Days on overtime", "Days with overtime", "Start", "Finish", "Labour cost, RMB", "Days with overlap", "Start",
             "Finish"]
    b.head(s, top, heads)
    can = ci.options(after, e["day"], "overtime", r)
    chosen = set(full["recovery"]["overtime"]["chosen"])
    for k, a in enumerate(net.ids):
        q, x, old = row(k), net.info[k], a in B
        d = float(after.d[k])
        b.put(s, f"A{q}", a)
        b.put(s, f"B{q}", x["name"])
        b.put(s, f"C{q}", x["crew"], "int")
        if old:
            b.f(s, f"D{q}", f"=Baseline!G{B[a]}", d)
            for c, src, key in (("E", "H", "es"), ("F", "I", "ef"), ("G", "L", "tf")):
                b.f(s, f"{c}{q}", f"=Baseline!{src}{B[a]}", plan.at(a, key))
        else:
            b.f(s, f"D{q}", f"='Event steps'!E{step_row[a]}", d)
        own = f"D{q}"
        first = net.relations[len(plan.net.relations)][0]     # the opening milestone; its link carries the event day
        def terms(S, F, dur, rep=None):
            rel = [(i, j, t, 0.0 if (not old and i == first) else lag) for i, j, t, lag in net.relations]
            got = start_terms(cpm.Network(net.ids, net.durations, rel, net.info), k, row, S, F, "D", dur, rep)
            return "=MAX(" + ",".join(["0"] + got + ([] if old else ["$J$4"])) + ")"
        b.f(s, f"H{q}", terms("H", "I", own), after.at(a, "es"))
        b.f(s, f"I{q}", f"=H{q}+D{q}", after.at(a, "ef"))
        back = latest_terms(cpm.Network(net.ids, net.durations,
                                        [x_ for x_ in net.relations if not (x_[0] == first and x_[1] >= len(B))],
                                        net.info), k, row, "J", "D", "$D$5", own)
        if k == first:
            back.append(",".join(f"J{row(j)}-$J$4-{own}" for j in range(len(B), n)))
        b.f(s, f"J{q}", "=MIN(" + ",".join(back) + ")", after.at(a, "ls"))
        b.f(s, f"K{q}", f"=J{q}-H{q}", after.at(a, "tf"))
        if old:
            b.f(s, f"L{q}", f"=H{q}-E{q}", after.at(a, "es") - plan.at(a, "es"))
        b.f(s, f"M{q}", f"=IF(K{q}<0.000001,1,0)", int(after.at(a, "tf") <= ci.TOL), "int")
        on = a in chosen
        eff = ci.overtime_effect(d, r)
        if x["crew"] > 0 and x["risk"] in r["overtime_risk_classes"]:
            b.f(s, f"N{q}", f"=IF(H{q}{after_notice},1,0)", int(a in can), "int")
        else:                                             # factory, test or authority: never
            b.put(s, f"N{q}", 0, "int")
        b.put(s, f"O{q}", int(on), "in_int")
        b.f(s, f"P{q}", f"=IF(N{q}*O{q}=1,MIN(D{q}/(1+{gain}),{A['ot_limit']}),0)", on * eff["days_on"])
        b.f(s, f"Q{q}", f"=D{q}-P{q}*{gain}", ot.d[k])
        b.f(s, f"R{q}", terms("R", "S", f"Q{q}"), ot.at(a, "es"))
        b.f(s, f"S{q}", f"=R{q}+Q{q}", ot.at(a, "ef"))
        b.f(s, f"T{q}", f"=C{q}*P{q}*({A['ot_hours']}*{A['ot_pay']}-{gain}*{A['hours']})*{A['rate']}",
            on * ci.overtime_cost(d, x["crew"], r), "money")
        b.f(s, f"U{q}", "=" + "+".join([f"D{q}"] + extra_terms.get(a, [])), lap.d[k])
        b.f(s, f"V{q}", terms("V", "W", f"U{q}", replace), lap.at(a, "es"))
        b.f(s, f"W{q}", f"=V{q}+U{q}", lap.at(a, "ef"))
    s.conditional_format(f"A{top + 1}:M{last}", {"type": "formula", "criteria": f"=$M{top + 1}=1", "format": b.red})
    s.freeze_panes(top, 2)
    return None
