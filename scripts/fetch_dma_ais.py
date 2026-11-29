"""Download historical AIS from the Danish Maritime Authority (free) and convert it for DarkShip.

The DMA publishes every day of AIS from its shore stations as a zipped CSV at http://aisdata.ais.dk/
(about 0.5-1 GB per day). This script downloads one day, keeps only the area and the hours you need,
thins it to one fix per vessel per minute and writes data/ais_dk_<date>.csv in the DarkShip format.

Typical use (past day, no waiting for a live recording):
  python scripts/fetch_s1.py --area skagen --days 4 --list          # find a pass, e.g. 2026-11-28 05:39 UTC
  python scripts/fetch_dma_ais.py --area skagen --date 2026-11-28 --time 05:39
  python scripts/fetch_s1.py --area skagen --days 4 --index N --ais data/ais_dk_2026-11-28.csv

  python scripts/fetch_dma_ais.py --latest                          # which day is published last
The zip is kept in data/dk_cache/ so other areas of the same day need no new download.
Data: Danish Maritime Authority, see https://dma.dk (conditions for the use of data).
"""
from __future__ import annotations

import argparse
import csv
import io
import sys
import urllib.error
import urllib.request
import zipfile
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
from fetch_s1 import AREAS  # noqa: E402

BASE = "http://aisdata.ais.dk"
CACHE = ROOT / "data" / "dk_cache"
SHIP_TYPES = {"Class A", "Class B"}   # drop base stations, AtoN, SAR aircraft
UA = {"User-Agent": "DarkShip-Detector/0.2 (CASSINI hackathon)"}


def candidates(d: date) -> list[str]:
    n = f"aisdk-{d.isoformat()}.zip"
    return [f"{BASE}/{n}", f"{BASE}/{d.year}/{n}"]


def exists(url: str) -> int | None:
    """Size in bytes if the file is published, else None."""
    try:
        req = urllib.request.Request(url, method="HEAD", headers=UA)
        with urllib.request.urlopen(req, timeout=30) as r:
            return int(r.headers.get("Content-Length") or 0)
    except (urllib.error.URLError, TimeoutError, ValueError):
        return None


def find(d: date) -> tuple[str, int] | None:
    for u in candidates(d):
        s = exists(u)
        if s is not None:
            return u, s
    return None


def download(d: date) -> Path:
    CACHE.mkdir(parents=True, exist_ok=True)
    out = CACHE / f"aisdk-{d.isoformat()}.zip"
    if out.exists() and zipfile.is_zipfile(out):
        print(f"Using cached {out.name}")
        return out
    hit = find(d)
    if not hit:
        sys.exit(f"{d} is not published yet. Run with --latest to see the newest day.")
    url, size = hit
    print(f"Downloading {url} ({size / 1e6:.0f} MB) …")
    tmp = out.with_suffix(".part")
    got = 0
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as r, open(tmp, "wb") as f:
        while chunk := r.read(1 << 20):
            f.write(chunk)
            got += len(chunk)
            if size:
                print(f"\r  {got / 1e6:6.0f} / {size / 1e6:.0f} MB", end="", flush=True)
    print()
    tmp.replace(out)
    return out


