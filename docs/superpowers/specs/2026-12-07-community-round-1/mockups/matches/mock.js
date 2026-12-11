// Rendering helpers for the "matches" mockups. Static markup only: no requests.

const PLAY_ICON =
  '<svg viewBox="0 0 16 16" fill="currentColor" aria-hidden="true"><path d="M8 15A7 7 0 1 1 8 1a7 7 0 0 1 0 14zm0 1A8 8 0 1 0 8 0a8 8 0 0 0 0 16z"/><path d="M6.271 5.055a.5.5 0 0 1 .52.038l3.5 2.5a.5.5 0 0 1 0 .814l-3.5 2.5A.5.5 0 0 1 6 10.5v-5a.5.5 0 0 1 .271-.445z"/></svg>';

function siteHeader() {
  return `
  <div class="w-full flex flex-col shadow-md text-gray-100" style="background:#343A40">
    <div class="body-font px-4 py-3 flex">
      <a class="flex items-center gap-2 text-xl font-thin mr-8" href="#"><img alt="logo" width="30" height="30" src="circ_favicon.ico">Statbotics</a>
      <div class="hidden md:flex items-center text-base text-gray-300 font-thin mr-4"><a href="#">Teams</a></div>
      <div class="hidden md:flex items-center text-base text-gray-300 font-thin mr-4"><a href="#">Events</a></div>
      <div class="hidden md:flex items-center text-base text-gray-300 font-thin"><a href="#">Matches</a></div>
      <div class="hidden md:flex items-center ml-4 text-base text-gray-300 font-thin">Misc</div>
      <div class="flex-grow"></div>
      <div class="hidden md:flex items-center text-base text-gray-300 font-thin mr-4"><a href="#">API</a></div>
      <div class="hidden md:flex items-center text-base text-gray-300 font-thin mr-4"><a href="#">Blog</a></div>
      <div class="flex items-center mr-4 text-gray-300"><svg fill="currentColor" viewBox="0 0 16 16" width="16" height="16"><path d="M3 9.5a1.5 1.5 0 1 1 0-3 1.5 1.5 0 0 1 0 3zm5 0a1.5 1.5 0 1 1 0-3 1.5 1.5 0 0 1 0 3zm5 0a1.5 1.5 0 1 1 0-3 1.5 1.5 0 0 1 0 3z"/></svg></div>
      <div class="hidden md:flex items-center"><div class="mk-search">Search Teams and Events<span class="sep"></span>&#8964;</div></div>
      <div class="md:hidden flex ml-auto items-center"><svg fill="currentColor" viewBox="0 0 512 512" class="w-6 h-6"><path d="M32 96v64h448V96H32zm0 128v64h448v-64H32zm0 128v64h448v-64H32z"/></svg></div>
    </div>
  </div>`;
}

const ICON_FIRST =
  '<svg viewBox="0 0 20 20" aria-hidden="true"><rect x="2" y="3" width="16" height="15" rx="2" fill="none" stroke="#374151" stroke-width="1.6"/><path d="M2 7h16" stroke="#374151" stroke-width="1.6"/><path d="M6 1.5v3M14 1.5v3" stroke="#374151" stroke-width="1.6" stroke-linecap="round"/><path d="M6 11h3M6 14h6" stroke="#374151" stroke-width="1.6" stroke-linecap="round"/></svg>';
const ICON_WEBCAST =
  '<svg viewBox="0 0 20 20" aria-hidden="true"><rect x="1.5" y="5" width="12" height="10" rx="2" fill="none" stroke="#374151" stroke-width="1.6"/><path d="M13.5 9l5-3v8l-5-3z" fill="none" stroke="#374151" stroke-width="1.6" stroke-linejoin="round"/></svg>';

// links: array of {kind: 'tba'|'first'|'webcast', href, live}
function quickLinks(links) {
  const parts = links.map((l) => {
    if (l.kind === "tba")
      return `<a class="ql" href="${l.href}" aria-label="${l.aria}" title="${l.aria}"><img src="tba.png" alt="">TBA</a>`;
    if (l.kind === "first")
      return `<a class="ql" href="${l.href}" aria-label="${l.aria}" title="${l.aria}">${ICON_FIRST}FIRST</a>`;
    return `<a class="ql" href="${l.href}" aria-label="${l.aria}" title="${l.aria}">${ICON_WEBCAST}Webcast${
      l.live ? ' <span class="live" aria-hidden="true"></span>' : ""
    }</a>`;
  });
  return `<div class="ql-row">${parts.join("")}</div>`;
}

