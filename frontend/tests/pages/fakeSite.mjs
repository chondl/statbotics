// A fake of the site address: Cloudflare's assets-only Worker serving the static export
// in frontend/out. It logs every request it receives.
//
// Each behaviour is marked by where our picture of it comes from:
//   seen        read from the real site address (HEAD and GET, Fri 2026-12-11);
//   documented  Cloudflare's documentation (the `_headers` model in ../cloudflareHeaders.mjs);
//   believed    neither; the first suspect if the real address disagrees.
import { createHash } from "node:crypto";
import { existsSync, readFileSync, readdirSync, statSync } from "node:fs";
import { createServer } from "node:http";
import { extname, join, normalize } from "node:path";
import { brotliCompressSync, constants, gzipSync, zstdCompressSync } from "node:zlib";

import { headersFor } from "../cloudflareHeaders.mjs";

export const SITE_PORT = 6248;
export const SITE_ORIGIN = `http://127.0.0.1:${SITE_PORT}`;
// The commit the test export is built with (RELEASE_COMMIT).
export const SITE_RELEASE = "5ca1ab1e0123456789abcdef0123456789abcdef";

const TYPES = {
  ".html": "text/html",
  ".js": "application/javascript",
  ".css": "text/css",
  ".json": "application/json",
  ".png": "image/png",
  ".svg": "image/svg+xml",
  ".ico": "image/x-icon",
  ".woff2": "font/woff2",
  ".txt": "text/plain",
  ".webp": "image/webp",
};

// Content encoding, with the option `compress` (seen Thu 2026-12-24, GET with each
// Accept-Encoding): the site answers a script, page, stylesheet, JSON, SVG, text, icon or
// TrueType font with the first of zstd, br and gzip the request accepts (Chromium asks for
// all three, on 127.0.0.1 too), with a weak ETag; woff, woff2 and PNG go as they are. The
// levels are those whose sizes matched the real site's bytes of the same script
// (framework-*.js, 141,070 bytes: zstd 47,066 seen against 47,176 at level 3, br 46,003
// against 45,920 at quality 4, gzip 45,413 against 45,490 at level 6). Bodies are compressed
// once, before the first request (the real site answers from its cache), and kept for the
// process, so a fake restarted on the same export compresses nothing again.
const COMPRESSED = new Set([".html", ".js", ".css", ".json", ".svg", ".txt", ".ico", ".ttf"]);
const ENCODERS = [
  ["zstd", (b) => zstdCompressSync(b, { params: { [constants.ZSTD_c_compressionLevel]: 3 } })],
  ["br", (b) => brotliCompressSync(b, { params: { [constants.BROTLI_PARAM_QUALITY]: 4 } })],
  ["gzip", (b) => gzipSync(b, { level: 6 })],
];
const encodedBodies = new Map();

function encodedOf(file) {
  const st = statSync(file);
  const key = `${file}\0${st.size}\0${st.mtimeMs}`;
  let e = encodedBodies.get(key);
  if (!e) {
    const body = readFileSync(file);
    e = Object.fromEntries(ENCODERS.map(([name, enc]) => [name, enc(body)]));
    encodedBodies.set(key, e);
  }
  return e;
}

function precompress(dir) {
  for (const f of readdirSync(dir, { withFileTypes: true })) {
    const p = join(dir, f.name);
    if (f.isDirectory()) precompress(p);
    else if (COMPRESSED.has(extname(f.name))) encodedOf(p);
  }
}

// The encoding an Accept-Encoding header gets: the first of ENCODERS it names, else none.
function chooseEncoding(accept) {
  const offered = new Set(
    String(accept || "")
      .split(",")
      .map((s) => s.trim().split(";")[0].toLowerCase())
  );
  return ENCODERS.map(([name]) => name).find((name) => offered.has(name)) ?? null;
}

// `_redirects` rules: "from to status", `:name` placeholders.
function parseRedirects(text) {
  return text
    .split("\n")
    .map((l) => l.trim())
    .filter((l) => l && !l.startsWith("#"))
    .map((l) => {
      const [from, to, status] = l.split(/\s+/);
      const names = [];
      const re = new RegExp(
        "^" +
          from.replace(/:(\w+)/g, (_, n) => {
            names.push(n);
            return "([^/]+)";
          }) +
          "$"
      );
      return { re, names, to, status: Number(status || 302) };
    });
}

