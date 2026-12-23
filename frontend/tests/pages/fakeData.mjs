// A fake of the data address: Cloudflare's edge in front of the R2 bucket, as a page sees
// it. It serves the objects of one fixture state (makeFixtures.mjs) and logs every request
// it receives.
//
// Each behaviour is marked by where our picture of it comes from:
//   seen        read from the real data address (HEAD and GET, Fri 2026-12-11);
//   documented  Cloudflare's or R2's documentation;
//   believed    neither; the first suspect if the real address disagrees.
import { createHash } from "node:crypto";
import { createServer } from "node:http";

export const DATA_PORT = 6247;
export const DATA_ORIGIN = `http://127.0.0.1:${DATA_PORT}`;

// Cache-Control the browser receives, by kind of object.
const CACHE = {
  // seen: the zone's Browser Cache TTL rewrites a shorter max-age to 4 hours, on the
  // index and the home files; believed for live copies, written max-age=60 like them.
  index: "public, max-age=14400",
  fixed: "public, max-age=14400",
  live: "public, max-age=14400",
  // seen: versioned and hist objects are immutable.
  versioned: "public, max-age=31536000, immutable",
  hist: "public, max-age=31536000, immutable",
  // seen for icons/{year}/{start}; believed for sheet indexes, written the same.
  icons: "public, max-age=86400",
  sheetIndex: "public, max-age=86400",
  // believed: served as written (interface 3.1).
  sheet: "public, max-age=31536000, immutable",
};

const etagOf = (body) => `"${createHash("md5").update(body).digest("hex")}"`;

