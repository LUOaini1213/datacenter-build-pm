"""Download NOAA GHCNh yearly station files listed in config/stations.json.

Raw files go to data/raw/ghcnh/ (git-ignored, never executed). Their SHA-256
hashes are written to data/raw_manifest.json, which is committed. If a file
already exists its hash is checked against the manifest instead. On a mismatch
the committed hash is kept and the script exits 1; to accept a new version of
a file, delete its manifest entry first.

Usage: python scripts/fetch_weather.py [--verify-only]
"""
from __future__ import annotations

import hashlib
import json
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw" / "ghcnh"
MANIFEST = ROOT / "data" / "raw_manifest.json"
BASE = "https://www.ncei.noaa.gov/oa/global-historical-climatology-network/hourly/access/by-year"


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def station_ids(cfg: dict) -> list[str]:
    ids = [s["ghcnh_id"] for s in cfg["china_candidates"]]
    ids += [s["ghcnh_id"] for s in cfg["google_campuses"]]
    return sorted(set(ids))


def main(verify_only: bool = False) -> int:
    cfg = json.loads((ROOT / "config" / "stations.json").read_text(encoding="utf-8"))
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8")) if MANIFEST.exists() else {"files": {}}
    RAW.mkdir(parents=True, exist_ok=True)
    wanted = {f"GHCNh_{sid}_{y}.psv" for sid in station_ids(cfg) for y in cfg["years"]}
    manifest["files"] = {k: v for k, v in manifest["files"].items() if k in wanted}
    bad = 0
    for sid in station_ids(cfg):
        for year in cfg["years"]:
            name = f"GHCNh_{sid}_{year}.psv"
            url = f"{BASE}/{year}/psv/{name}"
            dest = RAW / name
            if not dest.exists():
                if verify_only:
                    print("missing", name)
                    bad += 1
                    continue
                req = urllib.request.Request(url, headers={"User-Agent": "dcpm-desk-study/0.1"})
                for attempt in range(3):
                    try:
                        with urllib.request.urlopen(req, timeout=300) as r, open(dest, "wb") as f:
                            f.write(r.read())
                        break
                    except Exception as exc:  # network hiccup: retry
                        print("retry", name, exc)
                        time.sleep(5)
                else:
                    print("FAILED", name)
                    bad += 1
                    continue
            digest = sha256(dest)
            old = manifest["files"].get(name)
            if old and old["sha256"] != digest:
                print("HASH MISMATCH", name)
                bad += 1
                continue
            manifest["files"][name] = {"url": url, "sha256": digest, "bytes": dest.stat().st_size,
                                       "retrieved": old["retrieved"] if old else time.strftime("%Y-%m-%d")}
            print("ok", name, digest[:12])
    manifest["source"] = "NOAA NCEI Global Historical Climatology Network-hourly (GHCNh) v1, doi:10.25921/jp3d-3v19"
    MANIFEST.write_text(json.dumps(manifest, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main("--verify-only" in sys.argv))
