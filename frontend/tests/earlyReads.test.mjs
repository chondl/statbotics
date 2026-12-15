// Early reads (contract 4.5): the URLs a page's head script requests, for every row of
// the table and each hint state, checked both through earlyRequests and by running the
// script itself in a sandbox with a fake window.
import assert from "node:assert/strict";
import { test } from "node:test";
import vm from "node:vm";

import {
  EARLY_GLOBAL,
  EARLY_SCRIPT_MAX_BYTES,
  HINT_PREFIX,
  earlyRequests,
  earlyScript,
  makeEarlyHandover,
} from "../src/api/earlyReads.ts";

const B = "https://data.test";
const PROD = "https://data-statbotics.popcornpenguins.com";
const CURR = 2027;
const cfg = { bucket: B, currYear: CURR };
const NOW = Date.UTC(2027, 2, 6, 12);
const BEFORE_CLOSE = Date.UTC(2026, 11, 1);
const AFTER_CLOSE = Date.UTC(2026, 11, 28, 8, 0);
const M = `${B}/manifest.bin`;
const live = (p) => `${B}/live/${p}.bin`;

// absent: no entry; expired: in the past; current: in the future.
const STATES = ["absent", "expired", "current"];
const hintValue = (state, now) => (state === "absent" ? null : state === "expired" ? now - 1 : now + 1);

function loc(url) {
  const u = new URL(url, "https://site.test");
  return { pathname: u.pathname, search: u.search, hash: u.hash };
}

// The script, run in a sandbox: what it requests and how.
function runScript(url, now, hints, { fetchThrows = false, noStorage = false, bucket = B } = {}) {
  const requested = [];
  const window = {};
  const sandbox = {
    window,
    location: loc(url),
    Date: { now: () => now, UTC: Date.UTC },
    fetch: (u, init) => {
      if (fetchThrows) throw new Error("blocked");
      requested.push([u, init]);
      return Promise.resolve({ ok: true });
    },
  };
  if (!noStorage) {
    sandbox.localStorage = {
      getItem: (k) => (k in hints ? String(hints[k]) : null),
    };
  }
  vm.runInNewContext(earlyScript({ bucket, currYear: CURR }), sandbox);
  return { requested, early: window[EARLY_GLOBAL] };
}

// Checks one address against the expected URLs, through both earlyRequests and the script.
function check(url, now, hintMap, expected) {
  const hint = (p) => (p in hintMap ? hintMap[p] : null);
  assert.deepEqual(earlyRequests(loc(url), now, hint, cfg), expected, `earlyRequests ${url}`);
  const stored = Object.fromEntries(
    Object.entries(hintMap)
      .filter(([, v]) => v !== null)
      .map(([k, v]) => [HINT_PREFIX + k, v])
  );
  const { requested, early } = runScript(url, now, stored);
  assert.deepEqual(requested.map(([u]) => u), expected, `script ${url}`);
  // The sandbox's objects come from another realm: compare the field, not the object.
  for (const [, init] of requested) assert.equal(init.cache, "no-cache");
  assert.deepEqual(Object.keys(early ?? {}), expected);
}

test("/: home/listing and home/live, each unless its hint is current", () => {
  for (const s of STATES) {
    const v = hintValue(s, NOW);
    const want = s === "current" ? [] : [`${B}/home/listing.bin`, `${B}/home/live.bin`];
    check("/", NOW, { "home/listing": v, "home/live": v }, want);
  }
  check("/", NOW, { "home/listing": NOW + 1 }, [`${B}/home/live.bin`]);
});

test("default Teams view of the current season: its top-100 live copy unless its hint is current", () => {
  const p = "team_years/2027.limit=100.metric=epa";
  for (const url of ["/teams", "/teams/", "/teams?year=2027"]) {
    for (const s of STATES) {
      check(url, NOW, { [p]: hintValue(s, NOW) }, s === "current" ? [] : [live(p)]);
    }
  }
});

