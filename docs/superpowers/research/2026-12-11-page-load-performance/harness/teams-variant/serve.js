// A plain static file server for one variant's export, standing in for the site address.
//   node serve.js <outDir> <port>
// Binds 0.0.0.0. Behaves as the site's assets-only Worker does for what the Teams page
// needs: the four 200 rewrites of public/_redirects, clean URLs (/teams -> teams.html),
// the HTML sent "public, max-age=0, must-revalidate" with no validator (as live), files
// under /_next/static/ sent "public, max-age=31536000, immutable", everything else
// "public, max-age=0, must-revalidate" with an ETag answered by 304. Nothing is
// compressed (loopback; the difference is the site address's network time, which the
// variants are compared without). /local-data/ holds files made for variant V3, sent
// immutable with CORS open, as the data address sends its versioned files.
const http = require("http");
const fs = require("fs");
const path = require("path");
const crypto = require("crypto");

const [outDir, portArg] = process.argv.slice(2);
const port = Number(portArg);
if (!outDir || !(port >= 6230 && port <= 6249)) {
  console.error("usage: node serve.js <outDir> <port 6230..6249>");
  process.exit(2);
}

const REWRITES = [];
for (const line of fs.readFileSync(path.join(outDir, "_redirects"), "utf8").split("\n")) {
  const p = line.trim().split(/\s+/);
  if (p.length === 3 && p[2] === "200") {
    const re = new RegExp("^" + p[0].replace(/:[a-z_]+/g, "[^/]+") + "/?$");
    REWRITES.push([re, p[1]]);
  }
}

const TYPES = {
  ".html": "text/html",
  ".js": "application/javascript",
  ".css": "text/css",
  ".json": "application/json",
  ".svg": "image/svg+xml",
  ".png": "image/png",
  ".ico": "image/x-icon",
  ".woff2": "font/woff2",
  ".woff": "font/woff",
  ".txt": "text/plain",
  ".bin": "application/octet-stream",
  ".webp": "image/webp",
};

function resolveFile(p) {
  for (const [re, target] of REWRITES) if (re.test(p)) p = target;
  const cands = [p, p + ".html", path.join(p, "index.html")];
  for (const c of cands) {
    const f = path.join(outDir, c);
    if (!f.startsWith(path.resolve(outDir))) return null;
    try {
      if (fs.statSync(f).isFile()) return f;
    } catch (e) {}
  }
  return null;
}

http
  .createServer((req, res) => {
    if (req.method !== "GET" && req.method !== "HEAD") {
      res.writeHead(405);
      return res.end();
    }
    const p = decodeURIComponent(new URL(req.url, "http://x").pathname);
    let f = resolveFile(p);
    let status = 200;
    if (!f) {
      f = path.join(outDir, "404.html");
      status = 404;
    }
    const body = fs.readFileSync(f);
    const ext = path.extname(f);
    const headers = { "content-type": TYPES[ext] || "application/octet-stream" };
    if (p.startsWith("/_next/static/")) {
      headers["cache-control"] = "public, max-age=31536000, immutable";
    } else if (p.startsWith("/local-data/")) {
      headers["cache-control"] = "public, max-age=31536000, immutable";
      headers["access-control-allow-origin"] = "*";
    } else if (ext === ".html") {
      headers["cache-control"] = "public, max-age=0, must-revalidate";
    } else {
      headers["cache-control"] = "public, max-age=0, must-revalidate";
      const etag = '"' + crypto.createHash("md5").update(body).digest("hex") + '"';
      headers.etag = etag;
      if (req.headers["if-none-match"] === etag) {
        res.writeHead(304, headers);
        return res.end();
      }
    }
    headers["content-length"] = body.length;
    res.writeHead(status, headers);
    res.end(req.method === "HEAD" ? undefined : body);
  })
  .listen(port, "0.0.0.0", () => console.log(`serving ${outDir} on 0.0.0.0:${port}`));
