"use strict";

const COLORS = { matched: "#3ddc97", dark: "#ff4d5e", spoof: "#ffb020", detected: "#4cc2ff", accent: "#4cc2ff" };
const NAVAL = new Set(["sevastopol"]);

const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) =>
  ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const coord = (lat, lon) => `${lat.toFixed(4)}° ${t("lat")}, ${lon.toFixed(4)}° ${t("lon")}`;
const api = (p) => fetch(p).then((r) => { if (!r.ok) throw new Error(r.status); return r.json(); });
const enc = encodeURIComponent;
const $ = (id) => document.getElementById(id);
const fmtTime = (iso) => (iso || "").replace("T", " ").replace(/:\d\dZ$/, " UTC");
let numById = {};
const shortId = (id) => "#" + String(numById[id] ?? String(id).split("-").pop()).padStart(3, "0");
const passKey = (id) => (String(id).match(/^(S1-\d{8}T\d{6})-/) || [null, id])[1];

/* ---------- map ---------- */
const map = L.map("map", { maxZoom: 18, zoomControl: true }).setView([44.6, 33.4], 9);
const BASEMAPS = {
  esri: L.tileLayer("https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}", {
    maxNativeZoom: 18, maxZoom: 18, className: "basemap-esri", attribution: "Imagery © Esri, Maxar, Earthstar Geographics",
  }),
  s2: L.tileLayer("https://tiles.maps.eox.at/wmts/1.0.0/s2cloudless-2024_3857/default/g/{z}/{y}/{x}.jpg", {
    maxNativeZoom: 14, maxZoom: 18, className: "basemap-s2",
    attribution: 'Sentinel-2 cloudless 2024 — <a href="https://cloudless.eox.at">EOX</a> (Contains modified Copernicus Sentinel data 2024)',
  }),
  osm: L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
    maxZoom: 18, attribution: '© <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>',
  }),
};
const LABELS = L.tileLayer("https://tiles.maps.eox.at/wmts/1.0.0/overlay_bright_3857/default/g/{z}/{y}/{x}.png", {
  maxNativeZoom: 16, maxZoom: 18, pane: "overlayPane", attribution: "Labels © OpenStreetMap contributors, EOX",
});
let basemap = "s2";
BASEMAPS.s2.addTo(map);
// Own pane for the radar so it can blend with the base map (Leaflet's overlay pane is an isolated layer).
map.createPane("radar");
map.getPane("radar").style.zIndex = 350;
map.getPane("radar").classList.add("radar-pane");
map.attributionControl.setPrefix(false);
map.attributionControl.addAttribution("Radar: Contains modified Copernicus Sentinel-1 data");

let layerControl = null;
function buildLayerControl() {
  if (layerControl) map.removeControl(layerControl);
  layerControl = L.control.layers(
    { [t("map_s2")]: BASEMAPS.s2, [t("map_esri")]: BASEMAPS.esri, [t("map_osm")]: BASEMAPS.osm },
    { [t("map_labels")]: LABELS }, { position: "topright", collapsed: true },
  ).addTo(map);
}
map.on("baselayerchange", (e) => {
  basemap = Object.keys(BASEMAPS).find((k) => BASEMAPS[k] === e.layer) || "s2";
  styleOverlay();
});

let overlays = [];
let groups = {};
const layer = L.layerGroup().addTo(map);
let scene = null;
let filter = "dark";
let current = null;            // {type: "det"|"spoof", id}
const markers = {};

function styleOverlay() {
  // On satellite imagery the black sea blends away and only bright ships glow; on a light street map invert the blend.
  map.getPane("radar").classList.toggle("radar-light", basemap === "osm");
}

function iconSize(d) {
  const z = map.getZoom();
  const base = z <= 9 ? 11 : z <= 11 ? 15 : z <= 13 ? 20 : 26;
  return Math.round(base + Math.min(8, d.length_m / 60));
}

