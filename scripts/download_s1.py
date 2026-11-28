"""Search and download Sentinel-1 GRD images from the Copernicus Data Space Ecosystem (free).

1. Register at https://dataspace.copernicus.eu
2. Set your login in environment variables:
     export CDSE_USER="you@example.com"   (Windows PowerShell:  $env:CDSE_USER="you@example.com")
     export CDSE_PASSWORD="..."
3. Search:   python scripts/download_s1.py search --bbox 32.9 44.3 33.9 44.9 --days 7
   Download: python scripts/download_s1.py download --id <Id from search> --out data/raw

One GRD product is about 1 GB.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

CATALOG = "https://catalogue.dataspace.copernicus.eu/odata/v1/Products"
TOKEN_URL = "https://identity.dataspace.copernicus.eu/auth/realms/CDSE/protocol/openid-connect/token"
DOWNLOAD = "https://zipper.dataspace.copernicus.eu/odata/v1/Products({id})/$value"


def search(bbox, days: int, top: int = 20):
    lon_min, lat_min, lon_max, lat_max = bbox
    poly = (f"POLYGON(({lon_min} {lat_min},{lon_max} {lat_min},{lon_max} {lat_max},"
            f"{lon_min} {lat_max},{lon_min} {lat_min}))")
    start = (datetime.now(timezone.utc) - timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%S.000Z")
    flt = (f"Collection/Name eq 'SENTINEL-1' and contains(Name,'_GRDH_') "
           f"and OData.CSC.Intersects(area=geography'SRID=4326;{poly}') "
           f"and ContentDate/Start gt {start}")
    q = urllib.parse.urlencode({"$filter": flt, "$orderby": "ContentDate/Start desc", "$top": top})
    with urllib.request.urlopen(f"{CATALOG}?{q}", timeout=60) as r:
        items = json.load(r).get("value", [])
    for it in items:
        print(f"{it['ContentDate']['Start'][:19]}  {it['Id']}  {it['Name']}")
    if not items:
        print("No images found. Increase --days or the area.")


def token() -> str:
    user, pwd = os.environ.get("CDSE_USER"), os.environ.get("CDSE_PASSWORD")
    if not user or not pwd:
        sys.exit("Set the CDSE_USER and CDSE_PASSWORD environment variables")
    data = urllib.parse.urlencode({"client_id": "cdse-public", "grant_type": "password",
                                   "username": user, "password": pwd}).encode()
    with urllib.request.urlopen(urllib.request.Request(TOKEN_URL, data=data), timeout=60) as r:
        return json.load(r)["access_token"]


def download(product_id: str, out_dir: Path):
    out_dir.mkdir(parents=True, exist_ok=True)
    req = urllib.request.Request(DOWNLOAD.format(id=product_id), headers={"Authorization": f"Bearer {token()}"})
    with urllib.request.urlopen(req, timeout=600) as r:
        name = r.headers.get_filename() or f"{product_id}.zip"
        path = out_dir / name
        total = int(r.headers.get("Content-Length") or 0)
        done = 0
        with open(path, "wb") as f:
            while chunk := r.read(1 << 20):
                f.write(chunk)
                done += len(chunk)
                if total:
                    print(f"\r{done / 1e6:.0f} / {total / 1e6:.0f} MB", end="", flush=True)
    print(f"\nSaved: {path}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("search")
    s.add_argument("--bbox", nargs=4, type=float, required=True, metavar=("LON_MIN", "LAT_MIN", "LON_MAX", "LAT_MAX"))
    s.add_argument("--days", type=int, default=7)
    d = sub.add_parser("download")
    d.add_argument("--id", required=True)
    d.add_argument("--out", default="data/raw")
    a = ap.parse_args()
    if a.cmd == "search":
        search(a.bbox, a.days)
    else:
        download(a.id, Path(a.out))


if __name__ == "__main__":
    main()
