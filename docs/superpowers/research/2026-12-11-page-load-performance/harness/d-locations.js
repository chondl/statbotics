// Edge location of every record and, for each cell the report shows, the median over all
// runs against the median over runs answered wholly from Los Angeles (LAX).
//   node harness/d-locations.js harness/data > harness/d-locations.txt
// A record is "off LAX" when any response from the site or data address carried a cf-ray
// suffix other than LAX.
const fs = require("fs");
const path = require("path");
const dir = process.argv[2];
const SITE = "statbotics.popcornpenguins.com";
const DATA = "data-statbotics.popcornpenguins.com";
const FOCUS = new Set(require(path.join(__dirname, "scenarios.js")).SCENARIOS.filter((s) => s.focus).map((s) => s.id));
const pt = (iso) => new Date(iso).toLocaleTimeString("en-US", { timeZone: "America/Los_Angeles", hour12: false }).slice(0, 5);
// Median and content drawn exactly as harness/report.js computes them.
const med = (a) => {
  const s = a.filter((x) => x != null).sort((x, y) => x - y);
  if (!s.length) return "-";
  const m = Math.floor(s.length / 2);
  return Math.round(s.length % 2 ? s[m] : (s[m - 1] + s[m]) / 2);
};
const cdOf = (r) => {
  if (!r.ok || r.cd == null) return null;
  return r.origin0 === 0 && r.fcp ? Math.max(r.cd, r.fcp) : r.cd;
};
const recs = [];
for (const f of fs.readdirSync(dir)) if (f.endsWith(".json")) recs.push(JSON.parse(fs.readFileSync(path.join(dir, f), "utf8")));
for (const r of recs) {
  r._locs = {};
  for (const q of r.requests || []) {
    if (![SITE, DATA].includes(q.host) || !q.cfRay) continue;
    const l = q.cfRay.split("-").pop();
    r._locs[l] = (r._locs[l] || 0) + 1;
  }
  r._off = Object.keys(r._locs).some((k) => k !== "LAX");
  r._focus = FOCUS.has(r.scenario);
  r._cd = cdOf(r);
}
const off = recs.filter((r) => r._off).map((r) => r.at).sort();
console.log(`records ${recs.length}, off LAX ${off.length}, first ${pt(off[0])} last ${pt(off[off.length - 1])} PT`);

console.log("\n== groups: records off LAX, locations of their responses, time span (PT)");
const groups = {};
for (const r of recs) {
  const kind = r.mode === "in-site" || r.mode === "action" || String(r.mode).startsWith("trace") ? r.mode : r._focus ? "focus " + r.mode : "other " + r.mode;
  const k = `${kind} | ${r.profile}`;
  const G = (groups[k] = groups[k] || { n: 0, off: 0, locs: {}, ats: [] });
  G.n++;
  G.ats.push(r.at);
  if (r._off) G.off++;
  for (const [l, v] of Object.entries(r._locs)) G.locs[l] = (G.locs[l] || 0) + v;
}
for (const k of Object.keys(groups).sort()) {
  const G = groups[k];
  G.ats.sort();
  console.log(`${k.padEnd(34)} records ${G.n}, off LAX ${G.off}, responses ${JSON.stringify(G.locs)}, ${pt(G.ats[0])}-${pt(G.ats[G.ats.length - 1])}`);
}

console.log("\n== cells: median content drawn, all runs / LAX-only runs (n LAX of n)");
const cells = {};
for (const r of recs) {
  if (r._cd == null) continue;
  const k = `${r.scenario} | ${r.mode} | ${r.profile}`;
  (cells[k] = cells[k] || []).push(r);
}
for (const k of Object.keys(cells).sort()) {
  const rs = cells[k];
  const lax = rs.filter((r) => !r._off);
  const maxLax = lax.length ? Math.round(Math.max(...lax.map((r) => r._cd))) : "-";
  console.log(`${k.padEnd(52)} all ${med(rs.map((r) => r._cd))} | LAX ${med(lax.map((r) => r._cd))} (n ${lax.length} of ${rs.length}), slowest LAX run ${maxLax}`);
}

console.log("\n== focus, direct: scenarios with every LAX run under 250 ms");
for (const mode of ["repeat", "repeat-expired"]) {
  let all = 0, laxAll = 0, n = 0;
  for (const s of FOCUS) {
    const rs = cells[`${s} | ${mode} | direct`];
    if (!rs) continue;
    n++;
    if (Math.max(...rs.map((r) => r._cd)) < 250) all++;
    const lax = rs.filter((r) => !r._off);
    if (lax.length && Math.max(...lax.map((r) => r._cd)) < 250) laxAll++;
  }
  console.log(`${mode}: of ${n} scenarios, every run under 250 ms: all runs ${all}, LAX runs ${laxAll}`);
}
