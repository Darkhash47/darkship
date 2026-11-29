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

from . import __version__, db, mid, photos, sanctions
from .evidence import canonical_hash, render_pdf
from .geo import haversine_m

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


def _sanction(mmsi: str | None, vessels: dict | None = None) -> dict | None:
    """Sanctions/shadow-fleet list entry for a vessel, using the IMO from its AIS static data."""
    if not mmsi:
        return None
    v = (vessels or {}).get(mmsi) if vessels is not None else _one("SELECT imo FROM vessels WHERE mmsi = ?", mmsi)
    return sanctions.lookup((v or {}).get("imo"), mmsi)


def _vessel_names() -> dict[str, str]:
    return {r["mmsi"]: r["name"] for r in _all("SELECT mmsi, name FROM vessels")}


@app.get("/api/health")
def health():
    return {"ok": True, "version": __version__}


@app.get("/api/scenes")
def scenes():
    return _all("SELECT id, name, acquired_at, product_id, source, bbox, n_detections, n_dark, n_spoof, "
                "(SELECT COUNT(*) FROM detections d WHERE d.scene_id = scenes.id AND d.status = 'matched') AS n_matched "
                "FROM scenes ORDER BY acquired_at DESC")


@app.get("/api/scenes/{scene_id}")
def scene(scene_id: str):
    s = _one("SELECT * FROM scenes WHERE id = ?", scene_id)
    if not s:
        raise HTTPException(404, "Scene not found")
    names = _vessel_names()
    dets = _all("SELECT id, lat, lon, length_m, heading_deg, status, mmsi, occupied_port, sts_neighbors, "
                "candidates FROM detections WHERE scene_id = ? ORDER BY id", scene_id)
    vessels = {r["mmsi"]: r for r in _all("SELECT mmsi, imo FROM vessels")}
    for d in dets:
        d["vessel_name"] = names.get(d["mmsi"]) if d["mmsi"] else None
        d["imo"] = (vessels.get(d["mmsi"]) or {}).get("imo") or None if d["mmsi"] else None
        cands = d.pop("candidates") or []
        d["n_candidates"] = len(cands)
        # flag for the list: the vessel itself is listed, or one of its possible identities is
        d["sanction"] = bool(_sanction(d["mmsi"], vessels)) or any(_sanction(c.get("mmsi"), vessels) for c in cands)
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
        d["sanction"] = _sanction(d["mmsi"])
    for c in d.get("candidates") or []:
        c["sanction"] = _sanction(c.get("mmsi"))
    d["sanctions_list"] = sanctions.available()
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
    listed = {m: _sanction(m, vessels) for m in {d["mmsi"], *[c.get("mmsi") for c in d.get("candidates") or []]} if m}
    pdf = render_pdf(d["evidence"], chip, _vessel_names(), lang if lang in ("en", "uk") else "en", vessels, pixel_m,
                     {m: x for m, x in listed.items() if x})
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


_ais_cache: dict = {}


@app.get("/api/ais")
def ais_positions():
    """Latest recorded AIS position (and a short track) of every vessel in data/ais_*.csv."""
    files = sorted(DATA_DIR.glob("ais_*.csv"))
    key = tuple((f.name, f.stat().st_mtime, f.stat().st_size) for f in files)
    if _ais_cache.get("key") != key:
        tracks = _ais_tracks(files)
        _ais_cache.update(key=key, tracks=tracks, value=_ais_positions(tracks))
    return _ais_cache["value"]


def _ais_tracks(files):
    from .ais import load_csv
    tracks = {}
    for f in files:
        try:
            for k, tr in load_csv(f).items():
                if k in tracks:
                    tracks[k].points += tr.points
                    tracks[k].name = tracks[k].name or tr.name
                    tracks[k].imo = tracks[k].imo or tr.imo
                    tracks[k].length_m = tracks[k].length_m or tr.length_m
                else:
                    tracks[k] = tr
        except (OSError, KeyError, ValueError):
            continue
    for tr in tracks.values():
        tr.points.sort(key=lambda p: p.t)
    return tracks


