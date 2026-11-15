"""Psychrometric helpers (SI units, temperatures in deg C, pressure in hPa).

Formulas used (stated, not quoted from a standard; see docs/sources.md):
* saturation vapour pressure over water, Magnus form
  e_s(t) = 6.112 * exp(17.62 t / (243.12 + t))            [hPa]
* psychrometer equation for a ventilated psychrometer
  e = e_s(t_w) - A * p * (t - t_w),  A = 6.53e-4 * (1 + 0.000944 t_w)  [1/K]
* standard-atmosphere pressure at elevation z (m)
  p = 1013.25 * (1 - 2.25577e-5 z) ** 5.2559                [hPa]

The wet-bulb solver is cross-checked in the pipeline against the wet-bulb
values NOAA derives in GHCNh (results/weather.json, "wetbulb_check").
"""
from __future__ import annotations

import numpy as np


def sat_vapour_pressure(t_c):
    """Saturation vapour pressure over water in hPa."""
    t = np.asarray(t_c, dtype=float)
    return 6.112 * np.exp(17.62 * t / (243.12 + t))


def pressure_from_elevation(z_m):
    """Standard-atmosphere pressure (hPa) at elevation z_m metres."""
    z = np.asarray(z_m, dtype=float)
    return 1013.25 * (1.0 - 2.25577e-5 * z) ** 5.2559


def relative_humidity(t_c, td_c):
    """Relative humidity (0-1) from dry-bulb and dew point."""
    return sat_vapour_pressure(td_c) / sat_vapour_pressure(t_c)


def dew_point_from_rh(t_c, rh):
    """Inverse Magnus: dew point (deg C) from dry bulb and relative humidity (0-1)."""
    t = np.asarray(t_c, dtype=float)
    g = np.log(np.asarray(rh, dtype=float)) + 17.62 * t / (243.12 + t)
    return 243.12 * g / (17.62 - g)


def wet_bulb(t_c, td_c, p_hpa=1013.25, iterations: int = 60):
    """Thermodynamic (psychrometric) wet-bulb temperature by bisection.

    The root lies between the dew point and the dry bulb, so bisection on
    [td, t] always converges; 60 halvings give sub-1e-12 K resolution.
    """
    t = np.asarray(t_c, dtype=float)
    td = np.minimum(np.asarray(td_c, dtype=float), t)
    p = np.broadcast_to(np.asarray(p_hpa, dtype=float), t.shape)
    e = sat_vapour_pressure(td)
    lo = td.copy()
    hi = t.copy()
    for _ in range(iterations):
        mid = 0.5 * (lo + hi)
        a = 6.53e-4 * (1.0 + 0.000944 * mid)
        f = sat_vapour_pressure(mid) - a * p * (t - mid) - e
        too_high = f > 0
        hi = np.where(too_high, mid, hi)
        lo = np.where(too_high, lo, mid)
    return 0.5 * (lo + hi)
