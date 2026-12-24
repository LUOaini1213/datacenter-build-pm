"""Recalculate the workbook in a spreadsheet program and compare it with Python (Windows, WPS or Excel).

Three runs on temporary copies:
  1. as committed: every formula must give the value Python stored in the file;
  2. one yellow cell changed (extra units of CE-07 arrive 20 days sooner): the workbook must match a workbook
     built by Python from the changed input;
  3. the notice period changed from 14 to 30 days, which rules out one overtime activity of CE-11: same comparison.
Writes results/workbook_check.json.  `--check` only tests that the record belongs to the committed workbook.
`--same FILE` compares a rebuilt copy with the committed workbook cell by cell; it needs no spreadsheet program.
"""
from __future__ import annotations

import copy
import hashlib
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

import openpyxl

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))
from dcpm import workbook  # noqa: E402
from dcpm import change_impact as ci  # noqa: E402
from dcpm.jsonio import dump_json, load_json  # noqa: E402

BOOK = ROOT / "change_control" / "change_impact.xlsx"
RECORD = ROOT / "results" / "workbook_check.json"
TOL = 1e-6


def content_hash(path) -> str:
    """Hash of the parts inside the file; the zip container itself may differ between systems."""
    h = hashlib.sha256()
    with zipfile.ZipFile(path) as z:
        for name in sorted(z.namelist()):
            h.update(name.encode() + b"\0" + z.read(name) + b"\0")
    return h.hexdigest()


def compare(got_path, want_path) -> tuple[int, list[str]]:
    formulas = openpyxl.load_workbook(want_path)
    want, got = openpyxl.load_workbook(want_path, data_only=True), openpyxl.load_workbook(got_path, data_only=True)
    count, wrong = 0, []
    for ws in formulas:
        for line in ws.iter_rows():
            for c in line:
                if c.data_type != "f":
                    continue
                count += 1
                a, b = got[ws.title][c.coordinate].value, want[ws.title][c.coordinate].value
                same = abs(a - b) <= TOL if isinstance(a, (int, float)) and isinstance(b, (int, float)) else a == b
                if not same:
                    wrong.append(f"{ws.title}!{c.coordinate}: {a!r}, expected {b!r}")
    return count, wrong


def same_book(other_path) -> list[str]:
    """Differences between another copy of the workbook and the committed one: sheets, text, formulas and stored values."""
    a, b = openpyxl.load_workbook(other_path), openpyxl.load_workbook(BOOK)
    if a.sheetnames != b.sheetnames:
        return [f"sheets {a.sheetnames} instead of {b.sheetnames}"]
    wrong = compare(other_path, BOOK)[1]
    for ws in b:
        if a[ws.title].dimensions != ws.dimensions:
            wrong.append(f"{ws.title}: range {a[ws.title].dimensions} instead of {ws.dimensions}")
        for line in ws.iter_rows():
            for c in line:
                x, y = a[ws.title][c.coordinate].value, c.value
                close = abs(x - y) <= TOL if isinstance(x, (int, float)) and isinstance(y, (int, float)) else x == y
                if not close:
                    wrong.append(f"{ws.title}!{c.coordinate}: {x!r} instead of {y!r}")
    return wrong


def recalculate(path, *change) -> str:
    cmd = ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(ROOT / "tools" / "recalculate.ps1"),
           "-Path", str(path)]
    if change:
        cmd += ["-Sheet", change[0], "-Cell", change[1], "-Value", str(change[2])]
    p = subprocess.run(cmd, capture_output=True, text=True, timeout=110)
    if p.returncode or not p.stdout.strip():
        raise SystemExit(p.stderr or "no answer from the spreadsheet program")
    return p.stdout.strip().splitlines()[-1]


def main() -> int:
    if "--same" in sys.argv:
        wrong = same_book(sys.argv[sys.argv.index("--same") + 1])
        print("\n".join(wrong[:20]) or "the rebuilt workbook has the same cells as the committed one")
        return 1 if wrong else 0
    if "--check" in sys.argv:
        fresh = load_json(RECORD)["content_sha256"] == content_hash(BOOK)
        print("workbook check belongs to the committed workbook" if fresh else "STALE: run tools/check_workbook.py")
        return 0 if fresh else 1
    import run_change_impact as run
    tmp = Path(tempfile.mkdtemp(prefix="dcpm_book_"))
    try:
        same = tmp / "same.xlsx"
        shutil.copy(BOOK, same)
        app = recalculate(same)
        count, wrong = compare(same, BOOK)
        cfg = ci.load_events(ROOT / "config" / "change_events.json")
        cfg2 = copy.deepcopy(cfg)
        step = next(s for e in cfg2["events"] for s in e["steps"] if s["id"] == "CE-07.2")
        old, step["days"] = step["days"], step["days"] - 20
        cell = next(f"E{r[0].row}" for r in openpyxl.load_workbook(BOOK)["Event steps"].iter_rows(min_row=6)
                    if r[2].value == "CE-07.2")
        keep = load_json(ROOT / "results" / "change_impact.json")
        cfg3 = copy.deepcopy(cfg)
        cfg3["recovery"]["notice_days"] = 30
        notice = next(f"B{r[0].row}" for r in openpyxl.load_workbook(BOOK)["Assumptions"].iter_rows(min_row=5)
                      if str(r[0].value).startswith("Notice"))
        checks = []
        for name, c2, sheet, at, value in (("days", cfg2, "Event steps", cell, step["days"]),
                                           ("notice", cfg3, "Assumptions", notice, 30)):
            plan, out, _ = run.study(c2, keep=keep)
            expected, changed = tmp / f"{name}_expected.xlsx", tmp / f"{name}.xlsx"
            workbook.write(expected, plan, c2, out)
            shutil.copy(BOOK, changed)
            recalculate(changed, sheet, at, value)
            checks.append(compare(changed, expected))
        (count2, wrong2), (count3, wrong3) = checks
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    dump_json(RECORD, {"program": app, "formulas": count, "different_from_python": len(wrong),
                       "changed_input": {"step": "CE-07.2", "cell": f"Event steps!{cell}", "from_days": old,
                                         "to_days": step["days"], "formulas": count2,
                                         "different_from_python": len(wrong2)},
                       "changed_notice": {"cell": f"Assumptions!{notice}", "from_days": cfg["recovery"]["notice_days"], "to_days": 30,
                                          "formulas": count3, "different_from_python": len(wrong3)},
                       "content_sha256": content_hash(BOOK)})
    print(app, count, "formulas,", len(wrong), "different; after the changes", count2, len(wrong2), count3, len(wrong3))
    print("\n".join((wrong + wrong2 + wrong3)[:15]))
    return 1 if wrong or wrong2 or wrong3 else 0


if __name__ == "__main__":
    sys.exit(main())
