// The fresh-or-settled read function (contract 4.4) against fakes: an in-memory store,
// a fake localStorage, a fake reader that records its calls in order, and a clock.
import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { test } from "node:test";

import { deflateSync, inflateSync } from "node:zlib";

import { makeReader } from "../src/api/core/reader.ts";
import { resolvePath } from "../src/api/core/resolve.ts";
import { eventWindow, isFresh } from "../src/api/core/freshness.ts";
import { readTeamPage } from "../src/api/core/pageReads.ts";
import { readEventFile } from "../src/api/core/seasonFigures.ts";
import {
  carriesSeasonFigures,
  seasonFiguresCompanions,
} from "../src/api/core/seasonFiguresReads.ts";
import {
  LIVE_LIST,
  OWN_WINDOWS,
  SEASON_FILE,
  STORE_HEAD_START_LARGE_MS,
  STORE_HEAD_START_MS,
  STORE_HEAD_START_SEASON_LIST_MS,
  STORE_SILENT_MS,
  storeHeadStartMs,
  eventFreshness,
  makeStore,
  seasonEventsFreshness,
  windowsOf,
} from "../src/api/core/store.ts";
import { takeEarly } from "../src/api/earlyReads.ts";
import { yearFromPath } from "../src/api/yearFromPath.ts";
import {
  readCurrentTeamYear,
  readPastTeamYear,
  seasonPartFreshness,
  teamFileFreshness,
} from "../src/api/core/teamYear.ts";

const CURR = 2027;
const H = 3_600_000;
// 2027aaa runs 03-05 to 03-07 (unsettled at T0); 2027bbb ran 02-01 to 02-03 (settled).
const T0 = Date.UTC(2027, 2, 6, 12);
const AAA = "event/2027aaa";
const BBB = "event/2027bbb";
const PART0 = "team_years/2027.part=0";
// The current season's season figures file, read with each of its event files.
const SF = "season_figures/2027";
const figuresFile = (n = 1) => ({ year: { year: 2027, n }, norm_epa: null });
const HINT = "statbotics.current.v1:";
// The reader's digest (the backend's content_hash): the first 12 hex digits of the SHA-256.
const digest12 = async (bytes) =>
  createHash("sha256").update(Buffer.from(bytes)).digest("hex").slice(0, 12);

const eventFile = (key, start, end, n = 1) => ({
  event: { key, start_date: start, end_date: end },
  matches: [],
  team_events: [{ team: 254, event: key, week: n, time: n }],
  team_matches: [],
  year: { year: 2027 },
  n,
});
const aaa = (n) => eventFile("2027aaa", "2027-03-05", "2027-03-07", n);
const bbb = (n) => eventFile("2027bbb", "2027-02-01", "2027-02-03", n);
const OPEN = [[T0 - 2 * H, T0 + 100 * H]];
const part0 = (keys, n = 1) => ({
  year: { year: 2027 },
  start: 0,
  team_years: [{ team: 254, epa: n, event_keys: keys }, { team: 604, epa: 1, event_keys: [] }],
  unsettled: OPEN,
  n,
});
const teamFile = (n = 1) => ({ team: { team: 254, name: "Cheesy Poofs" }, team_years: [{ year: 2027 }], n });

const tick = () => new Promise((r) => setImmediate(r));

const own = (key = "unsettled") => ({ kind: "own", windows: (d) => d?.[key] ?? null });
const eventFresh = {
  kind: "own",
  windows: (d) => {
    const s = d.event.start_date;
    if (s === "2027-03-05") return [[Date.UTC(2027, 2, 5) - 14 * H, Date.UTC(2027, 2, 7) + 84 * H]];
    return [[Date.UTC(2027, 1, 1) - 14 * H, Date.UTC(2027, 1, 3) + 84 * H]];
  },
};
const SETTLED = { kind: "given", windows: [] };

// faults: the browser's store or localStorage failing, as the designed degradations of
// the page's storage meet them: "get" (a read throws), "setNow" (a write throws at once),
// "setLater" (a write is refused after it was accepted), "keys" (listing the store
// fails), "hint" (localStorage throws on every write), "getNever" (a read is never answered,
// as when another tab of the site holds a write on the store).
function world({
  idb = new Map(),
  local = new Map(),
  noLocal = false,
  setNever = false,
  faults = [],
  currYear = CURR,
  at = T0,
  // The index the reader holds: its trailing_year names the live trailing season.
  manifest = { schema: 2, trailing_year: null },
  storeMs = 0,
} = {}) {
  const logs = [];
  const clock = { t: at };
  const calls = [];
  const index = new Map(); // logical path -> data, read through the index
  const live = new Map(); // logical path -> data, at its live copy
  const gates = new Map(); // call key -> promise the answer waits for
  const idleQueue = [];
  const answer = async (key, map, path) => {
    if (gates.has(key)) await gates.get(key);
    const v = map.get(path);
    if (v instanceof Error) throw v;
    return v === undefined ? { status: "missing", path } : { status: "ok", data: structuredClone(v) };
  };
  // A file's address through the index names its content, as a versioned key does.
  const addressOf = (p) => (index.get(p) === undefined ? null : `${p}@${JSON.stringify(index.get(p))}`);
  const resolved = [];
  const gets = [];
  const reader = {
    read: (p) => {
      calls.push(`read ${p}`);
      return answer(`read ${p}`, index, p);
    },
    readWithAddress: async (p) => {
      calls.push(`read ${p}`);
      const address = addressOf(p);
      return { result: await answer(`read ${p}`, index, p), address };
    },
    resolve: async (p) => {
      resolved.push(p);
      return addressOf(p);
    },
    readLive: (p) => {
      calls.push(`live ${p}`);
      return answer(`live ${p}`, live, p);
    },
    // The real reader's probe asks the live copy and the index's file together
    // (fetchers.test.mjs); here: the live copy's data when it has one, else the index's.
    readProbe: async (p) => {
      calls.push(`probe ${p}`);
      const fromLive = await answer(`probe ${p}`, live, p);
      if (fromLive.status === "ok") return { result: fromLive, address: null };
      return { result: await answer(`probe ${p}`, index, p), address: addressOf(p) };
    },
    manifest: () => {
      calls.push("manifest");
      return gates.get("manifest") ?? Promise.resolve(manifest);
    },
    prefetch: async (p) => {
      calls.push(`prefetch ${p}`);
    },
    // The index read now (the real reader's is in fetchers.test.mjs): `current` holds each
    // file as it names it, with its digest; a file named by the digest in hand is not read.
    readCurrent: async (files) => {
      calls.push(`current ${files.map((f) => f.path).join(" ")}`);
      return files.map(({ path, unless }) => {
        const c = current.get(path);
        if (c === undefined) return { result: { status: "missing", path }, address: null };
        if (unless && c.digest === unless) return null;
        const result = { status: "ok", data: structuredClone(c.data) };
        if (c.digest !== undefined) result.digest = c.digest;
        return { result, address: `${path}@current` };
      });
    },
  };
  const current = new Map(); // logical path -> { data, digest }, as the index read now names it
  const sets = [];
  const dels = [];
  // A store slow to answer (holdStore): every read waits until the test releases it, then
  // answers what the store holds at that moment.
  let storeGate = null;
  const store = {
    get: async (k) => {
      gets.push(k);
      // Every read takes storeMs of the timers' time (a store slow on every read).
      if (storeMs) await new Promise((r) => timers.push({ fn: r, ms: storeMs, due: timerNow + storeMs, cancelled: false }));
      if (faults.includes("get")) throw new DOMException("The store cannot be read", "UnknownError");
      if (faults.includes("getNever")) return new Promise(() => {});
      if (storeGate) await storeGate;
      return structuredClone(idb.get(k));
    },
    set: (k, v) => {
      sets.push(k);
      if (faults.includes("setNow")) throw new DOMException("The store is blocked", "InvalidStateError");
      if (faults.includes("setLater")) return Promise.reject(new DOMException("The disk is full", "QuotaExceededError"));
      if (setNever) return new Promise(() => {});
      idb.set(k, structuredClone(v));
      return Promise.resolve();
    },
    del: async (k) => {
      dels.push(k);
      idb.delete(k);
    },
    keys: async () => {
      if (faults.includes("keys")) throw new DOMException("The store cannot be listed", "UnknownError");
      return [...idb.keys()];
    },
  };
  const hintStorage = {
    setItem: (k, v) => {
      if (faults.includes("hint")) throw new DOMException("localStorage is full", "QuotaExceededError");
      local.set(k, v);
    },
  };
  // The store's timers (the head start and the silent bound): none runs until the test moves
  // their time (advance) or runs them all (runTimers). A timer the store cancels never runs.
  const timers = [];
  let timerNow = 0;
  const silent = [];
  const threw = [];
  // The store with the season figures file's companion reads installed, as the event and
  // team pages install them.
  const make = () => {
    const s = makeStore({
      reader,
      store,
      hints: () => (noLocal ? null : hintStorage),
      now: () => clock.t,
      currYear,
      idle: (fn) => idleQueue.push(fn),
      timer: (fn, ms) => {
        const t = { fn, ms, due: timerNow + ms, cancelled: false };
        timers.push(t);
        return () => {
          t.cancelled = true;
        };
      },
      storeSilent: (s) => silent.push(s),
      readThrew: (e) => threw.push(e),
      log: (...args) => logs.push(args.map(String).join(" ")),
    });
    s.installCompanions(seasonFiguresCompanions);
    return s;
  };
  const pending = () => timers.filter((t) => !t.cancelled);
  // Moves the timers' time (and the clock) on by ms, running each timer that falls due, in
  // order, with the promises it settles run after it.
  const advance = async (ms) => {
    const until = timerNow + ms;
    for (;;) {
      await tick();
      const due = pending()
        .filter((t) => t.due <= until)
        .sort((a, b) => a.due - b.due)[0];
      if (!due) break;
      clock.t += due.due - timerNow;
      timerNow = due.due;
      timers.splice(timers.indexOf(due), 1);
      due.fn();
    }
    clock.t += until - timerNow;
    timerNow = until;
    await tick();
  };
  const runTimers = () => advance(Math.max(0, ...pending().map((t) => t.due - timerNow)));
  const holdStore = () => {
    let release;
    storeGate = new Promise((r) => (release = r));
    return () => {
      storeGate = null;
      release();
    };
  };
  const flushIdle = async () => {
    while (idleQueue.length) await idleQueue.shift()();
    await tick();
  };
  const hold = (key) => {
    let release;
    gates.set(key, new Promise((r) => (release = r)));
    return () => {
      gates.delete(key);
      release();
    };
  };
  return { clock, calls, index, live, current, idb, local, store: make(), make, flushIdle, idleQueue, hold, sets, dels, gates, resolved, gets, addressOf, logs, timers, pending, advance, runTimers, holdStore, silent, threw };
}

const rec = (data, at, address) =>
  address === undefined ? { data, fetchedAt: at, checkedAt: at } : { data, fetchedAt: at, checkedAt: at, address };

test("a fresh copy inside its minute is returned with no reader call", async () => {
  const w = world({ idb: new Map([[`v7_${AAA}`, rec(aaa(1), T0 - 30_000)]]) });
  const r = await w.store.readFreshOrSettled(AAA, eventFresh);
  assert.deepEqual(r, { status: "ok", data: aaa(1) });
  assert.deepEqual(w.calls, []);
});

test("an expired fresh copy is not returned: the result is the network answer", async () => {
  const w = world({ idb: new Map([[`v7_${AAA}`, rec(aaa(1), T0 - 61_000)]]) });
  w.live.set(AAA, aaa(2));
  const r = await w.store.readFreshOrSettled(AAA, eventFresh);
  assert.deepEqual(r, { status: "ok", data: aaa(2) });
  // A held fresh event is read at its live copy alone.
  assert.deepEqual(w.calls, [`live ${AAA}`]);
  await tick();
  assert.deepEqual(w.idb.get(`v7_${AAA}`), rec(aaa(2), T0, null));
  assert.equal(w.local.get(`${HINT}${AAA}`), String(T0 + 60_000));
});

test("a settled copy is returned with no reader call, then one background check writes the store and hint, not the memo", async () => {
  const w = world({ idb: new Map([[`v7_${BBB}`, rec(bbb(1), T0 - 5 * H)]]) });
  w.index.set(BBB, bbb(2));
  const r = await w.store.readFreshOrSettled(BBB, eventFresh);
  assert.deepEqual(r, { status: "ok", data: bbb(1) });
  assert.deepEqual(w.calls, []);
  await w.flushIdle();
  assert.deepEqual(w.calls, [`read ${BBB}`]);
  assert.deepEqual(w.idb.get(`v7_${BBB}`), rec(bbb(2), T0, w.addressOf(BBB)));
  assert.equal(w.local.get(`${HINT}${BBB}`), String(Number.MAX_SAFE_INTEGER));
  // The page keeps what it drew.
  assert.deepEqual(await w.store.readFreshOrSettled(BBB, eventFresh), { status: "ok", data: bbb(1) });
  await w.flushIdle();
  assert.deepEqual(w.calls, [`read ${BBB}`]);
});

