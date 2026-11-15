"""Simple documented facility energy model (bin method).

For each weather bin (dry bulb tdb, wet bulb twb, hours) and a constant IT
load the model returns facility power by component.  Equations are listed
in docs/methods.md.  Two kinds of parameters exist:

* Design: what is installed (IT split, UPS/transformer losses, fixed loads).
* Cooling: plant behaviour.  approach_offset_k and chiller_carnot_eff are
  the two plant parameters calibrated on Google's published per-campus PUE
  (scripts/validate_google.py); everything else is a stated assumption.
"""
from __future__ import annotations

from dataclasses import dataclass, replace

import numpy as np
import pandas as pd


@dataclass(frozen=True)
class Cooling:
    chws_c: float = 18.0            # chilled-water supply, air-cooled halls
    chwr_c: float = 26.0            # chilled-water return
    tower_approach_k: float = 4.0   # cooling-tower leaving water above wet bulb
    hx_approach_k: float = 1.5      # plate heat exchanger approach
    approach_offset_k: float = 0.0  # calibrated: real-plant shift of all wet-side temperatures
    cond_rise_k: float = 7.0        # condensing temp above tower water (water rise + refrigerant approach)
    evap_drop_k: float = 2.0        # evaporating temp below chilled-water supply
    chiller_carnot_eff: float = 0.55  # calibrated: fraction of Carnot COP achieved
    cop_max: float = 12.0
    air_fan_frac: float = 0.04      # CRAH / fan-wall kW per kW of air-side heat
    chw_pump_frac: float = 0.015    # chilled-water pumps kW per kW of air-side heat
    heat_rejection_frac: float = 0.02  # tower fans + condenser pumps kW per kW rejected
    fws_c: float = 32.0             # liquid-loop facility water supply
    fwr_c: float = 40.0             # liquid-loop facility water return
    dry_approach_k: float = 8.0     # dry cooler approach to dry bulb
    wet_approach_k: float = 5.0     # closed-circuit evaporative cooler approach to wet bulb
    liquid_pump_frac: float = 0.02  # CDU + facility-water pumps kW per kW liquid heat
    dry_fan_frac: float = 0.015
    wet_fan_frac: float = 0.02
    economiser: bool = True         # False = no free cooling at all (used for a flawed design)


@dataclass(frozen=True)
class Design:
    it_design_kw: float
    liquid_it_kw: float = 0.0       # part of IT design load in direct-liquid-cooled racks
    liquid_capture: float = 0.8     # share of liquid-rack heat removed by liquid
    ups_sides: int = 0              # 2 = 2N, 0 = UPS losses not modelled separately
    ups_rated_kw_per_side: float = 0.0
    ups_loss_a0: float = 0.004      # UPS loss per unit rating: a0 + a1 x + a2 x^2
    ups_loss_a1: float = 0.02
    ups_loss_a2: float = 0.01
    tx_count: int = 0
    tx_rated_kva: float = 2500.0
    tx_p0_kw: float = 3.0           # no-load loss per transformer
    tx_pk_kw: float = 19.0          # load loss at rated load per transformer
    power_factor: float = 0.95
    dist_loss_frac: float = 0.0     # LV distribution losses, share of IT load
    aux_fixed_kw: float = 0.0       # lighting, offices, BMS, security, generator heaters
    prop_overhead_frac: float = 0.0  # extra overhead proportional to IT load (archetype only)


def chiller_cop(t_evap_c, t_cond_c, cool: Cooling):
    lift = np.asarray(t_cond_c, dtype=float) - np.asarray(t_evap_c, dtype=float)
    carnot = (np.asarray(t_evap_c, dtype=float) + 273.15) / np.where(lift > 0, lift, 1.0)
    return np.where(lift > 0, np.minimum(cool.chiller_carnot_eff * carnot, cool.cop_max), cool.cop_max)


def plant_state(tdb, twb, cool: Cooling) -> dict:
    """Weather-dependent plant fractions (independent of load)."""
    tdb = np.asarray(tdb, dtype=float)
    twb = np.asarray(twb, dtype=float)
    wet_side = twb + cool.tower_approach_k + cool.approach_offset_k
    t_free = wet_side + cool.hx_approach_k
    free = np.clip((cool.chwr_c - t_free) / (cool.chwr_c - cool.chws_c), 0.0, 1.0)
    cop = chiller_cop(cool.chws_c - cool.evap_drop_k, wet_side + cool.cond_rise_k, cool)
    dry_ok = tdb + cool.dry_approach_k <= cool.fws_c
    trim = np.clip((twb + cool.wet_approach_k + cool.approach_offset_k - cool.fws_c)
                   / (cool.fwr_c - cool.fws_c), 0.0, 1.0)
    if not cool.economiser:
        free = np.zeros_like(free)
        dry_ok = np.zeros_like(dry_ok)
        trim = np.ones_like(trim)
    cop_trim = chiller_cop(cool.fws_c - cool.evap_drop_k, wet_side + cool.cond_rise_k, cool)
    return {"free": free, "cop": cop, "dry_ok": dry_ok, "trim": trim, "cop_trim": cop_trim}


