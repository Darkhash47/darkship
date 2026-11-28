import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from darkship.ais import AISPoint, Track  # noqa: E402
from darkship.detector import CFARParams, detect_ships  # noqa: E402
from darkship.evidence import build_card, canonical_hash, render_pdf  # noqa: E402
from darkship.geo import AffineTransform, BBox, haversine_m, offset_latlon  # noqa: E402
from darkship.identify import candidates_for  # noqa: E402
from darkship.matching import match  # noqa: E402
from scripts.make_demo import draw_ship  # noqa: E402

T = datetime(2026, 11, 27, 4, 0, tzinfo=timezone.utc)
BB = BBox(33.0, 44.4, 33.3, 44.6)


def _scene(ships, seed=1):
    rng = np.random.default_rng(seed)
    shape = (1100, 1200)
    tf = AffineTransform.from_bbox(BB, shape)
    img = rng.gamma(4.4, 0.01 / 4.4, shape).astype(np.float32)
    for lat, lon, L in ships:
        draw_ship(img, tf, lat, lon, L, 45, rng, brightness=2.5)
    return img, tf


def _track(mmsi, pts, length=None, name=""):
    return Track(mmsi=mmsi, name=name, length_m=length,
                 points=[AISPoint(t, la, lo, 10.0, 90.0) for t, la, lo in pts])


def test_haversine_and_offset():
    lat, lon = offset_latlon(44.5, 33.1, 1000, 0)
    assert abs(haversine_m(44.5, 33.1, lat, lon) - 1000) < 1


def test_detects_ships_without_false_alarms():
    img, tf = _scene([(44.5, 33.1, 150), (44.45, 33.2, 220)])
    dets = detect_ships(img, tf, CFARParams())
    assert len(dets) == 2
    lengths = sorted(d.length_m for d in dets)
    assert 100 < lengths[0] < 200 and 160 < lengths[1] < 280


def test_match_statuses():
    img, tf = _scene([(44.5, 33.1, 150), (44.45, 33.2, 220)])
    dets = detect_ships(img, tf)
    tracks = {
        "1": _track("1", [(T - timedelta(minutes=5), 44.5, 33.1), (T + timedelta(minutes=5), 44.5, 33.1)], 150),
        "2": _track("2", [(T - timedelta(minutes=5), 44.55, 33.05), (T + timedelta(minutes=5), 44.55, 33.05)], 120),
    }
    res = match(dets, tracks, T, tf.bbox())
    statuses = sorted(m.status for m in res.detections)
    assert statuses == ["dark", "matched"]
    assert [s.mmsi for s in res.spoof] == ["2"]


def test_reachability_excludes_impossible_vessels():
    img, tf = _scene([(44.5, 33.1, 200)])
    det = detect_ships(img, tf)[0]
    near = _track("near", [(T - timedelta(hours=10), 44.3, 32.5)], 200, "NEAR")      # ~50 km in 10 h: reachable
    far = _track("far", [(T - timedelta(hours=2), 42.0, 30.0)], 200, "FAR")           # ~380 km in 2 h: not reachable
    short = _track("short", [(T - timedelta(hours=10), 44.3, 32.5)], 40, "SHORT")    # wrong length
    c = candidates_for(det, {"near": near, "far": far, "short": short}, T, set(), set())
    assert [x.mmsi for x in c] == ["near"]


def test_evidence_hash_and_pdf():
    row = {"id": "S-001", "status": "dark", "lat": 44.5, "lon": 33.1, "row": 10.0, "col": 20.0,
           "length_m": 200.0, "width_m": 30.0, "heading_deg": 45.0, "mmsi": None, "ais_distance_m": None,
           "occupied_port": None, "sts_neighbors": [], "candidates": []}
    scene = {"id": "S", "product_id": "P", "source": "test", "acquired_at": "2026-11-27T04:00:00Z", "params": {}}
    card = build_card(row, scene, b"png")
    assert card["evidence_hash"] == canonical_hash(card)
    assert card["evidence_hash"] == build_card(row, scene, b"png")["evidence_hash"]
    assert build_card(row, scene, b"other")["evidence_hash"] != card["evidence_hash"]
    assert render_pdf(card, None)[:4] == b"%PDF"
