/* STEVIA console - incident site-fix prioritization */
"use strict";

const S = {
  network: null, sitesById: {}, teamsById: {}, incidents: [], inc: null,
  plan: null, compare: null, view: null, selected: null,
  weights: { revenue: 1, churn: 1, sla: 1, critical_penalty_idr_h: 15000000 },
  teamIds: null, charts: {}, runId: null, es: null,
};
const PCOL = { P1: "#c62828", P2: "#e8710a", P3: "#e6b800", P4: "#2f6db3" };
const FAULT_NAMES = {
  FIBER_CUT: "Fiber cut", MW_LINK_DOWN: "MW link down", MAINS_FAILURE: "Mains failure",
  POWER_SITE_DOWN: "Down, no power", RRU_FAULT: "RRU fault", BBU_HANG: "BBU hang",
  VSWR_DEGRADED: "High VSWR", SITE_ISOLATED: "Isolated",
};
const $ = (id) => document.getElementById(id);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const fmtM = (v) => (v == null ? "-" : `${(v / 1e6).toLocaleString(undefined, { maximumFractionDigits: 1, minimumFractionDigits: 1 })}M`);
const fmtN = (v) => (v == null ? "-" : Number(v).toLocaleString());
const md = (text) => {
  try { return DOMPurify.sanitize(marked.parse(text || "")); } catch (e) { return esc(text); }
};

async function api(path, opts = {}) {
  const res = await fetch(path, { headers: { "Content-Type": "application/json" }, ...opts });
  if (!res.ok) throw new Error(`${res.status} ${await res.text()}`);
  return res.json();
}
const post = (path, body) => api(path, { method: "POST", body: JSON.stringify(body || {}) });

/* ---------------- Map ---------------- */
let map, layers = {};
function initMap() {
  map = L.map("map", { zoomControl: true, preferCanvas: false }).setView([-6.215, 106.83], 12);
  // OpenStreetMap tiles; the "Dark" base layer is the same tiles with a CSS
  // filter (no API key needed). Only tiles need internet; the app works without.
  const osmOpts = { maxZoom: 19, attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors' };
  const dark = L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", osmOpts);
  const street = L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", osmOpts);
  street.addTo(map);
  $("map").classList.add("muted-tiles");
  L.control.layers({ "Street": street, "Dark": dark }, {}, { position: "topright" }).addTo(map);
  map.on("baselayerchange", (e) => {
    $("map").classList.toggle("dark-tiles", e.name === "Dark");
    $("map").classList.toggle("muted-tiles", e.name === "Street");
  });
  for (const k of ["base", "links", "routes", "depots", "tasks"]) layers[k] = L.layerGroup().addTo(map);
}

function drawBase() {
  layers.base.clearLayers();
  const restored = (S.view && S.view.restored_sites) || {};
  const taskSites = new Set((S.plan?.tasks || []).flatMap((t) => t.affected_sites));
  for (const s of S.network.sites) {
    if (taskSites.has(s.site_id)) continue;
    const isRestored = s.site_id in restored;
    const m = L.circleMarker([s.lat, s.lon], {
      radius: s.is_hub ? 4.5 : 3.5, color: isRestored ? "#3c8d5a" : "#7d8794",
      fillColor: isRestored ? "#3c8d5a" : "#ffffff", fillOpacity: 1, weight: s.is_hub ? 1.5 : 1,
    });
    m.bindTooltip(`${esc(s.site_id)} ${esc(s.name)}${isRestored ? " - restored" : ""}${s.critical ? " - " + esc(s.critical) : ""}`);
    m.addTo(layers.base);
  }
  layers.depots.clearLayers();
  const inc = S.incidents.find((i) => i.incident_id === S.inc);
  for (const d of S.network.depots) {
    const short = (d.name.match(/\(([^)]+)\)/) || [, d.name])[1];
    const inRegion = !inc || d.region === inc.region_code;
    const icon = L.divIcon({ className: "", iconSize: null, iconAnchor: [9, 9],
      html: `<div class="fme-pin${inRegion ? "" : " off"}"><span class="fme-mark">FME</span><span class="fme-label">${esc(short)}</span></div>` });
    L.marker([d.lat, d.lon], { icon, zIndexOffset: 2000 })
      .bindPopup(() => fmePopup(d), { maxWidth: 320 })
      .addTo(layers.depots);
  }
}

