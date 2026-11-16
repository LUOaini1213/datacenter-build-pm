"""Earned value management formulas (cumulative values, any array shape).

SV = EV - PV, CV = EV - AC, SPI = EV / PV, CPI = EV / AC,
EAC = BAC / CPI (typical variance), EAC_combined = AC + (BAC - EV) / (CPI x SPI),
ETC = EAC - AC, VAC = BAC - EAC, TCPI = (BAC - EV) / (BAC - AC).
Flags: 'green' >= amber threshold, 'amber' below amber, 'red' below red.
"""
from __future__ import annotations

import numpy as np

AMBER = 0.95
RED = 0.90


def _div(a, b):
    a = np.asarray(a, dtype=float)
    b = np.asarray(b, dtype=float)
    with np.errstate(divide="ignore", invalid="ignore"):
        return np.where(b != 0, a / np.where(b != 0, b, 1.0), np.nan)


def metrics(pv, ev, ac, bac: float) -> dict:
    pv, ev, ac = (np.asarray(x, dtype=float) for x in (pv, ev, ac))
    spi = _div(ev, pv)
    cpi = _div(ev, ac)
    eac = _div(bac, cpi)
    eac_combined = ac + _div(bac - ev, cpi * spi)
    return {"pv": pv, "ev": ev, "ac": ac, "sv": ev - pv, "cv": ev - ac, "spi": spi, "cpi": cpi,
            "eac": eac, "eac_combined": eac_combined, "etc": eac - ac, "vac": bac - eac,
            "tcpi": _div(bac - ev, bac - ac)}


def flag(index, amber: float = AMBER, red: float = RED):
    x = np.asarray(index, dtype=float)
    out = np.where(x < red, "red", np.where(x < amber, "amber", "green"))
    out = np.where(np.isnan(x), "n/a", out)
    return out if out.ndim else str(out)
