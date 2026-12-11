// A failed read is retried: on the Teams page and the team page when the visitor chooses
// the season again or after a short interval, and for the icon files after that interval.
import assert from "node:assert/strict";
import { test } from "node:test";

import { failureStands, makePartCache, withoutKey } from "../src/api/core/failedReads.ts";

test("a failure stands for the interval only", () => {
  assert.equal(failureStands({ at: 1000 }, 1000, 50), true);
  assert.equal(failureStands({ at: 1000 }, 1049, 50), true);
  assert.equal(failureStands({ at: 1000 }, 1050, 50), false);
  assert.equal(failureStands(null, 1000, 50), false);
  assert.equal(failureStands(undefined, 1000, 50), false);
});

test("choosing a season again drops its failure", () => {
  const map = { 2019: { result: "missing", at: 1 }, 2020: { result: "missing", at: 1 } };
  assert.deepEqual(Object.keys(withoutKey(map, "2019")), ["2020"]);
  assert.equal(withoutKey(map, "2018"), map);
});

function cache(answers) {
  let t = 0;
  const reads = [];
  const c = makePartCache({
    read: async (key) => {
      reads.push(key);
      const a = answers.shift();
      if (a instanceof Error) throw a;
      return a;
    },
    now: () => t,
    retryMs: 5,
  });
  return { c, reads, tick: (ms) => (t += ms) };
}

test("an icon file that failed is read again after the interval, not before", async () => {
  const { c, reads, tick } = cache([null, new Error("dropped"), { teams: {} }]);
  assert.equal(c.peek("2026/0"), undefined);
  assert.equal(await c.load("2026/0"), null);
  assert.equal(c.peek("2026/0"), null);
  assert.equal(await c.load("2026/0"), null);
  assert.deepEqual(reads, ["2026/0"], "within the interval the failure is kept");
  tick(5);
  assert.equal(await c.load("2026/0"), null, "a thrown read is a failure too");
  tick(5);
  assert.deepEqual(await c.load("2026/0"), { teams: {} });
  assert.equal(reads.length, 3);
});

test("a file that was read is kept for the visit; concurrent loads share one read", async () => {
  const { c, reads, tick } = cache([{ teams: { 254: {} } }]);
  const [a, b] = await Promise.all([c.load("2026/0"), c.load("2026/0")]);
  assert.equal(a, b);
  tick(1000);
  await c.load("2026/0");
  assert.deepEqual(reads, ["2026/0"]);
});
