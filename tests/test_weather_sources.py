import csv
import hashlib
import json

import numpy as np
import pandas as pd
import pytest

from dcpm import benchmarks, google_pue, jsonio, weather

COLS = ["DATE", "ELEVATION", "temperature", "temperature_Quality_Code", "dew_point_temperature",
        "dew_point_temperature_Quality_Code", "station_level_pressure",
        "station_level_pressure_Quality_Code", "wet_bulb_temperature"]


def write_psv(path, rows):
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, delimiter="|")
        w.writerow(["STATION"] + COLS)
        for r in rows:
            w.writerow(["X"] + r)


def test_fill_series_interpolates_short_gaps():
    v, flag = weather.fill_series(np.array([1.0, np.nan, np.nan, 4.0, 5.0]))
    assert v.tolist() == pytest.approx([1, 2, 3, 4, 5])
    assert flag.tolist() == [0, 1, 1, 0, 0]


def test_fill_series_long_gap_uses_same_hour_of_neighbouring_days():
    n = 24 * 5
    base = np.tile(np.arange(24.0), 5) + np.repeat(np.arange(5.0), 24)     # hour + day
    gap = base.copy()
    gap[48:60] = np.nan                                                     # 12 h gap on day 2
    v, flag = weather.fill_series(gap, max_run=5)
    assert flag[48:60].tolist() == [2] * 12 and flag.sum() == 24
    # mean of the same hour on days 0, 1, 3, 4 = hour + 2 = the true value here
    assert v[48:60].tolist() == pytest.approx(base[48:60].tolist())
    assert len(v) == n
    edge = np.array([np.nan, 2.0, 3.0])
    v2, f2 = weather.fill_series(edge)
    assert f2[0] == 2 and not np.isnan(v2[0])                               # leading gap cannot be interpolated


def test_fill_series_run_length_limit():
    x = np.array([0.0] + [np.nan] * 5 + [6.0] + [1.0] * 30)
    v, flag = weather.fill_series(x, max_run=5)
    assert flag[1:6].tolist() == [1] * 5 and v[1:6].tolist() == pytest.approx([1, 2, 3, 4, 5])
    v, flag = weather.fill_series(x, max_run=4)
    assert flag[1:6].tolist() == [2] * 5


def test_read_ghcnh_applies_quality_codes(tmp_path):
    p = tmp_path / "s.psv"
    write_psv(p, [["2024-01-01T00:00:00", "100.0", "10.0", "1", "5.0", "1", "1000.0", "1", "7.3"],
                  ["2024-01-01T01:00:00", "100.0", "99.0", "3", "6.0", "1", "", "", ""],
                  ["2024-01-01T02:00:00", "100.0", "12.0", "s", "7.0", "2", "1001.0", "5", ""],
                  ["2024-01-01T03:00:00", "100.0", "13.0", "", "8.0", "A", "bad", "1", ""]])
    rec, qc = weather.read_ghcnh(p)
    assert qc["records"] == 4 and qc["elevation_m"] == 100.0
    assert qc["t_rejected_qc"] == 2 and qc["td_rejected_qc"] == 1 and qc["p_rejected_qc"] == 0
    assert rec["t"].isna().tolist() == [False, True, True, False]
    assert rec["td"].isna().tolist() == [False, False, True, False]
    assert rec["p"].isna().tolist() == [False, True, False, True]
    assert rec["wb_noaa"].iloc[0] == 7.3


