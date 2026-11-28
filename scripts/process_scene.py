"""Process an image and store the results.

Inputs:
  1) Demo or any numpy array:
     python scripts/process_scene.py npy --scene data/demo/scene.npy --meta data/demo/meta.json --ais data/demo/ais.csv
  2) A Sentinel-1 GRD product (.zip or .SAFE folder), cropped to an area:
     python scripts/process_scene.py safe --safe S1A_IW_GRDH_....zip --ais ais.csv --bbox 32.9 44.3 33.9 44.9
     Requires: pip install rasterio  (optionally global-land-mask outside the Black Sea)
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from darkship import db, landmask  # noqa: E402
from darkship.ais import load_csv, parse_time  # noqa: E402
from darkship.geo import AffineTransform, BBox, GCPTransform  # noqa: E402
from darkship.pipeline import SceneMeta, process_scene  # noqa: E402

DB_PATH = ROOT / "data" / "darkship.db"
DATA_DIR = ROOT / "data"


def _summary(row: dict) -> None:
    print(f"Scene {row['id']}: {row['n_detections']} ships, "
          f"{row['n_dark']} dark, {row['n_spoof']} AIS spoofing suspects")


def run_npy(scene_path, meta_path, ais_path, land_path=None):
    img = np.load(scene_path)
    meta = json.loads(Path(meta_path).read_text(encoding="utf-8"))
    tf = AffineTransform.from_bbox(BBox(*meta["bbox"]), img.shape)
    land = np.load(land_path) if land_path else None
    tracks = load_csv(ais_path)
    con = db.connect(DB_PATH)
    row = process_scene(img, tf, SceneMeta(id=meta["id"], name=meta.get("name", ""),
                                           acquired_at=parse_time(meta["acquired_at"]),
                                           product_id=meta.get("product_id", ""),
                                           source=meta.get("source", "")),
                        tracks, con, DATA_DIR, land_mask=land,
                        is_water=landmask.is_water if landmask.covers(*tf.to_latlon(*(x / 2 for x in img.shape))) else None)
    _summary(row)
    return row


def _land_checker():
    try:
        from global_land_mask import globe  # pip install global-land-mask
        return globe
    except ImportError:
        print("Note: global-land-mask is not installed; using the built-in Black Sea coastline only. "
              "For other seas: pip install global-land-mask")
        return None


def run_safe(safe_path, ais_path, bbox: BBox, pol="vv", downsample=1):
    """Read the VV (or VH) measurement from a GRD product, crop to bbox and process."""
    import rasterio
    from rasterio.windows import Window

    safe_path = Path(safe_path)
    if safe_path.suffix == ".zip":
        import zipfile
        with zipfile.ZipFile(safe_path) as z:
            names = [n for n in z.namelist() if re.search(rf"measurement/.*-{pol}-.*\.tiff$", n)]
        if not names:
            raise SystemExit(f"No {pol} measurement in the archive")
        tiff = f"zip://{safe_path}!{names[0]}"
    else:
        found = list(safe_path.glob(f"measurement/*-{pol}-*.tiff"))
        if not found:
            raise SystemExit(f"measurement/*-{pol}-*.tiff not found in {safe_path}")
        tiff = str(found[0])

    m = re.search(r"_(\d{8}T\d{6})_", safe_path.name)
    acquired = datetime.strptime(m.group(1), "%Y%m%dT%H%M%S").replace(tzinfo=timezone.utc)
    product_id = safe_path.name.replace(".zip", "").replace(".SAFE", "")

    with rasterio.open(tiff) as src:
        gcps, _ = src.gcps
        g_rows = np.array([g.row for g in gcps]); g_cols = np.array([g.col for g in gcps])
        g_lat = np.array([g.y for g in gcps]); g_lon = np.array([g.x for g in gcps])
        full = GCPTransform(g_rows, g_cols, g_lat, g_lon, (src.height, src.width), 10.0)
        # Image window covering the bbox.
        corners = [full.to_pixel(la, lo) for la in (bbox.lat_min, bbox.lat_max) for lo in (bbox.lon_min, bbox.lon_max)]
        corners = [c for c in corners if not any(np.isnan(c))]
        if not corners:
            raise SystemExit("The bbox is outside the image")
        r0 = max(0, int(min(c[0] for c in corners))); r1 = min(src.height, int(max(c[0] for c in corners)) + 1)
        c0 = max(0, int(min(c[1] for c in corners))); c1 = min(src.width, int(max(c[1] for c in corners)) + 1)
        dn = src.read(1, window=Window(c0, r0, c1 - c0, r1 - r0)).astype(np.float32)

    img = dn * dn  # intensity (uncalibrated; relative values are enough for CFAR)
    if downsample > 1:
        h, w = (img.shape[0] // downsample) * downsample, (img.shape[1] // downsample) * downsample
        img = img[:h, :w].reshape(h // downsample, downsample, w // downsample, downsample).mean(axis=(1, 3))
    px = 10.0 * downsample
    tf = GCPTransform((g_rows - r0) / downsample, (g_cols - c0) / downsample, g_lat, g_lon, img.shape, px)

    globe = _land_checker()
    land = None
    is_water = None
    if globe is not None:
        rr, cc = np.mgrid[0:img.shape[0]:8, 0:img.shape[1]:8]
        lat = np.vectorize(lambda r, c: tf.to_latlon(r, c)[0])(rr, cc)
        lon = np.vectorize(lambda r, c: tf.to_latlon(r, c)[1])(rr, cc)
        coarse = globe.is_land(lat, lon)
        land = np.kron(coarse, np.ones((8, 8), dtype=bool))[: img.shape[0], : img.shape[1]]
        from scipy import ndimage
        land = ndimage.binary_dilation(land, iterations=6)   # coastal buffer
        is_water = lambda la, lo: not bool(globe.is_land(la, lo))  # noqa: E731
    elif landmask.covers(*tf.to_latlon(img.shape[0] / 2, img.shape[1] / 2)):
        land = landmask.rasterize(tf, img.shape, buffer_px=6)
        is_water = landmask.is_water

    tracks = load_csv(ais_path)
    con = db.connect(DB_PATH)
    meta = SceneMeta(id=product_id[:64], name=f"Sentinel-1 {acquired:%Y-%m-%d %H:%M} UTC",
                     acquired_at=acquired, product_id=product_id, source="Copernicus Sentinel-1 GRD")
    row = process_scene(img, tf, meta, tracks, con, DATA_DIR, land_mask=land, is_water=is_water)
    _summary(row)
    return row


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("npy")
    a.add_argument("--scene", required=True); a.add_argument("--meta", required=True)
    a.add_argument("--ais", required=True); a.add_argument("--land")
    b = sub.add_parser("safe")
    b.add_argument("--safe", required=True); b.add_argument("--ais", required=True)
    b.add_argument("--bbox", nargs=4, type=float, required=True, metavar=("LON_MIN", "LAT_MIN", "LON_MAX", "LAT_MAX"))
    b.add_argument("--pol", default="vv"); b.add_argument("--downsample", type=int, default=1)
    args = ap.parse_args()
    if args.cmd == "npy":
        run_npy(args.scene, args.meta, args.ais, args.land)
    else:
        run_safe(args.safe, args.ais, BBox(*args.bbox), args.pol, args.downsample)


if __name__ == "__main__":
    main()
