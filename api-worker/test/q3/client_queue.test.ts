// The limits, logging without acting (interfaces 8.4 and 10; the design's "Heavy clients"):
// a client is its address and user agent; a cap of 4 requests in flight with a queue of up
// to 30 s; a budget of 600 requests a minute at one isolate; one `client-limits` line per
// client per five minutes. With `LIMITS_ACT` 0 nothing waits and nothing is refused.
//
// The queue's state is `ClientLimits`, run here in the test's process behind a stand-in for
// the `CLIENT_QUEUE` namespace; the clock is the test's.
import { createExecutionContext } from "cloudflare:test";
import { beforeEach, describe, expect, it } from "vitest";
import {
  admit,
  ClientLimits,
  clientId,
  identify,
  KeptLimits,
  keptFigures,
  lineOf,
  _resetForTests,
  type Figures,
  type Admission,
  type ClientLimitsLine,
  type Entered,
  type EnterFacts,
  type Latency,
  type LimitsEnv,
  type QueueState,
  TICKET_STALE_MS,
} from "../../src/limits";
import { FakeClock } from "./clock";

const COPY = "copy-token-for-tests";
// The Worker's secret the client id's key is derived from.
const SECRET = "row-store-token-for-tests";
// Thu 2026-12-17 18:00:00 UTC, the start of a five-minute interval and of a minute.
const T0 = Date.UTC(2026, 11, 17, 18, 0, 0);
const IP = "203.0.113.7";
const UA = "scouting-app/2.1";
// An answered request's latency, as the Worker gives it when the request leaves its queue.
const ANSWERED: Latency = { durationMs: 40, storeWaitMs: 10, bulk: false, storeRetries: 0 };

type World = { clock: FakeClock; lines: ClientLimitsLine[]; cores: Map<string, ClientLimits>; env: LimitsEnv };

function world(acting: "0" | "1", copyToken: string | undefined = COPY): World {
  const clock = new FakeClock(T0);
  const lines: ClientLimitsLine[] = [];
  const cores = new Map<string, ClientLimits>();
  const core = (name: string): ClientLimits => {
    let c = cores.get(name);
    if (c === undefined) {
      c = new ClientLimits(clock, (line) => lines.push(line));
      cores.set(name, c);
    }
    return c;
  };
  const namespace = {
    idFromName: (name: string) => ({ name }),
    get: (id: { name: string }) => ({
      enter: (f: EnterFacts): Promise<Entered> => core(id.name).enter(f),
      leave: async (ticket: string, latency: Latency): Promise<void> => core(id.name).leave(ticket, latency),
    }),
  };
  const env = {
    CLIENT_QUEUE: namespace,
    LIMITS_ACT: acting,
    COPY_TOKEN: copyToken,
    ROW_STORE_TOKEN: SECRET,
  } as unknown as LimitsEnv;
  return { clock, lines, cores, env };
}

function req(headers: Record<string, string>, path = "/v3/team_years?year=2026&limit=1000"): Request {
  return new Request(`https://api-test-statbotics.popcornpenguins.com${path}`, { headers });
}

function own(ip = IP, ua = UA): Request {
  return req({ "cf-connecting-ip": ip, "user-agent": ua });
}

function copied(ip: string, ua: string, token = COPY): Request {
  return req({
    "cf-connecting-ip": "198.51.100.1",
    "user-agent": "Cloudflare-Workers",
    "x-statbotics-copy-token": token,
    "x-statbotics-client-ip": ip,
    "x-statbotics-client-ua": ua,
  });
}

async function admitted(w: World, request: Request): Promise<Admission> {
  return admit(request, w.env, createExecutionContext(), w.clock);
}

// Ends the interval that holds the clock and closes it, as the queue's alarm does.
function endInterval(w: World): void {
  w.clock.advance(5 * 60_000 - ((w.clock.now() - T0) % (5 * 60_000)));
  for (const c of w.cores.values()) c.close();
}

// One turn of the runtime's event loop, for the promises before it to settle.
function turn(): Promise<void> {
  return new Promise((r) => setTimeout(r, 0));
}

// Until `n` requests wait in the one client's queue.
async function queued(w: World, n: number): Promise<void> {
  for (;;) {
    const waiting = [...w.cores.values()].reduce((s, c) => s + c.waiting(), 0);
    if (waiting >= n) return;
    await turn();
  }
}

