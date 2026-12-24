"""One-page PDF of the change study, laid out from results/change_impact.json (no numbers are computed here)."""
from __future__ import annotations

import sys
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import Image, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from dcpm.jsonio import load_json  # noqa: E402

OUT = ROOT / "change_control" / "change_impact.pdf"
BODY = ParagraphStyle("body", fontName="Helvetica", fontSize=8.6, leading=11)
CELL = ParagraphStyle("cell", parent=BODY, fontSize=7.4, leading=8.8)
HEAD = ParagraphStyle("head", parent=CELL, fontName="Helvetica-Bold")
H1 = ParagraphStyle("h1", parent=BODY, fontName="Helvetica-Bold", fontSize=14, leading=18)
H2 = ParagraphStyle("h2", parent=BODY, fontName="Helvetica-Bold", fontSize=10, leading=13, spaceBefore=5, spaceAfter=2)


def grid(rows, widths, marked=()):
    data = [[Paragraph(str(c), HEAD if k == 0 else CELL) for c in r] for k, r in enumerate(rows)]
    style = [("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#b8c0cc")), ("VALIGN", (0, 0), (-1, -1), "TOP"),
             ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e6ecf5")),
             ("TOPPADDING", (0, 0), (-1, -1), 1.4), ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
             ("LEFTPADDING", (0, 0), (-1, -1), 3), ("RIGHTPADDING", (0, 0), (-1, -1), 3)]
    style += [("BACKGROUND", (0, k), (-1, k), colors.HexColor("#fdf0e4")) for k in marked]
    return Table(data, colWidths=[w * 0.976 * mm for w in widths], style=TableStyle(style), repeatRows=1)


def main() -> int:
    c = load_json(ROOT / "results" / "change_impact.json")
    s, t = c["recovery_summary"], c["rule_of_thumb"]
    top = c["full_analysis"]
    doc = SimpleDocTemplate(str(OUT), pagesize=A4, leftMargin=14 * mm, rightMargin=14 * mm, topMargin=10 * mm,
                            bottomMargin=8 * mm, title="Change matrix and schedule impact (simulated events)",
                            author="Wenjie Luo", invariant=1)
    ev = c["events"]
    flow = [
        Paragraph("What change and delay events do to the finish date", H1),
        Paragraph(f"<b>Simulated.</b> The data centre project is hypothetical and all {len(ev)} events are invented. "
                  f"The plan has {c['no_event']['activities']} activities and finishes on day "
                  f"{c['no_event']['finish_days']:.0f} ({c['no_event']['finish_date']}). Each event is added to it alone. "
                  f"{c['events_absorbed']} events are absorbed by the plan and {c['events_that_move_finish']} move the finish "
                  f"date, the largest by {c['largest_days']:.1f} days. The days must not be summed: all events together add "
                  f"{c['all_together_days']:.1f} days, not {c['sum_of_single_results_days']:.1f}.", BODY),
        Paragraph("Change matrix (shaded: finish date moves; float = days a task can slip before the finish moves)", H2),
        grid([["Event", "Day", "What happened", "Type", "Responsible", "Work affected", "Float before", "Float used",
               "Days added"]] +
             [[x["id"], x["day"], x["title"], x["type"], x["responsible"], ", ".join(x["affected"]),
               f"{x['float_before']:.0f}", f"{x['float_used']:.0f}", f"{x['completion_days']:.1f}"] for x in ev],
             [13, 9, 47, 21, 37, 19, 12, 11, 13],
             [k for k, x in enumerate(ev, 1) if x["completion_days"] > 0.05]),
        Spacer(1, 3),
        Paragraph("Codes of affected work: C civil, S steel, E electrical, M mechanical, B building systems, X testing and handover; "
                  "full names, causes and days are in change_impact.xlsx. An event with no float can still add no days, when its extra "
                  "work ends before the affected activity was due to start.", BODY),
        Paragraph("Three largest events: days won back by overtime and by overlapping work, each on its own", H2),
        grid([["Event", "Finish before", "Finish after", "Days added", "Overtime wins back", "Labour cost, RMB",
               "Overlap wins back", "Labour cost, RMB"]] +
             [[f["id"], f["finish_before_date"], f["finish_after_date"], f"{f['days_added']:.1f}",
               f"{f['recovery']['overtime']['days_won_back']:.1f}", f"{f['recovery']['overtime']['labour_cost_rmb']:,.0f}",
               f"{f['recovery']['overlap']['days_won_back']:.1f}", f"{f['recovery']['overlap']['labour_cost_rmb']:,.0f}"]
              for f in top], [16, 24, 24, 20, 26, 23, 26, 23]),
        Spacer(1, 3),
        Paragraph(f"Overtime wins back {s['overtime']['min_days']:.1f} to {s['overtime']['max_days']:.1f} days, overlapping work "
                  f"{s['overlap']['min_days']:.1f} to {s['overlap']['max_days']:.1f}. Neither fully recovers {top[0]['id']}: "
                  f"making the extra equipment takes {max(x['days'] for x in top[0]['steps']):.0f} days, and neither measure "
                  "touches a factory. Overtime efficiency, overlap, rework and pay rates are assumptions; site overheads and "
                  "rework material are not counted, and the cost is not proven to be the lowest possible.", BODY),
        Spacer(1, 3),
        Image(str(ROOT / "figures" / "change_gantt.png"), width=150 * mm, height=150 * mm * 5.6 / 9.0),
        Paragraph(f"Method: impacted as-planned analysis (Society of Construction Law Delay and Disruption Protocol, 2nd "
                  f"edition, part B, 11.6(a)). The plan is not updated with progress first, so this is not a full time impact "
                  f"analysis. The rule of thumb \"extra days minus float\" gave the network's answer for {t['same_as_network']} "
                  f"of {len(ev)} events and too many days for the other {t['different']}.", BODY),
    ]
    doc.build(flow)
    if doc.page != 1:
        raise SystemExit(f"the report must fit one page, it has {doc.page}")
    print("change_impact.pdf written")
    return 0


if __name__ == "__main__":
    sys.exit(main())
