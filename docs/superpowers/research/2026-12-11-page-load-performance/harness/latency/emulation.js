// Part 1 of strand G: what did Network.emulateNetworkConditions do to each request?
// Reads harness/data/*.json (read only) and prints tables to stdout.
//   node harness/latency/emulation.js > harness/latency/emulation.txt
// Only the focus scenarios' page loads (cold, repeat, repeat-expired) are compared,
// because only they were measured on all three network profiles.
const fs = require("fs");
const path = require("path");
const DATA = path.join(__dirname, "..", "data");
const PROFILES = ["direct", "broadband", "phone"];
const SITE = "statbotics.popcornpenguins.com";
const DATAH = "data-statbotics.popcornpenguins.com";

const recs = [];
for (const f of fs.readdirSync(DATA)) {
  if (!f.endsWith(".json")) continue;
  const m = f.match(/^(.+)__(cold|repeat|repeat-expired)__(direct|broadband|phone)__r(\d+)\.json$/);
  if (!m) continue;
  const r = JSON.parse(fs.readFileSync(path.join(DATA, f), "utf8"));
  if (!r.focus) continue;
  recs.push(r);
}
// Only scenarios that exist on all three profiles.
const scen = new Set(recs.filter((r) => r.profile === "phone").map((r) => r.scenario));
const R = recs.filter((r) => scen.has(r.scenario));

const q = (a, p) => {
  if (!a.length) return null;
  const s = [...a].sort((x, y) => x - y);
  return s[Math.min(s.length - 1, Math.max(0, Math.ceil(p * s.length) - 1))];
};
const f1 = (v) => (v == null ? "-" : v.toFixed(0));
function stats(a) {
  return `n=${String(a.length).padStart(5)} min ${f1(q(a, 0))} p10 ${f1(q(a, 0.1))} med ${f1(q(a, 0.5))} p90 ${f1(q(a, 0.9))} max ${f1(q(a, 1))}`;
}
function table(title, rows) {
  console.log("\n## " + title);
  for (const [k, a] of rows) console.log(k.padEnd(44) + stats(a));
}
const wait = (x) => (x.firstByte != null && x.sent != null ? x.firstByte - x.sent : null);
const startToFirst = (x) => (x.firstByte != null && x.start != null ? x.firstByte - x.start : null);
const cached = (x) => x.diskCache || x.memoryCache || x.prefetchCache;
const real = (x) => !cached(x) && x.status === 200 && x.protocol !== "data" && !x.failed;

function collect(filter, val, modes) {
  const out = {};
  for (const p of PROFILES) out[p] = [];
  for (const r of R) {
    if (modes && !modes.includes(r.mode)) continue;
    for (const x of r.requests) {
      if (!filter(x, r)) continue;
      const v = val(x, r);
      if (v != null && isFinite(v)) out[r.profile].push(v);
    }
  }
  return PROFILES.map((p) => [p, out[p]]);
}
const byProfile = (title, filter, val, modes) => table(title, collect(filter, val, modes));

console.log("Records: " + PROFILES.map((p) => p + " " + R.filter((r) => r.profile === p).length).join(", ") + "; scenarios: " + [...scen].sort().join(" "));

// 1. The document, cold.
const isDoc = (x) => x.type === "Document" && x.host === SITE;
const newConn = (x) => x.connect != null && x.connect > 0;
byProfile("document cold: dns ms", (x) => isDoc(x) && newConn(x), (x) => x.dns, ["cold"]);
byProfile("document cold: TCP connect ms (connect - tls)", (x) => isDoc(x) && newConn(x), (x) => x.connect - (x.tls || 0), ["cold"]);
byProfile("document cold: TLS ms", (x) => isDoc(x) && newConn(x), (x) => x.tls, ["cold"]);
byProfile("document cold: wait ms (sent -> first byte)", (x) => isDoc(x) && newConn(x), wait, ["cold"]);
byProfile("document cold: start -> first byte ms", (x) => isDoc(x) && newConn(x), startToFirst, ["cold"]);
byProfile("document cold: start -> sent ms (queue+dns+connect)", (x) => isDoc(x) && newConn(x), (x) => x.sent - x.start, ["cold"]);
byProfile("document cold: protocol h2=1 h3=0", (x) => isDoc(x), (x) => (x.protocol === "h2" ? 1 : 0), ["cold"]);
// Document on repeat (reused connection, revalidated or 200).
byProfile("document repeat: wait ms", (x) => isDoc(x) && !cached(x), wait, ["repeat", "repeat-expired"]);
byProfile("document repeat: start -> first byte ms", (x) => isDoc(x) && !cached(x), startToFirst, ["repeat", "repeat-expired"]);
byProfile("document repeat: status 304=1", (x) => isDoc(x), (x) => (x.status === 304 ? 1 : 0), ["repeat", "repeat-expired"]);