test("a settled copy last checked before its event settled is not drawn: one wait, current data", async () => {
  // 2027bbb settled at 02-03 + 84 h. One copy was checked inside its window, one before it.
  const settledAt = Date.UTC(2027, 1, 3) + 84 * H;
  for (const checkedAt of [settledAt - 1, Date.UTC(2027, 0, 20)]) {
    const w = world({ idb: new Map([[`v7_${BBB}`, rec(bbb(1), checkedAt)]]) });
    w.index.set(BBB, bbb(2));
    assert.deepEqual(await w.store.readFreshOrSettled(BBB, eventFresh), { status: "ok", data: bbb(2) });
    // A settled event is read through the index, and no background check follows.
    assert.deepEqual(w.calls, [`read ${BBB}`]);
    await w.flushIdle();
    assert.deepEqual(w.calls, [`read ${BBB}`]);
    assert.deepEqual(w.idb.get(`v7_${BBB}`), rec(bbb(2), T0, w.addressOf(BBB)));
  }
  // Checked at the moment it settled: drawn at once.
  const w = world({ idb: new Map([[`v7_${BBB}`, rec(bbb(1), settledAt)]]) });
  assert.deepEqual(await w.store.readFreshOrSettled(BBB, eventFresh), { status: "ok", data: bbb(1) });
  assert.deepEqual(w.calls, []);
});

test("a copy in memory read before its event settled is read again once it has", async () => {
  const w = world();
  w.live.set(AAA, aaa(1));
  await w.store.readFreshOrSettled(AAA, eventFresh);
  // 2027aaa settles at 03-07 + 84 h.
  w.clock.t = Date.UTC(2027, 2, 7) + 84 * H + 1;
  w.index.set(AAA, aaa(2));
  assert.deepEqual(await w.store.readFreshOrSettled(AAA, eventFresh), { status: "ok", data: aaa(2) });
  assert.deepEqual(w.calls, [`probe ${AAA}`, `read ${AAA}`]);
  // Now checked after it settled: the memo serves it with no request.
  w.clock.t += 24 * H;
  assert.deepEqual(await w.store.readFreshOrSettled(AAA, eventFresh), { status: "ok", data: aaa(2) });
  assert.equal(w.calls.length, 2);
});

test("the background check reads the file once and nothing else: no store read, no comparison", async () => {
  const w = world({ idb: new Map([[`v7_${BBB}`, rec(bbb(1), T0 - 5 * H)]]) });
  w.index.set(BBB, bbb(1));
  await w.store.readFreshOrSettled(BBB, eventFresh);
  assert.equal(w.gets.filter((k) => k === `v7_${BBB}`).length, 1);
  await w.flushIdle();
  assert.deepEqual(w.calls, [`read ${BBB}`]);
  // The load's own record is used: the check reads nothing more from the store.
  assert.equal(w.gets.filter((k) => k === `v7_${BBB}`).length, 1);
  // Unchanged data is written as read now; no copy is compared with another.
  assert.deepEqual(w.idb.get(`v7_${BBB}`), rec(bbb(1), T0, w.addressOf(BBB)));
});

test("the background check of a copy whose index address is unchanged reads and writes nothing", async () => {
  const w = world({ idb: new Map([[`v7_${BBB}`, rec(bbb(1), T0 - 5 * H, `${BBB}@${JSON.stringify(bbb(1))}`)]]) });
  w.index.set(BBB, bbb(1));
  await w.store.readFreshOrSettled(BBB, eventFresh);
  await w.flushIdle();
  assert.deepEqual(w.resolved, [BBB]);
  assert.deepEqual(w.calls, []);
  assert.deepEqual(w.sets, []);
  // The hint is written: the copy is current, so the next load's head script asks nothing.
  assert.equal(w.local.get(`${HINT}${BBB}`), String(Number.MAX_SAFE_INTEGER));
  // A new address (new data) is read and kept with its address.
  const v = world({ idb: new Map([[`v7_${BBB}`, rec(bbb(1), T0 - 5 * H, `${BBB}@${JSON.stringify(bbb(1))}`)]]) });
  v.index.set(BBB, bbb(2));
  await v.store.readFreshOrSettled(BBB, eventFresh);
  await v.flushIdle();
  assert.deepEqual(v.calls, [`read ${BBB}`]);
  assert.deepEqual(v.idb.get(`v7_${BBB}`), rec(bbb(2), T0, v.addressOf(BBB)));
});

test("a second load inside 60 s makes no background check", async () => {
  const w = world({ idb: new Map([[`v7_${BBB}`, rec(bbb(1), T0 - 5 * H)]]) });
  w.index.set(BBB, bbb(1));
  await w.store.readFreshOrSettled(BBB, eventFresh);
  await w.flushIdle();
  assert.equal(w.calls.length, 1);
  w.clock.t += 30_000;
  const second = w.make();
  assert.deepEqual(await second.readFreshOrSettled(BBB, eventFresh), { status: "ok", data: bbb(1) });
  await w.flushIdle();
  assert.equal(w.calls.length, 1);
  assert.deepEqual(w.resolved, []);
  // After the minute, the next load checks again (its address is unchanged: no read).
  w.clock.t += 31_000;
  await w.make().readFreshOrSettled(BBB, eventFresh);
  await w.flushIdle();
  assert.deepEqual(w.resolved, [BBB]);
  assert.equal(w.calls.length, 1);
});

test("the index is never awaited before the store", async () => {
  const w = world({
    idb: new Map([
      [`v7_${BBB}`, rec(bbb(1), T0 - 5 * H)],
      [`v7_${AAA}`, rec(aaa(1), T0 - 10_000)],
      ["v7_teams/all", rec([{ team: 254 }], T0 - 48 * H)],
    ]),
  });
  w.hold("manifest"); // an index that never answers
  assert.equal((await w.store.readFreshOrSettled(BBB, eventFresh)).status, "ok");
  assert.equal((await w.store.readFreshOrSettled(AAA, eventFresh)).status, "ok");
  assert.equal((await w.store.readFreshOrSettled("teams/all", SETTLED)).status, "ok");
  assert.deepEqual(w.calls, []);
});

test("an event the page knows is settled is read through the index only", async () => {
  const w = world({ idb: new Map([[`v7_${BBB}`, rec(bbb(1), T0 - 5 * H)]]) });
  w.index.set(BBB, bbb(2));
  w.live.set(BBB, bbb(3));
  await w.store.readFreshOrSettled(BBB, eventFresh);
  await w.flushIdle();
  assert.deepEqual(w.calls, [`read ${BBB}`]);
});

// The order of the probe's own requests (live copy, index, versioned file with no added
// stage) is the reader's: fetchers.test.mjs "a probe that gets 404 asks for the versioned
// file as soon as the index is in hand, not after the 404".
test("a probe that gets 404 continues through the index with no added stage", async () => {
  const w = world();
  w.index.set(BBB, bbb(1));
  assert.deepEqual(await w.store.readFreshOrSettled(BBB, eventFresh), { status: "ok", data: bbb(1) });
  assert.deepEqual(w.calls, [`probe ${BBB}`]);
  await tick();
  // Kept with the address it was read from, so its background check needs only the index.
  assert.deepEqual(w.idb.get(`v7_${BBB}`), rec(bbb(1), T0, w.addressOf(BBB)));
});

test("a probe that gets 200 draws the live copy", async () => {
  const w = world();
  w.live.set(AAA, aaa(1));
  assert.deepEqual(await w.store.readFreshOrSettled(AAA, eventFresh), { status: "ok", data: aaa(1) });
  assert.deepEqual(w.calls, [`probe ${AAA}`]);
});

// Season windows that do not contain now: every event of that season is settled.
const SHUT = [[T0 - 100 * H, T0 - 50 * H], [T0 + 50 * H, T0 + 100 * H]];

test("an event of a season whose windows the page holds settled is read through the index, never probed", async () => {
  const w = world();
  w.live.set(PART0, { ...part0(["2027bbb"]), unsettled: SHUT });
  w.index.set(BBB, bbb(1));
  await w.store.readFreshOrSettled(PART0, own());
  assert.deepEqual(await w.store.readFreshOrSettled(BBB, eventFresh), { status: "ok", data: bbb(1) });
  assert.deepEqual(w.calls, [`live ${PART0}`, `read ${BBB}`]);
  // Home's files and the top-100 file carry the same windows.
  for (const path of ["home/listing", "team_years/2027.limit=100.metric=epa"]) {
    const v = world();
    v.live.set(path, { unsettled: SHUT });
    v.index.set(BBB, bbb(1));
    await v.store.readFreshOrSettled(path, own());
    await v.store.readFreshOrSettled(BBB, eventFresh);
    assert.deepEqual(v.calls, [`live ${path}`, `read ${BBB}`], path);
  }
});

test("open season windows: the event is read at its live copy only, and a 404 goes on through the index", async () => {
  // The season's windows contain now, so the event is taken as unsettled: its file is
  // transferred once (the live copy), never also through the index beside it.
  const w = world();
  w.live.set(PART0, part0(["2027aaa", "2027bbb"])); // OPEN contains T0
  w.live.set(AAA, aaa(1));
  w.index.set(BBB, bbb(1));
  await w.store.readFreshOrSettled(PART0, own());
  assert.deepEqual(await w.store.readFreshOrSettled(AAA, eventFresh), { status: "ok", data: aaa(1) });
  // A settled event of an open season: 404 at the live copy, then the index (a stage).
  assert.deepEqual(await w.store.readFreshOrSettled(BBB, eventFresh), { status: "ok", data: bbb(1) });
  assert.deepEqual(w.calls, [`live ${PART0}`, `live ${AAA}`, `live ${BBB}`, `read ${BBB}`]);
  // Windows of another season say nothing of this one: probed.
  const v = world();
  v.index.set("team_years/2026", { unsettled: SHUT });
  v.index.set(BBB, bbb(1));
  await v.store.readFreshOrSettled("team_years/2026", own());
  await v.store.readFreshOrSettled(BBB, eventFresh);
  assert.deepEqual(v.calls, ["read team_years/2026", `probe ${BBB}`]);
});

test("an event the season's event list dates as settled is read through the index; one it dates unsettled at its live copy", async () => {
  const w = world();
  w.index.set("events/2027", { events: [aaa(1).event, bbb(1).event] });
  w.index.set(BBB, bbb(1));
  w.live.set(AAA, aaa(1));
  await w.store.readFreshOrSettled("events/2027", seasonEventsFreshness);
  await w.store.readFreshOrSettled(BBB, eventFresh);
  await w.store.readFreshOrSettled(AAA, eventFresh);
  assert.deepEqual(w.calls, ["read events/2027", `read ${BBB}`, `live ${AAA}`]);
  // An event's own dates outrank its season's windows.
  const v = world();
  v.live.set(PART0, part0(["2027bbb"])); // open season
  v.index.set("events/2027", { events: [bbb(1).event] });
  v.index.set(BBB, bbb(1));
  await v.store.readFreshOrSettled(PART0, own());
  await v.store.readFreshOrSettled("events/2027", seasonEventsFreshness);
  await v.store.readFreshOrSettled(BBB, eventFresh);
  assert.deepEqual(v.calls, [`live ${PART0}`, "read events/2027", `read ${BBB}`]);
});

test("a season part's event windows decide each event exactly: unsettled at its live copy, settled through the index", async () => {
  // An open season (OPEN contains T0): the part's per-event windows outrank its season
  // windows, so the settled event costs one request, no 404 and no stage.
  const AAA_W = [Date.UTC(2027, 2, 5) - 14 * H, Date.UTC(2027, 2, 7) + 84 * H];
  const BBB_W = [Date.UTC(2027, 1, 1) - 14 * H, Date.UTC(2027, 1, 3) + 84 * H];
  const w = world();
  w.live.set(PART0, { ...part0(["2027aaa", "2027bbb", "2027ccc"]), event_windows: { "2027aaa": AAA_W, "2027bbb": BBB_W } });
  w.live.set(AAA, aaa(1));
  w.index.set(BBB, bbb(1));
  await w.store.readFreshOrSettled(PART0, own());
  await w.store.readFreshOrSettled(AAA, eventFresh);
  await w.store.readFreshOrSettled(BBB, eventFresh);
  // An event the rows name with no window (no valid dates) is fresh by the rule.
  await w.store.readFreshOrSettled("event/2027ccc", eventFresh);
  assert.deepEqual(w.calls, [`live ${PART0}`, `live ${AAA}`, `read ${BBB}`, "live event/2027ccc", "read event/2027ccc"]);
});

test("readNow reads the network and never serves a stored copy", async () => {
  // A stale stored team/{n} must not answer a question about now (past-season page).
  const w = world({ idb: new Map([["v7_team/254", rec(teamFile(), T0 - 400 * H)]]) });
  assert.deepEqual(await w.store.readNow("team/254"), { status: "missing", path: "team/254" });
  w.index.set("team/254", teamFile(2));
  assert.deepEqual(await w.store.readNow("team/254"), { status: "ok", data: teamFile(2) });
  assert.deepEqual(w.calls, ["read team/254", "read team/254"]);
});

