// Strand B: per page kind, the scripts and styles its exported HTML references, with
// raw, gzip (level 6) and brotli (quality 11) sizes, and the totals.
// Usage: node b-bundle-sizes.mjs /repos/popcornpenguins/statbotics/frontend/out > out.json
import fs from "node:fs";
import path from "node:path";
import zlib from "node:zlib";

const out = process.argv[2];
if (!out) {
  console.error("usage: node b-bundle-sizes.mjs <frontend/out>");
  process.exit(2);
}

const pages = {
  home: "index.html",
  teams: "teams.html",
  team: "_shell/team.html",
  "team-year": "_shell/team-year.html",
  events: "events.html",
  event: "_shell/event.html",
  matches: "matches.html",
  match: "_shell/match.html",
  compare: "compare.html",
  blog: "blog.html",
  "blog/epa": "blog/epa.html",
  "blog/intro": "blog/intro.html",
  "blog/models": "blog/models.html",
  "blog/sos": "blog/sos.html",
  "blog/v2": "blog/v2.html",
  "docs/api": "docs/api.html",
  "docs/python": "docs/python.html",
  "docs/rest": "docs/rest.html",
  "not-found": "404.html",
};

const sizeCache = {};
function sizes(rel) {
  if (sizeCache[rel]) return sizeCache[rel];
  const buf = fs.readFileSync(path.join(out, decodeURIComponent(rel)));
  const s = {
    raw: buf.length,
    gzip: zlib.gzipSync(buf, { level: 6 }).length,
    br: zlib.brotliCompressSync(buf, {
      params: { [zlib.constants.BROTLI_PARAM_QUALITY]: 11 },
    }).length,
  };
  sizeCache[rel] = s;
  return s;
}

const result = {};
for (const [kind, file] of Object.entries(pages)) {
  const html = fs.readFileSync(path.join(out, file), "utf8");
  const scripts = [...html.matchAll(/<script([^>]*)src="([^"]+)"([^>]*)><\/script>/g)].map((m) => ({
    src: m[2],
    attrs: (m[1] + m[3]).trim(),
  }));
  const styles = [...html.matchAll(/<link rel="stylesheet" href="([^"]+)"/g)].map((m) => m[1]);
  const hints = [...html.matchAll(/<link rel="(preload|preconnect|dns-prefetch|prefetch|modulepreload)"[^>]*>/g)].map(
    (m) => m[0]
  );
  const local = (u) => u.startsWith("/_next/") && !/nomodule/.test(u);
  const js = scripts.filter((s) => s.src.startsWith("/_next/") && !/nomodule/.test(s.attrs));
  const jsRows = js.map((s) => ({ src: s.src, ...sizes(s.src.slice(1)) }));
  const cssRows = styles.filter(local).map((s) => ({ src: s, ...sizes(s.slice(1)) }));
  const sum = (rows, k) => rows.reduce((a, r) => a + r[k], 0);
  const htmlSize = sizes(file);
  // Visible text in the body before scripts run (tags stripped, style blocks removed).
  const body = html.split("<body>")[1] ?? "";
  const text = body
    .replace(/<script[\s\S]*?<\/script>/g, "")
    .replace(/<style[\s\S]*?<\/style>/g, "")
    .replace(/<[^>]+>/g, " ")
    .replace(/\s+/g, " ")
    .trim();
  result[kind] = {
    file,
    html: htmlSize,
    scripts: jsRows,
    styles: cssRows,
    hints,
    nomodule: scripts.filter((s) => /nomodule/.test(s.attrs)).map((s) => s.src),
    totals: {
      js: { raw: sum(jsRows, "raw"), gzip: sum(jsRows, "gzip"), br: sum(jsRows, "br") },
      css: { raw: sum(cssRows, "raw"), gzip: sum(cssRows, "gzip"), br: sum(cssRows, "br") },
      count: jsRows.length,
    },
    bodyText: text.slice(0, 600),
    bodyTextLength: text.length,
  };
}
console.log(JSON.stringify(result, null, 1));
