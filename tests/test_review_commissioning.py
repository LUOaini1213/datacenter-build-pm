import json

import pandas as pd
import pytest

from dcpm import commissioning, review

BINS = pd.DataFrame({"tdb": [0.0, 15.0, 30.0], "twb": [-3.0, 10.0, 21.0], "hours": [3000.0, 4000.0, 1760.0]})
POLICY = {"limit": 1.2, "source": "P2", "band": 0.02, "utilisation_floor": 0.6}


@pytest.fixture(scope="module")
def base(assumptions):
    d = {k: v["value"] for k, v in assumptions["design"].items()
         if not isinstance(v["value"], str) or k.endswith("topology")}
    d.update(economiser=True, steady_utilisation=0.755, name="base")
    return d


def run(d):
    ctx = review.context(d, BINS, 33.0, 22.0, 0.575)
    return ctx, review.rules(d, ctx, POLICY)


def test_context_hand_values(base):
    ctx, _ = run(base)
    # UPS loss at full load: 2 x 20000 x (0.004 + 0.02 x 0.5 + 0.01 x 0.25) = 660 kW
    # air heat = 8000 + 0.2 x 12000 + 660 + 200 + 234 = 11494 kW ; liquid heat = 0.8 x 12000
    assert ctx["peak_air_heat_kw"] == pytest.approx(11494.0)
    assert ctx["liquid_heat_kw"] == pytest.approx(9600.0)
    assert 20000 < ctx["peak_facility_kw"] < 26000
    assert 1.05 < ctx["design_pue"] < 1.2


def test_base_design_passes_every_rule(base):
    _, rec = run(base)
    assert [r["rule"] for r in rec] == [f"R{i:02d}" for i in range(1, 15)]
    assert all(r["result"] == "pass" for r in rec)
    assert all(r["basis"].startswith("verified") or r["basis"].startswith("assumption") for r in rec)
    assert {r["rule"] for r in rec if r["basis"].startswith("verified")} == {"R08", "R14"}


@pytest.mark.parametrize("rid", sorted(review.FLAWS))
def test_each_rule_can_fail(base, rid):
    d = dict(base, **review.FLAWS[rid])
    _, rec = run(d)
    failed = [r["rule"] for r in rec if r["result"] == "fail"]
    assert rid in failed
    allowed_extra = {"R10": {"R06"}}.get(rid, set())     # lower liquid capture also raises air-side heat
    assert set(failed) - {rid} <= allowed_extra


def test_flawed_design_fails_every_rule(base):
    bad = review.flawed(base)
    assert bad["name"] == "flawed" and base["name"] == "base"
    _, rec = run(bad)
    assert all(r["result"] == "fail" for r in rec)


def test_rule_boundaries(base):
    def result(rid, **kw):
        _, rec = run(dict(base, **kw))
        return next(r["result"] for r in rec if r["rule"] == rid)
    assert result("R03", ups_autonomy_min=15) == "pass" and result("R03", ups_autonomy_min=14.9) == "fail"
    assert result("R03", generator_start_s=451) == "fail"        # 2 x start time exceeds 15 min
    assert result("R05", fuel_hours=12) == "pass" and result("R05", fuel_hours=11.9) == "fail"
    assert result("R09", air_rack_kw=25) == "pass" and result("R09", air_rack_kw=25.1) == "fail"
    assert result("R10", liquid_capture=0.75) == "pass"          # (1 - 0.75) x 40 = 10 kW, at the limit
    assert result("R14", steady_utilisation=0.6) == "pass" and result("R14", steady_utilisation=0.599) == "fail"
    assert result("R02", ups_rated_kw_per_side=19999) == "fail"
    assert result("R01", utility_feeds=3) == "pass"


def test_pue_rule_uses_band(base):
    ctx, _ = run(base)
    tight = dict(POLICY, limit=round(ctx["design_pue"] + 0.01, 4))
    rec = review.rules(base, ctx, tight)
    assert next(r for r in rec if r["rule"] == "R08")["result"] == "fail"      # inside limit but not with band
    rec0 = review.rules(base, ctx, dict(tight, band=0.0))
    assert next(r for r in rec0 if r["rule"] == "R08")["result"] == "pass"


def test_ride_through_hand_value(base):
    # 400 m3 x 4190 kJ/m3K x 6 K / 11494 kW = 874.9 s
    assert review.ride_through_s(base, 11494.0) == pytest.approx(400 * 4190 * 6 / 11494.0)


def test_ist_desk_check(base):
    ctx, _ = run(base)
    res = commissioning.ist(base, ctx)
    assert [s["scenario"] for s in res] == ["IST-1", "IST-2", "IST-3", "IST-4", "IST-5"]
    assert all(s["result"] == "pass" for s in res)
    assert all(c["pass"] for s in res for c in s["checks"])

    def failing(**kw):
        d = dict(base, **kw)
        c = review.context(d, BINS, 33.0, 22.0, 0.575)
        return [s["scenario"] for s in commissioning.ist(d, c) if s["result"] == "fail"]
    assert failing(generator_count=12) == ["IST-2"]                 # 11 x 2000 < peak, 12 x 2000 >= peak
    assert failing(chiller_count=4) == ["IST-3"]
    assert failing(ups_sides=1) == ["IST-4"]
    assert failing(cdu_count=8) == ["IST-5"]
    assert failing(chw_storage_m3=100) == ["IST-1", "IST-3"]        # 219 s < 312 s and < 300 s
    assert failing(ups_autonomy_min=0.3) == ["IST-1"]
    assert failing(power_topology="common_lv") == ["IST-1"]
    assert failing(cooling_topology="single") == []                 # CDU1 alone is not the weak point
    assert failing(cdu_count=1) == ["IST-5"]


def test_checklist_summary(root):
    chk = json.loads((root / "config" / "commissioning.json").read_text(encoding="utf-8"))
    s = commissioning.checklist_summary(chk)
    assert list(s) == ["L1", "L2", "L3", "L4", "L5"]
    assert all(v["items"] == 6 for v in s.values())
    ids = [i["id"] for lv in chk["levels"] for i in lv["items"]]
    assert len(ids) == len(set(ids)) == 30
    assert all(i["pass"] and i["evidence"] for lv in chk["levels"] for i in lv["items"])
