// What the Records page reads (the Records interface, sections 2 and 3, and R4.11): every
// view reads exactly one source, a record file at its fixed address under the fresh-or-
// settled rule, or (a filtered match board) the mirror's server, whose answer's `records`
// key the page reads.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";

import { addressFor } from "../src/api/core/paths.ts";
import {
  answerRecords,
  readRecordsView,
  recordsFreshness,
  recordsPaths,
  recordsSource,
} from "../src/api/core/records.ts";
import { isFixedPath, liveKey, resolvePath } from "../src/api/core/resolve.ts";
import { OWN_WINDOWS, SETTLED } from "../src/api/core/store.ts";
import { yearFromPath } from "../src/api/yearFromPath.ts";
import { boardBySlug } from "../src/pagesContent/records/boards.ts";
import { normalize } from "../src/pagesContent/records/logic.ts";

const CURR = 2027;
const ctx = { currYear: CURR, defaultYear: CURR, breakdown: null };
const view = (slug, query) => {
  const board = slug ? boardBySlug(slug) : null;
  return { board, params: normalize(board, query, ctx) };
};
const src = (slug, query) => {
  const v = view(slug, query);
  return recordsSource(v.board, v.params, CURR);
};
const fixture = (name) =>
  JSON.parse(readFileSync(new URL(`./fixtures/records/${name}.json`, import.meta.url), "utf8"));

test("the record files' paths", () => {
  assert.equal(recordsPaths.holders(2026), "records/2026/holders");
  assert.equal(recordsPaths.matches(2026), "records/2026/matches");
  assert.equal(recordsPaths.teams(2026), "records/2026/teams");
  assert.equal(recordsPaths.regions(2026), "records/2026/regions");
  assert.equal(recordsPaths.allTeams(), "records/all/teams");
});

test("each view's one source", () => {
  assert.deepEqual(src(null, { year: "2026", week: "3" }), { kind: "file", path: "records/2026/holders" });
  assert.deepEqual(src("biggest-upsets", { year: "2026" }), { kind: "file", path: "records/2026/matches" });
  assert.deepEqual(src("best-records", { year: "2026", state: "CA", week: "9" }), {
    kind: "file",
    path: "records/2026/teams",
  });
  assert.deepEqual(src("win-streaks", { year: "all", state: "CA" }), { kind: "file", path: "records/all/teams" });
  assert.deepEqual(src("most-unpredictable-events", { year: "2026", week: "3", state: "MI" }), {
    kind: "file",
    path: "records/2026/regions",
  });
  assert.deepEqual(src("strongest-countries", { year: "2019" }), { kind: "file", path: "records/2019/regions" });
  // A match board with a week, a region or a Comp Level asks the server; week 9 included.
  for (const q of [{ week: "3" }, { week: "9" }, { country: "USA" }, { state: "MI" }, { district: "fim" }, { playoff: "qual" }]) {
    const s = src("highest-scores", { year: "2026", ...q });
    assert.equal(s.kind, "server", JSON.stringify(q));
  }
  assert.deepEqual(src("biggest-upsets", { year: "2026", week: "3", state: "MI", playoff: "elim" }), {
    kind: "server",
    year: 2026,
    filters: { country: null, state: "MI", district: null, elim: "elim", week: 3 },
  });
  // Closest playoff finishes offers no Comp Level: dropped, so the file.
  assert.deepEqual(src("closest-playoff-finishes", { year: "2026", playoff: "qual" }), {
    kind: "file",
    path: "records/2026/matches",
  });
});

test("freshness: the current season's files and All time by their own windows, every other season settled", () => {
  assert.equal(recordsFreshness("records/2027/holders", CURR), OWN_WINDOWS);
  assert.equal(recordsFreshness("records/2027/teams", CURR), OWN_WINDOWS);
  assert.equal(recordsFreshness("records/all/teams", CURR), OWN_WINDOWS);
  assert.equal(recordsFreshness("records/2026/teams", CURR), SETTLED, "the trailing season is settled here");
  assert.equal(recordsFreshness("records/2019/matches", CURR), SETTLED);
});

test("record files sit at fixed addresses, never through the index", () => {
  const deps = { bucketUrl: "https://data.test", currYear: CURR, yearFromPath };
  for (const path of ["records/2027/holders", "records/2026/teams", "records/2010/matches", "records/all/teams"]) {
    assert.equal(isFixedPath(path), true, path);
    assert.equal(liveKey(path), path);
    assert.equal(addressFor(path, CURR, 0, null), "fixed");
    assert.deepEqual(resolvePath(path, null, null, deps), { kind: "url", url: `https://data.test/${path}.bin` });
  }
  assert.equal(yearFromPath("records/2026/holders"), 2026);
  assert.equal(yearFromPath("records/all/teams"), null);
});

function deps() {
  const calls = [];
  return {
    calls,
    deps: {
      currYear: CURR,
      read: async (path, freshness) => {
        calls.push(["read", path, freshness]);
        return { status: "ok", data: { path } };
      },
      readServer: async (year, filters) => {
        calls.push(["server", year, filters]);
        return { status: "ok", data: fixture("server-noteworthy-2026-week3-MI") };
      },
    },
  };
}

test("a default view reads exactly one file by the one read function, with its freshness", async () => {
  for (const [slug, q, path, freshness] of [
    [null, { year: "2027" }, "records/2027/holders", OWN_WINDOWS],
    ["highest-scores", { year: "2026" }, "records/2026/matches", SETTLED],
    ["epa-leaders", { year: "2026", part: "rp_1" }, "records/2026/teams", SETTLED],
    ["most-matches-played", { year: "all" }, "records/all/teams", OWN_WINDOWS],
    ["districts-against-regionals", { year: "2027" }, "records/2027/regions", OWN_WINDOWS],
  ]) {
    const w = deps();
    const v = view(slug, q);
    const got = await readRecordsView(recordsSource(v.board, v.params, CURR), w.deps);
    assert.deepEqual(w.calls, [["read", path, freshness]], `${slug} ${JSON.stringify(q)}`);
    assert.deepEqual(got, { status: "ok", data: { path } });
  }
});

test("a filtered match board asks the server once and reads the answer's `records`", async () => {
  const w = deps();
  const v = view("biggest-upsets", { year: "2026", week: "3", state: "MI" });
  const got = await readRecordsView(recordsSource(v.board, v.params, CURR), w.deps);
  assert.deepEqual(w.calls, [["server", 2026, { country: null, state: "MI", district: null, elim: null, week: 3 }]]);
  assert.equal(got.status, "ok");
  assert.deepEqual(Object.keys(got.data).sort(), Object.keys(fixture("server-noteworthy-2026-week3-MI").records).sort());
  assert.equal(got.data.upsets.length, 4);
});

test("a server answer that fails, or lacks `records`, is the status line with its path", () => {
  const path = "/noteworthy_matches/2026?state=MI&week=3";
  const failed = { status: "missing", path, httpStatus: 503 };
  assert.equal(answerRecords(failed, path), failed);
  assert.deepEqual(answerRecords({ status: "ok", data: { high_score: [] } }, path), {
    status: "missing",
    path,
    httpStatus: 200,
  });
  assert.deepEqual(answerRecords({ status: "ok", data: { records: { upsets: [] } } }, path), {
    status: "ok",
    data: { upsets: [] },
  });
});
