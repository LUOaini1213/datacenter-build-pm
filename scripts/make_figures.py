"""Draw the README figures from results/*.json (no numbers are computed here)."""
from __future__ import annotations

import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from dcpm.jsonio import load_json  # noqa: E402

FIG = ROOT / "figures"
BLUE, ORANGE, GREY, RED = "#2b6cb0", "#dd6b20", "#718096", "#c53030"


def save(fig, name):
    fig.tight_layout()
    fig.savefig(FIG / name, dpi=130, metadata={"Software": None})
    plt.close(fig)


def validation(v):
    fig, ax = plt.subplots(figsize=(6.2, 4.6))
    cc = v["campus_counts"]
    style = {"calibration": (GREY, "o", f"calibration ({cc['calibration']} campuses, first year)"),
             "temporal_holdout": (BLUE, "s", "temporal hold-out (same campuses, second year)"),
             "spatial_holdout": (ORANGE, "^", f"spatial hold-out ({cc['holdout']} other campuses)")}
    for split, (col, mk, lab) in style.items():
        p = [x for x in v["points"] if x["split"] == split]
        ax.scatter([x["actual"] for x in p], [x["model"] for x in p], c=col, marker=mk, s=26, label=lab, alpha=0.8)
    lo, hi = 1.03, 1.26
    ax.plot([lo, hi], [lo, hi], c="k", lw=0.8)
    ax.set_xlim(lo, hi)
    ax.set_ylim(lo, hi)
    ax.set_xlabel("Published quarterly PUE (Google, two decimals)")
    ax.set_ylabel("Model quarterly PUE")
    ax.set_title("Energy model vs published per-campus PUE")
    ax.legend(fontsize=8, loc="upper left")
    ax.grid(alpha=0.3)
    save(fig, "validation_scatter.png")


def cities(f):
    keys = list(f["cities"])
    fig, ax = plt.subplots(figsize=(6.6, 4.0))
    x = np.arange(len(keys))
    d = [f["cities"][k]["design_pue"] for k in keys]
    o = [f["cities"][k]["operating_pue"] for k in keys]
    lim = [f["cities"][k]["policy_limit"] for k in keys]
    ax.bar(x - 0.2, d, 0.4, color=BLUE, label="design PUE (100 % IT load)")
    ax.bar(x + 0.2, o, 0.4, color=ORANGE, label="operating PUE (steady IT load)")
    for i, lv in enumerate(lim):
        ax.plot([i - 0.45, i + 0.45], [lv, lv], c=RED, lw=1.5, label="policy limit" if i == 0 else None)
    ax.errorbar(x - 0.2, d, yerr=f["pue_uncertainty_band"], fmt="none", ecolor="k", capsize=3)
    ax.set_xticks(x)
    ax.set_xticklabels([f["cities"][k]["city_en"].split(" (")[0].split(" /")[0] for k in keys])
    ax.set_ylim(1.0, 1.3)
    ax.set_ylabel("PUE")
    ax.set_title(f"Candidate cities, {f['weather_year']} weather (error bar = hold-out MAE)")
    ax.legend(fontsize=8)
    ax.grid(axis="y", alpha=0.3)
    save(fig, "city_pue.png")


def tornado(f):
    t = f["selected"]["tornado"][::-1]
    fig, ax = plt.subplots(figsize=(7.0, 4.0))
    base = t[0]["base_npv"]
    for i, r in enumerate(t):
        ax.barh(i, r["npv_low"] - base, left=base, color=ORANGE, height=0.6)
        ax.barh(i, r["npv_high"] - base, left=base, color=BLUE, height=0.6)
    ax.axvline(base, c="k", lw=0.8)
    ax.axvline(0, c=RED, lw=0.8, ls="--")
    ax.set_yticks(range(len(t)))
    ax.set_yticklabels([r["label"] for r in t], fontsize=8)
    ax.set_xlabel("NPV, RMB million (orange = first value in label, blue = second)")
    ax.set_title("Tornado - selected city")
    ax.grid(axis="x", alpha=0.3)
    save(fig, "tornado.png")


def s_curve(c):
    s = c["s_curve"]
    fig, ax = plt.subplots(figsize=(6.6, 4.0))
    ax.plot(s["week"], s["pv"], c=GREY, label="PV (baseline)")
    ax.plot(s["week"], s["ev"], c=BLUE, label="EV")
    ax.plot(s["week"], s["ac"], c=ORANGE, label="AC")
    ax.axvline(c["status_week"], c="k", lw=0.8, ls=":")
    ax.set_xlabel("Week")
    ax.set_ylabel("Cumulative RMB million")
    ax.set_title("S-curves - SYNTHETIC ledger")
    ax.legend(fontsize=8)
    ax.grid(alpha=0.3)
    save(fig, "s_curve.png")


def schedule(sch):
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(9.0, 3.6))
    a1.fill_between(range(len(sch["resource_daily"])), sch["resource_daily"], color=BLUE, alpha=0.7, step="post")
    a1.set_xlabel("Day")
    a1.set_ylabel("Workers on site")
    a1.set_title("Resource histogram (baseline, early start)")
    a1.grid(alpha=0.3)
    h = sch["finish_hist"]
    e = np.array(h["edges"])
    a2.bar(e[:-1], h["counts"], width=np.diff(e), align="edge", color=GREY)
    for key, col in (("p50", BLUE), ("p80", ORANGE)):
        a2.axvline(sch["monte_carlo"][key], c=col, label=key.upper())
    a2.axvline(sch["baseline_finish_days"], c="k", ls=":", label="baseline")
    a2.set_xlabel("Days to ready-for-service")
    a2.set_title("Schedule risk (seeded Monte Carlo)")
    a2.legend(fontsize=8)
    a2.grid(alpha=0.3)
    save(fig, "schedule.png")


def main() -> int:
    FIG.mkdir(exist_ok=True)
    validation(load_json(ROOT / "results" / "validation.json"))
    f = load_json(ROOT / "results" / "feasibility.json")
    cities(f)
    tornado(f)
    s_curve(load_json(ROOT / "results" / "control.json"))
    schedule(load_json(ROOT / "results" / "schedule.json"))
    print("figures written:", sorted(p.name for p in FIG.glob("*.png")))
    return 0


if __name__ == "__main__":
    sys.exit(main())
