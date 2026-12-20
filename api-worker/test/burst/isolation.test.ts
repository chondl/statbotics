// A cached answer does not wait for the row store, and requests in one isolate share what
// they can (the burst findings, docs/superpowers/plans/2026-12-17-server-on-cloudflare-
// burst-findings.md, faults B and C). The row store here is the real one behind a binding
// whose `inForce` and `read` calls the test holds until it lets them go, as a row store busy
// with another client's burst holds them.
import { createExecutionContext, env, waitOnExecutionContext } from "cloudflare:test";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import worker from "../../src/index";
import { clock, IN_FORCE_MAX_AGE_MS, IN_FORCE_TTL_MS, waitingForTests } from "../../src/cache";
import type { Env } from "../../src/types";
import * as lines from "../w1/fake_lines";
import { FIXTURE, keysOf } from "../w1/fixture";
import { BEGIN, call, load, ORIGIN, reset, row } from "../w1/helpers";

vi.mock("../../src/lines", () => import("../w1/fake_lines"));

let now = 50_000_000;

type Held = { name: "inForce" | "read"; go: () => void };

// The row store binding, every call counted; while `holding`, each call waits until the test
// lets it go.
function gated() {
  const calls = { inForce: 0, read: 0 };
  const held: Held[] = [];
  const state = { holding: false };
  const binding = {
    idFromName: (name: string) => env.ROW_STORE.idFromName(name),
    get: (id: DurableObjectId) => {
      const real = env.ROW_STORE.get(id);
      const wrap =
        (name: "inForce" | "read") =>
        async (...args: unknown[]) => {
          calls[name] += 1;
          if (state.holding) await new Promise<void>((go) => held.push({ name, go }));
          return (real[name] as (...a: unknown[]) => Promise<unknown>)(...args);
        };
      return { inForce: wrap("inForce"), read: wrap("read") };
    },
  } as unknown as Env["ROW_STORE"];
  const release = () => {
    state.holding = false;
    for (const h of held.splice(0)) h.go();
  };
  return { binding, calls, held, state, release };
}

// A request sent without waiting for it: its answer, and its background work to wait for.
function send(path: string, store: Env["ROW_STORE"]) {
  const ctx = createExecutionContext();
  const answer = worker.fetch(new Request(`${ORIGIN}${path}`), { ...env, ROW_STORE: store } as Env, ctx);
  const done = { value: false };
  void answer.then(() => (done.value = true));
  return { answer, ctx, done };
}

async function settle(sent: { answer: Promise<Response>; ctx: ExecutionContext }): Promise<string> {
  const text = await (await sent.answer).text();
  await waitOnExecutionContext(sent.ctx);
  return text;
}

// Until `cond` holds, the test yields to the runtime, a bounded number of times.
async function until(cond: () => boolean): Promise<void> {
  for (let i = 0; i < 1000 && !cond(); i++) await new Promise((r) => setTimeout(r, 0));
  if (!cond()) throw new Error("the condition never held");
}

