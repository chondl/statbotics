// The page collector (requirements F13.6; interfaces 5.4): Sentry's own library with a fake
// transport that keeps each envelope, a fake storage and a clock the test moves.
import assert from "node:assert/strict";
import { test } from "node:test";
import vm from "node:vm";

import * as Sentry from "@sentry/browser";

import { KEEPER_MAX_BYTES, keeperScript, makeErrorReports } from "../src/api/errorReports.ts";

const DSN = "http://publickey@127.0.0.1:6246/7";
const RELEASE = "0123456789abcdef0123456789abcdef01234567";
const DAY = 24 * 60 * 60 * 1000;
const T = Date.UTC(2026, 11, 16, 3, 0);

function memoryStorage() {
  const data = {};
  return {
    data,
    getItem: (k) => (k in data ? data[k] : null),
    setItem: (k, v) => (data[k] = String(v)),
  };
}

// localStorage in private browsing: every use throws.
const blocked = {
  getItem() {
    throw new Error("SecurityError: storage is blocked");
  },
  setItem() {
    throw new Error("SecurityError: storage is blocked");
  },
};

function parseEnvelope(body) {
  const text = typeof body === "string" ? body : new TextDecoder().decode(body);
  const lines = text.split("\n").filter(Boolean);
  const items = [];
  for (let i = 1; i + 1 < lines.length; i += 2) {
    items.push({ type: JSON.parse(lines[i]).type, payload: JSON.parse(lines[i + 1]) });
  }
  return items;
}

// One page load: a collector with its own global object (window), sharing `storage` and
// `clock` with other page loads of the same browser.
function pageLoad({ storage = memoryStorage(), clock = { t: T }, share = 1, draws = [0.5], dsn = DSN } = {}) {
  const envelopes = [];
  const global = {};
  const counts = { loads: 0, draws: 0 };
  const transport = (options) =>
    Sentry.createTransport(options, async (req) => {
      envelopes.push(...parseEnvelope(req.body));
      return { statusCode: 200 };
    });
  const reports = makeErrorReports({
    settings: async () => ({ dsn, release: RELEASE, share }),
    loadSentry: async () => {
      counts.loads += 1;
      return Sentry;
    },
    storage: () => storage,
    now: () => clock.t,
    random: () => draws[Math.min(counts.draws++, draws.length - 1)],
    global,
    transport,
  });
  async function events() {
    // Sends what is queued and ends this page load's client (the next page load starts its own).
    await Sentry.close(2000);
    return envelopes.filter((e) => e.type === "event").map((e) => e.payload);
  }
  return { reports, global, storage, clock, counts, events };
}

test("an uncaught error and a status line each make one report, with the path and status", async () => {
  const p = pageLoad();
  // What the keeper kept before the page's content was drawn.
  p.global.__statbotics_errors = [new TypeError("boom before drawn")];
  p.reports.reportStatusLine("team/254", 404);
  await p.reports.start();
  // After the start, an uncaught error and a status line are sent as they come.
  p.global.__statbotics_errors.push(new RangeError("boom after drawn"));
  p.reports.reportStatusLine("event/2027aaa", null);
  const events = await p.events();
  assert.equal(events.length, 4);
  const errors = events.filter((e) => !e.message).map((e) => e.exception.values[0].value);
  assert.deepEqual(errors.sort(), ["boom after drawn", "boom before drawn"]);
  const lines = events.filter((e) => e.message);
  assert.deepEqual(
    lines.map((e) => [e.message, e.level, e.tags, e.fingerprint]),
    [
      ["status line: team/254", "error", { path: "team/254", status: "404" }, ["status-line", "team/254", "404"]],
      [
        "status line: event/2027aaa",
        "error",
        { path: "event/2027aaa", status: "network" },
        ["status-line", "event/2027aaa", "network"],
      ],
    ]
  );
  for (const e of events) assert.equal(e.release, RELEASE);
});

test("a second identical error the same day sends nothing; a sixth report in one page load sends nothing", async () => {
  const storage = memoryStorage();
  const clock = { t: T };
  const first = pageLoad({ storage, clock });
  await first.reports.start();
  first.reports.reportStatusLine("team/254", 404);
  first.reports.reportStatusLine("team/254", 404);
  first.global.__statbotics_errors.push(new Error("same"));
  first.global.__statbotics_errors.push(new Error("same"));
  assert.equal((await first.events()).length, 2);

  // The next page load, the same day: both already sent.
  clock.t = T + 60_000;
  const again = pageLoad({ storage, clock });
  await again.reports.start();
  again.reports.reportStatusLine("team/254", 404);
  again.global.__statbotics_errors.push(new Error("same"));
  assert.equal((await again.events()).length, 0);

  // The next UTC day they are sent again.
  clock.t = T + DAY;
  const nextDay = pageLoad({ storage, clock });
  await nextDay.reports.start();
  nextDay.reports.reportStatusLine("team/254", 404);
  assert.equal((await nextDay.events()).length, 1);

  // Six distinct reports in one page load: five are sent.
  const busy = pageLoad();
  await busy.reports.start();
  for (const n of [1, 2, 3, 4, 5, 6]) busy.reports.reportStatusLine(`team/${n}`, 404);
  assert.deepEqual(
    (await busy.events()).map((e) => e.tags.path),
    ["team/1", "team/2", "team/3", "team/4", "team/5"]
  );
});