test("default Teams view of another season: the index unless the top-100 hint is current", () => {
  const p = "team_years/2024.limit=100.metric=epa";
  for (const s of STATES) {
    check("/teams?year=2024", NOW, { [p]: hintValue(s, NOW) }, s === "current" ? [] : [M]);
  }
});

test("any other Teams address: the index unless the season list's hint is current", () => {
  for (const [url, p] of [
    ["/teams?state=CA", "team_years/2027"],
    ["/teams?year=2024&state=CA", "team_years/2024"],
    ["/teams#breakdown", "team_years/2027"],
    ["/teams?year=2027#figures", "team_years/2027"],
  ]) {
    for (const s of STATES) check(url, NOW, { [p]: hintValue(s, NOW) }, s === "current" ? [] : [M]);
  }
});

test("current-season team page: its season part's live copy and the index, each by its own hint", () => {
  for (const [url, team, start] of [
    ["/team/254", 254, 0],
    ["/team/254/2027", 254, 0],
    ["/team/4414/", 4414, 4000],
    ["/team/10500", 10500, 10000],
  ]) {
    const part = `team_years/2027.part=${start}`;
    for (const s of STATES) {
      const v = hintValue(s, NOW);
      check(url, NOW, { [part]: v, [`team/${team}`]: v }, s === "current" ? [] : [live(part), M]);
    }
    check(url, NOW, { [part]: NOW + 1 }, [M]);
    check(url, NOW, { [`team/${team}`]: NOW + 1 }, [live(part)]);
  }
});

test("another season's team page: the index unless team/{n}/{Y}'s hint is current", () => {
  for (const s of STATES) {
    check("/team/254/2024", NOW, { "team/254/2024": hintValue(s, NOW) }, s === "current" ? [] : [M]);
  }
});

test("event and match pages of a live year: absent hint probes, expired reads the live copy, current none", () => {
  for (const [url, key] of [
    ["/event/2027aaa", "2027aaa"],
    ["/match/2027aaa_qm1", "2027aaa"],
    ["/match/2027aaa_sf2m1/", "2027aaa"],
  ]) {
    const p = `event/${key}`;
    check(url, NOW, {}, [live(p), M]);
    check(url, NOW, { [p]: NOW - 1 }, [live(p)]);
    check(url, NOW, { [p]: NOW + 1 }, []);
  }
});

test("event and match pages of a past season: the index unless the hint is current", () => {
  for (const url of ["/event/2024casj", "/match/2024casj_qm1"]) {
    for (const s of STATES) {
      check(url, NOW, { "event/2024casj": hintValue(s, NOW) }, s === "current" ? [] : [M]);
    }
  }
});

test("the trailing season's events are probed before the trailing close instant and read through the index after", () => {
  check("/event/2026ccc", BEFORE_CLOSE, {}, [live("event/2026ccc"), M]);
  check("/event/2026ccc", AFTER_CLOSE - 1, {}, [live("event/2026ccc"), M]);
  check("/event/2026ccc", AFTER_CLOSE, {}, [M]);
  check("/match/2026ccc_qm1", AFTER_CLOSE, { "event/2026ccc": AFTER_CLOSE - 1 }, [M]);
});

test("a non-digit team address has no early read", () => {
  check("/team/254B", NOW, {}, []);
  check("/team/frc254/2027", NOW, {}, []);
});

test("any other address has no early read", () => {
  for (const url of ["/events", "/matches", "/compare?teams=254", "/blog/x", "/event", "/team"]) {
    check(url, NOW, {}, []);
  }
});

