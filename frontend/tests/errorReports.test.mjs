// The page collector (requirements F13.6; interfaces 5.4): Sentry's own library with a fake
// transport that keeps each envelope, a fake storage and a clock the test moves.
import assert from "node:assert/strict";
import { test } from "node:test";
import vm from "node:vm";

import * as Sentry from "@sentry/browser";

import { mismatchNote } from "../src/api/core/seasonFigures.ts";

import {
  KEEPER_MAX_BYTES,
  VALUE_MAX,
  indexAge,
  keeperScript,
  makeErrorReports,
  uncaughtOf,
  unreadable,
} from "../src/api/errorReports.ts";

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
function pageLoad({
  storage = memoryStorage(),
  clock = { t: T },
  share = 1,
  draws = [0.5],
  dsn = DSN,
  page = "/team/254",
  lib = Sentry,
  userAgent = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36",
} = {}) {
  const envelopes = [];
  const global = {};
  const counts = { loads: 0, draws: 0 };
  // The window's pagehide and pageshow listeners; the test fires them.
  const listeners = {};
  const fire = (type, event = {}) => (listeners[type] ?? []).forEach((fn) => fn(event));
  const transport = (options) =>
    Sentry.createTransport(options, async (req) => {
      envelopes.push(...parseEnvelope(req.body));
      return { statusCode: 200 };
    });
  const reports = makeErrorReports({
    settings: async () => ({ dsn, release: RELEASE, share }),
    loadSentry: async () => {
      counts.loads += 1;
      return lib;
    },
    storage: () => storage,
    now: () => clock.t,
    random: () => draws[Math.min(counts.draws++, draws.length - 1)],
    global,
    page: () => page,
    listen: (type, fn) => (listeners[type] ??= []).push(fn),
    userAgent: () => userAgent,
    transport,
  });
  async function events() {
    // Sends what is queued and ends this page load's client (the next page load starts its own).
    await Sentry.close(2000);
    return envelopes.filter((e) => e.type === "event").map((e) => e.payload);
  }
  // The log lines sent (each with its attributes as plain values), after events() has ended
  // the client.
  function logs() {
    return envelopes
      .filter((e) => e.type === "log")
      .flatMap((e) => e.payload.items)
      .map((l) => ({
        level: l.level,
        body: l.body,
        attributes: Object.fromEntries(
          Object.entries(l.attributes)
            .filter(([k]) => !k.startsWith("sentry."))
            .map(([k, v]) => [k, v.value])
        ),
      }));
  }
  // How many log lines have reached the transport so far, without ending the client.
  const sentLogs = () => envelopes.filter((e) => e.type === "log").flatMap((e) => e.payload.items).length;
  return { reports, global, storage, clock, counts, events, logs, sentLogs, fire };
}

const FIRST_STEP = "First step: open the page; run `make check-prepared`.";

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
  const errors = events.filter((e) => !e.message);
  assert.deepEqual(errors.map((e) => e.exception.values[0].value).sort(), ["boom after drawn", "boom before drawn"]);
  for (const e of errors) {
    assert.deepEqual(e.tags, { part: "pages", kind: "uncaught-error", page: "/team/254" });
  }
  const lines = events.filter((e) => e.message);
  assert.deepEqual(
    lines.map((e) => [e.message, e.level, e.tags, e.fingerprint]),
    [
      [
        `Page could not load its data: team/… answered 404\n${FIRST_STEP}`,
        "error",
        { part: "pages", kind: "status-line", subject: "team/254", status: "404", page: "/team/254" },
        ["status-line", "team/…", "404"],
      ],
      [
        `Page could not load its data: event/… got no answer\n${FIRST_STEP}`,
        "error",
        { part: "pages", kind: "status-line", subject: "event/2027aaa", status: "network", page: "/team/254" },
        ["status-line", "event/…", "network"],
      ],
    ]
  );
  for (const e of events) assert.equal(e.release, RELEASE);
});