function only(w: World): Record<string, string | number | boolean> {
  expect(w.lines).toHaveLength(1);
  return w.lines[0].attributes;
}

beforeEach(() => {
  _resetForTests();
});

describe("who a client is", () => {
  it("a client is its IP and user agent, named by a hash keyed from the Worker's secret; a copy's client is read from its headers", async () => {
    const enc = new TextEncoder();
    const sign = async (key: ArrayBuffer | Uint8Array, text: string) =>
      crypto.subtle.sign("HMAC", await crypto.subtle.importKey("raw", key, { name: "HMAC", hash: "SHA-256" }, false, ["sign"]), enc.encode(text));
    const key = await sign(enc.encode(SECRET), "statbotics client id v1");
    const hex = [...new Uint8Array(await sign(key, `${IP}\n${UA}`))].map((b) => b.toString(16).padStart(2, "0")).join("");
    const id = await clientId(IP, UA, SECRET);
    expect(id).toBe(hex.slice(0, 16));
    // Not the plain hash of the address and agent, which anyone could try addresses against.
    const plain = await crypto.subtle.digest("SHA-256", enc.encode(`${IP}\n${UA}`));
    expect(id).not.toBe([...new Uint8Array(plain)].slice(0, 8).map((b) => b.toString(16).padStart(2, "0")).join(""));
    expect(await clientId(IP, UA, "another-secret")).not.toBe(id);
    expect(await clientId(IP, "other-agent", SECRET)).not.toBe(id);
    expect(await clientId("203.0.113.8", UA, SECRET)).not.toBe(id);
    for (const missing of [undefined, ""]) await expect(clientId(IP, UA, missing)).rejects.toThrow(/ROW_STORE_TOKEN/);

    expect(await identify(own(), COPY)).toEqual({ ip: IP, userAgent: UA, copy: false });
    expect(await identify(copied(IP, UA), COPY)).toEqual({ ip: IP, userAgent: UA, copy: true });

    // The copy's client, not the proxy's address, names the queue.
    const w = world("0");
    const a = await admitted(w, copied(IP, UA));
    expect(a.client).toBe(await clientId(IP, UA, SECRET));
    expect([...w.cores.keys()]).toEqual([await clientId(IP, UA, SECRET)]);
  });

  it("a request without a valid copy token is identified by its own address, whatever `x-statbotics-client-*` headers it carries", async () => {
    const spoof = { "x-statbotics-client-ip": "192.0.2.99", "x-statbotics-client-ua": "someone-else" };
    const mine = { ip: IP, userAgent: UA, copy: false };
    expect(await identify(req({ "cf-connecting-ip": IP, "user-agent": UA, ...spoof }), COPY)).toEqual(mine);
    for (const token of ["wrong", "", COPY.slice(0, -1), `${COPY}x`]) {
      const r = req({ "cf-connecting-ip": IP, "user-agent": UA, "x-statbotics-copy-token": token, ...spoof });
      expect(await identify(r, COPY)).toEqual(mine);
    }
    // A Worker holding no copy token trusts no copy.
    for (const held of [undefined, ""]) {
      const r = req({ "cf-connecting-ip": IP, "user-agent": UA, "x-statbotics-copy-token": "", ...spoof });
      expect(await identify(r, held)).toEqual(mine);
    }
    // A request with no user agent is that client: its address and an empty agent.
    expect(await identify(req({ "cf-connecting-ip": IP }), COPY)).toEqual({ ip: IP, userAgent: "", copy: false });
  });

  it("a request with no client address fails naming the header it lacks", async () => {
    await expect(identify(req({ "user-agent": UA }), COPY)).rejects.toThrow(/cf-connecting-ip/);
    const noClient = req({ "cf-connecting-ip": "198.51.100.1", "x-statbotics-copy-token": COPY });
    await expect(identify(noClient, COPY)).rejects.toThrow(/x-statbotics-client-ip/);
  });
});