def facility_power(design: Design, cool: Cooling, tdb, twb, load: float) -> dict:
    """Component powers (kW) at IT load fraction `load` of the design IT load."""
    st = plant_state(tdb, twb, cool)
    p_it = load * design.it_design_kw
    p_liq_it = load * design.liquid_it_kw
    p_air_it = p_it - p_liq_it
    if design.ups_sides > 0:
        x = p_it / (design.ups_sides * design.ups_rated_kw_per_side)
        ups = design.ups_sides * design.ups_rated_kw_per_side * (
            design.ups_loss_a0 + design.ups_loss_a1 * x + design.ups_loss_a2 * x * x)
    else:
        ups = 0.0
    dist = design.dist_loss_frac * p_it
    aux = design.aux_fixed_kw
    prop = design.prop_overhead_frac * p_it
    q_air = p_air_it + (1.0 - design.liquid_capture) * p_liq_it + ups + dist + aux
    q_liq = design.liquid_capture * p_liq_it
    fans = cool.air_fan_frac * q_air
    q_mech = (1.0 - st["free"]) * q_air
    chiller = q_mech / st["cop"]
    chw_pumps = cool.chw_pump_frac * q_air
    rejection = cool.heat_rejection_frac * (q_air + chiller)
    liq_fan = np.where(st["dry_ok"], cool.dry_fan_frac, cool.wet_fan_frac)
    liquid = q_liq * (cool.liquid_pump_frac + liq_fan) + st["trim"] * q_liq / st["cop_trim"]
    cooling = fans + chiller + chw_pumps + rejection + liquid
    if design.tx_count > 0:
        load_kw = p_it + ups + dist + aux + cooling + prop
        s_per = load_kw / (design.power_factor * design.tx_count)
        tx = design.tx_count * (design.tx_p0_kw + design.tx_pk_kw * (s_per / design.tx_rated_kva) ** 2)
    else:
        tx = 0.0 * cooling
    total = p_it + cooling + ups + dist + aux + prop + tx
    return {"it": p_it, "fans": fans, "chiller": chiller, "chw_pumps": chw_pumps,
            "heat_rejection": rejection, "liquid_loop": liquid, "ups": ups + 0.0 * cooling,
            "transformers": tx, "distribution": dist + 0.0 * cooling, "aux": aux + 0.0 * cooling,
            "prop_overhead": prop + 0.0 * cooling, "total": total}


def pue_from_bins(design: Design, cool: Cooling, bins: pd.DataFrame, load: float = 1.0) -> dict:
    """Energy-weighted PUE over a set of bins (columns tdb, twb, hours)."""
    h = bins["hours"].to_numpy(dtype=float)
    comp = facility_power(design, cool, bins["tdb"].to_numpy(), bins["twb"].to_numpy(), load)
    it_energy = comp["it"] * h.sum()
    energy = {k: float(np.sum(np.broadcast_to(v, h.shape) * h)) for k, v in comp.items()}
    energy["it"] = float(it_energy)
    pue = energy["total"] / energy["it"] if energy["it"] > 0 else float("nan")
    return {"pue": pue, "energy_kwh": energy, "hours": float(h.sum())}


def mode_hours(bins: pd.DataFrame, cool: Cooling) -> dict:
    """Economiser hours by mode for the chilled-water and liquid loops."""
    st = plant_state(bins["tdb"].to_numpy(), bins["twb"].to_numpy(), cool)
    h = bins["hours"].to_numpy(dtype=float)
    return {
        "chw_full_free_h": float(h[st["free"] >= 1.0].sum()),
        "chw_partial_free_h": float(h[(st["free"] > 0.0) & (st["free"] < 1.0)].sum()),
        "chw_mechanical_h": float(h[st["free"] <= 0.0].sum()),
        "liquid_dry_h": float(h[st["dry_ok"]].sum()),
        "liquid_trim_chiller_h": float(h[st["trim"] > 0.0].sum()),
        "hours": float(h.sum()),
    }


def thresholds(cool: Cooling) -> dict:
    """Wet-bulb / dry-bulb thresholds implied by the cooling parameters."""
    wet = cool.tower_approach_k + cool.approach_offset_k + cool.hx_approach_k
    return {
        "chw_full_free_max_twb_c": cool.chws_c - wet,
        "chw_partial_free_max_twb_c": cool.chwr_c - wet,
        "liquid_dry_max_tdb_c": cool.fws_c - cool.dry_approach_k,
        "liquid_trim_min_twb_c": cool.fws_c - cool.wet_approach_k - cool.approach_offset_k,
    }


def pue_curve(design: Design, cool: Cooling, bins: pd.DataFrame, loads) -> np.ndarray:
    return np.array([pue_from_bins(design, cool, bins, float(u))["pue"] for u in loads])


def with_calibration(cool: Cooling, calib: dict) -> Cooling:
    return replace(cool, approach_offset_k=float(calib["approach_offset_k"]),
                   chiller_carnot_eff=float(calib["chiller_carnot_eff"]))
