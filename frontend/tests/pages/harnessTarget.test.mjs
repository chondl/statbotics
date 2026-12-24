// The contained page-load measurement measures what it says
// (docs/superpowers/research/2026-12-11-page-load-performance/harness/contained.mjs): the
// runner's addresses come from one setting, its statistics and pass rule are the plan's, every
// entry path of the design's table is a cell, and representative cells, run in a real
// browser over the fakes, send the requests the design's table gives for the build the
// export is. Only the last needs the export and the browser: it shows the harness's
// addresses, fixture states, clock and moves reach the pages it names, which no unit test of
// the harness can.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { createRequire } from "node:module";
import { test } from "node:test";

import { DATA_ORIGIN, OUT_DIR, SITE_ORIGIN, suite } from "./suite.mjs";

const require = createRequire(import.meta.url);
const HARNESS = new URL("../../../docs/superpowers/research/2026-12-11-page-load-performance/harness/", import.meta.url);
const RUN = require(new URL("run.js", HARNESS).pathname);
const { CONTAINED, CONTAINED_MOVES, OPEN_CASE, STORED_BEFORE } = require(new URL("scenarios.js", HARNESS).pathname);
const C = await import(new URL("contained.mjs", HARNESS).href);

test("the runner's target: the live mirror unless both addresses are set", () => {
  assert.deepEqual(RUN.targetOf({}), RUN.LIVE);
  assert.deepEqual(RUN.targetOf({ PERF_SITE: SITE_ORIGIN, PERF_DATA: DATA_ORIGIN + "/" }), { site: SITE_ORIGIN, data: DATA_ORIGIN });
  assert.throws(() => RUN.targetOf({ PERF_SITE: SITE_ORIGIN }), /PERF_DATA is missing/);
  assert.throws(() => RUN.targetOf({ PERF_SITE: SITE_ORIGIN, PERF_DATA: DATA_ORIGIN + "/v2" }), /must be an origin/);
  // No address is written in anywhere else in the runner.
  const text = readFileSync(new URL("run.js", HARNESS), "utf8");
  const hosts = text.split("\n").filter((l) => /popcornpenguins\.com/.test(l));
  assert.deepEqual(hosts.map((l) => l.trim().slice(0, 12)), ["const LIVE ="]);

  RUN.setTarget({ site: SITE_ORIGIN, data: DATA_ORIGIN });
  assert.equal(RUN.target().dataHost, new URL(DATA_ORIGIN).host);
  const rec = RUN.buildRecord(
    { url: SITE_ORIGIN + "/" },
    { nav: null, url: SITE_ORIGIN + "/", rows: 0, perf: { cd: 5, bins: [{ url: `${DATA_ORIGIN}/manifest.bin`, bytes: 1 }] } },
    [],
    0
  );
  assert.equal(rec.bins[0].url, "/manifest.bin");
});

test("the pass rule: the new median within the earlier median plus the larger interquartile range", () => {
  assert.equal(C.median([5, 1, 3]), 3);
  assert.equal(C.iqr([1, 2, 3, 4, 5, 6, 7]), 3);
  const e = { times: [100, 101, 102, 103, 104, 105, 106], notDrawn: 0 };
  assert.equal(C.judge(e, { times: [106, 106, 106, 106, 106, 106, 106], notDrawn: 0 }).pass, true);
  assert.equal(C.judge(e, { times: [107, 107, 107, 107, 107, 107, 107], notDrawn: 0 }).pass, false);
  // The new build's own spread widens the bound.
  assert.equal(C.judge(e, { times: [90, 100, 104, 107, 110, 115, 120], notDrawn: 0 }).bound, 103 + 10.5);
  assert.equal(C.judge(e, { ...e, notDrawn: 1 }).pass, false);
});

test("run by run: a cell slower in nearly every paired run by more than a few ms is a consistent cost", () => {
  const e = { 1: 100, 2: 110, 3: 120, 4: 100, 5: 105, 6: 130, 7: 100 };
  // Slower in 6 of 7 runs, median difference 12 ms: a consistent cost whatever the pass rule.
  const n = { 1: 112, 2: 122, 3: 140, 4: 106, 5: 117, 6: 120, 7: 113 };
  const p = C.paired(e, n);
  assert.deepEqual(p, { runs: 7, slower: 6, medianDiff: 12 });
  assert.equal(C.consistentCost(p), true);
  // Slower in every run but by a median of 5 ms: within the measurement's grain.
  assert.equal(C.consistentCost({ runs: 7, slower: 7, medianDiff: 5 }), false);
  // A median of 20 ms but slower in only 5 of 7 runs.
  assert.equal(C.consistentCost({ runs: 7, slower: 5, medianDiff: 20 }), false);
  // Only the runs both builds drew are paired.
  assert.deepEqual(C.paired({ 1: 100, 2: 100 }, { 2: 90, 3: 300 }), { runs: 1, slower: 0, medianDiff: -10 });
});

