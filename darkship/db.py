"""Results storage (SQLite). Enough for a pilot and demo; the schema ports easily to PostgreSQL + PostGIS."""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS scenes (
    id TEXT PRIMARY KEY,
    name TEXT,
    acquired_at TEXT,
    product_id TEXT,
    source TEXT,
    bbox TEXT,
    preview_path TEXT,
    params TEXT,
    algo_version TEXT,
    processed_at TEXT,
    n_detections INTEGER,
    n_dark INTEGER,
    n_spoof INTEGER
);
CREATE TABLE IF NOT EXISTS detections (
    id TEXT PRIMARY KEY,
    scene_id TEXT REFERENCES scenes(id),
    lat REAL, lon REAL,
    row REAL, col REAL,
    length_m REAL, width_m REAL, heading_deg REAL,
    status TEXT,
    mmsi TEXT,
    ais_distance_m REAL,
    occupied_port TEXT,
    sts_neighbors TEXT,
    candidates TEXT,
    chip_path TEXT,
    evidence TEXT,
    evidence_hash TEXT
);
CREATE TABLE IF NOT EXISTS spoof (
    id TEXT PRIMARY KEY,
    scene_id TEXT REFERENCES scenes(id),
    mmsi TEXT, name TEXT, length_m REAL,
    claimed_lat REAL, claimed_lon REAL,
    nearest_detection_m REAL
);
CREATE TABLE IF NOT EXISTS vessels (
    mmsi TEXT PRIMARY KEY,
    name TEXT, length_m REAL, imo TEXT, flag TEXT
);
CREATE INDEX IF NOT EXISTS idx_det_scene ON detections(scene_id);
CREATE INDEX IF NOT EXISTS idx_det_mmsi ON detections(mmsi);
"""

JSON_FIELDS = {"bbox", "params", "sts_neighbors", "candidates", "evidence"}


def connect(path: str | Path) -> sqlite3.Connection:
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(str(path), check_same_thread=False)
    con.row_factory = sqlite3.Row
    con.executescript(SCHEMA)
    return con


def row_to_dict(row: sqlite3.Row | None) -> dict | None:
    if row is None:
        return None
    d = dict(row)
    for k in JSON_FIELDS & d.keys():
        if d[k]:
            d[k] = json.loads(d[k])
    return d


def upsert(con: sqlite3.Connection, table: str, data: dict) -> None:
    data = {k: (json.dumps(v, ensure_ascii=False) if k in JSON_FIELDS and v is not None else v)
            for k, v in data.items()}
    cols = ", ".join(data)
    qs = ", ".join("?" for _ in data)
    con.execute(f"INSERT OR REPLACE INTO {table} ({cols}) VALUES ({qs})", list(data.values()))


def delete_scene(con: sqlite3.Connection, scene_id: str) -> None:
    for t in ("detections", "spoof"):
        con.execute(f"DELETE FROM {t} WHERE scene_id = ?", (scene_id,))
    con.execute("DELETE FROM scenes WHERE id = ?", (scene_id,))
