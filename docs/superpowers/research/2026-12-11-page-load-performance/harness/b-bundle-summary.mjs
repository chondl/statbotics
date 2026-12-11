// Prints a one-line-per-page-kind summary of b-bundle-sizes.json.
// Usage: node b-bundle-summary.mjs <b-bundle-sizes.json>
import fs from "node:fs";

const r = JSON.parse(fs.readFileSync(process.argv[2], "utf8"));
const kb = (n) => (n / 1024).toFixed(1);
console.log("kind | html raw/gz KiB | js files | js raw KiB | js gz KiB | js br KiB | css raw/gz KiB | hints | body text chars");
for (const [k, v] of Object.entries(r)) {
  console.log(
    [
      k,
      `${kb(v.html.raw)}/${kb(v.html.gzip)}`,
      v.totals.count,
      kb(v.totals.js.raw),
      kb(v.totals.js.gzip),
      kb(v.totals.js.br),
      `${kb(v.totals.css.raw)}/${kb(v.totals.css.gzip)}`,
      v.hints.length,
      v.bodyTextLength,
    ].join(" | ")
  );
}
const all = {};
for (const v of Object.values(r)) for (const s of v.scripts) all[s.src] = s;
console.log("\nchunk | raw KiB | gz KiB | br KiB");
for (const s of Object.values(all).sort((a, b) => b.raw - a.raw)) {
  console.log(`${s.src} | ${kb(s.raw)} | ${kb(s.gzip)} | ${kb(s.br)}`);
}
