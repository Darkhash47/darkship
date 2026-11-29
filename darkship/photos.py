"""Ship photos from Wikimedia Commons, found by IMO number and cached locally.

Commons files ships under "Category:IMO <number>" (the number stays with the hull when the name
changes), usually inside a "<Name> (ship, <year>)" subcategory. Only freely licensed files live there;
author and licence are kept and shown with the photo. Cached in data/photos/ so a demo works offline.
"""
from __future__ import annotations

import json
import os
import re
import time
import urllib.parse
import urllib.request
from pathlib import Path

DATA_DIR = Path(os.environ.get("DARKSHIP_DATA", Path(__file__).resolve().parent.parent / "data"))
CACHE = DATA_DIR / "photos"
API = "https://commons.wikimedia.org/w/api.php"
UA = {"User-Agent": "DarkShip-Detector/0.2 (CASSINI hackathon; https://github.com/Darkhash47)"}
RETRY_MISSING_S = 24 * 3600
_IMG = re.compile(r"^image/(jpeg|png|webp)$")


def _get(params: dict) -> dict:
    q = urllib.parse.urlencode({"format": "json", **params})
    with urllib.request.urlopen(urllib.request.Request(f"{API}?{q}", headers=UA), timeout=20) as r:
        return json.load(r)


def _files(cat: str) -> list[dict]:
    j = _get({"action": "query", "generator": "categorymembers", "gcmtitle": cat, "gcmtype": "file",
              "gcmlimit": "10", "prop": "imageinfo", "iiprop": "url|extmetadata|mime", "iiurlwidth": "800"})
    out = []
    for p in sorted((j.get("query") or {}).get("pages", {}).values(), key=lambda p: p.get("title", "")):
        ii = (p.get("imageinfo") or [None])[0]
        if ii and _IMG.match(ii.get("mime", "")):
            out.append({"title": p["title"], **ii})
    return out


def _strip(html: str | None) -> str:
    return re.sub(r"\s+", " ", re.sub(r"<[^>]*>", "", html or "")).strip()


def _search(imo: str) -> dict | None:
    cat = f"Category:IMO {imo}"
    files = _files(cat)
    if not files:
        sub = _get({"action": "query", "list": "categorymembers", "cmtitle": cat, "cmtype": "subcat", "cmlimit": "6"})
        for c in (sub.get("query") or {}).get("categorymembers", []):
            files = _files(c["title"])
            if files:
                break
    if not files:
        return None
    f = files[0]
    md = f.get("extmetadata") or {}
    return {"thumb": f.get("thumburl") or f["url"], "page": f.get("descriptionurl", ""),
            "title": f["title"].removeprefix("File:"), "artist": _strip((md.get("Artist") or {}).get("value")),
            "license": _strip((md.get("LicenseShortName") or {}).get("value"))}


def photo(imo: str | None, fetch: bool = True) -> dict | None:
    """Photo record for this IMO ({file, artist, license, page, title}) or None."""
    imo = re.sub(r"\D", "", imo or "")
    if len(imo) != 7:
        return None
    CACHE.mkdir(parents=True, exist_ok=True)
    meta_p, img_p = CACHE / f"{imo}.json", CACHE / f"{imo}.jpg"
    if meta_p.exists():
        meta = json.loads(meta_p.read_text(encoding="utf-8"))
        if meta.get("found") and img_p.exists():
            return meta
        if not meta.get("found") and (not fetch or time.time() - meta.get("checked", 0) < RETRY_MISSING_S):
            return None
    if not fetch:
        return None
    try:
        hit = _search(imo)
        if hit:
            with urllib.request.urlopen(urllib.request.Request(hit["thumb"], headers=UA), timeout=30) as r:
                img_p.write_bytes(r.read())
                mime = r.headers.get_content_type()
            meta = {"found": True, "imo": imo, "mime": mime if _IMG.match(mime) else "image/jpeg",
                    **{k: hit[k] for k in ("title", "artist", "license", "page")}}
        else:
            meta = {"found": False, "checked": time.time()}
    except OSError:
        return None  # offline or Commons unreachable: try again next time, cache nothing
    meta_p.write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
    return meta if meta.get("found") else None


def image_path(imo: str) -> Path:
    return CACHE / f"{re.sub(r'[^0-9]', '', imo)}.jpg"