test("a hint without a stored copy reads the network", async () => {
  const local = new Map([[`${HINT}${AAA}`, String(T0 + 50_000)]]);
  const w = world({ local });
  w.live.set(AAA, aaa(1));
  assert.deepEqual(await w.store.readFreshOrSettled(AAA, eventFresh), { status: "ok", data: aaa(1) });
  assert.ok(w.calls.includes(`probe ${AAA}`));
});

test("no localStorage", async () => {
  const w = world({ noLocal: true });
  w.live.set(AAA, aaa(1));
  assert.deepEqual(await w.store.readFreshOrSettled(AAA, eventFresh), { status: "ok", data: aaa(1) });
  await tick();
  assert.deepEqual(w.idb.get(`v7_${AAA}`), rec(aaa(1), T0, null));
  // A localStorage that throws on every write is the same.
  const t = world();
  t.live.set(AAA, aaa(1));
  const throwing = makeStore({
    reader: { read: async (p) => ({ status: "missing", path: p }), readLive: async () => ({ status: "ok", data: aaa(1) }), readProbe: async () => ({ result: { status: "ok", data: aaa(1) }, address: null }), manifest: async () => null, prefetch: async () => {} },
    store: { get: async () => undefined, set: async () => {}, del: async () => {}, keys: async () => [] },
    hints: () => ({ setItem: () => { throw new Error("QuotaExceededError"); } }),
    now: () => T0,
    currYear: CURR,
    idle: () => {},
    timer: () => {},
    storeSilent: () => {},
    readThrew: (e) => {
      throw e;
    },
  });
  assert.deepEqual(await throwing.readFreshOrSettled(AAA, eventFresh), { status: "ok", data: aaa(1) });
});

test("a rejected early read serves the stored copy", async () => {
  const w = world({ idb: new Map([[`v7_${AAA}`, rec(aaa(1), T0 - 10 * 60_000)]]) });
  w.live.set(AAA, new Error("offline"));
  w.index.set(AAA, new Error("offline"));
  assert.deepEqual(await w.store.readFreshOrSettled(AAA, eventFresh), {
    status: "ok",
    data: aaa(1),
    storedAt: T0 - 10 * 60_000,
  });
});

test("a stored copy served after a failed read carries its time", async () => {
  const fetchedAt = T0 - 10 * 60_000;
  const w = world({ idb: new Map([[`v7_${AAA}`, { data: aaa(1), fetchedAt, checkedAt: T0 - 5 * 60_000 }]]) });
  w.live.set(AAA, new Error("offline"));
  w.index.set(AAA, new Error("offline"));
  assert.deepEqual(await w.store.readFreshOrSettled(AAA, eventFresh), {
    status: "ok",
    data: aaa(1),
    storedAt: fetchedAt,
  });
  // A copy drawn because it is current, and a copy from the network, carry no time.
  const s = world({ idb: new Map([[`v7_${AAA}`, rec(aaa(1), T0 - 30_000)]]) });
  assert.deepEqual(await s.store.readFreshOrSettled(AAA, eventFresh), { status: "ok", data: aaa(1) });
  const n = world();
  n.live.set(AAA, aaa(2));
  assert.deepEqual(await n.store.readFreshOrSettled(AAA, eventFresh), { status: "ok", data: aaa(2) });
});

test("such a file without windows is missing", async () => {
  // A live season's season-wide files (season parts, the season list, the top-100 file,
  // the home files) carry their windows (F6.3); one without them is missing data.
  const bare = { ...part0([]) };
  delete bare.unsettled;
  for (const freshness of [OWN_WINDOWS, seasonPartFreshness]) {
    const w = world();
    w.live.set(PART0, bare);
    assert.deepEqual(await w.store.readFreshOrSettled(PART0, freshness), {
      status: "missing",
      path: PART0,
      httpStatus: 200,
    });
    assert.deepEqual(w.sets, [], "a file without windows is not stored");
  }
  // A stored copy without windows is never drawn: neither as current nor after a failed read.
  const held = world({ idb: new Map([[`v7_${PART0}`, rec(bare, T0 - 1_000)]]) });
  held.live.set(PART0, part0([], 2));
  assert.equal((await held.store.readFreshOrSettled(PART0, OWN_WINDOWS)).data.n, 2);
  assert.deepEqual(held.calls, [`live ${PART0}`]);
  const offline = world({ idb: new Map([[`v7_${PART0}`, rec(bare, T0 - 1_000)]]) });
  offline.live.set(PART0, new Error("offline"));
  offline.index.set(PART0, new Error("offline"));
  assert.deepEqual(await offline.store.readFreshOrSettled(PART0, OWN_WINDOWS), {
    status: "missing",
    path: PART0,
  });
  // A season's event list without its events cannot date them: missing too.
  const list = world();
  list.index.set("events/2027", { year: { year: 2027 } });
  assert.deepEqual(await list.store.readFreshOrSettled("events/2027", seasonEventsFreshness), {
    status: "missing",
    path: "events/2027",
    httpStatus: 200,
  });
});

test("an event without valid dates is read fresh", async () => {
  // A bad date fails a health check at the writer (F6.3); the page reads such an event
  // as fresh, so it is asked again after its minute.
  for (const [start, end] of [[undefined, "2027-03-07"], ["2027-02-30", "2027-03-07"], ["2027-03-05", "soon"]]) {
    const file = eventFile("2027aaa", start, end, 1);
    assert.equal(isFresh(windowsOf(eventFreshness, file), T0 + 1_000 * H), true);
    const w = world({ idb: new Map([[`v7_${AAA}`, rec(file, T0 - 61_000)]]) });
    w.live.set(AAA, eventFile("2027aaa", start, end, 2));
    w.live.set(SF, figuresFile(1));
    assert.equal((await w.store.readFreshOrSettled(AAA, eventFreshness)).data.n, 2);
    // Its season figures file with it, at the same address.
    assert.deepEqual(w.calls, [`live ${AAA}`, `live ${SF}`]);
  }
});

test("a fixed-address file whose no-cache read fails is not read again from the browser's cache", async () => {
  const OWN = { kind: "own", windows: (d) => d.unsettled ?? null };
  const home = { unsettled: OPEN, n: 1 };
  const w = world();
  w.index.set("home/live", { ...home, n: 0 }); // what the browser's own cache would answer
  assert.deepEqual(await w.store.readFreshOrSettled("home/live", OWN), { status: "missing", path: "home/live" });
  assert.deepEqual(w.calls, ["live home/live"]);
  // With a stored copy, the copy is served and the next read asks again.
  const s = world({ idb: new Map([["v7_home/live", rec(home, T0 - 61_000)]]) });
  s.index.set("home/live", { ...home, n: 0 });
  assert.deepEqual(await s.store.readFreshOrSettled("home/live", OWN), {
    status: "ok",
    data: home,
    storedAt: T0 - 61_000,
  });
  assert.deepEqual(s.calls, ["live home/live"]);
  assert.deepEqual(s.idb.get("v7_home/live"), rec(home, T0 - 61_000));
});

test("a failed read with no copy is missing", async () => {
  const w = world();
  assert.deepEqual(await w.store.readFreshOrSettled(AAA, eventFresh), { status: "missing", path: AAA });
  assert.deepEqual(await w.store.readFreshOrSettled("teams/all", SETTLED), { status: "missing", path: "teams/all" });
  // A failure is not kept: the next read asks again.
  w.index.set("teams/all", [1]);
  assert.deepEqual(await w.store.readFreshOrSettled("teams/all", SETTLED), { status: "ok", data: [1] });
});

test("the store write is not awaited", async () => {
  const w = world({ setNever: true });
  w.live.set(AAA, aaa(1));
  assert.deepEqual(await w.store.readFreshOrSettled(AAA, eventFresh), { status: "ok", data: aaa(1) });
  assert.deepEqual(w.sets, [`v7_${AAA}`]);
});

test("v6 entries are deleted once, at the first idle moment", async () => {
  const idb = new Map([
    ["v6_event/2026casj", 1],
    ["v6_event/2026casj_expiry", 2],
    [`v7_${BBB}`, rec(bbb(1), T0 - 30_000)],
  ]);
  const w = world({ idb });
  await w.store.readFreshOrSettled(BBB, eventFresh);
  assert.ok(idb.has("v6_event/2026casj"), "nothing is deleted before the idle moment");
  await w.flushIdle();
  assert.deepEqual([...idb.keys()], [`v7_${BBB}`]);
  await w.store.readFreshOrSettled("teams/all", SETTLED);
  await w.flushIdle();
  assert.deepEqual(w.dels, ["v6_event/2026casj", "v6_event/2026casj_expiry"]);
});

// The designed degradations of the browser's storage (requirements, "The browser's own
// storage and the prefetch"): each failure costs speed or a later visit's copy, never the
// data this read gets.

test("old store entries that cannot be deleted stay for a later visit and change no read", async () => {
  const idb = new Map([["v6_event/2026casj", 1]]);
  const w = world({ idb, faults: ["keys"] });
  w.live.set(AAA, aaa(1));
  assert.deepEqual(await w.store.readFreshOrSettled(AAA, eventFresh), { status: "ok", data: aaa(1) });
  await w.flushIdle();
  assert.ok(idb.has("v6_event/2026casj"));
  assert.deepEqual(w.dels, []);
});

test("a store that cannot be read: the network read and its result, as with an empty store", async () => {
  const held = new Map([[`v7_${AAA}`, rec(aaa(1), T0 - 30_000)]]);
  const w = world({ idb: held, faults: ["get"] });
  w.live.set(AAA, aaa(2));
  const empty = world();
  empty.live.set(AAA, aaa(2));
  const r = await w.store.readFreshOrSettled(AAA, eventFresh);
  assert.deepEqual(r, await empty.store.readFreshOrSettled(AAA, eventFresh));
  assert.deepEqual(r, { status: "ok", data: aaa(2) });
  assert.deepEqual(w.calls, empty.calls);
});

// The race of the store and the network (F15.3). A page read asks the store first; when the
// store has not answered within STORE_HEAD_START_MS the network read starts too, and the
// first usable answer wins. The store-silent report goes out when the store has not
// answered within STORE_SILENT_MS, saying how the read ended.
const TOP26 = "team_years/2026.limit=100.metric=epa";
const top26 = (n = 1) => ({ team_years: [{ team: 254 }], year: 2026, unsettled: [[T0 - 400 * H, T0 - 300 * H]], n });

test("a store that answers inside the head start: its current copy is drawn and no network request starts", async () => {
  const w = world({ idb: new Map([[`v7_${BBB}`, rec(bbb(1), T0 - H)]]) });
  const release = w.holdStore();
  let result = null;
  const read = w.store.readFreshOrSettled(BBB, eventFresh).then((r) => (result = r));
  await w.advance(storeHeadStartMs(BBB) - 1);
  assert.equal(result, null);
  release();
  await read;
  assert.deepEqual(result, { status: "ok", data: bbb(1) });
  await w.advance(STORE_SILENT_MS);
  assert.deepEqual(w.calls, []);
  assert.deepEqual(w.silent, []);
  // The store's timers are cancelled when it answers: none is left to run.
  assert.deepEqual(w.pending(), []);
});

test("a store slower than the head start: the network read starts, its answer wins and is kept", async () => {
  const w = world({ idb: new Map([[`v7_${TOP26}`, rec(top26(1), T0 - H)]]) });
  w.index.set(TOP26, top26(2));
  const release = w.holdStore();
  let result = null;
  const read = w.store.readFreshOrSettled(TOP26, SEASON_FILE).then((r) => (result = r));
  await w.advance(STORE_HEAD_START_MS - 1);
  assert.deepEqual(w.calls, [], "no request inside the head start");
  await w.advance(1);
  await read;
  assert.deepEqual(w.calls, [`read ${TOP26}`]);
  assert.deepEqual(result, { status: "ok", data: top26(2) });
  assert.deepEqual(w.idb.get(`v7_${TOP26}`).data, top26(2));
  // The store answers later with its own (older) copy: nothing changes.
  release();
  await w.advance(STORE_SILENT_MS);
  assert.deepEqual(await w.store.readFreshOrSettled(TOP26, SEASON_FILE), { status: "ok", data: top26(2) });
  assert.deepEqual(w.calls, [`read ${TOP26}`]);
  assert.deepEqual(w.idb.get(`v7_${TOP26}`).data, top26(2));
  assert.deepEqual(w.silent, []);
});

test("the head start follows the kind of file: the large stored kinds wait longer, every other file 20 ms", () => {
  assert.equal(STORE_HEAD_START_MS, 20);
  for (const p of ["team_years/2026", "team_years/2002", "team_years/2027"]) {
    assert.equal(storeHeadStartMs(p), STORE_HEAD_START_SEASON_LIST_MS, p);
  }
  const large = [
    "event/2026arc",
    "event/2027aaa",
    "noteworthy_matches/2026",
    "records/2026/teams_full",
    "records/all/teams_full",
  ];
  const small = [
    "team_years/2026.limit=100.metric=epa",
    "team_years/2027.part=0",
    "teams/all",
    "events/all",
    "events/2026",
    "team_to_events",
    "team_to_events/2026",
    "event_places/2026",
    "team/254",
    "team/254/2026",
    "records/2026/teams",
    "records/2026/matches",
    "records/2026/holders",
    "records/2026/regions",
    "records/all/teams",
    "home/listing",
    "home/live",
    "upcoming_matches.limit=20.metric=predicted_time",
  ];
  for (const p of large) assert.equal(storeHeadStartMs(p), STORE_HEAD_START_LARGE_MS, p);
  for (const p of small) assert.equal(storeHeadStartMs(p), STORE_HEAD_START_MS, p);
  assert.ok(STORE_HEAD_START_SEASON_LIST_MS > STORE_HEAD_START_LARGE_MS);
  assert.ok(STORE_HEAD_START_LARGE_MS > STORE_HEAD_START_MS);
});

