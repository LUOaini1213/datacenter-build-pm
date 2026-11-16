import numpy as np
import pandas as pd
import pytest

from dcpm import energy

ARCH = energy.Design(it_design_kw=1000.0, prop_overhead_frac=0.03)
COOL = energy.Cooling()


def one(design, cool, tdb, twb, load=1.0):
    c = energy.facility_power(design, cool, np.array([tdb]), np.array([twb]), load)
    return {k: float(np.atleast_1d(v)[0]) for k, v in c.items()}


def test_mechanical_hour_hand_calculation():
    # twb 25: tower water 29, free-cooling temp 30.5 > return 26 -> no free cooling
    # COP = 0.55 * 289.15 / (36 - 16) = 7.9516 ; chiller = 1000 / 7.9516 = 125.76
    c = one(ARCH, COOL, 30.0, 25.0)
    cop = 0.55 * (16.0 + 273.15) / 20.0
    assert c["chiller"] == pytest.approx(1000.0 / cop)
    assert c["fans"] == pytest.approx(40.0)
    assert c["chw_pumps"] == pytest.approx(15.0)
    assert c["heat_rejection"] == pytest.approx(0.02 * (1000.0 + 1000.0 / cop))
    assert c["prop_overhead"] == pytest.approx(30.0)
    assert c["total"] == pytest.approx(1000 + 40 + 15 + 30 + (1000 / cop) * 1.02 + 20)
    assert c["total"] / c["it"] == pytest.approx(1.2333, abs=1e-4)


def test_full_free_cooling_hour():
    c = one(ARCH, COOL, 8.0, 5.0)
    assert c["chiller"] == 0.0
    assert c["total"] == pytest.approx(1105.0)          # 1000 + 40 + 15 + 20 + 30


def test_partial_free_cooling_hour():
    # twb 16: free share = (26 - 21.5) / 8 = 0.5625, COP capped at 12
    c = one(ARCH, COOL, 20.0, 16.0)
    assert c["chiller"] == pytest.approx(437.5 / 12.0)
    assert c["total"] == pytest.approx(1000 + 40 + 15 + 30 + 437.5 / 12 + 0.02 * (1000 + 437.5 / 12))


def test_thresholds_and_boundaries():
    th = energy.thresholds(COOL)
    assert th == {"chw_full_free_max_twb_c": 12.5, "chw_partial_free_max_twb_c": 20.5,
                  "liquid_dry_max_tdb_c": 24.0, "liquid_trim_min_twb_c": 27.0}
    st = energy.plant_state(np.array([24.0, 24.5]), np.array([12.5, 20.5]), COOL)
    assert st["free"][0] == pytest.approx(1.0) and st["free"][1] == pytest.approx(0.0)
    assert bool(st["dry_ok"][0]) and not bool(st["dry_ok"][1])
    off = energy.thresholds(energy.Cooling(approach_offset_k=-2.0))
    assert off["chw_full_free_max_twb_c"] == 14.5 and off["liquid_trim_min_twb_c"] == 29.0


def test_chiller_cop_cap_and_negative_lift():
    assert float(energy.chiller_cop(16.0, 36.0, COOL)) == pytest.approx(0.55 * 289.15 / 20.0)
    assert float(energy.chiller_cop(16.0, 20.0, COOL)) == 12.0      # capped
    assert float(energy.chiller_cop(16.0, 10.0, COOL)) == 12.0      # no lift


def test_liquid_loop_split_and_modes():
    d = energy.Design(it_design_kw=1000.0, liquid_it_kw=600.0, liquid_capture=0.8)
    cool_h = one(d, COOL, 20.0, 5.0)        # dry cooler: 480 kW * (0.02 + 0.015)
    assert cool_h["liquid_loop"] == pytest.approx(480.0 * 0.035)
    assert cool_h["fans"] == pytest.approx(0.04 * 520.0)   # air heat = 400 + 0.2 * 600
    warm = one(d, COOL, 30.0, 20.0)         # evaporative: 480 * (0.02 + 0.02), no trim
    assert warm["liquid_loop"] == pytest.approx(480.0 * 0.04)
    hot = one(d, COOL, 35.0, 29.0)          # trim share = (29 + 5 - 32) / 8 = 0.25
    cop_trim = min(0.55 * (30.0 + 273.15) / (29 + 4 + 7 - 30.0), 12.0)
    assert hot["liquid_loop"] == pytest.approx(480.0 * 0.04 + 0.25 * 480.0 / cop_trim)