function eventTitle(title, links) {
  return `
  <div class="w-full flex flex-wrap items-center justify-center mb-4 gap-4 px-2">
    <p class="text-2xl lg:text-3xl max-w-full">${title}</p>
    ${quickLinks(links)}
  </div>`;
}

function tabsRow(titles, active) {
  return `<div class="tabs-wrap"><div class="tabs">${titles
    .map((t) => `<div class="t${t === active ? " on" : ""}">${t}</div>`)
    .join("")}<div class="fill"></div></div></div>`;
}

// Call once the tab row is on the page. On a phone (below 768 px) it scrolls the selected
// tab into view and shows the edge fade on each side where tabs are cut off.
function initTabs() {
  document.querySelectorAll(".tabs-wrap").forEach((wrap) => {
    const row = wrap.querySelector(".tabs");
    const fades = () => {
      const max = row.scrollWidth - row.clientWidth;
      wrap.classList.toggle("fade-l", row.scrollLeft > 1);
      wrap.classList.toggle("fade-r", row.scrollLeft < max - 1);
    };
    const on = row.querySelector(".t.on");
    if (window.innerWidth < 768 && on) {
      const left = on.offsetLeft - row.offsetLeft;
      row.scrollLeft = left - (row.clientWidth - on.offsetWidth) / 2;
    }
    row.addEventListener("scroll", fades);
    fades();
  });
}

// Alliance chip. n is an alliance number (1-8) or, at events whose alliances are
// divisions, the chip text already made ("ARC"); name is the full alliance name.
function chip(n, name) {
  if (!n) return "";
  const text = typeof n === "number" ? `A${n}` : n;
  const full = name || `Alliance ${n}`;
  return `<span class="chip" title="${full}" aria-label="${full}">${text}</span>`;
}

function teamLinks(teams, won, me) {
  return teams
    .map((t) => `<a href="#" class="${won ? "won" : ""} ${t === me ? "me" : ""}">${t}</a>`)
    .join("");
}

function chgCell(chg) {
  if (chg === null || chg === undefined) return `<div class="c chg flat">&ndash;</div>`;
  const cls = chg > 0.05 ? "up" : chg < -0.05 ? "down" : "flat";
  const txt = chg > 0.05 ? `+${chg.toFixed(1)}` : chg < -0.05 ? `&minus;${Math.abs(chg).toFixed(1)}` : "0.0";
  return `<div class="c chg ${cls}">${txt}</div>`;
}

// One match row. opts: {me: team number or null, chg: bool, time: string for unplayed}
function matchRow(m, opts) {
  const me = opts.me || null;
  const played = m.rs !== null && m.rs !== undefined && !opts.unplayed;
  const myColor = me ? (m.red.includes(me) ? "red" : "blue") : null;
  const predW = m.pw;
  const winPct = m.wp >= 50 ? m.wp : 100 - m.wp;
  let wpLabel, wpPct, wpOk;
  if (me) {
    wpLabel = predW === myColor ? "Win" : "Lose";
    wpPct = myColor === "red" ? m.wp : 100 - m.wp;
    wpOk = played ? m.w === myColor : null;
  } else {
    wpLabel = predW === "red" ? "Red" : "Blue";
    wpPct = winPct;
    wpOk = played ? m.w === predW : null;
  }
  const okCls = wpOk === null ? "" : wpOk ? "ok" : "bad";
  const scores = played
    ? `<div class="c sc red"><span class="${m.w === "red" ? "won" : "lost"}">${m.rs}</span></div>
       <div class="c sc blue"><span class="${m.w === "blue" ? "won" : "lost"}">${m.bs}</span></div>`
    : `<div class="c time">${opts.time || "&ndash;"}</div>`;
  const nameHtml = opts.nameHtml ? opts.nameHtml(m) : m.name;
  return `
  <div class="row">
    <div class="c vid">${m.video && played ? PLAY_ICON : ""}</div>
    <div class="body">
      <a href="#" class="c name">${nameHtml}</a>
      <div class="al red">${chip(m.ra, m.ran)}${teamLinks(m.red, played && m.w === "red", me)}</div>
      <div class="al blue">${chip(m.ba, m.ban)}${teamLinks(m.blue, played && m.w === "blue", me)}</div>
      ${scores}
      <div class="c pr red"><span class="${predW === "red" ? "won" : "lost"}">${m.prs}</span></div>
      <div class="c pr blue"><span class="${predW === "blue" ? "won" : "lost"}">${m.pbs}</span></div>
      <div class="c wp first">${wpLabel}</div>
      <div class="c wp ${okCls}">${wpPct}%</div>
      <div class="c p2 ${okCls}"><span>${wpLabel}</span><span>${wpPct}%</span></div>
      ${opts.chg ? chgCell(played ? m.chg : null) : ""}
    </div>
  </div>`;
}

