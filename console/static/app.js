/* STEVIA console - guided incident story: Alarm > Ticket > Prioritize > Dispatch > Monitor > Outcome */
"use strict";

const S = {
  network: null, sitesById: {}, teamsById: {}, incidents: [], inc: null,
  view: null, plan: null, compare: null,
  step: 1, streamed: false, streaming: false, shownAlarms: 0, selected: null, newSites: new Set(),
  weights: { revenue: 1, churn: 1, sla: 1, critical_penalty_idr_h: 15000000 }, teamIds: null,
  filters: { prio: new Set(), teams: new Set(), layers: new Set(["healthy"]) },
  runId: null, es: null, fitted: false, context: null, contextFor: null, bubble: "impact",
  monitor: null, decision: null, tele: {}, teleClock: null, live: null, monTab: "mttr",
};
/* Step 2 bubble metrics: bubble area is proportional to the value. */
const BUBBLE = {
  revenue: { label: "Revenue / h", color: "#1f9d74", val: (t) => t.impact_rate_idr_h.revenue, fmt: (v) => `IDR ${fmtM(v)}/h` },
  impact: { label: "Business impact / h", color: "#c2479f", val: (t) => t.impact_rate_idr_h.total, fmt: (v) => `IDR ${fmtM(v)}/h` },
  potential: { label: "Potential impact", color: "#e5484d", val: (t) => t.potential_impact_idr.total, fmt: (v) => `IDR ${fmtM(v)}` },
  subs: { label: "Subscribers", color: "#7c5ce6", val: (t) => t.subscribers_affected, fmt: (v) => `${fmtN(v)} subs` },
};
const STEPS = [
  { n: 1, title: "Alarm", sub: "Notification in" },
  { n: 2, title: "Ticket", sub: "Impact & root cause" },
  { n: 3, title: "Prioritize", sub: "P1–P4 fix list" },
  { n: 4, title: "Dispatch", sub: "FME teams & routes" },
  { n: 5, title: "Monitor", sub: "Telemetry & revenue" },
  { n: 6, title: "Outcome", sub: "Value protected" },
];
const PCOL = { P1: "#e5484d", P2: "#f08c2e", P3: "#e8b923", P4: "#3b82f6" };
const SEGCOL = { HVC: "#c2479f", MVC: "#7c5ce6", LVC: "#38a3d6" };
const SEV = { FIBER_CUT: "Critical", POWER_SITE_DOWN: "Critical", BBU_HANG: "Critical", SITE_ISOLATED: "Critical",
  MAINS_FAILURE: "Major", MW_LINK_DOWN: "Major", RRU_FAULT: "Major", VSWR_DEGRADED: "Minor" };
const SEVCOL = { Critical: "#e5484d", Major: "#f08c2e", Minor: "#9a96b8" };
const FAULT = { FIBER_CUT: "Fiber cut", MW_LINK_DOWN: "MW link down", MAINS_FAILURE: "Mains failure", POWER_SITE_DOWN: "Down, no power",
  RRU_FAULT: "RRU fault", BBU_HANG: "BBU hang", VSWR_DEGRADED: "High VSWR", SITE_ISOLATED: "Isolated" };
const LAYERS = { fme: "FME offices", routes: "Routes", links: "Hub links", healthy: "Healthy sites" };

const $ = (id) => document.getElementById(id);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
/* Hub badge for site lists: a hub carries transmission for downstream sites, so its outage isolates them too. */
const hubN = (t) => Math.max(0, (t.affected_sites || []).length - 1);
const hubFlag = (t) => t.is_hub
  ? `<span class="flag hub" title="Hub site — carries transmission for ${hubN(t)} downstream site(s); fixing it restores them too">◆ HUB${hubN(t) ? ` · +${hubN(t)} isolated` : ""}</span>` : "";
const hubRow = (t) => (t.is_hub ? " hub-row" : "");
const fmtM = (v) => (v == null ? "–" : `${(v / 1e6).toLocaleString(undefined, { minimumFractionDigits: 1, maximumFractionDigits: 1 })}M`);
const fmtN = (v) => (v == null ? "–" : Math.round(v).toLocaleString());
const fmtTB = (gb) => (gb >= 1000 ? `${(gb / 1000).toFixed(1)} TB` : `${Math.round(gb)} GB`);
const md = (t) => { try { return DOMPurify.sanitize(marked.parse(t || "")); } catch (e) { return esc(t); } };
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
async function api(path, opts = {}) {
  const res = await fetch(path, { headers: { "Content-Type": "application/json" }, ...opts });
  if (!res.ok) throw new Error(`${res.status} ${await res.text()}`);
  return res.json();
}
const post = (path, body) => api(path, { method: "POST", body: JSON.stringify(body || {}) });
const incMeta = () => S.incidents.find((i) => i.incident_id === S.inc);
const short = (sid) => sid.split("-").slice(1).join("-");

function segbar(seg, big = false) {
  const tot = (seg.HVC || 0) + (seg.MVC || 0) + (seg.LVC || 0) || 1;
  return `<div class="segbar${big ? " big" : ""}">${["HVC", "MVC", "LVC"].map((k) =>
    `<span style="width:${(100 * (seg[k] || 0)) / tot}%;background:${SEGCOL[k]}" title="${k} ${fmtN(seg[k])}"></span>`).join("")}</div>`;
}
function seglegend(seg) {
  const tot = (seg.HVC || 0) + (seg.MVC || 0) + (seg.LVC || 0) || 1;
  const names = { HVC: "High value", MVC: "Mid value", LVC: "Low value" };
  return `<div class="seglegend">${["HVC", "MVC", "LVC"].map((k) =>
    `<span><i style="background:${SEGCOL[k]}"></i><b>${k}</b> ${fmtN(seg[k])} <span class="muted">(${Math.round((100 * (seg[k] || 0)) / tot)}%, ${names[k]})</span></span>`).join("")}</div>`;
}
function toast(title, text, action) {
  const div = document.createElement("div");
  div.className = "toast";
  div.innerHTML = `<b>${esc(title)}</b><p>${esc(text)}</p>${action ? `<button class="btn accent small">${esc(action.label)}</button>` : ""}`;
  if (action) div.querySelector("button").addEventListener("click", () => { div.remove(); action.fn(); });
  $("toasts").appendChild(div);
  if (!action) setTimeout(() => div.remove(), 6000);
  return div;
}

