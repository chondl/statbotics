// A read of the row store whose call Cloudflare marks retryable (a lost connection: Sentry
// STATBOTICS-SERVER-14, `Network connection lost.` after 19.9 s on Thu 2026-12-24) is tried
// again on a new stub, a bounded number of times, each retry a `store-retry` log line and
// counted on the client's limits line; after the last try the request is the server's 500
// with one Sentry error. A failure Cloudflare does not mark retryable, or marks overloaded,
// is never tried again (developers.cloudflare.com/durable-objects/best-practices/error-handling).
import { env } from "cloudflare:test";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { clock } from "../../src/cache";
import type { Latency } from "../../src/limits";
import { STORE_TRIES, retryTiming } from "../../src/store_read";
import type { Env } from "../../src/types";
import * as lines from "./fake_lines";
import { FIXTURE } from "./fixture";
import { get, load, reset } from "./helpers";

vi.mock("../../src/lines", () => import("./fake_lines"));

const PATH = "/v3/team_years?team=254";
const CLIENT = { "cf-connecting-ip": "192.0.2.44", "user-agent": "store-retry-test/1.0" };

// Cloudflare's error for a call whose connection dropped: `.retryable` set.
function lost(): Error {
  return Object.assign(new Error("Network connection lost."), { retryable: true });
}

// The row store binding: the first `failures` reads raise what `fail` makes, later ones read
// the real row store; every stub got and every read counted.
function flaky(failures: number, fail: () => Error = lost) {
  const real = env.ROW_STORE;
  const counts = { stubs: 0, reads: 0 };
  const ns = {
    idFromName: (name: string) => real.idFromName(name),
    get: (id: DurableObjectId, options?: DurableObjectNamespaceGetDurableObjectOptions) => {
      counts.stubs += 1;
      const stub = real.get(id, options);
      return new Proxy(stub, {
        get(target, name) {
          if (name !== "read") return Reflect.get(target, name);
          return (req: unknown) => {
            counts.reads += 1;
            if (counts.reads <= failures) return Promise.reject(fail());
            return (target as unknown as { read: (r: unknown) => Promise<unknown> }).read(req);
          };
        },
      });
    },
  } as unknown as Env["ROW_STORE"];
  return { ns, counts };
}

// A stand-in for the client's queue with the limits acting: every request goes at once, and
// the latency each leave carries is kept.
function queue() {
  const left: Latency[] = [];
  const ns = {
    idFromName: (name: string) => name,
    get: () => ({
      enter: async () => ({ ticket: "t", outcome: "go" }),
      leave: async (_ticket: string, latency: Latency) => {
        left.push(latency);
      },
    }),
  } as unknown as Env["CLIENT_QUEUE"];
  return { ns, left };
}

const waits: number[] = [];
const realWait = retryTiming.wait;
let now = 5_000_000;

describe("the row store's read, tried again where Cloudflare marks it retryable", () => {
  beforeEach(async () => {
    await reset("main");
    await load(FIXTURE);
    lines.clearLines();
    waits.length = 0;
    retryTiming.wait = async (ms: number) => {
      waits.push(ms);
    };
    // A new publish-number reading for every case, so no case's answer is another's cached one.
    now += 10_000_000;
    clock.now = () => now;
  });
  afterEach(() => {
    retryTiming.wait = realWait;
    clock.now = () => Date.now();
  });

  async function ask(store: Env["ROW_STORE"], path = PATH) {
    const q = queue();
    const r = await get(path, { headers: CLIENT, env: { ROW_STORE: store, LIMITS_ACT: "1", CLIENT_QUEUE: q.ns } });
    return { ...r, left: q.left };
  }

  it("a connection lost once: answered from the second try on a new stub, one store-retry line, counted on the limits line", async () => {
    const f = flaky(1);
    const r = await ask(f.ns);
    // The same request again (from the cache the first answer filled): the same body, no retry.
    const plain = await ask(flaky(0).ns, PATH);
    expect([r.status, r.body]).toEqual([200, plain.body]);
    // The in-force read's stub, then one per try of the read.
    expect(f.counts.reads).toBe(2);
    expect(f.counts.stubs).toBe(3);
    expect(lines.storeRetry).toHaveBeenCalledTimes(1);
    expect(lines.storeRetry.mock.calls[0][0]).toMatchObject({ path: PATH, attempt: 1, tries: STORE_TRIES, error: "Network connection lost." });
    expect(lines.error).not.toHaveBeenCalled();
    expect(r.left.map((l) => l.storeRetries)).toEqual([1]);
    expect(plain.left.map((l) => l.storeRetries)).toEqual([0]);
  });

  it("a connection lost at every try: the server's 500 after the last try, one Sentry error naming the tries, every retry a line and counted", async () => {
    const f = flaky(Infinity);
    const r = await ask(f.ns);
    expect([r.status, r.body]).toEqual([500, '{"detail":"Internal Server Error"}']);
    expect(f.counts.reads).toBe(STORE_TRIES);
    expect(lines.storeRetry).toHaveBeenCalledTimes(STORE_TRIES - 1);
    expect(lines.error).toHaveBeenCalledTimes(1);
    const err = lines.error.mock.calls[0][0] as Error;
    expect(err.message).toBe(`the row store's read failed at each of its ${STORE_TRIES} tries: Network connection lost.`);
    expect(r.left.map((l) => l.storeRetries)).toEqual([STORE_TRIES - 1]);
  });

  it("a failure not marked retryable, or marked overloaded, is not tried again", async () => {
    for (const fail of [
      () => new Error("the row store refused the read"),
      () => Object.assign(new Error("Too many requests queued."), { retryable: true, overloaded: true }),
    ]) {
      lines.clearLines();
      now += 10_000_000;
      const f = flaky(Infinity, fail);
      const r = await ask(f.ns);
      expect(r.status).toBe(500);
      expect(f.counts.reads).toBe(1);
      expect(lines.storeRetry).not.toHaveBeenCalled();
      expect((lines.error.mock.calls[0][0] as Error).message).toBe(fail().message);
      expect(r.left.map((l) => l.storeRetries)).toEqual([0]);
    }
  });

  it("the waits between tries are short and bounded: exponential, at most RETRY_WAIT_MAX_MS together", async () => {
    retryTiming.random = () => 1;
    try {
      await ask(flaky(Infinity).ns);
    } finally {
      retryTiming.random = Math.random;
    }
    expect(waits).toEqual([retryTiming.baseMs, retryTiming.baseMs * 2]);
    expect(waits.reduce((a, b) => a + b, 0)).toBeLessThanOrEqual(150);
  });
});