function tableHeader(opts) {
  return `
  <div class="hdr">
    <div class="h-vid" style="width:64px;flex:none">Video</div>
    <div class="hb">
      <div class="h-name">Match</div>
      <div class="h-al red"><span class="full">Red Alliance</span><span class="short">Alliances</span></div>
      <div class="h-al blue">Blue Alliance</div>
      <div class="hc">Scores</div>
      <div class="hc h-pr">Score Preds</div>
      <div class="hc h-wp">Win Pred</div>
      <div class="h-p2">Win Pred</div>
      ${opts.chg ? '<div class="h-chg">EPA Change</div>' : ""}
    </div>
  </div>`;
}

// groups: [{title, sub, rows}]
function matchTable(groups, opts) {
  opts = opts || {};
  let html = `<div class="mt${opts.chg ? " has-chg" : ""}">${tableHeader(opts)}`;
  for (const g of groups) {
    if (g.title) html += `<div class="grp"><span>${g.title}</span>${g.sub ? `<span class="sub">${g.sub}</span>` : ""}</div>`;
    for (const m of g.rows) html += matchRow(m, Object.assign({}, opts, m._opts || {}));
  }
  return html + "</div>";
}

const DE8_GROUPS = [
  { key: "1U", title: "Round 1", sub: "&middot; upper bracket, loser moves to the lower bracket" },
  { key: "2L", title: "Round 2 &middot; Lower bracket", sub: "&middot; loser is eliminated" },
  { key: "2U", title: "Round 2 &middot; Upper bracket", sub: "&middot; loser moves to the lower bracket" },
  { key: "3L", title: "Round 3 &middot; Lower bracket", sub: "&middot; loser is eliminated" },
  { key: "4U", title: "Round 4 &middot; Upper bracket final", sub: "&middot; winner goes to the Finals" },
  { key: "4L", title: "Round 4 &middot; Lower bracket", sub: "&middot; loser is eliminated" },
  { key: "5L", title: "Round 5 &middot; Lower bracket final", sub: "&middot; winner goes to the Finals" },
  { key: "6F", title: "Finals", sub: "&middot; best of three" },
];

// FIRST's 4-alliance bracket, as played at 2026micmp and 2026orwv: set 1 A1 v A4,
// set 2 A2 v A3, set 3 W1 v W2 (upper final), set 4 L1 v L2 (lower), set 5 L3 v W4
// (lower final), then Finals W3 v W5.
const DE4_GROUPS = [
  { key: "1U", title: "Round 1", sub: "&middot; upper bracket, loser moves to the lower bracket" },
  { key: "2U", title: "Round 2 &middot; Upper bracket final", sub: "&middot; winner goes to the Finals" },
  { key: "2L", title: "Round 2 &middot; Lower bracket", sub: "&middot; loser is eliminated" },
  { key: "3L", title: "Round 3 &middot; Lower bracket final", sub: "&middot; winner goes to the Finals" },
  { key: "6F", title: "Finals", sub: "&middot; best of three" },
];

function groupDE4(rows) {
  return DE4_GROUPS.map((g) => ({
    title: g.title,
    sub: g.sub,
    rows: rows.filter((r) => `${r.round}${r.bracket}` === g.key),
  })).filter((g) => g.rows.length > 0);
}

function groupDE8(rows) {
  return DE8_GROUPS.map((g) => ({
    title: g.title,
    sub: g.sub,
    rows: rows.filter((r) => `${r.round}${r.bracket}` === g.key),
  })).filter((g) => g.rows.length > 0);
}

function pctClass(v, p, mult) {
  mult = mult || 1;
  if (v < mult * p.p25) return "pc0";
  if (v < mult * p.p75) return "pc1";
  if (v < mult * p.p90) return "pc2";
  if (v < mult * p.p99) return "pc3";
  return "pc4";
}
const P2026 = { p99: 230.66, p90: 126.21, p75: 71.16, p25: 22.43 };
