"""The committed results, ledger and reports must be reproducible offline from
the committed inputs (bin tables, figures-only CSVs, config)."""
import numpy as np
import pandas as pd
import pytest

from dcpm import benchmarks, cpm, energy, evm, finance, project, report


def test_benchmarks_in_results_match_config(root, results):
    d = benchmarks.derived(benchmarks.load(root / "config" / "benchmarks.csv"))
    r = results["feasibility"]["benchmarks_derived"]
    assert r["capex_rmb_m_per_mw"]["base"] == pytest.approx(d["capex_rmb_m_per_mw"]["base"], abs=1e-6)
    assert r["gds_rent_rmb_per_kw_month"] == pytest.approx(d["gds_rent_rmb_per_kw_month"], abs=1e-6)
    assert r["construction_period_target_days"] == pytest.approx(d["construction_period_target_days"], abs=1e-6)
    assert results["benchmarks"]["rows_total"] == len(benchmarks.load(root / "config" / "benchmarks.csv"))


def test_selected_city_pue_and_npv_recompute(root, results, assumptions):
    f, val = results["feasibility"], results["validation"]
    key = f["selected_city"]
    c = f["cities"][key]
    assert c["hub_node"] and c["policy_verdict"] == "pass"
    design = project.china_design(assumptions)
    cool = project.china_cooling(assumptions, val["calibrated"])
    bins = project.annual_bins(root, c["ghcnh_id"], f["weather_year"])
    assert bins["hours"].sum() == c["economiser_hours"]["hours"]
    assert energy.pue_from_bins(design, cool, bins)["pue"] == pytest.approx(c["design_pue"], abs=1e-6)
    curve = energy.pue_curve(design, cool, bins, project.LOADS)
    assert curve.tolist() == pytest.approx(c["pue_curve"]["pue"], abs=1e-6)
    inp = project.finance_inputs(assumptions, f["benchmarks_derived"], c["tariff_rmb_kwh"], curve)
    ev = finance.evaluate(inp)
    assert ev["npv"] == pytest.approx(f["selected"]["npv_rmb_m"], abs=1e-4)
    assert ev["irr"] == pytest.approx(f["selected"]["irr"], abs=1e-6)
    assert c["design_pue"] + f["pue_uncertainty_band"] <= c["policy_limit"]
    assert f["pue_uncertainty_band"] == val["splits"]["spatial_holdout"]["model"]["mae"]


def test_selection_rule_holds(results):
    f = results["feasibility"]
    eligible = {k: c for k, c in f["cities"].items() if c["hub_node"] and c["policy_verdict"] == "pass"}
    best = min(eligible, key=lambda k: eligible[k]["breakeven_rent_rmb_kw_month"])
    assert f["selected_city"] == best
    # README wording depends on this: with one tariff everywhere the rule picks another city
    eq = f["equal_tariff_check"]
    assert set(eq["breakeven_rent_rmb_kw_month"]) == set(eligible)
    assert eq["selected_city"] == min(eq["breakeven_rent_rmb_kw_month"], key=eq["breakeven_rent_rmb_kw_month"].get) != best
    assert f["cities_compared"] == 5 and any("Guangdong" in c["city_en"] for c in f["cities"].values())


def test_china_design_consistency(assumptions):
    d = project.china_design(assumptions)
    assert d.it_design_kw == 20000 and d.liquid_it_kw == 12000
    bad = {**assumptions, "design": {**assumptions["design"], "air_racks": {"value": 999}}}
    with pytest.raises(ValueError):
        project.china_design(bad)
    for section in ("design", "finance"):
        for k, v in assumptions[section].items():
            assert v["status"] in ("assumption", "benchmark", "policy", "calibrated"), k
            if v["status"] == "benchmark":
                assert v["source"]


def test_validation_split_integrity(results):
    v = results["validation"]
    pts = pd.DataFrame(v["points"])
    sets = v["design"]["campuses"]
    cal = pts[pts["split"] == "calibration"]
    assert set(cal["year"]) == {2024} and all(sets[c] == "calibration" for c in cal["campus"])
    th = pts[pts["split"] == "temporal_holdout"]
    assert set(th["year"]) == {2025} and set(th["campus"]) == set(cal["campus"])
    sh = pts[pts["split"] == "spatial_holdout"]
    assert not set(sh["campus"]) & set(cal["campus"]) and all(sets[c] == "holdout" for c in sh["campus"])
    assert len(set(pts["campus"])) >= 5 and v["campus_counts"]["holdout"] >= 5
    for split, frame in (("calibration", cal), ("temporal_holdout", th), ("spatial_holdout", sh)):
        err = (frame["model"] - frame["actual"]).to_numpy()
        m = v["splits"][split]["model"]
        assert m["n"] == len(err)
        assert m["mae"] == pytest.approx(float(np.mean(np.abs(err))), abs=2e-6)
        assert m["rmse"] == pytest.approx(float(np.sqrt(np.mean(err ** 2))), abs=2e-6)
        assert m["bias"] == pytest.approx(float(np.mean(err)), abs=2e-6)
    assert abs(v["splits"]["calibration"]["model"]["bias"]) < 1e-6      # overhead is the mean residual
    assert not any(v["on_grid_bound"].values())


