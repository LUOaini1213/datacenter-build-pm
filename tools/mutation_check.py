"""Plant faults in the change-impact code one at a time and require a failing test for each.

  python tools/mutation_check.py            # run, write results/mutation_change.json
  python tools/mutation_check.py --seconds 60     # stop after about a minute, run again to continue
  python tools/mutation_check.py --check    # fail if the record is older than the code

Works in a temporary copy.  The unchanged copy must pass first, or nothing is scored.  An interrupted run
continues where it stopped (progress file in the system temp folder, valid only for the same code).
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RECORD = ROOT / "results" / "mutation_change.json"
FILES = ("change_impact", "msproject", "workbook")
TESTS = "tests/test_change_impact.py"
SKIP = "not mutation_record"                       # that test reads this record
FAST = "not mutation_record and not workbook and not files_carry"     # enough for faults outside workbook.py
COPY = ("src", "tests", "tools", "scripts", "config", "ledger", "results", "change_control", "docs", "README.md", "pytest.ini")
# (file, what is wrong, original text, planted text)
FAULTS = [
    ("change_impact", "steps may start before the event day", 'rel.append((start, k, "FS", float(e["day"])))', 'rel.append((start, k, "FS", 0.0))'),
    ("change_impact", "held activities are not held", 'rel += [(k, ids.index(h), "FS", 0.0) for h in s["holds"]]', 'pass'),
    ("change_impact", "steps ignore the work they follow", 'rel += [(ids.index(a), k, "FS", 0.0) for a in s["after"]]', 'pass'),
    ("change_impact", "float measured to the latest finish", 'latest = plan.at(h, "ls")', 'latest = plan.at(h, "lf")'),
    ("change_impact", "all of the slip counted as float used", 'used = min(latest - before, slip)', 'used = slip'),
    ("change_impact", "float left ignores what was used", '"float_left": latest - before - used', '"float_left": latest - before'),
    ("change_impact", "added days include the float", 'max(0.0, fin[s["id"]] - latest)', 'max(0.0, fin[s["id"]] - before)'),
    ("change_impact", "chain adds steps that run beside each other", 'max([end[a] for a in s["after"] if a in end], default=0.0)', 'sum(end.values())'),
    ("change_impact", "rule of thumb forgets the float", 'max(0.0, extra - plan.at(gov["float_of"], "tf"))', 'extra'),
    ("change_impact", "started work may be held", 'if plan.at(h, "es") < e["day"]:', 'if plan.at(h, "ef") < e["day"]:'),
    ("change_impact", "overtime without its limit", 'days = min(d / (1.0 + gain), r["overtime_limit_days"])', 'days = d / (1.0 + gain)'),
    ("change_impact", "overtime hours count in full", '* r["overtime_efficiency"]', ''),
    ("change_impact", "overtime paid at the normal rate", ' * r["overtime_pay_multiple"]', ''),
    ("change_impact", "overlap without crowding and rework", 'd[j] += x["extra"]', 'pass'),
    ("change_impact", "second activity may finish before the first", 'rel.append((i, j, "FF", 0.0))', 'pass'),
    ("change_impact", "no notice before a measure starts", 'event_day + r["notice_days"] - TOL', 'event_day - TOL'),
    ("change_impact", "factory work may go on overtime", ' and x[a]["risk"] in r["overtime_risk_classes"]', ''),
    ("change_impact", "dearest option first", 'best = min(gains, key', 'best = max(gains, key'),
    ("change_impact", "unneeded options are kept", 'chosen = rest', 'pass'),
    ("change_impact", "float measured on the earlier of two predecessors", 'measured = max(after, key', 'measured = min(after, key'),
    ("msproject", "start-to-start links exported as finish-to-start", '"SS": 3}', '"SS": 1}'),
    ("msproject", "lag exported in the wrong unit", 'lag * MINUTES * 10', 'lag * MINUTES'),
    ("msproject", "end of day shown as next morning", 'if finish and m == 0 and total > 0:', 'if False:'),
    ("workbook", "added days formula subtracts nothing", 'f"=MAX(0,M{q}-N{q})", x["completion_days"]', 'f"=M{q}", x["float_used"]'),
    ("workbook", "matrix shows float left as float used", '("N", "P", "float_used")', '("N", "Q", "float_left")'),
    ("workbook", "overtime switch ignores the notice period", 'f"=IF(H{q}{after_notice},1,0)"', 'f"={int(a in can)}"'),
]


def code_hash() -> str:
    h = hashlib.sha256()
    for f in [f"src/dcpm/{m}.py" for m in FILES] + ["tools/mutation_check.py"]:
        h.update((ROOT / f).read_bytes().replace(b"\r\n", b"\n"))
    return h.hexdigest()


def run(work: Path, select: str = SKIP) -> tuple[bool, str]:
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", OMP_NUM_THREADS="2")
    p = subprocess.run([sys.executable, "-m", "pytest", "-x", "-q", "-p", "no:cacheprovider", TESTS, "-k", select], cwd=work,
                       env=env, capture_output=True, text=True, timeout=900)
    m = re.search(r"^FAILED \S*::(\w+)", p.stdout, flags=re.M)
    return p.returncode == 0, m.group(1) if m else p.stdout.strip().splitlines()[-1]


def main() -> int:
    if "--check" in sys.argv:
        fresh = json.loads(RECORD.read_text(encoding="utf-8"))["code_sha256"] == code_hash()
        print("planted-fault record matches the code" if fresh else "STALE: run tools/mutation_check.py")
        return 0 if fresh else 1
    limit = float(sys.argv[sys.argv.index("--seconds") + 1]) if "--seconds" in sys.argv else float("inf")
    began = time.time()
    work = Path(tempfile.mkdtemp(prefix="dcpm_faults_"))
    try:
        for item in COPY:
            s = ROOT / item
            if s.is_dir():
                shutil.copytree(s, work / item, ignore=shutil.ignore_patterns("__pycache__"))
            else:
                shutil.copy(s, work / item)
        part = Path(tempfile.gettempdir()) / f"dcpm_faults_{code_hash()[:16]}.json"
        if not part.exists():
            ok, why = run(work)
            if not ok:
                raise SystemExit(f"the unchanged copy fails: {why}")
            print("unchanged copy passes", flush=True)
            part.write_text("[]", encoding="utf-8")
        rows = json.loads(part.read_text(encoding="utf-8"))
        for mod, what, old, new in FAULTS[len(rows):]:
            if time.time() - began > limit:
                print(f"{len(rows)} of {len(FAULTS)} done, run again to continue")
                return 2
            path = work / "src" / "dcpm" / f"{mod}.py"
            text = path.read_text(encoding="utf-8")
            if text.count(old) != 1:
                raise SystemExit(f"text to change occurs {text.count(old)} times: {old}")
            path.write_text(text.replace(old, new), encoding="utf-8", newline="\n")
            ok, why = run(work, "workbook" if mod == "workbook" else FAST)
            path.write_text(text, encoding="utf-8", newline="\n")
            rows.append({"file": f"{mod}.py", "fault": what, "caught": not ok, "by": why if not ok else None})
            part.write_text(json.dumps(rows), encoding="utf-8")
            print("caught  " if not ok else "SURVIVED", what, "|", why, flush=True)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    part.unlink(missing_ok=True)
    now = {"mutants": len(rows), "caught": sum(r["caught"] for r in rows),
           "missed": [r["fault"] for r in rows if not r["caught"]]}
    old = json.loads(RECORD.read_text(encoding="utf-8")) if RECORD.exists() else {}
    out = {"first_run": old.get("first_run", now), **now, "faults": rows, "code_sha256": code_hash()}
    RECORD.write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(f"{out['caught']} of {out['mutants']} caught")
    return 0 if out["caught"] == out["mutants"] else 1


if __name__ == "__main__":
    sys.exit(main())
