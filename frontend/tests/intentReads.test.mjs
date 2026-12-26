// Intent reads: the intent detection with a clock the test moves (no real waits), the
// bound on requests, the address-to-destination rule, and the one function per page kind
// that both a page and an intent read use, run against the real read function with a fake
// reader.
import assert from "node:assert/strict";
import { readFileSync, readdirSync, statSync } from "node:fs";
import { join } from "node:path";
import { test } from "node:test";

import { FRESH_MS } from "../src/api/core/freshness.ts";
import {
  INTENT_DWELL_MS,
  INTENT_FOCUS_DWELL_MS,
  INTENT_MAX_REQUESTS,
  inSiteLinkPath,
  makeIntentReads,
} from "../src/api/core/intent.ts";
import {
  UPCOMING_FIRST_SORT,
  destinationKey,
  destinationOf,
  homeFile,
  homePaths,
  lastSeasonOf,
  readFile,
  readPageFirst,
  readTeamPage,
  recordsFirstSource,
  seasonEventsFile,
  seasonTeamsFile,
  eventsOrderFiles,
  teamPageYear,
  upcomingFile,
} from "../src/api/core/pageReads.ts";
import { readRecordsView } from "../src/api/core/records.ts";
import { maxRequests } from "../src/api/core/paths.ts";
import { readEventFile } from "../src/api/core/seasonFigures.ts";
import { carriesSeasonFigures, seasonFiguresCompanions } from "../src/api/core/seasonFiguresReads.ts";
import { makeStore } from "../src/api/core/store.ts";

const CURR = 2027;
const H = 3_600_000;
const T0 = Date.UTC(2027, 2, 6, 12);
const tick = () => new Promise((r) => setImmediate(r));

// These tests are about which requests intent reads make; every pair read is of one publish
// (Choice 3's matching has its own tests in seasonFigures.test.mjs and store.test.mjs), so
// each event file carries the digest its season figures file names.
const ONE_PUBLISH = "000000000001";
function readOnePublish(key, read) {
  const marked = (p, f) =>
    read(p, f).then((r) => {
      if (r.status !== "ok" || carriesSeasonFigures(r.data)) return r;
      if (p.startsWith("event/")) return { ...r, digest: ONE_PUBLISH };
      return { ...r, data: { ...r.data, event_digests: { [key]: ONE_PUBLISH } } };
    });
  return readEventFile(key, marked, {
    read: "intent",
    now: () => 0,
    mismatched: (m) => assert.fail(`a pair of one publish did not match: ${JSON.stringify(m)}`),
    readCurrent: async () => assert.fail("a pair of one publish was read again"),
  });
}

// --- intent detection ---------------------------------------------------------------

// A clock and timers the test moves. Each intent read asks its destination's files through
// the gate, one at a time as given by `files`, and each file read answers when the test
// says.
const filesOf = (key) => {
  const team = /^team\/(\d+)\/(\d{4})$/.exec(key);
  if (team && Number(team[2]) === CURR) return [[`team_years/${CURR}.part=0`, `team/${team[1]}`], ["event/2027aaa", "event/2027bbb", "event/2027ccc"]];
  const header = {
    [`teams/${CURR}`]: `team_years/${CURR}.limit=100.metric=epa`,
    matches: "upcoming_matches.limit=20.metric=predicted_time",
    [`records:records/${CURR}/holders`]: `records/${CURR}/holders`,
  };
  return [[header[key] ?? key]];
};

