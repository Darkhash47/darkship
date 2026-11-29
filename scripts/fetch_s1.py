"""Fetch a real Sentinel-1 image for an area and process it — one command.

Uses the Copernicus Data Space Ecosystem Sentinel Hub API (free quota). The image comes
already orthorectified and cropped to the area (EPSG:4326, ~20 m), so it lines up with the map.

Setup (once):
  1. Register at https://dataspace.copernicus.eu
  2. Open https://shapps.dataspace.copernicus.eu/dashboard/ → User settings → OAuth clients → Create.
  3. Copy cdse.example.json to cdse.json and paste the client id and secret.

Run:
  python scripts/fetch_s1.py --area sevastopol                 # latest pass over a preset area
  python scripts/fetch_s1.py --bbox 32.9 44.3 33.9 44.9 --ais data/ais.csv
  python scripts/fetch_s1.py --area kerch --list               # passes of the last 12 days
  python scripts/fetch_s1.py --area odesa --next               # expected next passes (12-day repeat)
  Past days with full AIS: Danish areas (skagen, oresund, storebaelt) + scripts/fetch_dma_ais.py
Large areas are split into tiles of up to 50 km (at 20 m); tiles over land or outside the
radar swath are skipped. All tiles of one pass show up as one image in the web app.
Without --ais, ships are detected but not checked against AIS (status "detected").
"""
from __future__ import annotations

import argparse
import io
import json
import math
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from darkship import db, landmask  # noqa: E402
from darkship.ais import load_csv, parse_time  # noqa: E402
from darkship.geo import AffineTransform, BBox  # noqa: E402
from darkship.pipeline import SceneMeta, process_scene  # noqa: E402

TOKEN_URL = "https://identity.dataspace.copernicus.eu/auth/realms/CDSE/protocol/openid-connect/token"
CATALOG_URL = "https://sh.dataspace.copernicus.eu/api/v1/catalog/1.0.0/search"
PROCESS_URL = "https://sh.dataspace.copernicus.eu/api/v1/process"
MAX_PX = 2500          # Process API limit per side
PASS_GAP = timedelta(minutes=5)   # catalog slices closer than this belong to one pass
AREAS = {   # lon_min lat_min lon_max lat_max
    "sevastopol": (32.9, 44.3, 33.9, 44.9),
    "kerch": (35.9, 44.9, 37.0, 45.6),
    "novorossiysk": (37.3, 44.4, 38.3, 44.95),
    "odesa": (29.6, 45.6, 31.2, 46.7),
    "bosphorus": (28.6, 40.9, 29.9, 41.6),
    "constanta": (28.4, 43.8, 29.6, 44.5),
    "varna": (27.8, 42.95, 28.45, 43.35),
    "burgas": (27.4, 42.3, 28.1, 42.7),
    "bulgaria": (27.4, 42.3, 28.6, 43.5),   # Burgas + Varna coast, ~6 tiles
    "crimea-west": (32.3, 44.2, 34.0, 45.8),
    "blacksea": (27.3, 40.9, 42.0, 47.3),   # for --next / --list; too big to download whole
    # Denmark: free historical AIS (scripts/fetch_dma_ais.py), so past passes can be checked in full
    "skagen": (10.35, 57.55, 11.0, 57.95),     # Skaw anchorage, ship-to-ship transfers
    "oresund": (12.45, 55.55, 12.95, 56.15),   # Copenhagen – Helsingør strait
    "storebaelt": (10.75, 55.2, 11.25, 55.85), # Great Belt, Baltic tanker route
}
DB_SCALE, DB_OFFSET = 900.0, 50.0   # dB → UINT16: (dB + 50) * 900

EVALSCRIPT = f"""//VERSION=3
function setup() {{
  return {{ input: ["VV", "dataMask"], output: {{ bands: 1, sampleType: "UINT16" }} }};
}}
function evaluatePixel(s) {{
  if (s.dataMask == 0) return [0];
  var db = 10 * Math.log(Math.max(s.VV, 1e-6)) / Math.LN10;
  return [Math.max(1, Math.min(65535, Math.round((db + {DB_OFFSET}) * {DB_SCALE})))];
}}"""


