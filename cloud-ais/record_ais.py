"""Record the aisstream.io AIS feed into a DarkShip CSV (free key: https://aisstream.io).

Start it in advance and leave it running; the recording is later matched with an image
taken during that time:
    export AISSTREAM_KEY="..."
    python scripts/record_ais.py --bbox 30.0 43.0 38.0 47.5 --out data/ais_live.csv

Requires: pip install websockets
aisstream coverage depends on volunteer shore stations; check that your area is covered.
"""
from __future__ import annotations

import argparse
import asyncio
import csv
import json
import os
import sys
from pathlib import Path

URL = "wss://stream.aisstream.io/v0/stream"
FIELDS = ["mmsi", "timestamp", "lat", "lon", "sog", "cog", "name", "length_m", "imo", "flag"]


async def run(bbox, out: Path):
    import websockets

    key = os.environ.get("AISSTREAM_KEY")
    if not key:
        sys.exit("Set the AISSTREAM_KEY environment variable")
    lon_min, lat_min, lon_max, lat_max = bbox
    static: dict[str, dict] = {}
    new = not out.exists()
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        if new:
            w.writeheader()
        n = 0
        seen: set[str] = set()
        while True:
            try:
                async with websockets.connect(URL, open_timeout=60, ping_interval=30, ping_timeout=60) as ws:
                    await ws.send(json.dumps({"APIKey": key,
                                              "BoundingBoxes": [[[lat_min, lon_min], [lat_max, lon_max]]],
                                              "FilterMessageTypes": ["PositionReport", "ShipStaticData"]}))
                    print("connected, waiting for ships...", flush=True)
                    async for raw in ws:
                        msg = json.loads(raw)
                        meta = msg.get("MetaData", {})
                        mmsi = str(meta.get("MMSI", ""))
                        if msg.get("MessageType") == "ShipStaticData":
                            sd = msg["Message"]["ShipStaticData"]
                            dim = sd.get("Dimension") or {}
                            length = (dim.get("A") or 0) + (dim.get("B") or 0)
                            static[mmsi] = {"name": (sd.get("Name") or "").strip(), "imo": sd.get("ImoNumber") or "",
                                            "length_m": length or ""}
                            continue
                        pr = msg.get("Message", {}).get("PositionReport")
                        if not pr:
                            continue
                        ts = meta.get("time_utc", "")[:19].replace(" ", "T") + "Z"
                        st = static.get(mmsi, {})
                        w.writerow({"mmsi": mmsi, "timestamp": ts, "lat": pr.get("Latitude"), "lon": pr.get("Longitude"),
                                    "sog": pr.get("Sog"), "cog": pr.get("Cog"),
                                    "name": st.get("name") or (meta.get("ShipName") or "").strip(),
                                    "length_m": st.get("length_m", ""), "imo": st.get("imo", ""), "flag": ""})
                        n += 1
                        seen.add(mmsi)
                        if n % 10 == 0:
                            f.flush()
                            print(f"\rpositions recorded: {n}, ships: {len(seen)}   ", end="", flush=True)
            except (OSError, websockets.exceptions.WebSocketException) as e:
                print(f"\nconnection lost ({e}); reconnecting in 10 s", flush=True)
                f.flush()
                await asyncio.sleep(10)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--bbox", nargs=4, type=float, required=True, metavar=("LON_MIN", "LAT_MIN", "LON_MAX", "LAT_MAX"))
    ap.add_argument("--out", default="data/ais_live.csv")
    ap.add_argument("--minutes", type=float, default=0, help="stop after this many minutes (default: run until Ctrl+C)")
    a = ap.parse_args()

    async def limited():
        if a.minutes > 0:
            try:
                await asyncio.wait_for(run(a.bbox, Path(a.out)), timeout=a.minutes * 60)
            except (asyncio.TimeoutError, TimeoutError):
                print(f"\nTime is up ({a.minutes:g} min). Saved to {a.out}")
        else:
            await run(a.bbox, Path(a.out))
    try:
        asyncio.run(limited())
    except KeyboardInterrupt:
        print("\nStopped.")


if __name__ == "__main__":
    main()
