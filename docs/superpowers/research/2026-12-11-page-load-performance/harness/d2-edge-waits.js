// Request wait (sent to first byte) by edge location, for requests answered over the
// network (not from a browser cache) on profiles without network emulation.
//   node harness/d2-edge-waits.js harness/data harness/teams-variant/data > harness/d2-edge-waits.txt
// First argument: strand A's records (profile `direct` only; `broadband` and `phone`
// emulate latency). Further arguments: folders searched recursively (strand H's records,
// profiles `direct` and `cpu4`, neither emulating the network).
// Groups: host (site or data address), connection reused or new, edge location (cf-ray).
// For a new connection it also reports the setup (`connect`, which includes TLS).
const fs = require("fs");
const path = require("path");
const SITE = "statbotics.popcornpenguins.com";
const DATA = "data-statbotics.popcornpenguins.com";
const med = (a) => {
  const s = a.filter((x) => x != null && !Number.isNaN(x)).sort((x, y) => x - y);
  if (!s.length) return "-";
  const m = Math.floor(s.length / 2);
  return Math.round(s.length % 2 ? s[m] : (s[m - 1] + s[m]) / 2);
};
const pt = (iso) => new Date(iso).toLocaleString("en-US", { timeZone: "America/Los_Angeles", hour12: false, weekday: "short", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit" });
function walk(d, out) {
  for (const f of fs.readdirSync(d)) {
    const p = path.join(d, f);
    if (fs.statSync(p).isDirectory()) walk(p, out);
    else if (f.endsWith(".json")) out.push(p);
  }
  return out;
}
function run(label, files, profiles) {
  const g = {};
  let first = null, last = null, nrec = 0;
  for (const f of files) {
    const r = JSON.parse(fs.readFileSync(f, "utf8"));
    if (!profiles.includes(r.profile)) continue;
    nrec++;
    if (!first || r.at < first) first = r.at;
    if (!last || r.at > last) last = r.at;
    for (const q of r.requests || []) {
      if (![SITE, DATA].includes(q.host) || !q.cfRay) continue;
      if (q.memoryCache || q.diskCache || q.prefetchCache) continue;
      if (q.sent == null || q.firstByte == null) continue;
      const loc = q.cfRay.split("-").pop();
      const k = `${q.host === SITE ? "site" : "data"} | ${q.connectionReused ? "open" : "new "} | ${loc}`;
      const G = (g[k] = g[k] || { wait: [], setup: [] });
      G.wait.push(q.firstByte - q.sent);
      // `connect` is connectEnd − connectStart and already contains the TLS handshake.
      if (!q.connectionReused && q.connect != null) G.setup.push(q.connect);
    }
  }
  console.log(`== ${label}: ${nrec} records, profiles ${profiles.join(", ")}, ${first ? pt(first) : "-"} to ${last ? pt(last) : "-"} PT`);
  console.log("host | connection | location   requests  wait median  setup median (new connections)");
  for (const k of Object.keys(g).sort()) {
    const G = g[k];
    console.log(`${k.padEnd(20)} ${String(G.wait.length).padStart(6)}  ${String(med(G.wait)).padStart(6)}  ${G.setup.length ? String(med(G.setup)).padStart(6) : "     -"}`);
  }
  console.log("");
}
const [a, ...rest] = process.argv.slice(2);
run("strand A", walk(a, []).filter((f) => !f.includes(`${path.sep}latency${path.sep}`)), ["direct"]);
for (const d of rest) run(`strand H (${d})`, walk(d, []), ["direct", "cpu4"]);
