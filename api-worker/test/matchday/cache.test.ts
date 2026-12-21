// The cache key carries the Worker script's name (the match-day rehearsal's design, "The
// changes in production code"): the API Worker and the rehearsal Worker, built from the same
// source and answering on one zone, are taken to share one cache, so an answer one of them
// cached must never be the other's. The cache's other behaviour is held, unchanged, by
// test/w1/cache.test.ts, which runs with production's script name.
import { env } from "cloudflare:test";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { CACHE_ORIGIN, cacheKey, clock, TIMED_KEEP_MS } from "../../src/cache";
import type { Env } from "../../src/types";
import * as lines from "../w1/fake_lines";
import { FIXTURE } from "../w1/fixture";
import { get, load, reset } from "../w1/helpers";

vi.mock("../../src/lines", () => import("../w1/fake_lines"));

const PRODUCTION = "statbotics-api-worker";
const REHEARSAL = "statbotics-api-worker-matchday";
const PLAIN = { query: "limit=2", timed: false };

let now = 5_000_000_000;
const lastLine = () => lines.request.mock.calls.at(-1)?.[0] as { cached: boolean; status: number };
const ask = (path: string, name: string | undefined) => get(path, { env: { WORKER_NAME: name } as Partial<Env> });

describe("the cache key", () => {
  it("two Worker names, same number and path, two keys", () => {
    const at = 61 * TIMED_KEEP_MS + 5;
    for (const parts of [PLAIN, { query: "limit=5", timed: true }]) {
      const a = cacheKey(PRODUCTION, 7, "/v3/years", parts, at);
      const b = cacheKey(REHEARSAL, 7, "/v3/years", parts, at);
      expect(a).not.toBe(b);
    }
  });

  it("production's key is the script's name, then the key as before: number, minute, path, query", () => {
    expect(cacheKey(PRODUCTION, 7, "/v3/years", PLAIN, 0)).toBe(`${CACHE_ORIGIN}/${PRODUCTION}/7/v3/years?limit=2`);
    expect(cacheKey(PRODUCTION, 7, "/v3/site/upcoming_matches", { query: "limit=5", timed: true }, 61 * TIMED_KEEP_MS + 5)).toBe(
      `${CACHE_ORIGIN}/${PRODUCTION}/7/m61/v3/site/upcoming_matches?limit=5`,
    );
  });

  it("the tests run as production's script", () => {
    expect(env.WORKER_NAME).toBe(PRODUCTION);
  });
});

describe("two scripts in one cache", () => {
  beforeEach(async () => {
    await reset("main");
    await load(FIXTURE);
    lines.clearLines();
    now += 1_000_000;
    clock.now = () => now;
  });
  afterEach(() => {
    clock.now = () => Date.now();
  });

  it("an answer one script cached is never the other's; each script's own is still cached", async () => {
    const first = await ask("/v3/years?limit=2", PRODUCTION);
    expect([first.status, lastLine().cached]).toEqual([200, false]);
    // The same request, publish number and path under the other script's name is not a hit.
    const other = await ask("/v3/years?limit=2", REHEARSAL);
    expect([other.status, lastLine().cached]).toEqual([200, false]);
    // Each script's own answer is kept as before.
    await ask("/v3/years?limit=2", PRODUCTION);
    expect(lastLine().cached).toBe(true);
    await ask("/v3/years?limit=2", REHEARSAL);
    expect(lastLine().cached).toBe(true);
  });

  it("with WORKER_NAME not set, a public request is a 500 and a Sentry error, and nothing is cached", async () => {
    for (const name of [undefined, ""]) {
      lines.clearLines();
      const r = await ask("/v3/team/254", name);
      expect([r.status, r.body]).toEqual([500, '{"detail":"Internal Server Error"}']);
      expect(lines.error).toHaveBeenCalledTimes(1);
      expect(String(lines.error.mock.calls[0][0])).toContain("WORKER_NAME");
    }
    // The answer was never made, so production's first request still reads the row store.
    await ask("/v3/team/254", PRODUCTION);
    expect(lastLine().cached).toBe(false);
  });
});
