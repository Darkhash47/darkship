"""AIS data: loading vessel tracks and computing positions at image time.

CSV format (header required):
mmsi,timestamp,lat,lon,sog,cog,name,length_m,imo,flag
timestamp is ISO 8601 UTC, e.g. 2026-11-27T03:40:00Z.
sog is speed in knots, cog is course in degrees. name/length_m/imo/flag may be empty.
"""
from __future__ import annotations

import csv
from bisect import bisect_left
from dataclasses import dataclass, field
from datetime import datetime, timezone
from math import cos, radians, sin
from pathlib import Path

from .geo import KNOT_MS, offset_latlon


def parse_time(s: str) -> datetime:
    s = s.strip().replace("Z", "+00:00")
    dt = datetime.fromisoformat(s)
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


@dataclass
class AISPoint:
    t: datetime
    lat: float
    lon: float
    sog: float | None = None
    cog: float | None = None


@dataclass
class Track:
    mmsi: str
    name: str = ""
    length_m: float | None = None
    imo: str = ""
    flag: str = ""
    points: list[AISPoint] = field(default_factory=list)

    def sort(self) -> None:
        self.points.sort(key=lambda p: p.t)

    def last_before(self, t: datetime) -> AISPoint | None:
        i = bisect_left([p.t for p in self.points], t)
        return self.points[i - 1] if i > 0 else None

    def first_after(self, t: datetime) -> AISPoint | None:
        times = [p.t for p in self.points]
        i = bisect_left(times, t)
        return self.points[i] if i < len(self.points) else None

    def position_at(self, t: datetime, max_gap_s: float = 1800) -> tuple[float, float] | None:
        """Vessel position at time t according to AIS.

        Fixes before and after t within max_gap_s: linear interpolation.
        Only one close fix: dead reckoning by speed and course (up to max_gap_s).
        Nearest fixes farther than max_gap_s: the vessel was silent, returns None.
        """
        before, after = self.last_before(t), self.first_after(t)
        if after is not None and after.t == t:
            return after.lat, after.lon
        gb = (t - before.t).total_seconds() if before else None
        ga = (after.t - t).total_seconds() if after else None
        if before and after and gb <= max_gap_s and ga <= max_gap_s:
            f = gb / (gb + ga)
            return before.lat + f * (after.lat - before.lat), before.lon + f * (after.lon - before.lon)
        for pt, gap, sign in ((before, gb, 1), (after, ga, -1)):
            if pt is not None and gap is not None and gap <= max_gap_s:
                if pt.sog is None or pt.cog is None:
                    return pt.lat, pt.lon
                d = pt.sog * KNOT_MS * gap * sign
                return offset_latlon(pt.lat, pt.lon, d * cos(radians(pt.cog)), d * sin(radians(pt.cog)))
        return None


def _num(v: str | None) -> float | None:
    if v is None or str(v).strip() == "":
        return None
    try:
        return float(v)
    except ValueError:
        return None


def load_csv(path: str | Path) -> dict[str, Track]:
    tracks: dict[str, Track] = {}
    with open(path, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            mmsi = str(row["mmsi"]).strip()
            tr = tracks.get(mmsi)
            if tr is None:
                tr = tracks[mmsi] = Track(mmsi=mmsi)
            if row.get("name"):
                tr.name = row["name"].strip()
            if _num(row.get("length_m")):
                tr.length_m = _num(row.get("length_m"))
            if row.get("imo"):
                tr.imo = row["imo"].strip()
            if row.get("flag"):
                tr.flag = row["flag"].strip()
            lat, lon = _num(row.get("lat")), _num(row.get("lon"))
            if lat is None or lon is None or not row.get("timestamp"):
                continue
            tr.points.append(AISPoint(parse_time(row["timestamp"]), lat, lon,
                                      _num(row.get("sog")), _num(row.get("cog"))))
    for tr in tracks.values():
        tr.sort()
    return {k: v for k, v in tracks.items() if v.points}
