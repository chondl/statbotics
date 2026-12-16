// The idle set (core/idleSet.ts, design section 6): which files it asks for in each state
// (follows a team or none, save-data, a file already current, preseason or in season),
// when it starts (after content drawn, at an idle moment with no page read in flight,
// once a visit), and that a head start parses and stores nothing: run against the real
// read function with a fake reader. The clock and the idle moments are the test's.
import assert from "node:assert/strict";
import { test } from "node:test";

import { idleSetFiles, idleSetPages, makeQuiet, startIdleSet } from "../src/api/core/idleSet.ts";
import { pageFiles } from "../src/api/core/pageReads.ts";
import { makeStore } from "../src/api/core/store.ts";

const CURR = 2027;
const H = 3_600_000;
const T0 = Date.UTC(2027, 2, 6, 12);
const tick = () => new Promise((r) => setImmediate(r));
const pathsOf = (files) => files.map((f) => f.path).sort();

const BASE = [
  "events/2027",
  "home/listing",
  "home/live",
  "records/2027/holders",
  "team_years/2027.limit=100.metric=epa",
].sort();

// --- which files ----------------------------------------------------------------------

test("the idle set: the header pages' first files, with each team's events only for a reader who follows a team", () => {
  assert.deepEqual(pathsOf(idleSetFiles({ currYear: CURR, followsTeam: false })), BASE);
  assert.deepEqual(
    pathsOf(idleSetFiles({ currYear: CURR, followsTeam: true })),
    [...BASE, "team_to_events"].sort()
  );
  // A named subset of the header pages' lists, by the one function per page kind: no
  // second table of paths. Matches (a live list) is not in it.
  for (const followsTeam of [false, true]) {
    const ctx = { currYear: CURR, followsTeam };
    assert.deepEqual(
      idleSetFiles(ctx),
      idleSetPages(CURR).flatMap((d) => pageFiles(d, ctx))
    );
  }
  assert.deepEqual(
    idleSetPages(CURR).map((d) => d.kind).sort(),
    ["events", "home", "records", "teams"]
  );
});

// --- when it starts ---------------------------------------------------------------------

function idleWorld({ connection = null, follows = false } = {}) {
  let drawn = null;
  let idles = [];
  const visit = { taken: false };
  const asked = [];
  const places = [];
  const quiet = makeQuiet((fn) => idles.push(fn));
  startIdleSet({
    currYear: CURR,
    connection: () => connection,
    whenDrawn: (fn) => (drawn = fn),
    whenQuiet: (fn) => quiet.when(fn),
    takeVisit: () => {
      if (visit.taken) return false;
      visit.taken = true;
      return true;
    },
    followsTeam: () => follows,
    headStart: async (f) => void asked.push(f.path),
    findPlace: async () => void places.push("place"),
  });
  return {
    asked,
    places,
    visit,
    quiet,
    draw: () => drawn && drawn("drawn"),
    // The collector's bound: the page's content never drew.
    bound: () => drawn && drawn("bound"),
    idle: () => {
      const due = idles;
      idles = [];
      due.forEach((fn) => fn());
    },
  };
}

test("it starts after content is drawn, at an idle moment with no page read in flight, once", async () => {
  const w = idleWorld();
  // A page read is in flight before content is drawn.
  let answer;
  const read = w.quiet.track(new Promise((r) => (answer = r)));
  w.idle();
  assert.deepEqual(w.asked, [], "nothing before content is drawn");
  w.draw();
  w.idle();
  assert.deepEqual(w.asked, [], "nothing while a page read is in flight");
  answer();
  await read;
  await tick();
  assert.deepEqual(w.asked, [], "the read's end waits for the next idle moment");
  w.idle();
  assert.deepEqual(w.asked.sort(), BASE);
  assert.deepEqual(w.places, ["place"], "the visit's place lookup, once");
  // Once a visit: a later page (the same tab) starts none.
  const again = idleWorld();
  again.visit.taken = true;
  again.draw();
  again.idle();
  assert.deepEqual(again.asked, []);
  assert.deepEqual(again.places, []);
});

test("a page whose content never drew (the collector's bound started it): no idle set, and the visit is not marked", () => {
  const w = idleWorld();
  w.bound();
  w.idle();
  assert.deepEqual(w.asked, []);
  assert.deepEqual(w.places, []);
  assert.equal(w.visit.taken, false);
});

test("a reader who follows a team: each team's events too", () => {
  const w = idleWorld({ follows: true });
  w.draw();
  w.idle();
  assert.deepEqual(w.asked.sort(), [...BASE, "team_to_events"].sort());
});