function fmePopup(d) {
  const teams = Object.values(S.teamsById).filter((t) => t.depot_id === d.depot_id);
  const routes = (S.plan && S.plan.routes) || {};
  const rows = teams.map((t) => {
    const r = routes[t.team_id];
    if (!r) return `<tr><td><span class="tl" style="background:${t.color}"></span>${esc(t.name)}</td><td colspan="3" class="sub">Not assigned to this incident</td></tr>`;
    const stops = r.stops.map((st) => `${esc(st.site_id.split("-").slice(1).join("-"))}`).join(" → ") || "Idle";
    return `<tr><td><span class="tl" style="background:${t.color}"></span>${esc(t.name)}</td><td class="num">${r.stops.length}</td><td class="num">${r.km}</td><td class="num">${esc(r.done_at || "–")}</td></tr>
      <tr><td colspan="4" class="sub">${stops}</td></tr>`;
  }).join("");
  return `<div class="popup"><h4>${esc(d.name)}</h4>
    <div class="sub">${esc(d.depot_id)} · ${teams.length} FME team(s) · ${esc(teams.flatMap((t) => t.capabilities).filter((v, i, a) => a.indexOf(v) === i).join(", "))}</div>
    <table class="fme-table"><thead><tr><th>Team</th><th class="num">Stops</th><th class="num">km</th><th class="num">Done</th></tr></thead><tbody>${rows}</tbody></table></div>`;
}

function drawPlan() {
  layers.tasks.clearLayers(); layers.links.clearLayers(); layers.routes.clearLayers();
  if (!S.plan) return;
  const bounds = [];
  // Isolated downstream sites: dashed link to the hub.
  for (const t of S.plan.tasks) {
    if (t.affected_sites.length > 1) {
      for (const sid of t.affected_sites.slice(1)) {
        const s = S.sitesById[sid];
        L.polyline([[t.lat, t.lon], [s.lat, s.lon]], { color: PCOL[t.priority], weight: 1.5, dashArray: "4 5", opacity: 0.8 }).addTo(layers.links);
        L.circleMarker([s.lat, s.lon], { radius: 5, color: PCOL[t.priority], fillColor: "#fff", fillOpacity: 1, weight: 2 })
          .bindTooltip(`${esc(sid)} ${esc(s.name)} - isolated by hub ${esc(t.site_id)}`).addTo(layers.links);
        bounds.push([s.lat, s.lon]);
      }
    }
  }
  // Team routes.
  const legendTeams = [];
  for (const r of Object.values(S.plan.routes)) {
    legendTeams.push(`<div><span class="tl" style="background:${r.color}"></span>${esc(r.team_name)} · ${r.stops.length} stops · ${r.km} km</div>`);
    if (!r.stops.length) continue;
    const pts = [[r.start.lat, r.start.lon], ...r.stops.map((s) => [s.lat, s.lon])];
    L.polyline(pts, { color: "#fff", weight: 6, opacity: 0.8 }).addTo(layers.routes);
    L.polyline(pts, { color: r.color, weight: 3, opacity: 0.95 }).addTo(layers.routes);
    r.stops.forEach((s, i) => {
      const a = pts[i], b = pts[i + 1];
      const mid = [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2];
      L.marker(mid, { interactive: false, icon: L.divIcon({ className: "", html: `<div class="seq-label" style="color:${r.color}">${esc(r.team_name.replace("Team ", ""))} ${s.sequence || "now"}</div>`, iconSize: null }) }).addTo(layers.routes);
    });
  }
  $("legendTeams").innerHTML = legendTeams.join("");
  // Task markers with rank numbers.
  for (const t of S.plan.tasks) {
    const size = Math.max(20, Math.min(32, 19 + t.impact_score / 8));
    const cls = ["rank-icon", t.priority, t.is_hub ? "hub" : ""].join(" ");
    const icon = L.divIcon({ className: "", iconSize: [size, size], iconAnchor: [size / 2, size / 2],
      html: `<div class="${cls}" style="width:${size}px;height:${size}px;background:${PCOL[t.priority]}">${t.rank}</div>` });
    const m = L.marker([t.lat, t.lon], { icon, zIndexOffset: 1000 - t.rank });
    m.bindPopup(popupHtml(t));
    m.on("click", () => selectTask(t.task_id, false));
    m.addTo(layers.tasks);
    t._marker = m;
    bounds.push([t.lat, t.lon]);
  }
  if (bounds.length && !S._fitted) { map.fitBounds(bounds, { padding: [40, 40], maxZoom: 13 }); S._fitted = true; }
}