/* ================= Map ================= */
let map, L_ = {};
function initMap() {
  map = L.map("map", { zoomControl: true }).setView([-6.215, 106.83], 12);
  const opts = { maxZoom: 19, attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>' };
  L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", opts).addTo(map);
  $("map").classList.add("light-tiles");
  for (const k of ["base", "links", "routes", "fme", "marks"]) L_[k] = L.layerGroup().addTo(map);
  initWeatherLayer();
}

/* ---------- Live weather layer: follows the visible map area ---------- */
const WX = { layer: null, on: true, timer: null, seq: 0, ctl: null };
function initWeatherLayer() {
  // Own pane under the markers so incident sites stay clickable; not cleared by drawMap().
  map.createPane("wx"); map.getPane("wx").style.zIndex = 450;
  WX.layer = L.layerGroup().addTo(map);
  const Ctl = L.Control.extend({
    onAdd() {
      const d = L.DomUtil.create("div", "wx-ctl leaflet-bar");
      d.innerHTML = `<button type="button" class="on" title="Live weather (Open-Meteo)">🌦️ Weather</button><span class="wx-status"></span>`;
      L.DomEvent.disableClickPropagation(d);
      d.querySelector("button").addEventListener("click", () => {
        WX.on = !WX.on; d.querySelector("button").classList.toggle("on", WX.on);
        if (WX.on) loadWeatherGrid(); else { WX.layer.clearLayers(); wxStatus(""); }
      });
      return d;
    },
  });
  WX.ctl = new Ctl({ position: "topleft" }).addTo(map);
  map.on("moveend", () => { clearTimeout(WX.timer); WX.timer = setTimeout(loadWeatherGrid, 500); });
  loadWeatherGrid();
}
function wxStatus(t) { const s = document.querySelector(".wx-ctl .wx-status"); if (s) s.textContent = t; }
async function loadWeatherGrid() {
  if (!WX.on) return;
  const b = map.getBounds(), seq = ++WX.seq;
  const q = new URLSearchParams({ south: b.getSouth(), west: b.getWest(), north: b.getNorth(), east: b.getEast(), cols: 5, rows: 4 });
  wxStatus("loading…");
  let r;
  try { r = await api(`/api/weather/grid?${q}`); } catch (e) { r = { error: e.message, points: [] }; }
  if (seq !== WX.seq || !WX.on) return; // a newer pan/zoom superseded this request
  WX.layer.clearLayers();
  if (r.error) { wxStatus("unavailable"); return; }
  wxStatus("live");
  for (const p of r.points) {
    const html = `<div class="wx-pin" style="border-color:${RISKCOL[p.risk] || "#ccc"}">${wxIcons(p)}<b>${Math.round(p.now.temp_c)}°</b></div>`;
    L.marker([p.lat, p.lon], { pane: "wx", interactive: true, keyboard: false,
      icon: L.divIcon({ className: "wx-pin-wrap", html, iconSize: null }) })
      .bindTooltip(`<b>${esc(p.now.condition)}</b>, ${p.now.temp_c}°C now<br>Next 12 h: ${esc(p.worst_condition || "–")} · peak ${p.peak_rain_mm_h} mm/h at ${esc(p.peak_rain_at)}<br>Rain chance ${p.max_rain_probability_pct}% · gust ${p.max_gust_kmh} km/h<br><span style="color:${RISKCOL[p.risk]}"><b>${esc(p.risk)} field risk</b></span>`, { direction: "top" })
      .addTo(WX.layer);
  }
}

function taskVisible(t) {
  if (S.filters.prio.has(t.priority)) return false;
  if (S.step >= 4 && t.team_id && S.filters.teams.has(t.team_id)) return false;
  return true;
}

function drawMap() {
  Object.values(L_).forEach((l) => l.clearLayers());
  if (!S.plan || !S.view) return;
  const restored = S.view.restored_sites || {};
  const region = incMeta().region_code;
  const tasks = S.plan.tasks;
  const affected = new Set(tasks.flatMap((t) => t.affected_sites));
  const alarmSites = new Set(S.view.alarms.slice(0, S.step === 1 ? S.shownAlarms : 9999).map((a) => a.site_id));

  // Healthy / restored sites.
  if (!S.filters.layers.has("healthy") || S.step >= 5) {
    for (const s of S.network.sites) {
      if (s.region !== region || affected.has(s.site_id) || (S.step === 1 && alarmSites.has(s.site_id))) continue;
      const ok = s.site_id in restored;
      if (S.filters.layers.has("healthy") && !ok) continue;
      L.circleMarker([s.lat, s.lon], { radius: ok ? 5 : 3, weight: 1, color: ok ? "#1f9d74" : "#9a96b8",
        fillColor: ok ? "#1f9d74" : "#ffffff", fillOpacity: 1 })
        .bindTooltip(`${esc(s.name)}${ok ? " · restored" : ""}`).addTo(L_.base);
    }
  }
  const bounds = [];

  if (S.step === 1) {
    // Raw alarms, appearing as they stream in.
    for (const a of S.view.alarms.slice(0, S.shownAlarms)) {
      const s = S.sitesById[a.site_id];
      const sev = SEV[a.fault] || "Major";
      L.circleMarker([s.lat, s.lon], { radius: 7, weight: 2, color: SEVCOL[sev], fillColor: SEVCOL[sev], fillOpacity: 0.35 })
        .bindTooltip(`${esc(s.name)} · ${esc(FAULT[a.fault] || a.fault)}`).addTo(L_.marks);
      bounds.push([s.lat, s.lon]);
    }
  } else if (S.step === 2) {
    // Impact bubbles: area = selected metric (revenue, business impact, potential, subscribers).
    // Sites still on battery are dashed: impact that is coming, not yet happening.
    const m = BUBBLE[S.bubble];
    const vmax = Math.max(1, ...tasks.map(m.val));
    for (const t of [...tasks].sort((a, b) => m.val(b) - m.val(a))) {
      if (!S.filters.layers.has("links")) drawLinks(t, m.color);
      const v = m.val(t), atRisk = !t.down_now;
      const r = 5 + 23 * Math.sqrt(Math.max(v, 0) / vmax);
      L.circleMarker([t.lat, t.lon], { radius: r, weight: 2, color: m.color, fillColor: m.color,
        fillOpacity: atRisk ? 0.08 : 0.28, dashArray: atRisk ? "4 4" : null })
        .bindTooltip(bubbleTip(t), { sticky: true }).addTo(L_.marks);
      bounds.push([t.lat, t.lon]);
    }
  } else {
    // Ranked P1–P4 markers (+ routes and FME offices from step 4).
    if (S.step >= 4) drawRoutes();
    for (const t of tasks) {
      if (!taskVisible(t)) continue;
      if (!S.filters.layers.has("links")) drawLinks(t, PCOL[t.priority]);
      const size = Math.max(22, Math.min(34, 20 + t.impact_score / 7));
      const cls = ["rank-icon", t.is_hub ? "hub" : "", S.newSites.has(t.site_id) ? "new" : ""].join(" ");
      L.marker([t.lat, t.lon], { zIndexOffset: 1000 - t.rank, icon: L.divIcon({ className: "", iconSize: [size, size], iconAnchor: [size / 2, size / 2],
        html: `<div class="${cls}" style="width:${size}px;height:${size}px;background:${PCOL[t.priority]}">${S.step === 3 ? prioPos(t.task_id) : t.rank}</div>` }) })
        .bindPopup(popupHtml(t)).on("click", () => selectTask(t.task_id, false)).addTo(L_.marks);
      bounds.push([t.lat, t.lon]);
    }
  }
  if (S.step >= 4 && !S.filters.layers.has("fme")) drawFme(region);
  if (bounds.length && !S.fitted) { map.fitBounds(bounds, { padding: [50, 50], maxZoom: 13 }); S.fitted = true; }
  drawLegend();
}

function drawLinks(t, color) {
  if (t.affected_sites.length < 2) return;
  for (const sid of t.affected_sites.slice(1)) {
    const s = S.sitesById[sid];
    L.polyline([[t.lat, t.lon], [s.lat, s.lon]], { color, weight: 1.5, dashArray: "4 5", opacity: 0.85 }).addTo(L_.links);
    L.circleMarker([s.lat, s.lon], { radius: 5, color, weight: 2, fillColor: "#ffffff", fillOpacity: 1 })
      .bindTooltip(`${esc(s.name)} · isolated by hub ${esc(t.site_name)}`).addTo(L_.links);
  }
}

/* ---------- Real road geometry for route legs (GraphHopper via /api/road-leg) ----------
   A leg is drawn as a dashed straight line until its road geometry arrives, then as the
   road. Legs are fetched one at a time (the free GraphHopper plan is rate-limited) and
   kept for the session; the server caches them on disk. */
const ROAD = { geo: {}, queue: [], busy: false, off: false, timer: null };
const legKey = (a, b) => `${a[0]},${a[1]};${b[0]},${b[1]}`;
function roadPts(a, b) {
  const k = legKey(a, b), g = ROAD.geo[k];
  if (g) return g;
  if (g === undefined && !ROAD.off && !ROAD.queue.some((q) => q.k === k)) { ROAD.queue.push({ k, a, b }); pumpRoads(); }
  return null;
}
async function pumpRoads() {
  if (ROAD.busy) return;
  ROAD.busy = true;
  while (ROAD.queue.length && !ROAD.off) {
    const q = ROAD.queue[0];
    let r;
    try { r = await api(`/api/road-leg?a=${q.a.join(",")}&b=${q.b.join(",")}`); } catch (e) { r = { source: "error" }; }
    if (r.source === "pending") { await sleep(Math.max(1, r.retry_after || 5) * 1000); continue; }
    ROAD.queue.shift();
    if (r.source === "graphhopper") { ROAD.geo[q.k] = r.coords; redrawRoutesSoon(); }
    else if (r.source === "unavailable") ROAD.off = true;   // no API key: keep straight lines
    else ROAD.geo[q.k] = false;                             // this leg failed: straight line, no retry
  }
  ROAD.busy = false;
}
function redrawRoutesSoon() {
  clearTimeout(ROAD.timer);
  ROAD.timer = setTimeout(() => { if (S.plan && S.step >= 4) { L_.routes.clearLayers(); drawRoutes(); } }, 250);
}

function drawRoutes() {
  if (S.filters.layers.has("routes")) return;
  for (const r of Object.values(S.plan.routes)) {
    if (S.filters.teams.has(r.team_id)) continue;
    const stops = r.stops.filter((st) => !S.filters.prio.has(st.priority));
    if (!r.stops.length) continue;
    const pts = [[r.start.lat, r.start.lon], ...r.stops.map((s) => [s.lat, s.lon])];
    const opacity = stops.length ? 0.95 : 0.25;
    r.stops.forEach((s, i) => {
      const a = pts[i], b = pts[i + 1], road = roadPts(a, b);
      L.polyline(road || [a, b], road ? { color: r.color, weight: 3.5, opacity }
        : { color: r.color, weight: 2.5, opacity: opacity * 0.7, dashArray: "6 6" }).addTo(L_.routes);
      const mid = road ? road[Math.floor(road.length / 2)] : [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2];
      L.marker(mid, { interactive: false, icon: L.divIcon({ className: "", iconSize: null,
        html: `<div class="seq-label" style="color:${r.color}">${esc(r.team_name.replace("Team ", ""))} ${s.sequence || "now"}</div>` }) }).addTo(L_.routes);
    });
  }
}

function drawFme(region) {
  for (const d of S.network.depots) {
    if (d.region !== region) continue;
    const name = (d.name.match(/\(([^)]+)\)/) || [, d.name])[1];
    L.marker([d.lat, d.lon], { zIndexOffset: 2000, icon: L.divIcon({ className: "", iconSize: null, iconAnchor: [10, 9],
      html: `<div class="fme-pin"><span class="fme-mark">FME</span><span class="fme-label">${esc(name)}</span></div>` }) })
      .bindPopup(() => fmePopup(d), { maxWidth: 320 }).addTo(L_.fme);
  }
}

function fmePopup(d) {
  const teams = Object.values(S.teamsById).filter((t) => t.depot_id === d.depot_id);
  return `<div class="popup"><h4>${esc(d.name)}</h4>${teams.map((t) => {
    const r = S.plan.routes[t.team_id];
    if (!r) return `<div class="sub">${esc(t.name)} · not on this incident</div>`;
    return `<div style="margin-top:6px"><b style="color:${t.color}">${esc(t.name)}</b> <span class="sub">${r.stops.length} stops · ${r.km} km · done ${esc(r.done_at || "–")}</span>
      <div class="sub">${r.stops.map((s) => esc(short(s.site_id))).join(" → ") || "Idle"}</div></div>`;
  }).join("")}</div>`;
}

function bubbleTip(t) {
  const r = t.impact_rate_idr_h, p = t.potential_impact_idr;
  return `<div class="bubble-tip"><b>${esc(t.site_name)}</b>${t.down_now ? "" : ` <span class="sub">· on battery ${t.battery_remaining_h} h</span>`}
    <div>Revenue <b>IDR ${fmtM(r.revenue)}/h</b></div>
    <div>Business impact <b>IDR ${fmtM(r.total)}/h</b> <span class="sub">(churn ${fmtM(r.churn)} · SLA ${fmtM(r.sla)})</span></div>
    <div>Potential, next ${p.horizon_h} h <b>IDR ${fmtM(p.total)}</b></div>
    <div class="sub">${fmtN(t.subscribers_affected)} subscribers</div></div>`;
}

