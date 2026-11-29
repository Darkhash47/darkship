"""Land mask from the Natural Earth 1:10m coastline (public domain), via world-atlas.

Used to ignore land in ship detection and to check that an AIS position is at sea.
Built-in regions: the Black Sea and the Danish straits (Skagerrak, Kattegat, Øresund, Belts).
"""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

GEO = Path(__file__).parent / "geodata"
REGIONS = [  # file, coverage (lon_min, lat_min, lon_max, lat_max)
    (GEO / "land_blacksea.geojson", (26.0, 40.0, 42.5, 48.0)),
    (GEO / "land_denmark.geojson", (7.0, 53.8, 16.0, 59.5)),
]


@lru_cache(maxsize=None)
def _region_polygons(path: Path) -> list[list[np.ndarray]]:
    gj = json.loads(path.read_text(encoding="utf-8"))
    out = []
    for f in gj["features"]:
        for poly in f["geometry"]["coordinates"]:
            out.append([np.asarray(r, dtype=np.float64) for r in poly])
    return out


def _inside(cov, lat: float, lon: float) -> bool:
    return cov[0] <= lon <= cov[2] and cov[1] <= lat <= cov[3]


def _polygons(lat: float | None = None, lon: float | None = None) -> list[list[np.ndarray]]:
    out = []
    for path, cov in REGIONS:
        if lat is None or _inside(cov, lat, lon):
            out += _region_polygons(path)
    return out


def covers(lat: float, lon: float) -> bool:
    return any(_inside(cov, lat, lon) for _, cov in REGIONS)


def _in_ring(lon: float, lat: float, ring: np.ndarray) -> bool:
    x, y = ring[:, 0], ring[:, 1]
    x2, y2 = np.roll(x, -1), np.roll(y, -1)
    cross = (y > lat) != (y2 > lat)
    with np.errstate(divide="ignore", invalid="ignore"):
        xi = x + (lat - y) * (x2 - x) / (y2 - y)
    return bool(np.count_nonzero(cross & (lon < xi)) % 2)


def is_land(lat: float, lon: float) -> bool:
    for poly in _polygons(lat, lon):
        if _in_ring(lon, lat, poly[0]) and not any(_in_ring(lon, lat, h) for h in poly[1:]):
            return True
    return False


def is_water(lat: float, lon: float) -> bool:
    return not is_land(lat, lon)


def rasterize(transform, shape: tuple[int, int], buffer_px: int = 0) -> np.ndarray:
    """Boolean land mask on the scene grid (True = land)."""
    rows, cols = shape
    img = Image.new("1", (cols, rows), 0)
    draw = ImageDraw.Draw(img)

    def px(ring):
        out = []
        for lon, lat in ring:
            r, c = transform.to_pixel(lat, lon)
            out.append((c + 0.5, r + 0.5))
        return out

    clat, clon = transform.to_latlon(rows / 2, cols / 2) if hasattr(transform, "to_latlon") else (None, None)
    for poly in _polygons(clat, clon):
        draw.polygon(px(poly[0]), fill=1)
        for hole in poly[1:]:
            draw.polygon(px(hole), fill=0)
    mask = np.array(img, dtype=bool)
    if buffer_px:
        from scipy import ndimage
        mask = ndimage.binary_dilation(mask, iterations=buffer_px)
    return mask


def refine_with_sar(img: np.ndarray, base_land: np.ndarray, pixel_m: float,
                    zone_m: float = 2500.0, window_m: float = 300.0, bright_db: float = 5.0) -> np.ndarray:
    """Correct a coarse coastline using the radar image itself.

    Land is bright and textured on radar, water is dark. Near the known coast (within zone_m),
    pixels whose local mean backscatter is bright_db above the open-sea level are treated as land,
    as long as they connect to the known land. Ships are too small to lift a window_m average
    by that much, so they stay at sea.
    """
    from scipy import ndimage

    win = max(3, int(window_m / pixel_m) | 1)
    db = 10 * np.log10(np.maximum(img.astype(np.float64), 1e-8))
    local = ndimage.uniform_filter(db, size=win, mode="nearest")
    zone = (ndimage.distance_transform_edt(~base_land) * pixel_m <= zone_m) & ~base_land
    open_sea = ~base_land & ~zone
    ref = float(np.median(db[open_sea])) if open_sea.sum() > 1000 else float(np.median(db[~base_land]))
    bright = zone & (local > ref + bright_db)
    candidate = base_land | bright
    labels, _ = ndimage.label(candidate)
    keep = np.unique(labels[base_land])
    keep = keep[keep > 0]
    return np.isin(labels, keep)