// 2. New connections per host, cold.
for (const [h, name] of [[SITE, "site"], [DATAH, "data"]]) {
  for (const proto of ["h2", "h3"]) {
    const fl = (x) => x.host === h && x.protocol === proto && newConn(x) && !isDoc(x);
    byProfile(`${name} ${proto} new connection cold: TCP connect ms`, fl, (x) => x.connect - (x.tls || 0), ["cold"]);
    byProfile(`${name} ${proto} new connection cold: TLS ms`, fl, (x) => x.tls, ["cold"]);
    byProfile(`${name} ${proto} new connection cold: wait ms`, fl, wait, ["cold"]);
  }
}
byProfile("third-party new connection cold: TCP connect ms", (x) => !x.host.endsWith("popcornpenguins.com") && newConn(x), (x) => x.connect - (x.tls || 0), ["cold"]);
byProfile("third-party new connection cold: TLS ms", (x) => !x.host.endsWith("popcornpenguins.com") && newConn(x), (x) => x.tls, ["cold"]);

// 3. Requests on a reused connection, from the network, by host, type and protocol.
const groups = [
  ["site Script h2 reused", (x) => x.host === SITE && x.type === "Script" && x.protocol === "h2"],
  ["site Script/Other h3 reused", (x) => x.host === SITE && (x.type === "Script" || x.type === "Other") && x.protocol === "h3"],
  ["site Stylesheet reused", (x) => x.host === SITE && x.type === "Stylesheet"],
  ["site Image reused", (x) => x.host === SITE && x.type === "Image"],
  ["data Fetch reused", (x) => x.host === DATAH && x.type === "Fetch"],
  ["third-party reused", (x) => !x.host.endsWith("popcornpenguins.com")],
];
for (const [name, fl] of groups) {
  byProfile(`cold ${name}: wait ms`, (x) => fl(x) && real(x) && x.connectionReused && !isDoc(x), wait, ["cold"]);
}
for (const [name, fl] of groups) {
  byProfile(`repeat* ${name} from network: wait ms`, (x) => fl(x) && !cached(x) && x.status != null && x.protocol !== "data" && !isDoc(x), wait, ["repeat", "repeat-expired"]);
}

// 4. Served from Chromium's caches.
byProfile("repeat* disk cache: start -> end ms", (x) => x.diskCache && !x.memoryCache, (x) => x.end - x.start, ["repeat", "repeat-expired"]);
byProfile("repeat* disk cache: start -> first byte ms", (x) => x.diskCache && !x.memoryCache, startToFirst, ["repeat", "repeat-expired"]);
byProfile("repeat* memory cache: start -> end ms", (x) => x.memoryCache, (x) => x.end - x.start, ["repeat", "repeat-expired"]);
byProfile("cold prefetch cache: start -> end ms", (x) => x.prefetchCache, (x) => x.end - x.start, ["cold"]);
byProfile("any 304: wait ms", (x) => x.status === 304, wait);
byProfile("any 304: start -> first byte ms", (x) => x.status === 304, startToFirst);

