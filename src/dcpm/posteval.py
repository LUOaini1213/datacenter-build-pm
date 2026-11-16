"""Post-evaluation: feasibility-stage estimates versus 'actuals'.

What stands in for actuals (labelled in every output):
* construction cost and duration: the SYNTHETIC ledger (progress.py)
* weather in operation: REAL 2025 GHCNh weather for the selected city
* utilisation ramp: a stress case built from REAL benchmarks (lowest
  utilisation V2, slowest move-in G2) - not observed data for this project
Report headings follow Article 14 of 发改评督规〔2024〕1103号 (verified);
the content under each heading is my own.
"""
from __future__ import annotations


def pct(a: float, b: float) -> float:
    """Percentage change from b to a."""
    return 100.0 * (a - b) / b


def account_variances(budgets: dict, actuals: dict) -> dict:
    return {k: {"budget": budgets[k], "actual": actuals[k], "var_pct": pct(actuals[k], budgets[k])}
            for k in budgets if budgets[k] > 0}


def worst(variances: dict) -> tuple[str, float]:
    k = max(variances, key=lambda a: variances[a]["var_pct"])
    return k, variances[k]["var_pct"]


def largest_overrun(baseline_d: dict, actual_d: dict, critical: set) -> tuple[str, float]:
    """Baseline-critical activity whose duration grew the most (days)."""
    grow = {a: actual_d[a] - baseline_d[a] for a in sorted(critical)}
    k = max(grow, key=lambda a: grow[a])
    return k, grow[k]


def verdict(value: float, limit: float) -> str:
    return "meets" if value <= limit else "exceeds"
