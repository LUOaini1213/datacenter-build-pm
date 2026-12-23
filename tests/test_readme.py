"""README.md is generated: it must regenerate byte-for-byte from results/*.json
and every number in it must be present in results/*.json."""
import json
import os
import re
from pathlib import Path

import pytest

from dcpm import readme

NUM = re.compile(r"\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?")
PLAIN = re.compile(r"\d+(?:\.\d+)?")


def strip_links(text: str) -> str:
    text = re.sub(r"\]\([^)]*\)", "]", text)          # markdown link and image targets
    return re.sub(r"https?://\S+", " ", text)


def leaves(obj, numbers, strings):
    if isinstance(obj, dict):
        for k, v in obj.items():
            strings.append(str(k))
            leaves(v, numbers, strings)
    elif isinstance(obj, list):
        for v in obj:
            leaves(v, numbers, strings)
    elif isinstance(obj, bool) or obj is None:
        return
    elif isinstance(obj, (int, float)):
        numbers.append(float(obj))
    else:
        strings.append(str(obj))


def number_index(results: dict):
    numbers, strings = [], []
    leaves(results, numbers, strings)
    tokens = set()
    for s in strings:
        tokens.update(PLAIN.findall(s))
    return numbers, tokens


def unmatched(text: str, numbers, tokens) -> list[str]:
    """README number tokens that are neither a literal token of a results string/key
    nor a rounding of a results number (x100 allowed only when followed by %)."""
    bad = []
    body = strip_links(text)
    for m in NUM.finditer(body):
        tok = m.group(0).replace(",", "")
        if tok in tokens:
            continue
        dec = len(tok.split(".")[1]) if "." in tok else 0
        x = float(tok)
        tol = 0.5 * 10 ** -dec + 1e-9
        scales = [1.0, 100.0] if re.match(r"\s?%", body[m.end():m.end() + 2]) else [1.0]
        if not any(abs(abs(v) * sc - x) <= tol for v in numbers for sc in scales):
            bad.append(tok)
    return bad


def test_first_line_is_exact(root):
    first = (root / "README.md").read_text(encoding="utf-8").splitlines()[0]
    assert first == ("This is a personal desk study on public information and a hypothetical site, "
                     "not a real project or design.")
    assert readme.FIRST_LINE == first


def test_readme_regenerates_from_results(root):
    built = readme.build(readme.load_results(root / "results"))
    on_disk = (root / "README.md").read_bytes().decode("utf-8")
    assert "\r" not in on_disk
    assert built == on_disk


def test_every_readme_number_is_in_results(root, results):
    numbers, tokens = number_index(results)
    text = (root / "README.md").read_text(encoding="utf-8")
    assert len(NUM.findall(strip_links(text))) > 400          # the check is not vacuous
    assert unmatched(text, numbers, tokens) == []


def test_number_check_catches_changes(root, results):
    numbers, tokens = number_index(results)
    text = (root / "README.md").read_text(encoding="utf-8")
    assert unmatched(text + "\nExtra claim: 73,519.37 units.", numbers, tokens) == ["73519.37"]
    assert unmatched("PUE 9.4321", numbers, tokens) == ["9.4321"]
    v = results["feasibility"]["selected"]["npv_rmb_m"]
    assert unmatched(f"NPV {v:,.1f}", numbers, tokens) == []
    assert unmatched(f"NPV {v + 0.31:,.1f}", numbers, tokens) != []
    irr = results["feasibility"]["selected"]["irr"]
    assert unmatched(f"IRR {100 * irr:.1f} %", numbers, tokens) == []
    assert unmatched(f"IRR {100 * irr:.3f} of something", [irr], set()) != []      # x100 only with a percent sign
    assert unmatched("see https://example.org/a/123456789.html and [x](y/987654321.png)", [], set()) == []


def test_readme_builder_prose_has_no_digits_of_its_own(root):
    """Blank every results value out of the README; what is left must be free of digits
    apart from identifiers stored in results (checked by the test above)."""
    src = (root / "src" / "dcpm" / "readme.py").read_text(encoding="utf-8")
    body = src[src.index("def build("):]
    literals = re.findall(r'"((?:[^"\\]|\\.)*)"', re.sub(r"\{[^{}]*\}", "", body))
    with_digits = [s for s in literals if re.search(r"\d", s)]
    allowed = re.compile(r"^(P10|P50|P80|P90|V4|C8|G6|G7|G1|V2|R1|G2|C1|C7|P1|P6|[A-Z]\d)$")
    for s in with_digits:
        for tok in re.findall(r"[A-Za-z]*\d[\w.]*", s):
            assert allowed.match(tok) or tok in ("results/", "A1.", "A2.", "A3.", "A4.", "A5."), (tok, s)


def test_required_sections_present(root):
    text = (root / "README.md").read_text(encoding="utf-8")
    for heading in ("## What is real, what is calibrated, what is synthetic", "## Limitations", "## 中文摘要",
                    "## B. Design review record", "## D. Acceptance and post-evaluation"):
        assert heading in text
    for word in ("**Real**", "**Calibrated**", "**Synthetic**", "**Assumption**"):
        assert word in text


def test_meta_test_count_is_current(request, results):
    if request.config.getoption("keyword") or request.config.getoption("markexpr"):
        pytest.skip("partial run")
    if any(str(a).endswith(".py") or "::" in str(a) for a in request.config.args):
        pytest.skip("partial run")
    assert results["meta"]["tests_collected"] == request.session.testscollected


def test_no_local_paths_or_private_names(root):
    pattern = re.compile(r"[A-Za-z]:[\\/]{1,2}Users|/c/Users|/home/[a-z]+/|@(gmail|qq|outlook|163)\.", re.I)
    skip = {".git", ".venv", ".mutants", "raw", "__pycache__", "figures"}
    hits = []
    for folder, dirs, files in os.walk(root):
        dirs[:] = [d for d in dirs if d not in skip]
        for name in files:
            p = Path(folder) / name
            if p.suffix in (".py", ".md", ".json", ".csv", ".yml", ".txt", ".ini", ".cfg", "")                     and name != "test_readme.py":
                if pattern.search(p.read_text(encoding="utf-8", errors="ignore")):
                    hits.append(str(p.relative_to(root)))
    assert hits == []
    lic = (root / "LICENSE").read_text(encoding="utf-8")
    assert "MIT License" in lic and "LUOaini1213" in lic
    assert json.loads((root / "config" / "assumptions.json").read_text(encoding="utf-8"))["_note"]
