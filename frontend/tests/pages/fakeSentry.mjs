// A fake of Sentry's address for the pages project, as the page collector
// (src/api/errorReports.ts) reaches it: the envelope endpoint the DSN names. It records each
// event a page sends.
//
// SEEN: nothing yet; no page report has been sent to the real address (the calibration after
//   `make sentry-setup` reads the pages project's keys, not its ingest answers).
// BELIEVED (Sentry's documentation and its library's fetch transport, read Tue 2026-12-15):
//   - a report is POST /api/{project}/envelope/?sentry_key=…&sentry_version=7, a text body of
//     newline-separated JSON: the envelope header, then one item header and payload per item;
//   - the answer is 200 with a JSON body naming the event, and allows any origin (CORS), so a
//     page on another address can send without credentials;
//   - an OPTIONS preflight is answered 200 for POST;
//   - a log line arrives at the same endpoint as an item of type `log` whose payload is
//     `{items: [{timestamp, level, body, attributes: {name: {value, type}}}]}` (the
//     library 11's own envelope, read from its code Wed 2026-12-16).
import { createServer } from "node:http";

// 6245, beside the data (6247) and site (6248) fakes: 6246 is taken by another program in
// the development container.
export const SENTRY_PORT = 6245;
export const SENTRY_ORIGIN = `http://127.0.0.1:${SENTRY_PORT}`;
export const SENTRY_PROJECT = "7";
export const SENTRY_DSN = `http://publickey@127.0.0.1:${SENTRY_PORT}/${SENTRY_PROJECT}`;

function parseEnvelope(text) {
  const lines = text.split("\n").filter(Boolean);
  const items = [];
  for (let i = 1; i + 1 < lines.length; i += 2) {
    items.push({ type: JSON.parse(lines[i]).type, payload: JSON.parse(lines[i + 1]) });
  }
  return items;
}

export function startFakeSentry() {
  // Each event: its payload, the request's path and whether a cookie came with it.
  const events = [];
  const waiters = [];

  const server = createServer((req, res) => {
    res.setHeader("Access-Control-Allow-Origin", "*");
    if (req.method === "OPTIONS") {
      res.setHeader("Access-Control-Allow-Methods", "POST");
      res.setHeader("Access-Control-Allow-Headers", "*");
      res.writeHead(200).end();
      return;
    }
    const url = new URL(req.url, SENTRY_ORIGIN);
    const chunks = [];
    req.on("data", (c) => chunks.push(c));
    req.on("end", () => {
      if (req.method !== "POST" || url.pathname !== `/api/${SENTRY_PROJECT}/envelope/`) {
        res.writeHead(404).end();
        return;
      }
      // A log line (the collector's notes, `store-silent` and `stale-index-recovered`) is
      // kept in the same list as an event-shaped entry: `type` "log", its `level` (warn),
      // its body as `message` and its attributes, as plain values, as `tags`.
      const entries = parseEnvelope(Buffer.concat(chunks).toString("utf8")).flatMap((item) =>
        item.type === "event"
          ? [item.payload]
          : item.type === "log"
            ? item.payload.items.map((l) => ({
                type: "log",
                level: l.level,
                message: l.body,
                tags: Object.fromEntries(
                  Object.entries(l.attributes)
                    .filter(([k]) => !k.startsWith("sentry."))
                    .map(([k, v]) => [k, v.value])
                ),
              }))
            : []
      );
      for (const payload of entries) {
        const entry = { event: payload, cookie: req.headers.cookie ?? null };
        events.push(entry);
        for (const w of waiters.filter((w) => w.match(entry.event))) {
          waiters.splice(waiters.indexOf(w), 1);
          w.resolve(entry);
        }
      }
      res.writeHead(200, { "Content-Type": "application/json" });
      res.end(JSON.stringify({ id: "0".repeat(32) }));
    });
  });

  return new Promise((resolve, reject) => {
    server.once("error", reject);
    server.listen(SENTRY_PORT, "127.0.0.1", () =>
      resolve({
        origin: SENTRY_ORIGIN,
        events,
        mark: () => events.length,
        since: (mark) => events.slice(mark),
        // The next event `match` accepts, once it arrives; it rejects after `limitMs` (a
        // failure bound: a passing test never waits it out). `from`: a mark, so that an
        // event an earlier test caused (the same report from another page) is not taken.
        received(match, limitMs, from = 0) {
          const already = events.slice(from).find((e) => match(e.event));
          if (already) return Promise.resolve(already);
          return new Promise((resolve, reject) => {
            const w = {
              match,
              resolve: (e) => {
                clearTimeout(timer);
                resolve(e);
              },
            };
            const timer = setTimeout(() => {
              waiters.splice(waiters.indexOf(w), 1);
              reject(new Error(`no report matching within ${limitMs} ms`));
            }, limitMs);
            waiters.push(w);
          });
        },
        close: () => new Promise((r) => server.close(r)),
      })
    );
  });
}
