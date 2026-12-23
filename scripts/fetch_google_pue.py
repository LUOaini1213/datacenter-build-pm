"""Download Google's data-centre efficiency page, record its SHA-256 and keep
only the per-campus PUE figures in data/derived/google_pue_quarterly.csv.
The page itself stays in data/raw/google/ (git-ignored).

The page bytes change without a change of the figures, so the figures are what
is compared with the committed table. If they differ, nothing is overwritten
and the script exits 1; run it with --accept-new to replace the committed table."""
from __future__ import annotations

import hashlib
import json
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from dcpm.google_pue import load_quarterly, parse_efficiency_html, write_csv  # noqa: E402

URL = "https://datacenters.google/efficiency/"


def main(accept_new: bool = False) -> int:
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
    table = ROOT / "data" / "derived" / "google_pue_quarterly.csv"
    if table.exists() and not accept_new:
        old_rows = load_quarterly(table)
        new_rows = {(r["campus"], r["year"], r["quarter"]): float(r["quarterly_pue"]) for r in rows if r["quarterly_pue"]}
        changed = sorted(k for k in set(old_rows) | set(new_rows) if old_rows.get(k) != new_rows.get(k))
        if changed:
            print(f"FIGURES DIFFER from the committed table in {len(changed)} places, first: {changed[0]}; "
                  "nothing written (use --accept-new to replace it)")
            return 1
        print("rows", len(rows), "sha256", digest, "- figures identical to the committed table, nothing written")
        return 0
    write_csv(rows, table)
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
    sys.exit(main("--accept-new" in sys.argv))
