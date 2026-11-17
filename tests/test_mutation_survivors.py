"""Tests written after the first mutation run (results/mutation.json, first_run)
to kill its survivors: boundaries, defaults, displayed strings, percentiles
and the reproducibility of the committed synthetic ledger."""
import csv
import io

import numpy as np
import pandas as pd
import pytest

from dcpm import commissioning, cpm, energy, finance, ledger, posteval, progress, project, report, review, topology, weather

from test_control import START, small_net
from test_cpm import net_of

BINS = pd.DataFrame({"tdb": [0.0, 15.0, 30.0], "twb": [-3.0, 10.0, 21.0], "hours": [3000.0, 4000.0, 1760.0]})


# ---------------------------------------------------------------- energy / finance / cpm
def test_trim_chiller_cop_uses_condensing_temperature():
    d = energy.Design(it_design_kw=1000.0, liquid_it_kw=600.0, liquid_capture=0.8)
    c = energy.facility_power(d, energy.Cooling(), np.array([40.0]), np.array([34.0]), 1.0)
    cop = 0.55 * (30.0 + 273.15) / (34 + 4 + 7 - 30.0)             # 11.12, below the cap of 12
    assert cop < 12
    assert float(c["liquid_loop"][0]) == pytest.approx(480.0 * 0.04 + 0.875 * 480.0 / cop)


def test_irr_outside_search_bracket_is_nan():
    assert np.isnan(finance.irr([-100.0, 250.0]))                  # 150 % is above the default upper bound
    assert finance.irr([-100.0, 250.0], hi=2.0) == pytest.approx(1.5)
    assert finance.irr([-100.0, 199.9]) == pytest.approx(0.999, abs=1e-9)


def test_monte_carlo_percentiles_are_exact():
    inp = finance.Inputs(capex_rmb_m=100.0, rent_rmb_kw_month=1000.0, tariff_rmb_kwh=0.5, steady_utilisation=1.0,
                         move_in_months=0.0, draw_factor=1.0, discount_rate=0.1, pue_loads=(0.0, 1.0),
                         pue_values=(1.2, 1.2), it_design_kw=1000.0, phasing=(1.0,), operating_years=5)
    mc = finance.monte_carlo(inp, {"rent_rmb_kw_month": (800.0, 1000.0, 1300.0)}, 300, 4)
    s = mc["npv_samples"]
    assert (mc["npv_p10"], mc["npv_p50"], mc["npv_p90"]) == pytest.approx(tuple(np.percentile(s, [10, 50, 90])))
    assert mc["npv_mean"] == pytest.approx(float(s.mean()))
    sched = cpm.monte_carlo(net_of([3, 4, 2, 2], [("A", "B", "FS", 0), ("A", "C", "FS", 0), ("B", "D", "FS", 0),
                                                  ("C", "D", "FS", 0)]), np.array([3.0, 4.0, 2.0, 2.0]), 300, 4)
    f = sched["finish_samples"]
    assert [sched[k] for k in ("p10", "p50", "p80", "p90")] == pytest.approx(list(np.percentile(f, [10, 50, 80, 90])))


def test_calibrate_scale_search_range_and_boundaries():
    info = [{"id": i, "name": i, "discipline": "civil", "crew": 1.0, "weight": 1.0, "account": "x",
             "risk": "civil", "fixed": fx} for i, fx in (("A", False), ("B", True))]
    n = net_of([10, 20], [("A", "B", "FS", 0)], info)
    assert cpm.calibrate_scale(n, 24.0) == pytest.approx(0.4)      # needs a scale below 0.55
    assert cpm.calibrate_scale(n, 48.0) == pytest.approx(2.8)
    with pytest.raises(ValueError):
        cpm.calibrate_scale(n, 60.0)                               # would need 4.0, above the default upper bound
    with pytest.raises(ValueError):
        cpm.calibrate_scale(n, 22.5)                               # would need 0.25, below the default lower bound
    assert cpm.calibrate_scale(n, 30.0, lo=1.0, hi=2.0) == pytest.approx(1.0, abs=1e-9)   # target at the lower end
    assert cpm.calibrate_scale(n, 40.0, lo=1.0, hi=2.0) == pytest.approx(2.0, abs=1e-9)   # target at the upper end