function popupHtml(t) {
  return `<div class="popup"><h4><span class="pri ${t.priority}">${t.priority}</span> ${S.step === 3 ? prioPos(t.task_id) : t.rank}. ${esc(t.site_name)}</h4>
    <div class="sub">${esc(FAULT[t.fault] || t.fault)} · ${fmtN(t.subscribers_affected)} subs · ${t.traffic_gb_h} GB/h</div>
    <div class="sub">IDR ${fmtM(t.impact_rate_idr_h.total)}/h · potential IDR ${fmtM(t.potential_impact_idr.total)} in ${t.potential_impact_idr.horizon_h} h</div>
    <ul>${t.reasons.slice(0, 4).map((r) => `<li>${esc(r)}</li>`).join("")}</ul></div>`;
}

/* ---------- Filterable legend ---------- */
function chip(group, key, label, swatch, off) {
  return `<button class="fchip${off ? " off" : ""}" data-g="${group}" data-k="${esc(key)}">${swatch}${esc(label)}</button>`;
}
function drawLegend() {
  const lg = $("legend");
  if (!S.plan) { lg.innerHTML = ""; return; }
  const groups = [];
  if (S.step === 1) {
    groups.push(`<div class="lg-group"><span class="lg-title">Severity</span>${["Critical", "Major", "Minor"].map((k) =>
      `<span class="fchip"><i style="background:${SEVCOL[k]}"></i>${k}</span>`).join("")}</div>`);
  } else if (S.step === 2) {
    const m = BUBBLE[S.bubble];
    groups.push(`<div class="lg-group"><span class="lg-title">Bubble size</span>${Object.entries(BUBBLE).map(([k, b]) =>
      `<button class="fchip radio${k === S.bubble ? " on" : ""}" data-g="bubble" data-k="${k}"><i style="background:${b.color}"></i>${esc(b.label)}</button>`).join("")}</div>`);
    groups.push(`<div class="lg-group"><span class="lg-title">Status</span><span class="fchip"><i style="background:${m.color}"></i>Down now</span>
      <span class="fchip"><i class="ring" style="border-color:${m.color}"></i>On battery (at risk)</span>
      ${chip("layers", "links", "Hub links", `<i class="bar" style="background:${m.color}"></i>`, S.filters.layers.has("links"))}</div>`);
  } else {
    const counts = S.plan.summary.priority_counts;
    groups.push(`<div class="lg-group"><span class="lg-title">Priority</span>${["P1", "P2", "P3", "P4"].map((p) =>
      chip("prio", p, `${p} · ${counts[p]}`, `<i style="background:${PCOL[p]}"></i>`, S.filters.prio.has(p))).join("")}
      <button class="link" data-g="prio" data-k="__only_P1">Only P1</button><button class="link" data-g="all" data-k="">Show all</button></div>`);
    if (S.step >= 4) {
      groups.push(`<div class="lg-group"><span class="lg-title">Teams</span>${Object.values(S.plan.routes).map((r) =>
        chip("teams", r.team_id, `${r.team_name.replace("Team ", "")} · ${r.stops.length}`, `<i class="bar" style="background:${r.color}"></i>`, S.filters.teams.has(r.team_id))).join("")}</div>`);
    }
    const layerKeys = S.step >= 4 ? ["fme", "routes", "links", "healthy"] : ["links", "healthy"];
    groups.push(`<div class="lg-group"><span class="lg-title">Layers</span>${layerKeys.map((k) =>
      chip("layers", k, LAYERS[k], k === "fme" ? '<i class="sq" style="background:linear-gradient(90deg,#7c5ce6,#c2479f)"></i>' : k === "healthy" ? '<i style="background:#9a96b8"></i>' : '<i class="bar" style="background:#7a7699"></i>', S.filters.layers.has(k))).join("")}</div>`);
  }
  lg.innerHTML = groups.join("");
}
function onLegendClick(e) {
  const b = e.target.closest("[data-g]");
  if (!b || !b.dataset.g) return;
  const g = b.dataset.g, k = b.dataset.k;
  if (g === "bubble") { S.bubble = k; S.fitted = true; }
  else if (g === "all") { S.filters.prio.clear(); S.filters.teams.clear(); S.filters.layers = new Set(["healthy"]); }
  else if (k === "__only_P1") { S.filters.prio = new Set(["P2", "P3", "P4"]); }
  else { const set = S.filters[g]; set.has(k) ? set.delete(k) : set.add(k); }
  drawMap(); renderStep(false);
}

/* ================= Steps ================= */
function renderStepper() {
  $("stepper").innerHTML = STEPS.map((s) => `<button class="step-btn ${s.n === S.step ? "active" : s.n < S.step ? "done" : ""}" data-step="${s.n}">
    <span class="sn">${s.n < S.step ? "✓" : s.n}</span><span class="sl"><b>${s.title}</b><span>${s.sub}</span></span></button>`).join("");
  $("stepCount").textContent = `Step ${S.step} of ${STEPS.length}`;
  $("btnPrev").disabled = S.step === 1;
  $("btnNext").textContent = S.step < 6 ? `Next: ${STEPS[S.step].title}` : "Restart story";
}

async function goStep(n) {
  S.step = Math.max(1, Math.min(6, n));
  S.selected = null; S.fitted = false;
  if (S.step >= 2 && !S.streamed) { S.streamed = true; S.shownAlarms = S.view.alarms.length; }
  if (S.step !== 5) stopLive();
  if (S.step === 5 || S.step === 6) await loadMonitor();
  if (S.step === 6) S.decision = await post(`/api/compare/${S.inc}/decision`);
  renderStepper(); drawMap(); renderStep(true);
}

function head(eyebrow, title, lead) {
  return `<div class="eyebrow">${eyebrow}</div><h2>${title}</h2><p class="lead">${lead}</p>`;
}
const PORDER = { P1: 0, P2: 1, P3: 2, P4: 3 };
function prioList() {
  return [...S.plan.tasks].sort((a, b) => PORDER[a.priority] - PORDER[b.priority] || b.priority_score - a.priority_score || a.rank - b.rank);
}
function prioPos(taskId) { return prioList().findIndex((t) => t.task_id === taskId) + 1; }
const fixTasks = () => prioList().filter(taskVisible);

function renderStep(animate) {
  const fn = [null, stepAlarm, stepTicket, stepPrioritize, stepDispatch, stepMonitor, stepOutcome][S.step];
  const body = $("stepBody");
  const scroll = body.scrollTop;
  body.innerHTML = `<div class="${animate ? "fade-in" : ""}">${fn()}</div>`;
  if (!animate) body.scrollTop = scroll;
  if (S.step === 3 && S.selected) renderDetail();
}

/* Step 1: alarm console */
function stepAlarm() {
  const inc = S.view.incident, alarms = S.view.alarms;
  const notif = `<div class="card notif"><div class="bell"><svg viewBox="0 0 24 24" fill="none" stroke="#fff" stroke-width="2" stroke-linecap="round"><path d="M18 8a6 6 0 1 0-12 0c0 7-3 9-3 9h18s-3-2-3-9"/><path d="M13.7 21a2 2 0 0 1-3.4 0"/></svg></div>
    <div><b>New incident notification · ${esc(S.view.status.clock_now)}</b><p>${esc(inc.title)} — ${alarms.length} alarms in ${esc(inc.region)}.</p>
    ${S.streamed || S.streaming ? "" : '<button class="btn accent small" id="btnStream">Open alarm console</button>'}</div></div>`;
  if (!S.streamed && !S.streaming) return head("Step 1 · Input", "Alarm console", "An incident starts as a notification from the network management system.") + notif;
  const shown = alarms.slice(0, S.shownAlarms);
  const sevCount = { Critical: 0, Major: 0, Minor: 0 };
  shown.forEach((a) => sevCount[SEV[a.fault] || "Major"]++);
  return head("Step 1 · Input", "Alarm console", "Raw alarms as they arrive — before any correlation.") + notif +
    `<h4>Alarms received</h4><table><thead><tr><th>Time</th><th>Severity</th><th>Site</th><th>Alarm</th></tr></thead><tbody>${shown.map((a) =>
      `<tr class="alarm-row"><td>${esc(a.raised_at)}</td><td><span class="sev ${SEV[a.fault] || "Major"}">${SEV[a.fault] || "Major"}</span></td>
       <td>${esc(S.sitesById[a.site_id].name)}<div class="sub">${esc(a.site_id)}</div></td><td>${esc(a.label)}</td></tr>`).join("")}</tbody></table>
    <div class="counts"><span><b>${shown.length}</b> of ${alarms.length} alarms</span><span class="sev Critical">${sevCount.Critical} critical</span>
    <span class="sev Major">${sevCount.Major} major</span><span class="sev Minor">${sevCount.Minor} minor</span></div>`;
}
async function streamAlarms() {
  if (S.streaming) return;
  S.streaming = true; S.shownAlarms = 0; S.fitted = false;
  const n = S.view.alarms.length;
  for (let i = 1; i <= n; i++) {
    if (S.step !== 1 || !S.streaming) break;
    S.shownAlarms = i;
    if (i === 1) S.fitted = false;
    drawMap(); renderStep(false);
    const body = $("stepBody"); body.scrollTop = body.scrollHeight;
    await sleep(160);
  }
  S.streaming = false; S.streamed = true; S.shownAlarms = n;
  if (S.step === 1) { S.fitted = false; drawMap(); renderStep(false); }
}

