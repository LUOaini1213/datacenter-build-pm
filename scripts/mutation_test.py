"""Mutation testing with a control mutant.

  python scripts/mutation_test.py --label first     # record the first run
  python scripts/mutation_test.py --label final     # record the run after adding tests
  python scripts/mutation_test.py --check           # fail if the final run is older than the code

AST mutants (arithmetic, comparison and boolean operators, numeric constants)
are generated for MODULES; a seeded sample is run against the full test
suite in scratch copies of the repository.  Before any mutant is scored:
  1. the unmodified copy must pass (otherwise the harness itself is broken);
  2. the control mutant (project NPV with its sign flipped) must be killed.
Results go to results/mutation.json; the 'first' record is never overwritten
by a 'final' run.  Survivors judged equivalent are listed with a reason in
config/mutation_equivalent.json and reported separately, not hidden.
"""
from __future__ import annotations

import argparse
import ast
import concurrent.futures as cf
import copy
import hashlib
import json
import os
import random
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MODULES = ["energy", "psychro", "finance", "cpm", "evm", "topology", "review", "commissioning",
           "report", "weather", "posteval", "benchmarks", "progress", "ledger"]
PER_MODULE = 14
SEED = 20261117
COPY = ["src", "tests", "config", "data/derived", "results", "ledger", "reports", "templates", "scripts", "tools",
        "change_control", "docs",
        "README.md", "LICENSE", "pytest.ini", "data/raw_manifest.json"]
CONTROL = ("finance", "    return npv(rate, net) / (1.0 + np.asarray(rate, dtype=float))",
           "    return -npv(rate, net) / (1.0 + np.asarray(rate, dtype=float))")

BIN = {ast.Add: ast.Sub, ast.Sub: ast.Add, ast.Mult: ast.Div, ast.Div: ast.Mult}
CMP = {ast.Lt: ast.LtE, ast.LtE: ast.Lt, ast.Gt: ast.GtE, ast.GtE: ast.Gt, ast.Eq: ast.NotEq, ast.NotEq: ast.Eq}
BOOL = {ast.And: ast.Or, ast.Or: ast.And}


def docstring_nodes(tree) -> set[int]:
    out = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.FunctionDef, ast.ClassDef)) and node.body:
            first = node.body[0]
            if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant) and isinstance(first.value.value, str):
                out.add(id(first.value))
    return out


def mutation_points(tree) -> list[tuple[int, str]]:
    """(node index in ast.walk order, kind) for every mutable node."""
    skip = docstring_nodes(tree)
    pts = []
    for i, node in enumerate(ast.walk(tree)):
        if isinstance(node, ast.BinOp) and type(node.op) in BIN:
            pts.append((i, "binop"))
        elif isinstance(node, ast.Compare) and len(node.ops) == 1 and type(node.ops[0]) in CMP:
            pts.append((i, "compare"))
        elif isinstance(node, ast.BoolOp) and type(node.op) in BOOL:
            pts.append((i, "boolop"))
        elif isinstance(node, ast.Constant) and id(node) not in skip and not isinstance(node.value, bool) \
                and isinstance(node.value, (int, float)):
            pts.append((i, "const"))
    return pts


def apply(tree, index: int, kind: str) -> tuple[ast.AST, str]:
    new = copy.deepcopy(tree)
    node = list(ast.walk(new))[index]
    line = getattr(node, "lineno", 0)
    if kind == "binop":
        old = type(node.op).__name__
        node.op = BIN[type(node.op)]()
        desc = f"{old}->{type(node.op).__name__}"
    elif kind == "compare":
        old = type(node.ops[0]).__name__
        node.ops = [CMP[type(node.ops[0])]()]
        desc = f"{old}->{type(node.ops[0]).__name__}"
    elif kind == "boolop":
        old = type(node.op).__name__
        node.op = BOOL[type(node.op)]()
        desc = f"{old}->{type(node.op).__name__}"
    else:
        old = node.value
        node.value = (old + 1) if isinstance(old, int) else (old * 1.5 + 0.1)
        desc = f"{old!r}->{node.value!r}"
    return new, f"L{line} {kind} {desc}"


def build_mutants() -> list[dict]:
    rng = random.Random(SEED)
    out = []
    for mod in MODULES:
        src = (ROOT / "src" / "dcpm" / f"{mod}.py").read_text(encoding="utf-8")
        tree = ast.parse(src)
        pts = mutation_points(tree)
        chosen = sorted(rng.sample(pts, min(PER_MODULE, len(pts))))
        for index, kind in chosen:
            new, desc = apply(tree, index, kind)
            out.append({"id": f"{mod}:{index}:{kind}", "module": mod, "desc": desc,
                        "source": ast.unparse(new) + "\n", "points_in_module": len(pts)})
    return out


def make_copy(dest: Path) -> None:
    for item in COPY:
        s, d = ROOT / item, dest / item
        if s.is_dir():
            shutil.copytree(s, d, ignore=shutil.ignore_patterns("__pycache__", "raw"))
        else:
            d.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(s, d)