test("the script never throws", () => {
  assert.doesNotThrow(() => runScript("/event/2027aaa", NOW, {}, { fetchThrows: true }));
  // No localStorage: every hint is absent.
  const { requested } = runScript("/", NOW, {}, { noStorage: true });
  assert.equal(requested.length, 2);
  // A localStorage that throws.
  const sandbox = {
    window: {},
    location: loc("/"),
    Date,
    fetch: () => Promise.resolve({}),
  };
  Object.defineProperty(sandbox, "localStorage", {
    get() {
      throw new Error("SecurityError");
    },
  });
  assert.doesNotThrow(() => vm.runInNewContext(earlyScript(cfg), sandbox));
  // A rejected request is not left unhandled.
  const rejecting = { window: {}, location: loc("/"), Date, fetch: () => Promise.reject(new Error("offline")) };
  let unhandled = 0;
  const onUnhandled = () => (unhandled += 1);
  process.on("unhandledRejection", onUnhandled);
  vm.runInNewContext(earlyScript(cfg), rejecting);
  return new Promise((r) => setImmediate(r)).then(() => {
    process.off("unhandledRejection", onUnhandled);
    assert.equal(unhandled, 0);
    assert.equal(Object.keys(rejecting.window[EARLY_GLOBAL]).length, 2);
  });
});

test("the script is at most 1,200 bytes", () => {
  const bytes = Buffer.byteLength(earlyScript({ bucket: PROD, currYear: CURR }), "utf8");
  assert.ok(bytes <= EARLY_SCRIPT_MAX_BYTES, `${bytes} bytes`);
  assert.equal(EARLY_SCRIPT_MAX_BYTES, 1200);
});

function handoverWorld() {
  const early = { [`${B}/a.bin`]: Promise.resolve("a"), [`${B}/b.bin`]: Promise.resolve("b") };
  const idleQueue = [];
  const h = makeEarlyHandover(() => early, (fn) => idleQueue.push(fn));
  const flushIdle = () => {
    while (idleQueue.length) idleQueue.shift()();
  };
  const NC = { cache: "no-cache" };
  return { early, h, flushIdle, NC };
}

const settle = () => new Promise((r) => setImmediate(r));

test("early reads the page has not taken are dropped after its first reads", async () => {
  const { early, h, flushIdle, NC } = handoverWorld();
  let done;
  h.track(new Promise((r) => (done = r)));
  assert.ok(h.take(`${B}/a.bin`, NC));
  flushIdle(); // an idle moment while a read is on its way drops nothing
  done();
  await settle();
  flushIdle();
  // The read of b later in the visit sends its own request.
  assert.equal(h.take(`${B}/b.bin`, NC), undefined);
  assert.deepEqual(Object.keys(early), []);
});

test("a read the page starts before the idle moment still takes its early read", async () => {
  const { h, flushIdle, NC } = handoverWorld();
  let release;
  // The first read's answer starts a second read (the team page's event files).
  h.track(Promise.resolve()).then(() => h.track(new Promise((r) => (release = r))));
  await settle();
  flushIdle();
  assert.equal(await h.take(`${B}/b.bin`, NC), "b");
  release();
  await settle();
  flushIdle();
  assert.equal(h.take(`${B}/a.bin`, NC), undefined);
  // A failed read counts as finished too.
  const w = handoverWorld();
  const failed = Promise.reject(new Error("offline"));
  w.h.track(failed).catch(() => {});
  await settle();
  w.flushIdle();
  assert.equal(w.h.take(`${B}/a.bin`, w.NC), undefined);
});

test("work kept for after the first reads runs at an idle moment after they end, and once", async () => {
  const { h, flushIdle } = handoverWorld();
  const ran = [];
  let done;
  h.track(new Promise((r) => (done = r)));
  h.afterFirstReads(() => ran.push("collector"));
  flushIdle();
  assert.deepEqual(ran, [], "not while a first read is on its way");
  done();
  await settle();
  flushIdle();
  assert.deepEqual(ran, ["collector"]);
  // Asked again once the first reads are over: at the next idle moment.
  h.afterFirstReads(() => ran.push("late"));
  assert.deepEqual(ran, ["collector"]);
  flushIdle();
  assert.deepEqual(ran, ["collector", "late"]);
  // A page with no read at all (a blog page): at an idle moment.
  const empty = handoverWorld();
  const none = [];
  empty.h.afterFirstReads(() => none.push("collector"));
  empty.flushIdle();
  assert.deepEqual(none, ["collector"]);
});