test("save-data and 2g connections: no idle set, and the visit is not marked", () => {
  for (const connection of [{ saveData: true }, { effectiveType: "2g" }, { effectiveType: "slow-2g" }]) {
    const w = idleWorld({ connection });
    w.draw();
    w.idle();
    assert.deepEqual(w.asked, [], JSON.stringify(connection));
    assert.deepEqual(w.places, []);
    assert.equal(w.visit.taken, false);
  }
  const w = idleWorld({ connection: { saveData: false, effectiveType: "4g" } });
  w.draw();
  w.idle();
  assert.deepEqual(w.asked.sort(), BASE);
});

// --- the byte-only path against the real store -------------------------------------------

const PRESEASON = [[T0 + 300 * H, T0 + 400 * H]]; // the season's first window lies ahead
const IN_SEASON = [[T0 - 2 * H, T0 + 100 * H]]; // a window holds now

function storeWorld({ prefetchFails = false } = {}) {
  const calls = [];
  const idb = new Map();
  const reader = {
    readWithAddress: async (p) => {
      calls.push(`read ${p}`);
      return { result: { status: "ok", data: { unsettled: [], weeks: [] } }, address: `${p}@1` };
    },
    resolve: async (p) => `${p}@1`,
    readLive: async (p) => {
      calls.push(`live ${p}`);
      return { status: "ok", data: { unsettled: IN_SEASON, weeks: [] } };
    },
    readProbe: async () => assert.fail("no probe"),
    manifest: async () => ({}),
    prefetch: async (p) => {
      calls.push(`prefetch ${p}`);
      if (prefetchFails) throw new Error("the index cannot be read");
    },
  };
  const clock = { t: T0 };
  const store = makeStore({
    reader,
    store: {
      get: async (k) => structuredClone(idb.get(k)),
      set: async (k, v) => void idb.set(k, structuredClone(v)),
      del: async (k) => void idb.delete(k),
      keys: async () => [...idb.keys()],
    },
    hints: () => null,
    now: () => clock.t,
    currYear: CURR,
    idle: () => undefined,
    timer: () => undefined,
    storeSilent: () => undefined,
    readThrew: (e) => {
      throw e;
    },
  });
  const keep = (path, unsettled, checkedAt) =>
    idb.set(`v7_${path}`, { data: { unsettled, weeks: [] }, fetchedAt: checkedAt, checkedAt, address: null });
  return { calls, idb, store, clock, keep };
}

const files = (followsTeam = false) => idleSetFiles({ currYear: CURR, followsTeam });

test("a file the page holds as current is not requested; preseason a copy stays current, in season only its minute", async () => {
  for (const [season, windows, expected] of [
    ["preseason", PRESEASON, []],
    ["in season", IN_SEASON, BASE.filter((p) => p !== "events/2027")],
  ]) {
    const w = storeWorld();
    // Every file of the idle set but the events file was stored two minutes ago.
    for (const f of files()) if (f.path !== "events/2027") w.keep(f.path, windows, T0 - 2 * 60_000);
    for (const f of files()) await w.store.headStart(f.path, f.freshness);
    const asked = w.calls.map((c) => c.replace(/^prefetch /, "")).sort();
    assert.deepEqual(asked, [...expected, "events/2027"].sort(), season);
  }
  // A copy stored inside its minute, or a read the page has in flight: none.
  const w = storeWorld();
  w.keep("home/live", IN_SEASON, T0 - 10_000);
  const page = w.store.readFreshOrSettled("home/listing", files()[2].freshness);
  await w.store.headStart("home/live", files()[3].freshness);
  await w.store.headStart("home/listing", files()[2].freshness);
  await page;
  assert.deepEqual(w.calls, ["live home/listing"]);
});

test("a head start parses and stores nothing; the page then reads the file itself, with its own freshness", async () => {
  const w = storeWorld();
  const f = files().find((x) => x.path === "team_years/2027.limit=100.metric=epa");
  assert.equal(await w.store.headStart(f.path, f.freshness), undefined);
  assert.deepEqual(w.calls, [`prefetch ${f.path}`]);
  assert.equal(w.idb.size, 0, "nothing stored");
  const page = await w.store.readFreshOrSettled(f.path, f.freshness);
  assert.equal(page.status, "ok");
  assert.deepEqual(w.calls, [`prefetch ${f.path}`, `live ${f.path}`]);
});

test("a head start that fails shows nothing and leaves the page's own read to ask", async () => {
  const w = storeWorld({ prefetchFails: true });
  const f = files().find((x) => x.path === "events/2027");
  assert.equal(await w.store.headStart(f.path, f.freshness), undefined);
  w.calls.length = 0;
  await w.store.readFreshOrSettled(f.path, f.freshness);
  assert.deepEqual(w.calls, ["read events/2027"]);
});
