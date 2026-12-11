// Debug helper: the Cloudflare data centre of each record's document and data requests,
// over time, with the document TTFB and the first data request's duration.
const fs = require("fs");
const path = require("path");
const D = path.join(__dirname, "data");
const rows = [];
for (const f of fs.readdirSync(D)) {
  const r = JSON.parse(fs.readFileSync(path.join(D, f), "utf8"));
  const doc = r.requests.find((x) => x.type === "Document" && x.host === "statbotics.popcornpenguins.com");
  const data = r.requests.filter((x) => x.host === "data-statbotics.popcornpenguins.com" && x.cfRay);
  const dc = (x) => (x && x.cfRay ? x.cfRay.split("-").pop() : "-");
  rows.push({ at: r.at, mode: r.mode, profile: r.profile, doc: dc(doc), data: [...new Set(data.map(dc))].join("+"), ttfb: r.ttfb });
}
rows.sort((a, b) => (a.at < b.at ? -1 : 1));
let prev = null;
for (const x of rows) {
  const k = x.doc + "/" + x.data;
  if (k !== prev) console.log(x.at, x.profile, x.mode, "doc", x.doc, "data", x.data);
  prev = k;
}
