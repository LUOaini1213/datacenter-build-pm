from dataclasses import replace

import numpy as np
import pytest

from dcpm import finance


def simple(**kw):
    base = dict(capex_rmb_m=100.0, rent_rmb_kw_month=1000.0, tariff_rmb_kwh=0.5, steady_utilisation=1.0,
                move_in_months=0.0, draw_factor=1.0, discount_rate=0.10, pue_loads=(0.0, 1.0),
                pue_values=(1.2, 1.2), it_design_kw=1000.0, phasing=(1.0,), operating_years=2,
                staff_rmb_m=1.0, maintenance_frac=0.01, insurance_frac=0.0, battery_year=0, battery_frac=0.0)
    base.update(kw)
    return finance.Inputs(**base)


def test_npv_irr_hand_values():
    # -100 + 60/1.1 + 60/1.21 = 4.1322
    assert float(finance.npv(0.10, [-100.0, 60.0, 60.0])) == pytest.approx(4.1322, abs=1e-4)
    assert float(finance.project_npv(0.10, np.array([-100.0, 60.0, 60.0]))) == pytest.approx(4.1322 / 1.1, abs=1e-4)
    assert finance.irr([-100.0, 110.0]) == pytest.approx(0.10, abs=1e-9)
    assert finance.irr([-100.0, 60.0, 60.0]) == pytest.approx(0.130662, abs=1e-5)
    assert np.isnan(finance.irr([-100.0, -5.0]))
    both = finance.irr(np.array([[-100.0, 110.0], [-100.0, 120.0]]))
    assert both == pytest.approx([0.10, 0.20], abs=1e-9)


def test_payback_hand_values():
    # cumulative -100, -40, +20: crosses two thirds through the third year
    assert finance.payback_years([-100.0, 60.0, 60.0]) == pytest.approx(2.0 + 40.0 / 60.0)
    assert finance.payback_years([-100.0, 10.0, 10.0]) is None
    assert finance.payback_years([5.0, 1.0]) == 0.0
    assert finance.payback_years([-100.0, 100.0]) == pytest.approx(2.0)
    # discounted at 10 %: -90.909, 49.587, 45.079, 40.981 -> cumulative crosses in year 3
    d = finance.discounted_payback(0.10, [-100.0, 60.0, 60.0, 60.0])
    assert d == pytest.approx(2.0 + (90.909 - 49.587) / 45.079, abs=1e-3)


def test_ramp_hand_values():
    r = finance.ramp(0.8, 12.0, 3)
    assert r == pytest.approx([0.4, 0.8, 0.8])          # year one averages half of steady
    r18 = finance.ramp(0.755, 18.0, 3)
    assert r18[0] == pytest.approx(0.755 * 6.0 / 18.0)  # mean of (m + 0.5) / 18 over 12 months
    assert r18[1] == pytest.approx(0.755 * (6 * (12.5 + 17.5) / 2 / 18 + 6) / 12)
    delayed = finance.ramp(0.8, 12.0, 3, 6.0)
    assert delayed == pytest.approx([0.8 * (6 * 0.25) / 12, 0.8 * (6 * 0.75 + 6) / 12, 0.8])
    assert finance.ramp(np.array([0.5, 1.0]), 12.0, 2).shape == (2, 2)


def test_cash_flow_table_hand_values():
    t = finance.cash_flow_table(simple())
    # revenue 1000 kW * 1000 * 12 / 1e6 = 12 ; electricity 1000 * 8760 * 1.2 * 0.5 / 1e6 = 5.256
    assert t["revenue"].tolist() == pytest.approx([0.0, 12.0, 12.0])
    assert t["electricity"].tolist() == pytest.approx([0.0, 5.256, 5.256])
    assert t["fixed_opex"].tolist() == pytest.approx([0.0, 2.0, 2.0])
    assert t["capex"].tolist() == pytest.approx([100.0, 0.0, 0.0])
    assert t["net"].tolist() == pytest.approx([-100.0, 4.744, 4.744])
    assert t["construction_years"] == 1