def _credentials() -> tuple[str, str]:
    cfg = ROOT / "cdse.json"
    if cfg.exists():
        c = json.loads(cfg.read_text(encoding="utf-8"))
        return c["client_id"], c["client_secret"]
    cid, sec = os.environ.get("CDSE_CLIENT_ID"), os.environ.get("CDSE_CLIENT_SECRET")
    if not cid or not sec:
        sys.exit("No credentials: create cdse.json (see cdse.example.json) or set CDSE_CLIENT_ID / CDSE_CLIENT_SECRET.")
    return cid, sec


def _post(url: str, data: bytes, headers: dict, timeout: int = 120) -> bytes:
    req = urllib.request.Request(url, data=data, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.read()
    except urllib.error.HTTPError as e:
        sys.exit(f"HTTP {e.code} from {url}:\n{e.read().decode('utf-8', 'replace')[:800]}")


def get_token() -> str:
    cid, sec = _credentials()
    body = urllib.parse.urlencode({"grant_type": "client_credentials", "client_id": cid, "client_secret": sec}).encode()
    raw = _post(TOKEN_URL, body, {"Content-Type": "application/x-www-form-urlencoded"})
    return json.loads(raw)["access_token"]


def search(token: str, bbox: BBox, days: int) -> list[dict]:
    end = datetime.now(timezone.utc)
    start = end - timedelta(days=days)
    body = {"bbox": bbox.as_list(), "collections": ["sentinel-1-grd"], "limit": 100,
            "datetime": f"{start:%Y-%m-%dT%H:%M:%SZ}/{end:%Y-%m-%dT%H:%M:%SZ}"}
    feats: list[dict] = []
    for _ in range(20):   # follow pagination, up to 2000 slices
        raw = _post(CATALOG_URL, json.dumps(body).encode(),
                    {"Authorization": f"Bearer {token}", "Content-Type": "application/json"})
        page = json.loads(raw)
        feats += page.get("features", [])
        nxt = (page.get("context") or {}).get("next")
        if not nxt:
            break
        body["next"] = nxt
    feats.sort(key=lambda f: f["properties"]["datetime"], reverse=True)
    return feats


def _size(bbox: BBox, res_m: float) -> tuple[int, int]:
    lat_c = (bbox.lat_min + bbox.lat_max) / 2
    w_m = (bbox.lon_max - bbox.lon_min) * 111_320 * math.cos(math.radians(lat_c))
    h_m = (bbox.lat_max - bbox.lat_min) * 110_574
    scale = max(1.0, max(w_m, h_m) / res_m / MAX_PX)
    return max(1, round(w_m / res_m / scale)), max(1, round(h_m / res_m / scale))


def fetch_image(token: str, bbox: BBox, t0: datetime, t1: datetime, res_m: float) -> np.ndarray:
    w, h = _size(bbox, res_m)
    req = {
        "input": {
            "bounds": {"bbox": bbox.as_list(), "properties": {"crs": "http://www.opengis.net/def/crs/EPSG/0/4326"}},
            "data": [{
                "type": "sentinel-1-grd",
                "dataFilter": {"timeRange": {"from": f"{t0:%Y-%m-%dT%H:%M:%SZ}", "to": f"{t1:%Y-%m-%dT%H:%M:%SZ}"},
                               "acquisitionMode": "IW", "resolution": "HIGH", "mosaickingOrder": "mostRecent"},
                "processing": {"backCoeff": "SIGMA0_ELLIPSOID", "orthorectify": True, "demInstance": "COPERNICUS_30"},
            }],
        },
        "output": {"width": w, "height": h, "responses": [{"identifier": "default", "format": {"type": "image/png"}}]},
        "evalscript": EVALSCRIPT,
    }
    print(f"  downloading {w}×{h} px …", flush=True)
    raw = _post(PROCESS_URL, json.dumps(req).encode(),
                {"Authorization": f"Bearer {token}", "Content-Type": "application/json", "Accept": "image/png"}, 300)
    return np.array(Image.open(io.BytesIO(raw))).astype(np.float64)


def to_intensity(v: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    nodata = v <= 0
    intensity = 10 ** ((v / DB_SCALE - DB_OFFSET) / 10)
    if (~nodata).any():
        intensity[nodata] = float(np.median(intensity[~nodata]))
    return intensity.astype(np.float32), nodata


# ---------- passes ----------
def _rings(geom: dict) -> list[list]:
    if not geom:
        return []
    if geom["type"] == "Polygon":
        return [geom["coordinates"][0]]
    if geom["type"] == "MultiPolygon":
        return [poly[0] for poly in geom["coordinates"]]
    return []


def _in_ring(lon: float, lat: float, ring: list) -> bool:
    inside = False
    for k in range(len(ring) - 1):
        (x1, y1), (x2, y2) = ring[k][:2], ring[k + 1][:2]
        if (y1 > lat) != (y2 > lat) and lon < x1 + (lat - y1) * (x2 - x1) / (y2 - y1):
            inside = not inside
    return inside


def group_passes(feats: list[dict]) -> list[dict]:
    """Catalog returns one entry per ~25 s product slice; merge consecutive slices into passes (newest first)."""
    items = sorted(feats, key=lambda f: f["properties"]["datetime"])
    passes: list[dict] = []
    for f in items:
        t = parse_time(f["properties"]["datetime"])
        if passes and t - passes[-1]["end"] <= PASS_GAP:
            passes[-1]["end"] = t
            passes[-1]["slices"].append(f)
        else:
            passes.append({"start": t, "end": t, "slices": [f]})
    return passes[::-1]


def slice_for(p: dict, lon: float, lat: float) -> dict | None:
    for f in p["slices"]:
        if any(_in_ring(lon, lat, r) for r in _rings(f.get("geometry"))):
            return f
    return None


def tile_covered(p: dict, t: BBox) -> bool:
    pts = [(t.lon_min, t.lat_min), (t.lon_max, t.lat_min), (t.lon_min, t.lat_max), (t.lon_max, t.lat_max),
           ((t.lon_min + t.lon_max) / 2, (t.lat_min + t.lat_max) / 2)]
    rings = [r for f in p["slices"] for r in _rings(f.get("geometry"))]
    if not rings:
        return True
    if any(_in_ring(x, y, r) for x, y in pts for r in rings):
        return True
    if any(t.contains(v[1], v[0]) for r in rings for v in r):
        return True
    # a swath edge may cross the tile without a corner or vertex inside it
    box = [(t.lon_min, t.lat_min), (t.lon_max, t.lat_min), (t.lon_max, t.lat_max), (t.lon_min, t.lat_max), (t.lon_min, t.lat_min)]

    def cross(a, b, c, d):
        def o(p, q, r):
            return (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])
        return o(a, b, c) * o(a, b, d) < 0 and o(c, d, a) * o(c, d, b) < 0
    return any(cross(r[k][:2], r[k + 1][:2], box[m], box[m + 1])
               for r in rings for k in range(len(r) - 1) for m in range(4))


def sea_coverage(p: dict, bbox: BBox, n: int = 24) -> float:
    """Share of the area's sea (sampled on an n×n grid) that lies inside this pass's swath."""
    rings = [r for f in p["slices"] for r in _rings(f.get("geometry"))]
    if not rings:
        return 1.0
    use_land = landmask.covers((bbox.lat_min + bbox.lat_max) / 2, (bbox.lon_min + bbox.lon_max) / 2)
    sea = inside = 0
    for i in range(n):
        for j in range(n):
            lon = bbox.lon_min + (i + 0.5) * (bbox.lon_max - bbox.lon_min) / n
            lat = bbox.lat_min + (j + 0.5) * (bbox.lat_max - bbox.lat_min) / n
            if use_land and landmask.is_land(lat, lon):
                continue
            sea += 1
            inside += any(_in_ring(lon, lat, r) for r in rings)
    return inside / sea if sea else 0.0


def make_tiles(bbox: BBox, res_m: float) -> list[BBox]:
    lat_c = (bbox.lat_min + bbox.lat_max) / 2
    w_m = (bbox.lon_max - bbox.lon_min) * 111_320 * math.cos(math.radians(lat_c))
    h_m = (bbox.lat_max - bbox.lat_min) * 110_574
    side = MAX_PX * res_m
    nx, ny = max(1, math.ceil(w_m / side)), max(1, math.ceil(h_m / side))
    dx, dy = (bbox.lon_max - bbox.lon_min) / nx, (bbox.lat_max - bbox.lat_min) / ny
    return [BBox(bbox.lon_min + i * dx, bbox.lat_min + j * dy, bbox.lon_min + (i + 1) * dx, bbox.lat_min + (j + 1) * dy)
            for j in range(ny - 1, -1, -1) for i in range(nx)]


def mostly_land(t: BBox) -> bool:
    if not landmask.covers((t.lat_min + t.lat_max) / 2, (t.lon_min + t.lon_max) / 2):
        return False
    tf = AffineTransform.from_bbox(t, (60, 60))
    return landmask.rasterize(tf, (60, 60)).mean() > 0.97


def print_passes(passes: list[dict], bbox: BBox):
    for i, p in enumerate(passes[:15]):
        cov = sea_coverage(p, bbox)
        p["coverage"] = cov
        print(f"[{i}] {p['start']:%Y-%m-%d %H:%M} UTC   covers {cov * 100:3.0f}% of the area's sea")


def _where(p: dict) -> str:
    pts = [v for f in p["slices"] for r in _rings(f.get("geometry")) for v in r]
    if not pts:
        return ""
    lon = (min(v[0] for v in pts) + max(v[0] for v in pts)) / 2
    lat = (min(v[1] for v in pts) + max(v[1] for v in pts)) / 2
    near = min(AREAS.items(), key=lambda kv: (kv[0] == "blacksea") * 1e9 +
               ((kv[1][0] + kv[1][2]) / 2 - lon) ** 2 + ((kv[1][1] + kv[1][3]) / 2 - lat) ** 2)[0]
    return f"swath centre {lat:.1f}N {lon:.1f}E, closest preset: {near}"


def print_next(passes: list[dict]):
    now = datetime.now(timezone.utc)
    where = {}
    for p in passes:
        for d in (12, 24):
            where.setdefault(p["start"] + timedelta(days=d), _where(p))
    expected = sorted(where)
    shown, last = 0, None
    print("Expected passes over this area (Sentinel-1 repeats each orbit every 12 days; ESA may change the plan):")
    for t in expected:
        if t < now - timedelta(minutes=30) or (last and t - last < timedelta(minutes=20)):
            continue
        last = t
        local = t.astimezone()
        print(f"  {t:%a %Y-%m-%d %H:%M} UTC   (your time {local:%H:%M})   in {(t - now).total_seconds() / 3600:5.1f} h   {where[t]}")
        shown += 1
        if shown >= 10:
            break
    if not shown:
        print("  none found — try --days 24")
    print("Record AIS from ~1 h before until ~30 min after a pass. The image appears in the catalog ~3–6 h later.")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--bbox", nargs=4, type=float, metavar=("LON_MIN", "LAT_MIN", "LON_MAX", "LAT_MAX"))
    ap.add_argument("--area", choices=sorted(AREAS), help="preset area instead of --bbox")
    ap.add_argument("--days", type=int, default=12, help="search window, days back (default 12)")
    ap.add_argument("--ais", help="AIS CSV covering the image time (optional)")
    ap.add_argument("--res", type=float, default=20.0, help="target pixel size, m (default 20)")
    ap.add_argument("--index", type=int, default=None, help="which pass from the list (default: latest with good coverage)")
    ap.add_argument("--list", action="store_true", help="only list available passes")
    ap.add_argument("--next", action="store_true", help="show expected next passes over the area")
    ap.add_argument("--max-tiles", type=int, default=30, help="refuse larger jobs unless raised (default 30)")
    ap.add_argument("--reprocess", action="store_true", help="re-run detection on all downloaded images, no download")
    a = ap.parse_args()
    if a.reprocess:
        for meta_path in sorted((ROOT / "data" / "real").glob("*.json")):
            process_saved(meta_path, a.ais)
        return
    if a.area:
        a.bbox = AREAS[a.area]
    if not a.bbox:
        ap.error("--bbox or --area is required")
    bbox = BBox(*a.bbox)

    token = get_token()
    passes = group_passes(search(token, bbox, max(a.days, 24) if a.next else a.days))
    if a.next:
        print_next(passes)
        return
    if not passes:
        sys.exit("No Sentinel-1 images over this area in the search window. Try a larger --days.")
    print_passes(passes, bbox)
    if a.list:
        return
    if a.index is None:
        good = [i for i, q in enumerate(passes[:15]) if q.get("coverage", 1) >= 0.5]
        a.index = good[0] if good else 0
        print(f"Using [{a.index}] — the latest pass covering at least half of the area (choose another with --index).")
    if not 0 <= a.index < len(passes):
        sys.exit(f"No pass [{a.index}] — choose a number from the list above (0–{len(passes) - 1}).")
    p = passes[a.index]

    tiles = make_tiles(bbox, a.res)
    todo = [t for t in tiles if tile_covered(p, t) and not mostly_land(t)]
    print(f"Pass {p['start']:%Y-%m-%d %H:%M} UTC: {len(tiles)} tile(s) in the area, {len(todo)} over sea inside the swath.")
    if not todo:
        sys.exit("Nothing to download: the area is outside this pass or all land. Try --index 1.")
    if len(todo) > a.max_tiles:
        sys.exit(f"{len(todo)} tiles is a lot for the free quota. Narrow the area or pass --max-tiles {len(todo)}.")

    pass_key = f"S1-{p['start']:%Y%m%dT%H%M%S}"
    t0, t1 = p["start"] - timedelta(minutes=1), p["end"] + timedelta(minutes=1)
    raw_dir = ROOT / "data" / "real"
    raw_dir.mkdir(parents=True, exist_ok=True)
    tracks = load_csv(a.ais) if a.ais else None
    done = 0
    for k, t in enumerate(todo, 1):
        print(f"Tile {k}/{len(todo)}  {t.lon_min:.2f},{t.lat_min:.2f} – {t.lon_max:.2f},{t.lat_max:.2f}")
        v = fetch_image(token, t, t0, t1, a.res)
        if (v <= 0).mean() > 0.97:
            print("  empty (outside the swath) — skipped")
            continue
        cx, cy = (t.lon_min + t.lon_max) / 2, (t.lat_min + t.lat_max) / 2
        feat = slice_for(p, cx, cy) or p["slices"][len(p["slices"]) // 2]
        scene_id = f"{pass_key}-{t.lon_min:.2f}_{t.lat_min:.2f}"
        np.save(raw_dir / f"{scene_id}.npy", v.astype(np.uint16))
        meta_path = raw_dir / f"{scene_id}.json"
        meta_path.write_text(json.dumps({
            "id": scene_id, "pass_id": pass_key, "tile": k, "n_tiles": len(todo), "bbox": t.as_list(),
            "acquired_at": feat["properties"]["datetime"], "product_id": feat["id"],
        }, indent=2), encoding="utf-8")
        process_saved(meta_path, a.ais, tracks, quiet=True)
        done += 1
    print(f"Done: {done} tile(s). Refresh the web page — the pass is listed as one image.")


def process_saved(meta_path: Path, ais_path: str | None = None, tracks: dict | None = None, quiet: bool = False):
    """Process a previously downloaded image (data/real/<id>.npy + .json)."""
    m = json.loads(Path(meta_path).read_text(encoding="utf-8"))
    bbox, when = BBox(*m["bbox"]), parse_time(m["acquired_at"])
    img, nodata = to_intensity(np.load(Path(meta_path).with_suffix(".npy")).astype(np.float64))
    tf = AffineTransform.from_bbox(bbox, img.shape)
    land = nodata.copy()
    is_water = None
    if landmask.covers((bbox.lat_min + bbox.lat_max) / 2, (bbox.lon_min + bbox.lon_max) / 2):
        coast = landmask.rasterize(tf, img.shape)
        coast = landmask.refine_with_sar(img, coast, tf.pixel_size_m())
        from scipy import ndimage
        land |= ndimage.binary_dilation(coast, iterations=max(1, int(60 / tf.pixel_size_m())))
        is_water = landmask.is_water
    else:
        print("Note: outside the built-in coastlines (Black Sea, Danish straits) — no land mask (expect detections on the coast).")

    if tracks is None:
        tracks = load_csv(ais_path) if ais_path else {}
    scene_id = m["id"]
    name = f"Sentinel-1 · {when:%Y-%m-%d %H:%M} UTC"
    if m.get("n_tiles", 1) > 1:
        name += f" · {m['tile']}/{m['n_tiles']}"
    meta = SceneMeta(id=scene_id, acquired_at=when, name=name,
                     product_id=m["product_id"], source="Copernicus Sentinel-1 GRD (CDSE Sentinel Hub, σ0, orthorectified)")
    con = db.connect(ROOT / "data" / "darkship.db")
    row = process_scene(img, tf, meta, tracks, con, ROOT / "data", land_mask=land, is_water=is_water)
    print(f"  {row['id']}: {row['n_detections']} ships, {row['n_dark']} dark, {row['n_spoof']} AIS spoofing suspects"
          + ("" if tracks else " (no AIS loaded)"))
    if not quiet:
        print("Refresh the web page to see it.")


if __name__ == "__main__":
    main()
