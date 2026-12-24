"""Run the whole pipeline in order. Raw weather must already be in data/raw
(scripts/fetch_weather.py, scripts/fetch_google_pue.py) only for the first two
steps; with --from-derived they are skipped and everything is rebuilt from the
committed bin tables and figures-only CSVs (no network, no raw data needed)."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STEPS_RAW = ["build_weather.py"]
STEPS = ["validate_google.py", "run_feasibility.py", "run_review.py", "run_control.py", "run_posteval.py",
         "run_change_impact.py", "count_tests.py", "make_figures.py", "build_change_report.py", "build_readme.py"]


def main() -> int:
    steps = STEPS if "--from-derived" in sys.argv else STEPS_RAW + STEPS
    for step in steps:
        print(f"== {step}", flush=True)
        r = subprocess.run([sys.executable, str(ROOT / "scripts" / step)], cwd=ROOT)
        if r.returncode != 0:
            print(f"step failed: {step}")
            return r.returncode
    return 0


if __name__ == "__main__":
    sys.exit(main())
