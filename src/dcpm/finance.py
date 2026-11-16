"""Project cash flows, NPV/IRR/payback, tornado, Monte Carlo and breakevens.

Conventions (pre-tax, constant prices, RMB million, end-of-year flows):
years 1 .. k     construction (capex phasing); index 0 of every array is year 1
years k+1 .. k+n operation; sold capacity follows a linear move-in ramp
NPV is discounted to the start of construction: flow of year t / (1+r)^t.
Payback counts years from the start of construction (static payback, with
linear interpolation inside the year in which cumulative cash turns positive).
revenue      = sold kW x rent (RMB/kW-month, bundled power) x 12
electricity  = IT energy x PUE(IT load fraction) x tariff
IT load frac = utilisation x draw factor
fixed opex   = staff + (maintenance + insurance) x capex; battery
               replacement once in operating year `battery_year`.
All functions broadcast over numpy arrays so the Monte Carlo is vectorised.
"""
from __future__ import annotations

from dataclasses import dataclass, field, replace

import numpy as np

HOURS = 8760.0


@dataclass(frozen=True)
class Inputs:
    capex_rmb_m: float
    rent_rmb_kw_month: float
    tariff_rmb_kwh: float
    steady_utilisation: float
    move_in_months: float
    draw_factor: float
    discount_rate: float
    pue_loads: tuple
    pue_values: tuple
    it_design_kw: float = 20000.0
    phasing: tuple = (0.4, 0.6)
    operating_years: int = 15
    staff_rmb_m: float = 10.0
    maintenance_frac: float = 0.015
    insurance_frac: float = 0.003
    battery_year: int = 10
    battery_frac: float = 0.03
    pue_delta: float = 0.0
    opex_factor: float = 1.0
    start_delay_months: float = 0.0   # months of zero utilisation before move-in starts


def npv(rate, cash_flows):
    """NPV of end-of-year flows; cash_flows (..., T), rate broadcastable to (...)."""
    cf = np.asarray(cash_flows, dtype=float)
    t = np.arange(cf.shape[-1])
    r = np.asarray(rate, dtype=float)[..., None]
    return np.sum(cf / (1.0 + r) ** t, axis=-1)


def irr(cash_flows, lo: float = -0.9, hi: float = 1.0, iterations: int = 100):
    """IRR by bisection; NaN where NPV does not change sign on [lo, hi]."""
    cf = np.atleast_2d(np.asarray(cash_flows, dtype=float))
    a = np.full(cf.shape[0], lo)
    b = np.full(cf.shape[0], hi)
    fa = npv(a, cf)
    fb = npv(b, cf)
    ok = np.sign(fa) != np.sign(fb)
    for _ in range(iterations):
        m = 0.5 * (a + b)
        fm = npv(m, cf)
        left = np.sign(fm) == np.sign(fa)
        a = np.where(left, m, a)
        fa = np.where(left, fm, fa)
        b = np.where(left, b, m)
    out = np.where(ok, 0.5 * (a + b), np.nan)
    return out if np.ndim(cash_flows) > 1 else float(out[0])


def payback_years(cash_flows):
    """Years from the start of construction until cumulative cash turns
    non-negative (linear within the year); None if it never does."""
    cum = np.cumsum(np.asarray(cash_flows, dtype=float))
    if cum[-1] < 0:
        return None
    for t in range(len(cum)):
        if cum[t] >= 0:
            if t == 0:
                return 0.0
            prev = cum[t - 1]
            return float(t - 1 + (-prev) / (cum[t] - prev)) + 1.0
    return None


def discounted_payback(rate: float, cash_flows):
    cf = np.asarray(cash_flows, dtype=float)
    disc = cf / (1.0 + rate) ** (np.arange(len(cf)) + 1.0)
    return payback_years(disc)


def project_npv(rate, net):
    """NPV at the start of construction of end-of-year flows (index 0 = year 1)."""
    return npv(rate, net) / (1.0 + np.asarray(rate, dtype=float))


def ramp(steady, move_in_months, years: int, delay_months=0.0):
    """Average utilisation per operating year for a linear move-in ramp that
    starts after `delay_months` (e.g. late completion)."""
    s = np.asarray(steady, dtype=float)[..., None]
    m_in = np.maximum(np.asarray(move_in_months, dtype=float), 1e-9)[..., None, None]
    delay = np.asarray(delay_months, dtype=float)[..., None, None]
    months = np.arange(12 * years, dtype=float) + 0.5
    frac = np.clip((months - delay) / m_in, 0.0, 1.0)  # (..., 1, 12*years)
    yearly = frac.reshape(frac.shape[:-1] + (years, 12)).mean(axis=-1)
    return s * yearly[..., 0, :]