describe("with `LIMITS_ACT` 0 (logging without acting)", () => {
  it("a fifth request in flight is counted `would_wait` and answered at once", async () => {
    const w = world("0");
    const held: Admission[] = [];
    for (let i = 0; i < 5; i++) held.push(await admitted(w, own()));
    expect(held.map((a) => a.response)).toEqual([null, null, null, null, null]);
    expect(held.map((a) => a.queueMs)).toEqual([0, 0, 0, 0, 0]);
    for (const a of held) await a.done(ANSWERED);
    endInterval(w);
    expect(only(w)).toMatchObject({ requests: 5, max_in_flight: 5, would_wait: 1, would_refuse_queue: 0, acting: 0, limits_state: "queued" });
  });

  it("a request answered before its turn would have come counts as waited, its time not known", async () => {
    const w = world("0");
    const held: Admission[] = [];
    for (let i = 0; i < 5; i++) held.push(await admitted(w, own()));
    w.clock.advance(1_000);
    await held[4].done(ANSWERED);
    for (const a of held.slice(0, 4)) await a.done(ANSWERED);
    endInterval(w);
    expect(only(w)).toMatchObject({ requests: 5, would_wait: 1, would_wait_ms_max: 0, would_wait_ms_total: 0, limits_state: "queued" });
  });

  it("a request that would have waited past 30 s is counted `would_refuse_queue`", async () => {
    const w = world("0");
    const first: Admission[] = [];
    for (let i = 0; i < 4; i++) first.push(await admitted(w, own()));
    const fifth = await admitted(w, own());
    const sixth = await admitted(w, own());
    // At 29 s one of the four ends: the fifth would have started then, inside its 30 s.
    w.clock.advance(29_000);
    await first[0].done(ANSWERED);
    // The sixth is still behind the other three at 30 s.
    w.clock.advance(1_500);
    for (const a of [...first.slice(1), fifth, sixth]) await a.done(ANSWERED);
    endInterval(w);
    // The fifth would have waited 29 s; the sixth its whole 30 s, then been refused.
    expect(only(w)).toMatchObject({
      requests: 6,
      max_in_flight: 6,
      would_wait: 2,
      would_refuse_queue: 1,
      would_wait_ms_max: 30_000,
      would_wait_ms_total: 59_000,
      limits_state: "refused",
    });
    expect(w.clock.pending()).toBe(0);
  });

  it("the line says whether the client was at a limit: refused, queued, close (4 in flight, or 480 or more in a minute) or clear", () => {
    const f: Figures = {
      client: "c1", start: T0, requests: 10, maxInFlight: 3, maxPerMinute: 479, wouldWait: 0, wouldWaitMsMax: 0,
      wouldWaitMsTotal: 0, wouldRefuseQueue: 0, wouldRefuseBudget: 0, ticketsDropped: 0, acting: true, userAgent: UA,
      country: "US", asOrg: "none", answered: 10, latency: new Array<number>(12).fill(0), latencyMaxMs: 0, slow: 0,
      storeWaitMsMax: 0, storeWaitMsTotal: 0, answeredOrdinary: 10, answeredBulk: 0,
      latencyBulk: new Array<number>(12).fill(0), latencyBulkMaxMs: 0, storeRetries: 0,
    };
    const states = [
      f,
      { ...f, maxInFlight: 4 },
      { ...f, maxPerMinute: 480 },
      { ...f, maxInFlight: 5, wouldWait: 1 },
      { ...f, maxInFlight: 5, wouldWait: 1, wouldRefuseQueue: 1 },
      { ...f, maxPerMinute: 601, wouldRefuseBudget: 1 },
    ].map((x) => lineOf(x).attributes.limits_state);
    expect(states).toEqual(["clear", "close", "close", "queued", "refused", "refused"]);
    expect(lineOf({ ...f, maxInFlight: 4 }).message).toMatch(/; close$/);
  });

  it("a request that would wait sets no timer, so nothing keeps the queue object awake between requests", async () => {
    const w = world("0");
    const held: Admission[] = [];
    for (let i = 0; i < 6; i++) held.push(await admitted(w, own()));
    expect(w.cores.size).toBe(1);
    expect([...w.cores.values()][0].waiting()).toBe(2);
    expect(w.clock.pending()).toBe(0);
    // Its 30 s are judged at the queue's next call: the alarm at the interval's end.
    endInterval(w);
    expect(only(w)).toMatchObject({ would_wait: 2, would_refuse_queue: 2 });
    for (const a of held) await a.done(ANSWERED);
  });

  it("the most requests in a minute is the queue's own count, every isolate's", async () => {
    // 601 requests of one client within a minute, each reaching another isolate (each
    // isolate counts 1): the queue object sees them all.
    const w = world("0");
    for (let i = 0; i < 601; i++) {
      _resetForTests();
      const a = await admitted(w, own());
      expect(a.response).toBeNull();
      await a.done(ANSWERED);
      w.clock.advance(50);
    }
    // The next minute starts again.
    w.clock.advance(60_000 - 30_050);
    for (let i = 0; i < 10; i++) await (await admitted(w, own())).done(ANSWERED);
    endInterval(w);
    expect(only(w)).toMatchObject({ requests: 611, max_per_minute: 601, would_refuse_budget: 1, would_wait: 0 });
  });

  it("a ticket never left is dropped after TICKET_STALE_MS and counted, and frees its place", async () => {
    const w = world("0");
    // A request whose leave was lost.
    await admitted(w, own());
    w.clock.advance(TICKET_STALE_MS);
    const four: Admission[] = [];
    for (let i = 0; i < 4; i++) four.push(await admitted(w, own()));
    for (const a of four) await a.done(ANSWERED);
    endInterval(w);
    const last = w.lines.at(-1)!.attributes;
    expect(last).toMatchObject({ requests: 4, would_wait: 0, max_in_flight: 4 });
    expect(w.lines.reduce((n, l) => n + Number(l.attributes.tickets_dropped), 0)).toBe(1);
  });

  it("tickets are random, so a ticket of a queue object started before leaves nothing of a new one's", async () => {
    const clock = new FakeClock(T0);
    const facts: EnterFacts = { client: "c1", perMinute: 1, acting: false, userAgent: UA, country: "US", asOrg: "Example" };
    const before = new ClientLimits(clock, () => undefined);
    const old = await before.enter(facts);
    const after = new ClientLimits(clock, () => undefined);
    const lines: ClientLimitsLine[] = [];
    const fresh = new ClientLimits(clock, (l) => lines.push(l));
    const mine = await fresh.enter(facts);
    expect(mine.ticket).not.toBe(old.ticket);
    expect(after.waiting()).toBe(0);
    fresh.leave(old.ticket as string, ANSWERED);
    // The new object's request is still in flight: a fifth would still have to wait behind it.
    for (let i = 0; i < 3; i++) await fresh.enter(facts);
    await fresh.enter(facts);
    expect(fresh.waiting()).toBe(1);
  });

  it("one `client-limits` line per client per interval, holding no IP address", async () => {
    const w = world("0");
    const long = "agent/".repeat(40);
    await (await admitted(w, own())).done(ANSWERED);
    await (await admitted(w, own())).done(ANSWERED);
    await (await admitted(w, copied("192.0.2.50", long))).done(ANSWERED);
    endInterval(w);
    expect(w.lines).toHaveLength(2);
    const byClient = new Map(w.lines.map((l) => [l.attributes.client, l.attributes]));
    const a = byClient.get(await clientId(IP, UA, SECRET));
    const b = byClient.get(await clientId("192.0.2.50", long, SECRET));
    expect(a).toEqual({
      event: "client-limits",
      client: await clientId(IP, UA, SECRET),
      user_agent: UA,
      country: "none",
      as_org: "none",
      interval_start: "2026-12-17T18:00:00Z",
      requests: 2,
      max_in_flight: 1,
      max_per_minute: 2,
      would_wait: 0,
      would_wait_ms_max: 0,
      would_wait_ms_total: 0,
      would_refuse_queue: 0,
      would_refuse_budget: 0,
      tickets_dropped: 0,
      acting: 0,
      // Each answered request's latency at the Worker (ANSWERED: 40 ms, 10 ms on the row store).
      answered: 2,
      lat_p50_s: 0.02,
      lat_p99_s: 0.04,
      lat_max_s: 0.04,
      lat_slow: 0,
      store_wait_ms_max: 10,
      store_wait_ms_total: 20,
      lat_b_0_05: 2,
      lat_b_0_1: 0,
      lat_b_0_25: 0,
      lat_b_0_5: 0,
      lat_b_1: 0,
      lat_b_2: 0,
      lat_b_5: 0,
      lat_b_10: 0,
      lat_b_30: 0,
      lat_b_60: 0,
      lat_b_300: 0,
      lat_b_inf: 0,
      // Whether it was at a limit, and its answered requests by size (none bulk).
      limits_state: "clear",
      answered_ordinary: 2,
      answered_bulk: 0,
      lat_bulk_max_s: 0,
      ...Object.fromEntries(
        ["b_0_05", "b_0_1", "b_0_25", "b_0_5", "b_1", "b_2", "b_5", "b_10", "b_30", "b_60", "b_300", "b_inf"].map((b) => [`lat_bulk_${b}`, 0]),
      ),
      // The row store's reads tried again for its answers (store_read.ts): none.
      store_retries: 0,
    });
    expect(new TextEncoder().encode(String(b?.user_agent)).length).toBe(120);
    for (const line of w.lines) {
      const text = JSON.stringify(line);
      for (const ip of [IP, "192.0.2.50", "198.51.100.1"]) expect(text).not.toContain(ip);
    }
    // An interval with no request writes no line; closing twice writes nothing more.
    for (const c of w.cores.values()) c.close();
    endInterval(w);
    expect(w.lines).toHaveLength(2);
  });

  it("the row store's reads tried again for a client's answers are `store_retries` on its line; figures kept before they were counted carry 0", async () => {
    const w = world("0");
    await (await admitted(w, own())).done({ ...ANSWERED, storeRetries: 2 });
    await (await admitted(w, own())).done({ ...ANSWERED, storeRetries: 1 });
    await (await admitted(w, own())).done(ANSWERED);
    endInterval(w);
    expect(only(w).store_retries).toBe(3);
    const { storeRetries: _left, ...older } = keptFigures({
      client: "c1", start: T0, requests: 1, maxInFlight: 1, maxPerMinute: 1, wouldWait: 0, wouldWaitMsMax: 0, wouldWaitMsTotal: 0,
      wouldRefuseQueue: 0, wouldRefuseBudget: 0, ticketsDropped: 0, acting: true, userAgent: UA, country: "US", asOrg: "Example",
      answered: 1, latency: new Array<number>(12).fill(0), latencyMaxMs: 0, slow: 0, storeWaitMsMax: 0, storeWaitMsTotal: 0,
      answeredOrdinary: 1, answeredBulk: 0, latencyBulk: new Array<number>(12).fill(0), latencyBulkMaxMs: 0, storeRetries: 0,
    });
    expect(keptFigures(older).storeRetries).toBe(0);
    expect(lineOf(keptFigures(older)).attributes.store_retries).toBe(0);
  });

  it("a request of a later interval first closes the earlier one, and requests still in flight count in the next", async () => {
    const w = world("0");
    const long = await admitted(w, own());
    await (await admitted(w, own())).done(ANSWERED);
    w.clock.advance(5 * 60_000 + 1_000);
    await (await admitted(w, own())).done(ANSWERED);
    expect(w.lines.map((l) => [l.attributes.interval_start, l.attributes.requests])).toEqual([["2026-12-17T18:00:00Z", 2]]);
    await long.done(ANSWERED);
    endInterval(w);
    expect(w.lines[1].attributes).toMatchObject({ interval_start: "2026-12-17T18:05:00Z", requests: 1, max_in_flight: 2 });
  });
});