function popupHtml(t) {
  return `<div class="popup"><h4><span class="pri ${t.priority}">${t.priority}</span> ${t.rank}. ${esc(t.site_name)}</h4>
    <div class="sub">${esc(t.site_id)} · ${esc(t.fault_label)}</div>
    <div>${esc(actionText(t))} · restore ${esc(t.eta_restore || "-")}</div>
    <ul>${t.reasons.map((r) => `<li>${esc(r)}</li>`).join("")}</ul></div>`;
}

function actionKind(t) {
  return { DISPATCH: "Dispatch", REMOTE_RESET: "Remote, no truck roll", IN_PROGRESS: "In progress",
    BLOCKED: "Access blocked", NO_CAPABLE_TEAM: "No capable team" }[t.action] || t.action;
}

function actionText(t) {
  if (t.action === "DISPATCH") return `${t.team_name} #${t.sequence}`;
  if (t.action === "REMOTE_RESET") return "NOC remote reset";
  if (t.action === "IN_PROGRESS") return `${t.team_name} (working)`;
  if (t.action === "BLOCKED") return "Blocked";
  return "No capable team";
}

/* ---------------- Fix list ---------------- */
function renderPlan() {
  const p = S.plan;
  if (!p) return;
  $("planMeta").textContent = `${p.plan_id} · ${p.teams_used.length} teams · computed at ${p.now_clock}${p.dispatched ? " · dispatched" : " · not dispatched"}`;
  $("fixBody").innerHTML = p.tasks.map((t) => `
    <tr data-task="${esc(t.task_id)}" class="${S.selected === t.task_id ? "sel" : ""}">
      <td class="num">${t.rank}</td>
      <td><span class="pri ${t.priority}">${t.priority}</span><div class="sub">${t.priority_score}</div></td>
      <td><span class="site-name">${esc(t.site_name)}</span>${t.critical ? '<span class="flag crit">Critical</span>' : ""}${t.is_hub && t.affected_sites.length > 1 ? `<span class="flag">Hub +${t.affected_sites.length - 1}</span>` : ""}<div class="sub">${esc(t.site_id)}</div></td>
      <td>${esc(FAULT_NAMES[t.fault] || t.fault)}${t.battery_remaining_h != null ? `<div class="sub">Battery ${t.battery_remaining_h} h</div>` : ""}</td>
      <td>${esc(actionText(t))}<div class="assign-kind ${t.action}">${esc(actionKind(t))}</div></td>
      <td class="num">${esc(t.eta_restore || "–")}</td>
      <td class="num">${fmtM(t.impact_rate_idr_h.total)}</td>
      <td>${t.action === "REMOTE_RESET" ? `<button class="row-btn" data-reset="${esc(t.site_id)}">Reset</button>` : `<button class="row-btn" data-restore="${esc(t.site_id)}" title="Mark this site restored">Restored</button>`}</td>
    </tr>`).join("");
  const s = p.summary, e = s.expected;
  $("kSites").textContent = `${s.sites_down_now}`;
  $("kSitesSub").textContent = `of ${s.tasks} fault tasks · ${s.sites_affected} sites affected`;
  $("kSubs").textContent = fmtN(s.subscribers_affected);
  $("kRate").textContent = `IDR ${fmtM(s.impact_rate_idr_h)}`;
  $("kRateSub").textContent = `per hour (revenue ${fmtM(s.revenue_rate_idr_h)})`;
  $("kPrio").innerHTML = ["P1", "P2", "P3", "P4"].map((k) => `<span>${s.priority_counts[k]}</span>`).join("");
  $("kRestore").textContent = `${e.all_restored_by_h} h`;
  $("kRestoreSub").textContent = `Critical sites ${e.critical_outage_h} h down · ${e.km_driven} km`;
}

