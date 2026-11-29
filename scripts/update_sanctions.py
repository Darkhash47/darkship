"""Download the OpenSanctions maritime list (sanctioned, shadow-fleet and detained vessels) into data/sanctions/.

Run once, and again whenever you want fresh data (the list is updated daily):
    py scripts/update_sanctions.py

Data: OpenSanctions, licensed CC BY-NC 4.0 — free for non-commercial use.
"""
from __future__ import annotations

import json
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "sanctions" / "maritime.csv"
INDEX = "https://data.opensanctions.org/datasets/latest/maritime/index.json"
UA = {"User-Agent": "DarkShip-Detector/0.2 (hackathon project)"}


def get(url: str) -> bytes:
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=120) as r:
        return r.read()


def main():
    print("Reading the OpenSanctions maritime index …")
    index = json.loads(get(INDEX))
    url = next((r.get("url") for r in index.get("resources", []) if (r.get("name") or "").endswith(".csv")), None)
    if not url:
        sys.exit("No CSV file found in the index. Download maritime.csv by hand from "
                 "https://www.opensanctions.org/datasets/maritime/ into data/sanctions/.")
    print(f"Downloading {url} …")
    data = get(url)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_bytes(data)
    sys.path.insert(0, str(ROOT))
    from darkship import sanctions
    db = sanctions._load()
    print(f"Saved {OUT} ({len(data) / 1e6:.1f} MB): {len(db['imo'])} vessels by IMO, {len(db['mmsi'])} by MMSI.")
    print("Restart the web server to use it.")


if __name__ == "__main__":
    main()
