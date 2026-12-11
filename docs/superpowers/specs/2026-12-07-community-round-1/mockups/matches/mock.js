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

// FIRST logo: an inline copy of first-logo.svg (Wikipedia's "FIRST Logo.svg") cropped by its
// viewBox to the mark alone; the word FIRST under the mark is unreadable at icon size.
const ICON_FIRST =
  '<svg class="first" viewBox="6 2 110 67" aria-hidden="true"><g transform="translate(-86.226647,-938.70972)"><path transform="matrix(1.25,0,0,-1.25,144.93434,962.47003)" fill="#99989a" d="m 0,0 c 1.497,0 2.95,-0.137 4.338,-0.39 l 3.3,3.44 C 5.33,3.848 2.739,4.297 0,4.297 c -4.657,0 -8.885,-1.298 -12.02,-3.412 l 2.877,-2.726 C -6.484,-0.675 -3.354,0 0,0"/><path transform="matrix(1.25,0,0,-1.25,144.93434,957.09878)" fill="#ffffff" d="m 0,0 c 2.739,0 5.33,-0.449 7.638,-1.247 l 3.589,3.736 C 7.878,3.809 4.059,4.559 0,4.559 c -6.05,0 -11.57,-1.666 -15.784,-4.405 l 3.764,-3.566 C -8.885,-1.298 -4.657,0 0,0"/><path transform="matrix(1.25,0,0,-1.25,123.39472,975.37128)" fill="#99989a" d="M 0,0 C 0.302,1.233 0.859,2.403 1.628,3.484 L 0.182,4.945 C -0.105,4.047 -0.263,3.111 -0.263,2.148 -0.263,1.415 -0.172,0.699 0,0"/><path transform="matrix(1.25,0,0,-1.25,110.04122,985.47765)" fill="#99989a" d="m 0,0 -0.607,-3.145 6.039,2.599 C 5.051,0.255 4.976,1.301 4.756,2.151 L 0,0 Z"/><path transform="matrix(1.25,0,0,-1.25,104.72909,942.70328)" fill="#99989a" d="M 0,0 -8.74,-47.861 -4.606,-48.198 4.048,0.359 0,0 Z"/><path transform="matrix(1.25,0,0,-1.25,141.46834,977.13053)" fill="#ed1d24" d="m 0,0 0,3.87 -6.348,6.018 -2.876,2.725 -3.765,3.567 -12.369,11.722 -8.657,-48.559 18.318,8.053 c -1.823,1.612 -3.116,3.33 -4.076,5.354 l -5.963,-2.56 0.598,3.131 3.864,20.14 0.322,1.69 3.191,-3.213 4.105,-4.134 1.762,-1.777 7.246,-6.241 -7.034,-3.223 c 1.827,-1.826 3.991,-3.432 6.908,-4.341 L 4.002,-3.837 0,0 Z"/><path transform="matrix(1.25,0,0,-1.25,166.47259,975.37128)" fill="#99989a" d="m 0,0 c 0.171,0.699 0.264,1.415 0.264,2.148 0,2.162 -0.79,4.202 -2.15,5.975 L -3.97,5.965 C -1.969,4.3 -0.547,2.249 0,0"/><path transform="matrix(1.25,0,0,-1.25,171.36934,1000.9785)" fill="#99989a" d="M 0,0 -4.938,4.744 C -5.728,4.204 -6.572,3.705 -7.456,3.245 L 0,-3.913 22.989,20.033 22.964,23.911 0,0 Z"/><path transform="matrix(1.25,0,0,-1.25,150.42797,980.87603)" fill="#99989a" d="M 0,0 -4.067,3.906 -7.179,6.877 -7.19,2.996 -2.815,-1.206 1.368,-5.223 c 1.062,0.264 2.079,0.599 3.035,0.995 L 0,0 Z"/><path transform="matrix(1.25,0,0,-1.25,170.40947,953.80703)" fill="#99989a" d="m 0,0 -3.273,-3.407 -3.61,-3.762 -2.461,-2.562 -4.663,-4.857 1.953,-1.874 4.962,5.166 2.075,2.16 3.801,3.958 L 0,-3.911 12.642,-16.029 14.597,-14 0,0 Z"/><path transform="matrix(1.25,0,0,-1.25,168.88984,960.27928)" fill="#ffffff" d="m 0,0 -3.801,-3.958 c 1.36,-1.772 2.132,-3.805 2.132,-5.968 0,-0.733 -0.094,-1.449 -0.265,-2.148 -0.444,-1.819 -1.44,-3.504 -2.863,-4.962 -1.456,-1.492 -3.358,-2.748 -5.57,-3.669 -0.956,-0.396 -1.972,-0.731 -3.035,-0.995 -1.804,-0.447 -3.743,-0.695 -5.762,-0.695 -2.488,0 -4.851,0.371 -6.993,1.038 -2.918,0.909 -5.42,2.367 -7.248,4.194 -0.667,0.665 -1.243,1.379 -1.719,2.135 -0.586,0.93 -1.019,1.919 -1.272,2.954 -0.172,0.699 -0.263,1.415 -0.263,2.148 0,0.963 0.158,1.899 0.445,2.798 l -4.366,4.42 c -1.599,-2.371 -2.5,-5.042 -2.5,-7.872 0,-0.728 0.067,-1.445 0.182,-2.149 0.28,-1.711 0.893,-3.342 1.785,-4.866 0.448,-0.765 0.967,-1.502 1.552,-2.207 1.536,-1.853 3.516,-3.48 5.837,-4.799 4.031,-2.294 9.078,-3.661 14.56,-3.661 3.835,0 7.456,0.668 10.667,1.854 0.975,0.36 1.91,0.767 2.804,1.219 2.07,1.047 3.907,2.328 5.44,3.791 2.572,2.458 4.29,5.427 4.822,8.669 0.115,0.704 0.182,1.421 0.182,2.149 C 4.751,-6.612 2.984,-2.95 0,0"/><path transform="matrix(1.25,0,0,-1.25,150.40185,980.9119)" fill="#0066b3" d="m 0,0 4.388,-4.214 c 2.209,0.921 4.128,2.162 5.586,3.655 l -6.016,5.777 -1.954,1.875 4.638,4.83 2.459,2.562 3.611,3.763 3.274,3.407 L 30.548,7.673 28.594,5.637 16.663,-6.786 c -1.256,-1.721 -2.886,-3.249 -4.813,-4.569 L 16.753,-16.084 39.743,7.859 15.799,30.849 6.832,21.51 3.243,17.773 -0.06,14.333 -7.158,6.906 0,0 Z"/><path transform="matrix(1.25,0,0,-1.25,125.10847,979.21253)" fill="#99989a" d="m 0,0 c 0,0 0.115,-0.189 0.128,-0.21 0.351,-0.558 0.833,-1.07 1.29,-1.579 L 8.571,1.515 -7.866,16.823 -8.314,14.455 4.581,1.688 0,0 Z"/><path transform="matrix(1.25,0,0,-1.25,174.82835,973.50415)" fill="#99989a" d="m 0,0 c 0,-0.728 -0.067,-1.445 -0.182,-2.149 -0.532,-3.242 -2.25,-6.211 -4.822,-8.669 -1.533,-1.463 -3.37,-2.744 -5.44,-3.791 -0.894,-0.452 -1.829,-0.859 -2.804,-1.219 -3.211,-1.186 -6.832,-1.855 -10.667,-1.855 -5.482,0 -10.529,1.368 -14.559,3.662 -2.322,1.319 -4.302,2.946 -5.838,4.799 -0.585,0.705 -1.104,1.441 -1.551,2.207 -0.892,1.524 -1.506,3.155 -1.785,4.866 -0.116,0.704 -0.183,1.421 -0.183,2.149 0,0.229 0.017,0.455 0.028,0.681 -0.002,0.012 -0.006,0.029 -0.007,0.04 -0.117,-0.705 -0.021,-4.292 -0.021,-5.02 0,-1.153 0.154,-2.279 0.439,-3.371 0.223,-0.852 0.528,-1.68 0.909,-2.481 0.96,-2.025 2.4,-3.881 4.225,-5.493 4.389,-3.871 10.977,-6.336 18.343,-6.336 5.112,0 9.843,1.19 13.731,3.208 0.883,0.459 1.723,0.961 2.512,1.5 1.927,1.319 3.559,2.868 4.816,4.59 C -1.035,-10.189 0,-7.333 0,-4.299 0,-3.658 0.055,-0.625 -0.007,0.58 -0.018,0.745 0,0.209 0,0"/></g></svg>';
const ICON_WEBCAST =
  '<svg viewBox="0 0 20 20" aria-hidden="true"><rect x="1.5" y="5" width="12" height="10" rx="2" fill="none" stroke="#374151" stroke-width="1.6"/><path d="M13.5 9l5-3v8l-5-3z" fill="none" stroke="#374151" stroke-width="1.6" stroke-linejoin="round"/></svg>';

// links: array of {kind: 'tba'|'first'|'webcast', href, live}
function quickLinks(links) {
  const parts = links.map((l) => {
    if (l.kind === "tba")
      return `<a class="ql" href="${l.href}" aria-label="${l.aria}" title="${l.aria}"><img src="tba.png" alt=""></a>`;
    if (l.kind === "first")
      return `<a class="ql" href="${l.href}" aria-label="${l.aria}" title="${l.aria}">${ICON_FIRST}</a>`;
    return `<a class="ql" href="${l.href}" aria-label="${l.aria}" title="${l.aria}">${ICON_WEBCAST}${
      l.live ? '<span class="live" aria-hidden="true"></span>' : ""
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
