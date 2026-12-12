// Intent reads: the intent detection with a clock the test moves (no real waits), the
// address-to-destination rule, and the one function per page kind that both a page and an
// intent read use, run against the real read function with a fake reader.
import assert from "node:assert/strict";
import { readFileSync, readdirSync, statSync } from "node:fs";
import { join } from "node:path";
import { test } from "node:test";

import { FRESH_MS } from "../src/api/core/freshness.ts";
import {
  INTENT_DWELL_MS,
  INTENT_MAX_IN_FLIGHT,
  makeIntentReads,
} from "../src/api/core/intent.ts";
import {
  destinationKey,
  destinationOf,
  readEventFile,
  readPageFirst,
  readTeamPage,
  teamPageYear,
} from "../src/api/core/pageReads.ts";
import { makeStore } from "../src/api/core/store.ts";

const CURR = 2027;
const H = 3_600_000;
const T0 = Date.UTC(2027, 2, 6, 12);
const tick = () => new Promise((r) => setImmediate(r));

// --- intent detection ---------------------------------------------------------------

// A clock and timers the test moves; reads that answer when the test says.
function intents({ shown = "/event/2024casj", connection = null } = {}) {
  const clock = { t: T0 };
  let timers = [];
  const reads = [];
  const pending = [];
  const intent = makeIntentReads({
    currYear: CURR,
    now: () => clock.t,
    setTimer: (fn, ms) => {
      const h = { fn, at: clock.t + ms };
      timers.push(h);
      return h;
    },
    clearTimer: (h) => (timers = timers.filter((x) => x !== h)),
    shownPath: () => shown,
    connection: () => connection,
    read: (dest) => {
      reads.push(destinationKey(dest));
      return new Promise((resolve, reject) => pending.push({ resolve, reject }));
    },
  });
  const advance = (ms) => {
    const until = clock.t + ms;
    for (;;) {
      const due = timers.filter((h) => h.at <= until).sort((a, b) => a.at - b.at)[0];
      if (!due) break;
      timers = timers.filter((x) => x !== due);
      clock.t = due.at;
      due.fn();
    }
    clock.t = until;
  };
  return { intent, reads, pending, clock, advance, timers: () => timers };
}

test("a pointer resting for the dwell starts the intent read", () => {
  const w = intents();
  w.intent.hover("/team/254/2024");
  w.advance(INTENT_DWELL_MS - 1);
  assert.deepEqual(w.reads, []);
  w.advance(1);
  assert.deepEqual(w.reads, ["team/254/2024"]);
  // Staying on the link starts nothing more.
  w.intent.hover("/team/254/2024");
  w.advance(10 * INTENT_DWELL_MS);
  assert.deepEqual(w.reads, ["team/254/2024"]);
});

test("a sweep across links starts nothing", () => {
  const w = intents();
  for (const team of [254, 604, 1678, 971, 6238]) {
    w.intent.hover(`/team/${team}/2024`);
    w.advance(20);
  }
  w.intent.hover(null);
  w.advance(10 * INTENT_DWELL_MS);
  assert.deepEqual(w.reads, []);
  assert.deepEqual(w.timers(), []);
  // A link merely in view is not intent: nothing but hover, press and focus starts a read.
  assert.deepEqual(Object.keys(w.intent).sort(), ["focus", "hover", "press"]);
});

test("pointer down and keyboard focus start at once", async () => {
  const w = intents();
  w.intent.press("/event/2027aaa");
  assert.deepEqual(w.reads, ["event/2027aaa"]);
  w.intent.focus("/team/254");
  assert.deepEqual(w.reads, ["event/2027aaa", "team/254/2027"]);
  // A press while the dwell runs starts the read once.
  w.pending.forEach((p) => p.resolve());
  await tick();
  w.intent.hover("/team/604/2024");
  w.intent.press("/team/604/2024");
  w.advance(INTENT_DWELL_MS);
  assert.deepEqual(w.reads.slice(2), ["team/604/2024"]);
});

