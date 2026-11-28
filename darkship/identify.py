"""Identifying a dark vessel: which ships could physically have been at this spot.

For every ship that was silent at image time we take its last AIS fix before the image
and its first fix after. If the ship could not cover the distance at its maximum speed,
it is excluded. The length measured on the image is compared with the registry length.
Reasons are returned as structured data (code + values) so the UI and PDF can show them
in any language.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from math import exp, log

from .ais import Track
from .detector import Detection
from .geo import KNOT_MS, haversine_m


@dataclass
class IdentifyParams:
    lookback_h: float = 72.0        # how far back/forward to look for AIS fixes
    silent_gap_s: float = 1800.0    # a ship is "silent" if its nearest fix is more than 30 min away
    default_max_speed_kn: float = 16.0
    max_speed_cap_kn: float = 25.0
    length_sigma: float = 0.35      # length tolerance on a log scale (image length is approximate)
    top_n: int = 5

    def as_dict(self) -> dict:
        return dict(self.__dict__)


@dataclass
class Candidate:
    mmsi: str
    name: str
    length_m: float | None
    kind: str                        # "silent" | "spoof"
    score: float
    reasons: list[dict]
    required_speed_kn: float | None = None
    hours_silent_before: float | None = None
    hours_until_reappear: float | None = None

    def as_dict(self) -> dict:
        return dict(self.__dict__)


def _max_speed(tr: Track, p: IdentifyParams) -> float:
    sogs = [pt.sog for pt in tr.points if pt.sog is not None and pt.sog < 40]
    observed = max(sogs) * 1.2 if sogs else 0.0
    return min(max(observed, p.default_max_speed_kn), p.max_speed_cap_kn)


def _length_score(det_len: float, ais_len: float | None, sigma: float) -> tuple[float, dict]:
    if not ais_len:
        return 0.5, {"code": "length_unknown", "image_m": round(det_len)}
    return exp(-abs(log(det_len / ais_len)) / sigma), {"code": "length", "image_m": round(det_len),
                                                         "registry_m": round(ais_len)}


def candidates_for(det: Detection, tracks: dict[str, Track], scene_time: datetime,
                   exclude: set[str], spoof_mmsi: set[str],
                   p: IdentifyParams | None = None) -> list[Candidate]:
    p = p or IdentifyParams()
    window = timedelta(hours=p.lookback_h)
    out: list[Candidate] = []

    for mmsi, tr in tracks.items():
        if mmsi in exclude:
            continue
        s_len, len_reason = _length_score(det.length_m, tr.length_m, p.length_sigma)

        if mmsi in spoof_mmsi:
            if s_len >= 0.25:
                out.append(Candidate(mmsi, tr.name, tr.length_m, "spoof", round(0.45 + 0.45 * s_len, 3),
                                     [{"code": "spoof_claim"}, len_reason]))
            continue

        before, after = tr.last_before(scene_time), tr.first_after(scene_time)
        gb = (scene_time - before.t).total_seconds() if before else None
        ga = (after.t - scene_time).total_seconds() if after else None
        silent = (gb is None or gb > p.silent_gap_s) and (ga is None or ga > p.silent_gap_s)
        if not silent:
            continue
        use_b = before is not None and scene_time - before.t <= window
        use_a = after is not None and after.t - scene_time <= window
        if not (use_b or use_a):
            continue

        vmax = _max_speed(tr, p)
        reasons: list[dict] = []
        speeds: list[float] = []
        if use_b:
            d = haversine_m(before.lat, before.lon, det.lat, det.lon)
            speeds.append(d / max(gb, 1.0) / KNOT_MS)
            reasons.append({"code": "silent_before", "hours": round(gb / 3600, 1), "nm": round(d / 1852),
                            "speed_kn": round(speeds[-1], 1), "max_kn": round(vmax)})
        if use_a:
            d = haversine_m(det.lat, det.lon, after.lat, after.lon)
            speeds.append(d / max(ga, 1.0) / KNOT_MS)
            reasons.append({"code": "reappeared", "hours": round(ga / 3600, 1), "nm": round(d / 1852),
                            "speed_kn": round(speeds[-1], 1)})
        v_req = max(speeds)
        if v_req > vmax or s_len < 0.2:
            continue
        reasons.append(len_reason)
        score = 0.75 * s_len + 0.25 * (1.0 - 0.5 * v_req / vmax)
        out.append(Candidate(mmsi, tr.name, tr.length_m, "silent", round(score, 3), reasons,
                             required_speed_kn=round(v_req, 1),
                             hours_silent_before=round(gb / 3600, 1) if gb else None,
                             hours_until_reappear=round(ga / 3600, 1) if ga else None))

    out.sort(key=lambda c: c.score, reverse=True)
    return out[: p.top_n]