test("status lines of one kind of file and one answer share an issue; each file is still sent once a day", async () => {
  // The issue hygiene design: one cause is one issue. A crawler holding an old index fails
  // on many event files at once; each was an issue of its own before.
  const storage = memoryStorage();
  const p = pageLoad({ storage });
  await p.reports.start();
  p.reports.reportStatusLine("event/2026laman", 404);
  p.reports.reportStatusLine("event/2026cthar", 404);
  p.reports.reportStatusLine("event/2026laman", 404);
  p.reports.reportStatusLine("event/2026laman", null);
  p.reports.reportStatusLine("teams/all", 404);
  p.reports.reportStatusLine("manifest", 404);
  const events = await p.events();
  assert.deepEqual(
    events.map((e) => [e.tags.subject, e.fingerprint, e.message.split("\n")[0]]),
    [
      ["event/2026laman", ["status-line", "event/…", "404"], "Page could not load its data: event/… answered 404"],
      ["event/2026cthar", ["status-line", "event/…", "404"], "Page could not load its data: event/… answered 404"],
      ["event/2026laman", ["status-line", "event/…", "network"], "Page could not load its data: event/… got no answer"],
      ["teams/all", ["status-line", "teams/…", "404"], "Page could not load its data: teams/… answered 404"],
      ["manifest", ["status-line", "manifest", "404"], "Page could not load its data: manifest answered 404"],
    ]
  );
});

test("a crawler's page sends nothing: Sentry's crawler filter cannot see one, the collector sending no header", async () => {
  // Status lines from a crawler's renderer reading through an index days old (Boydton VA,
  // Tue 12-15) are no visitor's: the collector does not start for a crawler's user agent.
  for (const ua of [
    "Mozilla/5.0 AppleWebKit/537.36 (KHTML, like Gecko; compatible; bingbot/2.0; +http://www.bing.com/bingbot.htm) Chrome/131.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Linux; Android 6.0.1; Nexus 5X Build/MMB29P) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Mobile Safari/537.36 (compatible; Googlebot/2.1; +http://www.google.com/bot.html)",
    "Mozilla/5.0 (compatible; YandexBot/3.0; +http://yandex.com/bots)",
  ]) {
    const p = pageLoad({ userAgent: ua });
    p.global.__statbotics_errors = [new Error("kept")];
    p.reports.reportStatusLine("event/2026laman", 404);
    await p.reports.start();
    p.reports.reportStatusLine("event/2026cthar", 404);
    assert.equal((await p.events()).length, 0, ua);
    assert.equal(p.counts.loads, 0, "Sentry's library is not even loaded");
  }
  // A browser whose user agent merely contains "bot" inside a word is not a crawler, nor is a
  // headless browser that names no crawler (the page suite's own).
  for (const ua of [
    "Mozilla/5.0 (Linux; Android 14; Pixel 8 Build/AP2A; Robotics) Chrome/131.0 Mobile",
    // A phone of the brand CUBOT, whose name ends in "bot" (review of feedback release 3).
    "Mozilla/5.0 (Linux; Android 10; CUBOT X30) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Mobile Safari/537.36",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) HeadlessChrome/131.0 Safari/537.36",
  ]) {
    const p = pageLoad({ userAgent: ua });
    await p.reports.start();
    p.reports.reportStatusLine("event/2026laman", 404);
    assert.equal((await p.events()).length, 1, ua);
  }
});

test("an error event's Error carries the event's file, line and column", async () => {
  // 'Error: undefined' on /team/8280/2027 (Tue 12-15) arrived with no stack: the error event's
  // own file and line now say which script threw it (an extension's, or the site's).
  const p = pageLoad();
  p.global.__statbotics_errors = [
    ["error", { error: new Error("undefined"), message: "Uncaught Error: undefined",
      filename: "chrome-extension://abcdef/content.js?v=1", lineno: 12, colno: 7 }],
  ];
  await p.reports.start();
  const [event] = await p.events();
  assert.equal(event.exception.values[0].value, "undefined");
  assert.deepEqual(event.tags, {
    part: "pages", kind: "uncaught-error", page: "/team/254", event: "error",
    file: "chrome-extension://abcdef/content.js", line: "12", column: "7",
  });
});

