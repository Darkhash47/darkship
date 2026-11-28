"""Full chain: image → ships → AIS matching → candidates → evidence cards → database."""
from __future__ import annotations

import io
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
from scipy import ndimage
from PIL import Image

from . import __version__, db
from .ais import Track
from .detector import CFARParams, chip, detect_ships
from .evidence import build_card
from .geo import haversine_m
from .identify import IdentifyParams, candidates_for
from .matching import MatchParams, match
from .ports import occupied_port_at

STS_RADIUS_M = 500.0  # ships closer than this may be doing a ship-to-ship transfer


@dataclass
class SceneMeta:
    id: str
    acquired_at: datetime
    name: str = ""
    product_id: str = ""
    source: str = "Copernicus Sentinel-1"


@dataclass
class PipelineParams:
    cfar: CFARParams = field(default_factory=CFARParams)
    match: MatchParams = field(default_factory=MatchParams)
    identify: IdentifyParams = field(default_factory=IdentifyParams)

    def as_dict(self) -> dict:
        return {"cfar": self.cfar.as_dict(), "match": self.match.as_dict(),
                "identify": self.identify.as_dict(), "sts_radius_m": STS_RADIUS_M}


def _png(arr: np.ndarray) -> bytes:
    buf = io.BytesIO()
    Image.fromarray(arr).save(buf, format="PNG", optimize=True)
    return buf.getvalue()


def _preview(img: np.ndarray, land_mask: np.ndarray | None = None, max_px: int = 1600) -> np.ndarray:
    """Preview where open sea is black and ships glow, the same scale on every image.

    Sea brightness drifts across the radar swath (incidence angle, wind), so each pixel is divided by
    the local sea level around it (~2 km window). The result is shown from +2 dB (black) to +14 dB
    (white): calm or rough, near or far range, the sea stays black and tiles join without seams.
    Land and areas with no data are transparent.
    """
    step = max(1, int(np.ceil(max(img.shape) / max_px)))
    small = img[::step, ::step].astype(np.float64)
    water = np.ones(small.shape, bool) if land_mask is None else ~land_mask[::step, ::step]
    win = max(15, int(round(2000 / (20.0 * step))) | 1)
    w = water.astype(np.float64)
    num = ndimage.uniform_filter(np.where(water, small, 0.0), win)
    den = ndimage.uniform_filter(w, win)
    fallback = float(np.median(small[water])) if water.any() else float(np.median(small))
    local = np.where(den > 0.05, num / np.maximum(den, 1e-9), fallback)
    rel_db = 10 * np.log10(np.maximum(small, 1e-12) / np.maximum(local, 1e-12))
    grey = (np.clip((rel_db - 2.0) / 12.0, 0, 1) ** 0.8 * 255).astype(np.uint8)
    if land_mask is None:
        return grey
    alpha = np.where(water, 255, 0).astype(np.uint8)
    return np.dstack([grey, grey, grey, alpha])


COVERAGE_WINDOW_H = 2


def ais_coverage(tracks: dict[str, Track], footprint, when) -> int:
    """How many vessels reported AIS inside the image footprint within ±COVERAGE_WINDOW_H of the image time."""
    win = COVERAGE_WINDOW_H * 3600
    n = 0
    for tr in tracks.values():
        if any(abs((pt.t - when).total_seconds()) <= win and footprint.contains(pt.lat, pt.lon) for pt in tr.points):
            n += 1
    return n