def _ais_positions(tracks):
    out, t0, t1 = [], None, None
    for k, tr in tracks.items():
        pts = tr.points
        last = pts[-1]
        t0 = min(t0, pts[0].t) if t0 else pts[0].t
        t1 = max(t1, last.t) if t1 else last.t
        step = max(1, len(pts) // 40)
        out.append({
            "mmsi": k, "name": tr.name or "", "imo": tr.imo or "", "length_m": tr.length_m,
            "lat": last.lat, "lon": last.lon, "sog": last.sog, "cog": last.cog,
            "time": last.t.strftime("%Y-%m-%dT%H:%M:%SZ"), "n": len(pts),
            "track": [[round(p.lat, 5), round(p.lon, 5)] for p in pts[::step]] + [[round(last.lat, 5), round(last.lon, 5)]],
            "sanction": sanctions.lookup(tr.imo, k),
            "flag": tr.flag or mid.flag_from_mmsi(k),
        })
    return {"vessels": out,
            "from": t0.strftime("%Y-%m-%dT%H:%M:%SZ") if t0 else None,
            "to": t1.strftime("%Y-%m-%dT%H:%M:%SZ") if t1 else None}


@app.get("/api/photo/{imo}")
def ship_photo(imo: str):
    """Freely licensed photo of the ship (Wikimedia Commons by IMO), cached in data/photos/."""
    p = photos.photo(imo)
    if not p:
        raise HTTPException(404, "no photo")
    return {**p, "src": f"/api/photo/{p['imo']}/image"}


@app.get("/api/photo/{imo}/image")
def ship_photo_image(imo: str):
    meta = photos.photo(imo, fetch=False)
    f = photos.image_path(imo)
    if not meta or not f.exists():
        raise HTTPException(404)
    return FileResponse(f, media_type=meta.get("mime", "image/jpeg"),
                        headers={"Cache-Control": "public, max-age=86400"})


AIS_GAP_S = 30 * 60   # silence longer than this is shown as an AIS gap


@app.get("/api/ais/{mmsi}")
def ais_vessel(mmsi: str):
    """Everything we know about one vessel from our own data: AIS record, flag, sanctions, radar sightings."""
    ais_positions()  # refresh the cache
    tr = _ais_cache.get("tracks", {}).get(mmsi)
    db_v = vessel(mmsi)
    if tr is None and not db_v.get("seen_with_ais") and not db_v.get("name"):
        raise HTTPException(404, "unknown vessel")
    out = {"mmsi": mmsi, "name": db_v.get("name") or "", "imo": db_v.get("imo") or "",
           "length_m": db_v.get("length_m"), "flag": db_v.get("flag") or mid.flag_from_mmsi(mmsi),
           "seen_with_ais": db_v.get("seen_with_ais", []), "spoof_events": db_v.get("spoof_events", []),
           "dark_candidate": db_v.get("dark_candidate", []), "track": [], "gaps": []}
    if tr is not None:
        pts = tr.points
        out.update(name=tr.name or out["name"], imo=tr.imo or out["imo"], length_m=tr.length_m or out["length_m"],
                   flag=tr.flag or out["flag"])
        dist_m, vmax = 0.0, 0.0
        for a, b in zip(pts, pts[1:]):
            d = haversine_m(a.lat, a.lon, b.lat, b.lon)
            dt = (b.t - a.t).total_seconds()
            dist_m += d
            if a.sog is not None:
                vmax = max(vmax, a.sog)
            if dt > AIS_GAP_S:
                out["gaps"].append({"from": a.t.strftime("%Y-%m-%dT%H:%M:%SZ"), "to": b.t.strftime("%Y-%m-%dT%H:%M:%SZ"),
                                    "minutes": round(dt / 60), "km": round(d / 1000, 1)})
        if pts[-1].sog is not None:
            vmax = max(vmax, pts[-1].sog)
        last = pts[-1]
        step = max(1, len(pts) // 400)
        out.update(
            first=pts[0].t.strftime("%Y-%m-%dT%H:%M:%SZ"), last=last.t.strftime("%Y-%m-%dT%H:%M:%SZ"),
            lat=last.lat, lon=last.lon, sog=last.sog, cog=last.cog, n=len(pts),
            distance_nm=round(dist_m / 1852, 1), max_sog=round(vmax, 1),
            track=[[round(p.lat, 5), round(p.lon, 5)] for p in pts[::step]] + [[round(last.lat, 5), round(last.lon, 5)]],
        )
    out["sanction"] = sanctions.lookup(out["imo"], mmsi)
    return out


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