test("a season list whose store answers inside its longer head start: drawn, and no duplicate download starts", async () => {
  const TY26 = "team_years/2026";
  const w = world({ idb: new Map([[`v7_${TY26}`, rec(top26(1), T0 - H)]]) });
  w.index.set(TY26, top26(2));
  const release = w.holdStore();
  let result = null;
  const read = w.store.readFreshOrSettled(TY26, SEASON_FILE).then((r) => (result = r));
  await w.advance(STORE_HEAD_START_SEASON_LIST_MS - 1);
  assert.deepEqual(w.calls, [], "past the small files' head start, still inside the season list's");
  release();
  await read;
  assert.deepEqual(result, { status: "ok", data: top26(1) });
  await w.advance(STORE_SILENT_MS);
  assert.deepEqual(w.calls, []);
  assert.deepEqual(w.pending(), []);
});

test("a large file still inside its head start does not end a small file's: each look keeps its own", async () => {
  const TY26 = "team_years/2026";
  const w = world({ faults: ["getNever"] });
  w.index.set(TY26, top26(2));
  w.index.set(TOP26, top26(3));
  const large = w.store.readFreshOrSettled(TY26, SEASON_FILE);
  await w.advance(STORE_HEAD_START_MS);
  const small = w.store.readFreshOrSettled(TOP26, SEASON_FILE);
  await w.advance(STORE_HEAD_START_MS - 1);
  assert.deepEqual(w.calls, [], "neither look is past its head start");
  await w.advance(1);
  assert.deepEqual(w.calls, [`read ${TOP26}`]);
  // The small look is now past its head start unanswered; the large look, started before
  // it, keeps the head start it started with (a new look would skip its own).
  await w.advance(STORE_HEAD_START_SEASON_LIST_MS - 2 * STORE_HEAD_START_MS - 1);
  assert.deepEqual(w.calls, [`read ${TOP26}`]);
  await w.advance(1);
  assert.deepEqual(w.calls.sort(), [`read ${TOP26}`, `read ${TY26}`].sort());
  assert.deepEqual(await large, { status: "ok", data: top26(2) });
  assert.deepEqual(await small, { status: "ok", data: top26(3) });
});

// The blank second load (Tue 12-15 18:20 PT): the Teams page's stored copy is settled, so the
// head script sends nothing and the page's read asks the store first. A store that never
// answered left the read pending for ever: no request, no data, no status line.
test("a store that does not answer: the page has its data from the network after the head start, and the silent store is reported", async () => {
  const w = world({ idb: new Map([[`v7_${TOP26}`, rec(top26(1), T0 - H)]]), faults: ["getNever"] });
  w.index.set(TOP26, top26(2));
  let result = null;
  const read = w.store.readFreshOrSettled(TOP26, SEASON_FILE).then((r) => (result = r));
  await w.advance(STORE_HEAD_START_MS);
  await read;
  assert.deepEqual(result, { status: "ok", data: top26(2) });
  assert.deepEqual(w.calls, [`read ${TOP26}`]);
  assert.deepEqual(w.silent, [], "reported only once the store has been silent for STORE_SILENT_MS");
  await w.advance(STORE_SILENT_MS);
  assert.deepEqual(w.silent, [{ path: TOP26, waitedMs: STORE_SILENT_MS, outcome: "data", read: "page" }]);
});

test("a store that throws: the network read starts at once, as with an empty store, and nothing is reported", async () => {
  const w = world({ idb: new Map([[`v7_${BBB}`, rec(bbb(1), T0 - H)]]), faults: ["get"] });
  w.index.set(BBB, bbb(2));
  assert.deepEqual(await w.store.readFreshOrSettled(BBB, eventFresh), { status: "ok", data: bbb(2) });
  assert.equal(w.pending().length, 0);
  await w.advance(STORE_SILENT_MS);
  assert.deepEqual(w.silent, []);
});

test("every page read ends in data or a status line: a network that fails while the store is silent ends in the status line at STORE_SILENT_MS", async () => {
  // A store that never answers and a data address that answers nothing (the browser ends
  // such a fetch: a rejection). The read waits for the store until it is silent, since a
  // stored copy would answer it; then it ends in the status line's result, reported so.
  const w = world({ faults: ["getNever"] });
  w.index.set(BBB, new Error("Failed to fetch"));
  let result = null;
  const read = w.store.readFreshOrSettled(BBB, eventFresh).then((r) => (result = r));
  await w.advance(storeHeadStartMs(BBB));
  // The page holds nothing it could judge the event by: it is probed.
  assert.deepEqual(w.calls, [`probe ${BBB}`]);
  assert.equal(result, null);
  await w.advance(STORE_SILENT_MS - storeHeadStartMs(BBB));
  await read;
  assert.deepEqual(result, { status: "missing", path: BBB });
  assert.deepEqual(w.silent, [{ path: BBB, waitedMs: STORE_SILENT_MS, outcome: "status-line", read: "page" }]);
});

test("a network that fails before a slow store answers: the store's copy is served with its time", async () => {
  const w = world({ idb: new Map([[`v7_${AAA}`, rec(aaa(1), T0 - 5 * 60_000)]]) });
  w.live.set(AAA, new Error("Failed to fetch"));
  w.index.set(AAA, new Error("Failed to fetch"));
  const release = w.holdStore();
  let result = null;
  const read = w.store.readFreshOrSettled(AAA, eventFresh).then((r) => (result = r));
  await w.advance(storeHeadStartMs(AAA));
  assert.equal(result, null, "the failed read waits for the store");
  release();
  await read;
  assert.deepEqual(result, { status: "ok", data: aaa(1), storedAt: T0 - 5 * 60_000 });
  await w.advance(STORE_SILENT_MS);
  assert.deepEqual(w.silent, []);
});

test("a slow store that answers a stale copy while the network read is on its way: the network's answer is the page's", async () => {
  // An expired fresh copy: the existing rule does not draw it, whenever it arrives.
  const w = world({ idb: new Map([[`v7_${AAA}`, rec(aaa(1), T0 - 61_000)]]) });
  w.index.set(AAA, aaa(2));
  const release = w.holdStore();
  const releaseNet = w.hold(`probe ${AAA}`);
  let result = null;
  const read = w.store.readFreshOrSettled(AAA, eventFresh).then((r) => (result = r));
  await w.advance(storeHeadStartMs(AAA));
  // The page held nothing it could judge the event by when the network read started.
  assert.deepEqual(w.calls, [`probe ${AAA}`]);
  release();
  await tick();
  await tick();
  assert.equal(result, null, "the stale copy is not drawn");
  releaseNet();
  await read;
  assert.deepEqual(result, { status: "ok", data: aaa(2) });
});

test("a slow store that answers a current copy before the network: drawn once; the network's later answer is kept, never drawn", async () => {
  const w = world({ idb: new Map([[`v7_${TOP26}`, rec(top26(1), T0 - H)]]) });
  w.index.set(TOP26, top26(2));
  const release = w.holdStore();
  const releaseNet = w.hold(`read ${TOP26}`);
  const results = [];
  const read = w.store.readFreshOrSettled(TOP26, SEASON_FILE).then((r) => results.push(r));
  await w.advance(STORE_HEAD_START_MS);
  assert.deepEqual(w.calls, [`read ${TOP26}`]);
  release();
  await read;
  assert.deepEqual(results, [{ status: "ok", data: top26(1) }]);
  releaseNet();
  await w.advance(STORE_SILENT_MS);
  // The page keeps what it drew; the store holds the newer copy for the next load.
  assert.deepEqual(await w.store.readFreshOrSettled(TOP26, SEASON_FILE), { status: "ok", data: top26(1) });
  assert.deepEqual(w.idb.get(`v7_${TOP26}`).data, top26(2));
  assert.deepEqual(w.calls, [`read ${TOP26}`]);
  assert.equal(results.length, 1);
});

test("an intent read past a silent store is reported as one", async () => {
  const w = world({ faults: ["getNever"] });
  w.index.set(BBB, bbb(1));
  await w.advance(0);
  const read = w.store.readFreshOrSettled(BBB, eventFresh, { intent: true });
  await w.advance(STORE_SILENT_MS);
  assert.deepEqual(await read, { status: "ok", data: bbb(1) });
  assert.deepEqual(w.silent, [{ path: BBB, waitedMs: STORE_SILENT_MS, outcome: "data", read: "intent" }]);
});

test("head starts never add up: with a silent store the current-season team page asks the network after one head start", async () => {
  const w = world({ faults: ["getNever"] });
  w.live.set(PART0, part0(["2027aaa", "2027bbb"]));
  w.live.set(AAA, aaa(1));
  w.index.set(BBB, bbb(1));
  w.index.set("team/254", teamFile());
  let result = null;
  const p = readCurrentTeamYear(254, CURR, teamDeps(w.store)).then((r) => (result = r));
  // The peek of the held season part waits one head start; the reads after it start at once,
  // and so do the event reads once the part arrives: no further head start.
  await w.advance(STORE_HEAD_START_MS);
  await p;
  assert.equal(result.status, "ok");
  assert.deepEqual(result.data.team_events.map((e) => e.event), ["2027aaa", "2027bbb"]);
  for (const c of ["read team/254", `live ${PART0}`, `live ${AAA}`]) assert.ok(w.calls.includes(c), w.calls.join());
  assert.deepEqual(w.silent, []);
  // Each page read past the silent store is reported (the collector sends one a day); the
  // peek is not a page read; the season figures file read with the event files is.
  await w.advance(STORE_SILENT_MS);
  assert.deepEqual(w.silent.map((s) => s.path).sort(), [AAA, BBB, "team/254", PART0, SF].sort());
});

test("peekStored with a slow store answers nothing after the head start, and reports nothing", async () => {
  const w = world({ idb: new Map([[`v7_${PART0}`, rec(part0([]), T0)]]), faults: ["getNever"] });
  let peek;
  const p = w.store.peekStored(PART0).then((r) => (peek = r));
  await w.advance(STORE_HEAD_START_MS);
  await p;
  assert.equal(peek, null);
  await w.advance(STORE_SILENT_MS);
  assert.deepEqual(w.silent, []);
});

test("the idle set with a silent store loads nothing and reports nothing", async () => {
  // A store that does not answer is not taken as an empty one: the idle set must not turn a
  // slow store into a download of every file. The page that needs a file reads it.
  const w = world({ faults: ["getNever"] });
  w.index.set(BBB, bbb(1));
  const head = w.store.headStart(BBB, eventFresh);
  await w.advance(STORE_SILENT_MS);
  await head;
  assert.deepEqual(w.calls, []);
  assert.deepEqual(w.silent, []);
});

test("the idle set waits for a slow store: a current copy loads nothing, no copy loads the file", async () => {
  const w = world({ idb: new Map([[`v7_${BBB}`, rec(bbb(1), T0 - H)]]) });
  const release = w.holdStore();
  const held = w.store.headStart(BBB, eventFresh);
  const absent = w.store.headStart(AAA, eventFresh);
  await w.advance(STORE_SILENT_MS - 1);
  assert.deepEqual(w.calls, []);
  release();
  await Promise.all([held, absent]);
  assert.deepEqual(w.calls, [`prefetch ${AAA}`]);
});

test("a read that throws ends in the missing result, and the error is reported", async () => {
  // A stored copy whose windows are not pairs makes the rule throw: before, the read's
  // promise rejected and the page that awaited it stayed on "Loading" with no status line.
  const TOP24 = "team_years/2024.limit=100.metric=epa";
  const w = world({ idb: new Map([[`v7_${TOP24}`, rec({ team_years: [], unsettled: [5] }, T0 - H)]]) });
  const r = await w.store.readFreshOrSettled(TOP24, SEASON_FILE);
  assert.deepEqual(r, { status: "missing", path: TOP24 });
  assert.equal(w.threw.length, 1);
  assert.ok(w.threw[0] instanceof TypeError, String(w.threw[0]));
  // Not kept: the next read tries again.
  w.idb.delete(`v7_${TOP24}`);
  w.index.set(TOP24, { team_years: [], unsettled: [] });
  assert.equal((await w.store.readFreshOrSettled(TOP24, SEASON_FILE)).status, "ok");
});

test("a store that refuses a write at once: the read's result is unchanged and the hint is written", async () => {
  const w = world({ faults: ["setNow"] });
  w.live.set(AAA, aaa(1));
  assert.deepEqual(await w.store.readFreshOrSettled(AAA, eventFresh), { status: "ok", data: aaa(1) });
  await tick();
  assert.equal(w.idb.has(`v7_${AAA}`), false);
  assert.equal(w.local.get(`${HINT}${AAA}`), String(T0 + 60_000));
});

