import numpy as np
import pytest

from dcpm import cpm


def net_of(durations, relations, info=None):
    ids = [chr(65 + i) for i in range(len(durations))]
    rel = [(ids.index(a), ids.index(b), t, lag) for a, b, t, lag in relations]
    info = info or [{"id": i, "name": i, "discipline": "civil", "crew": 1.0, "weight": 1.0,
                     "account": "x", "risk": "civil", "fixed": False} for i in ids]
    return cpm.Network(ids, np.array(durations, dtype=float), rel, info)


DIAMOND = net_of([3, 4, 2, 2], [("A", "B", "FS", 0), ("A", "C", "FS", 0), ("B", "D", "FS", 0), ("C", "D", "FS", 0)])


def test_diamond_hand_values():
    r = cpm.passes(DIAMOND)
    assert r["es"].tolist() == [0, 3, 3, 7]
    assert r["ef"].tolist() == [3, 7, 5, 9]
    assert r["ls"].tolist() == [0, 3, 5, 7]
    assert r["lf"].tolist() == [3, 7, 7, 9]
    assert r["tf"].tolist() == [0, 0, 2, 0]
    assert r["ff"].tolist() == [0, 0, 2, 0]
    assert float(r["finish"]) == 9
    assert cpm.critical_path(DIAMOND, r) == ["A", "B", "D"]


def test_ss_ff_lag_hand_values():
    # B starts 2 days after A starts (SS+2); C must finish 1 day after B finishes (FF+1)
    n = net_of([5, 6, 3], [("A", "B", "SS", 2), ("B", "C", "FF", 1)])
    r = cpm.passes(n)
    assert r["es"].tolist() == [0, 2, 6]      # C finishes at 8 + 1 = 9 -> starts at 6
    assert float(r["finish"]) == 9
    assert r["tf"].tolist() == [0, 0, 0]
    # A: successor B starts at 2 = ES_A + 2 -> free float 0 even though A finishes at 5
    assert r["ff"].tolist() == [0, 0, 0]
    assert cpm.critical_path(n, r) == ["A", "B", "C"]


def test_fs_lag_and_free_float():
    n = net_of([2, 3, 1, 4], [("A", "B", "FS", 3), ("A", "C", "FS", 0), ("B", "D", "FS", 0), ("C", "D", "FS", 2)])
    r = cpm.passes(n)
    assert r["es"].tolist() == [0, 5, 2, 8]
    assert r["tf"].tolist() == [0, 0, 3, 0]
    assert r["ff"].tolist() == [0, 0, 3, 0]


def test_parse_predecessors():
    assert cpm.parse_predecessors("") == []
    assert cpm.parse_predecessors("A B:SS+10 C:FF D:FS-2") == [
        ("A", "FS", 0.0), ("B", "SS", 10.0), ("C", "FF", 0.0), ("D", "FS", -2.0)]
    with pytest.raises(ValueError):
        cpm.parse_predecessors("A:SF")


def test_cycle_detected():
    n = net_of([1, 1], [("A", "B", "FS", 0), ("B", "A", "FS", 0)])
    with pytest.raises(ValueError):
        cpm.passes(n)


def random_net(rng, size):
    d = rng.integers(1, 9, size).astype(float)
    rel = []
    ids = [chr(65 + i) for i in range(size)]
    for j in range(1, size):
        for i in range(j):
            if rng.random() < 0.4:
                t = str(rng.choice(["FS", "SS", "FF"]))
                lag = float(rng.integers(0, 4))
                if t == "FF":           # keep FF from pulling a successor before its predecessor's start
                    lag += max(0.0, d[j] - d[i])
                rel.append((ids[i], ids[j], t, lag))
    return net_of(d.tolist(), rel)


def test_cross_check_against_path_enumeration_and_bellman_ford():
    rng = np.random.default_rng(12345)
    checked = 0
    for _ in range(60):
        n = random_net(rng, int(rng.integers(4, 9)))
        r = cpm.passes(n)
        es_bf, tf_bf, dur = cpm.brute_force_es(n)
        assert r["es"].tolist() == pytest.approx(es_bf.tolist())
        assert float(r["finish"]) == pytest.approx(dur)
        assert r["tf"].tolist() == pytest.approx(tf_bf.tolist())
        assert cpm.longest_path_bellman_ford(n).tolist() == pytest.approx(r["es"].tolist())
        assert np.all(r["tf"] >= -1e-9) and np.all(r["ff"] <= r["tf"] + 1e-9)
        checked += len(n.relations)
    assert checked > 200


