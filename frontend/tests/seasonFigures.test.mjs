// The event and match pages' join of an event file with its season figures file
// (src/api/core/seasonFigures.ts): the normalised-EPA computation held to the pipeline's
// over the shared vectors (backend/tests/data/norm_epa_vectors.json, written from the
// recorded season and checked against the pipeline by backend/tests/test_season_figures.py),
// and the join's results.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";

import { joinSeasonFigures, normEpa } from "../src/api/core/seasonFigures.ts";
import { seasonFiguresPathOf } from "../src/api/core/seasonFiguresReads.ts";

const VECTORS = JSON.parse(
  readFileSync(new URL("../../backend/tests/data/norm_epa_vectors.json", import.meta.url), "utf8")
);

test("normEpa gives every value of every shared vector, as the pipeline computed and rounded it", () => {
  let n = 0;
  const kinds = new Set();
  for (const c of VECTORS.cases) {
    kinds.add(c.kind);
    for (const [epa, value, note] of c.values) {
      assert.equal(normEpa(c.table, epa), value, `${c.name}: ${epa} (${note ?? ""})`);
      n += 1;
    }
  }
  // Both recorded season tables, the edges and the page suite's fixture tables.
  assert.deepEqual([...kinds].sort(), ["edges", "fixture", "season"]);
  assert.ok(n > 23_000, `only ${n} values`);
});

test("the season figures file of an event's season", () => {
  assert.equal(seasonFiguresPathOf("event/2027aaa"), "season_figures/2027");
  assert.equal(seasonFiguresPathOf("event/2002ca"), "season_figures/2002");
});

// A small table: 101 points from 0 to 100 EPA, normalised EPA 1000 + 10 × EPA.
const TABLE = {
  epa: Array.from({ length: 101 }, (_, i) => i),
  norm: Array.from({ length: 101 }, (_, i) => 1000 + 10 * i),
};
const YEAR = { year: 2027, score_mean: 50, score_sd: 10, percentiles: { total_points: { p99: 90 } } };
const figures = (table = TABLE) => ({ year: YEAR, norm_epa: table });

const teamEvent = (team, epa, norm) => ({
  team,
  event: "2027aaa",
  epa: { total_points: epa, unitless: 1500, ...(norm === undefined ? {} : { norm }), breakdown: {}, stats: {} },
});
// An event file with the old fields (`embedded`), here holding other values than the
// season figures file gives, and the same file without them (`left_out`).
const embedded = () => ({
  event: { key: "2027aaa", year: 2027 },
  matches: [{ key: "2027aaa_qm1" }],
  team_events: [teamEvent(254, 41.25, 1), teamEvent(604, 7.5, 2)],
  team_matches: [],
  year: { year: 2027, score_mean: 1 },
});
const leftOut = () => {
  const { year, ...rest } = embedded();
  void year;
  return { ...rest, team_events: [teamEvent(254, 41.25), teamEvent(604, 7.5)] };
};
const ok = (data, storedAt) => (storedAt === undefined ? { status: "ok", data } : { status: "ok", data, storedAt });

test("the join puts the file's `year` in the event's data and each team event's normalised EPA from its table", () => {
  for (const ev of [embedded(), leftOut()]) {
    const joined = joinSeasonFigures(ok(ev), ok(figures()));
    assert.equal(joined.status, "ok");
    assert.deepEqual(joined.data.year, YEAR);
    assert.deepEqual(
      joined.data.team_events.map((te) => te.epa.norm),
      [Math.trunc(1000 + 412.5 + 0.5), 1075]
    );
    // Nothing else changes.
    const strip = (d) => ({
      ...d,
      year: null,
      team_events: d.team_events.map((te) => ({ ...te, epa: { ...te.epa, norm: null } })),
    });
    assert.deepEqual(strip(joined.data), strip(embedded()));
  }
});

test("a season with no table has no normalised EPA, as the pipeline stores none", () => {
  const joined = joinSeasonFigures(ok(leftOut()), ok(figures(null)));
  assert.deepEqual(joined.data.team_events.map((te) => te.epa.norm), [null, null]);
});

test("the join does not change the files it was given", () => {
  const ev = leftOut();
  const fig = figures();
  joinSeasonFigures(ok(ev), ok(fig));
  assert.deepEqual(ev, leftOut());
  assert.deepEqual(fig, figures());
});

test("either file missing is the status line naming that file; an event not found stays not found", () => {
  const evMissing = { status: "missing", path: "event/2027aaa", httpStatus: 404 };
  const figMissing = { status: "missing", path: "season_figures/2027", httpStatus: 404 };
  assert.deepEqual(joinSeasonFigures(evMissing, ok(figures())), evMissing);
  assert.deepEqual(joinSeasonFigures(evMissing, figMissing), evMissing);
  assert.deepEqual(joinSeasonFigures(ok(leftOut()), figMissing), figMissing);
  assert.deepEqual(joinSeasonFigures({ status: "not_found" }, figMissing), { status: "not_found" });
});

test("stored copies served after a failed read: the joined data carries the older copy's time", () => {
  assert.equal(joinSeasonFigures(ok(leftOut(), 5_000), ok(figures(), 3_000)).storedAt, 3_000);
  assert.equal(joinSeasonFigures(ok(leftOut(), 5_000), ok(figures())).storedAt, 5_000);
  assert.equal(joinSeasonFigures(ok(leftOut()), ok(figures(), 4_000)).storedAt, 4_000);
  assert.equal("storedAt" in joinSeasonFigures(ok(leftOut()), ok(figures())), false);
});
