// The blog's cold `direct` runs: first byte, content in the page, stylesheet end, paint.
//   node harness/d-blog-cold.js harness/data > harness/d-blog-cold.txt
// Fields: `ttfb`; `cdDom` (the page-kind test first held); `end` of the one Stylesheet
// request at the site address; `fcp`; and the edge location of the document.
const fs = require("fs");
const path = require("path");
const dir = process.argv[2];
const rows = [];
for (let i = 1; i <= 5; i++) {
  const r = JSON.parse(fs.readFileSync(path.join(dir, `blog__cold__direct__r0${i}.json`), "utf8"));
  const css = r.requests.find((q) => q.type === "Stylesheet" && q.host === "statbotics.popcornpenguins.com");
  const doc = r.requests.find((q) => q.type === "Document");
  rows.push({ run: i, ttfb: r.ttfb, cdDom: r.cdDom, css: css && css.end, fcp: r.fcp, loc: doc && doc.cfRay ? doc.cfRay.split("-").pop() : "-" });
}
const med = (k) => rows.map((x) => x[k]).sort((a, b) => a - b)[2];
console.log("run ttfb cdDom stylesheet_end fcp document_from");
for (const x of rows) console.log(x.run, Math.round(x.ttfb), Math.round(x.cdDom), Math.round(x.css), Math.round(x.fcp), x.loc);
console.log("median", Math.round(med("ttfb")), Math.round(med("cdDom")), Math.round(med("css")), Math.round(med("fcp")));
