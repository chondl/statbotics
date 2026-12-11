// Progress of the campaign: records done, rate over the last 30 minutes, by mode/profile.
const fs = require("fs");
const path = require("path");
const D = path.join(__dirname, "data");
const recs = fs.readdirSync(D).filter((f) => f.endsWith(".json")).map((f) => {
  const r = JSON.parse(fs.readFileSync(path.join(D, f), "utf8"));
  return { at: Date.parse(r.at), mode: r.mode, profile: r.profile, focus: r.focus };
});
recs.sort((a, b) => a.at - b.at);
const first = recs[0].at, last = recs[recs.length - 1].at;
const recent = recs.filter((r) => r.at > last - 30 * 60000);
const rateAll = recs.length / ((last - first) / 60000);
const rateRecent = recent.length / ((last - recent[0].at) / 60000);
const by = {};
for (const r of recs) { const k = r.profile + " " + (r.focus ? "focus" : "other") + " " + r.mode; by[k] = (by[k] || 0) + 1; }
console.log("records", recs.length, "first", new Date(first).toISOString(), "last", new Date(last).toISOString());
console.log("rate all", rateAll.toFixed(2), "/min; last 30 min", rateRecent.toFixed(2), "/min");
console.log(JSON.stringify(by));