function shipIcon(d, selected) {
  const size = iconSize(d);
  const w = size * 0.36;
  const svg = `<svg width="${size}" height="${size}" viewBox="${-size / 2} ${-size / 2} ${size} ${size}">
    <path d="M0 ${-size / 2} L${w / 2} ${-size / 4} L${w / 2} ${size / 2} L${-w / 2} ${size / 2} L${-w / 2} ${-size / 4} Z"
      fill="${COLORS[d.status]}" stroke="#0b0f14" stroke-width="1" transform="rotate(${d.heading_deg || 0})"/></svg>`;
  return L.divIcon({
    className: `ship-icon ${d.status}${selected ? " sel" : ""}`, iconSize: [34, 34], iconAnchor: [17, 17],
    html: `${selected ? '<span class="halo"></span>' : ""}${d.status === "dark" ? '<span class="pulse"></span>' : ""}<span class="hull">${svg}</span>`,
  });
}

function clusterIcon(items) {
  const n = items.length;
  const dark = items.some((d) => d.status === "dark");
  const det = items.every((d) => d.status === "detected");
  const cls = dark ? "dark" : det ? "detected" : "matched";
  const size = n < 5 ? 30 : n < 15 ? 36 : 42;
  return L.divIcon({ className: `cluster-icon ${cls}`, iconSize: [size, size], iconAnchor: [size / 2, size / 2],
    html: `<div>${n}</div>` });
}

/* ---------- data ---------- */
async function loadScenes() {
  const scenes = await api("/api/scenes");
  groups = {};
  const order = [];
  for (const s of scenes) {
    const k = passKey(s.id);
    if (!groups[k]) { groups[k] = { key: k, ids: [], name: s.name.replace(/ · \d+\/\d+$/, "") }; order.push(k); }
    groups[k].ids.push(s.id);
  }
  // Real satellite passes first (newest first), the synthetic demo last.
  const isDemo = (k) => k.startsWith("DEMO");
  order.sort((a, b) => isDemo(a) - isDemo(b) || (b > a ? 1 : -1));
  const sel = $("scene");
  sel.innerHTML = order.map((k) => {
    const g = groups[k];
    return `<option value="${esc(k)}">${esc(g.name)}${g.ids.length > 1 ? ` · ${g.ids.length} ${t("tiles")}` : ""}</option>`;
  }).join("");
  if (!scenes.length) { $("list").innerHTML = `<div class="empty">${t("no_scenes")}</div>`; return; }
  sel.onchange = () => loadScene(sel.value);
  await loadScene(order[0]);
}

async function loadScene(key) {
  const ids = (groups[key] || { ids: [key] }).ids.slice().sort();
  const parts = await Promise.all(ids.map((id) => api(`/api/scenes/${enc(id)}`)));
  scene = {
    id: key, tiles: parts.map((p) => ({ id: p.id, bbox: p.bbox })), acquired_at: parts[0].acquired_at,
    bbox: [Math.min(...parts.map((p) => p.bbox[0])), Math.min(...parts.map((p) => p.bbox[1])),
           Math.max(...parts.map((p) => p.bbox[2])), Math.max(...parts.map((p) => p.bbox[3]))],
    detections: parts.flatMap((p) => p.detections), spoof: parts.flatMap((p) => p.spoof),
    n_detections: parts.reduce((a, p) => a + p.n_detections, 0), n_dark: parts.reduce((a, p) => a + p.n_dark, 0),
    n_spoof: parts.reduce((a, p) => a + p.n_spoof, 0),
  };
  numById = {};
  scene.detections.forEach((d, i) => { numById[d.id] = i + 1; });
  for (const o of overlays) map.removeLayer(o);
  overlays = scene.tiles.map((tl) => {
    const [x0, y0, x1, y1] = tl.bbox;
    const o = L.imageOverlay(`/api/scenes/${enc(tl.id)}/preview.png`, [[y0, x0], [y1, x1]],
      { opacity: +$("opacity").value, className: "radar-overlay", pane: "radar" }).addTo(map);
    return o;
  });
  const [lonMin, latMin, lonMax, latMax] = scene.bbox;
  map.fitBounds([[latMin, lonMin], [latMax, lonMax]], { padding: [30, 30] });
  current = null;
  scene.noAis = scene.detections.length > 0 && scene.detections.every((d) => d.status === "detected");
  $("lg-det").hidden = !scene.noAis;
  setFilter(scene.noAis ? "all" : "dark");
  renderAll();
}

