"""Download Google's data-centre efficiency page, record its SHA-256 and keep
only the per-campus PUE figures in data/derived/google_pue_quarterly.csv.
The page itself stays in data/raw/google/ (git-ignored)."""
from __future__ import annotations

import hashlib
import json
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from dcpm.google_pue import parse_efficiency_html, write_csv  # noqa: E402

URL = "https://datacenters.google/efficiency/"


def main() -> int:
    raw_dir = ROOT / "data" / "raw" / "google"
    raw_dir.mkdir(parents=True, exist_ok=True)
    dest = raw_dir / "efficiency.html"
    if not dest.exists():
        req = urllib.request.Request(URL, headers={"User-Agent": "Mozilla/5.0 (dcpm desk study)"})
        with urllib.request.urlopen(req, timeout=120) as r:
            dest.write_bytes(r.read())
    data = dest.read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    rows = parse_efficiency_html(data.decode("utf-8", "replace"))
    write_csv(rows, ROOT / "data" / "derived" / "google_pue_quarterly.csv")
    manifest_path = ROOT / "data" / "raw_manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    old = manifest.get("google_efficiency_page", {})
    manifest["google_efficiency_page"] = {
        "url": URL, "sha256": digest, "bytes": len(data),
        "retrieved": old.get("retrieved", time.strftime("%Y-%m-%d")) if old.get("sha256") == digest
        else time.strftime("%Y-%m-%d"),
        "rows_extracted": len(rows)}
    manifest_path.write_text(json.dumps(manifest, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    print("rows", len(rows), "sha256", digest)
    return 0


if __name__ == "__main__":
    sys.exit(main())