def num(v: str) -> float | None:
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def convert(zpath: Path, bbox, t0: datetime, t1: datetime, out: Path, step_s: int = 60) -> tuple[int, int]:
    lon0, lat0, lon1, lat1 = bbox
    last: dict[str, datetime] = {}
    static: dict[str, dict] = {}
    rows = []
    with zipfile.ZipFile(zpath) as z:
        name = next(n for n in z.namelist() if n.lower().endswith(".csv"))
        with z.open(name) as raw:
            rd = csv.reader(io.TextIOWrapper(raw, encoding="utf-8", errors="replace", newline=""))
            head = [h.strip().lstrip("#").strip().lower() for h in next(rd)]
            ix = {h: i for i, h in enumerate(head)}
            c = lambda r, k: r[ix[k]] if k in ix and ix[k] < len(r) else ""  # noqa: E731
            for n_row, r in enumerate(rd, 1):
                if n_row % 2_000_000 == 0:
                    print(f"  {n_row / 1e6:.0f} M rows read, {len(rows)} kept", flush=True)
                if c(r, "type of mobile") not in SHIP_TYPES:
                    continue
                lat, lon = num(c(r, "latitude")), num(c(r, "longitude"))
                if lat is None or lon is None or not (lat0 <= lat <= lat1 and lon0 <= lon <= lon1):
                    continue
                try:
                    t = datetime.strptime(c(r, "timestamp"), "%d/%m/%Y %H:%M:%S").replace(tzinfo=timezone.utc)
                except ValueError:
                    continue
                if not (t0 <= t <= t1):
                    continue
                mmsi = c(r, "mmsi").strip()
                if len(mmsi) != 9:
                    continue
                s = static.setdefault(mmsi, {})
                nm, imo, ln = c(r, "name").strip(), c(r, "imo").strip(), num(c(r, "length"))
                if nm and nm.lower() != "unknown":
                    s["name"] = nm
                if imo.isdigit() and len(imo) == 7:
                    s["imo"] = imo
                if ln and ln > 0:
                    s["length_m"] = ln
                p = last.get(mmsi)
                if p is not None and (t - p).total_seconds() < step_s:
                    continue
                last[mmsi] = t
                rows.append((mmsi, t, lat, lon, num(c(r, "sog")), num(c(r, "cog"))))
    rows.sort(key=lambda x: x[1])
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["mmsi", "timestamp", "lat", "lon", "sog", "cog", "name", "length_m", "imo", "flag"])
        for mmsi, t, lat, lon, sog, cog in rows:
            s = static.get(mmsi, {})
            w.writerow([mmsi, t.strftime("%Y-%m-%dT%H:%M:%SZ"), f"{lat:.6f}", f"{lon:.6f}",
                        "" if sog is None else sog, "" if cog is None else cog,
                        s.get("name", ""), s.get("length_m", ""), s.get("imo", ""), ""])
    return len(rows), len(last)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--area", choices=sorted(AREAS), help="preset area (Danish: skagen, oresund, storebaelt)")
    ap.add_argument("--bbox", nargs=4, type=float, metavar=("LON_MIN", "LAT_MIN", "LON_MAX", "LAT_MAX"))
    ap.add_argument("--date", help="day, YYYY-MM-DD (UTC)")
    ap.add_argument("--time", help="radar pass time HH:MM UTC; keeps ±--hours around it (default: whole day)")
    ap.add_argument("--hours", type=float, default=2.0, help="window around --time, hours (default 2)")
    ap.add_argument("--latest", action="store_true", help="show the newest published days and exit")
    a = ap.parse_args()

    if a.latest:
        today = datetime.now(timezone.utc).date()
        found = 0
        for k in range(0, 15):
            d = today - timedelta(days=k)
            hit = find(d)
            if hit:
                print(f"{d}  published  ({hit[1] / 1e6:.0f} MB)  {hit[0]}")
                found += 1
                if found == 3:
                    break
        if not found:
            print("No day of the last two weeks found. Open http://aisdata.ais.dk/ in a browser to check.")
        return

    if not a.date or not (a.area or a.bbox):
        ap.error("give --date and --area (or --bbox)")
    d = date.fromisoformat(a.date)
    bbox = AREAS[a.area] if a.area else tuple(a.bbox)
    if a.time:
        hh, mm = map(int, a.time.split(":"))
        mid = datetime(d.year, d.month, d.day, hh, mm, tzinfo=timezone.utc)
        t0, t1 = mid - timedelta(hours=a.hours), mid + timedelta(hours=a.hours)
    else:
        t0 = datetime(d.year, d.month, d.day, tzinfo=timezone.utc)
        t1 = t0 + timedelta(days=1)
    z = download(d)
    out = ROOT / "data" / f"ais_dk_{d.isoformat()}.csv"
    print(f"Filtering {t0:%H:%M}–{t1:%H:%M} UTC inside {bbox} …")
    n, v = convert(z, bbox, t0, t1, out)
    print(f"Saved {out.relative_to(ROOT)}: {n} positions, {v} vessels.")
    if n == 0:
        print("Nothing in this area/time — check the area and the pass time.")


if __name__ == "__main__":
    main()