function renderAll() {
  if (!scene) return;
  renderStats();
  renderMap();
  renderList();
  if (current) (current.type === "spoof" ? openSpoof : openDetection)(current.id, false);
  else showList();
}

function renderStats() {
  const matched = scene.detections.filter((d) => d.status === "matched").length;
  $("stats").innerHTML = `
    <div class="stat"><b>${scene.n_detections}</b><span>${t("stat_ships")}</span></div>
    <div class="stat dark"><b>${scene.n_dark}</b><span>${t("stat_dark")}</span></div>
    <div class="stat spoof"><b>${scene.n_spoof}</b><span>${t("stat_spoof")}</span></div>`;
  $("cnt-dark").textContent = scene.n_dark;
  $("cnt-spoof").textContent = scene.n_spoof;
  $("cnt-ok").textContent = matched;
}

function renderMap() {
  layer.clearLayers();
  const [lonMin, latMin, lonMax, latMax] = scene.bbox;
  for (const tl of scene.tiles) {
    const [x0, y0, x1, y1] = tl.bbox;
    L.rectangle([[y0, x0], [y1, x1]], { color: COLORS.accent, weight: 1, dashArray: "5 6", fill: false, interactive: false }).addTo(layer);
  }
  L.marker([latMax, lonMin], {
    interactive: false, icon: L.divIcon({ className: "footprint-label", iconSize: null, iconAnchor: [0, 30],
      html: `<div>${scene.id.startsWith("DEMO") ? t("sim_label") : t("footprint") + " · " + esc(fmtTime(scene.acquired_at))}</div>` }),
  }).addTo(layer);

  const byId = Object.fromEntries(scene.detections.map((d) => [d.id, d]));
  const z = map.getZoom();
  // Group ships that would overlap on screen at low zoom.
  const groups = [];
  const radius = z >= 13 ? 0 : 26;
  for (const d of scene.detections) {
    const p = map.latLngToLayerPoint([d.lat, d.lon]);
    const g = radius && groups.find((g) => g.p.distanceTo(p) < radius);
    if (g) g.items.push(d); else groups.push({ p, items: [d] });
  }
  for (const g of groups) {
    if (g.items.length === 1 || (current && g.items.some((d) => d.id === current.id))) continue;
    const lat = g.items.reduce((a, d) => a + d.lat, 0) / g.items.length;
    const lon = g.items.reduce((a, d) => a + d.lon, 0) / g.items.length;
    const m = L.marker([lat, lon], { icon: clusterIcon(g.items), zIndexOffset: 400 }).addTo(layer);
    m.bindTooltip(t("cluster", g.items.length), { direction: "top", offset: [0, -16] });
    m.on("click", () => map.fitBounds(L.latLngBounds(g.items.map((d) => [d.lat, d.lon])).pad(0.6), { maxZoom: 15 }));
    g.clustered = true;
  }
  const visible = groups.flatMap((g) => (g.clustered ? [] : g.items));

  for (const d of visible) {
    for (const n of d.status === "dark" ? d.sts_neighbors || [] : []) {
      const o = byId[n.id];
      if (o) L.polyline([[d.lat, d.lon], [o.lat, o.lon]], { color: COLORS.dark, dashArray: "4 4", weight: 2 }).addTo(layer);
    }
  }
  for (const d of visible) {
    const sel = current && current.id === d.id;
    const m = L.marker([d.lat, d.lon], { icon: shipIcon(d, sel), zIndexOffset: d.status === "dark" ? 500 : 0 }).addTo(layer);
    m.bindTooltip(`${titleFor(d)} · ≈${Math.round(d.length_m)} ${t("m")}`, { direction: "top", offset: [0, -12] });
    m.on("click", () => openDetection(d.id));
    markers[d.id] = m;
  }
  for (const s of scene.spoof) {
    const m = L.marker([s.claimed_lat, s.claimed_lon], {
      icon: L.divIcon({ className: "spoof-icon", iconSize: [26, 26], iconAnchor: [13, 13], html: "<div>?</div>" }),
    }).addTo(layer);
    m.bindTooltip(`AIS: ${esc(s.name || s.mmsi)}`, { direction: "top", offset: [0, -12] });
    m.on("click", () => openSpoof(s.id));
    markers[s.id] = m;
  }
}
map.on("zoomend", () => scene && renderMap());