def test_validation_point_recomputes_from_bins(root, results):
    v = results["validation"]
    pt = next(p for p in v["points"] if p["campus"] == "Singapore" and p["year"] == 2025 and p["quarter"] == 3)
    bins = pd.read_csv(root / "data" / "derived" / "bins" / "SNI0000WSSS_2025.csv")
    cal = v["calibrated"]
    design = energy.Design(it_design_kw=1.0, prop_overhead_frac=cal["prop_overhead_frac"])
    cool = energy.with_calibration(energy.Cooling(), cal)
    pue = energy.pue_from_bins(design, cool, bins[bins["quarter"] == 3])["pue"]
    assert pue == pytest.approx(pt["model"], abs=1e-6)
    assert pt["actual"] == 1.12


def test_schedule_results_recompute(root, results):
    s = results["schedule"]
    net = cpm.load_wbs(root / "config" / "wbs.csv")
    base = cpm.scaled(net, s["duration_scale"])
    r = cpm.passes(net, base)
    assert float(r["finish"]) == pytest.approx(s["calibration_target_days"], abs=1e-3)
    assert float(r["finish"]) == pytest.approx(s["baseline_finish_days"], abs=1e-3)
    assert cpm.critical_path(net, r) == s["critical_path"]
    assert s["bellman_ford_max_abs_es_diff"] < 1e-9
    assert s["monte_carlo"]["p50"] <= s["monte_carlo"]["p80"]
    mc = cpm.monte_carlo(net, base, s["monte_carlo"]["n"], s["monte_carlo"]["seed"])
    assert mc["p80"] == pytest.approx(s["monte_carlo"]["p80"], abs=1e-3)
    assert 60 <= s["activities"] <= 100
    d = s["calibration_inputs_days"]
    loo = [float(np.median([v for q, v in d.items() if q != k])) for k in d]
    assert s["calibration_leave_one_out_days"] == {"min": pytest.approx(min(loo)), "max": pytest.approx(max(loo))}


def test_committed_ledger_and_weekly_reports_agree(root, results):
    c = results["control"]
    wk, start = c["status_week"], c["start_date"]
    f1 = report.facts(root / "ledger", wk, start)
    f2 = report.facts_plain(root / "ledger", wk, start)
    assert f1 == f2 == c["weekly_facts"]
    for lang in ("en", "zh"):
        text = (root / "reports" / f"weekly_report_wk{wk:02d}_{lang}.md").read_text(encoding="utf-8")
        tpl = (root / "templates" / f"weekly_report_{lang}.md").read_text(encoding="utf-8")
        assert not any(ch.isdigit() for ch in tpl)
        assert ("SYNTHETIC" in text) or ("合成数据" in text)
        en_ok = report.verify(text, f1, f2) if lang == "en" else None
        if en_ok is not None:
            assert en_ok["ok"]
    ev = pd.read_csv(root / "ledger" / "evm_weekly.csv").set_index("week").loc[wk]
    m = evm.metrics(ev["pv"], ev["ev"], ev["ac"], c["bac_rmb_m"])
    assert float(m["spi"]) == pytest.approx(c["status"]["spi"], abs=1e-4)
    assert float(m["eac"]) == pytest.approx(c["status"]["eac"], abs=0.05)
    assert c["synthetic"] is True


def test_posteval_report_matches_results(root, results):
    p = results["posteval"]
    for lang in ("en", "zh"):
        text = (root / "reports" / f"post_evaluation_{lang}.md").read_text(encoding="utf-8")
        tpl = (root / "templates" / f"post_evaluation_{lang}.md").read_text(encoding="utf-8")
        f = {k: p["facts"][k] for k in report.placeholders(tpl)}
        assert report.render(tpl, f) == text
        assert report.verify(text, f, f)["ok"]
    assert p["cost"]["variance_pct"] == pytest.approx(
        100 * (p["cost"]["actual_rmb_m"] / p["cost"]["plan_rmb_m"] - 1), abs=1e-4)
    assert p["schedule"]["variance_days"] == pytest.approx(
        p["schedule"]["actual_days"] - p["schedule"]["plan_days"], abs=1e-4)
    assert p["pue"]["operating_actual_year1"] > p["pue"]["design_plan_year"]
    # README wording: both first-year values are above the limit, design and steady state are below it
    assert min(p["pue"]["operating_plan_year1"], p["pue"]["operating_actual_year1"]) > p["pue"]["limit"]
    assert max(p["pue"]["design_plan_year"], p["pue"]["operating_actual_steady"]) < p["pue"]["limit"]
    assert p["pue"]["year1_meets_limit"] is False


def test_review_results_shape(results):
    r = results["review"]
    assert r["base"]["failed"] == 0 and r["flawed"]["failed"] == r["rules_total"] == 14
    assert r["every_rule_can_fail"] is True
    bus = r["generator_bus_loss_in_outage"]
    assert bus["capacity_left_kw"] < bus["it_design_kw"] < bus["facility_peak_kw"] and bus["covers_it_load"] is False
    assert results["commissioning"]["ist_base_passed"] == results["commissioning"]["ist_total"]
