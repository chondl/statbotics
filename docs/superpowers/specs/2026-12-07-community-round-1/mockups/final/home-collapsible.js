// Collapsible home page mockup. Joins LISTING and LIVE (home-collapsible-data.js), works out
// which blocks open by default, and keeps the reader's follows and open/close in localStorage.

// ---------- Mockup reader ----------
const READER = { lat: 37.34, lng: -121.89 }; // near San Jose, California
const DEFAULT_TEAMS = [6238];
const DEFAULT_EVENTS = ["2026wayak"]; // PNW District SunDome Event, Yakima, WA
const MAX_OPEN = 4;
const STORE = "statbotics-home-collapsible-v1";

// ---------- Stored state ----------
function loadState() {
  try {
    const s = JSON.parse(localStorage.getItem(STORE));
    if (s && Array.isArray(s.teams) && Array.isArray(s.events) && s.open) return s;
  } catch (e) { /* fall through */ }
  return { teams: DEFAULT_TEAMS.slice(), events: DEFAULT_EVENTS.slice(), open: {} };
}
const S = loadState();
function save() { localStorage.setItem(STORE, JSON.stringify(S)); }

// ---------- Join the two files ----------
const KEYS = Object.keys(LISTING.e);
const NAMES = {}; // team number -> name
KEYS.forEach((k) => LISTING.e[k].t.forEach(([n, nm]) => { NAMES[n] = nm; }));
const EV = {};
KEYS.forEach((k) => { EV[k] = Object.assign({ key: k }, LISTING.e[k], LIVE.e[k]); });
const atEvent = (k, team) => LISTING.e[k].t.some((t) => t[0] === team);

// ---------- Distance and default open ----------
function km(a, b) {
  const r = Math.PI / 180, dLat = (b[0] - a[0]) * r, dLng = (b[1] - a[1]) * r;
  const h = Math.sin(dLat / 2) ** 2 + Math.cos(a[0] * r) * Math.cos(b[0] * r) * Math.sin(dLng / 2) ** 2;
  return 2 * 6371 * Math.asin(Math.sqrt(h));
}
const byName = (a, b) => EV[a].name < EV[b].name ? -1 : EV[a].name > EV[b].name ? 1 : 0;
KEYS.forEach((k) => { EV[k].name = EV[k].n; EV[k].km = EV[k].ll ? km([READER.lat, READER.lng], EV[k].ll) : null; });

// Computed once per page load: the order and the blocks open by default.
function defaults() {
  const why = {};
  const pick = [];
  const add = (k, reason) => { if (!pick.includes(k) && pick.length < MAX_OPEN) { pick.push(k); why[k] = reason; } };
  KEYS.filter((k) => S.teams.some((t) => atEvent(k, t))).sort(byName).forEach((k) => add(k, "followed team"));
  KEYS.filter((k) => S.events.includes(k)).sort(byName).forEach((k) => add(k, "followed event"));
  KEYS.filter((k) => EV[k].km !== null).sort((a, b) => EV[a].km - EV[b].km).forEach((k) => add(k, "nearest"));
  const rest = KEYS.filter((k) => !pick.includes(k)).sort(byName);
  return { order: pick.concat(rest), open: new Set(pick), why };
}
const D = defaults();
const isOpen = (k) => (k in S.open ? S.open[k] : D.open.has(k));

// ---------- Formatting ----------
const TZ = "America/Los_Angeles";
const NOW = LIVE.t;
const fmtTime = (t) => new Date(t * 1000).toLocaleTimeString("en-US", { timeZone: TZ, hour: "numeric", minute: "2-digit" });
const fmtDay = (t) => new Date(t * 1000).toLocaleDateString("en-US", { timeZone: TZ, weekday: "short" });
const dayOf = (iso) => new Date(iso + "T12:00:00Z").toLocaleDateString("en-US", { timeZone: "UTC", weekday: "short" });
const sameDay = (t) => fmtDay(t) === fmtDay(NOW);
const at = (t) => (sameDay(t) ? `at ${fmtTime(t)}` : `${fmtDay(t)} ${fmtTime(t)}`);
function epaChip(v) {
  const c = v >= 200 ? "c1" : v >= 120 ? "c2" : v >= 60 ? "c3" : "";
  return `<span class="epa ${c}">${v.toFixed(1)}</span>`;
}
const STAR_OFF = "&#9734;", STAR_ON = "&#9733;";