def run_tests(work: Path, timeout: int = 900) -> tuple[bool, str]:
    """True if the suite PASSES in this copy."""
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    try:
        r = subprocess.run([sys.executable, "-m", "pytest", "-x", "-q", "-p", "no:cacheprovider"], cwd=work,
                           env=env, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return False, "timeout"
    tail = (r.stdout.strip().splitlines() or [""])[-1]
    return r.returncode == 0, tail


def worker(work: Path, mutants: list[dict]) -> list[dict]:
    res = []
    for m in mutants:
        target = work / "src" / "dcpm" / f"{m['module']}.py"
        original = target.read_text(encoding="utf-8")
        target.write_text(m["source"], encoding="utf-8", newline="\n")
        try:
            passed, tail = run_tests(work)
        finally:
            target.write_text(original, encoding="utf-8", newline="\n")
        res.append({"id": m["id"], "module": m["module"], "desc": m["desc"], "killed": not passed, "tail": tail})
        print(("killed  " if not passed else "SURVIVED"), m["id"], m["desc"], flush=True)
    return res


def source_hash() -> str:
    h = hashlib.sha256()
    for mod in MODULES:
        h.update((ROOT / "src" / "dcpm" / f"{mod}.py").read_bytes().replace(b"\r\n", b"\n"))
    return h.hexdigest()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--label", choices=["first", "final"])
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--workdir", default=None)
    args = ap.parse_args()
    out_path = ROOT / "results" / "mutation.json"
    record = json.loads(out_path.read_text(encoding="utf-8")) if out_path.exists() else {}
    if args.check:
        fresh = record.get("final_run", {}).get("source_sha256") == source_hash()
        print("final mutation run matches the current modules" if fresh else "STALE: modules changed since the final run")
        return 0 if fresh else 1
    if args.label is None:
        ap.error("--label or --check is required")
    if args.label == "first" and "first_run" in record:
        print("first run already recorded; refusing to overwrite")
        return 2
    base = Path(args.workdir) if args.workdir else Path(tempfile.mkdtemp(prefix="dcpm_mut_"))
    base.mkdir(parents=True, exist_ok=True)
    works = []
    for k in range(args.workers):
        w = base / f"w{k}"
        if w.exists():
            shutil.rmtree(w)
        make_copy(w)
        works.append(w)
    t0 = time.time()
    try:
        ok, tail = run_tests(works[0])
        if not ok:
            print("ABORT: unmodified copy does not pass:", tail)
            return 3
        mod, old, new = CONTROL
        target = works[0] / "src" / "dcpm" / f"{mod}.py"
        text = target.read_text(encoding="utf-8")
        if text.count(old) != 1:
            print("ABORT: control mutant anchor not found")
            return 3
        target.write_text(text.replace(old, new), encoding="utf-8", newline="\n")
        ok, tail = run_tests(works[0])
        target.write_text(text, encoding="utf-8", newline="\n")
        if ok:
            print("ABORT: control mutant survived - the suite cannot be trusted to detect mutants")
            return 4
        print("control mutant killed:", tail, flush=True)
        mutants = build_mutants()
        chunks = [mutants[k::args.workers] for k in range(args.workers)]
        with cf.ThreadPoolExecutor(args.workers) as ex:
            results = [r for part in ex.map(worker, works, chunks) for r in part]
    finally:
        shutil.rmtree(base, ignore_errors=True)
    results.sort(key=lambda r: MODULES.index(r["module"]) * 10 ** 6 + int(r["id"].split(":")[1]))
    eq_path = ROOT / "config" / "mutation_equivalent.json"
    equivalent = json.loads(eq_path.read_text(encoding="utf-8")) if eq_path.exists() else {}
    survivors = [r for r in results if not r["killed"]]
    run = {"mutants": len(results), "killed": sum(r["killed"] for r in results), "survived": len(survivors),
           "survivors": [{"id": r["id"], "desc": r["desc"],
                          "equivalent_reason": equivalent.get(r["id"])} for r in survivors],
           "survivors_judged_equivalent": sum(1 for r in survivors if r["id"] in equivalent),
           "survivors_unexplained": sum(1 for r in survivors if r["id"] not in equivalent),
           "by_module": {m: {"mutants": sum(1 for r in results if r["module"] == m),
                             "killed": sum(1 for r in results if r["module"] == m and r["killed"])}
                         for m in MODULES},
           "source_sha256": source_hash(), "tests_collected": json.loads(
               (ROOT / "results" / "meta.json").read_text(encoding="utf-8"))["tests_collected"],
           "seconds": round(time.time() - t0)}
    record.update({"control_mutant": {"module": CONTROL[0], "change": "project NPV sign flipped", "killed": True},
                   "modules": len(MODULES), "per_module_sample": PER_MODULE, "seed": SEED,
                   "operators": "arithmetic, comparison, boolean operators; numeric constants",
                   f"{args.label}_run": run})
    with open(out_path, "w", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(record, indent=1, ensure_ascii=False) + "\n")
    print(f"{args.label}: {run['killed']} / {run['mutants']} killed, {run['survived']} survived")
    return 0


if __name__ == "__main__":
    sys.exit(main())
