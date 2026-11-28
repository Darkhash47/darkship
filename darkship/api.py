"""DarkShip Detector web API and web UI.

Run:  python -m uvicorn darkship.api:app --reload   (then open http://127.0.0.1:8000)
"""
from __future__ import annotations

import math

import os
import threading
from pathlib import Path

from fastapi import Body, FastAPI, HTTPException
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles

from . import __version__, db
from .evidence import canonical_hash, render_pdf

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = Path(os.environ.get("DARKSHIP_DATA", ROOT / "data"))
DB_PATH = Path(os.environ.get("DARKSHIP_DB", DATA_DIR / "darkship.db"))
WEB_DIR = ROOT / "web"

app = FastAPI(title="DarkShip Detector", version=__version__)
con = db.connect(DB_PATH)
_db_lock = threading.Lock()   # one SQLite connection is shared by request threads


def _one(sql: str, *args) -> dict | None:
    with _db_lock:
        return db.row_to_dict(con.execute(sql, args).fetchone())


def _all(sql: str, *args) -> list[dict]:
    with _db_lock:
        return [db.row_to_dict(r) for r in con.execute(sql, args).fetchall()]


def _vessel_names() -> dict[str, str]:
    return {r["mmsi"]: r["name"] for r in _all("SELECT mmsi, name FROM vessels")}


@app.get("/api/health")
def health():
    return {"ok": True, "version": __version__}


@app.get("/api/scenes")
def scenes():
    return _all("SELECT id, name, acquired_at, product_id, source, bbox, n_detections, n_dark, n_spoof "
                "FROM scenes ORDER BY acquired_at DESC")


@app.get("/api/scenes/{scene_id}")
def scene(scene_id: str):
    s = _one("SELECT * FROM scenes WHERE id = ?", scene_id)
    if not s:
        raise HTTPException(404, "Scene not found")
    names = _vessel_names()
    dets = _all("SELECT id, lat, lon, length_m, heading_deg, status, mmsi, occupied_port, sts_neighbors, "
                "candidates FROM detections WHERE scene_id = ? ORDER BY id", scene_id)
    for d in dets:
        d["vessel_name"] = names.get(d["mmsi"]) if d["mmsi"] else None
        d["n_candidates"] = len(d.pop("candidates") or [])
    s["detections"] = dets
    s["spoof"] = _all("SELECT * FROM spoof WHERE scene_id = ?", scene_id)
    return s


@app.get("/api/scenes/{scene_id}/preview.png")
def scene_preview(scene_id: str):
    s = _one("SELECT preview_path FROM scenes WHERE id = ?", scene_id)
    if not s or not (DATA_DIR / s["preview_path"]).exists():
        raise HTTPException(404)
    return FileResponse(DATA_DIR / s["preview_path"], media_type="image/png")


def _detection(det_id: str) -> dict:
    d = _one("SELECT * FROM detections WHERE id = ?", det_id)
    if not d:
        raise HTTPException(404, "Detection not found")
    return d


@app.get("/api/detections/{det_id}")
def detection(det_id: str):
    d = _detection(det_id)
    names = _vessel_names()
    if d["mmsi"]:
        d["vessel"] = _one("SELECT * FROM vessels WHERE mmsi = ?", d["mmsi"])
    for n in d.get("sts_neighbors") or []:
        n["vessel_name"] = names.get(n.get("mmsi")) if n.get("mmsi") else None
    d["scene"] = _one("SELECT id, name, acquired_at, product_id, source FROM scenes WHERE id = ?", d["scene_id"])
    d.pop("evidence", None)
    return d


@app.get("/api/detections/{det_id}/chip.png")
def detection_chip(det_id: str):
    d = _detection(det_id)
    return FileResponse(DATA_DIR / d["chip_path"], media_type="image/png")


@app.get("/api/detections/{det_id}/evidence.json")
def detection_evidence(det_id: str):
    return _detection(det_id)["evidence"]


@app.get("/api/detections/{det_id}/evidence.pdf")
def detection_pdf(det_id: str, lang: str = "en"):
    d = _detection(det_id)
    chip_path = DATA_DIR / d["chip_path"]
    chip = chip_path.read_bytes() if chip_path.exists() else None
    vessels = {r["mmsi"]: r for r in _all("SELECT * FROM vessels")}
    pixel_m = None
    sc = _one("SELECT bbox, preview_path FROM scenes WHERE id = ?", d["scene_id"])
    try:
        from PIL import Image as PImage
        with PImage.open(DATA_DIR / sc["preview_path"]) as im:
            lon0, lat0, lon1, lat1 = sc["bbox"]
            pixel_m = (lon1 - lon0) * 111_320 * math.cos(math.radians((lat0 + lat1) / 2)) / im.width
    except Exception:
        pass
    pdf = render_pdf(d["evidence"], chip, _vessel_names(), lang if lang in ("en", "uk") else "en", vessels, pixel_m)
    return Response(pdf, media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="darkship-{det_id}.pdf"'})


@app.post("/api/verify")
def verify(card: dict = Body(...)):
    """Check that an evidence card has not been modified since it was issued."""
    claimed = card.get("evidence_hash")
    actual = canonical_hash(card)
    stored = _one("SELECT evidence_hash FROM detections WHERE id = ?", card.get("detection_id", ""))
    return {"valid": claimed == actual, "claimed_hash": claimed, "recomputed_hash": actual,
            "matches_registry": bool(stored and stored["evidence_hash"] == actual)}


@app.get("/api/vessels/{mmsi}")
def vessel(mmsi: str):
    v = _one("SELECT * FROM vessels WHERE mmsi = ?", mmsi) or {"mmsi": mmsi}
    seen = _all("SELECT d.id, d.scene_id, s.acquired_at, d.lat, d.lon, d.occupied_port FROM detections d "
                "JOIN scenes s ON s.id = d.scene_id WHERE d.mmsi = ? ORDER BY s.acquired_at", mmsi)
    spoofs = _all("SELECT sp.id, sp.scene_id, s.acquired_at, sp.claimed_lat, sp.claimed_lon FROM spoof sp "
                  "JOIN scenes s ON s.id = sp.scene_id WHERE sp.mmsi = ? ORDER BY s.acquired_at", mmsi)
    as_candidate = []
    for d in _all("SELECT d.id, d.scene_id, d.candidates, d.occupied_port, s.acquired_at FROM detections d "
                  "JOIN scenes s ON s.id = d.scene_id WHERE d.status = 'dark'"):
        for c in d["candidates"] or []:
            if c["mmsi"] == mmsi:
                as_candidate.append({"id": d["id"], "scene_id": d["scene_id"], "acquired_at": d["acquired_at"],
                                     "occupied_port": d["occupied_port"], "score": c["score"], "kind": c["kind"]})
    v.update(seen_with_ais=seen, spoof_events=spoofs, dark_candidate=as_candidate)
    return v


if WEB_DIR.exists():
    app.mount("/", StaticFiles(directory=WEB_DIR, html=True), name="web")
