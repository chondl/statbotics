// The fake site address's content encoding (tests/pages/fakeSite.mjs, option `compress`), as
// the real site answers (seen Thu 2026-12-24): scripts, HTML, CSS, JSON, SVG, text, icons and
// TrueType fonts compressed by the first of zstd, br and gzip the request accepts, at the
// levels whose sizes matched the real site's bytes for the same script; woff, woff2 and PNG
// sent as they are; a weak ETag on a compressed answer. The bodies are compressed before the
// first request, so no answer's time holds the compression. The contained page-load
// measurement serves both builds this way. Over plain HTTP on a free port, with no export and
// no browser.
import assert from "node:assert/strict";
import { mkdtempSync, rmSync, writeFileSync } from "node:fs";
import http from "node:http";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { after, before, test } from "node:test";
import { brotliDecompressSync, gunzipSync, zstdDecompressSync } from "node:zlib";

import { SITE_OPTIONS } from "../../docs/superpowers/research/2026-12-11-page-load-performance/harness/siteOptions.mjs";
import { startFakeSite } from "./pages/fakeSite.mjs";

let dir;
let site;
let plain;
const SCRIPT = "self.x=" + JSON.stringify("abcdefgh".repeat(4000)) + ";\n";
const FONT = Buffer.from("wOF2" + "\u0000".repeat(400));

before(async () => {
  dir = mkdtempSync(join(tmpdir(), "fake-site-encoding-"));
  writeFileSync(join(dir, "_headers"), "");
  writeFileSync(join(dir, "_redirects"), "");
  writeFileSync(join(dir, "index.html"), "<html>" + "<p>hi</p>".repeat(500) + "</html>");
  writeFileSync(join(dir, "404.html"), "<html>not found</html>");
  writeFileSync(join(dir, "a.js"), SCRIPT);
  writeFileSync(join(dir, "f.woff2"), FONT);
  site = await startFakeSite(dir, { ...SITE_OPTIONS, port: 0 });
  plain = await startFakeSite(dir, { port: 0 });
});

after(async () => {
  await site.close();
  await plain.close();
  rmSync(dir, { recursive: true, force: true });
});

// A raw GET (fetch would decode the body and hide the encoding).
function get(origin, path, headers = {}) {
  return new Promise((resolve, reject) => {
    http
      .get(origin + path, { headers }, (res) => {
        const chunks = [];
        res.on("data", (c) => chunks.push(c));
        res.on("end", () =>
          resolve({ status: res.statusCode, headers: res.headers, body: Buffer.concat(chunks) })
        );
      })
      .on("error", reject);
  });
}

const DECODE = { zstd: zstdDecompressSync, br: brotliDecompressSync, gzip: gunzipSync };

test("the contained measurement serves the site compressed", () => {
  assert.equal(SITE_OPTIONS.compress, true);
});

test("a script: the first of zstd, br and gzip accepted, the same bytes once decoded", async () => {
  for (const [accept, want] of [
    ["gzip, deflate, br, zstd", "zstd"],
    ["br, gzip", "br"],
    ["gzip", "gzip"],
  ]) {
    const r = await get(site.origin, "/a.js", { "accept-encoding": accept });
    assert.equal(r.status, 200);
    assert.equal(r.headers["content-encoding"], want, accept);
    assert.ok(r.body.length < SCRIPT.length / 10, `${want} body ${r.body.length} bytes`);
    assert.equal(DECODE[want](r.body).toString(), SCRIPT);
    assert.match(r.headers.etag, /^W\/"[0-9a-f]{32}"$/);
    const again = await get(site.origin, "/a.js", {
      "accept-encoding": accept,
      "if-none-match": r.headers.etag,
    });
    assert.equal(again.status, 304);
  }
  const none = await get(site.origin, "/a.js");
  assert.equal(none.headers["content-encoding"], undefined);
  assert.equal(none.body.toString(), SCRIPT);
});

test("HTML compressed, a woff2 font sent as it is", async () => {
  const page = await get(site.origin, "/", { "accept-encoding": "gzip, deflate, br, zstd" });
  assert.equal(page.headers["content-encoding"], "zstd");
  const font = await get(site.origin, "/f.woff2", { "accept-encoding": "gzip, deflate, br, zstd" });
  assert.equal(font.headers["content-encoding"], undefined);
  assert.deepEqual(font.body, FONT);
});

test("without the option the fake sends every file as it is", async () => {
  const r = await get(plain.origin, "/a.js", { "accept-encoding": "gzip, deflate, br, zstd" });
  assert.equal(r.headers["content-encoding"], undefined);
  assert.equal(r.body.toString(), SCRIPT);
  assert.match(r.headers.etag, /^"[0-9a-f]{32}"$/);
});
