// Strand B: the largest webpack modules inside a built chunk, with a short excerpt of
// each so its library can be recognised. The chunk is evaluated with a stub
// `self.webpackChunk_N_E`; module bodies are never called.
// Usage: node b-chunk-modules.mjs <chunk.js> [top N]
import fs from "node:fs";
import vm from "node:vm";

const file = process.argv[2];
const top = Number(process.argv[3] ?? 12);
const src = fs.readFileSync(file, "utf8");
const pushed = [];
const self = { webpackChunk_N_E: { push: (x) => pushed.push(x) } };
vm.runInNewContext(src, { self, window: self, globalThis: self });
const mods = {};
for (const entry of pushed) Object.assign(mods, entry[1]);
const rows = Object.entries(mods)
  .map(([id, fn]) => {
    const s = fn.toString();
    const hints = (s.match(/"[A-Za-z@][\w./@-]{5,40}"/g) ?? []).slice(0, 6).join(" ");
    return { id, size: s.length, hints, head: s.slice(0, 90).replace(/\s+/g, " ") };
  })
  .sort((a, b) => b.size - a.size);
const total = rows.reduce((a, r) => a + r.size, 0);
console.log(`${file}: ${rows.length} modules, ${(total / 1024).toFixed(1)} KiB of module source`);
for (const r of rows.slice(0, top)) {
  console.log(`  ${r.id} ${(r.size / 1024).toFixed(1)} KiB | ${r.hints} | ${r.head}`);
}
