import assert from "node:assert/strict";
import { test } from "node:test";

import { resultAt, resultFor, withResult } from "../src/api/core/keyed.ts";

test("no query and no result yet (the prerender) gives null without throwing", () => {
  assert.equal(resultFor(null, undefined), null);
});

test("a result is shown only for the key the page shows now", () => {
  const state = { key: "2026casj", fetched: { status: "ok", data: 1 } };
  assert.equal(resultFor(null, "2026casj"), null, "before the first read returns");
  assert.equal(resultFor(state, "2026casj"), state.fetched);
  assert.equal(resultFor(state, "2026cafr"), null, "while a read for a new key is under way");
  assert.equal(resultFor(state, undefined), null, "no query");
  assert.equal(resultFor(state, ["2026casj"]), null, "an array query is not a key");
});

test("Teams with ?year=2026: the current season's missing file, arriving after the switch, stays with 2027", () => {
  // The page starts on CURR_YEAR (2027) and reads its file; the query then switches the
  // page to 2026; the 2027 read answers "missing" after the switch.
  let missing = {};
  const shown = 2026;
  missing = withResult(missing, "2027", { status: "missing", path: "team_years/2027" });
  assert.equal(resultAt(missing, String(shown)), null, "2026 shows no status line");
  assert.deepEqual(resultAt(missing, "2027"), { status: "missing", path: "team_years/2027" });
  // A failed year does not stop another year from being read, and is not read again.
  assert.equal(resultAt(missing, "2026"), null);
  // Going back to 2027 shows its status line.
  assert.equal(resultAt(missing, "2027").status, "missing");
  assert.equal(resultAt(missing, undefined), null);
  assert.equal(resultAt(missing, ["2027"]), null);
});

test("withResult keeps earlier keys and does not change the map it was given", () => {
  const a = withResult({}, "x", 1);
  const b = withResult(a, "y", 2);
  assert.deepEqual(a, { x: 1 });
  assert.deepEqual(b, { x: 1, y: 2 });
});