test("the new build is timed over two named file states: as served until ship 3, and after it", async () => {
  const S = await suite();
  assert.deepEqual(Object.keys(C.FILE_STATES), ["embedded", "left_out"]);
  for (const state of Object.values(C.FILE_STATES)) assert.ok(S.fx.states[state], state);
  // The earlier build always reads the files as served now.
  assert.equal(C.BUILD_STATE.earlier, C.FILE_STATES.embedded);
  // Over `embedded` files the event file carries the old fields: the new build asks for the
  // season figures file in the event file's stage and does not wait for it, so it may come
  // either side of content drawn; every other request is as over `left_out` files.
  const spec = CONTAINED.find((s) => s.id === "team-254").modes.cold;
  const left = C.expectedOf(spec, "new", null, "left_out");
  const carried = C.expectedOf(spec, "new", null, "embedded");
  const plain = (list) => list.filter((t) => !/season_figures/.test(t));
  assert.deepEqual(plain(carried.before), plain(left.before));
  assert.deepEqual(plain(carried.after), plain(left.after));
  for (const t of [...carried.before, ...carried.after].filter((t) => /season_figures/.test(t))) assert.ok(t.startsWith("?"), t);
  const live = C.expectedOf(CONTAINED.find((s) => s.id === "event-live").modes.cold, "new", null, "embedded");
  assert.ok(live.before.includes("?live/season_figures/2027") && live.after.includes("?live/season_figures/2027"));
});

test("requests compared with the design's tokens", () => {
  const id = (t) => t;
  assert.deepEqual(C.compareRequests(["a", "b 404", "c"], ["a", "b 404", "?c", "?d"], id), { missing: [], unexpected: [] });
  assert.deepEqual(C.compareRequests(["a", "x"], ["a", "b"], id), { missing: ["b"], unexpected: ["x"] });
  assert.deepEqual(C.compareRequests(["b"], ["a|b"], id), { missing: [], unexpected: [] });
  assert.deepEqual(C.compareRequests([], ["a|b"], id), { missing: ["a|b"], unexpected: [] });
  assert.deepEqual(C.compareRequests(["a", "a"], ["a"], id), { missing: [], unexpected: ["a"] });
});

test("every entry path of the design's table is a cell, and the open case holds the season figures file", async () => {
  const ids = [...CONTAINED.map((s) => s.id), ...CONTAINED_MOVES.map((m) => m.id)];
  for (const id of ["event-live", "match-live", "event-settled", "event-past", "match-past", "team-254", "ev-ev", "ev-match", "match-ev", "team-ev", "teams-team", "team-summary", "teams-compare", "compare", "compare-warm", "home", "teams", "events", "records", "team-254-2024"]) {
    assert.ok(ids.includes(id), `no cell ${id}`);
  }
  for (const id of ["event-live", "match-live", "team-254"]) {
    assert.deepEqual(Object.keys(CONTAINED.find((s) => s.id === id).modes), ["cold", "inside", "after"], id);
  }
  const S = await suite();
  assert.equal(OPEN_CASE.key, "live/season_figures/2027.bin");
  assert.equal(OPEN_CASE.waitMs, 150);
  for (const state of Object.values(C.BUILD_STATE)) assert.ok(S.fx.states[state].objects.has(OPEN_CASE.key), state);
  // The event file the open case runs ahead of has a live copy in the new build's state.
  assert.ok(S.fx.states[C.BUILD_STATE.new].objects.has("live/event/2027aaa.bin"));
});

// --- in the browser, over the export the suite runs ---

const S = await suite();
const BUILD = C.readsSeasonFigures(OUT_DIR) ? "new" : "earlier";
const STATE = C.BUILD_STATE[BUILD];
const ENV = { browser: S.browser, data: S.data };
const resolve = (t) => C.resolveToken(t, STATE, S.fx);

function assertAsDesigned(r, spec, raced = null) {
  const exp = C.expectedOf(spec, BUILD, raced);
  for (const phase of ["before", "after"]) {
    const d = C.compareRequests(r.requests[phase], exp[phase], resolve);
    assert.deepEqual(d, { missing: [], unexpected: [] }, `${BUILD} build, ${r.cell} ${r.mode}, ${phase} content drawn: ${JSON.stringify(r.requests[phase])}`);
  }
}