function selectTask(taskId, fly = true) {
  S.selected = taskId;
  const t = S.plan.tasks.find((x) => x.task_id === taskId);
  document.querySelectorAll("#fixBody tr").forEach((tr) => tr.classList.toggle("sel", tr.dataset.task === taskId));
  if (!t) return;
  if (fly) { map.flyTo([t.lat, t.lon], 14, { duration: 0.6 }); setTimeout(() => t._marker && t._marker.openPopup(), 650); }
  const d = $("taskDetail");
  d.hidden = false;
  const r = t.impact_rate_idr_h;
  d.innerHTML = `<h4><span class="pri ${t.priority}">${t.priority}</span> ${t.rank}. ${esc(t.site_name)} <span class="sub">${esc(t.site_id)} · ${esc(t.area)}</span></h4>
    <div>${esc(t.fault_label)} · ${esc(actionText(t))} · arrive ${esc(t.eta_arrival || "–")} · restore ${esc(t.eta_restore || "–")}${t.travel_km != null ? ` · ${t.travel_km} km` : ""} · ${esc(t.sop || "")}</div>
    <dl>
      <dt>Priority score</dt><dd>${t.priority_score}</dd><dt>Revenue</dt><dd>IDR ${fmtM(r.revenue)}/h</dd>
      <dt>Impact score</dt><dd>${t.impact_score}</dd><dt>Churn</dt><dd>IDR ${fmtM(r.churn)}/h</dd>
      <dt>Field efficiency</dt><dd>${t.fix_score}</dd><dt>SLA</dt><dd>IDR ${fmtM(r.sla)}/h</dd>
      <dt>Urgency</dt><dd>${t.urgency}</dd><dt>Subscribers</dt><dd>${fmtN(t.subscribers_affected)}</dd>
    </dl>
    <ul>${t.reasons.map((x) => `<li>${esc(x)}</li>`).join("")}</ul>`;
}

/* ---------------- Bottom line ---------------- */
function renderCompare() {
  const c = S.compare;
  if (!c) return;
  const res = c.results, sv = c.savings_vs;
  const t = sv.traffic_only, f = sv.fifo;
  const crit = res.traffic_only.critical_outage_h - res.optimized.critical_outage_h;
  $("headline").innerHTML = `This plan avoids <b>IDR ${fmtM(t.impact_saved_idr)}</b> (${t.impact_saved_pct}%) of business impact vs traffic-only ranking
    and <b>IDR ${fmtM(f.impact_saved_idr)}</b> (${f.impact_saved_pct}%) vs first-come-first-served,
    saving <b>${fmtN(t.subscriber_hours_saved)}</b> subscriber-hours${crit > 0 ? ` and cutting critical-site outage by <b>${crit.toFixed(1)} h</b>` : ""}.`;
  $("kSaved").textContent = `IDR ${fmtM(t.impact_saved_idr)}`;
  $("kSavedSub").textContent = `${t.impact_saved_pct}% · ${fmtN(t.subscriber_hours_saved)} sub-hours`;
  const best = Math.min(...Object.values(res).map((r) => r.total_impact_idr));
  $("cmpBody").innerHTML = Object.entries(res).map(([k, r]) => `<tr class="${r.total_impact_idr === best ? "best" : ""}">
    <td>${esc(r.label)}</td><td>${fmtM(r.total_impact_idr)}</td><td>${fmtM(r.revenue_lost_idr)}</td><td>${fmtM(r.churn_exposure_idr)}</td>
    <td>${fmtM(r.sla_penalty_idr)}</td><td>${fmtN(r.subscriber_hours)}</td><td>${r.critical_outage_h}</td><td>${r.all_restored_by_h} h</td><td>${r.km_driven}</td></tr>`).join("");
  $("cmpNote").textContent = c.note;

  const labels = Object.values(res).map((r) => r.label.replace(" (impact + distance)", ""));
  const ds = [
    { label: "Revenue lost", data: Object.values(res).map((r) => r.revenue_lost_idr / 1e6), backgroundColor: "#1f3a5f" },
    { label: "Churn exposure", data: Object.values(res).map((r) => r.churn_exposure_idr / 1e6), backgroundColor: "#6d8fb5" },
    { label: "SLA penalty", data: Object.values(res).map((r) => r.sla_penalty_idr / 1e6), backgroundColor: "#c3d2e3" },
  ];
  const axis = { ticks: { color: "#6b7684" }, grid: { color: "#eceff2" } };
  if (S.charts.bars) S.charts.bars.destroy();
  S.charts.bars = new Chart($("chartBars"), {
    type: "bar", data: { labels, datasets: ds },
    options: { responsive: true, plugins: { legend: { labels: { color: "#4a5563", boxWidth: 10 } }, title: { display: true, text: "Business impact by dispatch strategy (IDR M)", color: "#1c2530", font: { weight: "600" } } },
      scales: { x: { ...axis, stacked: true }, y: { ...axis, stacked: true } } },
  });
  const colors = { optimized: "#1f3a5f", fifo: "#a4adb8", nearest: "#7f8b99", traffic_only: "#c62828" };
  if (S.charts.line) S.charts.line.destroy();
  S.charts.line = new Chart($("chartLine"), {
    type: "line",
    data: { labels: c.timeline.clock, datasets: Object.entries(c.timeline.series).map(([k, v]) => ({
      label: res[k].label.replace(" (impact + distance)", ""), data: v.map((x) => x / 1e6), borderColor: colors[k], backgroundColor: colors[k],
      borderWidth: k === "optimized" ? 2.5 : 1.5, borderDash: k === "optimized" ? [] : [4, 3], pointRadius: 0, tension: 0.25 })) },
    options: { responsive: true, plugins: { legend: { labels: { color: "#4a5563", boxWidth: 10 } }, title: { display: true, text: "Cumulative business impact over time (IDR M)", color: "#1c2530", font: { weight: "600" } } },
      scales: { x: axis, y: axis } },
  });
}

