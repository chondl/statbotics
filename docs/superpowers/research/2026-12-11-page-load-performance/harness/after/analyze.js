// Figures for after-the-build.md, from the records on disk.
//   node harness/after/analyze.js > harness/after/analysis.txt
// Reads the morning's records (harness/data, harness/latency/data) and the after-the-build
// records (harness/after/data, harness/after/latency/data). Run numbers 90 and up are the
// proxy smoke checks and are left out.
//
// Content drawn is computed as harness/report.js computes it: the end of the first frame
// after the predicate held, never before First Contentful Paint on a page load.
// Edge location: the cf-ray suffix of every response from the site or data address that
// came over the network (answers from the browser's own caches carry the headers of the
// earlier response and are left out). A record is "nearest" when every such response came
// from San Jose (SJC), "LAX" when every one came from Los Angeles.
const fs = require("fs");
const path = require("path");
const H = path.join(__dirname, "..");
const SITE = "statbotics.popcornpenguins.com";
const DATAH = "data-statbotics.popcornpenguins.com";

function load(dir, tag) {
  if (!fs.existsSync(dir)) return [];
  return fs
    .readdirSync(dir)
    .filter((f) => f.endsWith(".json") && !f.startsWith("proxy-"))
    .map((f) => Object.assign(JSON.parse(fs.readFileSync(path.join(dir, f), "utf8")), { _set: tag }))
    .filter((r) => r.run < 90);
}
const before = load(path.join(H, "data"), "before").concat(load(path.join(H, "latency", "data"), "before"));
const after = load(process.env.AFTER_DIR || path.join(__dirname, "data"), "after").concat(load(path.join(__dirname, "latency", "data"), "after"));