function intents({ shown = "/event/2024casj", connection = null, read, prepare = () => Promise.resolve() } = {}) {
  const clock = { t: T0 };
  let timers = [];
  const reads = [];
  const files = []; // { path, resolve, reject }
  const warnings = [];
  const asked = [];
  let inFlight = 0;
  let most = 0;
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
    warn: (message, error) => warnings.push([message, error]),
    prepare,
    read:
      read ??
      (async (dest, gate) => {
        const key = destinationKey(dest);
        reads.push(key);
        for (const stage of filesOf(key)) {
          await Promise.all(
            stage.map((path) =>
              gate(path, () => {
                asked.push(path);
                inFlight += maxRequests(path, CURR, clock.t);
                most = Math.max(most, inFlight);
                return new Promise((resolve, reject) => files.push({ path, resolve, reject })).finally(
                  () => (inFlight -= maxRequests(path, CURR, clock.t))
                );
              })
            )
          );
        }
        return { status: "ok" };
      }),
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
  // Answers every file read asked so far, and those they lead to, until none is left.
  const answerAll = async () => {
    for (let i = 0; i < 20; i++) {
      await tick();
      const open = files.splice(0);
      if (!open.length) return;
      open.forEach((f) => f.resolve({ status: "ok" }));
    }
  };
  return {
    intent,
    reads,
    files,
    warnings,
    clock,
    advance,
    answerAll,
    asked: () => asked,
    most: () => most,
    timers: () => timers,
  };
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
  // A link merely in view is not intent: only hover, press and focus start a read (prepare
  // loads code, and reads no data).
  assert.deepEqual(Object.keys(w.intent).sort(), ["fault", "focus", "hover", "prepare", "press"]);
});

test("a press starts at once; a press while the dwell runs starts the read once", async () => {
  const w = intents();
  w.intent.press("/event/2027aaa");
  assert.deepEqual(w.reads, ["event/2027aaa"]);
  w.intent.hover("/team/604/2024");
  w.intent.press("/team/604/2024");
  w.advance(INTENT_DWELL_MS);
  assert.deepEqual(w.reads, ["event/2027aaa", "team/604/2024"]);
});

test("keyboard focus starts the read after the focus dwell; leaving earlier starts nothing", () => {
  assert.ok(INTENT_FOCUS_DWELL_MS > INTENT_DWELL_MS);
  const w = intents();
  w.intent.focus("/team/254/2024");
  w.advance(INTENT_FOCUS_DWELL_MS - 1);
  assert.deepEqual(w.reads, []);
  w.advance(1);
  assert.deepEqual(w.reads, ["team/254/2024"]);
});

test("tabbing quickly through links starts nothing", () => {
  const w = intents();
  for (const team of [254, 604, 1678, 971, 6238, 118]) {
    w.intent.focus(`/team/${team}/2024`);
    w.advance(200);
  }
  w.intent.focus(null);
  w.advance(10 * INTENT_FOCUS_DWELL_MS);
  assert.deepEqual(w.reads, []);
  // The pointer and the focus keep their own dwell: one does not cancel the other.
  w.intent.focus("/team/1/2024");
  w.intent.hover("/team/2/2024");
  w.intent.hover(null);
  w.advance(INTENT_FOCUS_DWELL_MS);
  assert.deepEqual(w.reads, ["team/1/2024"]);
});

test("one intent read per destination per store lifetime", async () => {
  const w = intents();
  w.intent.press("/team/254/2024");
  await w.answerAll();
  w.intent.press("/team/254/2024");
  w.intent.focus("/team/254/2024");
  w.advance(INTENT_FOCUS_DWELL_MS);
  assert.deepEqual(w.reads, ["team/254/2024"]);
  // A match page reads its event's file: the same destination as the event page.
  w.intent.press("/event/2024cada");
  w.intent.press("/match/2024cada_qm4");
  assert.deepEqual(w.reads, ["team/254/2024", "event/2024cada"]);
  await w.answerAll();
  w.advance(FRESH_MS);
  w.intent.press("/team/254/2024");
  assert.deepEqual(w.reads.at(-1), "team/254/2024");
  assert.equal(w.reads.length, 3);
});

