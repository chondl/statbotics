// Resolving a logical path through the index (contract 3.4), against hand-made indexes.
import assert from "node:assert/strict";
import { test } from "node:test";

import { resolvePath } from "../src/api/core/resolve.ts";
import { resolveHistEpoch, yearFromPath } from "../src/api/yearFromPath.ts";

const deps = { bucketUrl: "https://data.test", currYear: 2027, yearFromPath };

test("an index without `hist_epoch` is missing", () => {
  // A past season's files sit under the index's epoch; with none named there is no
  // address to read (F6.2), not an old epoch's renders.
  const bare = { schema: 2, trailing_year: 2026, blobs: { "event/2027aaa": "v2/event/2027aaa.ab" } };
  for (const path of ["event/2024casj", "team/254/2024", "team_years/2019"]) {
    assert.deepEqual(resolvePath(path, bare, null, deps), { kind: "missing" });
    assert.deepEqual(resolvePath(path, { ...bare, hist_epochs: { 2024: 3 } }, null, deps), {
      kind: "missing",
    });
  }
  // The live seasons do not read the epoch.
  assert.deepEqual(resolvePath("event/2027aaa", bare, null, deps), {
    kind: "url",
    url: "https://data.test/v2/event/2027aaa.ab.bin",
  });
  // With the epoch, the past season resolves by the epoch rule.
  assert.deepEqual(resolvePath("event/2024casj", { ...bare, hist_epoch: 2 }, null, deps), {
    kind: "url",
    url: "https://data.test/hist/2/event/2024casj.bin",
  });
  // The shared rule names no epoch either.
  assert.equal(resolveHistEpoch({}, "event/2024casj"), null);
  assert.equal(resolveHistEpoch({ hist_epochs: { 2024: 3 } }, "event/2024casj"), null);
});