test("a store that refuses a write later: the read's result is unchanged and a console line says so", async () => {
  const w = world({ faults: ["setLater"] });
  w.live.set(AAA, aaa(1));
  assert.deepEqual(await w.store.readFreshOrSettled(AAA, eventFresh), { status: "ok", data: aaa(1) });
  await tick();
  assert.equal(w.idb.has(`v7_${AAA}`), false);
  assert.deepEqual(w.logs.filter((l) => l.startsWith("Error setting")).length, 1);
});

test("a localStorage that throws on a hint's write: the read's result is unchanged and the copy is kept", async () => {
  const w = world({ faults: ["hint"] });
  w.live.set(AAA, aaa(1));
  assert.deepEqual(await w.store.readFreshOrSettled(AAA, eventFresh), { status: "ok", data: aaa(1) });
  await tick();
  assert.deepEqual(w.idb.get(`v7_${AAA}`), rec(aaa(1), T0, null));
  assert.equal(w.local.size, 0);
});

test("a prefetch that fails before the network resolves, and the later read asks again", async () => {
  const w = world();
  w.index.set("team_years/2026", { n: 1 });
  const failing = makeStore({
    reader: {
      readWithAddress: async (p) => ({ result: { status: "ok", data: w.index.get(p) }, address: `${p}@1` }),
      resolve: async () => null,
      readLive: async (p) => ({ status: "missing", path: p }),
      readProbe: async (p) => ({ result: { status: "missing", path: p }, address: null }),
      manifest: async () => null,
      prefetch: async () => {
        throw new TypeError("Failed to fetch the index");
      },
    },
    store: { get: async () => undefined, set: async () => {}, del: async () => {}, keys: async () => [] },
    hints: () => null,
    now: () => T0,
    currYear: CURR,
    idle: () => {},
    timer: () => {},
    storeSilent: () => {},
    readThrew: (e) => {
      throw e;
    },
  });
  assert.equal(await failing.prefetchFile("team_years/2026"), undefined);
  assert.deepEqual(await failing.readFreshOrSettled("team_years/2026", SETTLED), { status: "ok", data: { n: 1 } });
});

test("peekStored gives the stored copy of any age; prefetchFile is the reader's prefetch", async () => {
  const w = world({ idb: new Map([[`v7_${AAA}`, rec(aaa(1), 5)]]) });
  assert.deepEqual(await w.store.peekStored(AAA), { data: aaa(1), fetchedAt: 5 });
  assert.equal(await w.store.peekStored(BBB), null);
  await w.store.prefetchFile("team_years/2027");
  assert.deepEqual(w.calls, ["prefetch team_years/2027"]);
});

test("a season-wide file is fresh inside its own windows", async () => {
  const w = world({ idb: new Map([[`v7_${PART0}`, rec(part0([]), T0 - 61_000)]]) });
  w.live.set(PART0, part0([], 2));
  assert.equal((await w.store.readFreshOrSettled(PART0, own())).data.n, 2);
  assert.deepEqual(w.calls, [`live ${PART0}`]);
});

test("two reads of one file make one request: at the same moment, and later while it is current", async () => {
  const w = world();
  w.live.set(AAA, aaa(1));
  const [a, b] = await Promise.all([
    w.store.readFreshOrSettled(AAA, eventFresh),
    w.store.readFreshOrSettled(AAA, eventFresh),
  ]);
  assert.deepEqual(a, b);
  w.clock.t += 30_000;
  assert.deepEqual(await w.store.readFreshOrSettled(AAA, eventFresh), a);
  assert.equal(w.calls.filter((c) => c === `probe ${AAA}`).length, 1);
});

test("a season's event list is fresh while one of its events is unsettled, settled otherwise", () => {
  const list = (events) => ({ year: { year: 2027 }, events });
  const during = list([aaa(1).event, bbb(1).event]);
  const after = list([bbb(1).event]);
  assert.equal(isFresh(windowsOf(seasonEventsFreshness, during), T0), true);
  assert.equal(isFresh(windowsOf(seasonEventsFreshness, after), T0), false);
  // An event without dates is left out, as in a file's `unsettled` field.
  assert.equal(isFresh(windowsOf(seasonEventsFreshness, list([{ key: "x" }])), T0), false);
});

// The live seasons' own windows (F6.3), at the rollover rehearsal's three dates
// (backend/tests/test_rollover_rehearsal.py): in season (Sat 2026-03-21, 2026 current), the
// trailing window open (Sun 2026-11-01, 2027 current, 2026 trailing) and after it closed
// (Tue 2027-01-05, 2026 past). The index's trailing_year names the live trailing season.
const IN_SEASON = { currYear: 2026, at: Date.UTC(2026, 2, 21, 18), manifest: { schema: 2, trailing_year: 2025 } };
const TRAILING_OPEN = { currYear: 2027, at: Date.UTC(2026, 10, 1, 18), manifest: { schema: 2, trailing_year: 2026 } };
const AFTER_CLOSE = { currYear: 2027, at: Date.UTC(2027, 0, 5, 18), manifest: { schema: 2, trailing_year: null } };
// 2026's regional (closed in March) and an offseason event open on 11-01.
const REGIONAL = eventWindow("2026-03-20", "2026-03-22");
const OFFSEASON = eventWindow("2026-10-31", "2026-11-01");
const TY = "team/254/2026";
const TOP_2026 = "team_years/2026.limit=100.metric=epa";
const teamYear = (unsettled, n = 1) => ({
  team: { team: 254 },
  team_year: { team: 254, year: 2026, epa: n },
  team_events: [],
  matches: [],
  team_matches: [],
  ...(unsettled === undefined ? {} : { unsettled }),
});

test("every season's files are judged by the one rule: their own windows, settled when the index names their season past", async () => {
  for (const path of [TY, TOP_2026, "noteworthy_matches/2026", "team_years/2026"]) {
    // In season: the current season's file inside its window is fresh.
    const live = world(IN_SEASON);
    live.index.set(path, teamYear([REGIONAL]));
    live.live.set(path, teamYear([REGIONAL]));
    assert.equal((await live.store.readFreshOrSettled(path, SEASON_FILE)).status, "ok", path);
    live.clock.t += 61_000;
    live.index.set(path, teamYear([REGIONAL], 2));
    live.live.set(path, teamYear([REGIONAL], 2));
    assert.equal((await live.store.readFreshOrSettled(path, SEASON_FILE)).data.team_year.epa, 2, path);
    // A live season's file without windows is missing data, at every date it is live.
    for (const date of [IN_SEASON, TRAILING_OPEN]) {
      const bare = world(date);
      bare.index.set(path, teamYear(undefined));
      bare.live.set(path, teamYear(undefined));
      assert.deepEqual(await bare.store.readFreshOrSettled(path, SEASON_FILE), {
        status: "missing",
        path,
        httpStatus: 200,
      });
      assert.deepEqual(bare.sets, [], "a file without windows is not stored");
    }
  }
});

test("another season's Events order files: read at their own address, judged by their windows while live, settled once past", async () => {
  const file = (unsettled) => ({ places: { "2026casj": [37.33, -121.89] }, ...(unsettled === undefined ? {} : { unsettled }) });
  for (const path of ["team_to_events/2026", "event_places/2026"]) {
    // The trailing season inside its window: its own windows, read at its own address alone.
    const live = world(TRAILING_OPEN);
    live.live.set(path, file([REGIONAL, OFFSEASON]));
    assert.deepEqual(await live.store.readFreshOrSettled(path, SEASON_FILE), { status: "ok", data: file([REGIONAL, OFFSEASON]) });
    assert.deepEqual(live.calls, [`live ${path}`], path);
    // Without its windows while live: missing data, the status line.
    const bare = world(TRAILING_OPEN);
    bare.live.set(path, file(undefined));
    assert.deepEqual(await bare.store.readFreshOrSettled(path, SEASON_FILE), { status: "missing", path, httpStatus: 200 });
    // Once the season is past: settled, kept with no windows.
    const past = world(AFTER_CLOSE);
    past.live.set(path, file(undefined));
    assert.deepEqual(await past.store.readFreshOrSettled(path, SEASON_FILE), { status: "ok", data: file([]) });
  }
});

test("a trailing team page: drawn at once when its windows are all closed, read fresh while one is open", async () => {
  // A returning visitor whose copy was checked after its last window closed.
  const settled = world({ ...TRAILING_OPEN, idb: new Map([[`v7_${TY}`, rec(teamYear([REGIONAL]), REGIONAL[1] + H)]]) });
  const drawn = await readTeamPage(254, 2026, { currYear: 2027, read: (p, f) => settled.store.readFreshOrSettled(p, f), peek: settled.store.peekStored });
  assert.deepEqual(drawn, { status: "ok", data: teamYear([REGIONAL]) });
  assert.deepEqual(settled.calls, []);
  // An offseason event is open: the copy read two minutes ago is not drawn; one wait, current data.
  const open = world({
    ...TRAILING_OPEN,
    idb: new Map([[`v7_${TY}`, rec(teamYear([REGIONAL, OFFSEASON]), TRAILING_OPEN.at - 120_000)]]),
  });
  open.index.set(TY, teamYear([REGIONAL, OFFSEASON], 2));
  const fresh = await readTeamPage(254, 2026, { currYear: 2027, read: (p, f) => open.store.readFreshOrSettled(p, f), peek: open.store.peekStored });
  assert.equal(fresh.data.team_year.epa, 2);
  assert.deepEqual(open.calls, [`read ${TY}`]);
  await tick();
  assert.equal(open.local.get(`${HINT}${TY}`), String(TRAILING_OPEN.at + 60_000));
  // The same copy once the event's window has closed and it was checked after: drawn at once,
  // and its hint holds until no window lies ahead.
  const later = world({ ...TRAILING_OPEN, at: OFFSEASON[1] + 2 * H, idb: open.idb });
  later.index.set(TY, teamYear([REGIONAL, OFFSEASON], 2));
  assert.deepEqual(await later.store.readFreshOrSettled(TY, SEASON_FILE), { status: "ok", data: teamYear([REGIONAL, OFFSEASON], 2) });
  assert.deepEqual(later.calls, [`read ${TY}`], "checked before the window closed: read once more");
  await tick();
  const next = world({ ...TRAILING_OPEN, at: OFFSEASON[1] + 3 * H, idb: later.idb });
  assert.equal((await next.store.readFreshOrSettled(TY, SEASON_FILE)).data.team_year.epa, 2);
  assert.deepEqual(next.calls, []);
  assert.equal(later.local.get(`${HINT}${TY}`), String(Number.MAX_SAFE_INTEGER));
});

test("the season list and top-100 file follow whatever windows the backend gives them", async () => {
  for (const path of [TOP_2026, "team_years/2026"]) {
    // The trailing season's files with its season events' windows alone (an offseason event
    // changes no byte of them): settled once the regional's closed, drawn at once in November.
    const settled = world({ ...TRAILING_OPEN, idb: new Map([[`v7_${path}`, rec(teamYear([REGIONAL]), REGIONAL[1] + H)]]) });
    assert.equal((await settled.store.readFreshOrSettled(path, SEASON_FILE)).status, "ok", path);
    assert.deepEqual(settled.calls, [], path);
    // The same files with an offseason event's window too: fresh while it is open, so a copy
    // past its minute waits for current data.
    const open = world({
      ...TRAILING_OPEN,
      idb: new Map([[`v7_${path}`, rec(teamYear([REGIONAL, OFFSEASON]), TRAILING_OPEN.at - 61_000)]]),
    });
    open.index.set(path, teamYear([REGIONAL, OFFSEASON], 2));
    assert.equal((await open.store.readFreshOrSettled(path, SEASON_FILE)).data.team_year.epa, 2, path);
    assert.deepEqual(open.calls, [`read ${path}`], path);
  }
  // The current season's files keep every event's windows, offseason ones included: an
  // open offseason event of the current season keeps its top-100 file fresh.
  const autumn = { currYear: 2026, at: OFFSEASON[0] + H, manifest: { schema: 2, trailing_year: null } };
  const curr = world({ ...autumn, idb: new Map([[`v7_${TOP_2026}`, rec(teamYear([REGIONAL, OFFSEASON]), autumn.at - 61_000)]]) });
  curr.live.set(TOP_2026, teamYear([REGIONAL, OFFSEASON], 2));
  curr.index.set(TOP_2026, teamYear([REGIONAL, OFFSEASON], 2));
  assert.equal((await curr.store.readFreshOrSettled(TOP_2026, SEASON_FILE)).data.team_year.epa, 2);
  assert.equal(curr.calls.length, 1);
});

