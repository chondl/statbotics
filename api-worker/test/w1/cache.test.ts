// The cache and the publish number (interfaces 7.3; the plan's review focus 5), with the
// local runtime's `caches.default` and the isolate's clock moved by the test.
import { env } from "cloudflare:test";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { clock, IN_FORCE_TTL_MS } from "../../src/cache";
import type { Env } from "../../src/types";
import * as lines from "./fake_lines";
import { FIXTURE, keysOf } from "./fixture";
import { BEGIN, call, get, load, reset, row } from "./helpers";

vi.mock("../../src/lines", () => import("./fake_lines"));

let now = 1_000_000;
const counts = { inForce: 0, read: 0 };

// The row store binding, counting the calls the Worker makes of it.
function counted(): Env["ROW_STORE"] {
  const real = env.ROW_STORE;
  return {
    idFromName: (name: string) => real.idFromName(name),
    get: (id: DurableObjectId, options?: DurableObjectNamespaceGetDurableObjectOptions) => {
      const stub = real.get(id, options);
      return new Proxy(stub, {
        get(target, name) {
          if (name === "inForce" || name === "read") counts[name] += 1;
          return Reflect.get(target, name);
        },
      });
    },
  } as unknown as Env["ROW_STORE"];
}

function unreachable(): Env["ROW_STORE"] {
  const fail = () => Promise.reject(new Error("the row store could not be reached"));
  return { idFromName: (n: string) => n, get: () => ({ read: fail, inForce: fail }) } as unknown as Env["ROW_STORE"];
}

const ask = (path: string, store: Env["ROW_STORE"] = counted()) => get(path, { env: { ROW_STORE: store } });
const lastLine = () => lines.request.mock.calls.at(-1)?.[0] as { cached: boolean; status: number };
const year = (k: string, body: string) => row("year", k, `${k}\t${k}`, { year: Number(k), cols: "{}" }, body);