// The cells that show the harness measures what it says: a cold load and a warm one (the
// reload past the minute, the harness's clock across documents) of the unsettled event, and
// a cold load of each other page kind that gains a request (match, current-season team page);
// the move below is Compare's, the fourth such kind. Every cell and mode is checked against
// the design's table by the measurement's own run (`contained.mjs`, each cell's first run),
// so this file keeps the suite's share small.
const CELLS = { "event-live": ["cold", "after"], "match-live": ["cold"], "team-254": ["cold"] };
const MOVES = ["compare"];
test("the representative cells are cells of the measurement", () => {
  for (const [id, modes] of Object.entries(CELLS)) {
    const sc = CONTAINED.find((s) => s.id === id);
    assert.ok(sc, `no cell ${id}`);
    for (const m of modes) assert.ok(sc.modes[m], `${id} has no mode ${m}`);
  }
  for (const id of MOVES) assert.ok(CONTAINED_MOVES.some((m) => m.id === id), `no move ${id}`);
});

for (const sc of CONTAINED.filter((s) => s.id in CELLS)) {
  test(`cell ${sc.id}: the design's requests (${BUILD} build)`, async () => {
    RUN.setTarget({ site: SITE_ORIGIN, data: DATA_ORIGIN });
    S.data.use(STATE);
    try {
      const modes = CELLS[sc.id];
      const rs = await C.runLoad(ENV, sc, { profile: "direct", build: BUILD, run: 1, modes });
      for (const r of rs) {
        assert.ok(r.ok, `${sc.id} ${r.mode}: content not drawn`);
        assertAsDesigned(r, sc.modes[r.mode], r.mode === "cold" ? null : sc.modes.cold);
      }
    } finally {
      S.data.reset();
    }
  });
}

for (const mv of CONTAINED_MOVES.filter((m) => MOVES.includes(m.id))) {
  test(`move ${mv.id}: the design's requests (${BUILD} build)`, async () => {
    RUN.setTarget({ site: SITE_ORIGIN, data: DATA_ORIGIN });
    S.data.use(STATE);
    try {
      const [r] = await C.runMove(ENV, mv, { profile: "direct", build: BUILD, run: 1 });
      assert.ok(r.ok, `${mv.id}: content not drawn after the step`);
      assert.ok(r.cd >= 0, `${mv.id}: timed from the step`);
      assertAsDesigned(r, mv.expect);
    } finally {
      S.data.reset();
    }
  });
}

// The cell of a browser that visited before ship 2 (STORED_BEFORE): here one export serves
// both steps (the measurement serves the earlier build for the first); the stored event file
// carries the old fields, so either build draws it past the minute with no request before
// content drawn. The timed load takes none of its scripts from the browser's cache: a
// returning visitor meets a new build's code after a deploy, so each build is timed fetching
// and compiling its own (the earlier build's cold load cached all of its code, and timing the
// earlier build's code from that cache against the new build's from the network made the
// cell 500 ms slower on `phone` for code alone).
test(`cell ${STORED_BEFORE.id}: the design's requests (${BUILD} build)`, async () => {
  RUN.setTarget({ site: SITE_ORIGIN, data: DATA_ORIGIN });
  try {
    const [r] = await C.runStoredBefore(ENV, async () => undefined, { profile: "direct", build: BUILD, run: 1 });
    assert.ok(r.ok, `${STORED_BEFORE.id}: content not drawn`);
    assert.ok(r.scripts > 0, "the timed load's scripts were not recorded");
    assert.equal(r.scriptsFromCache, 0, `${r.scriptsFromCache} of ${r.scripts} scripts from the browser's cache`);
    const exp = C.expectedOf(STORED_BEFORE.expect, BUILD);
    for (const phase of ["before", "after"]) {
      const d = C.compareRequests(r.requests[phase], exp[phase], (t) => C.resolveToken(t, C.BUILD_STATE.earlier, S.fx));
      assert.deepEqual(d, { missing: [], unexpected: [] }, `${phase} content drawn: ${JSON.stringify(r.requests[phase])}`);
    }
  } finally {
    S.data.reset();
  }
});

test(`the open case: the season figures file answered after the event file (${BUILD} build)`, async () => {
  RUN.setTarget({ site: SITE_ORIGIN, data: DATA_ORIGIN });
  S.data.use(STATE);
  const sc = CONTAINED.find((s) => s.id === OPEN_CASE.scenario);
  const mark = S.data.mark();
  S.data.waitMs(OPEN_CASE.key, OPEN_CASE.waitMs);
  try {
    const [r] = await C.runLoad(ENV, sc, { profile: "direct", build: BUILD, run: 1, modes: [OPEN_CASE.mode] });
    assert.ok(r.ok);
    const log = S.data.since(mark);
    const held = log.find((e) => e.path === OPEN_CASE.key);
    const event = log.find((e) => e.path === "live/event/2027aaa.bin");
    if (BUILD === "earlier") assert.equal(held, undefined, "the earlier build reads no season figures file");
    else assert.ok(held.answeredSeq > event.answeredSeq, "the held file answered after the event file");
  } finally {
    S.data.reset();
  }
});