test("a stored trailing copy kept by the code that read the trailing season as settled is not drawn", async () => {
  // Its copy carries no windows: it is read again, and the current file's windows decide.
  const w = world({ ...TRAILING_OPEN, idb: new Map([[`v7_${TOP_2026}`, rec(teamYear(undefined), TRAILING_OPEN.at - 24 * H)]]) });
  w.index.set(TOP_2026, teamYear([REGIONAL], 2));
  assert.equal((await w.store.readFreshOrSettled(TOP_2026, SEASON_FILE)).data.team_year.epa, 2);
  assert.deepEqual(w.calls, [`read ${TOP_2026}`]);
  // While the index names 2026 trailing, a current file without windows is missing data,
  // never answered by the old copy.
  const bare = world({ ...TRAILING_OPEN, idb: new Map([[`v7_${TOP_2026}`, rec(teamYear(undefined), TRAILING_OPEN.at - 24 * H)]]) });
  bare.index.set(TOP_2026, teamYear(undefined, 2));
  assert.deepEqual(await bare.store.readFreshOrSettled(TOP_2026, SEASON_FILE), {
    status: "missing",
    path: TOP_2026,
    httpStatus: 200,
  });
});

test("a past season's file is recorded settled: drawn at once on every later load", async () => {
  for (const [date, path] of [[AFTER_CLOSE, TY], [AFTER_CLOSE, "noteworthy_matches/2026"], [TRAILING_OPEN, "team/254/2024"], [IN_SEASON, "team_years/2024"]]) {
    const w = world(date);
    w.index.set(path, teamYear(undefined));
    assert.deepEqual(await w.store.readFreshOrSettled(path, SEASON_FILE), { status: "ok", data: teamYear([]) }, path);
    assert.deepEqual(w.calls, [`read ${path}`, "manifest"], path);
    await tick();
    assert.deepEqual(w.idb.get(`v7_${path}`), rec(teamYear([]), date.at, w.addressOf(path)));
    assert.equal(w.local.get(`${HINT}${path}`), String(Number.MAX_SAFE_INTEGER));
    const again = world({ ...date, at: date.at + 30 * 24 * H, idb: w.idb });
    assert.deepEqual(await again.store.readFreshOrSettled(path, SEASON_FILE), { status: "ok", data: teamYear([]) });
    assert.deepEqual(again.calls, []);
  }
  // A copy read while 2026 was live keeps its windows after the close: all closed, it is drawn
  // at once, and its background check records the past season's copy, settled.
  const held = new Map([[`v7_${TY}`, rec(teamYear([REGIONAL, OFFSEASON]), Date.UTC(2026, 11, 20), "v2-address")]]);
  const w = world({ ...AFTER_CLOSE, idb: held });
  w.index.set(TY, teamYear(undefined, 3));
  assert.equal((await w.store.readFreshOrSettled(TY, SEASON_FILE)).data.team_year.epa, 1);
  assert.deepEqual(w.calls, []);
  await w.flushIdle();
  assert.deepEqual(w.calls, [`read ${TY}`, "manifest"]);
  assert.deepEqual(w.idb.get(`v7_${TY}`).data, teamYear([], 3));
});

test("an index that cannot be read leaves a file without windows unjudged: missing", async () => {
  const w = world(AFTER_CLOSE);
  w.index.set(TY, teamYear(undefined));
  w.gates.set("manifest", Promise.resolve(null));
  assert.deepEqual(await w.store.readFreshOrSettled(TY, SEASON_FILE), { status: "missing", path: TY, httpStatus: 200 });
});

test("Noteworthy follows its own windows in every season; Upcoming Matches is fresh", async () => {
  const nw = "noteworthy_matches/2026";
  // The trailing season's Noteworthy holds no offseason event: its window closed in March.
  const settled = world({ ...TRAILING_OPEN, idb: new Map([[`v7_${nw}`, rec({ high_score: [], unsettled: [REGIONAL] }, REGIONAL[1])]]) });
  assert.equal((await settled.store.readFreshOrSettled(nw, SEASON_FILE)).status, "ok");
  assert.deepEqual(settled.calls, []);
  // The current season's Noteworthy in its window is fresh.
  const live = world({ ...IN_SEASON, idb: new Map([[`v7_${nw}`, rec({ high_score: [], unsettled: [REGIONAL] }, IN_SEASON.at - 61_000)]]) });
  live.index.set(nw, { high_score: [1], unsettled: [REGIONAL] });
  assert.deepEqual((await live.store.readFreshOrSettled(nw, SEASON_FILE)).data.high_score, [1]);
  assert.deepEqual(live.calls, [`read ${nw}`]);
  assert.equal(isFresh(windowsOf(LIVE_LIST, []), T0), true);
  // A stored live list past its minute is not drawn: the page waits for the network.
  const path = "upcoming_matches.limit=20.metric=predicted_time";
  const w = world({ idb: new Map([[`v7_${path}`, rec([1], T0 - 61_000)]]) });
  w.index.set(path, [2]);
  assert.deepEqual(await w.store.readFreshOrSettled(path, LIVE_LIST), { status: "ok", data: [2] });
  assert.deepEqual(w.calls, [`read ${path}`]);
});

function teamDeps(store) {
  return {
    read: (p, f) => store.readFreshOrSettled(p, f),
    peek: (p) => store.peekStored(p),
    readTeam: (f) => store.readFreshOrSettled("team/254", f),
    rehint: (p, f) => store.rehint(p, f),
  };
}

test("team page: season part, then the event files; index and team file beside them, never in front", async () => {
  const w = world();
  w.live.set(PART0, part0(["2027aaa", "2027bbb"]));
  w.live.set(AAA, aaa(1));
  w.index.set(BBB, bbb(1));
  w.index.set("team/254", teamFile());
  const releaseTeam = w.hold("read team/254");
  const releasePart = w.hold(`live ${PART0}`);
  const p = readCurrentTeamYear(254, CURR, teamDeps(w.store));
  await tick();
  // The season part and the team file start together; no event before the part.
  assert.deepEqual(w.calls, ["read team/254", `live ${PART0}`]);
  releasePart();
  await tick();
  await tick();
  // The event reads start when the part arrives, while the team file is still on its way.
  assert.deepEqual(w.calls.slice(0, 2), ["read team/254", `live ${PART0}`]);
  // The part's windows are open: each event at its live copy only.
  assert.ok(w.calls.includes(`live ${AAA}`), w.calls.join());
  assert.ok(w.calls.includes(`live ${BBB}`), w.calls.join());
  releaseTeam();
  const r = await p;
  assert.equal(r.status, "ok");
  assert.equal(r.data.team.name, "Cheesy Poofs");
  assert.deepEqual(r.data.team_events.map((e) => e.event), ["2027aaa", "2027bbb"]);
  assert.equal(r.data.team_year.team, 254);
});

test("team page: held event files are re-checked with the season part after the minute", async () => {
  const at = T0 - 61_000;
  const w = world({
    idb: new Map([
      [`v7_${PART0}`, rec(part0(["2027aaa"]), at)],
      [`v7_${AAA}`, rec(aaa(1), at)],
      ["v7_team/254", rec(teamFile(), at)],
    ]),
  });
  w.live.set(PART0, part0(["2027aaa", "2027bbb"], 2));
  w.live.set(AAA, aaa(2));
  w.index.set(BBB, bbb(1));
  w.index.set("team/254", teamFile(2));
  const releasePart = w.hold(`live ${PART0}`);
  const p = readCurrentTeamYear(254, CURR, teamDeps(w.store));
  await tick();
  await tick();
  // The held event is asked beside the season part, not after it.
  assert.ok(w.calls.includes(`live ${AAA}`), w.calls.join());
  assert.ok(!w.calls.some((c) => c.includes("2027bbb")));
  releasePart();
  const r = await p;
  assert.equal(r.status, "ok");
  // The event the new row adds is read once the row arrives.
  assert.ok(w.calls.includes(`live ${BBB}`));
  assert.equal(r.data.team_year.epa, 2);
  assert.equal(r.data.team_events.length, 2);
});

test("team page: team/{n}'s hint follows the season part's windows, also when no part was held", async () => {
  // A settled season: the next load draws team/{n} at once by the part's windows, so its
  // hint must say current, or the head script asks for the index the page never uses.
  const w = world();
  w.live.set(PART0, { ...part0(["2027bbb"]), unsettled: SHUT });
  w.index.set(BBB, bbb(1));
  w.index.set("team/254", teamFile());
  const r = await readCurrentTeamYear(254, CURR, teamDeps(w.store));
  assert.equal(r.status, "ok");
  await tick();
  assert.equal(w.local.get(`${HINT}team/254`), String(T0 + 50 * H));
  // An open season: a fresh team file, current for one minute.
  const v = world();
  v.live.set(PART0, part0([]));
  v.index.set("team/254", teamFile());
  await readCurrentTeamYear(254, CURR, teamDeps(v.store));
  await tick();
  assert.equal(v.local.get(`${HINT}team/254`), String(T0 + 60_000));
});

test("past-season team page: the team-year file alone; team/{n} only to explain its absence", async () => {
  const ty = { team: { team: 6631 }, team_year: { team: 6631, year: 2024 } };
  const ok = (data) => Promise.resolve({ status: "ok", data });
  const missing = (path) => Promise.resolve({ status: "missing", path });
  let teamReads = 0;
  const readTeam = (result) => () => {
    teamReads += 1;
    return result;
  };
  // The team-year file holds the team: team/{n} is not read.
  assert.deepEqual(await readPastTeamYear(2024, ok(ty), readTeam(ok({}))), { status: "ok", data: ty });
  assert.equal(teamReads, 0);
  // No team-year file: team/{n} tells "no such season" from a file that should exist.
  const team = { team: { team: 254 }, team_years: [{ year: 2023 }] };
  assert.deepEqual(await readPastTeamYear(2024, missing("team/254/2024"), readTeam(ok(team))), {
    status: "not_found",
  });
  assert.deepEqual(await readPastTeamYear(2023, missing("team/254/2023"), readTeam(ok(team))), {
    status: "missing",
    path: "team/254/2023",
  });
  // team/{n} missing too: the status line, never a guess.
  assert.deepEqual(
    await readPastTeamYear(2024, missing("team/6631/2024"), readTeam(missing("team/6631"))),
    { status: "missing", path: "team/6631" }
  );
  assert.deepEqual(
    await readPastTeamYear(2024, missing("team/1/2024"), readTeam(Promise.resolve({ status: "not_found" }))),
    { status: "not_found" }
  );
  assert.equal(teamReads, 4);
});

test("team/{n} is settled on a past-season team page", async () => {
  const w = world({ idb: new Map([["v7_team/254", rec(teamFile(), T0 - 72 * H)]]) });
  const r = await w.store.readFreshOrSettled("team/254", teamFileFreshness(2024, CURR, null));
  assert.deepEqual(r, { status: "ok", data: teamFile() });
  assert.deepEqual(w.calls, []);
  assert.deepEqual(teamFileFreshness(undefined, CURR, null), SETTLED);
  // On the current-season team page with no season part held, it is fresh.
  assert.deepEqual(teamFileFreshness(CURR, CURR, null), { kind: "given", windows: null });
  assert.deepEqual(teamFileFreshness(CURR, CURR, part0([])), { kind: "given", windows: OPEN });
});

test("team page: an absent row is not_found", async () => {
  const w = world();
  w.live.set("team_years/2027.part=4000", { year: { year: 2027 }, start: 4000, team_years: [], unsettled: OPEN });
  w.index.set("team/4414", teamFile());
  const r = await readCurrentTeamYear(4414, CURR, {
    ...teamDeps(w.store),
    readTeam: (f) => w.store.readFreshOrSettled("team/4414", f),
  });
  assert.deepEqual(r, { status: "not_found" });
});

test("team 10500 reads season part 10000", async () => {
  const w = world();
  const path = "team_years/2027.part=10000";
  w.live.set(path, {
    year: { year: 2027 },
    start: 10000,
    team_years: [{ team: 10500, epa: 1, event_keys: [] }],
    unsettled: OPEN,
  });
  w.index.set("team/10500", { team: { team: 10500 }, team_years: [] });
  const r = await readCurrentTeamYear(10500, CURR, {
    ...teamDeps(w.store),
    readTeam: (f) => w.store.readFreshOrSettled("team/10500", f),
  });
  assert.equal(r.status, "ok");
  assert.ok(w.calls.includes(`live ${path}`));
});

// The real reader over a fake data address, with the handover storage.tsx gives it.
function realReaderWorld(early, idb = new Map(), offline = false, event = aaa(1)) {
  const B = "https://data.test";
  const zip = (o) => {
    const b = deflateSync(Buffer.from(JSON.stringify(o)));
    return b.buffer.slice(b.byteOffset, b.byteOffset + b.byteLength);
  };
  const objects = new Map([
    ["manifest.bin", zip({ schema: 2, blobs: { [AAA]: "v2/event/2027aaa.ab" } })],
    ["live/event/2027aaa.bin", zip(event)],
    ["v2/event/2027aaa.ab.bin", zip(event)],
  ]);
  const sent = [];
  const send = async (url) => {
    sent.push(url);
    if (offline) throw new TypeError("Failed to fetch");
    const body = objects.get(url.slice(B.length + 1));
    return body
      ? { ok: true, status: 200, arrayBuffer: async () => body }
      : { ok: false, status: 404, arrayBuffer: async () => new ArrayBuffer(0) };
  };
  const reader = makeReader({
    fetch: (url, init) => takeEarly(url, init, early) ?? send(url, init),
    bucketUrl: B,
    currYear: CURR,
    inflate: (b) => inflateSync(Buffer.from(b)).toString("utf8"),
    yearFromPath,
    now: () => T0,
    resolvePath,
    digest: digest12,
  });
  const store = makeStore({
    reader,
    store: {
      get: async (k) => idb.get(k),
      set: async (k, v) => void idb.set(k, v),
      del: async (k) => void idb.delete(k),
      keys: async () => [...idb.keys()],
    },
    hints: () => null,
    now: () => T0,
    currYear: CURR,
    idle: () => {},
    timer: () => {},
    storeSilent: () => {},
    readThrew: (e) => {
      throw e;
    },
  });
  return { B, store, sent, early, send };
}