// 5. Throughput on large responses (encoded bytes over first byte -> end).
for (const [lo, hi] of [[100e3, 300e3], [300e3, 1e9]]) {
  byProfile(`from network, ${lo / 1e3}-${hi > 1e8 ? "inf" : hi / 1e3} KB: transfer ms`, (x) => real(x) && x.encoded >= lo && x.encoded < hi, (x) => x.end - x.firstByte);
  byProfile(`from network, ${lo / 1e3}-${hi > 1e8 ? "inf" : hi / 1e3} KB: Mbit/s`, (x) => real(x) && x.encoded >= lo && x.encoded < hi && x.end - x.firstByte > 1, (x) => (x.encoded * 8) / ((x.end - x.firstByte) * 1000));
}

// 6. Same address, same scenario and load mode: per-URL median across profiles, then the
// difference (broadband - direct, phone - direct) over URLs.
function perUrl(metric, fl, modes) {
  const m = {};
  for (const r of R) {
    if (!modes.includes(r.mode)) continue;
    for (const x of r.requests) {
      if (!fl(x)) continue;
      const v = metric(x);
      if (v == null) continue;
      const k = r.scenario + "|" + r.mode + "|" + x.url;
      (m[k] = m[k] || { direct: [], broadband: [], phone: [] })[r.profile].push(v);
    }
  }
  const d = { broadband: [], phone: [] };
  for (const k of Object.keys(m)) {
    const e = m[k];
    if (e.direct.length < 3) continue;
    const md = q(e.direct, 0.5);
    for (const p of ["broadband", "phone"]) if (e[p].length >= 3) d[p].push(q(e[p], 0.5) - md);
  }
  return d;
}
for (const [name, fl] of [
  ["data Fetch reused, cold", (x) => x.host === DATAH && x.type === "Fetch" && real(x) && x.connectionReused],
  ["site Script h2 reused, cold", (x) => x.host === SITE && x.type === "Script" && x.protocol === "h2" && real(x) && x.connectionReused],
]) {
  const d = perUrl(wait, fl, ["cold"]);
  table(`per-address median wait, profile minus direct: ${name}`, [["broadband - direct", d.broadband], ["phone - direct", d.phone]]);
}

// 6b. How many requests from the network sit at the floor (within 5 ms above the latency)
// and how many are below it.
for (const [p, lat] of [["direct", 40], ["broadband", 40], ["direct", 150], ["phone", 150]]) {
  const w = [];
  for (const r of R) if (r.profile === p) for (const x of r.requests) if (!cached(x) && x.status != null && x.protocol !== "data" && wait(x) != null) w.push(wait(x));
  const below = w.filter((v) => v < lat - 1).length;
  const at = w.filter((v) => v >= lat - 1 && v < lat + 5).length;
  console.log(`\n## ${p}: waits below ${lat} ms: ${below} of ${w.length}; within ${lat - 1}..${lat + 5} ms: ${at}`);
}

// 6c. Worker entry scripts (fetched for new Worker()) by profile.
byProfile("worker entry script 268/647: wait ms", (x) => /\/(268|647)\.[0-9a-f]+\.js/.test(x.url) && !cached(x) && x.status != null, wait);
byProfile("worker entry script 268/647: from cache (1=yes)", (x) => /\/(268|647)\.[0-9a-f]+\.js/.test(x.url), (x) => (cached(x) ? 1 : 0));

// 7. Requests from a web worker: any request whose initiator is a worker script.
let workerReqs = 0;
const workerUrls = new Set();
for (const f of fs.readdirSync(DATA)) {
  if (!f.endsWith(".json")) continue;
  const r = JSON.parse(fs.readFileSync(path.join(DATA, f), "utf8"));
  for (const x of r.requests || []) {
    if (/\/(268|647|102)\.[0-9a-f]+\.js/.test(x.url)) {
      workerReqs++;
      workerUrls.add(f.split("__")[0] + " " + x.url.replace(/^https:\/\/[^/]+/, "") + " " + x.type + " " + x.initiator);
    }
  }
}
console.log("\n## worker script requests seen in any record (all scenarios): " + workerReqs);
for (const u of workerUrls) console.log("  " + u);
