import numpy as np
import pytest

from dcpm import psychro


def test_saturation_pressure_hand_values():
    # Magnus: 6.112 * exp(17.62 * 20 / 263.12) = 6.112 * exp(1.339313) = 23.33 hPa
    assert psychro.sat_vapour_pressure(20.0) == pytest.approx(23.33, abs=0.01)
    assert psychro.sat_vapour_pressure(0.0) == pytest.approx(6.112, abs=1e-9)


def test_pressure_from_elevation_hand_values():
    assert psychro.pressure_from_elevation(0.0) == pytest.approx(1013.25)
    # (1 - 2.25577e-5 * 1500) ** 5.2559 = 0.96616 ** 5.2559 = 0.8345
    assert psychro.pressure_from_elevation(1500.0) == pytest.approx(845.6, abs=0.3)


def test_relative_humidity_and_inverse():
    assert psychro.relative_humidity(25.0, 25.0) == pytest.approx(1.0)
    td = psychro.dew_point_from_rh(25.0, 0.5)
    assert td == pytest.approx(13.86, abs=0.05)          # chart value for 25 C / 50 %
    assert psychro.relative_humidity(25.0, td) == pytest.approx(0.5, abs=1e-9)


def test_wet_bulb_chart_point():
    # psychrometric chart, sea level: 25 C dry bulb, 50 % RH -> about 17.9 C wet bulb
    td = psychro.dew_point_from_rh(25.0, 0.5)
    assert float(psychro.wet_bulb(25.0, td, 1013.25)) == pytest.approx(17.9, abs=0.2)


def test_wet_bulb_satisfies_psychrometer_equation():
    t, td, p = 30.0, 12.0, 900.0
    tw = float(psychro.wet_bulb(t, td, p))
    a = 6.53e-4 * (1 + 0.000944 * tw)
    lhs = psychro.sat_vapour_pressure(tw) - a * p * (t - tw)
    assert lhs == pytest.approx(float(psychro.sat_vapour_pressure(td)), abs=1e-8)
    assert td < tw < t


def test_wet_bulb_limits_and_pressure_effect():
    assert float(psychro.wet_bulb(20.0, 20.0)) == pytest.approx(20.0, abs=1e-6)   # saturated air
    assert float(psychro.wet_bulb(20.0, 25.0)) == pytest.approx(20.0, abs=1e-6)   # dew point clipped
    low = float(psychro.wet_bulb(30.0, 10.0, 850.0))
    high = float(psychro.wet_bulb(30.0, 10.0, 1013.25))
    assert low < high                                    # thinner air -> lower wet bulb
    arr = psychro.wet_bulb(np.array([10.0, 30.0]), np.array([5.0, 10.0]), np.array([1000.0, 850.0]))
    assert arr.shape == (2,) and arr[1] == pytest.approx(low)
