// What the lines must carry to answer "was another client slowed by this one's burst" (the
// burst findings, docs/superpowers/plans/2026-12-17-server-on-cloudflare-burst-findings.md,
// fault D): the client and the time spent waiting on the row store on each slow line, and
// each client's latency on its `client-limits` line, which its queue object writes by an
// alarm, so no isolate's end loses it.
import { createExecutionContext, waitOnExecutionContext } from "cloudflare:test";
import { beforeEach, describe, expect, it } from "vitest";
import * as lines from "../../src/lines";
import { ClientLimits, type ClientLimitsLine, type EnterFacts, INTERVAL_MS, KeptLimits, type QueueState } from "../../src/limits";
import { FakeClock } from "../q3/clock";

const DSN = "https://0123abcd@o1.ingest.us.sentry.io/4500000000000002";
const T0 = Date.UTC(2026, 11, 17, 18, 0, 0);
let bodies: string[] = [];

function slowLines(): Record<string, unknown>[] {
  const out: Record<string, unknown>[] = [];
  for (const body of bodies) {
    const parts = body.split("\n").filter((l) => l !== "");
    for (let i = 1; i + 1 < parts.length; i += 2) {
      if (JSON.parse(parts[i]).type !== "log") continue;
      for (const item of JSON.parse(parts[i + 1]).items) {
        const a = Object.fromEntries(Object.entries(item.attributes as Record<string, { value: unknown }>).map(([k, v]) => [k, v.value]));
        if (a.event === "slow") out.push(a);
      }
    }
  }
  return out;
}

const FACTS: lines.RequestFacts = {
  path: "/v3/matches?team=254&year=2026",
  family: "match",
  status: 200,
  durationMs: 2500,
  storeMs: 1500,
  inForceMs: 900,
  client: "0123456789abcdef",
  cached: false,
  colo: "EWR",
  timing: { rows_read: 18_000, instance_age_ms: 71, idle_ms: 0, first: false, steps: 0, passes: 0, walk: null, turn: false, run_reads_before: 3, run_rows_before: 52_000 },
  queueMs: null,
  address: "primary",
  size: "ordinary",
  synthetic: false,
};

describe("the slow line", () => {
  beforeEach(() => {
    bodies = [];
    lines._setForTests({ dsn: DSN, release: "0".repeat(40), now: () => T0, post: async (_u, b) => (bodies.push(typeof b === "string" ? b : new TextDecoder().decode(b)), 200) });
  });

  it("names the client and the time spent on the row store's in-force read and in all", async () => {
    lines.request(FACTS);
    lines.request({ ...FACTS, path: "/v3/team/254", cached: true, storeMs: null, inForceMs: 0, timing: null, client: null, durationMs: 1200 });
    const ctx = createExecutionContext();
    lines.flush(ctx);
    await waitOnExecutionContext(ctx);
    const [miss, hit] = slowLines();
    expect(miss).toMatchObject({ client: "0123456789abcdef", in_force_ms: 900, store_ms: 1500, store_wait_ms: 2400, rows_read: 18_000 });
    // The work of its run ahead of it, apart from its own (`rows_read`).
    expect(miss).toMatchObject({ run_reads_before: 3, run_rows_before: 52_000 });
    expect(miss).not.toHaveProperty("query_ms");
    // A request the limits could not name has no client on its line (the failure is the
    // observer's, reported through lines.observeFailed).
    expect(hit).toMatchObject({ in_force_ms: 0, store_wait_ms: 0, cached: true });
    expect(hit).not.toHaveProperty("client");
    // A read that is not a list names no steps.
    expect(miss).not.toHaveProperty("steps");
    expect(miss).not.toHaveProperty("walk");
  });

  it("a list read carries its steps, passes, walk and turn beside its rows read and waits", async () => {
    const timing = { ...FACTS.timing!, rows_read: 482_300, steps: 242, passes: 2, walk: "rid", turn: true };
    lines.request({ ...FACTS, path: "/v3/matches?metric=key&offset=240000", durationMs: 41_000, timing });
    const ctx = createExecutionContext();
    lines.flush(ctx);
    await waitOnExecutionContext(ctx);
    expect(slowLines()[0]).toMatchObject({ rows_read: 482_300, steps: 242, passes: 2, walk: "rid", turn: true, in_force_ms: 900, store_wait_ms: 2400 });
  });
});

const ENTER: EnterFacts = { client: "c1", perMinute: 1, acting: false, userAgent: "app/1", country: "US", asOrg: "none" };