describe("with `LIMITS_ACT` 1 (built now, switched on in phase 3 by the owner's word)", () => {
  it("the fifth waits and the queue's 31st second answers 429", async () => {
    const w = world("1");
    const first: Admission[] = [];
    for (let i = 0; i < 4; i++) first.push(await admitted(w, own()));
    let fifth: Admission | null = null;
    const pending = admitted(w, own()).then((a) => (fifth = a));
    await queued(w, 1);
    w.clock.advance(2_000);
    await turn();
    expect(fifth).toBeNull();
    await first[0].done(ANSWERED);
    await pending;
    expect(fifth).toMatchObject({ response: null, queueMs: 2_000 });

    // The sixth waits behind four in flight that never end within 30 s.
    const sixth = admitted(w, own());
    await queued(w, 1);
    w.clock.advance(30_000);
    const refused = await sixth;
    expect(refused.response?.status).toBe(429);
    expect(await refused.response?.json()).toEqual({ detail: "Too Many Requests" });
    expect(refused.queueMs).toBe(30_000);
    for (const a of [...first.slice(1), fifth as unknown as Admission]) await a.done(ANSWERED);
    await refused.done(ANSWERED);
    endInterval(w);
    expect(only(w)).toMatchObject({ requests: 6, would_wait: 2, would_refuse_queue: 1, acting: 1 });
  });

  it("past 600 a minute is answered 429 with the time to wait, and waits in no queue", async () => {
    const w = world("1");
    w.clock.advance(15_000);
    for (let i = 0; i < 600; i++) await (await admitted(w, own())).done(ANSWERED);
    const over = await admitted(w, own());
    expect(over.response?.status).toBe(429);
    expect(over.response?.headers.get("retry-after")).toBe("45");
    await over.done(ANSWERED);
    endInterval(w);
    expect(only(w)).toMatchObject({ requests: 601, would_refuse_budget: 1, would_wait: 0, max_in_flight: 1 });
  });

  // The ship of Mon 2026-12-21: a burst 18 s before an interval's end, the interval closed by
  // the alarm while requests still waited, then answers and 429s after it.
  async function burstAcrossTheEnd(w: World, answerFirst: boolean): Promise<Admission[]> {
    w.clock.advance(5 * 60_000 - 18_000);
    const first: Admission[] = [];
    for (let i = 0; i < 4; i++) first.push(await admitted(w, own()));
    const waiting = [0, 1, 2].map(() => admitted(w, own()));
    await queued(w, 3);
    // The alarm at the interval's end.
    w.clock.advance(18_000);
    for (const c of w.cores.values()) c.close();
    expect(w.lines).toHaveLength(1);
    // 4 s into the next interval one of the four is answered and the first waiting starts
    // (it waited 22 s); at 12 s the other two have waited 30 s and are refused.
    w.clock.advance(4_000);
    if (answerFirst) await first[0].done(ANSWERED);
    await turn();
    w.clock.advance(8_000);
    const done = await Promise.all(waiting);
    for (const a of [...first.slice(answerFirst ? 1 : 0), ...done]) await a.done(ANSWERED);
    endInterval(w);
    return done;
  }

  it("waits that cross an interval's end are counted, with the client's facts, in the interval in which they end", async () => {
    const w = world("1");
    const done = await burstAcrossTheEnd(w, true);
    expect(done.map((a) => a.response?.status ?? 200)).toEqual([200, 429, 429]);
    expect(w.lines).toHaveLength(2);
    // The interval in which their waits ended: one waited 22 s, two waited 30 s and were refused.
    const after = w.lines[1];
    expect(after.message).toMatch(/; 3 waited \(at most 30 s\), 2 refused;/);
    expect(after.attributes).toMatchObject({
      requests: 0,
      user_agent: UA,
      acting: 1,
      would_wait: 3,
      would_wait_ms_max: 30_000,
      would_wait_ms_total: 82_000,
      would_refuse_queue: 2,
      answered: 5,
      limits_state: "refused",
    });
    // The interval in which they entered: 7 requests, 7 in flight, no wait ended yet.
    expect(w.lines[0].attributes).toMatchObject({ requests: 7, max_in_flight: 7, would_wait: 0, would_refuse_queue: 0, acting: 1 });
  });

  it("refusals after an interval's end are counted even when no answer opened the next interval first", async () => {
    const w = world("1");
    const done = await burstAcrossTheEnd(w, false);
    expect(done.map((a) => a.response?.status ?? 200)).toEqual([429, 429, 429]);
    expect(w.lines).toHaveLength(2);
    expect(w.lines[1].attributes).toMatchObject({
      user_agent: UA,
      acting: 1,
      would_wait: 3,
      would_wait_ms_total: 90_000,
      would_refuse_queue: 3,
      limits_state: "refused",
    });
  });

  it("the queue's answer to `enter` says how long the request waited for its turn: 0 at once, the wait when promoted, 30 s when refused", async () => {
    const clock = new FakeClock(T0);
    const q = new ClientLimits(clock, () => undefined);
    const facts: EnterFacts = { client: "c1", perMinute: 1, acting: true, userAgent: UA, country: "US", asOrg: "none" };
    const four: Entered[] = [];
    for (let i = 0; i < 4; i++) four.push(await q.enter(facts));
    expect(four.map((e) => e.waitedMs)).toEqual([0, 0, 0, 0]);
    const fifth = q.enter(facts);
    clock.advance(2_500);
    q.leave(four[0].ticket as string, ANSWERED);
    expect(await fifth).toMatchObject({ outcome: "go", waitedMs: 2_500 });
    const sixth = q.enter(facts);
    clock.advance(30_000);
    expect(await sixth).toMatchObject({ outcome: "refused-queue", waitedMs: 30_000 });
  });

  it("an admission carries the queue object's account (`queue`), and none from an object that gives none", async () => {
    const account = { objectMs: 7, ageMs: 50_000, first: false, readyMs: 3, syncMs: 12 };
    const ns = (entered: Entered) =>
      ({ idFromName: (n: string) => n, get: () => ({ enter: async () => entered, leave: async () => undefined }) }) as unknown as LimitsEnv["CLIENT_QUEUE"];
    const env = { CLIENT_QUEUE: ns({ ticket: "t", outcome: "go", waitedMs: 0, object: account }), LIMITS_ACT: "1", COPY_TOKEN: COPY, ROW_STORE_TOKEN: SECRET } as unknown as LimitsEnv;
    const a = await admit(own(), env, createExecutionContext(), new FakeClock(T0));
    expect(a.queue).toEqual({ waitedMs: 0, ...account });
    const older = { ...env, CLIENT_QUEUE: ns({ ticket: "t", outcome: "go" } as Entered) } as LimitsEnv;
    expect((await admit(own(), older, createExecutionContext(), new FakeClock(T0))).queue).toBeNull();
  });

  it("what the queue adds to a request is the admission's `queueMs`, the figure for the request's line", async () => {
    const w = world("1");
    const a = await admitted(w, own());
    expect(a.queueMs).toBe(0);
    await a.done(ANSWERED);
  });
});