def test_hourly_series_snaps_fills_and_bins(tmp_path):
    rows = []
    for h in pd.date_range("2023-01-01", "2024-01-01", freq="3h", inclusive="left"):
        rows.append([h.strftime("%Y-%m-%dT%H:%M:%S"), "500.0", f"{10 + h.hour / 3:.1f}", "1",
                     "8.0", "1", "", "", ""])
    rows.append(["2023-01-01T00:20:00", "500.0", "50.0", "1", "8.0", "1", "", "", ""])   # further from the hour
    p = tmp_path / "s.psv"
    write_psv(p, rows)
    rec, qc = weather.read_ghcnh(p)
    hourly = weather.hourly_series(rec, 2023, qc["elevation_m"])
    cov = weather.coverage(hourly)
    assert cov["hours"] == 8760 and cov["observed"] == 2920 and cov["interpolated"] == 5838
    assert cov["climatological_fill"] == 2            # the two hours after the last report of the year
    assert hourly["tdb"].iloc[0] == 10.0              # the 00:00 report wins over the 00:20 one
    assert hourly["tdb"].iloc[1] == pytest.approx(10.0 + 1 / 3)
    assert hourly["p_hpa"].iloc[0] == pytest.approx(1013.25 * (1 - 2.25577e-5 * 500) ** 5.2559)
    assert (hourly["tdp"] <= hourly["tdb"]).all() and (hourly["twb"] <= hourly["tdb"] + 1e-9).all()
    assert hourly["quarter"].iloc[0] == 1 and hourly["quarter"].iloc[-1] == 4
    bins = weather.bin_hours(hourly)
    assert bins["hours"].sum() == 8760
    assert bins.groupby("quarter")["hours"].sum().tolist() == [2160, 2184, 2208, 2208]
    assert set(np.round(bins["tdb"] * 2) == bins["tdb"] * 2) == {True}       # 0.5 K bins
    dc = weather.design_conditions(hourly)
    assert dc["tdb_mean_c"] == pytest.approx(hourly["tdb"].mean())
    assert dc["twb_p99_6_c"] <= dc["twb_max_c"] and dc["tdb_p99_6_c"] <= 17.0


def test_wetbulb_check_uses_observed_hours_only():
    idx = pd.date_range("2024-01-01", periods=4, freq="h")
    h = pd.DataFrame({"twb": [5.0, 6.0, 7.0, 8.0], "wb_noaa": [5.5, 6.0, np.nan, 9.0],
                      "flag": [0, 0, 0, 1]}, index=idx)
    c = weather.wetbulb_check(h)
    assert c["n"] == 2 and c["mean_abs_diff_k"] == pytest.approx(0.25) and c["bias_k"] == pytest.approx(-0.25)
    assert c["max_abs_diff_k"] == pytest.approx(0.5)
    assert weather.wetbulb_check(h.assign(wb_noaa=np.nan)) == {"n": 0}


def test_google_parser_keeps_figures_only(tmp_path):
    html = """<html><script>var x = "<td>9.99</td>";</script><body>
    <p>2025 PUE Yearly Report</p><p>Quarter 01</p><p>Quarter 02</p><p>Quarter 01</p>
    <table><tr><th>Campuses</th><th>Quarterly PUE</th><th>TTM PUE</th></tr>
    <tr><td>Fleet</td><td>1.08</td><td>1.09</td></tr>
    <tr><td>Alpha, Somewhere</td><td>1.1</td><td>1.12*</td></tr>
    <tr><td>Beta</td><td>N/A</td><td></td></tr></table>
    <p>Quarter 02</p><table><tr><td>Alpha, Somewhere</td><td>1.20</td><td>1.15</td></tr></table>
    <table><tr><td>Alpha, Somewhere</td><td>9.00</td><td>9.00</td></tr></table>
    </body></html>"""
    rows = google_pue.parse_efficiency_html(html)
    assert rows == [
        {"year": 2025, "quarter": 1, "campus": "Fleet", "quarterly_pue": "1.08", "ttm_pue": "1.09"},
        {"year": 2025, "quarter": 1, "campus": "Alpha, Somewhere", "quarterly_pue": "1.1", "ttm_pue": "1.12"},
        {"year": 2025, "quarter": 2, "campus": "Alpha, Somewhere", "quarterly_pue": "1.20", "ttm_pue": "1.15"}]
    out = tmp_path / "g.csv"
    google_pue.write_csv(rows, out)
    q = google_pue.load_quarterly(out)
    assert q == {("Fleet", 2025, 1): 1.08, ("Alpha, Somewhere", 2025, 1): 1.1, ("Alpha, Somewhere", 2025, 2): 1.2}


def test_committed_google_figures_are_plausible(root):
    q = google_pue.load_quarterly(root / "data" / "derived" / "google_pue_quarterly.csv")
    assert len(q) > 900 and all(1.0 < v < 1.5 for v in q.values())
    assert q[("Singapore", 2024, 3)] == 1.13 and q[("Dublin, Ireland", 2025, 1)] == 1.08
    text = (root / "data" / "derived" / "google_pue_quarterly.csv").read_text(encoding="utf-8")
    assert text.splitlines()[0] == "year,quarter,campus,quarterly_pue,ttm_pue"


