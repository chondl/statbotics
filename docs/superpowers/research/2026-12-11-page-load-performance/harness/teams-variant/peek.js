// Prints one record's timeline: requests before content drawn (and a count after),
// bins, long tasks and the busy time from the trace.   node peek.js <record.json>
const fs = require("fs");
const r = JSON.parse(fs.readFileSync(process.argv[2], "utf8"));
const f = (v) => (v == null ? "-" : Math.round(v));
console.log(`${r.variant} ${r.scenario} ${r.mode} ${r.profile} r${r.run} ttfb ${f(r.ttfb)} fcp ${f(r.fcp)} cdDom ${f(r.cdDom)} cd ${f(r.cd)} rows ${r.rows} tabs ${r.mountedTabBodies}`);
const before = r.requests.filter((q) => q.start !== null && q.start <= r.cd);
const hosts = {};
for (const q of r.requests) hosts[q.host] = (hosts[q.host] || 0) + 1;
console.log("requests by host", JSON.stringify(hosts), "before cd", before.length);
for (const q of before.slice(0, 60)) console.log(`  ${f(q.start)}-${f(q.end)} ${q.status} ${q.type} ${q.diskCache ? "disk " : ""}${q.cfRay || ""} ${q.url.slice(0, 110)}`);
for (const b of r.bins) console.log(`  bin ${b.url.slice(-60)} body ${f(b.bodyAt)} inflate ${f(b.inflateMs)} parse ${f(b.parseStart)}+${f(b.parseMs)}`);
console.log("longtasks", r.longtasks.map((l) => `${f(l.start)}+${f(l.dur)}`).join(" "));
if (r.main && r.main.tasks) {
  const busy = r.main.tasks.filter((t) => t[0] < r.cd).reduce((s, t) => s + Math.min(t[1], r.cd - t[0]), 0);
  console.log("busy to cd", f(busy), "tasks", r.main.tasks.length);
}
console.log("console errors", r.consoleErrors);