# ---------------------------------------------------------------- topology
def test_topology_defaults_and_node_sets():
    gens = {a for a, _ in topology.power_edges() if a.startswith("GEN")}
    assert gens == {f"GEN{i}" for i in range(1, 15)}
    assert len(topology.power_states()["utility_outage"]) == 14
    for kind in ("dual", "single"):
        names = topology.nodes(topology.cooling_edges(kind))
        assert {f"CH{i}" for i in range(1, 6)} <= names and "CH6" not in names
        assert {f"DRY{i}" for i in range(1, 5)} <= names and "DRY5" not in names
        assert {f"CDU{i}" for i in range(1, 11)} <= names and "CDU11" not in names
    assert topology.cooling_states()["normal"] == {f"CH{i}" for i in range(1, 6)} | {f"DRY{i}" for i in range(1, 5)}
    assert topology.cooling_states(2, 1)["normal"] == {"CH1", "CH2", "DRY1"}
    # with a single chiller and a single dry cooler each of them is a single point of failure
    spof = topology.single_points_of_failure(topology.cooling_edges("dual", 1, 1, 2), topology.cooling_states(1, 1),
                                             {"HALL_AIR", "HALL_LIQ"})
    assert sorted(spof) == ["CH1", "DRY1"]


# ---------------------------------------------------------------- review / commissioning
@pytest.fixture(scope="module")
def base(assumptions):
    d = {k: v["value"] for k, v in assumptions["design"].items()
         if not isinstance(v["value"], str) or k.endswith("topology")}
    d.update(economiser=True, steady_utilisation=0.755, name="base")
    return d


def test_review_findings_show_the_numbers_used(base):
    ctx = review.context(base, BINS, 33.0, 22.0, 0.575)
    policy = {"limit": 1.2, "source": "P2", "band": 0.02, "utilisation_floor": 0.6}
    rec = {r["rule"]: r for r in review.rules(base, ctx, policy)}
    assert rec["R03"]["finding"] == "15 min vs 15.0 min required"
    assert rec["R06"]["finding"] == "(5 - 1) x 3000 kW = 12000 kW vs 11494 kW"
    assert rec["R07"]["finding"] == "(10 - 1) x 1200 kW = 10800 kW vs 9600 kW"
    assert rec["R08"]["finding"] == f"design PUE {ctx['design_pue']:.3f} (+0.020 = {ctx['design_pue'] + 0.02:.3f})"
    assert rec["R10"]["finding"] == "(1 - 0.8) x 40 kW = 8.0 kW"
    assert rec["R13"]["finding"] == "875 s vs 374 s"
    assert rec["R14"]["finding"] == "75.5%" and rec["R14"]["requirement"] == ">= national floor 60%"
    assert rec["R04"]["finding"].startswith("(14 - 1) x 2000 kW = 26000 kW vs peak ")


def test_review_boundaries_are_inclusive(base):
    ctx = review.context(base, BINS, 33.0, 22.0, 0.575)

    def result(rid, d, policy=None):
        policy = policy or {"limit": 1.2, "source": "P2", "band": 0.02, "utilisation_floor": 0.6}
        return next(r["result"] for r in review.rules(d, ctx, policy) if r["rule"] == rid)
    assert result("R07", dict(base, cdu_count=9)) == "pass"                # (9 - 1) x 1200 = 9600 = liquid heat
    assert result("R07", dict(base, cdu_count=8)) == "fail"
    exact = {"limit": ctx["design_pue"] + 0.02, "source": "P2", "band": 0.02, "utilisation_floor": 0.6}
    assert result("R08", base, exact) == "pass"                            # design PUE + band equal to the limit
    assert result("R06", dict(base, chiller_kw_th=11494.0 / 4)) == "pass"