// ---------- Row ----------
function stageCell(e) {
  if (e.st === "pre") return `<div class="pg"><span class="st">Starts ${dayOf(e.d[0])}</span></div>`;
  const [qd, nq] = e.q;
  let st, pct;
  if (e.st === "quals") { st = `Quals ${qd} of ${nq}`; pct = Math.round((100 * qd) / nq); }
  else if (e.st === "notq") { st = "Not started"; pct = 0; }
  else if (e.st === "alliance") { st = "Alliance selection"; pct = 100; }
  else if (e.st === "playoffs") { st = "Playoffs"; pct = 100; }
  else { st = "Completed"; pct = 100; }
  return `<div class="pg"><span class="st">${st}</span><div class="mini"><div style="width:${pct}%"></div></div></div>`;
}
function lastCell(e) {
  const m = e.r && e.r[0];
  if (!m) return '<span class="rl">No matches yet</span>';
  const right = m.w === m.pw;
  const red = m.w !== "blue";
  const teams = red ? m.r : m.b, ws = red ? m.rs : m.bs, ls = red ? m.bs : m.rs;
  return `<span class="mn">${m.n}</span><span class="win ${red ? "red" : "blue"}">${teams.map((t) => `<span class="tm">${t}</span>`).join("")}</span><span class="sc"><b>${ws}</b>&ndash;${ls}</span><span class="mk ${right ? "ok" : "bad"}">${right ? "&#10003;" : "&#10007;"}</span>`;
}
function leadCell(e) {
  if (e.st === "pre" || e.st === "notq") return '<span class="rl">No rankings yet</span>';
  const [t, , w, l, ti_] = e.k[0];
  return `<a href="#">${t}</a> ${NAMES[t] || ""} <span class="rl">${w}-${l}-${ti_}</span>`;
}
function nextCell(e) {
  if (e.st === "pre") return { txt: "Schedule not posted yet", brk: false };
  if (!e.nx) return { txt: "No more matches", brk: false };
  const [n, t] = e.nx;
  if (e.st === "alliance") return { txt: `Playoffs about ${fmtTime(t)}`, brk: false };
  if (e.brk) return { txt: `Break, ${n} ${at(t)}`, brk: true };
  return { txt: `${n} ${at(t)}`, brk: false };
}
function rowHTML(e, open) {
  const nx = nextCell(e);
  const on = S.events.includes(e.key);
  return `<div class="row ${e.st === "pre" ? "pre" : ""}" role="button" tabindex="0" aria-expanded="${open}">
    <span class="chev" aria-hidden="true">${F_CHEV}</span>
    <div class="ev"><div class="rn">${e.name}</div><div class="rl">${e.p}${e.v ? ` · <a class="wc" href="#" title="Webcast" aria-label="Webcast">${ICON_WEBCAST}${e.st === "pre" ? "" : '<span class="live" aria-hidden="true"></span>'}</a>` : ""}</div></div>
    ${stageCell(e)}
    <div class="rs res"><span class="lab">Last</span>${lastCell(e)}</div>
    <div class="nx ${nx.brk ? "brk" : ""}"><span class="lab">Next</span>${nx.txt}</div>
    <button class="fs ${on ? "on" : ""}" type="button" aria-pressed="${on}" aria-label="Follow event" title="${on ? "Following" : "Follow"}">${on ? STAR_ON : STAR_OFF}</button>
  </div>`;
}

// ---------- Card body ----------
function matches(list, done) {
  const rows = list.map((m) => matchRow({
    name: m.n, red: m.r, blue: m.b, rs: done ? m.rs : null, bs: done ? m.bs : null,
    w: m.w, pw: m.pw, wp: m.pw === "red" ? m.pp : 100 - m.pp, prs: "", pbs: "",
  }, done ? {} : { unplayed: true, time: `${fmtDay(m.t)}<br>${fmtTime(m.t)}` })).join("");
  return `<div class="force-phone"><div class="mt">${tableHeader({})}${rows}</div></div>`;
}
function teamLine(r, byEpa, me) {
  const [t, rk, w, l, tie, epa] = r;
  const name = NAMES[t] || "";
  return `<tr class="${me ? "me" : ""}"><td>${rk === null ? r.pos : rk}</td>` +
    `<td class="tn"><div class="tline">${ti(t)}<a href="#">${t}</a><span class="nm" title="${name}">${name}</span></div></td>` +
    (byEpa ? "" : `<td>${w}-${l}-${tie}</td>`) + `<td>${epaChip(epa)}</td></tr>`;
}
function top10(e) {
  const byEpa = e.st === "pre" || e.st === "notq";
  const list = e.k.map((r, i) => Object.assign(r.slice(), { pos: i + 1 }));
  const top = list.slice(0, 8);
  const mine = (t) => S.teams.includes(t);
  const body = top.map((r) => teamLine(r, byEpa, mine(r[0]))).join("");
  const below = list.slice(8).filter((r) => mine(r[0])).map((r) => teamLine(r, byEpa, true)).join("");
  const head = `<thead><tr><th class="rk">${byEpa ? "#" : "Rank"}</th><th class="tl">Team</th>${byEpa ? "" : '<th class="rec">Record</th>'}<th class="ep">EPA</th></tr></thead>`;
  return `<h3>Top 8 by ${byEpa ? "EPA" : "rank"}</h3><table class="t10">${head}<tbody>${body}</tbody>${below ? `<tfoot>${below}</tfoot>` : ""}</table>`;
}
function cardBody(e) {
  let parts;
  if (e.st === "pre") {
    parts = `<div class="col span2"><h3>Matches</h3><div class="note">Schedule not posted yet</div></div>`;
  } else {
    const recent = e.r.length ? matches(e.r, true) : '<div class="note">No matches yet</div>';
    let up;
    if (e.st === "alliance") up = `<div class="note">Playoffs about ${fmtTime(e.nx[1])}</div>`;
    else if (!e.u.length) up = '<div class="note">No more matches</div>';
    else up = (e.brk ? `<div class="note brk">Break until about ${fmtTime(e.nx[1])}</div>` : "") + matches(e.u, false);
    parts = `<div class="col"><h3>Recent matches</h3>${recent}</div><div class="col"><h3>Upcoming matches</h3>${up}</div>`;
  }
  return `<div class="cbody"><div class="cols">${parts}<div class="col">${top10(e)}</div></div></div>`;
}

