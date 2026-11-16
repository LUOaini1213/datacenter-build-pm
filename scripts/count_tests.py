"""Record the number of collected tests in results/meta.json (checked by a test)."""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from dcpm.jsonio import dump_json  # noqa: E402


def main() -> int:
    out = subprocess.run([sys.executable, "-m", "pytest", "--collect-only", "-q"], cwd=ROOT,
                         capture_output=True, text=True).stdout
    m = re.search(r"(\d+) tests? collected", out)
    per_file = re.findall(r"^tests[\/]\S+\.py: (\d+)$", out, flags=re.M)
    if m:
        total = int(m.group(1))
    elif per_file:
        total = sum(int(x) for x in per_file)
    else:
        print(out[-500:])
        return 1
    files = len(list((ROOT / "tests").glob("test_*.py")))
    dump_json(ROOT / "results" / "meta.json", {"tests_collected": total, "test_files": files})
    print("tests collected", total)
    return 0


if __name__ == "__main__":
    sys.exit(main())
