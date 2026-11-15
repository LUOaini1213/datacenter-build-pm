"""Extract the per-campus quarterly / trailing-twelve-month PUE figures from a
saved copy of Google's data-centre efficiency page.  Only the numbers are
kept (year, quarter, campus, quarterly PUE, TTM PUE); no page text."""
from __future__ import annotations

import csv
import re
from html.parser import HTMLParser

_NUM = re.compile(r"^\d+(\.\d+)?$")


class _TableEvents(HTMLParser):
    def __init__(self):
        super().__init__()
        self.events: list[tuple[str, object]] = []
        self._cell: str | None = None
        self._row: list[str] | None = None
        self._skip = 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style"):
            self._skip += 1
        elif tag == "tr":
            self._row = []
        elif tag in ("td", "th"):
            self._cell = ""

    def handle_endtag(self, tag):
        if tag in ("script", "style"):
            self._skip -= 1
        elif tag in ("td", "th") and self._row is not None and self._cell is not None:
            self._row.append(self._cell.strip())
            self._cell = None
        elif tag == "tr" and self._row is not None:
            self.events.append(("row", self._row))
            self._row = None

    def handle_data(self, data):
        if self._skip:
            return
        if self._cell is not None:
            self._cell += data
        elif data.strip():
            self.events.append(("text", data.strip()))


def parse_efficiency_html(html: str) -> list[dict]:
    p = _TableEvents()
    p.feed(html)
    year = quarter = None
    rows = []
    for kind, val in p.events:
        if kind == "text":
            m = re.match(r"^(\d{4}) PUE Yearly Report$", val)
            if m:
                year = int(m.group(1))
                continue
            m = re.match(r"^Quarter 0([1-4])$", val)
            if m:
                quarter = int(m.group(1))
        elif kind == "row" and year and quarter:
            cells = list(val)
            if len(cells) < 2 or not cells[0]:
                continue
            name = cells[0]
            q = cells[1].replace("*", "").strip() if len(cells) > 1 else ""
            t = cells[2].replace("*", "").strip() if len(cells) > 2 else ""
            q = q if _NUM.match(q) else ""
            t = t if _NUM.match(t) else ""
            if (q or t) and not name.lower().startswith("campus"):
                rows.append({"year": year, "quarter": quarter, "campus": name,
                             "quarterly_pue": q, "ttm_pue": t})
    # the page repeats some tables; keep the first occurrence of each key
    seen, out = set(), []
    for r in rows:
        k = (r["year"], r["quarter"], r["campus"])
        if k not in seen:
            seen.add(k)
            out.append(r)
    return out


def write_csv(rows: list[dict], path) -> None:
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["year", "quarter", "campus", "quarterly_pue", "ttm_pue"],
                           lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def load_quarterly(path) -> dict:
    """{(campus, year, quarter): quarterly PUE as float}."""
    out = {}
    with open(path, encoding="utf-8") as f:
        for r in csv.DictReader(f):
            if r["quarterly_pue"]:
                out[(r["campus"], int(r["year"]), int(r["quarter"]))] = float(r["quarterly_pue"])
    return out