def test_ist_boundaries_and_displayed_values(base):
    ctx = {"peak_facility_kw": 26000.0, "peak_air_heat_kw": 12000.0, "liquid_heat_kw": 9600.0}
    res = {s["scenario"]: s for s in commissioning.ist(base, ctx)}
    assert res["IST-2"]["result"] == "pass"            # (14 - 1) x 2000 = 26000 = peak
    assert res["IST-2"]["checks"][0]["value"] == "26000 kW vs 26000 kW"
    assert res["IST-3"]["result"] == "pass"            # (5 - 1) x 3000 = 12000 = air-side heat
    assert res["IST-1"]["checks"][0]["value"] == "900 s vs 24 s"
    assert res["IST-1"]["checks"][1]["value"] == "28000 kW vs 26000 kW"
    all_sets = {s["scenario"]: s for s in commissioning.ist(base, dict(ctx, peak_facility_kw=28000.0))}
    assert all_sets["IST-1"]["checks"][1]["pass"] is True                  # 14 x 2000 = 28000 = peak
    assert all_sets["IST-2"]["result"] == "fail"
    edge = commissioning.ist(dict(base, ups_autonomy_min=0.5, generator_start_s=15.0), ctx)
    assert edge[0]["checks"][0]["pass"] is True                            # 30 s = 2 x 15 s
    short = commissioning.ist(dict(base, ups_autonomy_min=0.5, generator_start_s=15.2), ctx)
    assert short[0]["checks"][0]["pass"] is False                          # 30 s < 30.4 s


# ---------------------------------------------------------------- report / posteval / weather
def test_high_severity_open_issue_count(tmp_path):
    pd.DataFrame({"activity_id": ["A"], "baseline_finish": ["2027-01-05"], "planned_pct": [50.0],
                  "actual_pct": [40.0], "baseline_critical": [1], "budget_rmb_m": [10.0]}
                 ).to_csv(tmp_path / "schedule_ledger.csv", index=False)
    pd.DataFrame({"week": [1], "pv": [5.0], "ev": [4.0], "ac": [4.0], "sv": [-1.0], "cv": [0.0], "spi": [0.8],
                  "cpi": [1.0], "eac": [10.0], "vac": [0.0], "spi_flag": ["red"], "cpi_flag": ["green"]}
                 ).to_csv(tmp_path / "evm_weekly.csv", index=False)
    pd.DataFrame({"lot_id": ["1"], "first_result": ["pass"], "status": ["closed"]}).to_csv(
        tmp_path / "quality_lots.csv", index=False)
    pd.DataFrame({"issue_id": ["1", "2", "3", "4"], "severity": ["high", "low", "low", "high"],
                  "status": ["open", "open", "open", "closed"], "overdue": [0, 1, 1, 0]}
                 ).to_csv(tmp_path / "issue_log.csv", index=False)
    pd.DataFrame({"account": ["x"], "ev_rmb_m": [4.0], "ac_rmb_m": [4.0]}).to_csv(
        tmp_path / "investment_by_account.csv", index=False)
    f = report.facts(tmp_path, 1, "2027-01-01")
    assert f == report.facts_plain(tmp_path, 1, "2027-01-01")
    assert (f["issues_raised"], f["issues_open"], f["issues_high_open"], f["issues_overdue"]) == ("4", "3", "1", "2")


def test_account_variances_keep_small_budgets():
    v = posteval.account_variances({"a": 0.5, "z": 0.0}, {"a": 0.6, "z": 0.0})
    assert list(v) == ["a"] and v["a"]["var_pct"] == pytest.approx(20.0)