test("one intent read per destination per store lifetime", async () => {
  const w = intents();
  w.intent.press("/team/254/2024");
  w.pending[0].resolve();
  await tick();
  w.intent.press("/team/254/2024");
  w.intent.focus("/team/254/2024");
  assert.deepEqual(w.reads, ["team/254/2024"]);
  // A match page reads its event's file: the same destination as the event page.
  w.intent.press("/event/2024cada");
  w.intent.press("/match/2024cada_qm4");
  assert.deepEqual(w.reads, ["team/254/2024", "event/2024cada"]);
  w.advance(FRESH_MS);
  w.intent.press("/team/254/2024");
  assert.deepEqual(w.reads.at(-1), "team/254/2024");
  assert.equal(w.reads.length, 3);
});

test("at most two in flight", async () => {
  assert.equal(INTENT_MAX_IN_FLIGHT, 2);
  const w = intents();
  w.intent.press("/team/1/2024");
  w.intent.press("/team/2/2024");
  w.intent.press("/team/3/2024");
  assert.deepEqual(w.reads, ["team/1/2024", "team/2/2024"]);
  w.pending[0].resolve();
  await tick();
  // The dropped intent was not recorded: a new intent for it starts now.
  w.intent.press("/team/3/2024");
  assert.deepEqual(w.reads, ["team/1/2024", "team/2/2024", "team/3/2024"]);
});

test("save-data and slow connections start none", () => {
  for (const connection of [{ saveData: true }, { effectiveType: "2g" }, { effectiveType: "slow-2g" }]) {
    const w = intents({ connection });
    w.intent.press("/team/254/2024");
    w.intent.hover("/event/2024casj");
    w.advance(INTENT_DWELL_MS);
    assert.deepEqual(w.reads, [], JSON.stringify(connection));
  }
  const w = intents({ connection: { saveData: false, effectiveType: "3g" } });
  w.intent.press("/team/254/2024");
  assert.deepEqual(w.reads, ["team/254/2024"]);
});

test("the page already shown starts none", () => {
  const w = intents({ shown: "/team/254" });
  w.intent.press("/team/254/2027");
  w.intent.press("/team/254");
  assert.deepEqual(w.reads, []);
  w.intent.press("/team/254/2024");
  assert.deepEqual(w.reads, ["team/254/2024"]);
  const m = intents({ shown: "/match/2024casj_qm1" });
  m.intent.press("/match/2024casj_qm2");
  m.intent.press("/event/2024casj");
  assert.deepEqual(m.reads, []);
});

test("a failed intent read is dropped silently and frees its place", async () => {
  const w = intents();
  w.intent.press("/team/1/2024");
  w.intent.press("/team/2/2024");
  w.pending[0].reject(new Error("offline"));
  w.pending[1].resolve({ status: "missing", path: "team/2/2024" });
  await tick();
  w.intent.press("/team/3/2024");
  w.intent.press("/team/4/2024");
  assert.deepEqual(w.reads.slice(2), ["team/3/2024", "team/4/2024"]);
});

test("addresses that show no data page start nothing", () => {
  const w = intents();
  for (const path of ["/", "/teams", "/events", "/compare", "/team/frc254", "/team/254b", "/blog/epa"]) {
    w.intent.press(path);
  }
  assert.deepEqual(w.reads, []);
});

// --- destinations -------------------------------------------------------------------