const cdOf = (r) => (!r.ok || r.cd == null ? null : r.origin0 === 0 && r.fcp ? Math.max(r.cd, r.fcp) : r.cd);
const cached = (q) => q.diskCache || q.memoryCache || q.prefetchCache;
const pt = (iso) =>
  new Intl.DateTimeFormat("en-US", { timeZone: "America/Los_Angeles", weekday: "short", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit", hour12: false }).format(new Date(iso));
const med = (a) => {
  const s = a.filter((x) => x != null).sort((x, y) => x - y);
  if (!s.length) return null;
  const m = Math.floor(s.length / 2);
  return s.length % 2 ? s[m] : (s[m - 1] + s[m]) / 2;
};
const R = (v) => (v == null ? "-" : String(Math.round(v)));

for (const r of before.concat(after)) {
  r._locs = {};
  for (const q of r.requests || []) {
    if (![SITE, DATAH].includes(q.host) || !q.cfRay || cached(q)) continue;
    const l = q.cfRay.split("-").pop();
    r._locs[l] = (r._locs[l] || 0) + 1;
  }
  const ks = Object.keys(r._locs);
  r._sjc = ks.length > 0 && ks.every((k) => k === "SJC");
  r._lax = ks.length > 0 && ks.every((k) => k === "LAX");
  r._noNet = ks.length === 0;
  r._cd = cdOf(r);
}

// ---------- 1. Cells ----------
function cells(recs) {
  const c = {};
  for (const r of recs) {
    if (String(r.mode).startsWith("trace") || String(r.mode).startsWith("prime")) continue;
    const k = `${r.scenario} | ${r.mode} | ${r.profile}`;
    (c[k] = c[k] || []).push(r);
  }
  return c;
}
const CB = cells(before);
const CA = cells(after);
function line(rs) {
  const v = rs.map((r) => r._cd).filter((x) => x != null);
  const sj = rs.filter((r) => r._sjc || r._noNet).map((r) => r._cd);
  const lx = rs.filter((r) => r._lax || r._noNet).map((r) => r._cd);
  const under = v.filter((x) => x < 250).length;
  return `n ${rs.length} (drawn ${v.length}) med ${R(med(v))} range ${R(Math.min(...v))}-${R(Math.max(...v))} | SJC-only ${R(med(sj))} (n ${sj.length}) | LAX-only ${R(med(lx))} (n ${lx.length}) | under 250: ${under}/${v.length}`;
}
console.log("== 1. cells: content drawn ms, all runs; runs answered wholly from SJC or wholly from LAX (no network response counts as both)");
console.log("-- after");
for (const k of Object.keys(CA).sort()) console.log(`${k.padEnd(56)} ${line(CA[k])}`);
console.log("-- before (morning records, same computation)");
for (const k of Object.keys(CB).sort()) if (/\| (direct|direct-now|proxy-0|real-100)$/.test(k)) console.log(`${k.padEnd(56)} ${line(CB[k])}`);

// ---------- 2. Locations ----------
console.log("\n== 2. edge locations: records by mode, network responses by location, time span (PT)");
function locs(recs, label) {
  const g = {};
  for (const r of recs) {
    const k = `${label} ${r.mode} ${r.profile}`;
    const G = (g[k] = g[k] || { n: 0, sjc: 0, lax: 0, none: 0, mixed: 0, resp: {}, ats: [] });
    G.n++;
    G.ats.push(r.at);
    if (r._sjc) G.sjc++;
    else if (r._lax) G.lax++;
    else if (r._noNet) G.none++;
    else G.mixed++;
    for (const [l, v] of Object.entries(r._locs)) G.resp[l] = (G.resp[l] || 0) + v;
  }
  for (const k of Object.keys(g).sort()) {
    const G = g[k];
    G.ats.sort();
    console.log(`${k.padEnd(40)} records ${G.n}: wholly SJC ${G.sjc}, wholly LAX ${G.lax}, other or mixed ${G.mixed}, no network ${G.none}; responses ${JSON.stringify(G.resp)}; ${pt(G.ats[0])} to ${pt(G.ats[G.ats.length - 1])}`);
  }
}
locs(after, "after");
locs(before.filter((r) => /^(direct|direct-now|proxy-0|real-100)$/.test(r.profile)), "before");

// ---------- 3. Requests to the data address ----------
// Keys as in the plan's table: host and .bin dropped, content hash as {h}; icon sheets and
// their indexes left out. "(disk)" was answered by the browser's cache.
const key = (q) =>
  q.url
    .replace("https://" + DATAH + "/", "")
    .replace(/\.[0-9a-f]{12}\.bin/, ".{h}")
    .replace(/\.bin(\?.*)?$/, "")
    .replace(/^hist\/\d+\//, "hist/{e}/");
const isData = (q) => q.host === DATAH && q.method === "GET" && !/icon_sheets\//.test(q.url) && !/icons\//.test(q.url);
function reqList(r, beforeCd) {
  const cd = r.cd;
  return (r.requests || [])
    .filter(isData)
    .filter((q) => (beforeCd ? q.start != null && cd != null && q.start <= cd : q.start != null && cd != null && q.start > cd))
    .map((q) => key(q) + (q.status && q.status !== 200 ? ` (${q.status})` : "") + (cached(q) ? " (disk)" : q.failed ? " (failed)" : ""));
}
console.log("\n== 3. data-address requests before content drawn (most common list, runs with it of all), then after it until the record ended");
const shown = new Set();
for (const k of Object.keys(CA).sort()) {
  const rs = CA[k];
  if (!/\| direct$/.test(k)) continue;
  const tally = (beforeCd) => {
    const t = {};
    for (const r of rs) {
      const l = reqList(r, beforeCd).join(", ") || "none";
      t[l] = (t[l] || 0) + 1;
    }
    return Object.entries(t).sort((a, b) => b[1] - a[1]);
  };
  const b = tally(true);
  const a = tally(false);
  console.log(`${k}`);
  console.log(`   before cd: ${b.map(([l, n]) => `[${n}/${rs.length}] ${l}`).join("  ||  ")}`);
  console.log(`   after cd : ${a.slice(0, 2).map(([l, n]) => `[${n}/${rs.length}] ${l}`).join("  ||  ")}`);
}

// ---------- 4. Phases ----------
// Medians per cell: document first byte, end of the last site script before content
// drawn, first and last data-address request before it (start, end), content drawn; and
// the network data waits (sent to first byte) with their cf-cache-status.
console.log("\n== 4. phases, medians: ttfb | last site script end | first data start | last data end before cd | cd ; data waits (net) ; cf statuses of data requests before cd ; connections");
function phases(rs) {
  const v = { ttfb: [], scr: [], ds: [], de: [], cd: [], wait: [], newConn: 0, reuse: 0, cf: {} };
  for (const r of rs) {
    const cd = r.cd;
    if (cd == null) continue;
    v.ttfb.push(r.ttfb);
    const scr = r.requests.filter((q) => q.host === SITE && q.type === "Script" && q.end != null && q.end <= cd).map((q) => q.end);
    v.scr.push(scr.length ? Math.max(...scr) : null);
    const d = r.requests.filter((q) => isData(q) && q.start != null && q.start <= cd);
    v.ds.push(d.length ? Math.min(...d.map((q) => q.start)) : null);
    const de = d.filter((q) => q.end != null && q.end <= cd + 5).map((q) => q.end);
    v.de.push(de.length ? Math.max(...de) : null);
    v.cd.push(r._cd);
    for (const q of d) {
      if (cached(q)) continue;
      if (q.firstByte != null && q.sent != null) v.wait.push(q.firstByte - q.sent);
      v.cf[q.cf || "none"] = (v.cf[q.cf || "none"] || 0) + 1;
      if (q.connectionReused === false || (q.connect != null && q.connect > 0)) v.newConn++;
      else v.reuse++;
    }
  }
  return `${R(med(v.ttfb))} | ${R(med(v.scr))} | ${R(med(v.ds))} | ${R(med(v.de))} | ${R(med(v.cd))} ; wait med ${R(med(v.wait))} (n ${v.wait.length}) ; ${JSON.stringify(v.cf)} ; data conn new ${v.newConn} reused ${v.reuse}`;
}
for (const k of Object.keys(CA).sort()) if (/\| (direct|real-100|proxy-0|direct-now)$/.test(k)) console.log(`${k.padEnd(56)} ${phases(CA[k])}`);
console.log("-- before");
for (const k of Object.keys(CB).sort()) if (/\| (direct|real-100|proxy-0|direct-now)$/.test(k) && /(cold|repeat|in-site)/.test(k)) console.log(`${k.padEnd(56)} ${phases(CB[k])}`);

// ---------- 5. Long main-thread stretches before content drawn ----------
console.log("\n== 5. long animation frames before cd: median count and median summed duration per record");
for (const k of Object.keys(CA).sort()) {
  if (!/\| direct$/.test(k)) continue;
  const n = [], s = [], mx = [];
  for (const r of CA[k]) {
    if (r.cd == null) continue;
    const l = (r.loaf || []).filter((x) => x.start != null && x.start <= r.cd);
    n.push(l.length);
    s.push(l.reduce((a, x) => a + x.dur, 0));
    mx.push(l.length ? Math.max(...l.map((x) => x.dur)) : 0);
  }
  console.log(`${k.padEnd(56)} frames ${R(med(n))} summed ${R(med(s))} ms longest ${R(med(mx))} ms`);
}

// ---------- 6. Times ----------
const span = (rs) => {
  const a = rs.map((r) => r.at).sort();
  return a.length ? `${pt(a[0])} to ${pt(a[a.length - 1])} PT, ${rs.length} records` : "none";
};
console.log("\n== 6. time spans");
console.log("after all: " + span(after));
for (const m of [...new Set(after.map((r) => r.mode + " " + r.profile))].sort()) console.log(`  ${m}: ${span(after.filter((r) => r.mode + " " + r.profile === m))}`);
console.log("before all: " + span(before));
console.log("\nafter records with content drawn not seen: " + after.filter((r) => r._cd == null).map((r) => `${r.scenario} ${r.mode} r${r.run}: ${r.error}`).join("; "));
