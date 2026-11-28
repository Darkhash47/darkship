"""Ship detection on Sentinel-1 radar images (CA-CFAR).

A ship reflects radar far more strongly than the sea surface, so it shows up as a bright
point on a dark background. CA-CFAR compares each pixel with the mean background in a ring
around it. The threshold gives a fixed false-alarm probability per pixel (pfa), assuming sea
clutter follows a gamma distribution with ENL looks (about 4.4 for IW GRDH).
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
from scipy import ndimage
from scipy.stats import gamma


@dataclass
class CFARParams:
    guard: int = 4           # guard half-width (pixels)
    background: int = 16     # background half-width (pixels)
    pfa: float = 1e-9        # false-alarm probability per pixel
    enl: float = 4.4         # equivalent number of looks (IW GRDH ≈ 4.4)
    min_pixels: int = 4      # minimum object size (pixels)
    min_length_m: float = 25.0  # shorter objects are dropped (boats, noise)
    max_length_m: float = 360.0  # longer is unlikely to be a ship (Black Sea traffic)
    clutter_ring_m: float = 400.0   # sea ring around a detection used for the clutter test
    max_edge_ratio: float = 1.8     # ring brightness p80/p20 above this = coastline, pier or data edge
    max_bright_ratio: float = 20.0  # ring median this many times above open sea = unmasked land

    def threshold(self) -> float:
        """How many times brighter than the background mean a pixel must be."""
        return float(gamma.isf(self.pfa, self.enl, scale=1.0 / self.enl))

    def as_dict(self) -> dict:
        return dict(self.__dict__)


@dataclass
class Detection:
    row: float
    col: float
    lat: float
    lon: float
    length_m: float
    width_m: float
    heading_deg: float
    peak: float
    n_pixels: int
    extra: dict = field(default_factory=dict)


def _box_sum(img: np.ndarray, half: int) -> np.ndarray:
    """Sum over a (2*half+1)^2 square around each pixel."""
    size = 2 * half + 1
    return ndimage.uniform_filter(img, size=size, mode="reflect") * size * size


def cfar_mask(img: np.ndarray, p: CFARParams, land_mask: np.ndarray | None = None) -> np.ndarray:
    """Boolean mask of pixels brighter than the surrounding sea."""
    img = img.astype(np.float64)
    if land_mask is not None:
        # Replace land with the sea median so it does not inflate the background near the coast.
        sea_med = float(np.median(img[~land_mask])) if (~land_mask).any() else 0.0
        img = np.where(land_mask, sea_med, img)

    n_ring = (2 * p.background + 1) ** 2 - (2 * p.guard + 1) ** 2
    mean = (_box_sum(img, p.background) - _box_sum(img, p.guard)) / n_ring
    mask = img > mean * p.threshold()
    if land_mask is not None:
        mask &= ~land_mask
    return mask


def is_clutter(smooth: np.ndarray, r0: float, c0: float, length_px: float, px: float, sea_ref: float,
               p: CFARParams) -> bool:
    """A ship sits in open water: the ring of sea around it is even and dark. A bright object on a
    coastline, pier or image edge has a ring that is half bright, half dark; one on unmasked land has a
    ring far brighter than the open sea."""
    r_in = max(4.0, length_px / 2 + 3)
    r_out = r_in + p.clutter_ring_m / px
    R = int(r_out) + 1
    a0, b0 = max(0, int(round(r0)) - R), max(0, int(round(c0)) - R)
    sl = smooth[a0:int(round(r0)) + R + 1, b0:int(round(c0)) + R + 1]
    yy, xx = np.mgrid[a0 - r0:a0 - r0 + sl.shape[0], b0 - c0:b0 - c0 + sl.shape[1]]
    rr = np.hypot(yy, xx)
    ring = sl[(rr >= r_in) & (rr <= r_out)]
    if ring.size < 20:
        return True
    p20, p50, p80 = np.percentile(ring, [20, 50, 80])
    return p80 / max(p20, 1e-12) > p.max_edge_ratio or p50 / sea_ref > p.max_bright_ratio


def detect_ships(img: np.ndarray, transform, p: CFARParams | None = None,
                 land_mask: np.ndarray | None = None) -> list[Detection]:
    """Find ships on the image: position, length and hull axis."""
    p = p or CFARParams()
    mask = cfar_mask(img, p, land_mask)
    # Merge nearby pixels of the same ship.
    mask = ndimage.binary_closing(mask, structure=np.ones((3, 3)))
    labels, n = ndimage.label(mask)
    if n == 0:
        return []

    px = transform.pixel_size_m()
    smooth = ndimage.uniform_filter(img.astype(np.float32), 7)
    sea = smooth[~land_mask] if land_mask is not None and (~land_mask).any() else smooth.ravel()
    sea_ref = float(np.median(sea)) or 1e-12
    out: list[Detection] = []
    for idx, sl in enumerate(ndimage.find_objects(labels), start=1):
        if sl is None:
            continue
        sub = labels[sl] == idx
        npx = int(sub.sum())
        if npx < p.min_pixels:
            continue
        rr, cc = np.nonzero(sub)
        rr = rr + sl[0].start
        cc = cc + sl[1].start
        w = img[rr, cc].astype(np.float64)
        r0 = float(np.average(rr, weights=w))
        c0 = float(np.average(cc, weights=w))

        # Length and width from intensity-weighted principal axes (thresholding alone inflates size).
        if npx >= 3:
            cov = np.cov(np.vstack([rr - r0, cc - c0]), aweights=w)
            evals, evecs = np.linalg.eigh(cov)
            major = evecs[:, 1]
            length = max(4.0 * np.sqrt(max(evals[1], 0.0)), 1.0) * px
            width = max(4.0 * np.sqrt(max(evals[0], 0.0)), 1.0) * px
            # Axis bearing: 0° = north, clockwise. Rows grow southwards.
            heading = (np.degrees(np.arctan2(major[1], -major[0])) + 360.0) % 180.0
        else:
            length = width = px
            heading = 0.0

        if length < p.min_length_m or length > p.max_length_m:
            continue
        if is_clutter(smooth, r0, c0, length / px, px, sea_ref, p):
            continue
        lat, lon = transform.to_latlon(r0, c0)
        out.append(Detection(row=r0, col=c0, lat=lat, lon=lon, length_m=float(length),
                             width_m=float(width), heading_deg=float(heading),
                             peak=float(w.max()), n_pixels=npx))
    return out


def chip(img: np.ndarray, row: float, col: float, half: int = 40) -> np.ndarray:
    """Image chip around a detection, 0–255 (dB stretched by percentiles)."""
    r, c = int(round(row)), int(round(col))
    r0, r1 = max(0, r - half), min(img.shape[0], r + half)
    c0, c1 = max(0, c - half), min(img.shape[1], c + half)
    sub = img[r0:r1, c0:c1].astype(np.float64)
    db = 10 * np.log10(np.maximum(sub, 1e-6))
    lo, hi = np.percentile(db, [2, 99.8])
    return (np.clip((db - lo) / max(hi - lo, 1e-6), 0, 1) * 255).astype(np.uint8)