test("destinationOf: the page each address shows", () => {
  const d = (p) => destinationOf(p, CURR);
  assert.deepEqual(d("/team/254"), { kind: "team", team: 254, year: CURR });
  assert.deepEqual(d("/team/254/2027"), { kind: "team", team: 254, year: CURR });
  assert.deepEqual(d("/team/254/2024"), { kind: "team", team: 254, year: 2024 });
  assert.deepEqual(d("/team/254/2024/"), { kind: "team", team: 254, year: 2024 });
  // The route's own rule: -1 is the current season, a season is held to 2002..current.
  assert.deepEqual(d("/team/254/-1"), { kind: "team", team: 254, year: CURR });
  assert.deepEqual(d("/team/254/1999"), { kind: "team", team: 254, year: 2002 });
  assert.deepEqual(d("/team/254/2030"), { kind: "team", team: 254, year: CURR });
  assert.equal(d("/team/254/abcd"), null);
  assert.equal(d("/team/254b"), null);
  assert.deepEqual(d("/event/2024casj"), { kind: "event", key: "2024casj" });
  assert.deepEqual(d("/match/2024casj_qm1"), { kind: "match", key: "2024casj_qm1", event: "2024casj" });
  assert.equal(d("/teams"), null);
  assert.equal(d("/team/254/2024/extra"), null);
  assert.equal(destinationKey(d("/match/2024casj_qm1")), destinationKey(d("/event/2024casj")));
  assert.equal(teamPageYear(undefined, CURR), CURR);
  assert.equal(teamPageYear(["2024"], CURR), CURR);
  assert.equal(teamPageYear("2024", CURR), 2024);
});

// --- one source of truth, through the real read function -----------------------------

const OPEN = [[T0 - 2 * H, T0 + 100 * H]];
const eventFile = (key, start, end) => ({
  event: { key, start_date: start, end_date: end },
  matches: [],
  team_events: [{ team: 254, event: key, week: 1, time: 1 }],
  team_matches: [],
  year: { year: Number(key.slice(0, 4)) },
});

// The real store over a fake reader that records each network read and answers from maps.
function world() {
  const calls = [];
  const index = new Map();
  const live = new Map();
  const failOnce = new Set();
  const answer = (key, map, path) => {
    if (failOnce.delete(key)) return { status: "missing", path };
    const v = map.get(path);
    return v === undefined ? { status: "missing", path } : { status: "ok", data: structuredClone(v) };
  };
  const reader = {
    readWithAddress: async (p) => {
      calls.push(`read ${p}`);
      return { result: answer(`read ${p}`, index, p), address: `${p}@1` };
    },
    resolve: async (p) => `${p}@1`,
    readLive: async (p) => {
      calls.push(`live ${p}`);
      return answer(`live ${p}`, live, p);
    },
    readProbe: async (p) => {
      calls.push(`probe ${p}`);
      const l = answer(`probe ${p}`, live, p);
      return l.status === "ok" ? { result: l, address: null } : { result: answer(`probe ${p}`, index, p), address: `${p}@1` };
    },
    manifest: async () => ({}),
    prefetch: async () => undefined,
  };
  const idb = new Map();
  const store = makeStore({
    reader,
    store: {
      get: async (k) => structuredClone(idb.get(k)),
      set: async (k, v) => void idb.set(k, structuredClone(v)),
      del: async (k) => void idb.delete(k),
      keys: async () => [...idb.keys()],
    },
    hints: () => null,
    now: () => T0,
    currYear: CURR,
    idle: () => undefined,
  });
  const deps = {
    currYear: CURR,
    read: (p, f) => store.readFreshOrSettled(p, f),
    peek: (p) => store.peekStored(p),
    rehint: (p, f) => store.rehint(p, f),
  };
  return { calls, index, live, failOnce, deps };
}

function fill(w) {
  w.index.set("team/254/2024", { team: { team: 254 }, team_year: { team: 254, year: 2024 } });
  w.index.set("event/2024casj", eventFile("2024casj", "2024-03-01", "2024-03-03"));
  w.live.set("team_years/2027.part=0", {
    year: { year: CURR },
    start: 0,
    team_years: [{ team: 254, event_keys: ["2027aaa", "2027bbb"] }],
    event_windows: { "2027aaa": OPEN[0], "2027bbb": [T0 - 900 * H, T0 - 800 * H] },
    unsettled: OPEN,
  });
  w.index.set("team/254", { team: { team: 254, name: "Cheesy Poofs" }, team_years: [{ year: CURR }] });
  w.live.set("event/2027aaa", eventFile("2027aaa", "2027-03-05", "2027-03-07"));
  w.index.set("event/2027bbb", eventFile("2027bbb", "2027-02-01", "2027-02-03"));
}

