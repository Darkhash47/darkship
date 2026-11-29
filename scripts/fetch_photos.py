"""Download ship photos (Wikimedia Commons, by IMO) for every vessel we know, so the demo works offline.

  python scripts/fetch_photos.py            # vessels matched on radar images first, then all recorded AIS
Photos and their author/licence go to data/photos/. Ships without a free photo are remembered for a day.
"""
from __future__ import annotations

import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from darkship import photos  # noqa: E402
from darkship.ais import load_csv  # noqa: E402


def main():
    imos: dict[str, str] = {}
    db = ROOT / "data" / "darkship.db"
    if db.exists():
        con = sqlite3.connect(db)
        for imo, name in con.execute("SELECT v.imo, v.name FROM vessels v JOIN detections d ON d.mmsi = v.mmsi "
                                     "WHERE v.imo IS NOT NULL AND v.imo != ''"):
            imos.setdefault(imo, name or "")
    for f in sorted((ROOT / "data").glob("ais_*.csv")):
        for tr in load_csv(f).values():
            if tr.imo:
                imos.setdefault(tr.imo, tr.name)
    print(f"{len(imos)} vessels with an IMO number")
    found = 0
    for i, (imo, name) in enumerate(imos.items(), 1):
        p = photos.photo(imo)
        if p:
            found += 1
            print(f"  [{i}/{len(imos)}] {name or imo}: {p['title']} — {p['artist'] or '?'} ({p['license'] or '?'})")
        elif i % 20 == 0:
            print(f"  [{i}/{len(imos)}] …")
    print(f"Done: {found} photos in data/photos/")


if __name__ == "__main__":
    main()