def test_bin_hours_rounds_to_bin_centres():
    h = pd.DataFrame({"quarter": [1, 1, 1], "tdb": [10.2, 10.3, 10.8], "twb": [5.1, 5.2, 5.74]})
    half = weather.bin_hours(h)
    assert half.to_dict("records") == [{"quarter": 1, "tdb": 10.0, "twb": 5.0, "hours": 1},
                                       {"quarter": 1, "tdb": 10.5, "twb": 5.0, "hours": 1},
                                       {"quarter": 1, "tdb": 11.0, "twb": 5.5, "hours": 1}]
    one = weather.bin_hours(h, step=1.0)
    assert one.to_dict("records") == [{"quarter": 1, "tdb": 10.0, "twb": 5.0, "hours": 2},
                                      {"quarter": 1, "tdb": 11.0, "twb": 6.0, "hours": 1}]


def test_read_ghcnh_without_elevation(tmp_path):
    p = tmp_path / "s.psv"
    cols = ["STATION", "DATE", "ELEVATION", "temperature", "temperature_Quality_Code", "dew_point_temperature",
            "dew_point_temperature_Quality_Code", "station_level_pressure", "station_level_pressure_Quality_Code",
            "wet_bulb_temperature"]
    buf = io.StringIO()
    w = csv.writer(buf, delimiter="|", lineterminator="\n")
    w.writerow(cols)
    w.writerow(["X", "2024-01-01T00:00:00", "", "10.0", "1", "5.0", "1", "", "", ""])
    p.write_text(buf.getvalue(), encoding="utf-8")
    _, qc = weather.read_ghcnh(p)
    assert qc["elevation_m"] == 0.0


def test_wetbulb_check_percentile():
    idx = pd.date_range("2024-01-01", periods=101, freq="h")
    h = pd.DataFrame({"twb": np.arange(101.0) / 100.0, "wb_noaa": np.zeros(101), "flag": 0}, index=idx)
    c = weather.wetbulb_check(h)
    assert c["p99_abs_diff_k"] == pytest.approx(0.99) and c["max_abs_diff_k"] == pytest.approx(1.0)


def test_fill_series_falls_back_to_same_hour_of_the_whole_series():
    days = 20
    x = np.full(24 * days, np.nan)
    x[:24] = np.arange(24.0)                       # only the first and the last day are observed
    x[-24:] = np.arange(24.0) + 2.0
    v, flag = weather.fill_series(x, max_run=5, window_days=7)
    mid = 24 * 9 + 5                               # day 9, hour 5: no observed neighbour within 7 days
    assert flag[mid] == 2 and v[mid] == pytest.approx(6.0)        # mean of 5 and 7
    near = 24 * 3 + 5                              # day 3: day 0 is within the window
    assert v[near] == pytest.approx(5.0)


# ---------------------------------------------------------------- synthetic ledger
def close(a, b, tol):
    return abs(float(a) - float(b)) <= tol


def test_committed_ledger_regenerates_from_seed(root, results, tmp_path):
    """The SYNTHETIC ledger in ledger/ is exactly what the documented generator produces."""
    c, s, f = results["control"], results["schedule"], results["feasibility"]
    net = cpm.load_wbs(root / "config" / "wbs.csv")
    base = cpm.scaled(net, s["duration_scale"])
    budgets = project.activity_budgets(net, f["selected"]["capex_by_system"])
    assert budgets.sum() == pytest.approx(c["bac_rmb_m"], abs=1e-5)
    g = progress.generate(net, base, budgets, c["seed"])
    ledger.write(net, g, c["status_week"], c["start_date"], tmp_path)
    assert c["ledger"]["files"] == sorted(p.name for p in tmp_path.glob("*.csv"))
    for name in c["ledger"]["files"]:
        new = pd.read_csv(tmp_path / name, dtype=str, keep_default_na=False)
        old = pd.read_csv(root / "ledger" / name, dtype=str, keep_default_na=False)
        assert list(new.columns) == list(old.columns) and len(new) == len(old), name
        for col in new.columns:      # the regenerated file is rounded to the same number of decimals
            dec_new = max((len(x.split(".")[1]) if "." in x else 0) for x in new[col])
            dec_old = max((len(x.split(".")[1]) if "." in x else 0) for x in old[col])
            assert dec_new == dec_old, (name, col)
        for col in new.columns:
            for a, b in zip(new[col], old[col]):
                if a == b:
                    continue
                # allow one unit in the last printed digit for cross-platform floating point
                digits = len(b.split(".")[1]) if "." in b else 0
                assert close(a, b, 1.01 * 10 ** -digits), (name, col, a, b)
    assert float(g["actual"]["finish"]) == pytest.approx(c["final"]["actual_finish_days"], abs=1e-3)
    assert len(g["issues"]) == c["final"]["issues_total"] and len(g["lots"]) == c["final"]["lots_total"]


