// Per run: share of site/data responses not from LAX; compares content drawn of all-LAX runs
// with runs where any site/data response came from another location. Cold, repeat and
// repeat-expired on direct and broadband. Ratio = run's cd / median cd of its cell.
const fs = require("fs");
const path = require("path");
const dir = process.argv[2];
// The 14 focus scenarios (loads on all three network profiles); other page kinds excluded.
const FOCUS = new Set(require(path.join(__dirname, "scenarios.js")).SCENARIOS.filter((s) => s.focus).map((s) => s.id));
const cells = {};
for (const f of fs.readdirSync(dir)) {
  if (!f.endsWith(".json")) continue;
  const r = JSON.parse(fs.readFileSync(path.join(dir, f), "utf8"));
  if (!["direct", "broadband"].includes(r.profile) || !r.requests || r.cd == null) continue;
  if (!["cold", "repeat", "repeat-expired"].includes(r.mode) || !FOCUS.has(r.scenario)) continue;
  let lax = 0, other = 0;
  const where = {};
  for (const q of r.requests) {
    if (!["statbotics.popcornpenguins.com", "data-statbotics.popcornpenguins.com"].includes(q.host)) continue;
    if (!q.cfRay) continue;
    const loc = q.cfRay.split("-").pop();
    where[loc] = (where[loc] || 0) + 1;
    if (loc === "LAX") lax++; else other++;
  }
  const k = `${r.scenario}|${r.mode}|${r.profile}`;
  (cells[k] = cells[k] || []).push({ cd: r.cd, other, lax, at: r.at, where });
}
const med = (a) => { const s = [...a].sort((x, y) => x - y); return s[Math.floor((s.length - 1) / 2)]; };
const ratios = { cold: { lax: [], off: [] }, repeat: { lax: [], off: [] }, "repeat-expired": { lax: [], off: [] } };
const counts = {};
const offTimes = [];
for (const [k, rs] of Object.entries(cells)) {
  const mode = k.split("|")[1];
  const m = med(rs.map((x) => x.cd));
  for (const x of rs) {
    const key = x.other > 0 ? "off" : "lax";
    ratios[mode][key].push(x.cd / m);
    counts[mode + " " + key] = (counts[mode + " " + key] || 0) + 1;
    if (x.other > 0 && mode === "cold") offTimes.push(x.at);
  }
}
for (const [mode, v] of Object.entries(ratios)) {
  console.log(mode, "all-LAX runs", v.lax.length, "median ratio", med(v.lax).toFixed(2), "| runs with another location", v.off.length, "median ratio", v.off.length ? med(v.off).toFixed(2) : "-");
}
offTimes.sort();
console.log("cold off-LAX runs first/last", offTimes[0], offTimes[offTimes.length - 1]);
