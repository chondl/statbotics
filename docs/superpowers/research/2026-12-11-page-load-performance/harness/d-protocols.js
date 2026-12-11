// Counts protocol per host per load mode, and beacon presence, across strand A's records.
const fs = require("fs");
const path = require("path");
const dir = process.argv[2];
const out = {};
let beaconRuns = 0, runs = 0;
const beaconStart = [];
for (const f of fs.readdirSync(dir)) {
  if (!f.endsWith(".json")) continue;
  const r = JSON.parse(fs.readFileSync(path.join(dir, f), "utf8"));
  if (!r.requests) continue;
  runs++;
  let b = false;
  for (const q of r.requests) {
    if (!["statbotics.popcornpenguins.com", "data-statbotics.popcornpenguins.com"].includes(q.host)) {
      if (q.host === "static.cloudflareinsights.com") { b = true; if (r.mode === "cold") beaconStart.push(q.start); }
      continue;
    }
    if (q.diskCache || q.memoryCache || q.prefetchCache) continue;
    const k = `${r.mode} ${r.profile} ${q.host} ${q.type === "Document" ? "doc" : "other"} ${q.protocol}`;
    out[k] = (out[k] || 0) + 1;
  }
  if (b) beaconRuns++;
}
for (const k of Object.keys(out).sort()) console.log(k, out[k]);
beaconStart.sort((a, b) => a - b);
console.log("runs", runs, "runs with beacon", beaconRuns, "cold beacon start median", beaconStart[Math.floor(beaconStart.length / 2)]);
