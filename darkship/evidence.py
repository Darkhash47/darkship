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
        "doc": "Evidence card", "facts": "Detection", "identity": "AIS identity",
        "name": "Name", "reg_len": "Registry length", "imo": "IMO", "flag": "Flag", "offset": "AIS ↔ radar offset",
        "sim_banner": "SIMULATION — synthetic training data. This card is not evidence.",
        "sim_source": "Synthetic demo data (not a real image)",
        "chip_sim": "Synthetic radar chip, detection in the centre",
        "verify": "How to verify",
        "verify_steps": ["Download the source image from the Copernicus Data Space Ecosystem by its product ID.",
                         "Run DarkShip Detector {v} with the parameters below; the detection appears at the same position.",
                         "Compute SHA-256 of the canonical card JSON (or POST it to /api/verify); it must equal the card hash."],
        "params": "Parameters", "generated": "Generated", "page": "page",
        "sanc_row": "Sanctions lists", "sanc_by_mmsi": " (matched by MMSI only — check IMO)",
        "sanc_labels": {"sanctioned": "Sanctioned", "linked": "Linked to sanctions", "shadow": "Shadow fleet",
                        "detained": "Detained in port", "watch": "Watchlist", "listed": "Listed"},
        "p_cfar": "Ship detection (CFAR)", "p_match": "AIS matching", "p_identify": "Identification",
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
        "doc": "Картка доказів", "facts": "Знахідка", "identity": "Дані AIS",
        "name": "Назва", "reg_len": "Довжина за реєстром", "imo": "IMO", "flag": "Прапор", "offset": "Зсув AIS ↔ радар",
        "sim_banner": "СИМУЛЯЦІЯ — вигадані навчальні дані. Ця картка не є доказом.",
        "sim_source": "Вигадані демо-дані (не реальний знімок)",
        "chip_sim": "Вигаданий фрагмент радарного знімка, знахідка в центрі",
        "verify": "Як перевірити",
        "verify_steps": ["Завантажте вихідний знімок з Copernicus Data Space Ecosystem за його ідентифікатором.",
                         "Запустіть DarkShip Detector {v} з параметрами нижче — знахідка буде в тій самій точці.",
                         "Обчисліть SHA-256 канонічного JSON картки (або надішліть його на /api/verify) — він має збігтися з хешем картки."],
        "params": "Параметри", "generated": "Створено", "page": "стор.",
        "sanc_row": "Санкційні списки", "sanc_by_mmsi": " (збіг лише за MMSI — перевірте IMO)",
        "sanc_labels": {"sanctioned": "Під санкціями", "linked": "Пов’язане із санкціями", "shadow": "Тіньовий флот",
                        "detained": "Затримувалось у порту", "watch": "У списку спостереження", "listed": "У списку"},
        "p_cfar": "Виявлення суден (CFAR)", "p_match": "Зіставлення з AIS", "p_identify": "Ідентифікація",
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


def _chip_figure(chip_png: bytes, pixel_m: float | None, size_px: int = 520) -> bytes:
    """Upscale the chip, add a centre marker and a scale bar."""
    from PIL import Image as PImage, ImageDraw, ImageFont
    im = PImage.open(io.BytesIO(chip_png)).convert("L")
    n = im.width
    im = im.resize((size_px, size_px), PImage.NEAREST).convert("RGB")
    d = ImageDraw.Draw(im)
    c, g, L = size_px // 2, size_px // 14, size_px // 6
    col = (74, 168, 224)
    for a, b in (((c, c - g - L), (c, c - g)), ((c, c + g), (c, c + g + L)),
                 ((c - g - L, c), (c - g, c)), ((c + g, c), (c + g + L, c))):
        d.line([a, b], fill=col, width=3)
    if pixel_m:
        span_m = n * pixel_m
        bar_m = next(v for v in (2000, 1000, 500, 200, 100, 50) if v <= span_m * 0.4)
        bar_px = round(bar_m / span_m * size_px)
        x0, y0 = 18, size_px - 26
        d.rectangle([x0 - 8, y0 - 22, x0 + bar_px + 8, y0 + 12], fill=(11, 15, 20))
        d.rectangle([x0, y0, x0 + bar_px, y0 + 5], fill=(228, 233, 239))
        try:
            f = ImageFont.truetype(str(FONT_DIR / "DejaVuSans.ttf"), 15)
        except OSError:
            f = None
        label = f"{bar_m // 1000} km" if bar_m >= 1000 else f"{bar_m} m"
        d.text((x0, y0 - 20), label, fill=(228, 233, 239), font=f)
    out = io.BytesIO()
    im.save(out, "PNG")
    return out.getvalue()