test("each early read is taken once by the reader's fetch", async () => {
  const early = {};
  const w = realReaderWorld(early);
  // What the head script sent for /event/2027aaa with no hint.
  early[`${w.B}/live/event/2027aaa.bin`] = w.send(`${w.B}/live/event/2027aaa.bin`);
  early[`${w.B}/manifest.bin`] = w.send(`${w.B}/manifest.bin`);
  assert.equal(w.sent.length, 2);
  const r = await w.store.readFreshOrSettled(AAA, eventFresh);
  // A file with the old fields (`year`) is drawn from them and needs no digest.
  assert.deepEqual(r, { status: "ok", data: aaa(1) });
  // Both early reads were taken; the reader sent nothing of its own.
  assert.deepEqual(Object.keys(early), []);
  assert.equal(w.sent.length, 2);
  // A later read of the same URL sends its own request.
  const again = await makeReader({
    fetch: (url, init) => takeEarly(url, init, early) ?? w.send(url, init),
    bucketUrl: w.B,
    currYear: CURR,
    inflate: (b) => inflateSync(Buffer.from(b)).toString("utf8"),
    yearFromPath,
    now: () => T0,
    resolvePath,
    digest: digest12,
  }).readLive(AAA);
  assert.equal(again.status, "ok");
  assert.equal(w.sent.length, 3);
  // A request without cache no-cache never takes an early read.
  const e2 = { "https://data.test/x.bin": Promise.resolve(1) };
  assert.equal(takeEarly("https://data.test/x.bin", undefined, e2), undefined);
  assert.equal(Object.keys(e2).length, 1);
});

test("a rejected early read through the real reader serves the stored copy", async () => {
  const early = {};
  const idb = new Map([[`v7_${AAA}`, rec(aaa(0), T0 - 10 * 60_000)]]);
  const w = realReaderWorld(early, idb, true);
  const rejected = Promise.reject(new TypeError("Failed to fetch"));
  rejected.catch(() => {});
  early[`${w.B}/live/event/2027aaa.bin`] = rejected;
  // Offline: the early read rejects, and so does every request the reader sends after it.
  const r = await w.store.readFreshOrSettled(AAA, eventFresh);
  assert.deepEqual(r, { status: "ok", data: aaa(0), storedAt: T0 - 10 * 60_000 });
  assert.deepEqual(Object.keys(early), []);
});

// --- companions: an event file and its season's season figures file (season-file design,
// "Pages"; details, "Freshness" and "Co-reading") ---

// These tests are about which requests the companion reads make; every pair read is of one
// publish (Choice 3's matching, whose own tests are in tests/seasonFigures.test.mjs and
// below), so each event answer carries the digest its season figures answer names.
const ONE_PUBLISH = "000000000001";
const asOnePublish = (key, path, r) => {
  if (r.status !== "ok") return r;
  if (path.startsWith("event/"))
    return carriesSeasonFigures(r.data) ? r : { ...r, digest: ONE_PUBLISH };
  return { ...r, data: { ...r.data, event_digests: { [key]: ONE_PUBLISH } } };
};
const noRejoin = {
  read: "page",
  now: () => 0,
  mismatched: (m) => assert.fail(`a pair of one publish did not match: ${JSON.stringify(m)}`),
  readCurrent: async () => assert.fail("a pair of one publish was read again"),
};
const readEvent = (store, key, intent) =>
  readEventFile(
    key,
    (p, f) => store.readFreshOrSettled(p, f, intent ? { intent: true } : undefined).then((r) => asOnePublish(key, p, r)),
    noRejoin
  );
// The two requests of one stage are made in one tick, one after the other.
const adjacent = (calls, a, b) => calls.indexOf(b) === calls.indexOf(a) + 1;
const SF26 = "season_figures/2026";
const SF24 = "season_figures/2024";
const past = (n = 1) => eventFile("2024casj", "2024-03-22", "2024-03-24", n);

test("an event file read before the companion reads are installed throws, with no request", () => {
  const calls = [];
  const store = makeStore({
    reader: { readLive: async (p) => (calls.push(p), { status: "missing", path: p }) },
    store: { get: async () => undefined, set: async () => {}, del: async () => {}, keys: async () => [] },
    hints: () => null,
    now: () => T0,
    currYear: CURR,
    idle: () => {},
    timer: () => {},
    storeSilent: () => {},
    readThrew: (e) => {
      throw e;
    },
  });
  assert.throws(() => store.readFreshOrSettled(AAA, eventFreshness), /companion reads not installed/);
  assert.throws(() => store.readFreshOrSettled(SF, { kind: "of", path: AAA }), /companion reads not installed/);
  assert.deepEqual(calls, []);
});

test("an event the page knows nothing of: its season figures file is probed with it, in the same tick", async () => {
  const w = world();
  w.live.set(AAA, aaa(1));
  w.live.set(SF, figuresFile(1));
  const r = await readEvent(w.store, "2027aaa");
  assert.equal(r.status, "ok");
  assert.deepEqual(r.data.year, figuresFile(1).year);
  assert.deepEqual(w.calls, [`probe ${AAA}`, `probe ${SF}`]);
  // A settled event of a live season too: the first 200 of each is taken.
  const v = world();
  v.index.set(BBB, bbb(1));
  v.live.set(SF, figuresFile(1));
  assert.equal((await readEvent(v.store, "2027bbb")).status, "ok");
  assert.deepEqual(v.calls, [`probe ${BBB}`, `probe ${SF}`]);
});

test("the season figures file is read where its event is: live copy, index, or a past season's epoch file", async () => {
  // A held fresh event past its minute: both live copies.
  const w = world({ idb: new Map([[`v7_${AAA}`, rec(aaa(1), T0 - 61_000)]]) });
  w.live.set(AAA, aaa(2));
  w.live.set(SF, figuresFile(2));
  assert.equal((await readEvent(w.store, "2027aaa")).data.n, 2);
  assert.deepEqual(w.calls, [`live ${AAA}`, `live ${SF}`]);
  // An event the season part dates as settled: both through the index.
  const v = world();
  v.live.set(PART0, { ...part0(["2027bbb"]), unsettled: SHUT });
  v.index.set(BBB, bbb(1));
  v.index.set(SF, figuresFile(1));
  await v.store.readFreshOrSettled(PART0, own());
  assert.equal((await readEvent(v.store, "2027bbb")).status, "ok");
  assert.deepEqual(v.calls, [`live ${PART0}`, `read ${BBB}`, `read ${SF}`]);
  // A past season: both through the index (its epoch files).
  const p = world();
  p.index.set("event/2024casj", past(1));
  p.index.set(SF24, figuresFile(1));
  assert.equal((await readEvent(p.store, "2024casj")).status, "ok");
  assert.deepEqual(p.calls, ["read event/2024casj", `read ${SF24}`]);
  // The trailing season (before its close instant) reads its own season's file.
  const t = world({ at: Date.UTC(2026, 11, 12, 20), manifest: { schema: 2, trailing_year: 2026 } });
  t.live.set("event/2026ccc", eventFile("2026ccc", "2026-12-11", "2026-12-13"));
  t.live.set(SF26, figuresFile(1));
  assert.equal((await readEvent(t.store, "2026ccc")).status, "ok");
  assert.deepEqual(t.calls, ["probe event/2026ccc", `probe ${SF26}`]);
});

test("an event drawn with no request: its season figures file is drawn too when current by the event's window", async () => {
  // Read together, they are current until the same moment.
  const w = world();
  w.live.set(AAA, aaa(1));
  w.live.set(SF, figuresFile(1));
  await readEvent(w.store, "2027aaa");
  await tick();
  w.clock.t += 30_000;
  const again = w.make();
  assert.equal((await readEvent(again, "2027aaa")).status, "ok");
  assert.equal(w.calls.length, 2);
  // A settled event checked after it settled, and its season figures file checked then too.
  const v = world({
    idb: new Map([
      [`v7_${BBB}`, rec(bbb(1), T0 - 5 * H)],
      [`v7_${SF}`, rec(figuresFile(1), T0 - 5 * H)],
    ]),
  });
  assert.equal((await readEvent(v.store, "2027bbb")).status, "ok");
  assert.deepEqual(v.calls, []);
});

test("an event drawn with no request whose season figures copy is not current: that file alone, where the event would be read", async () => {
  // A fresh event inside its minute; the season figures copy is older than a minute.
  const w = world({
    idb: new Map([
      [`v7_${AAA}`, rec(aaa(1), T0 - 10_000)],
      [`v7_${SF}`, rec(figuresFile(1), T0 - 61_000)],
    ]),
  });
  w.live.set(SF, figuresFile(2));
  const r = await readEvent(w.store, "2027aaa");
  assert.deepEqual(r.data.year, figuresFile(2).year);
  assert.deepEqual(w.calls, [`live ${SF}`]);
  // A settled event, no season figures copy at all: through the index, never probed.
  const v = world({ idb: new Map([[`v7_${BBB}`, rec(bbb(1), T0 - 5 * H)]]) });
  v.index.set(SF, figuresFile(1));
  assert.equal((await readEvent(v.store, "2027bbb")).status, "ok");
  assert.deepEqual(v.calls, [`read ${SF}`]);
});

test("a season figures copy is never judged by its season's windows: with no window of the event known it is fresh", async () => {
  // A copy stored hours ago under another (settled) event: this event's first view, nothing
  // known of it, reads the file again with the event.
  const w = world({ idb: new Map([[`v7_${SF}`, rec(figuresFile(1), T0 - 5 * H)]]) });
  w.live.set(PART0, { ...part0(["2027bbb"]), unsettled: SHUT });
  w.index.set(BBB, bbb(1));
  w.index.set(SF, figuresFile(2));
  await w.store.readFreshOrSettled(PART0, own());
  const r = await readEvent(w.store, "2027bbb");
  assert.deepEqual(r.data.year, figuresFile(2).year);
  assert.deepEqual(w.calls, [`live ${PART0}`, `read ${BBB}`, `read ${SF}`]);
});

test("every network read of an event reads its season figures file, one shared request for the events of a stage", async () => {
  // The current-season team page reads its event files together: one season figures read.
  const w = world();
  w.live.set(PART0, part0(["2027aaa", "2027bbb"]));
  w.live.set(AAA, aaa(1));
  w.index.set(BBB, bbb(1));
  w.index.set("team/254", teamFile());
  w.live.set(SF, figuresFile(1));
  assert.equal((await readCurrentTeamYear(254, CURR, teamDeps(w.store))).status, "ok");
  await tick();
  assert.equal(w.calls.filter((c) => c.endsWith(SF)).length, 1, w.calls.join());
  assert.ok(adjacent(w.calls, `live ${AAA}`, `live ${SF}`), w.calls.join());
  // Kept, so a later event page of the season inside the minute draws it with no request.
  w.clock.t += 10_000;
  const n = w.calls.length;
  assert.equal((await readEvent(w.make(), "2027aaa")).status, "ok");
  assert.equal(w.calls.length, n);
});

test("an event read again after its minute reads its season figures file again, though another event's read kept a newer copy", async () => {
  const w = world();
  w.live.set(AAA, aaa(1));
  w.live.set(SF, figuresFile(1));
  await readEvent(w.store, "2027aaa");
  w.clock.t += 61_000;
  w.live.set(SF, figuresFile(2));
  const r = await readEvent(w.store, "2027aaa");
  assert.deepEqual(r.data.year, figuresFile(2).year);
  assert.deepEqual(w.calls.slice(2), [`live ${AAA}`, `live ${SF}`]);
});

test("a missing season figures file is the status line naming it; a failed read serves the stored copy with its time", async () => {
  const w = world();
  w.live.set(AAA, aaa(1));
  const r = await readEvent(w.store, "2027aaa");
  assert.equal(r.status, "missing");
  assert.equal(r.path, SF);
  // A failed read leaves nothing in memory: the next read asks again.
  w.live.set(SF, figuresFile(1));
  assert.equal((await readEvent(w.store, "2027aaa")).status, "ok");
  // Offline: both stored copies, the older copy's time.
  const v = world({
    idb: new Map([
      [`v7_${AAA}`, rec(aaa(1), T0 - 3 * 60_000)],
      [`v7_${SF}`, rec(figuresFile(1), T0 - 9 * 60_000)],
    ]),
  });
  const o = await readEvent(v.store, "2027aaa");
  assert.equal(o.status, "ok");
  assert.equal(o.storedAt, T0 - 9 * 60_000);
  assert.deepEqual(v.calls, [`live ${AAA}`, `live ${SF}`, `read ${AAA}`, `read ${SF}`]);
});