test("a status line is titled by its message: no stack trace is attached to it", async () => {
  // Sentry titles an event that has an exception by that exception, and one whose exception
  // is synthetic by its top frame's function: Sentry's library 11 attaches a synthetic stack
  // to a message by default, and the first report's issue was titled `send`. With no
  // exception and no logentry, Sentry titles the issue by the message's first line.
  const p = pageLoad();
  await p.reports.start();
  p.reports.reportStatusLine("event/2018casj", 404);
  p.global.__statbotics_errors.push(["unhandledrejection", { reason: "a rejection's reason, not an Error" }]);
  const [line, reason] = await p.events();
  assert.equal(line.exception, undefined);
  assert.equal(line.logentry, undefined);
  assert.equal(line.message.split("\n")[0], "Page could not load its data: event/… answered 404");
  // An uncaught value with no stack of its own is a message titled by what arrived, with no
  // stack trace from the collector either.
  assert.equal(reason.exception, undefined);
  assert.equal(reason.message, 'Unhandled rejection whose reason is not an Error (string): "a rejection\'s reason, not an Error"');
  // A real error keeps its own stack trace.
  const q = pageLoad();
  await q.reports.start();
  q.global.__statbotics_errors.push(new TypeError("real"));
  const [real] = await q.events();
  assert.ok(real.exception.values[0].stacktrace.frames.length > 0);
});

test("a read the browser abandoned as the page unloads is not reported", async () => {
  // Leaving a page (a link that loads a new document, a reload, closing the tab) makes the
  // browser cancel the page's fetches; the reader sees a rejected fetch, as for no answer.
  const p = pageLoad();
  await p.reports.start();
  p.fire("pagehide", { persisted: false });
  p.reports.reportStatusLine("team/254", null);
  // An answer that did arrive is still reported.
  p.reports.reportStatusLine("team/255", 404);
  // A page kept by the browser and shown again reports as before.
  p.fire("pageshow", { persisted: true });
  p.reports.reportStatusLine("team/256", null);
  assert.deepEqual(
    (await p.events()).map((e) => [e.tags.subject, e.tags.status]),
    [
      ["team/255", "404"],
      ["team/256", "network"],
    ]
  );
});

