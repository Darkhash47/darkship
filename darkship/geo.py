"""Geometry: great-circle distances and image pixel georeferencing."""
from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

EARTH_R_M = 6_371_000.0
KNOT_MS = 0.514444  # 1 knot in m/s


def haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Great-circle distance in metres."""
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = p2 - p1
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * EARTH_R_M * math.asin(math.sqrt(min(1.0, a)))


def offset_latlon(lat: float, lon: float, north_m: float, east_m: float) -> tuple[float, float]:
    """Move a point by metres north and east (small distances)."""
    dlat = north_m / EARTH_R_M
    dlon = east_m / (EARTH_R_M * math.cos(math.radians(lat)))
    return lat + math.degrees(dlat), lon + math.degrees(dlon)


@dataclass
class BBox:
    lon_min: float
    lat_min: float
    lon_max: float
    lat_max: float

    def contains(self, lat: float, lon: float) -> bool:
        return self.lat_min <= lat <= self.lat_max and self.lon_min <= lon <= self.lon_max

    def as_list(self) -> list[float]:
        return [self.lon_min, self.lat_min, self.lon_max, self.lat_max]


class AffineTransform:
    """North-up georeferencing: pixel (row, col) → (lat, lon).

    For geocoded images (GeoTIFF in EPSG:4326) and demo data.
    """

    def __init__(self, lon0: float, lat0: float, dlon: float, dlat: float, shape: tuple[int, int]):
        self.lon0, self.lat0, self.dlon, self.dlat = lon0, lat0, dlon, dlat
        self.shape = shape

    @classmethod
    def from_bbox(cls, bbox: BBox, shape: tuple[int, int]) -> "AffineTransform":
        rows, cols = shape
        return cls(bbox.lon_min, bbox.lat_max, (bbox.lon_max - bbox.lon_min) / cols,
                   (bbox.lat_max - bbox.lat_min) / rows, shape)

    def to_latlon(self, row: float, col: float) -> tuple[float, float]:
        return self.lat0 - (row + 0.5) * self.dlat, self.lon0 + (col + 0.5) * self.dlon

    def to_pixel(self, lat: float, lon: float) -> tuple[float, float]:
        return (self.lat0 - lat) / self.dlat - 0.5, (lon - self.lon0) / self.dlon - 0.5

    def pixel_size_m(self) -> float:
        lat_c = self.lat0 - self.shape[0] * self.dlat / 2
        dy = self.dlat * math.pi / 180 * EARTH_R_M
        dx = self.dlon * math.pi / 180 * EARTH_R_M * math.cos(math.radians(lat_c))
        return float((dx + dy) / 2)

    def bbox(self) -> BBox:
        rows, cols = self.shape
        return BBox(self.lon0, self.lat0 - rows * self.dlat, self.lon0 + cols * self.dlon, self.lat0)


class GCPTransform:
    """Georeferencing by ground control points (GCP), for Sentinel-1 GRD in radar geometry.

    Coordinates are interpolated linearly between GCPs.
    """

    def __init__(self, rows: np.ndarray, cols: np.ndarray, lats: np.ndarray, lons: np.ndarray,
                 shape: tuple[int, int], pixel_size_m: float):
        from scipy.interpolate import LinearNDInterpolator, NearestNDInterpolator

        pts = np.column_stack([rows, cols])
        self._lat = LinearNDInterpolator(pts, lats)
        self._lon = LinearNDInterpolator(pts, lons)
        self._lat_nn = NearestNDInterpolator(pts, lats)
        self._lon_nn = NearestNDInterpolator(pts, lons)
        inv = np.column_stack([lats, lons])
        self._row = LinearNDInterpolator(inv, rows)
        self._col = LinearNDInterpolator(inv, cols)
        self.shape = shape
        self._px = pixel_size_m
        self._lats, self._lons = lats, lons

    def to_latlon(self, row: float, col: float) -> tuple[float, float]:
        lat = float(self._lat(row, col))
        lon = float(self._lon(row, col))
        if math.isnan(lat) or math.isnan(lon):
            lat, lon = float(self._lat_nn(row, col)), float(self._lon_nn(row, col))
        return lat, lon

    def to_pixel(self, lat: float, lon: float) -> tuple[float, float]:
        return float(self._row(lat, lon)), float(self._col(lat, lon))

    def pixel_size_m(self) -> float:
        return self._px

    def bbox(self) -> BBox:
        return BBox(float(self._lons.min()), float(self._lats.min()),
                    float(self._lons.max()), float(self._lats.max()))
