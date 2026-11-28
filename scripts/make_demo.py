"""Generates demo data: a synthetic radar image of the Sevastopol approaches and AIS tracks.

The coastline is real (Natural Earth 1:10m). All vessels are fictional (MMSI 999000xxx,
names DEMO-...) so that no real ship is accused. Scenarios:
- normal ships with AIS;
- a dark ship alongside a tanker at sea (possible ship-to-ship transfer);
- a dark ship in Sevastopol harbour whose AIS reports a fake position at sea (spoofing);
- a dark ship with only weak candidates.

Run:  python scripts/make_demo.py            # create data and process it
      python scripts/make_demo.py --no-process
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from darkship import landmask  # noqa: E402
from darkship.geo import KNOT_MS, AffineTransform, BBox, offset_latlon  # noqa: E402

BBOX = BBox(33.05, 44.40, 33.70, 44.80)
PIXEL_DEG_LAT = 20 / 111_195          # ≈20 m
SCENE_TIME = datetime(2026, 11, 27, 3, 52, 0, tzinfo=timezone.utc)
OUT = ROOT / "data" / "demo"


def make_scene(rng: np.random.Generator):
    rows = int((BBOX.lat_max - BBOX.lat_min) / PIXEL_DEG_LAT)
    dlon = PIXEL_DEG_LAT / math.cos(math.radians(44.6))
    cols = int((BBOX.lon_max - BBOX.lon_min) / dlon)
    tf = AffineTransform.from_bbox(BBOX, (rows, cols))
    land = landmask.rasterize(tf, (rows, cols))

    # Sea: GRD-like speckle (gamma, ENL≈4.4) with smooth wind texture.
    from scipy import ndimage
    enl = 4.4
    texture = ndimage.gaussian_filter(rng.normal(0, 1, (rows, cols)), 60)
    texture = 1.0 + 0.6 * texture / (np.abs(texture).max() + 1e-9)
    img = rng.gamma(enl, 0.01 / enl, (rows, cols)) * texture
    land_tex = ndimage.gaussian_filter(rng.normal(0, 1, (rows, cols)), 4)
    img = np.where(land, rng.gamma(enl, 0.08 / enl, (rows, cols)) * (1 + 0.8 * np.abs(land_tex)), img)
    return img.astype(np.float32), land, tf


def draw_ship(img, tf, lat, lon, length_m, heading_deg, rng, brightness=None):
    px = tf.pixel_size_m()
    r0, c0 = tf.to_pixel(lat, lon)
    half = int(length_m / px) + 4
    r_lo, r_hi = int(r0) - half, int(r0) + half + 1
    c_lo, c_hi = int(c0) - half, int(c0) + half + 1
    rr, cc = np.mgrid[r_lo:r_hi, c_lo:c_hi]
    dy, dx = -(rr - r0) * px, (cc - c0) * px      # north/east in metres
    h = math.radians(heading_deg)
    along = dy * math.cos(h) + dx * math.sin(h)
    across = -dy * math.sin(h) + dx * math.cos(h)
    sig_l, sig_w = length_m / 4.0, max(length_m / 20.0, px * 0.6)
    blob = np.exp(-0.5 * ((along / sig_l) ** 2 + (across / sig_w) ** 2))
    peak = brightness or rng.uniform(1.5, 4.0)
    ok = (rr >= 0) & (rr < img.shape[0]) & (cc >= 0) & (cc < img.shape[1])
    img[rr[ok], cc[ok]] += (peak * blob[ok] * rng.uniform(0.7, 1.3, blob[ok].shape)).astype(np.float32)


def track_points(lat, lon, sog, cog, t_from, t_to, step_min=3, t_ref=SCENE_TIME):
    """Straight-line track points passing through (lat, lon) at t_ref."""
    pts, t = [], t_from
    while t <= t_to:
        dt = (t - t_ref).total_seconds()
        d = sog * KNOT_MS * dt
        la, lo = offset_latlon(lat, lon, d * math.cos(math.radians(cog)), d * math.sin(math.radians(cog)))
        pts.append((t, la, lo, sog, cog))
        t += timedelta(minutes=step_min)
    return pts


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-process", action="store_true")
    ap.add_argument("--seed", type=int, default=7)
    args = ap.parse_args()
    rng = np.random.default_rng(args.seed)
    OUT.mkdir(parents=True, exist_ok=True)

    img, land, tf = make_scene(rng)
    T = SCENE_TIME
    vessels: dict[str, dict] = {}
    rows: list[tuple] = []

    def add_vessel(mmsi, name, length, flag="—"):
        vessels[mmsi] = {"name": name, "length_m": length, "flag": flag}

    def add_points(mmsi, pts):
        for t, la, lo, sog, cog in pts:
            rows.append((mmsi, t, la, lo, sog, cog))

    # 1) Normal ships: visible on the image and transmitting AIS.
    normal = [
        ("999000001", "DEMO-AURORA", 189, 44.72, 33.15, 11, 140),
        ("999000002", "DEMO-BALTICA", 142, 44.62, 33.10, 9, 70),
        ("999000003", "DEMO-CORAL", 120, 44.48, 33.30, 12, 250),
        ("999000004", "DEMO-DELTA", 176, 44.66, 33.38, 8, 200),
        ("999000005", "DEMO-ECHO", 99, 44.44, 33.15, 10, 300),
        ("999000006", "DEMO-TANKER", 240, 44.552, 33.204, 0.3, 45),   # at anchor
        ("999000007", "DEMO-FALCON", 205, 44.76, 33.42, 13, 160),
    ]
    for mmsi, name, L, la, lo, sog, cog in normal:
        add_vessel(mmsi, name, L)
        draw_ship(img, tf, la, lo, L, cog, rng)
        add_points(mmsi, track_points(la, lo, sog, cog, T - timedelta(hours=4), T + timedelta(hours=2)))

    # 2) Dark ship alongside DEMO-TANKER (possible STS transfer). Ground truth: DEMO-NORD STAR.
    d2 = offset_latlon(44.552, 33.204, 180, 220)
    draw_ship(img, tf, d2[0], d2[1], 228, 50, rng)
    add_vessel("999000102", "DEMO-NORD STAR", 228)
    add_points("999000102", track_points(44.20, 31.70, 11, 80, T - timedelta(hours=30), T - timedelta(hours=14),
                                         t_ref=T - timedelta(hours=14)))
    add_points("999000102", track_points(44.95, 34.60, 10, 60, T + timedelta(hours=10), T + timedelta(hours=16),
                                         t_ref=T + timedelta(hours=10)))
    # Decoys: right length but unreachable (DEMO-ATLAS), reachable but wrong length (DEMO-KAPPA).
    add_vessel("999000103", "DEMO-ATLAS", 230)
    add_points("999000103", track_points(43.00, 30.00, 12, 90, T - timedelta(hours=9), T - timedelta(hours=3),
                                         t_ref=T - timedelta(hours=3)))
    add_vessel("999000104", "DEMO-KAPPA", 95)
    add_points("999000104", track_points(44.40, 32.50, 9, 70, T - timedelta(hours=16), T - timedelta(hours=10),
                                         t_ref=T - timedelta(hours=10)))
    # Another plausible candidate.
    add_vessel("999000105", "DEMO-ORION", 190)
    add_points("999000105", track_points(43.80, 31.90, 10, 45, T - timedelta(hours=26), T - timedelta(hours=20),
                                         t_ref=T - timedelta(hours=20)))

    # 3) Dark ship in Sevastopol harbour. Its AIS (DEMO-MERIDIAN) reports a point at sea where the image is empty.
    draw_ship(img, tf, 44.620, 33.560, 182, 95, rng)
    add_vessel("999000101", "DEMO-MERIDIAN", 182)
    add_points("999000101", track_points(44.47, 33.12, 6, 200, T - timedelta(hours=6), T + timedelta(hours=3)))

    # 4) Dark ship with only weak candidates.
    draw_ship(img, tf, 44.70, 33.28, 128, 120, rng)

    np.save(OUT / "scene.npy", img)
    np.save(OUT / "land.npy", land)
    meta = {"id": "DEMO-S1-20261127", "name": "Demo · Sevastopol approaches (synthetic)",
            "acquired_at": T.strftime("%Y-%m-%dT%H:%M:%SZ"), "product_id": "DEMO-SYNTHETIC-NOT-A-REAL-PRODUCT",
            "source": "Synthetic demo data (not a real image)", "bbox": BBOX.as_list()}
    (OUT / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")

    rows.sort(key=lambda r: (r[0], r[1]))
    with open(OUT / "ais.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["mmsi", "timestamp", "lat", "lon", "sog", "cog", "name", "length_m", "imo", "flag"])
        for mmsi, t, la, lo, sog, cog in rows:
            v = vessels[mmsi]
            w.writerow([mmsi, t.strftime("%Y-%m-%dT%H:%M:%SZ"), f"{la:.6f}", f"{lo:.6f}", sog, cog,
                        v["name"], v["length_m"], "", v["flag"]])
    print(f"Demo data: {OUT} (image {img.shape[0]}×{img.shape[1]}, {len(rows)} AIS points)")

    if not args.no_process:
        from scripts.process_scene import run_npy
        run_npy(OUT / "scene.npy", OUT / "meta.json", OUT / "ais.csv", land_path=OUT / "land.npy")


if __name__ == "__main__":
    main()
