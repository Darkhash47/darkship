"""Evidence card: everything needed for anyone to repeat the analysis and get the same result."""
from __future__ import annotations

import hashlib
import io
import json
from pathlib import Path

from . import __version__
from .ports import PORT_NAMES

FONT_DIR = Path(__file__).parent / "fonts"

TEXT = {
    "en": {
        "title": "DarkShip Detector — evidence card",
        "status": {"matched": "AIS matched", "dark": "Dark vessel: visible on the image, no AIS",
                   "detected": "Ship detected (AIS not checked)"},
        "id": "Detection", "coords": "Position", "time": "Image time (UTC)", "product": "Image",
        "source": "Source", "size": "Length / width on image", "axis": "Hull axis",
        "port": "Occupied port area", "none": "none", "ais": "AIS match", "sts": "Alongside",
        "chip": "Sentinel-1 radar chip, detection in the centre",
        "cands": "Possible identities", "vessel": "Vessel", "score": "Score", "why": "Grounds",
        "repro": "Reproducibility",
        "repro_text": "The source image is openly available in the Copernicus Data Space Ecosystem. "
                      "Algorithm version: {v}. Processing parameters:",
        "chip_hash": "Image chip SHA-256", "card_hash": "Card SHA-256",
        "note": "“No AIS” is a measured fact, not an accusation. Suspicion is justified by a pattern: "
                "repeated events, port calls in occupied territory, meetings with sanctioned vessels.",
        "attrib": "Contains modified Copernicus Sentinel data.",
        "lat": "N", "lon": "E", "m": "m", "deg": "0° = north",
        "r_spoof_claim": "At image time its AIS reported a position where the image shows empty sea",
        "r_length": "Length on image ≈{image_m} m, registry {registry_m} m",
        "r_length_unknown": "Length on image ≈{image_m} m, registry length unknown",
        "r_silent_before": "Silent {hours} h before the image, {nm} NM from last fix (needs {speed_kn} kn, max {max_kn} kn)",
        "r_reappeared": "Back on AIS {hours} h later, {nm} NM away (needs {speed_kn} kn)",
    },
    "uk": {
        "title": "DarkShip Detector — картка доказів",
        "status": {"matched": "Збіг з AIS", "dark": "«Темне» судно: є на знімку, AIS мовчить",
                   "detected": "Судно виявлено (AIS не перевірявся)"},
        "id": "Знахідка", "coords": "Координати", "time": "Час знімка (UTC)", "product": "Знімок",
        "source": "Джерело", "size": "Довжина / ширина на знімку", "axis": "Вісь корпусу",
        "port": "Район окупованого порту", "none": "немає", "ais": "Збіг з AIS", "sts": "Борт до борту",
        "chip": "Фрагмент радарного знімка Sentinel-1, знахідка в центрі",
        "cands": "Можливі судна", "vessel": "Судно", "score": "Оцінка", "why": "Підстави",
        "repro": "Відтворюваність",
        "repro_text": "Вихідний знімок у відкритому доступі (Copernicus Data Space Ecosystem). "
                      "Версія алгоритму: {v}. Параметри обробки:",
        "chip_hash": "SHA-256 фрагмента знімка", "card_hash": "SHA-256 картки",
        "note": "«AIS мовчить» — виміряний факт, а не звинувачення. Підозра обґрунтована за закономірності: "
                "повтори, заходи в окуповані порти, зустрічі із санкційними суднами.",
        "attrib": "Містить модифіковані дані Copernicus Sentinel.",
        "lat": "пн. ш.", "lon": "сх. д.", "m": "м", "deg": "0° — північ",
        "r_spoof_claim": "У момент знімка AIS судна вказував точку, де на знімку порожньо",
        "r_length": "Довжина на знімку ≈{image_m} м, за реєстром {registry_m} м",
        "r_length_unknown": "Довжина на знімку ≈{image_m} м, у реєстрі невідома",
        "r_silent_before": "Мовчав {hours} год до знімка, {nm} мор. миль від останньої точки "
                           "(потрібно {speed_kn} вуз., максимум {max_kn} вуз.)",
        "r_reappeared": "З'явився в AIS через {hours} год, за {nm} мор. миль (потрібно {speed_kn} вуз.)",
    },
}


def reason_text(r: dict, lang: str = "en") -> str:
    t = TEXT.get(lang, TEXT["en"])
    tpl = t.get("r_" + r.get("code", ""), r.get("code", ""))
    return tpl.format(**{k: v for k, v in r.items() if k != "code"})


def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def _normalize(v):
    """Uniform numbers (175.0 → 175) so the hash does not depend on the language that parsed the JSON."""
    if isinstance(v, float):
        v = round(v, 6)
        return int(v) if v.is_integer() else v
    if isinstance(v, dict):
        return {k: _normalize(x) for k, x in v.items()}
    if isinstance(v, list):
        return [_normalize(x) for x in v]
    return v


