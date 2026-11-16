"""Write README.md from results/*.json (see src/dcpm/readme.py)."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from dcpm import readme  # noqa: E402
from dcpm.jsonio import write_text  # noqa: E402

if __name__ == "__main__":
    text = readme.build(readme.load_results(ROOT / "results"))
    write_text(ROOT / "README.md", text)
    print("README.md written,", len(text.splitlines()), "lines")