def test_vectorised_passes_match_scalar():
    rng = np.random.default_rng(3)
    n = random_net(rng, 8)
    d = rng.uniform(1, 9, size=(5, 8))
    many = cpm.passes(n, d)
    for k in range(5):
        single = cpm.passes(n, d[k])
        assert many["es"][k].tolist() == pytest.approx(single["es"].tolist())
        assert many["tf"][k].tolist() == pytest.approx(single["tf"].tolist())
        assert float(many["finish"][k]) == pytest.approx(float(single["finish"]))


def test_three_point_scale_and_calibration():
    info = [{"id": "A", "name": "A", "discipline": "civil", "crew": 2.0, "weight": 1.0, "account": "x",
             "risk": "procurement", "fixed": False},
            {"id": "B", "name": "B", "discipline": "civil", "crew": 3.0, "weight": 1.0, "account": "x",
             "risk": "external", "fixed": True},
            {"id": "C", "name": "C", "discipline": "milestone", "crew": 0.0, "weight": 0.0, "account": "x",
             "risk": "none", "fixed": True}]
    n = net_of([10, 20, 0], [("A", "B", "FS", 0), ("B", "C", "FS", 0)], info)
    o, m, p = cpm.three_point(n)
    assert o.tolist() == [8.5, 17.0, 0.0] and m.tolist() == [10, 20, 0] and p.tolist() == [14.0, 32.0, 0.0]
    assert cpm.scaled(n, 2.0).tolist() == [20, 20, 0]       # fixed durations are not scaled
    k = cpm.calibrate_scale(n, 35.0)
    assert k == pytest.approx(1.5)
    assert float(cpm.passes(n, cpm.scaled(n, k))["finish"]) == pytest.approx(35.0)
    with pytest.raises(ValueError):
        cpm.calibrate_scale(n, 5.0)


def test_resource_histogram_hand_values():
    info = [{"id": i, "name": i, "discipline": "civil", "crew": c, "weight": 1.0, "account": "x",
             "risk": "civil", "fixed": False} for i, c in (("A", 2.0), ("B", 3.0))]
    n = net_of([2, 1.5], [("A", "B", "SS", 1)], info)
    r = cpm.passes(n)
    h = cpm.resource_histogram(n, r["es"], n.durations)
    assert h.tolist() == pytest.approx([2.0, 5.0, 1.5])   # day 3: B works half a day
    assert h.sum() == pytest.approx(2 * 2 + 3 * 1.5)


def test_monte_carlo_reproducible_and_ordered():
    a = cpm.monte_carlo(DIAMOND, DIAMOND.durations, 400, 11)
    b = cpm.monte_carlo(DIAMOND, DIAMOND.durations, 400, 11)
    c = cpm.monte_carlo(DIAMOND, DIAMOND.durations, 400, 12)
    assert a["p50"] == b["p50"] and a["p80"] == b["p80"] and a["p50"] != c["p50"]
    assert a["p10"] <= a["p50"] <= a["p80"] <= a["p90"]
    assert 9 * 0.85 <= a["p10"] and a["p90"] <= 9 * 1.30
    assert a["mean"] == pytest.approx(float(a["finish_samples"].mean()))
    ci = a["criticality_index"]
    assert ci["A"] == 1.0 and ci["D"] == 1.0 and ci["B"] > 0.9 and ci["C"] < 0.1


def test_project_wbs(root):
    n = cpm.load_wbs(root / "config" / "wbs.csv")
    assert 60 <= len(n.ids) <= 100 and len(set(n.ids)) == len(n.ids)
    r = cpm.passes(n)
    assert float(r["finish"]) == 475.0
    assert cpm.longest_path_bellman_ford(n).tolist() == pytest.approx(r["es"].tolist())
    path = cpm.critical_path(n, r)
    assert path[0] == "M00" and path[-1] == "X51" and "X40" in path
    assert all(r["tf"][n.index(a)] <= 1e-6 for a in path)
    disciplines = {x["discipline"] for x in n.info}
    for lvl in ("L1", "L2", "L3", "L4", "L5"):
        assert f"commissioning_{lvl}" in disciplines
    for d in ("civil", "steel", "electrical", "mechanical", "fire", "lv_bms", "it_racks"):
        assert d in disciplines
    assert n.index("M99") == len(n.ids) - 1
