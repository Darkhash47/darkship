"use strict";

const I18N = {
  en: {
    scene: "Image", overlay: "Image layer",
    map_s2: "Satellite · Copernicus Sentinel-2", map_esri: "Satellite · high-res (Esri)", map_osm: "Map · OpenStreetMap",
    map_labels: "Place names", legend: "Legend", footprint: "Sentinel-1 radar",
    det_title: "Ship", status_detected: "AIS not checked", legend_det: "Ship (no AIS data)",
    sanc_tag: "Sanctions list", sanc_tag_cand: "Listed candidate",
    sanc_by_mmsi: "matched by MMSI only — check the IMO",
    sanc_labels: { sanctioned: "Sanctioned", linked: "Linked to sanctions", shadow: "Shadow fleet", detained: "Detained in port", watch: "Watchlist", listed: "Listed" },
    sanc_vessel_note: "This vessel is on sanctions or shadow-fleet lists (OpenSanctions). A lead to check, not a verdict.",
    sanc_cand_note: "One of the possible identities is on sanctions or shadow-fleet lists. A lead to check, not a verdict.",
    ais_layer: "AIS record", ais_recorded: "Recorded AIS", ais_none: "No AIS recorded yet", kn: "kn",
    photo_none: "No free-licence photo of this ship (Wikimedia Commons, by IMO).", photo_no_imo: "No IMO in AIS — photo search needs it.",
    photo_src: "Photo", photo_page: "source",
    ais_history: "AIS history", pill_ais: "AIS record", flag_mid: "Flag (by MMSI)", last_pos: "Last position",
    last_seen: "Last signal (UTC)", speed_course: "Speed · course", ais_period: "Recorded (UTC)",
    ais_points: "Positions · distance", nm: "nm", min: "min", radar_seen: "Seen on radar",
    radar_never: "Not seen on any processed radar image yet.", as_candidate: "Possible identity of a dark ship",
    ais_gaps: "AIS gaps (over 30 min)", no_gaps: "No gaps: the transponder reported steadily.",
    gaps_note: "A gap is a period with no AIS signal. It may be poor reception, or the transponder was switched off.",
    tiles: "tiles", naval_tag: "Naval base", ship_n: "Ship",
    naval_note: "Main base of Russia's Black Sea Fleet. Warships are not required to transmit AIS, so silence here is not suspicious by itself.",
    unknown_note: "Identity unknown: no AIS for this image. With AIS loaded, the card shows the vessel's name, IMO and flag, or a shortlist of possible identities.",
    lookup: "Vessel info", sanctions: "Sanctions check", cluster: (n) => `${n} ships — zoom in`,
    imo: "IMO", flag: "Flag",
    sim_label: "Simulation · synthetic radar",
    demo_note: "Simulation for training: the radar image and vessels are synthetic. Real results are in the Sentinel-1 images above in the list.",
    no_ais_note: "No AIS coverage for this image (not loaded, or no AIS receivers in this area): ships are detected, but dark vessels cannot be determined.",
    stat_ships: "ships", stat_dark: "dark", stat_spoof: "spoofing",
    tab_dark: "Dark", tab_spoof: "Spoofing", tab_matched: "AIS", tab_all: "All",
    legend_ok: "AIS matched", legend_dark: "Dark — no AIS", legend_spoof: "AIS position, nothing on image",
    legend_sts: "Ships alongside", legend_ais: "AIS record (last position, not radar)",
    back: "← Back", dark_title: "Dark vessel",
    status_dark: "On the image, no AIS", status_matched: "AIS matched",
    status_spoof: "AIS reports a vessel here, the image shows none",
    chip: "Sentinel-1 chip", pos: "Position", time: "Image time (UTC)", length: "Length (image)",
    axis: "Hull axis", port: "Occupied port", vessel: "Vessel", reg_len: "Length (registry)",
    ais_off: "Offset from AIS", alongside: "Alongside", cands: "Possible identities",
    no_cands: "No matching vessels.", spoof_kind: "AIS reported a false position",
    evidence: "Evidence", pdf: "PDF", json: "JSON", verify: "Verify",
    verify_ok: "✓ Unchanged, matches the registry", verify_bad: "✗ Modified",
    claimed: "AIS position", nearest: "Nearest ship on image", none: "—",
    spoof_note: "A ship this size would be visible on the image.",
    empty: "Nothing here.", no_scenes: "No processed images. Run: python scripts/make_demo.py",
    load_error: "Loading error", n_cands: (n) => `${n} candidates`,
    km: "km", m: "m", lat: "N", lon: "E",
    r_spoof_claim: () => "At image time its AIS reported a position where the image shows empty sea",
    r_length: (r) => `Length on image ≈${r.image_m} m, registry ${r.registry_m} m`,
    r_length_unknown: (r) => `Length on image ≈${r.image_m} m, registry length unknown`,
    r_silent_before: (r) => `Silent ${r.hours} h before the image, ${r.nm} NM from last fix (needs ${r.speed_kn} kn, max ${r.max_kn} kn)`,
    r_reappeared: (r) => `Back on AIS ${r.hours} h later, ${r.nm} NM away (needs ${r.speed_kn} kn)`,
    navalPorts: ["sevastopol"],
    ports: { sevastopol: "Sevastopol", feodosia: "Feodosia", kerch: "Kerch", berdiansk: "Berdiansk",
             mariupol: "Mariupol", skadovsk: "Skadovsk" },
  },
  uk: {
    scene: "Знімок", overlay: "Шар знімка",
    map_s2: "Супутник · Copernicus Sentinel-2", map_esri: "Супутник · детальний (Esri)", map_osm: "Карта · OpenStreetMap",
    map_labels: "Назви місць", legend: "Умовні позначення", footprint: "Радар Sentinel-1",
    det_title: "Судно", status_detected: "AIS не перевірявся", legend_det: "Судно (без даних AIS)",
    sanc_tag: "Санкційний список", sanc_tag_cand: "Кандидат у списку",
    sanc_by_mmsi: "збіг лише за MMSI — перевірте IMO",
    sanc_labels: { sanctioned: "Під санкціями", linked: "Пов’язане із санкціями", shadow: "Тіньовий флот", detained: "Затримувалось у порту", watch: "У списку спостереження", listed: "У списку" },
    sanc_vessel_note: "Це судно є в санкційних списках або списках тіньового флоту (OpenSanctions). Це підстава для перевірки, а не вирок.",
    sanc_cand_note: "Одне з можливих суден є в санкційних списках або списках тіньового флоту. Це підстава для перевірки, а не вирок.",
    ais_layer: "Запис AIS", ais_recorded: "Записаний AIS", ais_none: "AIS ще не записано", kn: "вуз.",
    photo_none: "Вільного фото цього судна немає (Wikimedia Commons, за IMO).", photo_no_imo: "AIS не передав IMO, без нього фото не знайти.",
    photo_src: "Фото", photo_page: "джерело",
    ais_history: "Історія AIS", pill_ais: "Запис AIS", flag_mid: "Прапор (за MMSI)", last_pos: "Остання позиція",
    last_seen: "Останній сигнал (UTC)", speed_course: "Швидкість · курс", ais_period: "Записано (UTC)",
    ais_points: "Позицій · пройдено", nm: "миль", min: "хв", radar_seen: "Помічене радаром",
    radar_never: "На оброблених радарних знімках поки не траплялося.", as_candidate: "Можливе ім'я «темного» судна",
    ais_gaps: "Пропуски AIS (понад 30 хв)", no_gaps: "Пропусків немає: транспондер передавав рівно.",
    gaps_note: "Пропуск — це час без сигналу AIS. Причина може бути в слабкому прийомі або у вимкненому транспондері.",
    tiles: "фрагм.", naval_tag: "Військова база", ship_n: "Судно",
    naval_note: "Головна база Чорноморського флоту РФ. Військові кораблі не зобов'язані вмикати AIS, тому їхнє «мовчання» тут саме по собі не є ознакою порушення.",
    unknown_note: "Судно не впізнане: для цього знімка немає AIS. З AIS картка показує назву, IMO і прапор або список можливих суден.",
    lookup: "Дані судна", sanctions: "Перевірка санкцій", cluster: (n) => `${n} суден — наблизьте`,
    imo: "IMO", flag: "Прапор",
    sim_label: "Симуляція · вигаданий радар",
    demo_note: "Симуляція для навчання: радарний знімок і судна вигадані. Реальні результати — у знімках Sentinel-1 вище у списку.",
    no_ais_note: "Для цього знімка немає покриття AIS (не завантажено або в районі немає приймачів): судна виявлені, але «темні» визначити неможливо.",
    stat_ships: "суден", stat_dark: "«темних»", stat_spoof: "підмін AIS",
    tab_dark: "«Темні»", tab_spoof: "Підміна", tab_matched: "З AIS", tab_all: "Усі",
    legend_ok: "Збіг з AIS", legend_dark: "«Темне» — без AIS", legend_spoof: "Позиція AIS, на знімку порожньо",
    legend_sts: "Судна борт до борту", legend_ais: "Запис AIS (остання позиція, не радар)",
    back: "← Назад", dark_title: "«Темне» судно",
    status_dark: "Є на знімку, AIS мовчить", status_matched: "Збіг з AIS",
    status_spoof: "AIS повідомляє тут судно, на знімку порожньо",
    chip: "Фрагмент Sentinel-1", pos: "Координати", time: "Час знімка (UTC)", length: "Довжина (знімок)",
    axis: "Вісь корпусу", port: "Окупований порт", vessel: "Судно", reg_len: "Довжина (реєстр)",
    ais_off: "Відхилення від AIS", alongside: "Борт до борту", cands: "Можливі судна",
    no_cands: "Відповідних суден немає.", spoof_kind: "AIS передавав хибну позицію",
    evidence: "Докази", pdf: "PDF", json: "JSON", verify: "Перевірити",
    verify_ok: "✓ Не змінювалась, збігається з реєстром", verify_bad: "✗ Змінена",
    claimed: "Позиція за AIS", nearest: "Найближче судно на знімку", none: "—",
    spoof_note: "Судно такого розміру було б видно на знімку.",
    empty: "Тут нічого немає.", no_scenes: "Немає оброблених знімків. Запустіть: python scripts/make_demo.py",
    load_error: "Помилка завантаження", n_cands: (n) => `кандидатів: ${n}`,
    km: "км", m: "м", lat: "пн. ш.", lon: "сх. д.",
    r_spoof_claim: () => "У момент знімка AIS судна вказував точку, де на знімку порожньо",
    r_length: (r) => `Довжина на знімку ≈${r.image_m} м, за реєстром ${r.registry_m} м`,
    r_length_unknown: (r) => `Довжина на знімку ≈${r.image_m} м, у реєстрі невідома`,
    r_silent_before: (r) => `Мовчав ${r.hours} год до знімка, ${r.nm} мор. миль від останньої точки (потрібно ${r.speed_kn} вуз., максимум ${r.max_kn} вуз.)`,
    r_reappeared: (r) => `З'явився в AIS через ${r.hours} год, за ${r.nm} мор. миль (потрібно ${r.speed_kn} вуз.)`,
    navalPorts: ["sevastopol"],
    ports: { sevastopol: "Севастополь", feodosia: "Феодосія", kerch: "Керч", berdiansk: "Бердянськ",
             mariupol: "Маріуполь", skadovsk: "Скадовськ" },
  },
};

let LANG = "en";
try { LANG = localStorage.getItem("darkship.lang") || "en"; } catch (e) { /* storage unavailable */ }
if (!I18N[LANG]) LANG = "en";

function t(key, ...args) {
  const v = I18N[LANG][key] ?? I18N.en[key] ?? key;
  return typeof v === "function" ? v(...args) : v;
}

function reasonText(r) {
  const f = I18N[LANG]["r_" + r.code];
  return f ? f(r) : r.code;
}

function portName(key) { return key ? (I18N[LANG].ports[key] || key) : t("none"); }

function setLang(lang) {
  LANG = I18N[lang] ? lang : "en";
  try { localStorage.setItem("darkship.lang", LANG); } catch (e) { /* storage unavailable */ }
  document.documentElement.lang = LANG;
  document.querySelectorAll("[data-i18n]").forEach((el) => { el.textContent = t(el.dataset.i18n); });
  document.querySelectorAll("[data-lang]").forEach((b) => b.classList.toggle("active", b.dataset.lang === LANG));
}
