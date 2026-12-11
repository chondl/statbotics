import assert from "node:assert/strict";
import { test } from "node:test";

import { makeMemo } from "../src/api/core/memo.ts";

const ok = (data) => ({ status: "ok", data });

test("the match page's two reads of one event file make one request", async () => {
  // getMatch reads the event file, then useEventFile reads it again; or both at once.
  let t = 0;
  const memo = makeMemo(() => t);
  let loads = 0;
  const load = async () => {
    loads += 1;
    return ok({ event: { key: "2026casj" } });
  };
  const [a, b] = await Promise.all([
    memo.get("event/2026casj", 60, load),
    memo.get("event/2026casj", 60, load),
  ]);
  const c = await memo.get("event/2026casj", 60, load);
  assert.equal(loads, 1);
  assert.equal(a, b);
  assert.equal(a, c);
});

test("a copy is kept for its time to live, then read again", async () => {
  let t = 0;
  const memo = makeMemo(() => t);
  let loads = 0;
  const load = async () => ok(++loads);
  await memo.get("p", 60, load);
  t = 59_999;
  await memo.get("p", 60, load);
  assert.equal(loads, 1);
  t = 60_001;
  assert.deepEqual(await memo.get("p", 60, load), ok(2));
});

test("a failed read is not kept: the next read tries again", async () => {
  const memo = makeMemo(() => 0);
  let loads = 0;
  const load = async () => (++loads === 1 ? { status: "missing", path: "p" } : ok(1));
  assert.equal((await memo.get("p", 60, load)).status, "missing");
  assert.deepEqual(await memo.get("p", 60, load), ok(1));
  // A thrown read is not kept either.
  const memo2 = makeMemo(() => 0);
  await assert.rejects(
    memo2.get("q", 60, async () => {
      throw new Error("x");
    })
  );
  assert.deepEqual(await memo2.get("q", 60, async () => ok(3)), ok(3));
});
