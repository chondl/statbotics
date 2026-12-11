// Lists the scripts and styles a built page's HTML names, with raw and gzip sizes, and
// the totals. Used to check that a local build matches the live one in what it loads.
//   node scripts-of-page.js <outDir> <page.html> [<outDir2>]
const fs = require("fs");
const path = require("path");
const zlib = require("zlib");

function list(outDir, page) {
  const html = fs.readFileSync(path.join(outDir, page), "utf8");
  const refs = [...html.matchAll(/(?:src|href)="(\/_next\/static\/[^"]+\.(?:js|css))"/g)].map((m) => m[1]);
  const uniq = [...new Set(refs)];
  let raw = 0;
  let gz = 0;
  const rows = uniq.map((r) => {
    const b = fs.readFileSync(path.join(outDir, r));
    const g = zlib.gzipSync(b, { level: 9 }).length;
    raw += b.length;
    gz += g;
    return { file: r.replace(/^\/_next\/static\//, ""), raw: b.length, gz: g };
  });
  return { rows, raw, gz, n: uniq.length };
}

const [outDir, page, outDir2] = process.argv.slice(2);
for (const d of [outDir, outDir2].filter(Boolean)) {
  const r = list(d, page);
  console.log(`${d} ${page}: ${r.n} files, ${(r.raw / 1024).toFixed(1)} KiB raw, ${(r.gz / 1024).toFixed(1)} KiB gz`);
  for (const x of r.rows) console.log(`  ${x.file} ${(x.raw / 1024).toFixed(1)} / ${(x.gz / 1024).toFixed(1)}`);
}