describe("the cache", () => {
  beforeEach(async () => {
    await reset("main");
    await load(FIXTURE);
    lines.clearLines();
    counts.inForce = 0;
    counts.read = 0;
    now += 1_000_000;
    clock.now = () => now;
  });
  afterEach(() => {
    clock.now = () => Date.now();
  });

  it("an identical request is answered from the cache", async () => {
    const first = await ask("/v3/years?limit=2");
    expect([first.status, lastLine().cached, counts.read]).toEqual([200, false, 1]);
    const second = await ask("/v3/years?limit=2");
    expect([second.status, second.body, lastLine().cached, counts.read]).toEqual([200, first.body, true, 1]);
    // The query as sent is the key: another spelling is another answer.
    await ask("/v3/years?limit=02");
    expect([lastLine().cached, counts.read]).toEqual([false, 2]);
    // A cached answer carries no timing of a read it did not make, and no cache header.
    expect(second.response.headers.get("x-row-store-rows-read")).toBeNull();
    expect(second.response.headers.get("cache-control")).toBeNull();
    expect(first.response.headers.get("x-row-store-rows-read")).not.toBeNull();
  });

  it("a parameter the route does not take is not part of the key (FastAPI ignores it)", async () => {
    // Phase 1 review, finding 6: `?x=1`, `?x=2`, … each a miss would let anyone keep the
    // row store busy past the cache.
    await ask("/v3/years?limit=2");
    expect([lastLine().cached, counts.read]).toEqual([false, 1]);
    for (const extra of ["&x=1", "&x=2", "&no_cache=1", "&limit_=9"]) {
      const r = await ask(`/v3/years?limit=2${extra}`);
      expect([extra, r.status, lastLine().cached, counts.read]).toEqual([extra, 200, true, 1]);
    }
    // A parameter given twice is read by its last value, as FastAPI reads it.
    await ask("/v3/years?limit=5&limit=2");
    expect([lastLine().cached, counts.read]).toEqual([true, 1]);
    // The parameters the route takes still make the key.
    await ask("/v3/years?limit=3");
    expect([lastLine().cached, counts.read]).toEqual([false, 2]);
  });

  it("an Upcoming answer, which depends on the time, is kept no longer than one minute", async () => {
    now = Math.ceil(now / 60_000) * 60_000;
    await ask("/v3/site/upcoming_matches?limit=5");
    expect([lastLine().cached, counts.read]).toEqual([false, 1]);
    now += 59_999;
    await ask("/v3/site/upcoming_matches?limit=5");
    expect([lastLine().cached, counts.read]).toEqual([true, 1]);
    now += 1;
    await ask("/v3/site/upcoming_matches?limit=5");
    expect([lastLine().cached, counts.read]).toEqual([false, 2]);
  });

  it("the publish number is read at most every 5 s", async () => {
    for (let i = 0; i < 5; i++) {
      await ask(`/v3/teams?x=${i}`);
      now += IN_FORCE_TTL_MS / 5 - 1;
    }
    expect(counts.inForce).toBe(1);
    now += 5;
    await ask("/v3/teams?x=5");
    expect(counts.inForce).toBe(2);
  });

  it("an answer made during a publish is cached under the old number; 5 s after the reading the number is read again and the next request reads the row store", async () => {
    expect(keysOf((await ask("/v3/years")).body)).toEqual(["2019", "2025", "2026"]);
    // A publish opens and writes; a request meanwhile reads its rows (rows of two
    // publishes in one answer are accepted) and is cached under the number in force.
    const opened = (await (await call("POST", "/_row-store/main/publish", { body: BEGIN })).json()) as { publish: number };
    await call("POST", `/_row-store/main/publish/${opened.publish}/rows`, {
      body: { table: "year", upserts: [year("2024", '{"k":"2024"}')], deletes: [] },
    });
    now += IN_FORCE_TTL_MS;
    const during = await ask("/v3/years?offset=0");
    expect([during.status, keysOf(during.body), lastLine().cached]).toEqual([200, ["2019", "2024", "2025", "2026"], false]);
    await call("POST", `/_row-store/main/publish/${opened.publish}/rows`, {
      body: { table: "year", upserts: [year("2023", '{"k":"2023"}')], deletes: [] },
    });
    await call("POST", `/_row-store/main/publish/${opened.publish}/commit`, { body: {} });
    // Within 5 s of the number's reading, the cached answer stands.
    now += IN_FORCE_TTL_MS - 1;
    const reads = counts.read;
    expect(keysOf((await ask("/v3/years?offset=0")).body)).toEqual(["2019", "2024", "2025", "2026"]);
    expect([lastLine().cached, counts.read]).toEqual([true, reads]);
    // The first request 5 s after the reading is still answered under the number held, which
    // is read again in the background (interfaces, "Settled after the preparatory ship:
    // bursts"); the request after it reads the row store, under the new number.
    now += 1;
    expect(keysOf((await ask("/v3/years?offset=0")).body)).toEqual(["2019", "2024", "2025", "2026"]);
    expect([lastLine().cached, counts.read]).toEqual([true, reads]);
    expect(keysOf((await ask("/v3/years?offset=0")).body)).toEqual(["2019", "2023", "2024", "2025", "2026"]);
    expect([lastLine().cached, counts.read]).toEqual([false, reads + 1]);
  });

  it("only 200, 400, 404 and 422 are kept", async () => {
    for (const [path, status] of [
      ["/v3/team/254", 200],
      ["/v3/teams?metric=nope", 400],
      ["/v3/team/1", 404],
      ["/v3/teams?limit=0", 422],
    ] as const) {
      expect([path, (await ask(path)).status, lastLine().cached]).toEqual([path, status, false]);
      expect([path, (await ask(path)).status, lastLine().cached]).toEqual([path, status, true]);
    }
    // A 500 is not kept: the same request reads the row store again.
    let failedReads = 0;
    const failingReads = {
      idFromName: (n: string) => env.ROW_STORE.idFromName(n),
      get: (id: DurableObjectId) => ({
        inForce: () => env.ROW_STORE.get(id).inForce(),
        read: () => {
          failedReads += 1;
          return Promise.reject(new Error("the read failed"));
        },
      }),
    } as unknown as Env["ROW_STORE"];
    expect((await ask("/v3/teams?country=USA", failingReads)).status).toBe(500);
    expect((await ask("/v3/teams?country=USA", failingReads)).status).toBe(500);
    expect(failedReads).toBe(2);
  });

  it("when the row store cannot be reached, a cached request is answered and any other is a 5xx", async () => {
    const cachedFirst = await ask("/v3/team_years?team=254");
    expect(cachedFirst.status).toBe(200);
    now += IN_FORCE_TTL_MS * 3;
    const cached = await ask("/v3/team_years?team=254", unreachable());
    expect([cached.status, cached.body, lastLine().cached]).toEqual([200, cachedFirst.body, true]);
    // The failed reading of the publish number is one Sentry error.
    expect(lines.error).toHaveBeenCalledTimes(1);
    const other = await ask("/v3/team_years?team=1678", unreachable());
    expect([other.status, other.body]).toEqual([500, '{"detail":"Internal Server Error"}']);
    expect(lines.error).toHaveBeenCalledTimes(3);
    // With no publish number held at all (a new isolate), every request is a 5xx.
    await reset("main");
    expect((await ask("/v3/team_years?team=254", unreachable())).status).toBe(500);
  });
});