function titleFor(d) {
  if (d.status === "dark") return `${t("dark_title")} ${shortId(d.id)}`;
  if (d.status === "detected") return `${t("ship_n")} ${shortId(d.id)}`;
  return esc(d.vessel_name || "MMSI " + d.mmsi);
}

/* ---------- list ---------- */
function renderList() {
  const dark = scene.detections.filter((d) => d.status === "dark");
  const ok = scene.detections.filter((d) => d.status === "matched");
  const det = scene.detections.filter((d) => d.status === "detected");
  const detHtml = (d) => {
    const naval = NAVAL.has(d.occupied_port);
    const tags = [
      d.occupied_port ? `<span class="tag ${naval ? "naval" : "port"}">⚓ ${esc(portName(d.occupied_port))}${naval ? " · " + t("naval_tag") : ""}</span>` : "",
      (d.sts_neighbors || []).length ? `<span class="tag sts">⇄ ${t("alongside")}</span>` : "",
      d.status === "dark" ? `<span class="tag cands">${t("n_cands", d.n_candidates)}</span>` : "",
    ].join("");
    return `<div class="item ${d.status}" data-id="${esc(d.id)}" data-kind="det">
      <div class="row1"><span class="name">${titleFor(d)}</span>
      <span class="len">≈${Math.round(d.length_m)} ${t("m")}</span></div>
      <div class="meta">${coord(d.lat, d.lon)}</div>${tags ? `<div class="tags">${tags}</div>` : ""}</div>`;
  };
  const spoofHtml = (s) => `<div class="item spoof" data-id="${esc(s.id)}" data-kind="spoof">
      <div class="row1"><span class="name">${esc(s.name || "MMSI " + s.mmsi)}</span>
      <span class="len">${s.length_m ? Math.round(s.length_m) + " " + t("m") : ""}</span></div>
      <div class="meta">${t("claimed")}: ${coord(s.claimed_lat, s.claimed_lon)}</div></div>`;

  const parts = filter === "dark" ? dark.map(detHtml)
    : filter === "matched" ? ok.map(detHtml)
    : filter === "spoof" ? scene.spoof.map(spoofHtml)
    : [...dark.map(detHtml), ...scene.spoof.map(spoofHtml), ...ok.map(detHtml), ...det.map(detHtml)];
  const note = (scene.id.startsWith("DEMO") ? `<div class="banner warn">${t("demo_note")}</div>` : "") +
    (scene.noAis ? `<div class="banner">${t("no_ais_note")}</div>` : "");
  $("list").innerHTML = note + (parts.length ? parts.join("") : `<div class="empty">${t("empty")}</div>`);
  for (const el of $("list").querySelectorAll(".item")) {
    el.onclick = () => (el.dataset.kind === "spoof" ? openSpoof : openDetection)(el.dataset.id);
  }
}

function showList() {
  const prev = current; current = null;
  if (prev && prev.type === "det") renderMap();
  $("card").classList.add("hidden"); $("list").classList.remove("hidden");
}