test("maxRequests: the most requests a read's address can send", () => {
  // A live copy: one. A probed event of a live year: the live copy, the index, the file.
  assert.equal(maxRequests(`team_years/${CURR}.part=0`, CURR, T0), 1);
  assert.equal(maxRequests("event/2027aaa", CURR, T0), 3);
  // Through the index: the index and the file; team files also their team part file.
  assert.equal(maxRequests("event/2024casj", CURR, T0), 2);
  assert.equal(maxRequests("team/254/2024", CURR, T0), 3);
  assert.equal(maxRequests("team/254", CURR, T0), 3);
  // A season figures file, read only beside its event (a companion), whose read asks for
  // the index: a live season's probed (its live copy and file), a past season's (its file).
  assert.equal(maxRequests(`season_figures/${CURR}`, CURR, T0, `event/${CURR}aaa`), 2);
  assert.equal(maxRequests("season_figures/2024", CURR, T0, "event/2024casj"), 1);
});

test("an intent read weighs a companion read beside its file", async () => {
  const weights = [];
  const w = world();
  fill(w);
  const deps = {
    ...w.intentDeps,
    // The browser's gate (storage.tsx's startIntentRead) passes a companion's file.
    read: (p, f) => {
      weights.push([p, maxRequests(p, CURR, T0, f.kind === "of" ? f.path : undefined)]);
      return w.intentDeps.read(p, f);
    },
  };
  await readPageFirst(destinationOf("/event/2024casj", CURR), deps);
  assert.deepEqual(weights, [
    ["event/2024casj", 2],
    ["season_figures/2024", 1],
  ]);
});

test("an event page's intent read needs the event page's reads", async () => {
  const w = world();
  const { readEventFile: _, ...deps } = w.intentDeps;
  await assert.rejects(readPageFirst(destinationOf("/event/2024casj", CURR), deps), /readEventFile is not a function/);
  assert.deepEqual(w.calls, []);
});

test("the bound counts requests: two past-season team links fill it, a third starts nothing", async () => {
  assert.equal(INTENT_MAX_REQUESTS, 6);
  const w = intents();
  w.intent.press("/team/1/2024");
  w.intent.press("/team/2/2024");
  w.intent.press("/team/3/2024");
  assert.deepEqual(w.reads, ["team/1/2024", "team/2/2024"]);
  assert.equal(w.most(), 6);
  await w.answerAll();
  // The dropped intent was not recorded: a new intent for it starts now.
  w.intent.press("/team/3/2024");
  assert.deepEqual(w.reads, ["team/1/2024", "team/2/2024", "team/3/2024"]);
});

test("a current-season team page's event files wait for room; never more than the bound in flight", async () => {
  const w = intents({ shown: "/" });
  w.intent.press("/team/254");
  w.intent.press("/event/2024casj");
  await w.answerAll();
  // Every file read of both intent reads ran, and the requests in flight never passed 6.
  assert.deepEqual(w.reads, ["team/254/2027", "event/2024casj"]);
  assert.deepEqual(w.asked().sort(), [
    "event/2024casj",
    "event/2027aaa",
    "event/2027bbb",
    "event/2027ccc",
    "team/254",
    `team_years/${CURR}.part=0`,
  ]);
  assert.ok(w.most() <= INTENT_MAX_REQUESTS, `most in flight ${w.most()}`);
});

test("header links: one intent read per page per minute, none for the page shown", async () => {
  const w = intents({ shown: "/" });
  for (const path of ["/", "/teams", "/events", "/matches", "/records"]) w.intent.press(path);
  w.intent.hover("/events");
  w.advance(INTENT_DWELL_MS);
  assert.deepEqual(w.reads, ["teams/2027", "events/2027", "matches", "records:records/2027/holders"]);
  // Their files' requests (1, 2, 2 and 1) fill the bound of 6 together.
  assert.deepEqual(w.asked().sort(), [
    "events/2027",
    "records/2027/holders",
    "team_years/2027.limit=100.metric=epa",
    "upcoming_matches.limit=20.metric=predicted_time",
  ]);
  assert.equal(w.most(), INTENT_MAX_REQUESTS);
  await w.answerAll();
  w.advance(FRESH_MS);
  w.intent.press("/events");
  assert.deepEqual(w.reads.at(-1), "events/2027");
  assert.equal(w.reads.length, 5);
});

