"""The fetch scripts must never replace committed inputs silently."""
import importlib.util
import json

import pytest


def load_script(root, name):
    spec = importlib.util.spec_from_file_location(name, root / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def page(pue):
    return (f"<p>2025 PUE Yearly Report</p><p>Quarter 01</p>"
            f"<table><tr><td>Town A</td><td>{pue}</td><td>1.10</td></tr></table>")


@pytest.fixture
def google(root, tmp_path, monkeypatch):
    mod = load_script(root, "fetch_google_pue")
    monkeypatch.setattr(mod, "ROOT", tmp_path)
    (tmp_path / "data" / "raw" / "google").mkdir(parents=True)
    (tmp_path / "data" / "derived").mkdir()
    (tmp_path / "data" / "raw_manifest.json").write_text("{}", encoding="utf-8")
    table = tmp_path / "data" / "derived" / "google_pue_quarterly.csv"
    mod.write_csv(mod.parse_efficiency_html(page("1.08")), table)
    return mod, tmp_path / "data" / "raw" / "google" / "efficiency.html", table


def test_google_fetch_keeps_table_when_figures_change(google):
    mod, html, table = google
    before = table.read_bytes()
    html.write_text(page("1.08") + "<!-- new bytes, same figures -->", encoding="utf-8")
    assert mod.main() == 0 and table.read_bytes() == before
    html.write_text(page("1.19"), encoding="utf-8")
    assert mod.main() == 1 and table.read_bytes() == before
    assert mod.main(accept_new=True) == 0 and b"1.19" in table.read_bytes()


def test_weather_fetch_keeps_committed_hash_on_mismatch(root, tmp_path, monkeypatch):
    mod = load_script(root, "fetch_weather")
    raw, manifest = tmp_path / "raw", tmp_path / "raw_manifest.json"
    raw.mkdir()
    (tmp_path / "config").mkdir()
    (tmp_path / "config" / "stations.json").write_text(json.dumps(
        {"years": [2024], "china_candidates": [{"ghcnh_id": "X1"}], "google_campuses": []}), encoding="utf-8")
    (raw / "GHCNh_X1_2024.psv").write_text("changed", encoding="utf-8")
    entry = {"url": "u", "sha256": "0" * 64, "bytes": 1, "retrieved": "2026-11-15"}
    manifest.write_text(json.dumps({"files": {"GHCNh_X1_2024.psv": entry}}), encoding="utf-8")
    monkeypatch.setattr(mod, "ROOT", tmp_path)
    monkeypatch.setattr(mod, "RAW", raw)
    monkeypatch.setattr(mod, "MANIFEST", manifest)
    for _ in range(2):          # a second run must not turn green either
        assert mod.main() == 1
        assert json.loads(manifest.read_text(encoding="utf-8"))["files"]["GHCNh_X1_2024.psv"] == entry