def test_cash_flow_options():
    t = finance.cash_flow_table(simple(phasing=(0.4, 0.6), battery_year=2, battery_frac=0.03,
                                       insurance_frac=0.003, opex_factor=1.5, pue_delta=0.1,
                                       draw_factor=0.5, steady_utilisation=0.8))
    assert t["capex"].tolist() == pytest.approx([40.0, 60.0, 0.0, 0.0])
    assert t["fixed_opex"][2] == pytest.approx((1.0 + 0.013 * 100.0) * 1.5)
    assert t["fixed_opex"][3] == pytest.approx((1.0 + 0.013 * 100.0) * 1.5 + 3.0)
    assert t["it_load"].tolist() == pytest.approx([0.4, 0.4])   # operating years only
    assert t["revenue"][2] == pytest.approx(0.8 * 12.0)
    assert t["electricity"][2] == pytest.approx(1000 * 0.4 * 8760 * 1.3 * 0.5 / 1e6)


def test_pue_interpolated_at_it_load():
    t = finance.cash_flow_table(simple(pue_loads=(0.0, 1.0), pue_values=(1.5, 1.1), draw_factor=0.5))
    assert t["pue"][1] == pytest.approx(1.3)


def test_evaluate_and_breakeven():
    inp = simple(operating_years=15)
    ev = finance.evaluate(inp)
    flows = [-100.0] + [4.744] * 15
    expected = sum(f / 1.1 ** (i + 1) for i, f in enumerate(flows))
    assert ev["npv"] == pytest.approx(expected)
    assert ev["npv"] < 0 and ev["payback_years"] is None
    rent = finance.breakeven(inp, "rent_rmb_kw_month", 100.0, 5000.0)
    assert finance.evaluate(replace(inp, rent_rmb_kw_month=rent))["npv"] == pytest.approx(0.0, abs=1e-6)
    assert rent > 1000.0
    assert finance.breakeven(inp, "rent_rmb_kw_month", 100.0, 200.0) is None
    util = finance.breakeven(simple(operating_years=15, rent_rmb_kw_month=3000.0), "steady_utilisation", 0.01, 1.0)
    assert 0.01 < util < 1.0


def test_tornado_sorted_and_signed():
    inp = simple(operating_years=10)
    rows = finance.tornado(inp, [("rent", "rent_rmb_kw_month", 900.0, 1100.0),
                                 ("tariff", "tariff_rmb_kwh", 0.45, 0.55),
                                 ("capex", "capex_rmb_m", 90.0, 110.0)])
    assert [r["swing"] for r in rows] == sorted((r["swing"] for r in rows), reverse=True)
    by = {r["label"]: r for r in rows}
    assert by["rent"]["npv_high"] > by["rent"]["npv_low"]
    assert by["tariff"]["npv_high"] < by["tariff"]["npv_low"]
    assert by["rent"]["swing"] == pytest.approx(by["rent"]["npv_high"] - by["rent"]["npv_low"])
    assert by["rent"]["base_npv"] == pytest.approx(finance.evaluate(inp)["npv"])


def test_monte_carlo_seeded_and_degenerate():
    inp = simple(operating_years=10)
    d = {"rent_rmb_kw_month": (900.0, 1000.0, 1100.0), "capex_rmb_m": (90.0, 100.0, 120.0)}
    a = finance.monte_carlo(inp, d, 500, 7)
    b = finance.monte_carlo(inp, d, 500, 7)
    c = finance.monte_carlo(inp, d, 500, 8)
    assert a["npv_p50"] == b["npv_p50"] and a["npv_p50"] != c["npv_p50"]
    assert a["npv_p10"] < a["npv_p50"] < a["npv_p90"]
    assert a["prob_npv_negative"] == pytest.approx(float(np.mean(a["npv_samples"] < 0)))
    assert a["n"] == 500 and len(a["npv_samples"]) == 500
    flat = finance.monte_carlo(inp, {"rent_rmb_kw_month": (1000.0, 1000.0, 1000.0)}, 20, 1)
    assert flat["npv_p10"] == pytest.approx(finance.evaluate(inp)["npv"])
    assert flat["npv_p90"] == pytest.approx(finance.evaluate(inp)["npv"])
    rate = finance.monte_carlo(simple(operating_years=10, rent_rmb_kw_month=3000.0),
                               {"discount_rate": (0.05, 0.05, 0.05)}, 5, 1)
    assert rate["npv_p50"] == pytest.approx(
        finance.evaluate(simple(operating_years=10, rent_rmb_kw_month=3000.0, discount_rate=0.05))["npv"])