/* ---------------- Incident view ---------------- */
function renderView() {
  const v = S.view;
  $("clock").textContent = v.status.clock_now;
  $("events").innerHTML = (v.events || []).slice().reverse().map((e) =>
    `<li><span class="et">T+${e.at_min} min</span><span class="ek">${esc(e.kind.replace("_", " "))}</span><span>${esc(e.text)}</span></li>`).join("") || '<li class="meta">No events yet.</li>';
  $("alarmBody").innerHTML = v.alarms.map((a) => `<tr><td>${esc(a.raised_at)}</td><td>${esc(a.site_id)}</td><td class="small">${esc(a.label)}</td></tr>`).join("");
  $("btnInject").disabled = v.status.scripted_alarms_pending === 0;
  $("btnInject").textContent = v.status.scripted_alarms_pending ? `New alarm (${v.status.scripted_alarms_pending})` : "No more alarms";
}

async function loadBriefs() {
  if (!S.inc) return;
  const b = await api(`/api/briefs/${S.inc}`);
  $("briefs").innerHTML = b.briefs.length
    ? b.briefs.map((x) => `<div class="brief-file">${esc(x.name)}</div>${md(x.markdown)}`).join("")
    : '<p class="muted">No brief yet. Ask the agent to triage and prioritize this incident.</p>';
}

async function refreshAll(opts = {}) {
  if (!S.inc) return;
  S.view = await api(`/api/incidents/${S.inc}`);
  renderView();
  if (opts.replan) {
    S.plan = await post(`/api/plan/${S.inc}`, { weights: S.weights, team_ids: S.teamIds });
  } else {
    S.plan = await api(`/api/plan/${S.inc}`);
  }
  drawBase(); drawPlan(); renderPlan();
  if (S.selected) selectTask(S.selected, false);
  S.compare = await post(`/api/compare/${S.inc}`, { weights: S.weights, team_ids: S.teamIds });
  renderCompare();
  loadBriefs();
}

function banner(text) {
  const b = $("banner");
  b.textContent = text; b.hidden = false;
  clearTimeout(banner._t); banner._t = setTimeout(() => (b.hidden = true), 7000);
}

async function withBusy(btn, fn) {
  btn.disabled = true;
  try { await fn(); } catch (e) { banner(`Error: ${e.message}`); } finally { btn.disabled = false; }
}

/* ---------------- Agent chat ---------------- */
function addMsg(kind, html) {
  const div = document.createElement("div");
  div.className = `msg ${kind}`;
  div.innerHTML = html;
  $("chat").appendChild(div);
  $("chat").scrollTop = $("chat").scrollHeight;
  return div;
}