def test_ups_and_transformer_losses():
    d = energy.Design(it_design_kw=1000.0, ups_sides=2, ups_rated_kw_per_side=1000.0,
                      tx_count=2, tx_rated_kva=2500.0, dist_loss_frac=0.01, aux_fixed_kw=10.0)
    c = one(d, COOL, 8.0, 5.0)
    assert c["ups"] == pytest.approx(2000.0 * (0.004 + 0.02 * 0.5 + 0.01 * 0.25))   # 33 kW
    assert c["distribution"] == pytest.approx(10.0) and c["aux"] == pytest.approx(10.0)
    q_air = 1000 + 33 + 10 + 10
    cooling = q_air * (0.04 + 0.015 + 0.02)
    s_per = (q_air + cooling) / (0.95 * 2)
    assert c["transformers"] == pytest.approx(2 * (3.0 + 19.0 * (s_per / 2500.0) ** 2))
    assert c["total"] == pytest.approx(q_air + cooling + c["transformers"])
    half = one(d, COOL, 8.0, 5.0, load=0.5)
    assert half["ups"] == pytest.approx(2000.0 * (0.004 + 0.02 * 0.25 + 0.01 * 0.0625))
    assert half["total"] / half["it"] > c["total"] / c["it"]      # fixed losses weigh more at part load


def test_no_economiser_switch():
    off = energy.Cooling(economiser=False)
    c = one(ARCH, off, 8.0, 5.0)
    assert c["chiller"] > 0
    d = energy.Design(it_design_kw=1000.0, liquid_it_kw=600.0)
    assert one(d, off, 8.0, 5.0)["liquid_loop"] > one(d, COOL, 8.0, 5.0)["liquid_loop"]


def test_pue_from_bins_weights_by_hours():
    bins = pd.DataFrame({"tdb": [8.0, 30.0], "twb": [5.0, 25.0], "hours": [3.0, 1.0]})
    r = energy.pue_from_bins(ARCH, COOL, bins)
    cop = 0.55 * 289.15 / 20.0
    hot = 1000 + 40 + 15 + 30 + (1000 / cop) * 1.02 + 20
    assert r["pue"] == pytest.approx((3 * 1105.0 + hot) / 4000.0)
    assert r["hours"] == 4.0
    assert r["energy_kwh"]["it"] == pytest.approx(4000.0)
    assert r["energy_kwh"]["chiller"] == pytest.approx(1000 / cop)


def test_mode_hours_and_curve_and_calibration():
    bins = pd.DataFrame({"tdb": [8.0, 20.0, 30.0, 35.0], "twb": [5.0, 16.0, 25.0, 29.0],
                         "hours": [10.0, 20.0, 30.0, 40.0]})
    m = energy.mode_hours(bins, COOL)
    assert (m["chw_full_free_h"], m["chw_partial_free_h"], m["chw_mechanical_h"]) == (10.0, 20.0, 70.0)
    assert m["liquid_dry_h"] == 30.0 and m["liquid_trim_chiller_h"] == 40.0 and m["hours"] == 100.0
    d = energy.Design(it_design_kw=1000.0, aux_fixed_kw=50.0)
    curve = energy.pue_curve(d, COOL, bins, [0.25, 0.5, 1.0])
    assert curve[0] > curve[1] > curve[2]
    cal = energy.with_calibration(COOL, {"approach_offset_k": -3.0, "chiller_carnot_eff": 0.6})
    assert cal.approach_offset_k == -3.0 and cal.chiller_carnot_eff == 0.6 and cal.chws_c == COOL.chws_c
    assert energy.pue_from_bins(ARCH, cal, bins)["pue"] < energy.pue_from_bins(ARCH, COOL, bins)["pue"]