function showCard(html) {
  $("list").classList.add("hidden");
  const c = $("card");
  c.innerHTML = `<button class="back" id="back">${t("back")}</button>` + html;
  c.classList.remove("hidden");
  c.scrollTop = 0;
  $("back").onclick = showList;
}

function focus(lat, lon) { map.flyTo([lat, lon], Math.max(map.getZoom(), 13), { duration: 0.6 }); }

const kv = (k, v) => `<div>${k}</div><div>${v}</div>`;

function lookupLinks(mmsi, imo, name) {
  const links = [];
  if (mmsi) links.push(`<a href="https://www.marinetraffic.com/en/ais/details/ships/mmsi:${enc(mmsi)}" target="_blank" rel="noopener">MarineTraffic</a>`);
  const q = imo || name;
  if (q) links.push(`<a href="https://www.opensanctions.org/search/?q=${enc(q)}" target="_blank" rel="noopener">OpenSanctions</a>`);
  return links.length ? `<span class="links">${links.join(" · ")}</span>` : "";
}

/* ---------- detail cards ---------- */
async function openDetection(id, move = true) {
  const d = await api(`/api/detections/${enc(id)}`);
  current = { type: "det", id };
  if (move) focus(d.lat, d.lon); else renderMap();
  const isDark = d.status === "dark";
  const isDet = d.status === "detected";
  const naval = NAVAL.has(d.occupied_port);
  let rows = "";
  if (d.status === "matched" && d.vessel) {
    const v = d.vessel;
    rows += kv(t("vessel"), `${esc(v.name || "—")}<br><span class="note">MMSI ${esc(d.mmsi)}</span>`) +
      (v.imo ? kv(t("imo"), esc(v.imo)) : "") + (v.flag ? kv(t("flag"), esc(v.flag)) : "") +
      kv(t("reg_len"), v.length_m ? `${Math.round(v.length_m)} ${t("m")}` : t("none")) +
      kv(t("ais_off"), `${Math.round(d.ais_distance_m)} ${t("m")}`) +
      kv(t("lookup"), lookupLinks(d.mmsi, v.imo, v.name));
  }
  rows += kv(t("pos"), coord(d.lat, d.lon)) + kv(t("time"), esc(fmtTime(d.scene.acquired_at))) +
    kv(t("length"), `≈${Math.round(d.length_m)} ${t("m")}`) + kv(t("axis"), `${Math.round(d.heading_deg)}°`) +
    kv(t("port"), esc(portName(d.occupied_port)) + (naval ? ` · ${t("naval_tag")}` : ""));
  const sts = (d.sts_neighbors || []).map((n) => `${esc(n.vessel_name || shortId(n.id))} · ${n.distance_m} ${t("m")}`).join("<br>");
  if (sts) rows += kv(t("alongside"), sts);

  const cands = (d.candidates || []).map((c, i) => `
    <div class="cand">
      <div class="head"><span class="rank">${i + 1}</span>
        <span class="nm">${esc(c.name || "—")}<small>MMSI ${esc(c.mmsi)}${c.length_m ? ` · ${Math.round(c.length_m)} ${t("m")}` : ""}</small></span>
        <span class="score">${c.score.toFixed(2)}</span></div>
      <div class="bar"><i style="width:${Math.round(c.score * 100)}%"></i></div>
      ${c.kind === "spoof" ? `<div class="kind">${t("spoof_kind")}</div>` : ""}
      <ul>${c.reasons.map((r) => `<li>${esc(reasonText(r))}</li>`).join("")}</ul>
      <div class="cand-links">${lookupLinks(c.mmsi, null, c.name)}</div>
    </div>`).join("");

  const notes = [
    naval && (isDark || isDet) ? `<div class="banner warn">${t("naval_note")}</div>` : "",
    isDet ? `<div class="banner">${t("unknown_note")}</div>` : "",
  ].join("");

  showCard(`
    <div class="card-head"><div>
      <h2>${titleFor({ ...d, vessel_name: d.vessel?.name })}</h2>
      <span class="pill ${d.status}">${isDark ? t("status_dark") : isDet ? t("status_detected") : t("status_matched")}</span>
    </div></div>
    <div class="chipbox"><img src="/api/detections/${enc(id)}/chip.png" alt="${t("chip")}">
      <span class="cross"></span><span class="cap">${t("chip")}</span></div>
    ${notes}
    <div class="kv">${rows}</div>
    ${isDark ? `<h3>${t("cands")}</h3>${cands || `<p class="note">${t("no_cands")}</p>`}` : ""}
    <h3>${t("evidence")}</h3>
    <div class="evidence">
      <div class="hash">SHA-256 · ${esc(d.evidence_hash)}</div>
      <div class="actions">
        <a class="btn" href="/api/detections/${enc(id)}/evidence.pdf?lang=${LANG}">${t("pdf")}</a>
        <a class="btn ghost" href="/api/detections/${enc(id)}/evidence.json" target="_blank">${t("json")}</a>
        <button class="btn ghost" id="verify">${t("verify")}</button>
      </div>
      <div id="verify-res" class="verify"></div>
    </div>`);
  $("verify").onclick = async () => {
    const card = await api(`/api/detections/${enc(id)}/evidence.json`);
    const r = await fetch("/api/verify", { method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify(card) }).then((x) => x.json());
    $("verify-res").innerHTML = r.valid && r.matches_registry
      ? `<span class="verify-ok">${t("verify_ok")}</span>` : `<span class="verify-bad">${t("verify_bad")}</span>`;
  };
}