describe("the client-limits line's latency", () => {
  it("counts each answered request's latency and its wait on the row store", async () => {
    const clock = new FakeClock(T0);
    const written: ClientLimitsLine[] = [];
    const q = new ClientLimits(clock, (l) => written.push(l));
    for (const [durationMs, storeWaitMs, bulk] of [
      [40, 10, false],
      [80, 0, false],
      [1500, 1400, true],
      [6000, 5800, true],
    ] as const) {
      const e = await q.enter(ENTER);
      q.leave(e.ticket as string, { durationMs, storeWaitMs, bulk, storeRetries: 0 });
    }
    clock.advance(INTERVAL_MS);
    q.close();
    expect(written).toHaveLength(1);
    const a = written[0].attributes;
    expect(a).toMatchObject({
      requests: 4,
      answered: 4,
      lat_b_0_05: 1,
      lat_b_0_1: 1,
      lat_b_2: 1,
      lat_b_10: 1,
      lat_slow: 2,
      lat_max_s: 6,
      store_wait_ms_max: 5800,
      store_wait_ms_total: 7210,
      // The bulk pages apart, for a verdict per size from this complete record.
      answered_ordinary: 2,
      answered_bulk: 2,
      lat_bulk_b_2: 1,
      lat_bulk_b_10: 1,
      lat_bulk_b_0_05: 0,
      lat_bulk_max_s: 6,
    });
    expect(a.lat_p50_s as number).toBeGreaterThan(0.05);
    expect(a.lat_p99_s as number).toBeLessThanOrEqual(6);
    expect(written[0].message).toContain("p99");
  });

  it("an interval kept by an earlier release, without latency figures, is carried on with none counted", async () => {
    const clock = new FakeClock(T0);
    const store = new Map<string, unknown>();
    const state: QueueState = {
      storage: {
        get: async <T>(k: string) => store.get(k) as T | undefined,
        put: async <T>(k: string, v: T) => void store.set(k, v),
        delete: async (k: string) => store.delete(k),
        setAlarm: async () => undefined,
        sync: async () => undefined,
      },
      waitUntil: () => undefined,
    };
    // The earlier release's shape: no latency figures.
    store.set("interval", {
      client: "c1", start: T0, requests: 2, maxInFlight: 1, maxPerMinute: 2, wouldWait: 0, wouldWaitMsMax: 0,
      wouldWaitMsTotal: 0, wouldRefuseQueue: 0, wouldRefuseBudget: 0, ticketsDropped: 0, acting: false,
      userAgent: "app/1", country: "US", asOrg: "none",
    });
    const written: ClientLimitsLine[] = [];
    const kept = new KeptLimits(state, clock, (l) => written.push(l));
    const e = await kept.enter(ENTER);
    await kept.leave(e.ticket as string, { durationMs: 30, storeWaitMs: 0, bulk: false, storeRetries: 0 });
    clock.advance(INTERVAL_MS);
    await kept.alarm();
    expect(written[0].attributes).toMatchObject({ requests: 3, answered: 1, lat_b_0_05: 1, answered_ordinary: 1, answered_bulk: 0 });
  });

  it("an interval kept before the split by size counts its earlier requests in neither size, so `answered` shows them", async () => {
    const clock = new FakeClock(T0);
    const store = new Map<string, unknown>();
    const state: QueueState = {
      storage: {
        get: async <T>(k: string) => store.get(k) as T | undefined,
        put: async <T>(k: string, v: T) => void store.set(k, v),
        delete: async (k: string) => store.delete(k),
        setAlarm: async () => undefined,
        sync: async () => undefined,
      },
      waitUntil: () => undefined,
    };
    // The earlier release's shape: latency counted, two requests answered, no size split.
    store.set("interval", {
      client: "c1", start: T0, requests: 2, maxInFlight: 1, maxPerMinute: 2, wouldWait: 0, wouldWaitMsMax: 0,
      wouldWaitMsTotal: 0, wouldRefuseQueue: 0, wouldRefuseBudget: 0, ticketsDropped: 0, acting: false,
      userAgent: "app/1", country: "US", asOrg: "none", answered: 2, latency: [2, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0],
      latencyMaxMs: 40, slow: 0, storeWaitMsMax: 0, storeWaitMsTotal: 0,
    });
    const written: ClientLimitsLine[] = [];
    const kept = new KeptLimits(state, clock, (l) => written.push(l));
    const e = await kept.enter(ENTER);
    await kept.leave(e.ticket as string, { durationMs: 3000, storeWaitMs: 0, bulk: true, storeRetries: 0 });
    clock.advance(INTERVAL_MS);
    await kept.alarm();
    expect(written[0].attributes).toMatchObject({ answered: 3, answered_ordinary: 0, answered_bulk: 1, lat_bulk_b_5: 1 });
  });
});