def test_ledger_rounding_precision(root):
    sched = pd.read_csv(root / "ledger" / "schedule_ledger.csv", dtype=str)
    evw = pd.read_csv(root / "ledger" / "evm_weekly.csv", dtype=str)

    def max_decimals(series):
        return max(len(x.split(".")[1]) if "." in x else 0 for x in series)
    assert max_decimals(sched["planned_pct"]) == 1 and max_decimals(sched["actual_pct"]) == 1
    assert max_decimals(sched["ac_rmb_m"]) == 3 and max_decimals(sched["ev_rmb_m"]) == 3
    for col in ("pv", "ev", "ac", "spi", "cpi", "eac"):
        assert max_decimals(evw[col]) == 4
    m00 = sched[sched["activity_id"] == "M00"].iloc[0]
    assert m00["actual_start"] == m00["baseline_start"] and m00["actual_pct"] == "100.0"   # a started milestone


def test_ledger_cut_off_is_inclusive(tmp_path):
    net = small_net()
    g = progress.generate(net, net.durations, np.array([10.0, 20.0, 5.0, 0.0]), 99)
    g = dict(g, lots=[{"lot_id": "QL-A-01", "activity_id": "A", "discipline": "civil", "inspected_day": 42.0,
                       "first_result": "fail", "rectified_day": 42.0},
                      {"lot_id": "QL-A-02", "activity_id": "A", "discipline": "civil", "inspected_day": 41.0,
                       "first_result": "fail", "rectified_day": 42.1}],
             issues=[{"issue_id": "ISS-0001", "type": "RFI", "severity": "low", "raised_day": 30.0, "due_day": 42.0,
                      "closed_day": 60.0, "ref": ""},
                     {"issue_id": "ISS-0002", "type": "RFI", "severity": "low", "raised_day": 42.0, "due_day": 50.0,
                      "closed_day": 42.0, "ref": ""},
                     {"issue_id": "ISS-0003", "type": "RFI", "severity": "high", "raised_day": 20.0, "due_day": 41.9,
                      "closed_day": 60.0, "ref": ""},
                     {"issue_id": "ISS-0004", "type": "RFI", "severity": "high", "raised_day": 42.1, "due_day": 50.0,
                      "closed_day": 60.0, "ref": ""}])
    ledger.write(net, g, 6, START, tmp_path)          # status day 42
    lots = pd.read_csv(tmp_path / "quality_lots.csv", dtype=str)
    assert lots["status"].tolist() == ["closed", "open"]            # re-inspected on the status day counts as closed
    iss = pd.read_csv(tmp_path / "issue_log.csv", dtype=str, keep_default_na=False)
    assert iss["issue_id"].tolist() == ["ISS-0001", "ISS-0002", "ISS-0003"]   # raised on the status day is included
    assert iss["status"].tolist() == ["open", "closed", "open"]
    assert iss["overdue"].tolist() == ["0", "0", "1"]               # due on the status day is not yet overdue


def test_baseline_critical_uses_a_tight_tolerance(tmp_path):
    net = small_net()
    net.durations = np.array([40.0, 39.95, 30.0, 0.0])              # B has 0.05 days of float
    g = progress.generate(net, net.durations, np.array([10.0, 20.0, 5.0, 0.0]), 99)
    ledger.write(net, g, 6, START, tmp_path)
    sched = pd.read_csv(tmp_path / "schedule_ledger.csv", dtype=str)
    assert sched["baseline_critical"].tolist() == ["1", "0", "1", "1"]