test("an intent read and then the page's own read make each request once", async () => {
  for (const [address, expected] of [
    ["/team/254/2024", ["read team/254/2024"]],
    ["/event/2024casj", ["read event/2024casj"]],
    ["/match/2024casj_qm1", ["read event/2024casj"]],
    // The current season: the season part and team/{n} together, then the row's event
    // files (the second stage), each at the address its window gives.
    ["/team/254", ["live team_years/2027.part=0", "read team/254", "live event/2027aaa", "read event/2027bbb"]],
  ]) {
    const w = world();
    fill(w);
    const dest = destinationOf(address, CURR);
    await readPageFirst(dest, w.deps);
    await tick();
    assert.deepEqual([...w.calls].sort(), [...expected].sort(), `${address}: intent read`);
    // The page opens: its own reads, by the same function, ask the network for nothing.
    const page =
      dest.kind === "team"
        ? await readTeamPage(dest.team, dest.year, w.deps)
        : await readEventFile(dest.kind === "match" ? dest.event : dest.key, w.deps.read);
    assert.equal(page.status, "ok", address);
    assert.deepEqual([...w.calls].sort(), [...expected].sort(), `${address}: page read`);
  }
});

test("an intent read still in flight is shared by the page's own read", async () => {
  const w = world();
  fill(w);
  const dest = destinationOf("/team/254/2024", CURR);
  const intent = readPageFirst(dest, w.deps);
  const page = readTeamPage(254, 2024, w.deps);
  await Promise.all([intent, page]);
  assert.deepEqual(w.calls, ["read team/254/2024"]);
});

test("a failed intent read leaves the page's own read to read again", async () => {
  const w = world();
  fill(w);
  w.failOnce.add("read team/254/2024");
  const intent = await readPageFirst(destinationOf("/team/254/2024", CURR), w.deps);
  assert.equal(intent.status, "missing");
  // The intent read asks nothing more to explain the failure (no team/{n}, no lists).
  assert.deepEqual(w.calls, ["read team/254/2024"]);
  const page = await readTeamPage(254, 2024, w.deps);
  assert.equal(page.status, "ok");
  assert.deepEqual(w.calls, ["read team/254/2024", "read team/254/2024"]);
});

// The pages' fetchers decide their first reads only through pageReads.ts; nothing else
// chooses between the current and past team page or reads an event page's file.
test("the page's fetchers and intent reads use the one function per page kind", () => {
  const src = new URL("../src/", import.meta.url).pathname;
  const files = [];
  const walk = (dir) => {
    for (const name of readdirSync(dir)) {
      const p = join(dir, name);
      if (statSync(p).isDirectory()) walk(p);
      else if (/\.tsx?$/.test(name)) files.push(p);
    }
  };
  walk(src);
  const text = (rel) => readFileSync(join(src, rel), "utf8");
  const callers = (re) =>
    files.filter((f) => re.test(readFileSync(f, "utf8"))).map((f) => f.slice(src.length)).sort();
  assert.deepEqual(callers(/\breadCurrentTeamYear\(/), ["api/core/pageReads.ts", "api/core/teamYear.ts"]);
  assert.deepEqual(callers(/\breadPastTeamYear\(/), ["api/core/pageReads.ts", "api/core/teamYear.ts"]);
  assert.match(text("api/team.tsx"), /export async function getTeamYear[\s\S]*?readTeamPage\(/);
  assert.match(text("api/event.tsx"), /export async function getEvent[\s\S]*?readEventFile\(/);
  assert.doesNotMatch(text("api/event.tsx"), /paths\.event\(/);
  assert.match(text("pages/team/[team]/[year].tsx"), /teamPageYear\(/);
  assert.match(text("pages/team/[team]/index.tsx"), /teamPageYear\(/);
  assert.match(text("pagesContent/team/main.tsx"), /teamPageReadable\(/);
  assert.match(text("api/intentReads.ts"), /destinationOf|makeIntentReads/);
  assert.match(text("api/storage.tsx"), /readPageFirst\(/);
});