def _fmt_time(iso: str | None) -> str:
    return (iso or "—").replace("T", " ").replace("Z", " UTC")


def _sanc_text(x: dict, t: dict) -> str:
    labels = ", ".join(t["sanc_labels"].get(l, l) for l in x["labels"])
    src = ", ".join(x["sources"]) + (" …" if x["n_sources"] > len(x["sources"]) else "")
    how = t["sanc_by_mmsi"] if x["match"] == "mmsi" else ""
    return f"<font color='#C62B3D'><b>⚠ {labels}</b></font> — {src}{how}"


def render_pdf(card: dict, chip_png: bytes | None, vessel_names: dict[str, str] | None = None,
               lang: str = "en", vessels: dict[str, dict] | None = None, pixel_m: float | None = None,
               listed: dict[str, dict] | None = None) -> bytes:
    from datetime import datetime, timezone

    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import Image, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    _fonts()
    t = TEXT.get(lang, TEXT["en"])
    listed = listed or {}
    names = vessel_names or {}
    vessels = vessels or {}
    INK, MUTED, LINE, DARKBG = (colors.HexColor(x) for x in ("#111418", "#5f6b78", "#d5dbe1", "#0b0f14"))
    STATUS = {"dark": "#d93448", "matched": "#1f9d6e", "detected": "#2b86c2", "spoof": "#d08a1c"}
    scol = colors.HexColor(STATUS.get(card["status"], "#2b86c2"))
    sc, pos, m = card["scene"], card["position"], card["measurements"]
    synthetic = sc["id"].startswith("DEMO") or "SYNTHETIC" in (sc.get("product_id") or "")

    base = ParagraphStyle("b", fontName="DejaVu", fontSize=9, leading=12.5, textColor=INK)
    key = ParagraphStyle("k", parent=base, fontSize=7.5, leading=10, textColor=MUTED)
    mono = ParagraphStyle("m", parent=base, fontName="Courier", fontSize=8.5, leading=11)
    small = ParagraphStyle("s", parent=base, fontSize=7.8, leading=10.5, textColor=MUTED)
    h2 = ParagraphStyle("h2", parent=base, fontName="DejaVu-Bold", fontSize=8, leading=11, textColor=MUTED,
                        spaceBefore=8, spaceAfter=3)
    status_st = ParagraphStyle("st", parent=base, fontName="DejaVu-Bold", fontSize=13, leading=17, textColor=scol)
    generated = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")

    def frame(cv, doc):
        W, H = A4
        cv.saveState()
        cv.setFillColor(DARKBG)
        cv.rect(0, H - 22 * mm, W, 22 * mm, stroke=0, fill=1)
        cv.setFillColor(colors.white)
        cv.setFont("DejaVu-Bold", 11)
        cv.drawString(18 * mm, H - 12 * mm, "DARKSHIP DETECTOR")
        cv.setFillColor(colors.HexColor("#8a96a3"))
        cv.setFont("DejaVu", 8.5)
        cv.drawString(18 * mm, H - 17 * mm, t["doc"].upper() + "  ·  Copernicus Sentinel-1 × AIS")
        cv.setFillColor(colors.white)
        cv.setFont("Courier", 9)
        cv.drawRightString(W - 18 * mm, H - 12 * mm, card["detection_id"])
        cv.setFillColor(colors.HexColor("#8a96a3"))
        cv.setFont("DejaVu", 7.5)
        cv.drawRightString(W - 18 * mm, H - 17 * mm, f"{t['generated']} {generated}")
        cv.setStrokeColor(LINE)
        cv.line(18 * mm, 12 * mm, W - 18 * mm, 12 * mm)
        cv.setFillColor(MUTED)
        cv.setFont("DejaVu", 7)
        cv.drawString(18 * mm, 8 * mm, t["attrib"])
        cv.drawRightString(W - 18 * mm, 8 * mm, f"{t['page']} {doc.page}")
        if synthetic:
            cv.setFillColor(colors.Color(0.85, 0.2, 0.28, alpha=0.06))
            cv.setFont("DejaVu-Bold", 70)
            cv.translate(W / 2, H / 2)
            cv.rotate(35)
            cv.drawCentredString(0, 0, "SIMULATION")
        cv.restoreState()

    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=28 * mm,
                            bottomMargin=18 * mm, title=f"DarkShip Detector — {card['detection_id']}")
    W = A4[0] - 36 * mm
    s = []
    if synthetic:
        b = Table([[Paragraph(t["sim_banner"], ParagraphStyle("sb", parent=base, fontName="DejaVu-Bold",
                                                              textColor=colors.HexColor("#b3263a")))]], colWidths=[W])
        b.setStyle(TableStyle([("BOX", (0, 0), (-1, -1), 0.8, colors.HexColor("#d93448")),
                               ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#fdf0f2")),
                               ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 6)]))
        s += [b, Spacer(1, 8)]

    st = Table([["", Paragraph(t["status"].get(card["status"], card["status"]), status_st)]], colWidths=[3, W - 3])
    st.setStyle(TableStyle([("BACKGROUND", (0, 0), (0, 0), scol), ("LEFTPADDING", (1, 0), (1, 0), 10),
                            ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4)]))
    s += [st, Spacer(1, 3)]
    if card["status"] == "dark":
        s.append(Paragraph(t["note"], small))
    s.append(Spacer(1, 8))

    port = card.get("occupied_port")
    facts = [
        (t["coords"], f"{pos['lat']:.5f}° {t['lat']}<br/>{pos['lon']:.5f}° {t['lon']}"),
        (t["time"], _fmt_time(sc.get("acquired_at"))),
        (t["size"], f"≈{m['length_m']:.0f} / ≈{m['width_m']:.0f} {t['m']}"),
        (t["axis"], f"{m['heading_axis_deg']:.0f}°  ({t['deg']})"),
        (t["port"], PORT_NAMES.get(port, {}).get(lang, port) if port else t["none"]),
        (t["product"], f"<font name='Courier' size='7.5'>{sc.get('product_id') or sc['id']}</font>"),
        (t["source"], t["sim_source"] if synthetic else (sc.get("source") or "—")),
    ]
    if card["sts_neighbors"]:
        facts.append((t["sts"], "<br/>".join(f"{names.get(n.get('mmsi'), '') or n['id']} · {n['distance_m']:.0f} {t['m']}"
                                             for n in card["sts_neighbors"])))
    ft = Table([[Paragraph(a.upper(), key), Paragraph(str(b), base)] for a, b in facts],
               colWidths=[34 * mm, W - 64 * mm - 34 * mm - 6 * mm])
    ft.setStyle(TableStyle([("LINEBELOW", (0, 0), (-1, -1), 0.4, LINE), ("VALIGN", (0, 0), (-1, -1), "TOP"),
                            ("LEFTPADDING", (0, 0), (-1, -1), 0), ("TOPPADDING", (0, 0), (-1, -1), 4),
                            ("BOTTOMPADDING", (0, 0), (-1, -1), 4)]))
    left = []
    if chip_png:
        fig = Image(io.BytesIO(_chip_figure(chip_png, pixel_m)), width=64 * mm, height=64 * mm)
        left = [fig, Spacer(1, 3), Paragraph(t["chip_sim"] if synthetic else t["chip"], small)]
    top = Table([[left, "", ft]], colWidths=[64 * mm, 6 * mm, W - 70 * mm])
    top.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0),
                             ("RIGHTPADDING", (0, 0), (-1, -1), 0)]))
    s.append(top)

    if card["ais"].get("mmsi"):
        mmsi = card["ais"]["mmsi"]
        v = vessels.get(mmsi, {})
        rows = [(t["name"], v.get("name") or names.get(mmsi) or "—"), ("MMSI", mmsi)]
        if v.get("imo") not in (None, "", "—", "0", 0):
            rows.append((t["imo"], v["imo"]))
        if v.get("flag") not in (None, "", "—"):
            rows.append((t["flag"], v["flag"]))
        if v.get("length_m"):
            rows.append((t["reg_len"], f"{v['length_m']:.0f} {t['m']}"))
        rows.append((t["offset"], f"{card['ais']['distance_m']:.0f} {t['m']}"))
        if listed.get(mmsi):
            rows.append((t["sanc_row"], _sanc_text(listed[mmsi], t)))
        s.append(Paragraph(t["identity"].upper(), h2))
        it = Table([[Paragraph(a.upper(), key), Paragraph(str(b), base)] for a, b in rows], colWidths=[40 * mm, W - 40 * mm])
        it.setStyle(TableStyle([("LINEBELOW", (0, 0), (-1, -1), 0.4, LINE), ("LEFTPADDING", (0, 0), (-1, -1), 0),
                                ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3)]))
        s.append(it)

    if card["candidates"]:
        s.append(Paragraph(t["cands"].upper(), h2))
        hdr = ParagraphStyle("hd", parent=key)
        crow = [[Paragraph("#", hdr), Paragraph(t["vessel"].upper(), hdr), Paragraph(t["score"].upper(), hdr),
                 Paragraph(t["why"].upper(), hdr)]]
        for k, c in enumerate(card["candidates"], 1):
            crow.append([Paragraph(str(k), base),
                         Paragraph(f"<b>{c.get('name') or '—'}</b><br/><font name='Courier' size='7.5'>MMSI {c['mmsi']}</font>"
                                   + (f"<br/>{_sanc_text(listed[c['mmsi']], t)}" if listed.get(c["mmsi"]) else ""), base),
                         Paragraph(f"<font name='Courier'>{c['score']:.2f}</font>", base),
                         Paragraph("<br/>".join("· " + reason_text(r, lang) for r in c["reasons"]), small)])
        ct = Table(crow, colWidths=[7 * mm, 42 * mm, 16 * mm, W - 65 * mm], repeatRows=1)
        ct.setStyle(TableStyle([("LINEBELOW", (0, 0), (-1, -1), 0.4, LINE), ("LINEBELOW", (0, 0), (-1, 0), 0.8, INK),
                                ("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 2),
                                ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4)]))
        s.append(ct)

    s.append(Paragraph(t["verify"].upper(), h2))
    for k, step in enumerate(t["verify_steps"], 1):
        s.append(Paragraph(f"{k}.  " + step.format(v=card["algorithm_version"]), base))
    s.append(Spacer(1, 6))
    hashes = Table([[Paragraph(t["card_hash"].upper(), key), Paragraph(card["evidence_hash"], mono)],
                    [Paragraph(t["chip_hash"].upper(), key), Paragraph(card.get("chip_sha256") or "—", mono)]],
                   colWidths=[40 * mm, W - 40 * mm])
    hashes.setStyle(TableStyle([("BOX", (0, 0), (-1, -1), 0.6, INK), ("LINEBELOW", (0, 0), (-1, 0), 0.4, LINE),
                                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("TOPPADDING", (0, 0), (-1, -1), 5),
                                ("BOTTOMPADDING", (0, 0), (-1, -1), 5)]))
    s.append(hashes)

    pp = card.get("processing_params") or {}
    labels = {"cfar": t["p_cfar"], "match": t["p_match"], "identify": t["p_identify"]}
    prow = []
    for grp, vals in pp.items():
        if isinstance(vals, dict):
            txt = "   ".join(f"{k}={v:g}" if isinstance(v, (int, float)) else f"{k}={v}" for k, v in vals.items())
            prow.append([Paragraph(labels.get(grp, grp).upper(), key), Paragraph(txt, ParagraphStyle("pm", parent=mono, fontSize=7, leading=9.5))])
    if prow:
        s.append(Paragraph(t["params"].upper(), h2))
        ptab = Table(prow, colWidths=[40 * mm, W - 40 * mm])
        ptab.setStyle(TableStyle([("LINEBELOW", (0, 0), (-1, -1), 0.4, LINE), ("VALIGN", (0, 0), (-1, -1), "TOP"),
                                  ("LEFTPADDING", (0, 0), (-1, -1), 0)]))
        s.append(ptab)
    doc.build(s, onFirstPage=frame, onLaterPages=frame)
    return buf.getvalue()
