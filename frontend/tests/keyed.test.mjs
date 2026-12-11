import assert from "node:assert/strict";
import { test } from "node:test";

import { resultFor } from "../src/api/core/keyed.ts";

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