function openSpoof(id, move = true) {
  const s = scene.spoof.find((x) => x.id === id);
  current = { type: "spoof", id };
  if (move) focus(s.claimed_lat, s.claimed_lon);
  const near = s.nearest_detection_m == null ? t("none") : `${(s.nearest_detection_m / 1000).toFixed(1)} ${t("km")}`;
  showCard(`
    <div class="card-head"><div>
      <h2>${esc(s.name || "MMSI " + s.mmsi)}</h2>
      <span class="pill spoof">${t("status_spoof")}</span>
    </div></div>
    <div class="kv">
      ${kv("MMSI", esc(s.mmsi))}
      ${kv(t("reg_len"), s.length_m ? `${Math.round(s.length_m)} ${t("m")}` : t("none"))}
      ${kv(t("claimed"), coord(s.claimed_lat, s.claimed_lon))}
      ${kv(t("nearest"), near)}
      ${kv(t("lookup"), lookupLinks(s.mmsi, null, s.name))}
    </div>
    <p class="note" style="margin-top:14px">${t("spoof_note")}</p>`);
}

function relabelScenes() {
  for (const o of $("scene").options) {
    const g = groups[o.value];
    if (g) o.textContent = g.name + (g.ids.length > 1 ? ` · ${g.ids.length} ${t("tiles")}` : "");
  }
}

/* ---------- controls ---------- */
function setFilter(f) {
  filter = f;
  document.querySelectorAll(".filters button").forEach((x) => x.classList.toggle("active", x.dataset.f === f));
}
for (const b of document.querySelectorAll(".filters button")) {
  b.onclick = () => { setFilter(b.dataset.f); renderList(); showList(); };
}
for (const b of document.querySelectorAll("[data-lang]")) {
  b.onclick = () => { setLang(b.dataset.lang); buildLayerControl(); relabelScenes(); renderAll(); };
}
$("opacity").oninput = (e) => overlays.forEach((o) => o.setOpacity(+e.target.value));

setLang(LANG);
buildLayerControl();
loadScenes().catch((e) => { $("list").innerHTML = `<div class="empty">${t("load_error")}: ${esc(e.message)}</div>`; });