// `compress`: content encoding as the real site's (above); off, every file goes as it is.
// `port`: SITE_PORT unless given (0 takes a free one; the answer's `origin` names it).
export function startFakeSite(outDir, { compress = false, port = SITE_PORT } = {}) {
  if (compress) precompress(outDir);
  const headersText = readFileSync(join(outDir, "_headers"), "utf8");
  const redirects = parseRedirects(readFileSync(join(outDir, "_redirects"), "utf8"));
  const log = [];

  const isFile = (rel) => {
    const p = normalize(join(outDir, rel));
    return p.startsWith(outDir) && existsSync(p) && statSync(p).isFile() ? p : null;
  };

  // The asset a path names, with html_handling "auto-trailing-slash" (seen: `/teams`
  // serves teams.html; `/teams.html` and `/teams/` answer 307 to `/teams`).
  function asset(path) {
    if (path === "/") return { file: isFile("index.html") };
    if (path.endsWith(".html") && isFile(path)) return { redirect: path.slice(0, -5) };
    if (path.endsWith("/") && isFile(path.slice(0, -1) + ".html"))
      return { redirect: path.slice(0, -1) };
    return { file: isFile(path) || isFile(path + ".html") || isFile(join(path, "index.html")) };
  }

  const server = createServer((req, res) => {
    const url = new URL(req.url, SITE_ORIGIN);
    const path = decodeURIComponent(url.pathname);
    const entry = {
      path,
      search: url.search,
      method: req.method,
      status: 0,
      type: req.headers["sec-fetch-dest"],
    };
    log.push(entry);
    const send = (status, headers, body) => {
      entry.status = status;
      res.writeHead(status, headers);
      res.end(req.method === "HEAD" ? undefined : body);
    };

    if (path === "/cdn-cgi/trace") {
      // seen: answered by Cloudflare on the site's address, text/plain key=value lines.
      send(200, { "Content-Type": "text/plain" }, "h=127.0.0.1\nloc=XX\ncolo=XXX\n");
      return;
    }

    let target = path;
    for (const r of redirects) {
      const m = r.re.exec(path);
      if (!m) continue;
      const to = r.names.reduce((t, n, i) => t.replace(`:${n}`, m[i + 1]), r.to);
      if (r.status === 200) {
        // seen: a 200 rule serves the target's asset at the asked address.
        target = to;
        break;
      }
      send(r.status, { Location: to }, "");
      return;
    }

    const found = asset(target);
    if (found.redirect) {
      send(307, { Location: found.redirect + url.search }, "");
      return;
    }
    // seen: an address with no asset answers 404 with the export's 404 page.
    const file = found.file || join(outDir, "404.html");
    const status = found.file ? 200 : 404;
    const body = readFileSync(file);
    const type = TYPES[extname(file)] || "application/octet-stream";
    // documented: `_headers` through the model; seen: the default when no rule sets it.
    const headers = { "Content-Type": type, ...headersFor(headersText, path) };
    const encoding =
      compress && COMPRESSED.has(extname(file))
        ? chooseEncoding(req.headers["accept-encoding"])
        : null;
    if (encoding) headers["Content-Encoding"] = encoding;
    if (type !== "text/html") {
      // seen: ETag on assets other than HTML; none on HTML; weak on a compressed answer.
      const etag = `${encoding ? "W/" : ""}"${createHash("md5").update(body).digest("hex")}"`;
      headers.ETag = etag;
      if (status === 200 && req.headers["if-none-match"] === etag) {
        send(304, headers, "");
        return;
      }
    }
    send(status, headers, encoding ? encodedOf(file)[encoding] : body);
  });

  return new Promise((resolve, reject) => {
    server.once("error", reject);
    server.listen(port, "127.0.0.1", () =>
      resolve({
        origin: `http://127.0.0.1:${server.address().port}`,
        log,
        mark: () => log.length,
        since: (mark) => log.slice(mark),
        close: () => new Promise((r) => server.close(r)),
      })
    );
  });
}