def canonical_hash(card: dict) -> str:
    """Hash of the card: canonical JSON without the hash field itself."""
    body = _normalize({k: v for k, v in card.items() if k != "evidence_hash"})
    raw = json.dumps(body, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    return sha256_bytes(raw)


def build_card(det_row: dict, scene: dict, chip_png: bytes | None) -> dict:
    card = {
        "format": "darkship-evidence/1",
        "algorithm_version": __version__,
        "detection_id": det_row["id"],
        "status": det_row["status"],
        "scene": {"id": scene["id"], "product_id": scene.get("product_id"), "source": scene.get("source"),
                  "acquired_at": scene.get("acquired_at")},
        "position": {"lat": round(det_row["lat"], 6), "lon": round(det_row["lon"], 6),
                     "pixel_row": round(det_row["row"], 2), "pixel_col": round(det_row["col"], 2)},
        "measurements": {"length_m": round(det_row["length_m"], 1), "width_m": round(det_row["width_m"], 1),
                         "heading_axis_deg": round(det_row["heading_deg"], 1)},
        "ais": {"mmsi": det_row.get("mmsi"), "distance_m": det_row.get("ais_distance_m")},
        "occupied_port": det_row.get("occupied_port"),
        "sts_neighbors": det_row.get("sts_neighbors") or [],
        "candidates": det_row.get("candidates") or [],
        "processing_params": scene.get("params"),
        "chip_sha256": sha256_bytes(chip_png) if chip_png else None,
    }
    card["evidence_hash"] = canonical_hash(card)
    return card


def _fonts():
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont

    if "DejaVu" not in pdfmetrics.getRegisteredFontNames():
        pdfmetrics.registerFont(TTFont("DejaVu", str(FONT_DIR / "DejaVuSans.ttf")))
        pdfmetrics.registerFont(TTFont("DejaVu-Bold", str(FONT_DIR / "DejaVuSans-Bold.ttf")))


def render_pdf(card: dict, chip_png: bytes | None, vessel_names: dict[str, str] | None = None,
               lang: str = "en") -> bytes:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import Image, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    _fonts()
    t = TEXT.get(lang, TEXT["en"])
    names = vessel_names or {}
    base = ParagraphStyle("b", fontName="DejaVu", fontSize=9.5, leading=13)
    small = ParagraphStyle("s", parent=base, fontSize=8, leading=10.5, textColor=colors.HexColor("#555555"))
    h1 = ParagraphStyle("h1", parent=base, fontName="DejaVu-Bold", fontSize=15, leading=19, spaceAfter=4)
    h2 = ParagraphStyle("h2", parent=base, fontName="DejaVu-Bold", fontSize=11, leading=15, spaceBefore=8, spaceAfter=3)
    grid = TableStyle([("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#BBBBBB")),
                       ("VALIGN", (0, 0), (-1, -1), "TOP")])

    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=16 * mm,
                            bottomMargin=16 * mm, title=f"DarkShip Detector — {card['detection_id']}")
    s = [Paragraph(t["title"], h1), Paragraph(t["status"].get(card["status"], card["status"]), h2)]

    pos, m, sc = card["position"], card["measurements"], card["scene"]
    port = card.get("occupied_port")
    rows = [
        [t["id"], card["detection_id"]],
        [t["coords"], f"{pos['lat']:.5f}° {t['lat']}, {pos['lon']:.5f}° {t['lon']}"],
        [t["time"], sc.get("acquired_at") or "—"],
        [t["product"], sc.get("product_id") or sc["id"]],
        [t["source"], sc.get("source") or "—"],
        [t["size"], f"≈{m['length_m']:.0f} {t['m']} / ≈{m['width_m']:.0f} {t['m']}"],
        [t["axis"], f"{m['heading_axis_deg']:.0f}° ({t['deg']})"],
        [t["port"], PORT_NAMES.get(port, {}).get(lang, port) if port else t["none"]],
    ]
    if card["ais"].get("mmsi"):
        mm_ = card["ais"]["mmsi"]
        rows.append([t["ais"], f"{names.get(mm_, '')} (MMSI {mm_}), {card['ais']['distance_m']:.0f} {t['m']}"])
    if card["sts_neighbors"]:
        rows.append([t["sts"], ", ".join(f"{names.get(n.get('mmsi'), '') or n['id']} ({n['distance_m']:.0f} {t['m']})"
                                         for n in card["sts_neighbors"])])
    tbl = Table([[Paragraph(a, base), Paragraph(str(b), base)] for a, b in rows], colWidths=[58 * mm, 116 * mm])
    tbl.setStyle(grid)
    tbl.setStyle(TableStyle([("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#F2F2F2"))]))
    s.append(tbl)

    if chip_png:
        s += [Paragraph(t["chip"], h2), Image(io.BytesIO(chip_png), width=70 * mm, height=70 * mm)]

    if card["candidates"]:
        s.append(Paragraph(t["cands"], h2))
        crow = [[Paragraph(x, base) for x in (t["vessel"], t["score"], t["why"])]]
        for c in card["candidates"]:
            crow.append([Paragraph(f"{c.get('name') or '—'}<br/>MMSI {c['mmsi']}", base),
                         Paragraph(f"{c['score']:.2f}", base),
                         Paragraph("<br/>".join(reason_text(r, lang) for r in c["reasons"]), small)])
        ct = Table(crow, colWidths=[44 * mm, 18 * mm, 112 * mm], repeatRows=1)
        ct.setStyle(grid)
        ct.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#F2F2F2"))]))
        s.append(ct)

    s.append(Paragraph(t["repro"], h2))
    s.append(Paragraph(t["repro_text"].format(v=card["algorithm_version"]), small))
    s.append(Paragraph(json.dumps(card.get("processing_params"), ensure_ascii=False), small))
    s.append(Spacer(1, 4))
    s.append(Paragraph(f"{t['chip_hash']}: {card.get('chip_sha256') or '—'}", small))
    s.append(Paragraph(f"{t['card_hash']}: {card['evidence_hash']}", small))
    s.append(Spacer(1, 8))
    s.append(Paragraph(t["note"], small))
    s.append(Paragraph(t["attrib"], small))
    doc.build(s)
    return buf.getvalue()
