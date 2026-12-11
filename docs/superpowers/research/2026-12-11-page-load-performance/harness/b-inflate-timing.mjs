// Strand B: time pako.inflate(..., {to: "string"}) + JSON.parse the way the site's reader
// does (frontend/src/api/storage.tsx:30, reader.ts:155), on real prepared files, in Node's
// V8 on this machine (no CPU slowdown). Also times a structured clone of the parsed
// object, the work IndexedDB's put() does on the main thread (storage.tsx:63-64).
// GET only. Usage: node b-inflate-timing.mjs <bucket key without .bin> [...]
import { createRequire } from "node:module";

const require = createRequire("/repos/popcornpenguins/statbotics/frontend/package.json");
const pako = require("pako");
const BUCKET = "https://data-statbotics.popcornpenguins.com";
const RUNS = 5;

for (const key of process.argv.slice(2)) {
  const res = await fetch(`${BUCKET}/${key}.bin`);
  const buf = new Uint8Array(await res.arrayBuffer());
  const inflate = [];
  const parse = [];
  const clone = [];
  let obj = null;
  for (let i = 0; i < RUNS; i++) {
    const t0 = performance.now();
    const text = pako.inflate(buf, { to: "string" });
    const t1 = performance.now();
    obj = JSON.parse(text);
    const t2 = performance.now();
    structuredClone(obj);
    const t3 = performance.now();
    inflate.push(t1 - t0);
    parse.push(t2 - t1);
    clone.push(t3 - t2);
  }
  const med = (a) => [...a].sort((x, y) => x - y)[Math.floor(a.length / 2)].toFixed(1);
  console.log(
    `${key}: ${buf.length} B compressed; median of ${RUNS}: pako inflate ${med(inflate)} ms, JSON.parse ${med(parse)} ms, structuredClone ${med(clone)} ms`
  );
}
