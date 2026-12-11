// Debug helper: print one record's timeline (requests before content drawn, bins, long tasks).
const fs = require("fs");
const d = JSON.parse(fs.readFileSync(process.argv[2], "utf8"));
const f = (v) => (v == null ? "-" : Math.round(v));
console.log(d.scenario, d.mode, d.profile, "ttfb", f(d.ttfb), "fcp", f(d.fcp), "lcp", f(d.lcp), "cdDom", f(d.cdDom), "cd", f(d.cd), "err", d.error);
const lim = process.argv[3] === "all" ? Infinity : (d.cd || 1e9) + 50;
for (const r of d.requests) {
  if (r.start > lim) continue;
  const cache = r.memoryCache ? "mem" : r.diskCache ? "disk" : r.prefetchCache ? "prefetch" : "net";
  console.log(
    `${f(r.start).toString().padStart(6)} ${f(r.firstByte).toString().padStart(6)} ${f(r.end).toString().padStart(6)} ${String(r.status).padEnd(4)} ${cache.padEnd(5)} ${String(r.cf).padEnd(8)} ${String(r.encoded).padStart(8)} ${String(r.decoded).padStart(8)} ${r.type.padEnd(10)} ${r.url.replace("https://statbotics.popcornpenguins.com", "S").replace("https://data-statbotics.popcornpenguins.com", "D").slice(0, 90)}`
  );
}
for (const b of d.bins) console.log("BIN", b.url.slice(0, 60), "bytes", b.bytes, "bodyAt", f(b.bodyAt), "inflate", b.inflateMs.toFixed(1), "parse", b.parseMs.toFixed(1));
for (const l of d.longtasks) console.log("LONG", f(l.start), f(l.dur));
for (const l of d.loaf) console.log("LOAF", f(l.start), f(l.dur), l.scripts.map((s) => `${s.type}:${s.src.slice(-40)}:${f(s.dur)}`).join(" | "));
for (const i of d.idb) console.log("IDB", f(i.at), i.syncMs.toFixed(1), i.key);
if (d.trace) console.log("TRACE", JSON.stringify(d.trace));
if (d.sim) console.log("SIM", JSON.stringify(d.sim));
