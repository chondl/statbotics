// For each cold cell (direct, broadband), which run number is slowest, and its phase markers.
const fs = require("fs");
const path = require("path");
const dir = process.argv[2];
// The 14 focus scenarios only.
const FOCUS = new Set(require(path.join(__dirname, "scenarios.js")).SCENARIOS.filter((s) => s.focus).map((s) => s.id));
const cells = {};
for (const f of fs.readdirSync(dir)) {
  if (!f.endsWith(".json")) continue;
  const r = JSON.parse(fs.readFileSync(path.join(dir, f), "utf8"));
  if (r.mode !== "cold" || !["direct", "broadband"].includes(r.profile)) continue;
  if (!FOCUS.has(r.scenario)) continue;
  const k = `${r.scenario} ${r.profile}`;
  (cells[k] = cells[k] || []).push(r);
}
const rankCount = {};
for (const [k, rs] of Object.entries(cells)) {
  rs.sort((a, b) => (b.cd || 0) - (a.cd || 0));
  const s = rs[0];
  const sorted = rs.map((x) => x.cd).sort((a, b) => a - b);
  const med = sorted[Math.floor(sorted.length / 2)];
  const docEnd = (s.requests || []).find((q) => q.type === "Document");
  const man = (s.requests || []).find((q) => /manifest\.bin/.test(q.url));
  rankCount[s.run] = (rankCount[s.run] || 0) + 1;
  console.log(k, "slowest run", s.run, "cd", Math.round(s.cd), "median", Math.round(med), "ttfb", Math.round(s.ttfb), "fcp", Math.round(s.fcp), "manifest start/end", man ? Math.round(man.start) + "/" + Math.round(man.end) : "-", "doc connect", docEnd && docEnd.connect ? Math.round(docEnd.connect) : "-");
}
console.log("slowest run number counts", JSON.stringify(rankCount));