/* Step 2: incident ticket */
function stepTicket() {
  const v = S.view, p = S.plan, sm = p.summary, inc = v.incident;
  const hubs = p.tasks.filter((t) => t.is_hub && t.affected_sites.length > 1);
  const power = p.tasks.filter((t) => t.domain === "power");
  const onBattery = power.filter((t) => t.battery_remaining_h != null && !t.down_now);
  const ran = p.tasks.filter((t) => t.domain === "ran");
  const tx = p.tasks.filter((t) => t.domain === "transmission" && !(t.is_hub && t.affected_sites.length > 1));
  const causes = [
    ...hubs.map((t) => `<div class="cause"><span class="dot" style="background:#c2479f"></span><div><b>${esc(t.site_name)}</b> ${esc(FAULT[t.fault])} — hub isolates ${t.affected_sites.length - 1} more site(s)</div></div>`),
    power.length ? `<div class="cause"><span class="dot" style="background:#f08c2e"></span><div><b>PLN power</b> — ${power.length} sites, ${onBattery.length} still on battery</div></div>` : "",
    tx.length ? `<div class="cause"><span class="dot" style="background:#7c5ce6"></span><div><b>Transmission</b> — ${tx.length} link fault(s)</div></div>` : "",
    ran.length ? `<div class="cause"><span class="dot" style="background:#38a3d6"></span><div><b>RAN equipment</b> — ${ran.length} fault(s)${ran.some((t) => t.action === "REMOTE_RESET") ? ", 1 fixable remotely" : ""}</div></div>` : "",
  ].join("");
  const blocked = inc.blocked_sites || [];
  const sitesSorted = [...p.tasks].sort((a, b) => b.potential_impact_idr.total - a.potential_impact_idr.total);
  const pot = sm.potential_impact_idr;
  return head("Step 2 · Ticket", "Incident ticket", `${v.alarms.length} alarms were correlated into ${p.tasks.length} faults and one ticket.`) +
    `<div class="card"><div class="ticket-head"><div><div class="ticket-id">${esc(inc.incident_id)}</div><b>${esc(inc.title)}</b></div>
      <div><span class="pill open">Open</span> <span class="pill crit">Critical</span></div></div>
      <dl class="meta"><dt>Detected</dt><dd>${esc(inc.detected_at.slice(11, 16))} WIB</dd><dt>Region</dt><dd>${esc(inc.region)}</dd>
      <dt>Alarms → faults</dt><dd>${v.alarms.length} → ${p.tasks.length}</dd>${blocked.length ? `<dt>Access</dt><dd>${blocked.map((b) => esc(short(b.site_id)) + ": " + esc(b.reason)).join("; ")}</dd>` : ""}</dl></div>
    <h4>Root causes</h4><div class="card">${causes}</div>
    ${contextCard()}
    <h4>Who is impacted</h4>
    <div class="bignums four"><div class="bn hl"><div class="l">Subscribers impacted now</div><div class="v">${fmtN(sm.subscribers_affected)}</div><div class="s">+${fmtN(sm.subscribers_at_risk)} at risk on battery</div></div>
      <div class="bn"><div class="l">Business impact</div><div class="v">IDR ${fmtM(sm.impact_rate_idr_h)}</div><div class="s">per hour · revenue ${fmtM(sm.revenue_rate_idr_h)}</div></div>
      <div class="bn warn"><div class="l">Potential impact · next ${pot.horizon_h} h</div><div class="v">IDR ${fmtM(pot.total)}</div><div class="s">if nothing is fixed · ${fmtM(pot.from_at_risk)} from battery sites</div></div>
      <div class="bn"><div class="l">Traffic lost</div><div class="v">${fmtTB(sm.traffic_gb_h_down)}</div><div class="s">per hour</div></div></div>
    ${impactCalcCard(sm)}
    <div class="card" style="margin-top:10px"><div class="row-between"><b>Customer segments impacted</b><span class="sub">subscribers on sites down now</span></div>
      <div style="margin-top:8px">${segbar(sm.segments_down, true)}</div>${seglegend(sm.segments_down)}</div>
    <h4>Impacted sites (${p.tasks.length} faults, not yet prioritized)</h4>
    <table><thead><tr><th>Site</th><th>Fault</th><th>Status</th><th class="num">Subscribers</th><th class="num">IDR/h<div class="sub">potential ${pot.horizon_h} h</div></th></tr></thead><tbody>${sitesSorted.map((t) =>
      `<tr class="${hubRow(t).trim()}"><td>${esc(t.site_name)}${hubFlag(t)}${t.critical ? '<span class="flag crit">Critical</span>' : ""}${!t.is_hub && t.affected_sites.length > 1 ? `<span class="flag">+${t.affected_sites.length - 1} isolated</span>` : ""}<div class="sub">${esc(t.site_id)}</div></td>
       <td>${esc(FAULT[t.fault] || t.fault)}</td>
       <td>${t.battery_remaining_h != null ? `<span class="status next">Battery ${t.battery_remaining_h} h</span>` : '<span class="status block">Down</span>'}</td>
       <td class="num">${fmtN(t.subscribers_affected)}<div class="seg-mini" style="margin-left:auto">${segbar(t.segments)}</div></td>
       <td class="num">${fmtM(t.impact_rate_idr_h.total)}<div class="sub">${fmtM(t.potential_impact_idr.total)}</div></td></tr>`).join("")}</tbody></table>`;
}

/* Business impact calculation: per-hour rate now and potential over the horizon. */
function impactCalcCard(sm) {
  const pot = sm.potential_impact_idr, a = S.network.assumptions || {};
  const rows = [["Revenue at risk", sm.revenue_rate_idr_h, pot.revenue], ["Churn exposure", sm.churn_rate_idr_h, pot.churn],
    ["Enterprise SLA", sm.sla_rate_idr_h, pot.sla]];
  return `<div class="card calc" style="margin-top:10px"><div class="row-between"><b>Business impact calculation</b><span class="sub">IDR, synthetic assumptions</span></div>
    <table><thead><tr><th>Component</th><th class="num">Now, per hour</th><th class="num">Potential, next ${pot.horizon_h} h</th></tr></thead><tbody>
      ${rows.map(([l, r, p]) => `<tr><td>${l}</td><td class="num">${fmtM(r)}</td><td class="num">${fmtM(p)}</td></tr>`).join("")}
      <tr class="tot"><td>Total business impact</td><td class="num">${fmtM(sm.impact_rate_idr_h)}</td><td class="num">${fmtM(pot.total)}</td></tr></tbody></table>
    <div class="sub" style="margin-top:6px">Sites still on battery add IDR ${fmtM(sm.at_risk_rate_idr_h)}/h once they run out; ${fmtM(pot.from_at_risk)} of the potential comes from them.</div>
    <details class="formula"><summary>How it is calculated</summary><ul>
      <li><b>Revenue</b> = traffic GB/h × IDR ${fmtN(a.revenue_per_gb_idr)}/GB × (1 − neighbour coverage)</li>
      <li><b>Churn</b> = affected subscribers × churn probability per outage hour × segment ARPU × ${a.customer_lifetime_months ?? "–"} months lifetime</li>
      <li><b>SLA</b> = enterprise customers × IDR ${fmtN(a.sla_penalty_per_enterprise_per_hour_idr)} per hour</li>
      <li><b>Potential</b> = the sum above, accumulated hour by hour along each site's traffic profile for the next ${pot.horizon_h} h if nothing is fixed. Battery sites count only from depletion.</li>
    </ul></details></div>`;
}

/* Live field context (MCP field_context: Open-Meteo + Google News) */
const RISKCOL = { High: "var(--p1)", Medium: "var(--p2)", Low: "var(--good)", Unknown: "var(--muted)" };
/* WMO weather code -> icon (Open-Meteo codes) */
function wxIcon(code) {
  if (code == null) return "🌡️";
  if (code === 0) return "☀️";
  if (code <= 2) return "🌤️";
  if (code === 3) return "☁️";
  if (code <= 48) return "🌫️";
  if (code <= 57) return "🌦️";
  if (code <= 67) return "🌧️";
  if (code <= 77) return "🌨️";
  if (code <= 82) return "🌦️";
  return "⛈️";
}
function wxIcons(a) {
  const now = `<span title="${esc(a.now.condition)} now">${wxIcon(a.now.code)}</span>`;
  if (a.worst_code == null || wxIcon(a.worst_code) === wxIcon(a.now.code)) return now;
  return `${now}<span class="wx-arrow">→</span><span title="${esc(a.worst_condition)} expected">${wxIcon(a.worst_code)}</span>`;
}
async function loadContext() {
  const inc = S.inc;
  if (S.contextFor === inc) return;
  S.contextFor = inc; S.context = null;
  try { S.context = await api(`/api/context/${inc}`); } catch (e) { S.context = { error: e.message }; }
  if (S.inc === inc && (S.step === 2 || S.step === 4)) renderStep(false);
}
function contextCard() {
  const c = S.context;
  if (!c) return `<h4>Field conditions · live</h4><div class="card muted">Loading live weather and news…</div>`;
  if (c.error) return `<h4>Field conditions · live</h4><div class="card muted">Live context unavailable: ${esc(c.error)}</div>`;
  const w = c.weather, n = c.news;
  const wx = w.error ? `<div class="muted">${esc(w.error)}</div>` : w.areas.map((a) => `<div class="wx-row">
      <span class="wx-risk" style="color:${RISKCOL[a.risk]}">${esc(a.risk)}</span>
      <span class="wx-icon">${wxIcons(a)}</span>
      <span><b>${esc(a.name)}</b> <span class="sub">${esc(a.now.condition)}, ${a.now.temp_c}°C now · peak ${a.peak_rain_mm_h} mm/h at ${esc(a.peak_rain_at)} · rain chance ${a.max_rain_probability_pct}%</span></span></div>`).join("");
  const note = !w.error && w.areas.length ? `<div class="wx-note">${esc(w.areas[0].notes[0])}</div>` : "";
  const news = n.results.length ? n.results.slice(0, 4).map((it) => `<div class="news-row"><a href="${esc(it.link)}" target="_blank" rel="noopener">${esc(it.title)}</a>
      <div class="sub">${esc(it.source)} · ${esc(it.published)}</div></div>`).join("") : `<div class="muted">${esc((n.errors || [])[0] || "No recent news found.")}</div>`;
  return `<h4>Field conditions · live</h4>
    <div class="card"><div class="row-between"><b>Weather, next 12 h</b><span class="sub">${esc(w.source || "")} · overall <b style="color:${RISKCOL[w.overall_risk] || "inherit"}">${esc(w.overall_risk || "–")}</b></span></div>${wx}${note}</div>
    <div class="card"><div class="row-between"><b>Latest news</b><span class="sub">${esc((n.sources || []).join(", "))} · last 7 days</span></div>${news}
      <div class="sub" style="margin-top:6px">Real, current weather and news; the incident itself is simulated.</div></div>`;
}

