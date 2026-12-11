// Where does proxy-0 lose time against strand A's direct on cold loads?
//   node harness/latency/proxy-cost.js > harness/latency/proxy-cost.txt
// Per focus scenario, cold, medians over runs of moments in the load (ms from navigation
// start): document end, last script named in the HTML ends, first data request starts,
// last data file before content drawn ends, content drawn; and the transfer rate of
// responses of 300 KB or more.
const fs = require("fs");
const path = require("path");
const SITE = "statbotics.popcornpenguins.com";
const DATAH = "data-statbotics.popcornpenguins.com";
const SCEN = ["home", "teams-2027", "team-254", "event-2026casnf", "match-2026casnf_qm1"];
function load(dir, prof) {
  const out = [];
  for (const f of fs.readdirSync(dir)) {
    const m = f.match(/^(.+)__cold__(.+)__r(\d+)\.json$/);
    if (m && SCEN.includes(m[1]) && m[2] === prof && Number(m[3]) < 90) out.push(JSON.parse(fs.readFileSync(path.join(dir, f), "utf8")));
  }
  return out;
}
const med = (a) => {
  const s = a.filter((v) => v != null).sort((x, y) => x - y);
  if (!s.length) return null;
  const n = s.length;
  return n % 2 ? s[(n - 1) / 2] : (s[n / 2 - 1] + s[n / 2]) / 2;
};
const r0 = (v) => (v == null ? "-" : Math.round(v));
const sets = {
  direct: load(path.join(__dirname, "..", "data"), "direct"),
  "direct-now": load(path.join(__dirname, "data"), "direct-now"),
  "proxy-0": load(path.join(__dirname, "data"), "proxy-0"),
  "real-50": load(path.join(__dirname, "data"), "real-50"),
  "real-100": load(path.join(__dirname, "data"), "real-100"),
};
function moments(r) {
  const doc = r.requests.find((x) => x.type === "Document" && x.host === SITE);
  const parserScripts = r.requests.filter((x) => x.host === SITE && x.type === "Script" && x.initiator === "parser");
  const data = r.requests.filter((x) => x.host === DATAH && x.type === "Fetch");
  const before = data.filter((x) => x.end != null && r.cd != null && x.end <= r.cd);
  return {
    doc: doc ? doc.end : null,
    scripts: parserScripts.length ? Math.max(...parserScripts.map((x) => x.end || 0)) : null,
    firstData: data.length ? Math.min(...data.map((x) => x.start)) : null,
    lastData: before.length ? Math.max(...before.map((x) => x.end)) : null,
    cd: r.cd,
    edge: doc && doc.cfRay ? doc.cfRay.split("-").pop() : "-",
  };
}
console.log("| scenario | network profile | runs | document end | scripts end | first data request | last data file before content drawn | content drawn | document edge |");
for (const s of SCEN) for (const p of Object.keys(sets)) {
  const ms = sets[p].filter((r) => r.scenario === s).map(moments);
  const edges = {};
  for (const m of ms) edges[m.edge] = (edges[m.edge] || 0) + 1;
  console.log(`| ${s} | ${p} | ${ms.length} | ${r0(med(ms.map((m) => m.doc)))} | ${r0(med(ms.map((m) => m.scripts)))} | ${r0(med(ms.map((m) => m.firstData)))} | ${r0(med(ms.map((m) => m.lastData)))} | ${r0(med(ms.map((m) => m.cd)))} | ${JSON.stringify(edges)} |`);
}
console.log("\n## responses of 300 KB or more from the network, cold: transfer (first byte to end), median ms and Mbit/s");
for (const p of Object.keys(sets)) {
  const t = [], rate = [];
  for (const r of sets[p]) for (const x of r.requests) {
    if (x.diskCache || x.memoryCache || x.prefetchCache || x.status !== 200 || !(x.encoded >= 300e3) || x.firstByte == null || x.end == null) continue;
    const d = x.end - x.firstByte;
    t.push(d);
    if (d > 1) rate.push((x.encoded * 8) / (d * 1000));
  }
  console.log(`${p}: n=${t.length} transfer ${r0(med(t))} ms, ${med(rate) == null ? "-" : med(rate).toFixed(1)} Mbit/s`);
}
// A's direct records: when were they taken (UTC)?
const at = sets.direct.map((r) => r.at).sort();
console.log(`\ndirect cold records of these scenarios: ${at.length}, from ${at[0]} to ${at[at.length - 1]} (UTC)`);