test("a settled event's background check checks its season figures file with it", async () => {
  const w = world({
    idb: new Map([
      [`v7_${BBB}`, rec(bbb(1), T0 - 5 * H, `${BBB}@${JSON.stringify(bbb(1))}`)],
      [`v7_${SF}`, rec(figuresFile(1), T0 - 5 * H)],
    ]),
  });
  w.index.set(BBB, bbb(1));
  w.index.set(SF, figuresFile(2));
  assert.equal((await readEvent(w.store, "2027bbb")).status, "ok");
  assert.deepEqual(w.calls, []);
  await w.flushIdle();
  // The event's address is unchanged (nothing read); the season figures copy, read from its
  // live copy, has no address to compare: read through the index and kept.
  assert.deepEqual(w.calls, [`read ${SF}`]);
  assert.deepEqual(w.idb.get(`v7_${SF}`), rec(figuresFile(2), T0, w.addressOf(SF)));
});

test("the season figures file's hint follows the event it was read for", async () => {
  const w = world();
  w.index.set(BBB, bbb(1));
  w.live.set(SF, figuresFile(1));
  await readEvent(w.store, "2027bbb");
  await tick();
  await tick();
  // Read for a settled event checked after it settled: current until a window opens.
  assert.equal(w.local.get(`${HINT}${SF}`), w.local.get(`${HINT}${BBB}`));
  assert.equal(w.local.get(`${HINT}${SF}`), String(Number.MAX_SAFE_INTEGER));
  const v = world();
  v.live.set(AAA, aaa(1));
  v.live.set(SF, figuresFile(1));
  await readEvent(v.store, "2027aaa");
  await tick();
  await tick();
  assert.equal(v.local.get(`${HINT}${SF}`), String(T0 + 60_000));
});

test("an intent read's event and season figures reads are the page's: each request once", async () => {
  const w = world();
  w.live.set(AAA, aaa(1));
  w.live.set(SF, figuresFile(1));
  const intent = readEvent(w.store, "2027aaa", true);
  const page = readEvent(w.store, "2027aaa");
  const [a, b] = await Promise.all([intent, page]);
  assert.deepEqual([a.status, b.status], ["ok", "ok"]);
  assert.deepEqual(w.calls, [`probe ${AAA}`, `probe ${SF}`]);
  // A page read sharing an intent read whose season figures read failed reads it again.
  const v = world();
  v.live.set(AAA, aaa(1));
  const release = v.hold(`probe ${SF}`);
  const releaseAgain = v.hold(`live ${SF}`);
  const i2 = readEvent(v.store, "2027aaa", true);
  await tick();
  const p2 = readEvent(v.store, "2027aaa");
  await tick();
  release();
  assert.equal((await i2).status, "missing");
  // The page's own read: the event is held fresh now, so its live copy.
  v.live.set(SF, figuresFile(1));
  releaseAgain();
  assert.equal((await p2).status, "ok");
  assert.deepEqual(v.calls, [`probe ${AAA}`, `probe ${SF}`, `live ${SF}`]);
});

test("the season figures file's look at the store starts with its event's and has the event's head start", async () => {
  // Every read of the store takes longer than a small file's head start and less than an
  // event file's: the store answers both, read at once.
  const w = world({
    storeMs: STORE_HEAD_START_MS + 30,
    idb: new Map([
      [`v7_${AAA}`, rec(aaa(1), T0 - 10_000)],
      [`v7_${SF}`, rec(figuresFile(1), T0 - 10_000)],
    ]),
  });
  const p = readEvent(w.store, "2027aaa");
  await w.advance(STORE_HEAD_START_LARGE_MS);
  assert.equal((await p).status, "ok");
  assert.deepEqual(w.calls, []);
  assert.equal(w.gets.filter((k) => k === `v7_${SF}`).length, 1);
});

test("the join gives each team event its normalised EPA from the table", async () => {
  const table = { epa: Array.from({ length: 101 }, (_, i) => i), norm: Array.from({ length: 101 }, (_, i) => 1000 + 10 * i) };
  const ev = { ...aaa(1), team_events: [{ team: 254, event: "2027aaa", epa: { total_points: 12.25, unitless: 1 } }] };
  const w = world();
  w.live.set(AAA, ev);
  w.live.set(SF, { year: { year: 2027 }, norm_epa: table });
  const r = await readEvent(w.store, "2027aaa");
  assert.equal(r.data.team_events[0].epa.norm, 1123);
});

// --- an event file that carries the season figures itself (the season-file design, "Pages":
// a file written while the old fields were embedded) ---

// An event file as written with the old fields embedded: its `year` and each team event's
// `epa.norm`; `n` marks the copy.
const embedded = (key, start, end, n = 1) => ({
  ...eventFile(key, start, end, n),
  year: { year: 2027, n, embedded: true },
  team_events: [{ team: 254, event: key, week: n, time: n, epa: { total_points: 12.25, norm: 1600 + n } }],
});
const aaaEmbedded = (n) => embedded("2027aaa", "2027-03-05", "2027-03-07", n);
const bbbEmbedded = (n) => embedded("2027bbb", "2027-02-01", "2027-02-03", n);

test("a stored event file with the old fields embedded and no stored season figures file draws with no request", async () => {
  // A settled event's copy, stored before the season figures file existed.
  const w = world({ idb: new Map([[`v7_${BBB}`, rec(bbbEmbedded(1), T0 - 5 * H, `${BBB}@${JSON.stringify(bbbEmbedded(1))}`)]]) });
  w.index.set(BBB, bbbEmbedded(1));
  const r = await readEvent(w.store, "2027bbb");
  assert.deepEqual(r, { status: "ok", data: bbbEmbedded(1) });
  await w.flushIdle();
  // Its background check finds its address unchanged; nothing of the season figures file.
  assert.deepEqual(w.calls, []);
  assert.ok(!w.gets.includes(`v7_${SF}`) || !w.idb.has(`v7_${SF}`));
  // A fresh event's copy inside its minute: the same.
  const v = world({ idb: new Map([[`v7_${AAA}`, rec(aaaEmbedded(1), T0 - 10_000)]]) });
  assert.deepEqual(await readEvent(v.store, "2027aaa"), { status: "ok", data: aaaEmbedded(1) });
  await v.flushIdle();
  assert.deepEqual(v.calls, []);
  // Read again in the visit (a click from the match page): from memory, still no request.
  assert.deepEqual(await readEvent(v.store, "2027aaa"), { status: "ok", data: aaaEmbedded(1) });
  assert.deepEqual(v.calls, []);
});

test("an event file without the old fields needs its season figures file: read when no copy is stored", async () => {
  const w = world({ idb: new Map([[`v7_${BBB}`, rec(bbb(1), T0 - 5 * H)]]) });
  w.index.set(SF, figuresFile(1));
  const r = await readEvent(w.store, "2027bbb");
  assert.deepEqual(r.data.year, figuresFile(1).year);
  assert.deepEqual(w.calls, [`read ${SF}`]);
  // With no copy and the data address unreadable: the status line naming it.
  const v = world({ idb: new Map([[`v7_${BBB}`, rec(bbb(1), T0 - 5 * H)]]) });
  const m = await readEvent(v.store, "2027bbb");
  assert.equal(m.status, "missing");
  assert.equal(m.path, SF);
});

test("offline, a stored event file with the old fields embedded still draws, with its time", async () => {
  // A fresh event past its minute, no season figures copy, and the data address unreadable.
  const w = world({ idb: new Map([[`v7_${AAA}`, rec(aaaEmbedded(1), T0 - 3 * 60_000)]]) });
  const r = await readEvent(w.store, "2027aaa");
  assert.deepEqual(r, { status: "ok", data: aaaEmbedded(1), storedAt: T0 - 3 * 60_000 });
  // The event's network read asked for both, in its stage, as every network read does.
  assert.deepEqual(w.calls.slice(0, 2), [`live ${AAA}`, `live ${SF}`]);
});

test("an event file read from the network with the old fields embedded is drawn from its own fields, without waiting for its season figures file", async () => {
  const w = world();
  w.live.set(AAA, aaaEmbedded(2));
  w.live.set(SF, figuresFile(2));
  const release = w.hold(`probe ${SF}`);
  try {
    const r = await readEvent(w.store, "2027aaa");
    assert.deepEqual(r, { status: "ok", data: aaaEmbedded(2) });
    // The season figures file was asked in the event's stage all the same.
    assert.ok(adjacent(w.calls, `probe ${AAA}`, `probe ${SF}`), w.calls.join());
  } finally {
    release();
  }
});

test("a page read sharing an intent read's season figures read of another event of the season reads it again when that fails", async () => {
  const w = world();
  w.live.set(AAA, aaa(1));
  w.live.set(BBB, bbb(1));
  const failed = w.hold(`probe ${SF}`);
  const intent = readEvent(w.store, "2027aaa", true);
  await tick();
  const page = readEvent(w.store, "2027bbb");
  await tick();
  // One request for the season figures file so far: the page's event read shares the intent's.
  assert.equal(w.calls.filter((c) => c.endsWith(SF)).length, 1, w.calls.join());
  failed();
  // The fake probe's second step and the page's own read of it, held until the live copy is
  // there (the index never names it).
  const again = w.hold(`probe ${SF}`);
  await tick();
  w.live.set(SF, figuresFile(1));
  again();
  assert.equal((await intent).status, "missing");
  const r = await page;
  assert.equal(r.status, "ok", JSON.stringify(r));
  assert.deepEqual(r.data.year, figuresFile(1).year);
  assert.equal(w.calls.filter((c) => c.endsWith(SF)).length, 2, w.calls.join());
});

// --- Choice 3: a page joins only matching files ------------------------------------------

test("an event file's digest is kept with its stored copy and drawn with it", async () => {
  // An event file without the old fields (no `year`), as a live season's after ship 3.
  const { year, ...leftOut } = aaa(1);
  void year;
  const idb = new Map();
  const w = realReaderWorld({}, idb, false, leftOut);
  const first = await w.store.readFreshOrSettled(AAA, eventFresh);
  assert.match(first.digest, /^[0-9a-f]{12}$/);
  await tick();
  assert.equal(idb.get(`v7_${AAA}`).digest, first.digest);
  // A later load inside the minute draws the stored copy, with its digest, and asks nothing.
  const sent = w.sent.length;
  const again = await realReaderWorld({}, idb, false, leftOut).store.readFreshOrSettled(AAA, eventFresh);
  assert.deepEqual(again, first);
  assert.equal(w.sent.length, sent);
});

test("readCurrent keeps each file it read and makes it the memo's copy", async () => {
  const w = world();
  w.current.set(AAA, { data: aaa(3), digest: "dddddddddddd" });
  w.current.set(SF, { data: figuresFile(3) });
  const [event, figures] = await w.store.readCurrent([
    { path: AAA, freshness: eventFresh },
    { path: SF, freshness: { kind: "given", windows: null } },
  ]);
  assert.deepEqual(event, { status: "ok", data: aaa(3), digest: "dddddddddddd" });
  assert.deepEqual(figures, { status: "ok", data: figuresFile(3) });
  await tick();
  assert.deepEqual(w.idb.get(`v7_${AAA}`), {
    ...rec(aaa(3), T0, `${AAA}@current`),
    digest: "dddddddddddd",
  });
  const calls = w.calls.length;
  assert.deepEqual(await w.store.readFreshOrSettled(AAA, eventFresh), event);
  assert.deepEqual(w.calls.length, calls);
});

test("a pair of two publishes is read once more through the index read now, then drawn matching from memory", async () => {
  const w = world();
  // The live copies at the edge: an event file the season figures file does not name.
  w.live.set(AAA, aaa(1));
  w.live.set(SF, { ...figuresFile(1), event_digests: { "2027aaa": "aaaaaaaaaaaa" } });
  w.current.set(AAA, { data: aaa(2), digest: "bbbbbbbbbbbb" });
  w.current.set(SF, { data: { ...figuresFile(2), event_digests: { "2027aaa": "bbbbbbbbbbbb" } } });
  const notes = [];
  const rejoin = {
    read: "page",
    now: () => w.clock.t,
    mismatched: (m) => notes.push(m),
    readCurrent: w.store.readCurrent,
  };
  const read = (p, f) => w.store.readFreshOrSettled(p, f);
  const r = await readEventFile("2027aaa", read, rejoin);
  assert.equal(r.status, "ok");
  assert.equal(r.data.n, 2);
  assert.deepEqual(r.data.year, figuresFile(2).year);
  assert.deepEqual(
    w.calls.filter((c) => c.startsWith("current")),
    [`current ${AAA} ${SF}`]
  );
  assert.deepEqual(
    notes.map((n) => [n.reread, n.outcome]),
    [["both", "data"]]
  );
  // The page's next read of the event inside the minute draws the matching pair: no request.
  const calls = w.calls.length;
  const again = await readEventFile("2027aaa", read, rejoin);
  assert.deepEqual(again.data.year, figuresFile(2).year);
  assert.equal(w.calls.length, calls, w.calls.slice(calls).join());
  assert.equal(notes.length, 1);
});