/* Step 3: prioritization */
function stepPrioritize() {
  const p = S.plan, list = fixTasks();
  const hidden = p.tasks.length - list.length;
  return head("Step 3 · Decide", "Prioritized fix list", "P1 first. Priority blends business impact with value restored per hour of work, so distance counts. Click a row for the reasons.") +
    `<div class="chips">${["P1", "P2", "P3", "P4"].map((k) => chip("prio", k, `${k} · ${p.summary.priority_counts[k]}`, `<i style="background:${PCOL[k]}"></i>`, S.filters.prio.has(k))).join("")}
      <button class="link" data-g="prio" data-k="__only_P1">Only P1</button>${hidden ? `<button class="link" data-g="all" data-k="">Show all (${hidden} hidden)</button>` : ""}</div>
    <table style="margin-top:8px"><thead><tr><th class="num">#</th><th>Pri</th><th>Site</th><th>Traffic now</th><th class="num">Subscribers</th><th class="num">IDR/h</th></tr></thead>
    <tbody>${list.map((t) => `<tr class="click${hubRow(t)}${S.selected === t.task_id ? " sel" : ""}" data-task="${esc(t.task_id)}">
      <td class="num">${prioPos(t.task_id)}</td><td><span class="pri ${t.priority}">${t.priority}</span></td>
      <td>${esc(t.site_name)}${hubFlag(t)}${t.critical ? '<span class="flag crit">Critical</span>' : ""}
        <div class="sub">${esc(FAULT[t.fault] || t.fault)}${t.battery_remaining_h != null ? ` · battery ${t.battery_remaining_h} h` : ""}</div></td>
      <td>${t.traffic_gb_h} GB/h<div class="sub">${fmtTB(t.daily_traffic_gb)}/day</div></td>
      <td class="num">${fmtN(t.subscribers_affected)}<div class="sub">HVC ${fmtN(t.segments.HVC)}</div></td>
      <td class="num">${fmtM(t.impact_rate_idr_h.total)}</td></tr>`).join("")}</tbody></table>
    <div id="detail"></div>
    <details class="tune"><summary>Adjust business weights</summary>
      ${slider("wRev", "Revenue at risk", S.weights.revenue, 0, 3, 0.1)}${slider("wChurn", "Churn exposure", S.weights.churn, 0, 3, 0.1)}
      ${slider("wSla", "Enterprise SLA", S.weights.sla, 0, 3, 0.1)}${slider("wCrit", "Critical-site penalty (IDR M/h)", S.weights.critical_penalty_idr_h / 1e6, 0, 60, 1)}
      <div style="margin-top:10px"><button class="btn accent small" id="btnApplyTune">Apply and re-rank</button></div></details>`;
}
function slider(id, label, val, min, max, step) {
  return `<label class="slider"><span>${label}</span><output id="${id}v">${val}</output><input type="range" id="${id}" min="${min}" max="${max}" step="${step}" value="${val}"></label>`;
}
function selectTask(taskId, fly = true) {
  S.selected = taskId;
  const t = S.plan.tasks.find((x) => x.task_id === taskId);
  if (!t) return;
  if (S.step !== 3) return;
  document.querySelectorAll("#stepBody tr[data-task]").forEach((tr) => tr.classList.toggle("sel", tr.dataset.task === taskId));
  renderDetail();
  if (fly) map.flyTo([t.lat, t.lon], 14, { duration: 0.6 });
}
function renderDetail() {
  const t = S.plan.tasks.find((x) => x.task_id === S.selected);
  const el = $("detail");
  if (!t || !el) return;
  const r = t.impact_rate_idr_h;
  el.innerHTML = `<div class="card detail fade-in"><b><span class="pri ${t.priority}">${t.priority}</span> ${prioPos(t.task_id)}. ${esc(t.site_name)}</b>
    <span class="sub"> · ${esc(t.fault_label)}</span>
    <dl class="kv"><dt>Traffic now</dt><dd>${t.traffic_gb_h} GB/h</dd><dt>Revenue</dt><dd>IDR ${fmtM(r.revenue)}/h</dd>
      <dt>Subscribers</dt><dd>${fmtN(t.subscribers_affected)}</dd><dt>Churn</dt><dd>IDR ${fmtM(r.churn)}/h</dd>
      <dt>Priority score</dt><dd>${t.priority_score}</dd><dt>SLA</dt><dd>IDR ${fmtM(r.sla)}/h</dd>
      <dt>Business impact</dt><dd>IDR ${fmtM(r.total)}/h</dd><dt>Potential (${t.potential_impact_idr.horizon_h} h)</dt><dd>IDR ${fmtM(t.potential_impact_idr.total)}</dd></dl>
    <div style="margin-top:8px">${segbar(t.segments)}</div>${seglegend(t.segments)}
    <ul class="why">${t.reasons.map((x) => `<li>${esc(x)}</li>`).join("")}</ul></div>`;
}

/* Step 4: dispatch */
function stepDispatch() {
  const p = S.plan, region = incMeta().region_code, disp = S.view.dispatch;
  const offices = S.network.depots.filter((d) => d.region === region);
  const remote = p.tasks.filter((t) => t.action === "REMOTE_RESET");
  const blocked = p.tasks.filter((t) => t.action === "BLOCKED" || t.action === "NO_CAPABLE_TEAM");
  const nTeams = Object.values(p.routes).filter((r) => r.stops.length).length;
  const officeCards = offices.map((d) => {
    const teams = Object.values(p.routes).filter((r) => r.depot_id === d.depot_id);
    if (!teams.length) return "";
    const name = (d.name.match(/\(([^)]+)\)/) || [, d.name])[1];
    return `<div class="card office"><div class="office-head"><b>FME ${esc(name)}</b><span class="sub">${teams.length} team(s)</span></div>${teams.map((r) =>
      `<div class="team-row${S.filters.teams.has(r.team_id) ? " muted" : ""}"><div class="tn"><i style="background:${r.color}"></i>${esc(r.team_name)}
        <span class="sub">${esc(r.capabilities.join(", "))} · ${r.stops.length} stops · ${r.km} km · done ${esc(r.done_at || "–")}</span></div>
        <div class="route">${r.stops.length ? r.stops.map((s, i) => `${i ? '<span class="arr">→</span>' : ""}<span class="stop"><span class="pri ${s.priority}">${s.priority}</span>${esc(S.sitesById[s.site_id].name)}</span>`).join("") : '<span class="sub">Idle — standby</span>'}</div></div>`).join("")}</div>`;
  }).join("");
  const wx = S.context && S.context.weather && !S.context.weather.error ? S.context.weather : null;
  const wxWarn = wx && wx.overall_risk !== "Low" ? `<div class="card wx-warn"><span class="wx-icon">${wxIcons(wx.areas[0])}</span> <b>Weather ${esc(wx.overall_risk.toLowerCase())} risk</b> — ${esc(wx.areas[0].notes[0])} Peak ${wx.areas[0].peak_rain_mm_h} mm/h around ${esc(wx.areas[0].peak_rain_at)} in ${esc(wx.areas[0].name)}.</div>` : "";
  return head("Step 4 · Act", "Dispatch FME teams", "Each FME office sends its teams along a route ordered by value restored per hour. Map numbers now show the fix order.") +
    wxWarn + officeCards +
    (remote.length ? `<h4>Remote first — no truck roll</h4><div class="card">${remote.map((t) => `<div class="row-between"><span>${esc(t.site_name)} · ${esc(FAULT[t.fault])}</span>
      <button class="btn small" data-reset="${esc(t.site_id)}">Remote reset</button></div>`).join("")}</div>` : "") +
    (blocked.length ? `<h4>Not dispatched</h4><div class="card">${blocked.map((t) => `<div>${esc(t.site_name)} — <span class="status block">${esc(t.reasons[0] || "blocked")}</span></div>`).join("")}</div>` : "") +
    `<div class="approve-box"><b>Operator approval</b><div class="small" style="margin-top:4px">${disp ? `Dispatched (${esc(disp.plan_id)}) at T+${disp.dispatched_at_min} min.` : `Send work orders to ${nTeams} FME teams.`}</div>
      <div class="row-between"><button class="btn ghost small" data-ask="Write the field work orders for every team and dispatch them after my approval.">Let STEVIA dispatch</button>
      <button class="btn accent" id="btnDispatch">${disp ? "Re-dispatch plan" : "Approve & dispatch"}</button></div></div>`;
}

/* Step 5: monitor (live dashboard) */
const STATUS = { off: ["Off air", "var(--p1)"], isolated: ["Isolated", "var(--p1)"], degraded: ["Degraded", "var(--p2)"],
  battery: ["On battery", "var(--p3)"], restored: ["Restored", "var(--good)"], on: ["On air", "var(--good)"] };