test("save-data and slow connections start none", () => {
  for (const connection of [{ saveData: true }, { effectiveType: "2g" }, { effectiveType: "slow-2g" }]) {
    const w = intents({ connection });
    w.intent.press("/teams");
    w.intent.press("/records");
    w.intent.press("/team/254/2024");
    w.intent.hover("/event/2024casj");
    w.intent.focus("/event/2024cada");
    w.advance(INTENT_FOCUS_DWELL_MS);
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

test("a failed network read is silent and frees its place", async () => {
  const w = intents();
  w.intent.press("/team/1/2024");
  w.intent.press("/team/2/2024");
  w.files.forEach((f) => f.resolve({ status: "missing", path: f.path }));
  await w.answerAll();
  w.intent.press("/team/3/2024");
  w.intent.press("/team/4/2024");
  assert.deepEqual(w.reads.slice(2), ["team/3/2024", "team/4/2024"]);
  assert.deepEqual(w.warnings, []);
});

test("an unexpected error in the intent path is reported once per visit", async () => {
  let n = 0;
  const w = intents({
    read: (dest) => {
      n += 1;
      if (n === 1) throw new Error("thrown");
      return Promise.reject(new Error(`rejected ${destinationKey(dest)}`));
    },
  });
  w.intent.press("/team/1/2024");
  w.intent.press("/team/2/2024");
  w.intent.press("/team/3/2024");
  await tick();
  w.intent.fault(new Error("from a listener"));
  assert.equal(n, 3);
  assert.equal(w.warnings.length, 1);
  assert.match(w.warnings[0][0], /Intent reads/);
  assert.equal(w.warnings[0][1].message, "thrown");
});

// The destination pages' readers (a chunk of their own) load ahead when the browser asks
// (intentReads.ts: the first page drawn, the browser idle), so an intent read does not first
// wait for their code; never under save-data or 2g; a failure to load them is a fault.
test("the destination pages' readers load ahead when asked, never when saving data, and a failure is a fault", async () => {
  let loads = 0;
  const w = intents({ prepare: () => (loads += 1, Promise.resolve()) });
  w.intent.prepare();
  assert.equal(loads, 1);
  const saving = intents({ connection: { saveData: true }, prepare: () => (loads += 1, Promise.resolve()) });
  saving.intent.prepare();
  assert.equal(loads, 1);
  const failing = intents({ prepare: () => Promise.reject(new Error("Loading chunk 8333 failed.")) });
  failing.intent.prepare();
  await tick();
  assert.equal(failing.warnings.length, 1);
  assert.equal(failing.warnings[0][1].message, "Loading chunk 8333 failed.");
});

test("addresses that show no data page start nothing", () => {
  const w = intents();
  for (const path of ["/compare", "/team/frc254", "/team/254b", "/blog/epa", "/records/epa", "/docs/api"]) {
    w.intent.press(path);
  }
  assert.deepEqual(w.reads, []);
});

test("inSiteLinkPath: another origin, a link that opens elsewhere or a download is no in-site link", () => {
  const site = "https://site.example";
  const link = (o) => ({ origin: site, target: "", download: false, pathname: "/team/254/2024", ...o });
  assert.equal(inSiteLinkPath(link({}), site), "/team/254/2024");
  assert.equal(inSiteLinkPath(link({ target: "_self" }), site), "/team/254/2024");
  assert.equal(inSiteLinkPath(link({ origin: "https://other.example" }), site), null);
  assert.equal(inSiteLinkPath(link({ target: "_blank" }), site), null);
  assert.equal(inSiteLinkPath(link({ download: true }), site), null);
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
  assert.equal(d("/team/254/2024/extra"), null);
  // The header's pages: the current season, and the Records page's All records view,
  // whose one source is its record holders file (never the mirror's server).
  assert.deepEqual(d("/"), { kind: "home" });
  assert.deepEqual(d("/teams"), { kind: "teams", year: CURR });
  assert.deepEqual(d("/events/"), { kind: "events", year: CURR });
  assert.deepEqual(d("/matches"), { kind: "matches" });
  assert.deepEqual(d("/records"), { kind: "records", source: { kind: "file", path: `records/${CURR}/holders` } });
  assert.equal(d("/compare"), null);
  const keys = ["/", "/teams", "/events", "/matches", "/records", "/event/2027aaa"].map((p) => destinationKey(d(p)));
  assert.equal(new Set(keys).size, keys.length, "each header page its own destination");
  assert.equal(destinationKey(d("/match/2024casj_qm1")), destinationKey(d("/event/2024casj")));
  assert.equal(teamPageYear(undefined, CURR), CURR);
  assert.equal(teamPageYear(["2024"], CURR), CURR);
  assert.equal(teamPageYear("2024", CURR), 2024);
});

test("lastSeasonOf: the season a team page moves to when the team has no entry for the one asked", () => {
  const team = (years) => ({ status: "ok", data: { team: { team: 1 }, team_years: years.map((year) => ({ year })) } });
  assert.equal(lastSeasonOf(team([2019, 2024, 2022]), CURR), 2024);
  assert.equal(lastSeasonOf(team([2024]), 2024), null);
  assert.equal(lastSeasonOf(team([]), CURR), null);
  assert.equal(lastSeasonOf({ status: "missing", path: "team/1" }, CURR), null);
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
// A held key answers when released; a failing key answers missing once.
function world() {
  const calls = [];
  const index = new Map();
  const live = new Map();
  const failOnce = new Set();
  const holds = new Map();
  const answer = async (key, map, path) => {
    if (holds.has(key)) await holds.get(key);
    if (failOnce.delete(key)) return { status: "missing", path };
    const v = map.get(path);
    return v === undefined ? { status: "missing", path } : { status: "ok", data: structuredClone(v) };
  };
  const reader = {
    readWithAddress: async (p) => {
      calls.push(`read ${p}`);
      return { result: await answer(`read ${p}`, index, p), address: `${p}@1` };
    },
    resolve: async (p) => `${p}@1`,
    readLive: async (p) => {
      calls.push(`live ${p}`);
      return answer(`live ${p}`, live, p);
    },
    readProbe: async (p) => {
      calls.push(`probe ${p}`);
      const l = await answer(`probe ${p}`, live, p);
      return l.status === "ok" ? { result: l, address: null } : { result: await answer(`probe ${p}`, index, p), address: `${p}@1` };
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
    timer: () => undefined,
    storeSilent: () => undefined,
    readThrew: (e) => {
      throw e;
    },
  });
  // As the event and team pages, and intent reads toward them, install them.
  store.installCompanions(seasonFiguresCompanions);
  // The page's deps, and an intent read's: the same functions, its reads marked intent.
  const deps = {
    currYear: CURR,
    read: (p, f) => store.readFreshOrSettled(p, f),
    peek: (p) => store.peekStored(p),
    rehint: (p, f) => store.rehint(p, f),
    readEventFile: readOnePublish,
  };
  const intentDeps = { ...deps, read: (p, f) => store.readFreshOrSettled(p, f, { intent: true }) };
  const hold = (key) => {
    let release;
    holds.set(key, new Promise((r) => (release = r)));
    return () => {
      holds.delete(key);
      release();
    };
  };
  return { calls, index, live, failOnce, deps, intentDeps, hold };
}

function fill(w) {
  w.index.set("team/254/2024", { team: { team: 254 }, team_year: { team: 254, year: 2024 } });
  w.index.set("event/2024casj", eventFile("2024casj", "2024-03-01", "2024-03-03"));
  // Each season's season figures file, read with its event files: at its live copy and
  // through the index while live, through the index once past.
  w.index.set("season_figures/2024", { year: { year: 2024 }, norm_epa: null });
  w.live.set("season_figures/2027", { year: { year: CURR }, norm_epa: null });
  w.index.set("season_figures/2027", { year: { year: CURR }, norm_epa: null });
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
  // Team 604 has no row in the current season part: its page moves to its last season.
  w.index.set("team/604", { team: { team: 604 }, team_years: [{ year: 2019 }, { year: 2024 }] });
  w.index.set("team/604/2024", { team: { team: 604 }, team_year: { team: 604, year: 2024 } });
}

// The page's own steps for a team page, as pagesContent/team/main.tsx takes them: its
// season, and on not_found team/{n} (settled) and the season lastSeasonOf names.
async function teamPageSteps(w, team, year) {
  const first = await readTeamPage(team, year, w.deps);
  if (first.status !== "not_found") return first;
  const next = lastSeasonOf(await w.deps.read(`team/${team}`, { kind: "given", windows: [] }), year);
  return next ? readTeamPage(team, next, w.deps) : first;
}

test("an intent read and then the page's own read make each request once", async () => {
  for (const [address, expected] of [
    ["/team/254/2024", ["read team/254/2024"]],
    // An event page: its event file and its season figures file.
    ["/event/2024casj", ["read event/2024casj", "read season_figures/2024"]],
    ["/match/2024casj_qm1", ["read event/2024casj", "read season_figures/2024"]],
    // The current season: the season part and team/{n} together, then the row's event
    // files (the second stage), each at the address its window gives, and their season's
    // season figures file once, beside the first.
    [
      "/team/254",
      [
        "live team_years/2027.part=0",
        "read team/254",
        "live event/2027aaa",
        "live season_figures/2027",
        "read event/2027bbb",
      ],
    ],
    // No row this season: the page moves to the team's last season, and so does the
    // intent read.
    ["/team/604", ["live team_years/2027.part=0", "read team/604", "read team/604/2024"]],
  ]) {
    const w = world();
    fill(w);
    const dest = destinationOf(address, CURR);
    await readPageFirst(dest, w.intentDeps);
    await tick();
    assert.deepEqual([...w.calls].sort(), [...expected].sort(), `${address}: intent read`);
    // The page opens: its own reads, by the same functions, ask the network for nothing.
    const page =
      dest.kind === "team"
        ? await teamPageSteps(w, dest.team, dest.year)
        : await readOnePublish(dest.kind === "match" ? dest.event : dest.key, w.deps.read);
    assert.equal(page.status, "ok", address);
    assert.deepEqual([...w.calls].sort(), [...expected].sort(), `${address}: page read`);
  }
});

test("a header link's intent read and then the page's own reads make each request once", async () => {
  const fillHeader = (w) => {
    w.live.set("home/listing", { unsettled: OPEN, weeks: [] });
    w.live.set("home/live", { unsettled: OPEN });
    w.live.set(`team_years/${CURR}.limit=100.metric=epa`, { team_years: [], unsettled: OPEN });
    w.index.set(`events/${CURR}`, { events: [{ key: "2027aaa", start_date: "2027-03-05", end_date: "2027-03-07" }] });
    w.index.set("team_to_events", { teams: { 254: ["2027aaa"] }, unsettled: OPEN });
    w.index.set(`upcoming_matches.limit=20.metric=${UPCOMING_FIRST_SORT}`, []);
    w.live.set(`records/${CURR}/holders`, { unsettled: OPEN });
  };
  // The page's own reads, as its fetchers make them (api/home.ts, teams.tsx, events.tsx,
  // matches.tsx, records.ts), by the same functions.
  const pageReads = {
    "/": (read) => [homeFile(homePaths.listing), homeFile(homePaths.live)].map((f) => readFile(f, read)),
    "/teams": (read) => [readFile(seasonTeamsFile(CURR, 100, CURR), read)],
    "/events": (read, follows) => [
      readFile(seasonEventsFile(CURR), read),
      ...[eventsOrderFiles(CURR, CURR, { followsTeam: follows, placeKnown: false }).teamEvents]
        .filter((f) => f !== null)
        .map((f) => readFile(f, read)),
    ],
    "/matches": (read) => [readFile(upcomingFile(UPCOMING_FIRST_SORT), read)],
    "/records": (read) => [
      readRecordsView(recordsFirstSource(CURR), {
        currYear: CURR,
        read,
        readServer: () => assert.fail("a head start never asks the mirror's server"),
      }),
    ],
  };
  for (const [address, follows, expected] of [
    ["/", false, ["live home/listing", "live home/live"]],
    ["/teams", false, [`live team_years/${CURR}.limit=100.metric=epa`]],
    ["/events", false, [`read events/${CURR}`]],
    ["/events", true, [`read events/${CURR}`, "read team_to_events"]],
    ["/matches", false, [`read upcoming_matches.limit=20.metric=${UPCOMING_FIRST_SORT}`]],
    ["/records", false, [`live records/${CURR}/holders`]],
  ]) {
    const w = world();
    fillHeader(w);
    await readPageFirst(destinationOf(address, CURR), { ...w.intentDeps, followsTeam: follows });
    await tick();
    assert.deepEqual([...w.calls].sort(), [...expected].sort(), `${address}: intent read`);
    const results = await Promise.all(pageReads[address](w.deps.read, follows));
    assert.deepEqual(results.map((r) => r.status), results.map(() => "ok"), address);
    assert.deepEqual([...w.calls].sort(), [...expected].sort(), `${address}: page read`);
  }
});

test("an intent read still in flight is shared by the page's own read", async () => {
  const w = world();
  fill(w);
  const dest = destinationOf("/team/254/2024", CURR);
  const intent = readPageFirst(dest, w.intentDeps);
  const page = readTeamPage(254, 2024, w.deps);
  await Promise.all([intent, page]);
  assert.deepEqual(w.calls, ["read team/254/2024"]);
});

test("a page read sharing an intent read that fails makes its own request at once", async () => {
  const w = world();
  fill(w);
  w.failOnce.add("read team/254/2024");
  const release = w.hold("read team/254/2024");
  const intent = readPageFirst(destinationOf("/team/254/2024", CURR), w.intentDeps);
  await tick();
  const page = readTeamPage(254, 2024, w.deps);
  await tick();
  assert.deepEqual(w.calls, ["read team/254/2024"], "the page shares the request in flight");
  release();
  assert.equal((await intent).status, "missing");
  assert.equal((await page).status, "ok");
  assert.deepEqual(w.calls, ["read team/254/2024", "read team/254/2024"]);
  // A page read that shares a failing page read gets its failure, as before.
  const v = world();
  fill(v);
  v.failOnce.add("read event/2024casj");
  const [a, b] = await Promise.all([readOnePublish("2024casj", v.deps.read), readOnePublish("2024casj", v.deps.read)]);
  assert.deepEqual([a.status, b.status], ["missing", "missing"]);
  assert.deepEqual(v.calls, ["read event/2024casj", "read season_figures/2024"]);
});

test("a failed intent read leaves the page's own read to read again", async () => {
  const w = world();
  fill(w);
  w.failOnce.add("read team/254/2024");
  const intent = await readPageFirst(destinationOf("/team/254/2024", CURR), w.intentDeps);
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
  assert.match(text("pagesContent/team/main.tsx"), /lastSeasonOf\(/);
  // The header pages: each fetcher reads its file by the page kind's function, and no
  // other file names those paths or freshness rules.
  assert.match(text("api/home.ts"), /readFile<T>\(homeFile\(path\)/);
  assert.match(text("api/home.ts"), /homePaths\.listing[\s\S]*homePaths\.live/);
  assert.match(text("api/teams.tsx"), /export function getYearTeamYears[\s\S]*?seasonTeamsFile\(/);
  assert.match(text("api/events.tsx"), /export function getYearEvents[\s\S]*?seasonEventsFile\(/);
  assert.match(text("api/events.tsx"), /export function getOrderFile[\s\S]*?readFile<T>\(f, readFreshOrSettled\)/);
  assert.match(text("api/matches.tsx"), /export function getUpcomingMatches[\s\S]*?upcomingFile\(/);
  assert.match(text("pages/events/index.tsx"), /orderReadsStart\(/);
  assert.match(text("pagesContent/events/order.ts"), /export function orderReadsStart[\s\S]*?eventsOrderFiles\(/);
  assert.deepEqual(callers(/\b(teamEventsPath|eventPlacesPath)\(/), ["api/core/pageReads.ts", "api/core/teamEvents.ts"]);
  assert.match(text("pagesContent/matches/upcoming.tsx"), /sortMatches: UPCOMING_FIRST_SORT/);
  assert.match(text("api/records.ts"), /readRecordsView</);
  assert.match(text("pagesContent/records/page.tsx"), /recordsSource\(/);
  assert.deepEqual(callers(/"home\/(listing|live)"/), ["api/core/pageReads.ts", "api/earlyReads.ts", "home/homeLogic.ts"]);
  assert.deepEqual(callers(/\b(seasonEventsFreshness|teamEventsFreshness|LIVE_LIST)\b/), [
    "api/core/pageReads.ts",
    "api/core/store.ts",
    "api/core/teamEvents.ts",
  ]);
  assert.deepEqual(callers(/\bpaths\.(yearEvents|upcoming)\(/), ["api/core/pageReads.ts"]);
  assert.deepEqual(callers(/\bpaths\.yearTeamYears\(/), ["api/core/pageReads.ts", "pages/teams/index.tsx"]);
  assert.deepEqual(callers(/\bidleSetFiles\(/), ["api/core/idleSet.ts"]);
  assert.match(text("api/core/idleSet.ts"), /flatMap\(\(d\) => pageFiles\(d, ctx\)\)/);
  assert.match(text("api/intentReads.ts"), /makeIntentReads\(\{[\s\S]*read: startIntentRead/);
  assert.match(text("api/storage.tsx"), /export function startIntentRead[\s\S]*?readPageFirst\(/);
  // An event page's first reads are one function, loaded only where event files are read:
  // intent reads toward a team, event or match page load it and weigh its companion read
  // beside its file. The same load, ahead, once the first page is drawn and the browser idle.
  assert.deepEqual(callers(/\bfunction readEventFile\(/), ["api/core/seasonFigures.ts"]);
  assert.match(
    text("api/storage.tsx"),
    /export function startIntentRead[\s\S]*?freshness\.kind === "of" \? freshness\.path : undefined[\s\S]*?prepareIntentReads\(\)[\s\S]*?installSeasonFigures\(\);[\s\S]*?readEventFile: m\.readIntentEventFile/
  );
  assert.match(text("api/storage.tsx"), /export function prepareIntentReads\(\) \{\s*return import\("\.\/intentPageReads"\);/);
  assert.match(text("api/intentReads.ts"), /prepare: prepareIntentReads/);
  assert.match(text("api/intentReads.ts"), /whenContentDrawn\(\(start\) => \{\s*if \(start === "drawn"\) whenQuiet\(\(\) => intent\.prepare\(\)\);/);
  assert.match(
    text("api/intentPageReads.ts"),
    /export function readIntentEventFile[\s\S]*?installSeasonFigures\(\);\s*return readEventFile\(key, read, rejoin\("intent"\)\);/
  );
});
