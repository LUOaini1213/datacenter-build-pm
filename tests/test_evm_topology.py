import numpy as np
import pytest

from dcpm import evm, topology


def test_evm_hand_values():
    m = evm.metrics(100.0, 80.0, 90.0, 200.0)
    assert float(m["sv"]) == -20.0 and float(m["cv"]) == -10.0
    assert float(m["spi"]) == pytest.approx(0.8)
    assert float(m["cpi"]) == pytest.approx(80.0 / 90.0)
    assert float(m["eac"]) == pytest.approx(225.0)             # 200 / 0.8889
    assert float(m["etc"]) == pytest.approx(135.0)
    assert float(m["vac"]) == pytest.approx(-25.0)
    assert float(m["tcpi"]) == pytest.approx(120.0 / 110.0)
    assert float(m["eac_combined"]) == pytest.approx(90.0 + 120.0 / (0.8 * 80.0 / 90.0))   # 258.75


def test_evm_arrays_and_zero_division():
    m = evm.metrics([0.0, 50.0], [0.0, 55.0], [0.0, 50.0], 100.0)
    assert np.isnan(m["spi"][0]) and np.isnan(m["cpi"][0])
    assert m["spi"][1] == pytest.approx(1.1) and m["vac"][1] == pytest.approx(100 - 100 / 1.1)


def test_flags_at_thresholds():
    assert evm.flag(0.95) == "green" and evm.flag(0.9499) == "amber"
    assert evm.flag(0.90) == "amber" and evm.flag(0.8999) == "red"
    assert evm.flag(float("nan")) == "n/a"
    assert evm.flag(np.array([1.0, 0.92, 0.5])).tolist() == ["green", "amber", "red"]
    assert evm.flag(0.97, amber=0.98, red=0.96) == "amber"


def test_reachable_and_removed():
    edges = [("S", "A"), ("A", "B"), ("S", "C"), ("C", "B")]
    assert topology.reachable(edges, {"S"}) == {"S", "A", "B", "C"}
    assert topology.reachable(edges, {"S"}, frozenset({"A"})) == {"S", "C", "B"}
    assert topology.reachable(edges, {"S"}, frozenset({"S"})) == set()
    assert topology.reachable(edges, {"A"}) == {"A", "B"}        # edges are directed
    assert topology.nodes(edges) == {"S", "A", "B", "C"}


def test_spof_on_tiny_graphs():
    series = [("S", "A"), ("A", "L")]
    assert topology.single_points_of_failure(series, {"n": {"S"}}, {"L"}) == {"A": ["n"], "S": ["n"]}
    par = [("S1", "A"), ("S2", "B"), ("A", "L"), ("B", "L")]
    assert topology.single_points_of_failure(par, {"n": {"S1", "S2"}}, {"L"}) == {}
    # with only S1 live, the A branch becomes a single point of failure in that state
    out = topology.single_points_of_failure(par, {"both": {"S1", "S2"}, "s1_only": {"S1"}}, {"L"})
    assert out == {"A": ["s1_only"], "S1": ["s1_only"]}


def test_power_topologies():
    states = topology.power_states(14)
    assert len(states["utility_outage"]) == 14 and "UTIL_A" in states["utility_available"]
    loads = {"IT_AIR", "IT_LIQ"}
    good = topology.single_points_of_failure(topology.power_edges("2N", 14), states, loads)
    assert good == {}
    bad = topology.single_points_of_failure(topology.power_edges("common_lv", 14), states, loads)
    assert bad == {"LV_COMMON": ["utility_available", "utility_outage"]}
    with pytest.raises(ValueError):
        topology.power_edges("ring")
    # every generator feeds exactly one of the two generator buses, seven each
    e = topology.power_edges("2N", 14)
    assert sum(1 for a, b in e if b == "GBUS_A") == 7 and sum(1 for a, b in e if b == "GBUS_B") == 7


def test_cooling_topologies():
    st = topology.cooling_states(5, 4)
    loads = {"HALL_AIR", "HALL_LIQ"}
    assert topology.single_points_of_failure(topology.cooling_edges("dual", 5, 4, 10), st, loads) == {}
    bad = topology.single_points_of_failure(topology.cooling_edges("single", 5, 4, 10), st, loads)
    assert sorted(bad) == ["CHW_HDR", "FW", "TCS"]
    one_cdu = topology.single_points_of_failure(topology.cooling_edges("dual", 5, 4, 1), st, loads)
    assert sorted(one_cdu) == ["CDU1"]
    with pytest.raises(ValueError):
        topology.cooling_edges("mesh")
