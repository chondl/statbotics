// Checks that a real-latency run added what it was meant to add, from its own records.
//   node harness/latency/validate.js [profile ...]     (default: every profile found)
//
// Baseline: the proxy control (`proxy-0`, 0 ms added) recorded through the same proxy in
// the same session, for the same scenarios and load modes; for `proxy-0` itself, strand
// A's `direct` records in harness/data/. Expected, for a profile adding A ms of round
// trip over its baseline:
//   TCP connect and TLS handshake of every new connection (all hosts pooled): +A
//   wait (sent -> first byte) of a request on a reused connection: +A
//   requests from Chromium's own caches: +0
// The gate (exit 1) is on the three gated rows: handshakes of all hosts pooled, and the
// `repeat` document's wait (one request alone on a warm connection, so its wait is one
// round trip plus the edge's time). A median off its expectation by more than
// max(TOL_MS, 35% of A) fails; TOL_MS defaults to 10 ms. The per-address handshake rows
// and the multiplexed waits are shown, not gated: a single load gives one handshake
// sample per address, spread about +-30 ms between loads, and a multiplexed wait is not
// a round-trip measure.
const fs = require("fs");
const path = require("path");
const { REAL } = require("./run-real.js");
const SITE = "statbotics.popcornpenguins.com";
const DATAH = "data-statbotics.popcornpenguins.com";
const TOL_MS = Number(process.env.TOL_MS || 10);

function load(dir, keep) {
  const out = [];
  if (!fs.existsSync(dir)) return out;
  for (const f of fs.readdirSync(dir)) {
    const m = f.match(/^(.+)__(cold|repeat|repeat-expired)__(.+)__r(\d+)\.json$/);
    if (m && keep(m[1], m[2], m[3], Number(m[4]))) out.push(JSON.parse(fs.readFileSync(path.join(dir, f), "utf8")));
  }
  return out;
}
const med = (a) => (a.length ? [...a].sort((x, y) => x - y)[Math.floor((a.length - 1) / 2)] : null);
const cached = (x) => x.diskCache || x.memoryCache || x.prefetchCache;
const wait = (x) => (x.firstByte != null && x.sent != null ? x.firstByte - x.sent : null);
const newConn = (x) => x.connect != null && x.connect > 0 && x.protocol !== "h3";
// name, mode, filter, value, shifts by A, gated
const METRICS = [
  ["TCP connect, all hosts", "cold", newConn, (x) => x.connect - (x.tls || 0), true, true],
  ["TLS, all hosts", "cold", newConn, (x) => x.tls, true, true],
  ["repeat document wait", "repeat", (x) => x.host === SITE && x.type === "Document" && !cached(x) && x.status === 200, wait, true, true],
  // Multiplexed waits: many requests in flight on one HTTP/2 connection, so a wait
  // includes queuing behind other streams' bytes and the edge's own order; shown only.
  ["data fetch wait, reused", "cold", (x) => x.host === DATAH && x.type === "Fetch" && x.connectionReused && !cached(x) && x.status === 200, wait, true, false],
  ["site script wait, reused", "cold", (x) => x.host === SITE && x.type === "Script" && x.connectionReused && !cached(x) && x.status === 200, wait, true, false],
  ["site TCP connect", "cold", (x) => x.host === SITE && x.type === "Document" && newConn(x), (x) => x.connect - (x.tls || 0), true, false],
  ["site TLS", "cold", (x) => x.host === SITE && x.type === "Document" && newConn(x), (x) => x.tls, true, false],
  ["data TCP connect", "cold", (x) => x.host === DATAH && newConn(x), (x) => x.connect - (x.tls || 0), true, false],
  ["data TLS", "cold", (x) => x.host === DATAH && newConn(x), (x) => x.tls, true, false],
  ["disk cache start->end", "repeat", (x) => x.diskCache && !x.memoryCache, (x) => x.end - x.start, false, false],
];
function values(recs, mode, fl, val) {
  const a = [];
  for (const r of recs) if (r.mode === mode) for (const x of r.requests) if (fl(x)) {
    const v = val(x);
    if (v != null && isFinite(v)) a.push(v);
  }
  return a;
}

// PERF_LATENCY_DIR: the real-latency records; PERF_DIRECT_DIR: the direct records the
// proxy control is checked against (defaults: the morning's folders).
const ldir = process.env.PERF_LATENCY_DIR || path.join(__dirname, "data");
const directDir = process.env.PERF_DIRECT_DIR || path.join(__dirname, "..", "data");
const found = new Set(load(ldir, () => true).map((r) => r.profile));
const profiles = process.argv.slice(2).length ? process.argv.slice(2) : [...found].sort();
let allOk = true;
for (const p of profiles) {
  const add = REAL[p] ? REAL[p].addRtt : null;
  const recs = load(ldir, (s, m, pr) => pr === p);
  const scen = new Set(recs.map((r) => r.scenario));
  const modes = new Set(recs.map((r) => r.mode));
  let base, baseName, shift;
  if (p !== "proxy-0" && found.has("proxy-0")) {
    base = load(ldir, (s, m, pr, run) => pr === "proxy-0" && run < 90 && scen.has(s) && modes.has(m));
    baseName = "proxy-0";
    shift = add;
  } else {
    base = load(directDir, (s, m, pr) => pr === "direct" && scen.has(s) && modes.has(m));
    baseName = "direct";
    shift = add;
  }
  console.log(`\n${p}: add ${add} ms; ${recs.length} records; baseline ${baseName}, ${base.length} records`);
  for (const [name, mode, fl, val, shifts, gated] of METRICS) {
    const a = values(recs, mode, fl, val);
    const b = values(base, mode, fl, val);
    const ma = med(a), mb = med(b);
    let verdict = "";
    if (add != null && ma != null && mb != null) {
      const expect = mb + (shifts ? shift : 0);
      const ok = Math.abs(ma - expect) <= Math.max(TOL_MS, 0.35 * add);
      verdict = (gated ? (ok ? "ok" : "OFF") : "shown") + ` (expected ~${expect.toFixed(0)}, measured ${ma - mb >= 0 ? "+" : ""}${(ma - mb).toFixed(0)})`;
      if (!ok && gated) allOk = false;
    }
    console.log(`  ${name.padEnd(26)} median ${ma == null ? "-" : ma.toFixed(0)} ms (n=${a.length}); ${baseName} ${mb == null ? "-" : mb.toFixed(0)} ms (n=${b.length}) ${verdict}`);
  }
}
process.exit(allOk ? 0 : 1);
