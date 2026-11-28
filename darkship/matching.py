"""Matching ships on the image with AIS data.

Statuses:
- matched: a ship on the image and an AIS vessel at the same spot;
- dark: a ship on the image with no AIS at that spot;
- spoof_suspect (AIS vessels): AIS reports a position inside the image, but the image shows empty sea.

A moving ship is displaced along the orbit on radar images (Doppler shift) by hundreds
of metres, and AIS updates with gaps, so the match tolerance is about 1.5 km.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from math import log

from .ais import Track
from .detector import Detection
from .geo import BBox, haversine_m


@dataclass
class MatchParams:
    max_dist_m: float = 1500.0       # image ↔ AIS match tolerance
    max_gap_s: float = 1800.0        # AIS older than 30 min is not a position at image time
    spoof_empty_m: float = 2000.0    # no ship on the image within this radius of the AIS position
    spoof_min_length_m: float = 50.0  # only large ships (small ones may be missed by the detector)
    max_length_ratio: float = 2.5    # max ratio between image length and AIS length

    def as_dict(self) -> dict:
        return dict(self.__dict__)


@dataclass
class MatchedDetection:
    det: Detection
    status: str
    mmsi: str | None = None
    ais_distance_m: float | None = None


@dataclass
class SpoofSuspect:
    mmsi: str
    name: str
    length_m: float | None
    claimed_lat: float
    claimed_lon: float
    nearest_detection_m: float | None


@dataclass
class MatchResult:
    detections: list[MatchedDetection] = field(default_factory=list)
    spoof: list[SpoofSuspect] = field(default_factory=list)
    ais_positions: dict[str, tuple[float, float]] = field(default_factory=dict)


def _length_ok(det_len: float, ais_len: float | None, max_ratio: float) -> bool:
    if not ais_len or ais_len <= 0 or det_len <= 0:
        return True
    return abs(log(det_len / ais_len)) <= log(max_ratio)


def match(detections: list[Detection], tracks: dict[str, Track], scene_time: datetime,
          footprint: BBox, p: MatchParams | None = None, is_water=None) -> MatchResult:
    """is_water(lat, lon) -> bool: optional check that an AIS position is at sea."""
    p = p or MatchParams()
    res = MatchResult()

    for mmsi, tr in tracks.items():
        pos = tr.position_at(scene_time, p.max_gap_s)
        if pos is not None:
            res.ais_positions[mmsi] = pos

    # All detection/AIS pairs within tolerance, nearest first.
    pairs = []
    for i, d in enumerate(detections):
        for mmsi, (lat, lon) in res.ais_positions.items():
            dist = haversine_m(d.lat, d.lon, lat, lon)
            if dist <= p.max_dist_m and _length_ok(d.length_m, tracks[mmsi].length_m, p.max_length_ratio):
                pairs.append((dist, i, mmsi))
    pairs.sort()

    used_det: dict[int, tuple[str, float]] = {}
    used_mmsi: set[str] = set()
    for dist, i, mmsi in pairs:
        if i in used_det or mmsi in used_mmsi:
            continue
        used_det[i] = (mmsi, dist)
        used_mmsi.add(mmsi)

    for i, d in enumerate(detections):
        if i in used_det:
            mmsi, dist = used_det[i]
            res.detections.append(MatchedDetection(d, "matched", mmsi, dist))
        else:
            res.detections.append(MatchedDetection(d, "dark"))

    # Spoofing suspect: AIS says "I am here", the image shows empty sea.
    for mmsi, (lat, lon) in res.ais_positions.items():
        if mmsi in used_mmsi or not footprint.contains(lat, lon):
            continue
        tr = tracks[mmsi]
        if not tr.length_m or tr.length_m < p.spoof_min_length_m:
            continue
        if is_water is not None and not is_water(lat, lon):
            continue
        nearest = min((haversine_m(lat, lon, d.lat, d.lon) for d in detections), default=None)
        if nearest is None or nearest > p.spoof_empty_m:
            res.spoof.append(SpoofSuspect(mmsi, tr.name, tr.length_m, lat, lon, nearest))
    return res