def process_scene(img: np.ndarray, transform, meta: SceneMeta, tracks: dict[str, Track],
                  con, data_dir: str | Path, params: PipelineParams | None = None,
                  land_mask: np.ndarray | None = None, is_water=None) -> dict:
    params = params or PipelineParams()
    data_dir = Path(data_dir)
    chip_dir = data_dir / "chips" / meta.id
    chip_dir.mkdir(parents=True, exist_ok=True)

    detections = detect_ships(img, transform, params.cfar, land_mask)
    footprint = transform.bbox()
    mres = match(detections, tracks, meta.acquired_at, footprint, params.match, is_water)

    coverage = ais_coverage(tracks, footprint, meta.acquired_at)
    if coverage == 0:
        # No AIS loaded, or no receiver saw this area around the image time: a ship without AIS here
        # proves nothing, so ships are only "detected", never "dark".
        for md in mres.detections:
            md.status = "detected"
        mres.spoof.clear()
        if tracks:
            print(f"  note: no AIS positions inside this image ±{COVERAGE_WINDOW_H} h — AIS coverage is missing here, "
                  "ships are marked as detected, not dark")
    matched = {md.mmsi for md in mres.detections if md.mmsi}
    spoof_mmsi = {s.mmsi for s in mres.spoof}
    acquired = meta.acquired_at.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    db.delete_scene(con, meta.id)
    preview_path = data_dir / "previews" / f"{meta.id}.png"
    preview_path.parent.mkdir(parents=True, exist_ok=True)
    preview_path.write_bytes(_png(_preview(img, land_mask)))

    scene_row = {
        "id": meta.id, "name": meta.name or meta.id, "acquired_at": acquired,
        "product_id": meta.product_id, "source": meta.source, "bbox": footprint.as_list(),
        "preview_path": str(preview_path.relative_to(data_dir)), "params": params.as_dict(),
        "algo_version": __version__, "processed_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "n_detections": len(detections),
        "n_dark": sum(1 for md in mres.detections if md.status == "dark"),
        "n_spoof": len(mres.spoof),
    }
    db.upsert(con, "scenes", scene_row)

    for tr in tracks.values():
        db.upsert(con, "vessels", {"mmsi": tr.mmsi, "name": tr.name, "length_m": tr.length_m,
                                   "imo": tr.imo, "flag": tr.flag})

    ids = [f"{meta.id}-{i + 1:03d}" for i in range(len(mres.detections))]
    for i, md in enumerate(mres.detections):
        d = md.det
        neighbors = []
        if md.status == "dark":
            for j, other in enumerate(mres.detections):
                if j != i:
                    dist = haversine_m(d.lat, d.lon, other.det.lat, other.det.lon)
                    if dist <= STS_RADIUS_M:
                        neighbors.append({"id": ids[j], "distance_m": round(dist), "status": other.status,
                                          "mmsi": other.mmsi})
        cands = []
        if md.status == "dark":
            cands = [c.as_dict() for c in candidates_for(d, tracks, meta.acquired_at, matched, spoof_mmsi,
                                                         params.identify)]
        chip_png = _png(chip(img, d.row, d.col))
        chip_path = chip_dir / f"{ids[i]}.png"
        chip_path.write_bytes(chip_png)

        row = {
            "id": ids[i], "scene_id": meta.id, "lat": d.lat, "lon": d.lon, "row": d.row, "col": d.col,
            "length_m": d.length_m, "width_m": d.width_m, "heading_deg": d.heading_deg,
            "status": md.status, "mmsi": md.mmsi,
            "ais_distance_m": round(md.ais_distance_m, 1) if md.ais_distance_m is not None else None,
            "occupied_port": occupied_port_at(d.lat, d.lon), "sts_neighbors": neighbors,
            "candidates": cands, "chip_path": str(chip_path.relative_to(data_dir)),
        }
        card = build_card(row, scene_row, chip_png)
        row["evidence"] = card
        row["evidence_hash"] = card["evidence_hash"]
        db.upsert(con, "detections", row)

    for k, s in enumerate(mres.spoof):
        db.upsert(con, "spoof", {"id": f"{meta.id}-S{k + 1:02d}", "scene_id": meta.id, "mmsi": s.mmsi,
                                 "name": s.name, "length_m": s.length_m, "claimed_lat": s.claimed_lat,
                                 "claimed_lon": s.claimed_lon, "nearest_detection_m": s.nearest_detection_m})
    con.commit()
    return scene_row