test("a browser outside the share sends nothing", async () => {
  const storage = memoryStorage();
  const outside = pageLoad({ storage, share: 0.3, draws: [0.5] });
  outside.global.__statbotics_errors = [new Error("kept")];
  outside.reports.reportStatusLine("team/254", 404);
  await outside.reports.start();
  outside.reports.reportStatusLine("team/255", 404);
  outside.global.__statbotics_errors.push(new Error("later"));
  assert.equal((await outside.events()).length, 0);
  assert.equal(outside.counts.loads, 0, "Sentry's library is not even loaded");

  // The draw is kept: the same browser's next page load stays outside, whatever it would draw.
  const next = pageLoad({ storage, share: 0.3, draws: [0.1] });
  await next.reports.start();
  next.reports.reportStatusLine("team/254", 404);
  assert.equal((await next.events()).length, 0);
  assert.equal(next.counts.draws, 0, "the browser draws once");

  // No address to send to (a local build): nothing is loaded or sent.
  const local = pageLoad({ dsn: "" });
  await local.reports.start();
  local.reports.reportStatusLine("team/254", 404);
  assert.equal((await local.events()).length, 0);
  assert.equal(local.counts.loads, 0);
});

test("a report carries no cookie", async () => {
  const p = pageLoad();
  await p.reports.start();
  // What a browser's integrations would add: the visitor, the cookies, the headers, the query.
  Sentry.withScope((scope) => {
    scope.setUser({ id: "visitor-1", ip_address: "203.0.113.9" });
    scope.addEventProcessor((event) => ({
      ...event,
      request: {
        url: "https://statbotics.example/teams?state=CA",
        headers: { Cookie: "session=secret", "User-Agent": "Browser/1.0" },
        cookies: { session: "secret" },
        query_string: "state=CA",
      },
    }));
    p.reports.reportStatusLine("team/254", 404);
  });
  const [event] = await p.events();
  assert.ok(event, "the report was sent");
  assert.equal(event.user, undefined);
  // F13.3 (owner, Tue 12-15): the page's address is sent with its query string, which
  // carries no personal data and no secret.
  assert.deepEqual(event.request, { url: "https://statbotics.example/teams?state=CA" });
  assert.doesNotMatch(JSON.stringify(event), /secret|203\.0\.113\.9|visitor-1|User-Agent/);
});

test("with storage blocked, reports are capped per page load and nothing throws", async () => {
  const p = pageLoad({ storage: blocked, draws: [0.2] });
  p.global.__statbotics_errors = [new Error("kept")];
  for (const n of [1, 2, 3]) p.reports.reportStatusLine(`team/${n}`, 404);
  await p.reports.start();
  p.reports.reportStatusLine("team/1", 404);
  for (const n of [4, 5, 6]) p.reports.reportStatusLine(`team/${n}`, 404);
  const events = await p.events();
  assert.equal(events.length, 5);
  assert.equal(events.filter((e) => e.tags?.path === "team/1").length, 1, "once per page load");
  assert.equal(p.counts.draws, 1);

  // Storage that is absent entirely, and a page load that draws outside the share.
  const none = pageLoad({ storage: null, share: 0.5, draws: [0.7] });
  await none.reports.start();
  none.reports.reportStatusLine("team/1", 404);
  assert.equal((await none.events()).length, 0);
  // The next page load draws again (nothing could be kept), and this time inside the share.
  const next = pageLoad({ storage: null, share: 0.5, draws: [0.1] });
  await next.reports.start();
  next.reports.reportStatusLine("team/1", 404);
  assert.equal((await next.events()).length, 1);
});

test("an error a part of the page caught is reported once a day, kept until the start", async () => {
  // Seeing-ship review, finding 5: the home page's Contain caught render errors and only
  // wrote them to the console.
  const p = pageLoad();
  p.reports.reportCaughtError(new TypeError("a card could not be drawn"));
  await p.reports.start();
  p.reports.reportCaughtError(new TypeError("a card could not be drawn"));
  const events = await p.events();
  assert.deepEqual(
    events.map((e) => e.exception.values[0].value),
    ["a card could not be drawn"]
  );
});

test("an error with no prototype kept before the start loses none of the reports after it", async () => {
  // Seeing-ship review, finding 15: String() of such an object threw inside the start's loop.
  const p = pageLoad();
  p.global.__statbotics_errors = [Object.create(null), new RangeError("the one after")];
  p.reports.reportStatusLine("team/254", 404);
  await p.reports.start();
  const events = await p.events();
  const messages = events.map((e) => e.message ?? e.exception?.values?.[0]?.value);
  assert.ok(messages.includes("the one after"), JSON.stringify(messages));
  assert.ok(messages.includes("status line: team/254"), JSON.stringify(messages));
});

test("the keeper script is at most 400 bytes", () => {
  const script = keeperScript();
  assert.ok(Buffer.byteLength(script) <= KEEPER_MAX_BYTES, `${Buffer.byteLength(script)} bytes`);
  assert.equal(KEEPER_MAX_BYTES, 400);
  // It keeps uncaught errors and rejections, and does nothing else.
  const listeners = {};
  const window = { addEventListener: (type, fn) => (listeners[type] = fn) };
  vm.runInNewContext(script, { window });
  assert.deepEqual(Object.keys(listeners).sort(), ["error", "unhandledrejection"]);
  const err = new Error("thrown");
  listeners.error({ error: err, message: "Uncaught Error: thrown" });
  listeners.error({ error: null, message: "Script error." });
  listeners.unhandledrejection({ reason: "rejected" });
  assert.deepEqual(Array.from(window.__statbotics_errors), [err, "Script error.", "rejected"]);
  // A collector that took over the list receives what comes later.
  const taken = [];
  window.__statbotics_errors = { push: (v) => taken.push(v) };
  listeners.unhandledrejection({ reason: "later" });
  assert.deepEqual(taken, ["later"]);
});