describe("a burst does not hold up what the isolate can answer alone", () => {
  beforeEach(async () => {
    await reset("main");
    await load(FIXTURE);
    lines.clearLines();
    now += 10_000_000;
    clock.now = () => now;
  });
  afterEach(() => {
    clock.now = () => Date.now();
  });

  it("a cached answer is given while the row store holds the in-force read (fault B)", async () => {
    const store = gated();
    const first = await settle(send("/v3/team/254", store.binding));
    expect(store.calls).toEqual({ inForce: 1, read: 1 });
    // The number held is past its 5 s, the row store busy: the cached answer does not wait.
    now += IN_FORCE_TTL_MS + 1;
    store.state.holding = true;
    const cached = send("/v3/team/254", store.binding);
    const text = await (await cached.answer).text();
    expect([text, store.held.map((h) => h.name)]).toEqual([first, ["inForce"]]);
    expect(lines.request.mock.calls.at(-1)?.[0]).toMatchObject({ cached: true, inForceMs: 0 });
    // The number is read again in the background, once.
    store.release();
    await waitOnExecutionContext(cached.ctx);
    expect(store.calls).toEqual({ inForce: 2, read: 1 });
  });

  it("past 30 s a request waits for the number, so a cached answer outlasts a publish by at most 30 s", async () => {
    const store = gated();
    expect(keysOf(await settle(send("/v3/years?offset=0", store.binding)))).toEqual(["2019", "2025", "2026"]);
    // A publish adds a season and commits.
    const opened = (await (await call("POST", "/_row-store/main/publish", { body: BEGIN })).json()) as { publish: number };
    await call("POST", `/_row-store/main/publish/${opened.publish}/rows`, {
      body: { table: "year", upserts: [row("year", "2024", "2024\t2024", { year: 2024, cols: "{}" }, '{"k":"2024"}')], deletes: [] },
    });
    await call("POST", `/_row-store/main/publish/${opened.publish}/commit`, { body: {} });
    // Under 30 s after the number's reading the old answer may still be given ...
    now += IN_FORCE_MAX_AGE_MS - 1;
    store.state.holding = true;
    const stale = send("/v3/years?offset=0", store.binding);
    expect(keysOf(await (await stale.answer).text())).toEqual(["2019", "2025", "2026"]);
    store.release();
    await waitOnExecutionContext(stale.ctx);
    // ... and the request after the background reading has the new publish's answer.
    expect(keysOf(await settle(send("/v3/years?offset=0", store.binding)))).toEqual(["2019", "2024", "2025", "2026"]);
  });

  it("a request whose number is 30 s old waits for a fresh one and is answered from it", async () => {
    const store = gated();
    await settle(send("/v3/years?offset=0", store.binding));
    const opened = (await (await call("POST", "/_row-store/main/publish", { body: BEGIN })).json()) as { publish: number };
    await call("POST", `/_row-store/main/publish/${opened.publish}/rows`, {
      body: { table: "year", upserts: [row("year", "2023", "2023\t2023", { year: 2023, cols: "{}" }, '{"k":"2023"}')], deletes: [] },
    });
    await call("POST", `/_row-store/main/publish/${opened.publish}/commit`, { body: {} });
    now += IN_FORCE_MAX_AGE_MS;
    store.state.holding = true;
    const waiting = send("/v3/years?offset=0", store.binding);
    await until(() => store.held.length === 1);
    expect([waiting.done.value, store.held.map((h) => h.name)]).toEqual([false, ["inForce"]]);
    store.release();
    expect(keysOf(await settle(waiting))).toEqual(["2019", "2023", "2025", "2026"]);
  });

  it("requests that need the number at once share one in-force read (fault C)", async () => {
    const store = gated();
    store.state.holding = true;
    // A new isolate holds no number: every request needs one.
    const sent = ["/v3/team/254", "/v3/team/1678", "/v3/teams?limit=2", "/v3/years"].map((p) => send(p, store.binding));
    await until(() => waitingForTests().inForce === 4);
    store.release();
    for (const s of sent) await settle(s);
    expect(store.calls.inForce).toBe(1);
  });

  it("identical requests in flight together make one read of the row store (fault C)", async () => {
    const store = gated();
    await settle(send("/v3/team/254", store.binding));
    store.calls.read = 0;
    store.state.holding = true;
    const sent = [1, 2, 3].map(() => send("/v3/teams?limit=2&offset=1", store.binding));
    await until(() => waitingForTests().reads === 3);
    store.release();
    const bodies = [];
    for (const s of sent) bodies.push(await settle(s));
    expect(store.calls.read).toBe(1);
    expect(new Set(bodies).size).toBe(1);
    expect(lines.request.mock.calls.slice(-3).map((c) => c[0].cached)).toEqual([false, false, false]);
  });
});
