"""Check vessels against the OpenSanctions maritime list (sanctions, shadow-fleet and port-detention sources).

The list is a local CSV downloaded by scripts/update_sanctions.py into data/sanctions/maritime.csv.
Matching is by IMO first (it never changes); MMSI is only a fallback, because a ship gets a new MMSI
whenever it changes flag. A match is shown as a lead to check, not as a verdict.

Data: OpenSanctions, CC BY-NC 4.0 (https://www.opensanctions.org/datasets/maritime/).
"""
from __future__ import annotations

import csv
import os
import re
from pathlib import Path

DATA_DIR = Path(os.environ.get("DARKSHIP_DATA", Path(__file__).resolve().parent.parent / "data"))
CSV_PATH = DATA_DIR / "sanctions" / "maritime.csv"

# Friendly names for the most common source lists (others are shown by their OpenSanctions id).
SOURCES = {
    "us_ofac_sdn": "OFAC SDN (US)", "us_ofac_cons": "OFAC (US)", "eu_fsf": "EU", "eu_journal_sanctions": "EU",
    "gb_fcdo_sanctions": "UK", "gb_hmt_sanctions": "UK", "un_sc_sanctions": "UN", "ch_seco_sanctions": "Switzerland",
    "ca_dfatd_sema_sanctions": "Canada", "au_dfat_sanctions": "Australia", "nz_russia_sanctions": "New Zealand",
    "jp_mof_sanctions": "Japan", "ua_war_sanctions": "Ukraine · War & Sanctions (GUR)", "ua_nsdc_sanctions": "Ukraine · NSDC",
}
RISK = {  # OpenSanctions topics -> label key (translated in the UI and PDF)
    "sanction": "sanctioned", "sanction.linked": "linked", "mare.shadow": "shadow", "mare.detained": "detained",
    "poi": "watch",
}

# Only these make a vessel a lead. Port-state detentions (Paris/Tokyo/Abuja MoU) are routine
# technical findings and would mark a large share of ordinary merchant ships.
SERIOUS = {"sanctioned", "linked", "shadow"}

_cache: dict | None = None
_mtime: float | None = None


def _digits(v: str | None) -> str:
    return re.sub(r"\D", "", v or "")


def _load() -> dict:
    global _cache, _mtime
    if not CSV_PATH.exists():
        _cache, _mtime = {"imo": {}, "mmsi": {}, "loaded": False}, None
        return _cache
    m = CSV_PATH.stat().st_mtime
    if _cache is not None and _mtime == m:
        return _cache
    by_imo: dict[str, dict] = {}
    by_mmsi: dict[str, dict] = {}
    with open(CSV_PATH, encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            if (row.get("type") or "").upper() != "VESSEL":
                continue
            rec = {
                "name": row.get("caption") or "",
                "imo": _digits(row.get("imo")),
                "mmsi": _digits(row.get("mmsi")),
                "flag": row.get("flag") or "",
                "risk": [r for r in re.split(r"[;,\s]+", row.get("risk") or "") if r],
                "sources": [s for s in re.split(r"[;,\s]+", row.get("datasets") or "") if s],
                "url": row.get("url") or "",
            }
            if len(rec["imo"]) == 7:
                by_imo[rec["imo"]] = rec
            if len(rec["mmsi"]) == 9:
                by_mmsi.setdefault(rec["mmsi"], rec)
    _cache, _mtime = {"imo": by_imo, "mmsi": by_mmsi, "loaded": True, "updated": m}, m
    return _cache


def available() -> bool:
    return _load()["loaded"]


def lookup(imo: str | None = None, mmsi: str | None = None) -> dict | None:
    """Return the list entry for this vessel, or None. 'match' says which identifier matched."""
    db = _load()
    i, m = _digits(imo), _digits(mmsi)
    rec, how = None, None
    if len(i) == 7 and i in db["imo"]:
        rec, how = db["imo"][i], "imo"
    elif len(m) == 9 and m in db["mmsi"]:
        rec, how = db["mmsi"][m], "mmsi"
    if not rec:
        return None
    labels = sorted({RISK[r] for r in rec["risk"] if r in RISK})
    if not SERIOUS.intersection(labels):
        return None  # port-state detentions or watch-list only: routine, not a sanctions lead
    sources = []
    for s in rec["sources"]:
        name = SOURCES.get(s, s)
        if name not in sources:
            sources.append(name)
    return {"match": how, "name": rec["name"], "imo": rec["imo"], "flag": rec["flag"],
            "labels": labels, "sources": sources[:6], "n_sources": len(sources), "url": rec["url"]}