test("the page is sent with its query string and without its fragment; the fingerprint leaves both out", async () => {
  // A query string names the kind of data shown (a season, a filter) and carries nothing
  // personal (owner, Tue 12-15); a fragment is the visitor's place on the page.
  const p = pageLoad({ page: "/teams?year=2026&state=CA#top" });
  await p.reports.start();
  p.reports.reportStatusLine("teams/all", 404);
  p.global.__statbotics_errors.push(new Error("x"));
  const events = await p.events();
  assert.deepEqual(
    events.map((e) => e.tags.page),
    ["/teams?year=2026&state=CA", "/teams?year=2026&state=CA"]
  );
  assert.deepEqual(events[0].fingerprint, ["status-line", "teams/…", "404"]);
  assert.doesNotMatch(JSON.stringify(events), /#top/);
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
    (await busy.events()).map((e) => e.tags.subject),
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
        url: "https://statbotics.example/teams?state=CA#top",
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
  // The address keeps its query string (no personal data in it) and loses its fragment.
  assert.deepEqual(event.request, { url: "https://statbotics.example/teams?state=CA" });
  assert.doesNotMatch(JSON.stringify(event), /secret|203\.0\.113\.9|visitor-1|User-Agent|#top/);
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
  assert.equal(events.filter((e) => e.tags?.subject === "team/1").length, 1, "once per page load");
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
    events.map((e) => [e.exception.values[0].value, e.tags]),
    [["a card could not be drawn", { part: "pages", kind: "caught-error", page: "/team/254" }]]
  );
});

test("an error with no prototype kept before the start loses none of the reports after it", async () => {
  // Seeing-ship review, finding 15: String() of such an object threw inside the start's loop.
  const p = pageLoad();
  p.global.__statbotics_errors = [Object.create(null), new RangeError("the one after")];
  p.reports.reportStatusLine("team/254", 404);
  await p.reports.start();
  const events = await p.events();
  const messages = events.map((e) => e.message?.split("\n")[0] ?? e.exception?.values?.[0]?.value);
  assert.ok(messages.includes("the one after"), JSON.stringify(messages));
  assert.ok(messages.includes("Page could not load its data: team/… answered 404"), JSON.stringify(messages));
});

test("the keeper script is at most 400 bytes", () => {
  const script = keeperScript();
  assert.ok(Buffer.byteLength(script) <= KEEPER_MAX_BYTES, `${Buffer.byteLength(script)} bytes`);
  assert.equal(KEEPER_MAX_BYTES, 400);
  // It keeps each error and rejection event as it came, with its kind, and does nothing else.
  const listeners = {};
  const window = { addEventListener: (type, fn) => (listeners[type] = fn) };
  vm.runInNewContext(script, { window });
  assert.deepEqual(Object.keys(listeners).sort(), ["error", "unhandledrejection"]);
  const thrown = { error: new Error("thrown"), message: "Uncaught Error: thrown" };
  const crossOrigin = { error: null, message: "Script error.", filename: "", lineno: 0, colno: 0 };
  const rejected = { reason: undefined };
  listeners.error(thrown);
  listeners.error(crossOrigin);
  listeners.unhandledrejection(rejected);
  const kept = Array.from(window.__statbotics_errors);
  assert.equal(kept.length, 3);
  assert.deepEqual(kept.map(([kind]) => kind), ["error", "error", "unhandledrejection"]);
  assert.ok(kept[0][1] === thrown && kept[1][1] === crossOrigin && kept[2][1] === rejected, "the events themselves");
  // A collector that took over the list receives what comes later.
  const taken = [];
  window.__statbotics_errors = { push: (v) => taken.push(v) };
  listeners.unhandledrejection(rejected);
  assert.equal(taken.length, 1);
  assert.equal(taken[0][0], "unhandledrejection");
});

test("a status line carries the address asked for, the index's cycle and age, how it was read and the retry", async () => {
  const p = pageLoad({ clock: { t: Date.parse("2026-12-15T22:13:20Z") } });
  await p.reports.start();
  p.reports.reportStatusLine("event/2026laman", 404, {
    address: "v2/event/2026laman.c8367b82fdd3.bin",
    index: { cycle: "2026-12-11T03:25:25.748406+00:00", from: "fresh-address" },
    retried: true,
  });
  // A live copy: an address and no index.
  p.reports.reportStatusLine("home/live", 500, { address: "home/live.bin", index: null, retried: false });
  const [stale, fixed] = await p.events();
  assert.equal(stale.message.split("\n")[0], "Page could not load its data: event/… answered 404");
  assert.deepEqual(stale.tags, {
    part: "pages",
    kind: "status-line",
    subject: "event/2026laman",
    status: "404",
    page: "/team/254",
    address: "v2/event/2026laman.c8367b82fdd3.bin",
    index_cycle: "2026-12-11T03:25:25.748406+00:00",
    index_age: "4 d 18 h",
    index_from: "fresh-address",
    retried: "yes",
  });
  // One kind of file and one answer is one issue, whatever file or page (the subject tag
  // names the file).
  assert.deepEqual(stale.fingerprint, ["status-line", "event/…", "404"]);
  assert.deepEqual(fixed.tags, {
    part: "pages",
    kind: "status-line",
    subject: "home/live",
    status: "500",
    page: "/team/254",
    address: "home/live.bin",
    retried: "no",
  });
});

test("indexAge reads minutes, hours and days off the cycle", () => {
  const now = Date.parse("2026-12-15T12:00:00Z");
  assert.equal(indexAge("2026-12-15T11:59:30Z", now), "0 min");
  assert.equal(indexAge("2026-12-15T11:25:00Z", now), "35 min");
  assert.equal(indexAge("2026-12-15T05:00:00Z", now), "7 h");
  assert.equal(indexAge("2026-12-11T00:00:00Z", now), "4 d 12 h");
  assert.equal(indexAge(null, now), null);
  assert.equal(indexAge("not a time", now), null);
});

test("what arrived that is not an Error is titled by its kind, with one fingerprint per kind", () => {
  // The report of Tue 12-15 14:50 PT, `Error: undefined`: a rejection with no reason.
  assert.deepEqual(uncaughtOf(["unhandledrejection", { reason: undefined }]), {
    title: "Unhandled rejection with no reason",
    fingerprint: ["uncaught", "rejection", "undefined"],
    tags: { event: "unhandledrejection", value_type: "undefined" },
  });
  // A script of another origin: the browser hides the message, the file and the place.
  assert.deepEqual(uncaughtOf(["error", { error: null, message: "Script error.", filename: "", lineno: 0, colno: 0 }]), {
    title: "Script error from another origin: the browser hides its message and place",
    fingerprint: ["uncaught", "script-error-other-origin"],
    tags: { event: "error", value_type: "null" },
  });
  // `throw undefined` in a script of the page's own origin: its message and place.
  const file = "https://statbotics.example/_next/static/chunks/pages/team-0a1b2c.js?v=1#x";
  assert.deepEqual(uncaughtOf(["error", { error: undefined, message: "Uncaught undefined", filename: file, lineno: 1, colno: 61277 }]), {
    title: "Uncaught error event with no Error: Uncaught undefined (team-0a1b2c.js:1)",
    fingerprint: ["uncaught", "error-event", "undefined"],
    tags: {
      event: "error",
      value_type: "undefined",
      message: "Uncaught undefined",
      file: "https://statbotics.example/_next/static/chunks/pages/team-0a1b2c.js",
      line: "1",
      column: "61277",
    },
  });
  // A rejection whose reason is a string or an object: its type and a short, scrubbed
  // rendering; an address loses its query string, an e-mail address is replaced.
  const s = uncaughtOf(["unhandledrejection", { reason: "failed https://x.example/a?token=1 for me@example.com" }]);
  assert.equal(s.tags.value, '"failed https://x.example/a for <e-mail>"');
  assert.deepEqual(s.fingerprint, ["uncaught", "rejection", "string"]);
  const long = uncaughtOf(["unhandledrejection", { reason: "x".repeat(500) }]);
  assert.ok(long.tags.value.length <= VALUE_MAX && long.title.length < 100, long.title);
  const ev = uncaughtOf(["unhandledrejection", { reason: { type: "error", isTrusted: true } }]);
  assert.equal(ev.tags.value, "Object");
  assert.equal(uncaughtOf(["unhandledrejection", { reason: Object.create(null) }]).tags.value, "Object");
  // A real Error, by either event, keeps being sent as the Error.
  const err = new TypeError("real");
  assert.deepEqual(uncaughtOf(["unhandledrejection", { reason: err }]), { error: err });
  assert.deepEqual(uncaughtOf(["error", { error: err, message: "Uncaught TypeError: real" }]), { error: err, tags: { event: "error" } });
  assert.deepEqual(uncaughtOf(err), { error: err });
});

test("a rejection with no reason is sent as its own message, once a day, with no stack trace", async () => {
  const storage = memoryStorage();
  const p = pageLoad({ storage });
  p.global.__statbotics_errors = [["unhandledrejection", { reason: undefined }]];
  await p.reports.start();
  p.global.__statbotics_errors.push(["unhandledrejection", { reason: undefined }]);
  p.global.__statbotics_errors.push(["error", { error: null, message: "Script error.", filename: "" }]);
  const events = await p.events();
  assert.deepEqual(
    events.map((e) => [e.message, e.exception, e.tags, e.fingerprint]),
    [
      [
        "Unhandled rejection with no reason",
        undefined,
        { part: "pages", kind: "uncaught-error", page: "/team/254", event: "unhandledrejection", value_type: "undefined" },
        ["uncaught", "rejection", "undefined"],
      ],
      [
        "Script error from another origin: the browser hides its message and place",
        undefined,
        { part: "pages", kind: "uncaught-error", page: "/team/254", event: "error", value_type: "null" },
        ["uncaught", "script-error-other-origin"],
      ],
    ]
  );
});

test("the framework's signal that a first draw was superseded is not reported; any other rejection is", async () => {
  const rejection = (message, props) => ["unhandledrejection", { reason: Object.assign(new Error(message), props) }];
  const p = pageLoad();
  p.global.__statbotics_errors = [rejection("Cancel rendering route", { cancelled: true })];
  await p.reports.start();
  p.global.__statbotics_errors.push(rejection("Cancel rendering route", { cancelled: true }));
  // The mark alone, or the message alone, is not the signal.
  p.global.__statbotics_errors.push(rejection("Loading initial props cancelled", { cancelled: true }));
  p.global.__statbotics_errors.push(rejection("Cancel rendering route", {}));
  assert.deepEqual(
    (await p.events()).map((e) => e.exception.values[0].value),
    ["Loading initial props cancelled", "Cancel rendering route"]
  );
});

// Values that throw when read (re-review finding 3): each is reported, naming its kind, and
// never throws out of the collector.
function hostileValues() {
  const throwingGetter = {
    get message() {
      throw new Error("getter");
    },
  };
  const { proxy: revoked, revoke } = Proxy.revocable({}, {});
  revoke();
  const trap = () => {
    throw new Error("trap");
  };
  const trapping = new Proxy({}, { get: trap, getPrototypeOf: trap, has: trap, ownKeys: trap });
  const badError = new TypeError("hidden");
  Object.defineProperty(badError, "message", { get: trap });
  return { throwingGetter, revoked, trapping, badError };
}

test("a value that throws when read is reported as unreadable, naming its kind", () => {
  const { throwingGetter, revoked, trapping, badError } = hostileValues();
  for (const v of [throwingGetter, revoked, trapping, badError]) {
    assert.deepEqual(uncaughtOf(["unhandledrejection", { reason: v }]), unreadable("unhandledrejection"));
  }
  for (const v of [revoked, trapping, badError]) {
    assert.deepEqual(uncaughtOf(["error", { error: v, message: "x" }]), unreadable("error"));
  }
  // An error event's own fields are read, never the object's `message`.
  assert.equal(uncaughtOf(["error", { error: throwingGetter, message: "x" }]).title, "Uncaught error event with no Error: x");
  // Pushed in the keeper's place, not as [kind, event]: the kind is not known.
  for (const v of [revoked, trapping, badError]) assert.deepEqual(uncaughtOf(v), unreadable("unknown"));
  assert.deepEqual(unreadable("error"), {
    title: "Uncaught value that could not be read (error)",
    fingerprint: ["uncaught", "unreadable", "error"],
    tags: { event: "error", value_type: "unreadable" },
  });
});

test("a circular or huge value is rendered capped, and quickly", () => {
  const circular = { message: "loop" };
  circular.self = circular;
  assert.equal(uncaughtOf(["unhandledrejection", { reason: circular }]).tags.value, "Object: loop");
  const huge = Object.fromEntries(Array.from({ length: 200_000 }, (_, i) => [`k${i}`, i]));
  const started = Date.now();
  assert.equal(uncaughtOf(["unhandledrejection", { reason: huge }]).tags.value, "Object");
  const long = uncaughtOf(["unhandledrejection", { reason: "y ".repeat(5_000_000) }]);
  assert.ok(long.tags.value.length <= VALUE_MAX && long.title.length < 100);
  const longMessage = uncaughtOf(["unhandledrejection", { reason: { message: "z".repeat(5_000_000) } }]);
  assert.ok(longMessage.tags.value.length <= VALUE_MAX);
  assert.ok(Date.now() - started < 2000, "rendering reads only a bounded part");
  // A cut never keeps half of an e-mail address unscrubbed.
  const cutMail = uncaughtOf(["unhandledrejection", { reason: { message: `${"a ".repeat(499)}me@example.com` } }]);
  assert.ok(!cutMail.tags.value.includes("@"), cutMail.tags.value);
});

test("unreadable values kept before the start lose none of the reports after them, and later ones throw nothing", async () => {
  const { throwingGetter, revoked, trapping } = hostileValues();
  const p = pageLoad();
  p.global.__statbotics_errors = [
    ["unhandledrejection", { reason: throwingGetter }],
    revoked,
    new RangeError("the one after"),
  ];
  p.reports.reportStatusLine("team/254", 404);
  await p.reports.start();
  p.global.__statbotics_errors.push(["error", { error: trapping, message: "x" }]);
  p.global.__statbotics_errors.push(trapping);
  const events = await p.events();
  const titles = events.map((e) => e.message?.split("\n")[0] ?? e.exception?.values?.[0]?.value);
  assert.deepEqual(titles.sort(), [
    "Page could not load its data: team/… answered 404",
    "Uncaught value that could not be read (error)",
    "Uncaught value that could not be read (unhandledrejection)",
    "Uncaught value that could not be read (unknown)",
    "the one after",
  ]);
});

test("a report whose making throws is replaced by one naming its kind, and the rest are sent", async () => {
  // Sentry's library failing on an Error it is handed.
  const lib = {
    ...Sentry,
    captureException() {
      throw new Error("the library failed on it");
    },
  };
  const p = pageLoad({ lib });
  p.global.__statbotics_errors = [new TypeError("sly")];
  p.reports.reportStatusLine("team/254", 404);
  await p.reports.start();
  const events = await p.events();
  const sent = events.map((e) => [e.message.split("\n")[0], e.tags.kind, e.fingerprint]);
  assert.deepEqual(sent, [
    ["Report that could not be sent: uncaught-error", "unsendable", ["report", "unsendable", "uncaught-error"]],
    ["Page could not load its data: team/… answered 404", "status-line", ["status-line", "team/…", "404"]],
  ]);
});

// The two leading indicators of the pages (the issue hygiene design, "Notes from pages"): a
// stale index the visitor did not see and a browser store that stopped answering are no
// failure, so each is a log line at level warn, like the server's notes: no issue, no mail,
// nothing in `make sentry-open`, and counted in the log lines.
test("a read recovered through a fresh index is one warning log line, no issue, with the stale index's age and the addresses", async () => {
  const storage = memoryStorage();
  const p = pageLoad({ storage, clock: { t: Date.parse("2026-12-15T22:13:20Z") }, page: "/event/2026laman" });
  const recovered = {
    path: "event/2026laman",
    stale: { cycle: "2026-12-11T03:25:25.748406+00:00", from: "network" },
    staleAddress: "v2/event/2026laman.c8367b82fdd3.bin",
    fresh: { cycle: "2026-12-15T22:10:00+00:00", from: "fresh-address" },
    address: "v2/event/2026laman.0a1b2c3d4e5f.bin",
  };
  p.reports.reportRecoveredRead(recovered); // kept until the start
  await p.reports.start();
  p.reports.reportRecoveredRead({ ...recovered, path: "event/2026casj" }); // the same issue: once a day
  assert.deepEqual(await p.events(), []);
  const [line, ...rest] = p.logs();
  assert.equal(rest.length, 0);
  assert.equal(line.level, "warn");
  assert.equal(line.body, "Page read through a stale index: event/2026laman recovered");
  assert.deepEqual(line.attributes, {
    part: "pages",
    kind: "stale-index-recovered",
    subject: "event/2026laman",
    page: "/event/2026laman",
    first_step:
      "First step: find what served an index older than its files (index_age, index_from); the visitor saw the data.",
    index_from: "network",
    index_cycle: "2026-12-11T03:25:25.748406+00:00",
    index_age: "4 d 18 h",
    address: "v2/event/2026laman.c8367b82fdd3.bin",
    fresh_address: "v2/event/2026laman.0a1b2c3d4e5f.bin",
    fresh_cycle: "2026-12-15T22:10:00+00:00",
  });
});

test("a read past a browser store that did not answer is one warning log line, no issue, with the file, the wait and how the read ended", async () => {
  const p = pageLoad({ storage: memoryStorage(), page: "/teams?year=2026" });
  const silent = { path: "team_years/2026.limit=100.metric=epa", waitedMs: 2000, outcome: "data", read: "page" };
  p.reports.reportStoreSilent(silent); // kept until the start
  await p.reports.start();
  p.reports.reportStoreSilent({ ...silent, path: "team/254/2026" }); // the same issue: once a day
  assert.deepEqual(await p.events(), []);
  const [line, ...rest] = p.logs();
  assert.equal(rest.length, 0);
  assert.equal(line.level, "warn");
  assert.equal(line.body, "Page read past a browser store that did not answer: team_years/2026.limit=100.metric=epa");
  assert.deepEqual(line.attributes, {
    part: "pages",
    kind: "store-silent",
    subject: "team_years/2026.limit=100.metric=epa",
    page: "/teams?year=2026",
    first_step:
      "First step: the visitor saw the data, from the network; the store had not answered after 2 s. " +
      "The count is of browsers a day, not of page loads: a growing count is more browsers whose store stops answering.",
    waited_ms: "2000",
    outcome: "data",
    read: "page",
  });
});

test("a read past a silent store whose network read failed says the visitor saw the status line", async () => {
  const p = pageLoad({ storage: memoryStorage(), page: "/event/2026casj" });
  await p.reports.start();
  p.reports.reportStoreSilent({ path: "event/2026casj", waitedMs: 2000, outcome: "status-line", read: "intent" });
  await p.events();
  const [line] = p.logs();
  assert.equal(line.body, "Page read past a browser store that did not answer: event/2026casj");
  assert.equal(
    line.attributes.first_step,
    "First step: the network read failed too, so the visitor saw the status line (its own report names the file); " +
      "the store had not answered after 2 s."
  );
  assert.equal(line.attributes.outcome, "status-line");
  assert.equal(line.attributes.read, "intent");
});

test("a pair of two publishes read again is one warning log line a day, no issue, with the wait and the count since the last line", async () => {
  const storage = memoryStorage();
  const mismatch = { path: "event/2027aaa", waitedMs: 183, reread: "season-figures", outcome: "data", read: "page" };
  const p = pageLoad({ storage, page: "/event/2027aaa" });
  p.reports.reportFiguresMismatch(mismatchNote(mismatch)); // kept until the start
  await p.reports.start();
  p.reports.reportFiguresMismatch(mismatchNote({ ...mismatch, path: "event/2027bbb", waitedMs: 90 })); // counted, not sent
  assert.deepEqual(await p.events(), []);
  const [line, ...rest] = p.logs();
  assert.equal(rest.length, 0);
  assert.equal(line.level, "warn");
  assert.equal(line.body, "Page read a matching season figures file again: event/2027aaa");
  assert.deepEqual(line.attributes, {
    part: "pages",
    kind: "season-figures-mismatch",
    subject: "event/2027aaa",
    page: "/event/2027aaa",
    first_step:
      "First step: none for one line: the visitor saw the data, after waiting waited_ms for the read again. " +
      "The lines are one a browser a day; mismatches counts every pair this browser met since its last line " +
      "(`make figures-mismatch`). A growing count is more visitors waiting for it.",
    waited_ms: "183",
    reread: "season-figures",
    outcome: "data",
    read: "page",
    mismatches: "1",
  });
  // The next day's line counts the one met after the first line, and itself.
  const next = pageLoad({ storage, clock: { t: T + 24 * 3600 * 1000 }, page: "/match/2027aaa_qm1" });
  await next.reports.start();
  next.reports.reportFiguresMismatch(mismatchNote({ ...mismatch, reread: "both", outcome: "status-line" }));
  await next.events();
  const [later] = next.logs();
  assert.equal(later.attributes.mismatches, "2");
  assert.equal(later.attributes.reread, "both");
  assert.equal(later.attributes.outcome, "status-line");
  assert.match(later.attributes.first_step, /the status line/);
});

test("a note is sent at once, not after the library's idle wait for more log lines", async () => {
  // A visitor may leave within the library's 5 s: the collector flushes after each note.
  const p = pageLoad({ storage: memoryStorage() });
  await p.reports.start();
  p.reports.reportStoreSilent({ path: "event/2026casj", waitedMs: 2000, outcome: "data", read: "page" });
  await new Promise((r) => setTimeout(r, 50));
  assert.equal(p.sentLogs(), 1);
  await p.events();
});