function spark(vals, w = 64, h = 18) {
  if (!vals || vals.length < 2) return `<svg width="${w}" height="${h}"></svg>`;
  const max = Math.max(...vals, 1);
  const pts = vals.map((v, i) => `${(i / (vals.length - 1)) * w},${h - 2 - (v / max) * (h - 4)}`).join(" ");
  return `<svg width="${w}" height="${h}" class="spark"><polyline points="${pts}" fill="none" stroke="var(--violet)" stroke-width="1.5"/></svg>`;
}
function revenueChart(sr) {
  const W = 560, H = 150, P = { l: 44, r: 10, t: 10, b: 22 };
  const n = sr.hours.length, maxH = sr.hours[n - 1] || 1;
  const maxV = Math.max(...sr.baseline, ...sr.stevia, 1);
  const x = (h) => P.l + (h / maxH) * (W - P.l - P.r), y = (v) => H - P.b - (v / maxV) * (H - P.t - P.b);
  const line = (arr, from, to) => arr.map((v, i) => [sr.hours[i], v]).filter(([h]) => h >= from && h <= to).map(([h, v]) => `${x(h).toFixed(1)},${y(v).toFixed(1)}`).join(" ");
  const ticks = [0, 0.5, 1].map((f) => `<text x="${P.l - 6}" y="${y(maxV * f) + 4}" text-anchor="end" class="ax">${fmtM(maxV * f)}</text>
    <line x1="${P.l}" x2="${W - P.r}" y1="${y(maxV * f)}" y2="${y(maxV * f)}" class="grid"/>`).join("");
  const xt = [0, 0.5, 1].map((f) => { const i = Math.round((n - 1) * f); return `<text x="${x(sr.hours[i])}" y="${H - 6}" text-anchor="middle" class="ax">${esc(sr.clock[i])}</text>`; }).join("");
  const now = sr.now_h;
  return `<svg viewBox="0 0 ${W} ${H}" class="revchart" role="img" aria-label="Cumulative revenue lost, STEVIA vs baseline MTTR">
    ${ticks}${xt}
    <polyline points="${line(sr.baseline, 0, maxH)}" fill="none" stroke="var(--muted)" stroke-width="2" stroke-dasharray="5 4"/>
    <polyline points="${line(sr.stevia, 0, now)}" fill="none" stroke="var(--magenta)" stroke-width="2.5"/>
    <polyline points="${line(sr.stevia, now, maxH)}" fill="none" stroke="var(--magenta)" stroke-width="2" stroke-dasharray="2 3" opacity=".7"/>
    <line x1="${x(now)}" x2="${x(now)}" y1="${P.t}" y2="${H - P.b}" stroke="var(--violet)" stroke-width="1"/>
    <text x="${x(now) + 4}" y="${P.t + 10}" class="ax">now</text></svg>
    <div class="chart-key"><span><i style="background:var(--magenta)"></i>STEVIA (solid = actual, dotted = plan)</span><span><i class="dash"></i>Baseline MTTR (today's process)</span></div>`;
}
function stepMonitor() {
  const v = S.view, st = v.status, m = S.monitor;
  const controls = `<div class="card"><div class="row-between"><b>Simulation clock ${esc(st.clock_now)}</b>
      <span class="sub">${v.dispatch ? "Plan dispatched" : "Not dispatched yet"}</span></div>
    <div class="controls-row"><button class="btn ${S.live ? "" : "accent"} small" id="btnLive">${S.live ? "Pause live" : "Play live"}</button>
      <button class="btn small" id="btnAdvance">+30 min</button>
      <button class="btn small" id="btnInject" ${st.scripted_alarms_pending ? "" : "disabled"}>New alarm${st.scripted_alarms_pending ? ` (${st.scripted_alarms_pending})` : ""}</button>
      <button class="btn small" id="btnReplan">Re-plan</button><button class="btn ghost small" id="btnReset">Reset incident</button></div>
    ${!v.dispatch ? '<div class="sub" style="margin-top:6px">Play live and +30 min dispatch the current plan first; new tasks are re-dispatched automatically while the clock runs.</div>' : ""}</div>`;
  if (!m) return head("Step 5 · Monitor", "Live restoration monitor", "Telemetry, revenue and MTTR against the baseline, updating as the clock runs.") + controls + '<div class="card muted">Loading live data…</div>';
  const t = m.totals;
  const redispatch = t.undispatched ? `<div class="approve-box"><b>${t.undispatched} new task(s) not dispatched yet</b>
      <div class="row-between"><span class="small">The plan changed after a new alarm. Approve to send updated work orders.</span>
      <button class="btn accent small" id="btnDispatch">Approve re-dispatch</button></div></div>` : "";
  const kpis = `<div class="bignums mon">
      <div class="bn"><div class="l">Revenue at risk now</div><div class="v">IDR ${fmtM(t.revenue_at_risk_idr_h)}</div><div class="s">per hour · lost so far ${fmtM(t.revenue_lost_so_far_idr)}</div></div>
      <div class="bn hl"><div class="l">Saved vs baseline MTTR</div><div class="v good">IDR ${fmtM(t.saving_realized_idr)}</div><div class="s">realized · ${fmtM(t.saving_projected_idr)} projected at finish</div></div>
      <div class="bn"><div class="l">Sites on air</div><div class="v">${t.sites_on} / ${t.sites_impacted}</div><div class="s">traffic ${fmtTB(t.traffic_now_gb_h)}/h of ${fmtTB(t.traffic_normal_gb_h)}/h</div></div>
      <div class="bn"><div class="l">Avg MTTR</div><div class="v">${t.avg_stevia_mttr_h} h</div><div class="s">vs baseline ${t.avg_baseline_mttr_h} h · ${t.faster_count} faster, ${t.slower_count} slower</div></div></div>`;
  const tabs = `<div class="segmented mon-tabs"><button class="btn ${S.monTab === "mttr" ? "on" : ""}" data-montab="mttr">Work &amp; revenue protected</button>
      <button class="btn ${S.monTab === "telemetry" ? "on" : ""}" data-montab="telemetry">Site telemetry</button></div>`;
  const tele = `<table class="mon-table"><thead><tr><th>Site</th><th>Status</th><th class="num">Traffic now</th><th>Trend</th><th class="num">Cells</th></tr></thead><tbody>${m.telemetry.map((x) => {
      const [label, col] = STATUS[x.status];
      const pct = x.normal_gb_h ? Math.min(100, Math.round((100 * x.traffic_gb_h) / x.normal_gb_h)) : 0;
      return `<tr><td>${esc(x.site_name)}<div class="sub">${esc(x.note || x.site_id)}${x.team_on_site ? " · team on site" : ""}</div></td>
        <td><span class="stat" style="--c:${col}"><i></i>${label}</span></td>
        <td class="num">${x.traffic_gb_h} GB/h<div class="tbar"><span style="width:${pct}%"></span></div><div class="sub">normal ${x.normal_gb_h}</div></td>
        <td>${spark(S.tele[x.site_id])}</td><td class="num">${x.cells_on}/${x.cells}</td></tr>`; }).join("")}</tbody></table>`;
  const nextIds = new Set(Object.values(S.plan.routes).map((r) => r.stops.find((x) => x.sequence >= 1)).filter(Boolean).map((x) => x.site_id));
  const statusOf = (r) => {
    if (r.state === "restored") return ["Restored", "var(--good)"];
    if (r.state === "in_progress") return ["On site", "var(--p2)"];
    if (r.state === "blocked") return ["Blocked", "var(--p1)"];
    if (r.state === "unplanned") return ["No team", "var(--p1)"];
    if (!r.dispatched) return ["Not dispatched", "var(--muted)"];
    return nextIds.has(r.site_id) ? ["En route", "var(--violet)"] : ["Queued", "var(--muted)"];
  };
  const tip = "Average time to restore this site over the last 3 months under today's process (manual triage and dispatch), counted from outage start. Synthetic baseline for the lab.";
  const mttr = `<table class="mon-table work"><thead><tr><th>Site</th><th>Team</th><th>Status</th>
      <th class="num"><span class="tip" title="${esc(tip)}" tabindex="0">Baseline MTTR <i>?</i></span></th>
      <th class="num">Revenue/h</th><th class="num">Resolution time</th><th class="num">Revenue protected</th></tr></thead><tbody>${m.tasks.map((r) => {
      const [label, col] = statusOf(r);
      const confirm = ["in_progress", "planned"].includes(r.state) && r.dispatched ? `<button class="link" data-restore="${esc(r.site_id)}">Confirm fix</button>` : "";
      return `<tr><td>${r.priority ? `<span class="pri ${r.priority}">${r.priority}</span> ` : ""}${esc(r.site_name)}${r.affected_sites.length > 1 ? `<span class="flag">+${r.affected_sites.length - 1}</span>` : ""}
          <div class="sub">${esc(FAULT[r.fault] || r.fault)}</div></td>
        <td>${esc(r.team_name || (r.fault === "BBU_HANG" ? "NOC (remote)" : "–"))}</td>
        <td><span class="stat" style="--c:${col}"><i></i>${label}</span>${confirm ? `<div>${confirm}</div>` : ""}</td>
        <td class="num" title="${esc(tip)}">${r.baseline_mttr_h} h</td>
        <td class="num">IDR ${fmtM(r.revenue_idr_h)}</td>
        <td class="num"><b class="${r.faster ? "fast" : r.slower ? "slow" : ""}">${r.state === "blocked" ? "–" : `${r.stevia_mttr_h} h`}</b>
          <div class="sub">${r.state === "restored" ? `restored ${esc(r.restore_at)}` : r.state === "blocked" ? "access blocked" : `ETA ${esc(r.restore_at || "–")}`}</div></td>
        <td class="num"><b class="${r.saving_idr > 0 ? "fast" : r.saving_idr < 0 ? "slow" : ""}">${r.saving_idr > 0 ? "+" : ""}IDR ${fmtM(r.saving_idr)}</b>
          <div class="sub">${r.projected ? "projected" : r.state === "restored" ? "realized" : ""}</div></td></tr>`; }).join("")}
      <tr class="tot"><td colspan="3">Total · ${t.restored} of ${t.tasks} restored</td><td class="num">${t.avg_baseline_mttr_h} h avg</td><td></td>
        <td class="num">${t.avg_stevia_mttr_h} h avg</td><td class="num"><b class="fast">+IDR ${fmtM(t.saving_projected_idr)}</b><div class="sub">realized ${fmtM(t.saving_realized_idr)}</div></td></tr></tbody></table>
      <p class="sub">Revenue protected = (baseline MTTR − resolution time) × revenue per hour. Resolution time is actual once restored, otherwise the planned ETA.</p>`;
  return head("Step 5 · Monitor", "Live restoration monitor", "Telemetry, revenue and MTTR against the baseline, updating as the clock runs.") + controls + redispatch + kpis +
    `<div class="card chart-card"><div class="row-between"><b>Revenue lost over time</b><span class="sub">cumulative, IDR</span></div>${revenueChart(m.series)}</div>` +
    tabs + (S.monTab === "telemetry" ? tele : mttr) +
    `<details class="tune"><summary>Event log</summary><ul class="events">${(v.events || []).slice().reverse().slice(0, 12).map((e) => `<li><span class="t">T+${e.at_min} min</span><span>${esc(e.text)}</span></li>`).join("") || '<li class="muted">No events yet.</li>'}</ul></details>`;
}
async function loadMonitor() {
  S.monitor = await api(`/api/monitor/${S.inc}`);
  if (S.teleClock !== S.monitor.clock_min) {
    S.teleClock = S.monitor.clock_min;
    for (const x of S.monitor.telemetry) (S.tele[x.site_id] = S.tele[x.site_id] || []).push(x.traffic_gb_h);
    for (const k of Object.keys(S.tele)) if (S.tele[k].length > 24) S.tele[k] = S.tele[k].slice(-24);
  }
}
// Time only moves with a dispatched plan: dispatch first, and re-dispatch
// automatically when a new alarm changes the plan while the clock runs.
async function ensureDispatched() {
  if (!S.view.dispatch) {
    const r = await post(`/api/incidents/${S.inc}/dispatch`);
    toast("Plan dispatched", `${r.work_orders} work orders${r.remote_resets?.length ? ` and ${r.remote_resets.length} remote reset` : ""} sent before the clock runs`);
    await refresh();
  }
}
async function autoRedispatch() {
  if (S.view.dispatch && S.monitor && S.monitor.totals.undispatched) {
    const n = S.monitor.totals.undispatched;
    await post(`/api/incidents/${S.inc}/dispatch`);
    toast("Re-dispatched", `${n} new task(s) sent to FME teams (auto-approved while the clock runs)`);
    await refresh();
  }
}
function stopLive() { if (S.live) { clearInterval(S.live); S.live = null; } }
async function liveTick() {
  if (S.step !== 5) return stopLive();
  try {
    await ensureDispatched();
    await post(`/api/incidents/${S.inc}/advance`, { minutes: 10 });
    await refresh({ replan: true });
    await autoRedispatch();
    const t = S.monitor && S.monitor.totals;
    if (t && t.restored >= t.tasks - S.monitor.tasks.filter((r) => r.state === "blocked").length) { stopLive(); toast("All sites restored", `Realized saving vs baseline MTTR: IDR ${fmtM(t.saving_realized_idr)}`); renderStep(false); }
  } catch (e) { stopLive(); toast("Live update stopped", e.message); }
}
async function toggleLive() {
  if (S.live) { stopLive(); return renderStep(false); }
  await ensureDispatched();
  S.live = setInterval(liveTick, 2500);
  await refresh();
}