// `options.waitMs`: R2 key (as logged, e.g. "live/season_figures/2027.bin") -> ms that every
// answer for that key waits before it is sent, from the start; `waitMs(key, ms)` sets one
// later. A wait models an edge miss (the R2 read behind it) for the page-load measurement and
// the open case; unlike `hold`, it ends by itself. `reset()` clears the waits set by
// `waitMs`, not those given at the start.
export function startFakeData(states, options = {}) {
  let state = null;
  // The index object a client's own old copy answers with (clientCopyOfIndex), or null.
  let clientIndex = null;
  const log = [];
  let inFlight = 0;
  let lastAt = 0;
  // The order of events at the fake: each request gets `seq` when it is received and
  // `answeredSeq` when its answer is sent, from one counter, so a test can tell which
  // request started before which answer. Keys held by a test are answered when released.
  let seq = 0;
  const holds = new Map();
  const startWaits = new Map(Object.entries(options.waitMs ?? {}));
  const waits = new Map(startWaits);
  const failing = new Set();
  const waiters = [];

  const server = createServer(async (req, res) => {
    inFlight += 1;
    lastAt = Date.now();
    res.on("close", () => {
      inFlight -= 1;
      lastAt = Date.now();
    });
    const url = new URL(req.url, DATA_ORIGIN);
    const path = decodeURIComponent(url.pathname).replace(/^\//, "");
    // seen (Tue 12-15): the data address ignores a query string and answers the key's object;
    // Cloudflare's cache keys on it (a new query string is a miss there).
    const search = url.search;
    // seen: CORS for any origin, with the ETag exposed.
    res.setHeader("Access-Control-Allow-Origin", "*");
    res.setHeader("Access-Control-Expose-Headers", "ETag");
    if (req.method === "OPTIONS") {
      // believed: a preflight is answered for GET and HEAD (pages send none).
      res.setHeader("Access-Control-Allow-Methods", "GET, HEAD");
      res.writeHead(204).end();
      return;
    }
    const entry = {
      path,
      search,
      method: req.method,
      status: 0,
      conditional: !!req.headers["if-none-match"],
      seq: ++seq,
      answeredSeq: 0,
    };
    log.push(entry);
    res.on("finish", () => (entry.answeredSeq = ++seq));
    for (const w of waiters.filter((w) => w.match(path))) {
      waiters.splice(waiters.indexOf(w), 1);
      w.resolve(entry);
    }
    if (holds.has(path)) await holds.get(path).promise;
    if (waits.has(path)) await new Promise((r) => setTimeout(r, waits.get(path)));
    if (failing.delete(path)) {
      // believed: an edge or bucket error, answered once and not kept by the browser.
      entry.status = 503;
      res.writeHead(503, { "Content-Type": "text/plain", "Cache-Control": "no-store" });
      res.end("Service Unavailable");
      return;
    }
    if (req.method !== "GET" && req.method !== "HEAD") {
      entry.status = 405;
      res.writeHead(405).end();
      return;
    }
    // A client that answers the index from its own old copy whatever "no-cache" says (a
    // crawler's renderer, seen in Sentry Tue 12-15): its copy answers the index's plain
    // address; an address with a query string is one it cannot hold.
    const obj =
      path === "manifest.bin" && !search && clientIndex ? clientIndex : state?.objects.get(path);
    if (!obj) {
      // seen: a missing key answers 404 text/html, max-age=14400, no ETag.
      entry.status = 404;
      res.writeHead(404, { "Content-Type": "text/html", "Cache-Control": "max-age=14400" });
      res.end(req.method === "HEAD" ? undefined : "<html><body>Not Found</body></html>");
      return;
    }
    const etag = etagOf(obj.body);
    const headers = {
      "Content-Type": obj.kind === "sheet" ? "image/webp" : "application/octet-stream",
      "Cache-Control": CACHE[obj.kind],
      ETag: etag,
    };
    // seen (calibration of the R2 fake): a matching If-None-Match answers 304.
    if (req.headers["if-none-match"] === etag) {
      entry.status = 304;
      res.writeHead(304, headers).end();
      return;
    }
    entry.status = 200;
    res.writeHead(200, { ...headers, "Content-Length": obj.body.length });
    res.end(req.method === "HEAD" ? undefined : obj.body);
  });

  return new Promise((resolve, reject) => {
    server.once("error", reject);
    server.listen(DATA_PORT, "127.0.0.1", () =>
      resolve({
        origin: DATA_ORIGIN,
        log,
        use(name) {
          if (!states[name]) throw new Error(`no fixture state ${name}`);
          state = states[name];
        },
        // Requests received since `mark` (an index into the log).
        since: (mark) => log.slice(mark),
        mark: () => log.length,
        quiet: (ms) => inFlight === 0 && Date.now() - lastAt >= ms,
        // Holds the answers to an R2 key until the returned function is called.
        hold(key) {
          let release;
          const promise = new Promise((r) => (release = r));
          holds.set(key, { promise, release });
          return () => {
            holds.delete(key);
            release();
          };
        },
        // Every later answer for an R2 key waits `ms` before it is sent (0 or less: no wait).
        waitMs(key, ms) {
          if (ms > 0) waits.set(key, ms);
          else waits.delete(key);
        },
        // Answers the next request for an R2 key with 503.
        fail(key) {
          failing.add(key);
        },
        // From now on the index's plain address answers with the index of fixture state
        // `name`, as a client's own old copy would; an address with a query string still
        // reaches the current state's index.
        clientCopyOfIndex(name) {
          if (!states[name]) throw new Error(`no fixture state ${name}`);
          clientIndex = states[name].objects.get("manifest.bin");
        },
        // Releases every held key and drops every failure not yet used: what one test set
        // up never reaches the next (the suite calls it when a test's page closes).
        reset() {
          clientIndex = null;
          failing.clear();
          waits.clear();
          for (const [k, ms] of startWaits) waits.set(k, ms);
          for (const { release } of holds.values()) release();
          holds.clear();
        },
        // The log entry of the next request whose key matches, once it is received; it
        // rejects after `limitMs` (a failure bound: a passing test never waits it out).
        received(match, limitMs) {
          return new Promise((resolve, reject) => {
            const timer = setTimeout(() => {
              if (waiters.includes(w)) {
                waiters.splice(waiters.indexOf(w), 1);
                reject(new Error(`no request matching ${match} within ${limitMs} ms`));
              }
            }, limitMs);
            const w = {
              match,
              resolve: (entry) => {
                clearTimeout(timer);
                resolve(entry);
              },
            };
            waiters.push(w);
          });
        },
        // Idle keep-alive connections (Node's own fetch keeps them) would hold close open.
        close: () =>
          new Promise((r) => {
            server.close(r);
            server.closeIdleConnections();
          }),
      })
    );
  });
}