describe("the setting and the queue's object", () => {
  it("`LIMITS_ACT` other than 0 or 1 is refused naming it", async () => {
    const w = world("0");
    (w.env as { LIMITS_ACT: string }).LIMITS_ACT = "yes";
    await expect(admitted(w, own())).rejects.toThrow(/LIMITS_ACT/);
  });

  it("the interval's figures survive the queue's object being started again, and its alarm writes the line", async () => {
    const stored = new Map<string, unknown>();
    const alarms: number[] = [];
    const written: ClientLimitsLine[] = [];
    const ctx: QueueState = {
      storage: {
        get: async <T>(k: string) => stored.get(k) as T | undefined,
        put: async (k: string, v: unknown) => void stored.set(k, structuredClone(v)),
        delete: async (k: string) => stored.delete(k),
        setAlarm: async (at: number) => void alarms.push(at),
        sync: async () => undefined,
      },
      waitUntil: () => undefined,
    };
    const clock = new FakeClock(T0 + 1_000);
    const start = async () => {
      const q = new KeptLimits(ctx, clock, (l) => written.push(l));
      await q.ready;
      return q;
    };
    const facts: EnterFacts = { client: "c1", perMinute: 1, acting: false, userAgent: UA, country: "US", asOrg: "Example" };
    let q = await start();
    const e = await q.enter(facts);
    await q.leave(e.ticket as string, ANSWERED);
    expect(alarms).toEqual([T0 + 5 * 60_000]);
    // The object is evicted and started again before its alarm.
    q = await start();
    clock.advance(5 * 60_000);
    await q.alarm();
    expect(written).toHaveLength(1);
    expect(written[0].attributes).toMatchObject({ client: "c1", requests: 1, country: "US", as_org: "Example" });
    expect(stored.has("interval")).toBe(false);
  });

  it("the object's account of an `enter`: its time inside the object, its age, whether it is the instance's first, its start's storage read, and its latest write's confirmation", async () => {
    const stored = new Map<string, unknown>();
    const clock = new FakeClock(T0);
    const pending: Promise<unknown>[] = [];
    const ctx: QueueState = {
      storage: {
        // The start's read takes 120 ms, a write's confirmation 400 ms, on the test's clock.
        get: <T>(k: string) => new Promise<T | undefined>((resolve) => setTimeout(() => (clock.advance(120), resolve(stored.get(k) as T | undefined)), 0)),
        put: async (k: string, v: unknown) => void stored.set(k, structuredClone(v)),
        delete: async (k: string) => stored.delete(k),
        setAlarm: async () => undefined,
        sync: () => new Promise<void>((resolve) => setTimeout(() => (clock.advance(400), resolve()), 0)),
      },
      waitUntil: (p) => void pending.push(p),
    };
    const q = new KeptLimits(ctx, clock, () => undefined);
    const facts: EnterFacts = { client: "c1", perMinute: 1, acting: true, userAgent: UA, country: "US", asOrg: "Example" };
    const first = await q.enter(facts);
    expect(first.object).toEqual({ objectMs: 120, ageMs: 0, first: true, readyMs: 120, syncMs: null });
    await Promise.all(pending);
    clock.advance(1_000);
    const second = await q.enter(facts);
    expect(second.object).toEqual({ objectMs: 0, ageMs: 1_520, first: false, readyMs: 120, syncMs: 400 });
  });
});