/* Step 6: outcome */
function stepOutcome() {
  const c = S.decision, m = S.monitor;
  if (!c || !m) return head("Step 6 · Outcome", "Value protected", "Loading…");
  const o = c.results.optimized, tr = c.results.traffic_only, fi = c.results.fifo, t = m.totals;
  const crit = o.critical_outage_h > 0 || tr.critical_outage_h > 0;
  const allDone = t.restored >= t.tasks - m.tasks.filter((r) => r.state === "blocked").length;
  return head("Step 6 · Outcome", "Value protected", "Two lenses: STEVIA against today's baseline MTTR, and STEVIA's decision against naive dispatch.") +
    `<h4>Against baseline MTTR (today's manual process)</h4><div class="outcome-big">
      <div class="bn hl"><div class="l">Revenue saved</div><div class="v good">IDR ${fmtM(allDone ? t.saving_realized_idr : t.saving_projected_idr)}</div>
        <div class="s">${allDone ? "realized, all sites restored" : `projected at finish · ${fmtM(t.saving_realized_idr)} realized so far`} · baseline impact ${fmtM(t.baseline_revenue_idr)}</div></div>
      <div class="bn"><div class="l">Faster restoration</div><div class="v good">${t.avg_stevia_mttr_h} h</div>
        <div class="s">average MTTR vs ${t.avg_baseline_mttr_h} h baseline · ${t.faster_count} sites faster, ${t.slower_count} slower</div></div></div>
    <h4>Against naive dispatch · decided at ${esc(c.now_clock)}${c.frozen ? " (frozen at dispatch)" : ""}</h4><div class="outcome-big">
      <div class="bn"><div class="l">Revenue protection</div><div class="v good">IDR ${fmtM(c.savings_vs.fifo.impact_saved_idr)}</div>
        <div class="s">less business impact than first-come-first-served (−${c.savings_vs.fifo.impact_saved_pct}%), IDR ${fmtM(c.savings_vs.traffic_only.impact_saved_idr)} vs traffic-only</div></div>
      <div class="bn"><div class="l">Faster response</div><div class="v good">${crit ? `${o.critical_outage_h} h` : `${o.all_restored_by_h} h`}</div>
        <div class="s">${crit ? `critical-site outage, vs ${tr.critical_outage_h} h with traffic-only dispatch` : `to restore all sites, vs ${tr.all_restored_by_h} h traffic-only`}</div></div>
      <div class="bn"><div class="l">Churn prevention</div><div class="v good">${fmtN(c.savings_vs.traffic_only.subscriber_hours_saved)}</div>
        <div class="s">subscriber-hours avoided vs traffic-only · ${o.km_driven} km driven vs ${tr.km_driven} km</div></div></div>
    <div style="margin-top:14px" class="row-between"><span class="sub">Synthetic data · baseline MTTR is a historical-average assumption</span>
      <button class="btn accent small" data-ask="Write the bottom-line management report for this incident: revenue protected, churn prevented and faster response versus naive dispatch and versus baseline MTTR.">Ask STEVIA for the report</button></div>`;
}

/* ================= Data ================= */
async function refresh(opts = {}) {
  S.view = await api(`/api/incidents/${S.inc}`);
  S.plan = opts.replan ? await post(`/api/plan/${S.inc}`, { weights: S.weights, team_ids: S.teamIds }) : await api(`/api/plan/${S.inc}`);
  if (S.step === 5 || S.step === 6) await loadMonitor();
  if (S.step === 6) S.decision = await post(`/api/compare/${S.inc}/decision`);
  $("clock").textContent = S.view.status.clock_now;
  if (S.step === 1 && S.streamed) S.shownAlarms = S.view.alarms.length;
  renderStepper(); drawMap(); renderStep(false);
}

async function selectIncident(id) {
  stopLive(); S.tele = {}; S.teleClock = null; S.monitor = null; S.decision = null;
  S.inc = id; S.step = 1; S.streamed = false; S.streaming = false; S.shownAlarms = 0; S.selected = null; S.fitted = false; S.teamIds = null;
  S.filters = { prio: new Set(), teams: new Set(), layers: new Set(["healthy"]) }; S.newSites = new Set();
  const m = incMeta();
  document.querySelectorAll(".region-btn").forEach((b) => b.classList.toggle("on", b.dataset.region === m.region_code));
  const reg = (S.network.assumptions.regions || {})[m.region_code];
  if (reg) map.setView(reg.center, reg.zoom);
  $("toasts").innerHTML = "";
  $("chat").innerHTML = "";
  await refresh();
  loadContext();
  toast("New incident detected", `${m.incident_id} · ${S.view.alarms.length} alarms · ${m.region}`, { label: "Open alarm console", fn: () => { goStep(1).then(streamAlarms); } });
}