def cash_flow_table(inp: Inputs) -> dict:
    """Arrays shaped (..., T) for every line, broadcasting over array-valued inputs."""
    k = len(inp.phasing)
    n = inp.operating_years
    capex = np.asarray(inp.capex_rmb_m, dtype=float)
    shape = np.broadcast_shapes(*(np.shape(getattr(inp, f)) for f in (
        "capex_rmb_m", "rent_rmb_kw_month", "tariff_rmb_kwh", "steady_utilisation", "move_in_months",
        "draw_factor", "discount_rate", "pue_delta", "opex_factor")))
    T = k + n
    zeros = np.zeros(shape + (T,))
    capex_line = zeros.copy()
    for i, share in enumerate(inp.phasing):
        capex_line[..., i] = np.broadcast_to(capex, shape) * share
    util = np.broadcast_to(ramp(inp.steady_utilisation, inp.move_in_months, n, inp.start_delay_months),
                           shape + (n,))
    load = util * np.asarray(inp.draw_factor, dtype=float)[..., None]
    pue = np.interp(load, np.asarray(inp.pue_loads), np.asarray(inp.pue_values)) \
        + np.asarray(inp.pue_delta, dtype=float)[..., None]
    sold_kw = util * inp.it_design_kw
    revenue = zeros.copy()
    revenue[..., k:] = sold_kw * np.asarray(inp.rent_rmb_kw_month, dtype=float)[..., None] * 12.0 / 1e6
    elec = zeros.copy()
    it_kwh = inp.it_design_kw * load * HOURS
    elec[..., k:] = it_kwh * pue * np.asarray(inp.tariff_rmb_kwh, dtype=float)[..., None] / 1e6
    fixed = zeros.copy()
    fx = (inp.staff_rmb_m + (inp.maintenance_frac + inp.insurance_frac) * capex) \
        * np.asarray(inp.opex_factor, dtype=float)
    fixed[..., k:] = np.broadcast_to(fx, shape)[..., None]
    if 1 <= inp.battery_year <= n:
        fixed[..., k + inp.battery_year - 1] += np.broadcast_to(capex, shape) * inp.battery_frac
    net = revenue - elec - fixed - capex_line
    return {"capex": capex_line, "revenue": revenue, "electricity": elec, "fixed_opex": fixed,
            "net": net, "utilisation": util, "it_load": load, "pue": pue, "construction_years": k}


def evaluate(inp: Inputs) -> dict:
    t = cash_flow_table(inp)
    net = t["net"]
    out = {"npv": float(project_npv(inp.discount_rate, net)), "irr": irr(net),
           "payback_years": payback_years(net),
           "discounted_payback_years": discounted_payback(inp.discount_rate, net)}
    out["table"] = {k: (np.round(v, 6).tolist() if isinstance(v, np.ndarray) else v) for k, v in t.items()}
    return out


def breakeven(inp: Inputs, field_name: str, lo: float, hi: float, iterations: int = 80):
    """Value of `field_name` that makes NPV zero (NPV assumed monotone on [lo, hi]).
    Returns None when NPV has the same sign at both ends."""
    def f(x):
        return float(project_npv(inp.discount_rate, cash_flow_table(replace(inp, **{field_name: x}))["net"]))
    a, b = lo, hi
    fa, fb = f(a), f(b)
    if np.sign(fa) == np.sign(fb):
        return None
    for _ in range(iterations):
        m = 0.5 * (a + b)
        fm = f(m)
        if np.sign(fm) == np.sign(fa):
            a, fa = m, fm
        else:
            b = m
    return 0.5 * (a + b)


def tornado(inp: Inputs, specs: list[tuple[str, str, float, float]]) -> list[dict]:
    """specs: (label, field, low value, high value). Sorted by NPV swing."""
    base = evaluate(inp)["npv"]
    rows = []
    for label, fname, lo, hi in specs:
        n_lo = evaluate(replace(inp, **{fname: lo}))["npv"]
        n_hi = evaluate(replace(inp, **{fname: hi}))["npv"]
        rows.append({"label": label, "field": fname, "low": lo, "high": hi,
                     "npv_low": n_lo, "npv_high": n_hi, "swing": abs(n_hi - n_lo), "base_npv": base})
    return sorted(rows, key=lambda r: -r["swing"])


def triangular(rng: np.random.Generator, lo: float, mode: float, hi: float, n: int) -> np.ndarray:
    if hi == lo:
        return np.full(n, float(mode))
    return rng.triangular(lo, mode, hi, n)


def monte_carlo(inp: Inputs, dists: dict, n: int, seed: int) -> dict:
    """dists: field -> (low, mode, high) triangular. Returns NPV/IRR samples and stats."""
    rng = np.random.default_rng(seed)
    draws = {f: triangular(rng, *dists[f], n) for f in sorted(dists)}
    t = cash_flow_table(replace(inp, **draws))
    rate = draws.get("discount_rate", np.full(n, inp.discount_rate))
    npvs = project_npv(rate, t["net"])
    irrs = irr(t["net"])
    pct = np.percentile(npvs, [10, 50, 90])
    return {"n": n, "seed": seed, "npv_p10": float(pct[0]), "npv_p50": float(pct[1]), "npv_p90": float(pct[2]),
            "npv_mean": float(np.mean(npvs)), "prob_npv_negative": float(np.mean(npvs < 0)),
            "irr_p50": float(np.nanpercentile(irrs, 50)) if np.any(~np.isnan(irrs)) else None,
            "irr_undefined_share": float(np.mean(np.isnan(irrs))),
            "npv_samples": npvs, "draws": draws}


def default_inputs(**kw) -> Inputs:
    return Inputs(**kw)


__all__ = ["Inputs", "npv", "project_npv", "irr", "payback_years", "discounted_payback", "ramp", "cash_flow_table",
           "evaluate", "breakeven", "tornado", "monte_carlo", "field", "replace"]