def test_benchmark_derivations_hand_values(root):
    rows = benchmarks.load(root / "config" / "benchmarks.csv")
    assert benchmarks.numbers(rows["C7"]) == [38.0, 15680.0, 8.0, 1.2]
    d = benchmarks.derived(rows)
    # 4610.6 / ((668283 - 613583) x 2.34 / 1000) = 4610.6 / 127.998 = 36.02
    assert d["gds_capex_rmb_m_per_mw"] == pytest.approx(36.02, abs=0.01)
    assert d["vnet_capex_rmb_m_per_mw"] == pytest.approx(8240.0 / 403.0)
    assert d["zhongwei_capex_rmb_m_per_mw"] == pytest.approx(3800.0 / 125.44)
    assert d["capex_rmb_m_per_mw"] == {"low": pytest.approx(20.447, abs=1e-3), "base": pytest.approx(30.293, abs=1e-3),
                                       "high": pytest.approx(36.02, abs=0.01)}
    # mean utilised area = (613583 x 0.738 + 668283 x 0.755) / 2 = 478689 sqm
    assert d["gds_utilised_area_mean_sqm"] == pytest.approx(478689, abs=1)
    assert d["gds_rent_rmb_per_kw_month"] == pytest.approx(10373.4e6 / (478689.0 * 2.34 * 12), rel=1e-5)
    assert d["utilisation"] == {"low": 0.701, "base": 0.755, "high": 0.9}
    assert d["construction_period_days"]["V5_midpoint"] == pytest.approx(13.5 * 30.4375)
    assert d["construction_period_days"]["C6_operate_minus_start"] == pytest.approx(18 * 30.4375)
    assert d["construction_period_target_days"] == pytest.approx((13.5 * 30.4375 + 18 * 30.4375) / 2)
    assert d["policy_pue_hub"] == 1.2 and d["policy_pue_non_hub"] == 1.25
    assert d["policy_utilisation_floor"] == 0.6 and d["shaoguan_2022_pue"] == 1.25
    assert d["design_pue_approvals"]["C1"] == 1.248 and d["design_pue_approvals"]["B1"] == 1.147


def test_benchmark_table_is_complete(root):
    rows = benchmarks.load(root / "config" / "benchmarks.csv")
    assert len(rows) >= 30
    for r in rows.values():
        assert r["retrieved"] == "2026-11-15" and r["used_for"]
        if r["category"] == "derived":
            assert r["derived_from"] and not r["url"]
        else:
            assert r["url"].startswith("http") and r["issuer"] and r["published"] and r["page_section"]


def test_raw_manifest_matches_station_list(root):
    man = json.loads((root / "data" / "raw_manifest.json").read_text(encoding="utf-8"))
    cfg = json.loads((root / "config" / "stations.json").read_text(encoding="utf-8"))
    ids = {s["ghcnh_id"] for s in cfg["china_candidates"] + cfg["google_campuses"]}
    assert set(man["files"]) == {f"GHCNh_{i}_{y}.psv" for i in ids for y in cfg["years"]}
    assert all(len(v["sha256"]) == 64 and v["url"].startswith("https://www.ncei.noaa.gov/") for v in man["files"].values())
    assert len(man["google_efficiency_page"]["sha256"]) == 64
    for i in ids:
        for y in cfg["years"]:
            assert (root / "data" / "derived" / "bins" / f"{i}_{y}.csv").exists()
    raw = root / "data" / "raw" / "ghcnh"
    if raw.exists():        # only on a machine that has fetched the raw files
        for name, meta in list(man["files"].items())[:3]:
            if (raw / name).exists():
                assert hashlib.sha256((raw / name).read_bytes()).hexdigest() == meta["sha256"]


def test_jsonio_cleans_numpy_and_nan(tmp_path):
    obj = {"a": np.float64(1.23456789), "b": np.int64(3), "c": [np.nan, float("inf"), -0.0000001],
           "d": np.array([1.5, 2.5]), "e": np.bool_(True), 5: "k", "t": (1, 2)}
    assert jsonio.clean(obj) == {"a": 1.234568, "b": 3, "c": [None, None, 0.0], "d": [1.5, 2.5],
                                 "e": True, "5": "k", "t": [1, 2]}
    p = tmp_path / "x" / "o.json"
    jsonio.dump_json(p, obj)
    assert b"\r" not in p.read_bytes() and jsonio.load_json(p)["a"] == 1.234568
    jsonio.write_text(tmp_path / "t.txt", "a\nb\n")
    assert (tmp_path / "t.txt").read_bytes() == b"a\nb\n"