const toolCards = {};
function onAgentEvent(ev) {
  if (ev.type === "assistant") addMsg("assistant", md(ev.text));
  else if (ev.type === "status") addMsg("status", esc(ev.text));
  else if (ev.type === "tool_start") {
    const div = document.createElement("div");
    div.className = "toolcard";
    const args = Object.entries(ev.args || {}).map(([k, v]) => `${k}=${typeof v === "string" ? v.slice(0, 80) : v}`).join(", ");
    div.innerHTML = `<span class="tname">${esc(ev.name)}</span><span class="targs">(${esc(args)})</span>`;
    $("chat").appendChild(div);
    toolCards[ev.id] = div;
  } else if (ev.type === "tool_end") {
    const div = toolCards[ev.id];
    if (div) {
      div.classList.add("done");
      div.insertAdjacentHTML("beforeend", `<details><summary>result</summary><pre>${esc(ev.preview)}</pre></details>`);
    }
    if (/prioritize|dispatch|remote_reset|mark_site|write_file/.test(ev.name || "")) refreshAll().catch(() => {});
  } else if (ev.type === "approval") {
    const div = addMsg("approval", `<h5>Approval required</h5>${ev.actions.map((a) =>
      `<div class="act-row"><b>${esc(a.name)}</b> <code>${esc(JSON.stringify(a.args))}</code></div>`).join("")}
      <div class="btns"><button class="btn primary" data-d="approve">Approve</button><button class="btn" data-d="reject">Reject</button></div>`);
    div.querySelectorAll("button").forEach((b) => b.addEventListener("click", async () => {
      const type = b.dataset.d;
      const decisions = ev.actions.map(() => (type === "approve" ? { type: "approve" } : { type: "reject", message: "Rejected by the NOC operator in the console." }));
      div.querySelectorAll("button").forEach((x) => (x.disabled = true));
      div.insertAdjacentHTML("beforeend", `<div class="meta">${type === "approve" ? "Approved" : "Rejected"}</div>`);
      await post("/api/agent/approve", { run_id: S.runId, decisions });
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
    if (ev.type === "done" || ev.type === "error") { es.close(); $("btnSend").disabled = false; refreshAll().catch(() => {}); }
  };
  es.onerror = () => { es.close(); $("btnSend").disabled = false; };
}

/* ---------------- Tune ---------------- */
function initTune() {
  const bind = (id, out, key, scale = 1) => {
    $(id).addEventListener("input", () => { $(out).textContent = $(id).value; S.weights[key] = Number($(id).value) * scale; });
  };
  bind("wRev", "vRev", "revenue"); bind("wChurn", "vChurn", "churn"); bind("wSla", "vSla", "sla");
  bind("wCrit", "vCrit", "critical_penalty_idr_h", 1e6);
  $("btnApplyTune").addEventListener("click", (e) => withBusy(e.target, async () => {
    S.teamIds = [...document.querySelectorAll("#teamChecks input:checked")].map((x) => x.value);
    await refreshAll({ replan: true });
    document.querySelector('.tab[data-tab="list"]').click();
  }));
  $("assumptions").innerHTML = (S.network.assumptions.notes || []).map((n) => `<li>${esc(n)}</li>`).join("") +
    `<li>Revenue per GB IDR ${fmtN(S.network.assumptions.revenue_per_gb_idr)}, ARPU IDR ${fmtN(S.network.assumptions.arpu_month_idr)}/month.</li>` +
    Object.values(S.network.assumptions.regions || {}).map((r) => `<li>${esc(r.name)}: ${r.avg_speed_kmh} km/h average, road factor ${r.road_factor}.</li>`).join("");
}

function renderTeamChecks() {
  const inc = S.incidents.find((i) => i.incident_id === S.inc);
  const avail = S.teamIds || inc.available_teams;
  $("teamChecks").innerHTML = Object.values(S.teamsById).filter((t) => t.region === inc.region_code).map((t) =>
    `<label><input type="checkbox" value="${esc(t.team_id)}" ${avail.includes(t.team_id) ? "checked" : ""}><span class="tl" style="background:${t.color}"></span>${esc(t.name)} <span class="sub">${esc(t.capabilities.join(", "))}</span></label>`).join("");
}

/* ---------------- Wiring ---------------- */
async function selectIncident(id) {
  S.inc = id; S.selected = null; S._fitted = false; S.teamIds = null;
  const incMeta = S.incidents.find((i) => i.incident_id === id);
  const reg = (S.network.assumptions.regions || {})[incMeta.region_code];
  document.querySelectorAll(".region-btn").forEach((b) => b.classList.toggle("primary", b.dataset.region === incMeta.region_code));
  if (reg) map.setView(reg.center, reg.zoom);
  $("taskDetail").hidden = true;
  renderTeamChecks();
  $("chat").innerHTML = "";
  addMsg("status", `Incident ${esc(id)} selected. Use a quick prompt or ask the agent.`);
  await refreshAll();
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
  $("incidentSelect").innerHTML = Object.entries(groups).map(([code, list]) =>
    `<optgroup label="${esc((regions[code] || {}).name || code)}">` +
    list.map((i) => `<option value="${esc(i.incident_id)}">${esc(i.incident_id)} · ${esc(i.title)}</option>`).join("") +
    "</optgroup>").join("");
  $("regionBtns").innerHTML = Object.entries(groups).map(([code]) =>
    `<button class="btn region-btn" data-region="${esc(code)}">${esc((regions[code] || {}).name || code)}</button>`).join("");
  $("regionBtns").addEventListener("click", (e) => {
    const b = e.target.closest("[data-region]");
    if (!b) return;
    const first = groups[b.dataset.region][0];
    $("incidentSelect").value = first.incident_id;
    selectIncident(first.incident_id);
  });
  initTune();

  document.querySelectorAll(".tab").forEach((tab) => tab.addEventListener("click", () => {
    document.querySelectorAll(".tab").forEach((t) => t.classList.toggle("active", t === tab));
    document.querySelectorAll(".panel").forEach((p) => p.classList.toggle("active", p.id === `tab-${tab.dataset.tab}`));
    if (tab.dataset.tab === "brief") loadBriefs();
  }));
  $("incidentSelect").addEventListener("change", (e) => selectIncident(e.target.value));
  $("fixBody").addEventListener("click", async (e) => {
    const rb = e.target.closest("[data-restore]"), rs = e.target.closest("[data-reset]");
    if (rb) { e.stopPropagation(); await post(`/api/incidents/${S.inc}/restore`, { site_id: rb.dataset.restore }); banner(`${rb.dataset.restore} marked restored - re-planning`); return refreshAll(); }
    if (rs) { e.stopPropagation(); const r = await post(`/api/incidents/${S.inc}/remote-reset`, { site_id: rs.dataset.reset }); banner(r.message); return refreshAll(); }
    const tr = e.target.closest("tr[data-task]");
    if (tr) selectTask(tr.dataset.task);
  });
  $("btnReplan").addEventListener("click", (e) => withBusy(e.target, () => refreshAll({ replan: true })));
  $("btnInject").addEventListener("click", (e) => withBusy(e.target, async () => {
    const r = await post(`/api/incidents/${S.inc}/inject`);
    banner(r.message);
    await refreshAll({ replan: true });
  }));
  $("btnAdvance").addEventListener("click", (e) => withBusy(e.target, async () => {
    const r = await post(`/api/incidents/${S.inc}/advance`, { minutes: 30 });
    if (r.auto_restored?.length) banner(`Field teams restored: ${r.auto_restored.join(", ")}`);
    await refreshAll({ replan: true });
  }));
  $("btnDispatch").addEventListener("click", (e) => withBusy(e.target, async () => {
    const r = await post(`/api/incidents/${S.inc}/dispatch`);
    banner(`Dispatched ${r.work_orders} work orders (${r.plan_id})`);
    await refreshAll();
  }));
  $("btnReset").addEventListener("click", (e) => withBusy(e.target, async () => {
    if (!confirm("Reset this incident (clock, restored sites, dispatch)?")) return;
    await post(`/api/incidents/${S.inc}/reset`);
    S._fitted = false;
    $("chat").innerHTML = "";
    await refreshAll({ replan: true });
  }));
  $("btnRefreshBrief").addEventListener("click", loadBriefs);
  $("chatForm").addEventListener("submit", (e) => { e.preventDefault(); const t = $("chatText").value; $("chatText").value = ""; sendChat(t); });
  $("chatText").addEventListener("keydown", (e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); $("chatForm").requestSubmit(); } });
  document.querySelectorAll(".chip").forEach((c) => c.addEventListener("click", () => {
    document.querySelector('.tab[data-tab="agent"]').click();
    sendChat(c.dataset.q);
  }));
  $("btnNewThread").addEventListener("click", async () => {
    await post("/api/agent/new-thread", { message: "-", incident_id: S.inc });
    $("chat").innerHTML = ""; addMsg("status", "New conversation started.");
  });

  await selectIncident(S.incidents[0].incident_id);
}

init().catch((e) => banner(`Failed to load: ${e.message}`));
