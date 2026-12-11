// Helpers for the composite mockups. Static markup only: no requests beyond the local files.
// Team icons are the teams' FIRST avatars, fetched from The Blue Alliance on Tue 2026-12-08
// and kept in avatars/2026/. A team with no 2026 avatar shows its 2025 one when it has one
// (the icons designer's rule); a team with neither gets the placeholder.

const HAVE_ICON = new Set("3467,118,10339,1072,10935,1114,114,115,1323,1325,1507,1511,1574,1577,1671,1678,1690,1868,192,1942,1967,2056,2073,2096,2135,2204,2230,2481,254,2630,2679,27,2813,2910,2926,3045,3065,3256,3257,3388,3501,3544,3598,3970,4065,4123,4135,4143,4414,4561,4586,4590,4611,4698,4744,4795,4990,5026,5104,5419,5468,5507,5584,5614,5817,581,5928,5940,5951,5990,6036,604,6238,6305,6418,649,6662,6665,670,6740,6814,6962,701,7039,7137,7419,753,7565,7667,766,7769,8033,8048,8223,836,840,841,846,8793,8,9023,9098,9400,9470,971,972,9739,9740".split(",").map(Number));
// Avatars drawn in white (under 8% visible ink on white): shown on the dark tile.
const WHITE_ICON = new Set([10339, 3256, 4414, 4990, 5584, 701, 840]);

function ti(team, big) {
  const n = Number(String(team).replace(/[^0-9]/g, ""));
  const cls = "ti" + (big ? " ti-lg" : "") + (WHITE_ICON.has(n) ? " dark" : "");
  if (!HAVE_ICON.has(n)) return `<span class="${cls}" aria-hidden="true"></span>`;
  return `<span class="${cls}" aria-hidden="true" style="background-image:url(avatars/2026/frc${n}.png)"></span>`;
}
// Replace the records designer's grey placeholder squares (span.ico, followed by the team
// number) with the icons designer's team icons.
function swapIcons() {
  document.querySelectorAll("span.ico").forEach((s) => {
    const n = s.nextSibling && s.nextSibling.textContent.match(/^\s*(\d+)/);
    if (n) s.outerHTML = ti(n[1]);
  });
}
// Number cell of a team table: icon, then number (icons designer).
function numCell(team) {
  return `<div class="numcell">${ti(team)}<span>${team}</span></div>`;
}

const HELP_ICON =
  '<svg viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><path d="M11 18h2v-2h-2v2zm1-16C6.48 2 2 6.48 2 12s4.48 10 10 10 10-4.48 10-10S17.52 2 12 2zm0 18c-4.41 0-8-3.59-8-8s3.59-8 8-8 8 3.59 8 8-3.59 8-8 8zm0-14c-2.21 0-4 1.79-4 4h2c0-1.1.9-2 2-2s2 .9 2 2c0 2-3 1.75-3 5h2c0-2.25 3-2.5 3-5 0-2.21-1.79-4-4-4z"/></svg>';
function helpBtn() {
  return `<button class="help-btn" type="button" aria-label="Help" title="Help" aria-haspopup="dialog" onclick="openHelp()">${HELP_ICON}</button>`;
}

// Tab row on a phone (final.css, "Tab row on a phone"): wrap each row in .tabfade, show the
// fade on an edge only where tabs are cut off, and scroll the selected tab into view on load.
function setupTabRows() {
  const rows = document.querySelectorAll(".tabs, .tabrow");
  rows.forEach((row) => {
    if (!row.parentElement.classList.contains("tabfade")) {
      const wrap = document.createElement("div");
      wrap.className = "tabfade";
      row.parentNode.insertBefore(wrap, row);
      wrap.appendChild(row);
    }
    const wrap = row.parentElement;
    const update = () => {
      const max = row.scrollWidth - row.clientWidth;
      wrap.classList.toggle("fade-l", row.scrollLeft > 1);
      wrap.classList.toggle("fade-r", row.scrollLeft < max - 1);
    };
    const on = row.querySelector(".t.on, button.text-gray-800");
    if (on && window.innerWidth < 768) {
      const left = on.offsetLeft, right = left + on.offsetWidth;
      if (right > row.scrollLeft + row.clientWidth || left < row.scrollLeft)
        row.scrollLeft = left - (row.clientWidth - on.offsetWidth) / 2;
    }
    row.addEventListener("scroll", update, { passive: true });
    window.addEventListener("resize", update);
    update();
  });
}
window.addEventListener("load", setupTabRows);
// The slim title line for a tab that has no title (help designer).
function titleLine(name) {
  return `<div class="titleline"><div class="ttl">${name}</div>${helpBtn()}</div>`;
}
// Icons of a table title bar (search, colours, download), as on the site.
const TB_ICONS =
  '<svg viewBox="0 0 24 24" class="hover_icon ml-2" fill="currentColor"><path d="M15.5 14h-.79l-.28-.27A6.471 6.471 0 0016 9.5 6.5 6.5 0 109.5 16c1.61 0 3.09-.59 4.23-1.57l.27.28v.79l5 4.99L20.49 19l-4.99-5zm-6 0C7.01 14 5 11.99 5 9.5S7.01 5 9.5 5 14 7.01 14 9.5 11.99 14 9.5 14z"/></svg>' +
  '<svg viewBox="0 0 24 24" class="hover_icon ml-2" fill="currentColor"><path d="M12 3a9 9 0 000 18c.83 0 1.5-.67 1.5-1.5 0-.39-.15-.74-.39-1.01-.23-.26-.38-.61-.38-.99 0-.83.67-1.5 1.5-1.5H16c2.76 0 5-2.24 5-5 0-4.42-4.03-8-9-8zm-5.5 9c-.83 0-1.5-.67-1.5-1.5S5.67 9 6.5 9 8 9.67 8 10.5 7.33 12 6.5 12zm3-4C8.67 8 8 7.33 8 6.5S8.67 5 9.5 5s1.5.67 1.5 1.5S10.33 8 9.5 8zm5 0c-.83 0-1.5-.67-1.5-1.5S13.67 5 14.5 5s1.5.67 1.5 1.5S15.33 8 14.5 8zm3 4c-.83 0-1.5-.67-1.5-1.5S16.67 9 17.5 9s1.5.67 1.5 1.5-.67 1.5-1.5 1.5z"/></svg>' +
  '<svg viewBox="0 0 24 24" class="hover_icon ml-2" fill="currentColor"><path d="M19.35 10.04A7.49 7.49 0 0012 4C9.11 4 6.6 5.64 5.35 8.04A5.994 5.994 0 000 14c0 3.31 2.69 6 6 6h13c2.76 0 5-2.24 5-5 0-2.64-2.05-4.78-4.65-4.96zM17 13l-5 5-5-5h3V9h4v4h3z"/></svg>';