/* ================= Agent drawer ================= */
const QUICK = [
  ["Triage & prioritize", "Triage this incident, give me the prioritized site fix list with field team routes and the bottom line, then execute the remote resets and dispatch the teams - I will approve each action here."],
  ["Explain the top P1", "Explain in 4 bullets why the top P1 site is first: traffic, subscribers by segment, business impact and distance."],
  ["Field conditions", "Check the live weather and latest news for this incident's area. What could slow our field teams or explain the root causes? Cite sources and dates."],
  ["Re-plan after new alarm", "A new alarm arrived. Re-plan, tell me what changed versus the previous plan, and re-dispatch the teams - I will approve it here."],
  ["Management report", "Write the bottom-line management report for this incident: revenue protected, churn prevented and faster response versus naive dispatch."],
];
function openDrawer(prompt) {
  $("drawer").classList.add("open"); $("drawer").setAttribute("aria-hidden", "false");
  if (prompt) sendChat(prompt);
}
function addMsg(kind, html) {
  const div = document.createElement("div");
  div.className = `msg ${kind}`; div.innerHTML = html;
  $("chat").appendChild(div); $("chat").scrollTop = $("chat").scrollHeight;
  return div;
}
const toolCards = {};
function onAgentEvent(ev) {
  if (ev.type === "assistant") addMsg("assistant", md(ev.text));
  else if (ev.type === "status") addMsg("status", esc(ev.text));
  else if (ev.type === "tool_start") {
    const div = document.createElement("div");
    div.className = "toolcard";
    const args = Object.entries(ev.args || {}).map(([k, v]) => `${k}=${typeof v === "string" ? v.slice(0, 60) : v}`).join(", ");
    div.innerHTML = `<span class="tname">${esc(ev.name)}</span><span class="targs">(${esc(args)})</span>`;
    $("chat").appendChild(div); toolCards[ev.id] = div;
  } else if (ev.type === "tool_end") {
    const div = toolCards[ev.id];
    if (div) { div.classList.add("done"); div.insertAdjacentHTML("beforeend", `<details><summary>result</summary><pre>${esc(ev.preview)}</pre></details>`); }
    if (/prioritize|dispatch|remote_reset|mark_site/.test(ev.name || "")) refresh().catch(() => {});
  } else if (ev.type === "approval") {
    const div = addMsg("approval", `<h5>Approval required</h5>${ev.actions.map((a) => `<div><b>${esc(a.name)}</b> <code>${esc(JSON.stringify(a.args))}</code></div>`).join("")}
      <div class="btns"><button class="btn accent small" data-d="approve">Approve</button><button class="btn small" data-d="reject">Reject</button></div>`);
    div.querySelectorAll("button").forEach((b) => b.addEventListener("click", async () => {
      const ok = b.dataset.d === "approve";
      div.querySelectorAll("button").forEach((x) => (x.disabled = true));
      div.insertAdjacentHTML("beforeend", `<div class="small muted">${ok ? "Approved" : "Rejected"}</div>`);
      await post("/api/agent/approve", { run_id: S.runId, decisions: ev.actions.map(() => (ok ? { type: "approve" } : { type: "reject", message: "Rejected by the NOC operator." })) });
    }));
  } else if (ev.type === "error") addMsg("error", esc(ev.text));
  $("chat").scrollTop = $("chat").scrollHeight;
}
async function sendChat(text) {
  if (!text.trim()) return;
  addMsg("user", esc(text));
  $("btnSend").disabled = true;
  const { run_id } = await post("/api/agent/chat", { message: text, incident_id: S.inc });
  S.runId = run_id;
  if (S.es) S.es.close();
  const es = new EventSource(`/api/agent/stream/${run_id}`);
  S.es = es;
  es.onmessage = (m) => {
    const ev = JSON.parse(m.data);
    onAgentEvent(ev);
    if (ev.type === "done" || ev.type === "error") { es.close(); $("btnSend").disabled = false; refresh().catch(() => {}); loadBriefs(); }
  };
  es.onerror = () => { es.close(); $("btnSend").disabled = false; };
}
async function loadBriefs() {
  const b = await api(`/api/briefs/${S.inc}`);
  $("briefs").innerHTML = b.briefs.length ? b.briefs.map((x) => `<div class="brief-file">${esc(x.name)}</div>${md(x.markdown)}`).join("")
    : '<p class="muted">No brief yet. Ask STEVIA to triage and prioritize this incident.</p>';
}

/* ================= Wiring ================= */
async function busy(btn, fn) {
  if (btn) btn.disabled = true;
  try { await fn(); } catch (e) { toast("Something went wrong", e.message); } finally { if (btn) btn.disabled = false; }
}

async function init() {
  initMap();
  S.network = await api("/api/network");
  S.network.sites.forEach((s) => (S.sitesById[s.site_id] = s));
  S.network.teams.forEach((t) => (S.teamsById[t.team_id] = t));
  S.incidents = await api("/api/incidents");
  const regions = S.network.assumptions.regions || {};
  const groups = {};
  S.incidents.forEach((i) => (groups[i.region_code] = groups[i.region_code] || []).push(i));
  $("incidentSelect").innerHTML = Object.entries(groups).map(([code, list]) => `<optgroup label="${esc((regions[code] || {}).name || code)}">${list.map((i) =>
    `<option value="${esc(i.incident_id)}">${esc(i.incident_id)} · ${esc(i.title)}</option>`).join("")}</optgroup>`).join("");
  $("regionBtns").innerHTML = Object.keys(groups).map((code) => `<button class="btn region-btn" data-region="${esc(code)}">${esc((regions[code] || {}).name || code)}</button>`).join("");
  $("quick").innerHTML = QUICK.map(([l, q]) => `<button data-q="${esc(q)}">${esc(l)}</button>`).join("");

  $("regionBtns").addEventListener("click", (e) => {
    const b = e.target.closest("[data-region]"); if (!b) return;
    const first = groups[b.dataset.region][0];
    $("incidentSelect").value = first.incident_id; selectIncident(first.incident_id);
  });
  $("incidentSelect").addEventListener("change", (e) => selectIncident(e.target.value));
  $("stepper").addEventListener("click", (e) => { const b = e.target.closest("[data-step]"); if (b) goStep(+b.dataset.step); });
  $("btnPrev").addEventListener("click", () => goStep(S.step - 1));
  $("btnNext").addEventListener("click", () => (S.step < 6 ? goStep(S.step + 1) : selectIncident(S.inc)));
  $("legend").addEventListener("click", onLegendClick);
  $("btnAsk").addEventListener("click", () => openDrawer());
  let resetArmed = null;
  $("btnResetAll").addEventListener("click", async (e) => {
    const btn = e.currentTarget;
    if (!resetArmed) {
      btn.textContent = "Click again to reset all"; btn.classList.add("danger");
      resetArmed = setTimeout(() => { resetArmed = null; btn.textContent = "Reset all"; btn.classList.remove("danger"); }, 3500);
      return;
    }
    clearTimeout(resetArmed); resetArmed = null;
    btn.textContent = "Reset all"; btn.classList.remove("danger");
    await busy(btn, async () => {
      stopLive();
      const r = await post("/api/reset-all");
      S.contextFor = null;
      $("briefs").innerHTML = "";
      await selectIncident(S.inc);
      toast("Everything reset", `${r.incidents.length} incidents back to the start${r.documents_removed ? `, ${r.documents_removed} generated document(s) cleared` : ""}`);
    });
  });
  $("btnCloseDrawer").addEventListener("click", () => { $("drawer").classList.remove("open"); $("drawer").setAttribute("aria-hidden", "true"); });
  document.querySelectorAll(".dtab").forEach((t) => t.addEventListener("click", () => {
    document.querySelectorAll(".dtab").forEach((x) => x.classList.toggle("active", x === t));
    document.querySelectorAll(".dpanel").forEach((p) => p.classList.toggle("active", p.id === `dpanel-${t.dataset.dtab}`));
    if (t.dataset.dtab === "brief") loadBriefs();
  }));
  $("quick").addEventListener("click", (e) => { const b = e.target.closest("[data-q]"); if (b) sendChat(b.dataset.q); });
  $("btnRefreshBrief").addEventListener("click", loadBriefs);
  $("chatForm").addEventListener("submit", (e) => { e.preventDefault(); const t = $("chatText").value; $("chatText").value = ""; sendChat(t); });
  $("chatText").addEventListener("keydown", (e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); $("chatForm").requestSubmit(); } });
  $("btnNewThread").addEventListener("click", async () => { await post("/api/agent/new-thread", { message: "-", incident_id: S.inc }); $("chat").innerHTML = ""; addMsg("status", "New conversation started."); });

  // Step panel actions (delegated).
  $("stepBody").addEventListener("input", (e) => {
    const map_ = { wRev: "revenue", wChurn: "churn", wSla: "sla", wCrit: "critical_penalty_idr_h" };
    const k = map_[e.target.id]; if (!k) return;
    const v = Number(e.target.value);
    $(`${e.target.id}v`).textContent = v;
    S.weights[k] = k === "critical_penalty_idr_h" ? v * 1e6 : v;
  });
  $("stepBody").addEventListener("click", async (e) => {
    const t = e.target;
    if (t.closest("[data-g]")) return onLegendClick(e);
    const row = t.closest("tr[data-task]"); if (row && S.step === 3) return selectTask(row.dataset.task);
    const ask = t.closest("[data-ask]"); if (ask) return openDrawer(ask.dataset.ask);
    const mt = t.closest("[data-montab]"); if (mt) { S.monTab = mt.dataset.montab; return renderStep(false); }
    const rs = t.closest("[data-reset]");
    if (rs) return busy(rs, async () => { const r = await post(`/api/incidents/${S.inc}/remote-reset`, { site_id: rs.dataset.reset }); toast("Remote reset", r.message); await refresh(); });
    const rd = t.closest("[data-restore]");
    if (rd) return busy(rd, async () => { await post(`/api/incidents/${S.inc}/restore`, { site_id: rd.dataset.restore, note: "confirmed in console" }); toast("Site restored", `${rd.dataset.restore} confirmed — plan updated`); await refresh({ replan: true }); });
    switch (t.id) {
      case "btnStream": return streamAlarms();
      case "btnLive": return busy(null, toggleLive);
      case "btnApplyTune": return busy(t, () => refresh({ replan: true }));
      case "btnDispatch": return busy(t, async () => { const r = await post(`/api/incidents/${S.inc}/dispatch`); toast("Plan dispatched", `${r.work_orders} work orders sent to FME teams${r.remote_resets?.length ? `, ${r.remote_resets.length} remote reset executed` : ""}`); await refresh({ replan: true }); });
      case "btnAdvance": return busy(t, async () => {
        await ensureDispatched();
        const r = await post(`/api/incidents/${S.inc}/advance`, { minutes: 30 });
        if (r.auto_restored?.length) toast("Field update", `Restored: ${r.auto_restored.join(", ")}`);
        await refresh({ replan: true });
        await autoRedispatch();
      });
      case "btnInject": return busy(t, async () => {
        const r = await post(`/api/incidents/${S.inc}/inject`);
        if (r.ok) { r.injection.alarms.forEach((a) => S.newSites.add(a.site_id)); toast("New alarm", r.message); }
        await refresh({ replan: true });
      });
      case "btnReplan": return busy(t, () => refresh({ replan: true }));
      case "btnReset": return busy(t, async () => { stopLive(); await post(`/api/incidents/${S.inc}/reset`); await selectIncident(S.inc); });
    }
  });

  await selectIncident(S.incidents[0].incident_id);
}
init().catch((e) => toast("Failed to load", e.message));