// ---------- Page ----------
function blockHTML(k) {
  const e = EV[k], open = isOpen(k);
  return `<section class="blk ${open ? "open" : ""}" data-k="${k}">${rowHTML(e, open)}${open ? cardBody(e) : ""}</section>`;
}
function topLine() {
  const chips = S.teams.map((t) => `<span class="tchip">${t}<button type="button" data-unteam="${t}" aria-label="Unfollow team ${t}" title="Unfollow">&times;</button></span>`).join("");
  return `<div class="ltop">${chips}<input class="tin" id="tin" type="text" inputmode="numeric" maxlength="5" placeholder="Team #" aria-label="Follow a team by number"></div>`;
}
function intro() {
  return `<div class="intro">
    <div class="grad">Modernizing FRC Data Analytics</div>
    <p>The <strong>Expected Points Added (EPA)</strong> metric is a highly predictive measure of team performance. Use our live-updating data to find actionable insights or analyze historical trends.</p>
    <div class="btns"><a class="btn dark" href="#">Explore Teams</a><a class="btn light" href="#">Read Blog</a></div>
  </div>`;
}
const nRunning = KEYS.filter((k) => EV[k].st !== "pre").length;
function render() {
  document.getElementById("page").innerHTML = intro() +
    `<div class="sechead"><h2>Events this week (${KEYS.length})</h2><span class="fresh"><span class="dot"></span>Updated 10:28 AM, 2 min ago${helpBtn()}</span></div>` +
    `<div class="rows" id="list">${topLine()}<div class="rhead"><span></span><span>Event</span><span>Progress</span><span>Latest result</span><span>Next</span><span></span></div>` +
    D.order.map(blockHTML).join("") + `</div>`;
}
function rerenderBlock(k) {
  const el = document.querySelector(`.blk[data-k="${k}"]`);
  if (el) el.outerHTML = blockHTML(k);
}
function rerenderOpenBlocks() { D.order.filter(isOpen).forEach(rerenderBlock); }

// ---------- Events ----------
document.addEventListener("click", (ev) => {
  const star = ev.target.closest(".fs");
  if (star) {
    const k = star.closest(".blk").dataset.k;
    const i = S.events.indexOf(k);
    if (i >= 0) S.events.splice(i, 1); else S.events.push(k);
    save(); rerenderBlock(k); return;
  }
  const un = ev.target.closest("[data-unteam]");
  if (un) {
    const t = Number(un.dataset.unteam);
    S.teams = S.teams.filter((x) => x !== t);
    save(); document.querySelector(".ltop").outerHTML = topLine(); rerenderOpenBlocks(); return;
  }
  if (ev.target.closest("a")) { ev.preventDefault(); return; }
  const row = ev.target.closest(".blk>.row");
  if (row) toggle(row.parentElement.dataset.k);
});
document.addEventListener("keydown", (ev) => {
  const row = ev.target.closest && ev.target.closest(".blk>.row");
  if (row && ev.target === row && (ev.key === "Enter" || ev.key === " ")) { ev.preventDefault(); toggle(row.parentElement.dataset.k); }
});
document.addEventListener("change", (ev) => {
  if (ev.target.id !== "tin") return;
  const t = Number(ev.target.value.replace(/[^0-9]/g, ""));
  if (t > 0 && !S.teams.includes(t)) { S.teams.push(t); save(); }
  document.querySelector(".ltop").outerHTML = topLine();
  rerenderOpenBlocks();
  document.getElementById("tin").focus();
});
function toggle(k) {
  S.open[k] = !isOpen(k);
  save(); rerenderBlock(k);
  const row = document.querySelector(`.blk[data-k="${k}"]>.row`);
  if (row) row.focus({ preventScroll: true });
}
document.getElementById("reset").addEventListener("click", (ev) => {
  ev.preventDefault();
  localStorage.removeItem(STORE);
  location.reload();
});
if (new URLSearchParams(location.search).get("shot")) document.getElementById("mockbar").style.display = "none";
render();