function tableTitleBar(title) {
  return `<div class="titlebar"><div class="ttl">${title}</div>${TB_ICONS}${helpBtn()}</div>`;
}

const CLOSE_ICON =
  '<svg viewBox="0 0 24 24" fill="currentColor"><path d="M19 6.41 17.59 5 12 10.59 6.41 5 5 6.41 10.59 12 5 17.59 6.41 19 12 13.41 17.59 19 19 17.59 13.41 12z"/></svg>';
// Add the help panel to the page. body: HTML of the panel's sections.
function helpPanel(title, body) {
  const html = `<div class="help-backdrop" onclick="closeHelp()"></div>
<aside class="help-panel" role="dialog" aria-modal="true" aria-labelledby="help-title">
 <div class="help-grab"></div>
 <header class="help-head"><div class="t"><div class="help-eyebrow">Help</div><h2 id="help-title">${title}</h2></div>
  <button class="help-close" type="button" aria-label="Close help" onclick="closeHelp()">${CLOSE_ICON}</button></header>
 <div class="help-body">${body}</div>
 <footer class="help-foot">New to EPA? <a class="text_link" href="#">Read the short introduction</a></footer>
</aside>`;
  document.body.insertAdjacentHTML("beforeend", html);
}
function openHelp() { document.body.classList.add("help-open"); }
function closeHelp() { document.body.classList.remove("help-open"); }
document.addEventListener("keydown", (e) => { if (e.key === "Escape") closeHelp(); });
function helpFromHash() { if (location.hash === "#help") openHelp(); else closeHelp(); }
window.addEventListener("load", helpFromHash);
window.addEventListener("hashchange", helpFromHash);

// The site header with every change of the round: "Records" between Matches and Misc
// (records designer), "API" opening the API page at /docs/api (small designer).
function siteHeaderFinal(cur) {
  const nl = (name, last) =>
    `<div class="hidden md:flex items-center text-base ${cur === name ? "text-white" : "text-gray-300"} font-thin ${last ? "" : "mr-4"}"><a href="#">${name}</a></div>`;
  return `
  <div class="w-full flex flex-col shadow-md text-gray-100" style="background:#343A40">
    <div class="body-font px-4 py-3 flex">
      <a class="flex items-center gap-2 text-xl font-thin mr-8" href="#"><img alt="logo" width="30" height="30" src="circ_favicon.ico">Statbotics</a>
      ${nl("Teams")}${nl("Events")}${nl("Matches")}${nl("Records")}${nl("Misc", true)}
      <div class="flex-grow"></div>
      ${nl("API")}${nl("Blog")}
      <div class="flex items-center mr-4 text-gray-300"><svg fill="currentColor" viewBox="0 0 16 16" width="16" height="16"><path d="M3 9.5a1.5 1.5 0 1 1 0-3 1.5 1.5 0 0 1 0 3zm5 0a1.5 1.5 0 1 1 0-3 1.5 1.5 0 0 1 0 3zm5 0a1.5 1.5 0 1 1 0-3 1.5 1.5 0 0 1 0 3z"/></svg></div>
      <div class="hidden md:flex items-center"><div class="mk-search">Search Teams and Events<span class="sep"></span>&#8964;</div></div>
      <div class="md:hidden flex ml-auto items-center"><svg fill="currentColor" viewBox="0 0 512 512" class="w-6 h-6"><path d="M32 96v64h448V96H32zm0 128v64h448v-64H32zm0 128v64h448v-64H32z"/></svg></div>
    </div>
  </div>`;
}

const F_CHEV =
  '<svg viewBox="0 0 20 20" fill="currentColor"><path d="M4.516 7.548c0.436-0.446 1.043-0.481 1.576 0l3.908 3.747 3.908-3.747c0.533-0.481 1.141-0.446 1.574 0 0.436 0.445 0.408 1.197 0 1.615-0.406 0.418-4.695 4.502-4.695 4.502-0.217 0.223-0.502 0.335-0.787 0.335s-0.57-0.112-0.789-0.335c0 0-4.287-4.084-4.695-4.502s-0.436-1.17 0-1.615z"/></svg>';
function fsel(label, set, extraCls, style) {
  return `<div class="rsel ${extraCls || ""}" style="${style || ""}"><span class="v${set ? "" : " ph"}">${label}</span><span class="sep"></span><span class="ch">${F_CHEV}</span></div>`;
}
