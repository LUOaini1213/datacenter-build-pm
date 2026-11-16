"""Shared builders for the hypothetical project: design, cooling, weather bins
and finance inputs, all read from config/assumptions.json and the benchmarks."""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from . import energy, finance

LOADS = tuple(np.round(np.arange(0.1, 1.0001, 0.05), 4))


def v(section: dict, key: str):
    return section[key]["value"]


def china_design(a: dict) -> energy.Design:
    d = a["design"]
    liquid_kw = v(d, "liquid_racks") * v(d, "liquid_rack_kw")
    air_kw = v(d, "air_racks") * v(d, "air_rack_kw")
    if abs(liquid_kw + air_kw - v(d, "it_design_kw")) > 1e-6:
        raise ValueError("rack counts x rack power must equal the IT design load")
    return energy.Design(
        it_design_kw=v(d, "it_design_kw"), liquid_it_kw=liquid_kw, liquid_capture=v(d, "liquid_capture"),
        ups_sides=v(d, "ups_sides"), ups_rated_kw_per_side=v(d, "ups_rated_kw_per_side"),
        ups_loss_a0=v(d, "ups_loss_a0"), ups_loss_a1=v(d, "ups_loss_a1"), ups_loss_a2=v(d, "ups_loss_a2"),
        tx_count=v(d, "tx_count"), tx_rated_kva=v(d, "tx_rated_kva"), tx_p0_kw=v(d, "tx_p0_kw"),
        tx_pk_kw=v(d, "tx_pk_kw"), power_factor=v(d, "power_factor"), dist_loss_frac=v(d, "dist_loss_frac"),
        aux_fixed_kw=v(d, "aux_fixed_kw"))


def china_cooling(a: dict, calib: dict) -> energy.Cooling:
    """Design temperatures are ours; only the chiller efficiency comes from the calibration."""
    d = a["design"]
    return energy.Cooling(chws_c=v(d, "chws_c"), chwr_c=v(d, "chwr_c"), fws_c=v(d, "fws_c"),
                          fwr_c=v(d, "fwr_c"), chiller_carnot_eff=calib["chiller_carnot_eff"])


def annual_bins(root, ghcnh_id: str, year: int) -> pd.DataFrame:
    b = pd.read_csv(Path(root) / "data" / "derived" / "bins" / f"{ghcnh_id}_{year}.csv")
    return b.groupby(["tdb", "twb"], as_index=False)["hours"].sum()


def finance_inputs(a: dict, bm: dict, tariff: float, pue_values) -> finance.Inputs:
    f = a["finance"]
    return finance.Inputs(
        capex_rmb_m=bm["capex_rmb_m_per_mw"]["base"] * v(a["design"], "it_design_kw") / 1000.0,
        rent_rmb_kw_month=bm["gds_rent_rmb_per_kw_month"], tariff_rmb_kwh=tariff,
        steady_utilisation=bm["utilisation"]["base"], move_in_months=bm["move_in_months"]["base"],
        draw_factor=v(f, "draw_factor"), discount_rate=v(f, "discount_rate"),
        pue_loads=LOADS, pue_values=tuple(float(x) for x in pue_values),
        it_design_kw=v(a["design"], "it_design_kw"), phasing=tuple(v(f, "capex_phasing")),
        operating_years=v(f, "operating_years"), staff_rmb_m=v(f, "staff_rmb_m_per_year"),
        maintenance_frac=v(f, "maintenance_frac_of_capex"), insurance_frac=v(f, "insurance_frac_of_capex"),
        battery_year=v(f, "battery_replacement_year"), battery_frac=v(f, "battery_replacement_frac_of_capex"))


def activity_budgets(net, capex_by_system: dict) -> np.ndarray:
    """Cost-loaded baseline: each system's base capex spread over its activities by weight."""
    weights = np.array([x["weight"] for x in net.info])
    budgets = np.zeros(len(net.ids))
    for acc, val in capex_by_system.items():
        mask = np.array([x["account"] == acc for x in net.info])
        budgets[mask] = val["base"] * weights[mask] / weights[mask].sum()
    return budgets
