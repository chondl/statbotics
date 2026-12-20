// What the review after the preparatory ship found untested or unreported in the burst
// isolation (docs/superpowers/plans/2026-12-17-server-on-cloudflare-after-prep-review.md,
// findings 6 and 7 and "Not verified"): a read shared by requests outlives its first
// requester; a shared read that fails fails each sharer; a publish number 30 s old whose
// read fails is served as held; the side index's fill beside writes; the fill's report.
import { createExecutionContext, env, runDurableObjectAlarm, runInDurableObject, waitOnExecutionContext } from "cloudflare:test";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import worker from "../../src/index";
import { clock, IN_FORCE_MAX_AGE_MS, waitingForTests } from "../../src/cache";
import { rowStore, type RowStore } from "../../src/row_store";
import { SIDE_TABLES } from "../../src/schema";
import { fillState, fillStep } from "../../src/side_index";
import type { Env, UpsertRow } from "../../src/types";
import * as lines from "../w1/fake_lines";
import { FIXTURE } from "../w1/fixture";
import { BEGIN, load, ORIGIN, reset, row } from "../w1/helpers";

vi.mock("../../src/lines", () => import("../w1/fake_lines"));

let now = 90_000_000;

// A request's execution context whose `waitUntil` promises the test can see.
function recordingContext() {
  const real = createExecutionContext();
  const held: Promise<unknown>[] = [];
  const ctx = {
    waitUntil: (p: Promise<unknown>) => {
      held.push(p);
      real.waitUntil(p);
    },
    passThroughOnException: () => real.passThroughOnException(),
    props: {},
  } as unknown as ExecutionContext;
  return { ctx, real, held };
}

// The row store binding with `read` (or `inForce`) held until the test lets it go, and
// optionally failing when let go.
function gated(fail: { read?: boolean; inForce?: boolean } = {}) {
  const calls = { inForce: 0, read: 0 };
  const held: (() => void)[] = [];
  const state = { holding: false };
  const binding = {
    idFromName: (name: string) => env.ROW_STORE.idFromName(name),
    get: (id: DurableObjectId) => {
      const real = env.ROW_STORE.get(id);
      const wrap =
        (name: "inForce" | "read") =>
        async (...args: unknown[]) => {
          calls[name] += 1;
          if (state.holding) await new Promise<void>((go) => held.push(go));
          if (fail[name]) throw new Error(`the row store's ${name} failed`);
          return (real[name] as (...a: unknown[]) => Promise<unknown>)(...args);
        };
      return { inForce: wrap("inForce"), read: wrap("read") };
    },
  } as unknown as Env["ROW_STORE"];
  const release = () => {
    state.holding = false;
    for (const go of held.splice(0)) go();
  };
  return { binding, calls, state, release };
}

function send(path: string, store: Env["ROW_STORE"], ctx: ExecutionContext = createExecutionContext()) {
  return worker.fetch(new Request(`${ORIGIN}${path}`), { ...env, ROW_STORE: store } as Env, ctx);
}

// A request answered and its background work (the cache's put) done.
async function settled(path: string, store: Env["ROW_STORE"]): Promise<string> {
  const ctx = createExecutionContext();
  const text = await (await send(path, store, ctx)).text();
  await waitOnExecutionContext(ctx);
  return text;
}

async function until(cond: () => boolean): Promise<void> {
  for (let i = 0; i < 1000 && !cond(); i++) await new Promise((r) => setTimeout(r, 0));
  if (!cond()) throw new Error("the condition never held");
}

describe("reads shared between requests", () => {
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

  it("the request that makes a shared read keeps it alive, so its sharers are answered when it goes away", async () => {
    const store = gated();
    // A number held, so the requests below wait only on the read they share.
    await (await send("/v3/team/254", store.binding)).text();
    store.state.holding = true;
    const first = recordingContext();
    void send("/v3/teams?limit=2&offset=1", store.binding, first.ctx); // its client goes away: never awaited
    const sharer = send("/v3/teams?limit=2&offset=1", store.binding);
    await until(() => waitingForTests().reads === 2);
    // The first request's context holds the shared read until it settles.
    let settled = false;
    void Promise.all(first.held).then(() => (settled = true));
    await new Promise((r) => setTimeout(r, 0));
    expect(settled).toBe(false);
    store.release();
    const answer = await sharer;
    expect(answer.status).toBe(200);
    expect(JSON.parse(await answer.text()).length).toBe(2);
    await waitOnExecutionContext(first.real);
    expect(store.calls.read).toBe(2); // the first request's own read, then the one shared
  });

  it("a shared in-force read is kept alive by the request that started it", async () => {
    const store = gated();
    store.state.holding = true;
    const first = recordingContext();
    void send("/v3/team/254", store.binding, first.ctx);
    const sharer = send("/v3/team/1678", store.binding);
    await until(() => waitingForTests().inForce === 2);
    // The first request's context holds the in-force read until it settles.
    let settled = false;
    void Promise.all(first.held).then(() => (settled = true));
    await new Promise((r) => setTimeout(r, 0));
    expect([first.held.length > 0, settled]).toEqual([true, false]);
    store.release();
    expect((await sharer).status).toBe(200);
    await waitOnExecutionContext(first.real);
    expect(store.calls.inForce).toBe(1);
  });

  it("a shared read that fails fails each request sharing it, and is not kept", async () => {
    const ok = gated();
    await (await send("/v3/team/254", ok.binding)).text();
    const store = gated({ read: true });
    store.state.holding = true;
    const sent = [1, 2, 3].map(() => send("/v3/teams?country=USA&limit=3", store.binding));
    await until(() => waitingForTests().reads === 3);
    store.release();
    const statuses = [];
    for (const s of sent) statuses.push((await s).status);
    expect(statuses).toEqual([500, 500, 500]);
    expect(store.calls.read).toBe(1);
    // Nothing failed was kept: the same request reads the row store again.
    expect((await send("/v3/teams?country=USA&limit=3", ok.binding)).status).toBe(200);
  });

  it("a publish number 30 s old whose reading fails is used as held, and the failure is a Sentry error", async () => {
    const ok = gated();
    const first = await settled("/v3/team/254", ok.binding);
    now += IN_FORCE_MAX_AGE_MS;
    const failing = gated({ inForce: true });
    const answer = await send("/v3/team/254", failing.binding);
    expect([answer.status, await answer.text()]).toEqual([200, first]);
    expect(lines.request.mock.calls.at(-1)?.[0]).toMatchObject({ cached: true });
    expect(lines.error).toHaveBeenCalledTimes(1);
    expect(failing.calls.inForce).toBe(1);
  });
});

describe("the side index's fill", () => {
  beforeEach(async () => {
    await reset("main");
    await load(FIXTURE);
    lines.clearLines();
  });

  const match = (key: string, red1: number) =>
    row("matches", key, `2026\t${key}`, { key, year: 2026, event: "2026casj", week: 1, elim: 0, red_1: red1, red_2: 1, red_3: 2, blue_1: 3, blue_2: 4, blue_3: 5, red_score: 1 }, `{"k":"${key}"}`);

  async function write(stub: DurableObjectStub<RowStore>, table: string, upserts: UpsertRow[], deletes: string[] = []) {
    const opened = (await stub.publishBegin(BEGIN)) as { publish: number };
    await stub.publishRows(opened.publish, { table, upserts, deletes });
    await stub.publishCommit(opened.publish);
  }

  const entries = (stub: DurableObjectStub<RowStore>) =>
    runInDurableObject(stub, (_i, state) => state.storage.sql.exec("SELECT * FROM side_index ORDER BY tbl, col, val, yr, rid").toArray());

  it("rows written before the fill reaches their table and after it have exactly their entries", async () => {
    const stub = rowStore(env, "main");
    // As at the first start after the ship: rows, no entries, no fill done.
    await runInDurableObject(stub, (_i, state) => {
      state.storage.sql.exec("DELETE FROM side_index");
      state.storage.sql.exec("DELETE FROM meta WHERE name = 'side_index'");
    });
    // The fill has not reached the matches: one added, one changed, one deleted.
    expect(SIDE_TABLES[0]).toBe("matches");
    await write(stub, "matches", [match("2026casj_qm90", 118), match("2026casj_qm1", 999)], ["2026caoc_qm1"]);
    // Part of the matches filled, then more writes, then the rest.
    await runInDurableObject(stub, (_i, state) => fillStep(state.storage.sql, state.storage, 2));
    await write(stub, "matches", [match("2026casj_qm91", 604), match("2026casj_qm1", 254)], ["2026casj_qm90"]);
    await runInDurableObject(stub, (_i, state) => {
      while (!fillStep(state.storage.sql, state.storage, 2).finished);
    });
    const beside = await entries(stub);
    // The same rows' entries made by a fill of them alone.
    await runInDurableObject(stub, (_i, state) => {
      state.storage.sql.exec("DELETE FROM side_index");
      state.storage.sql.exec("DELETE FROM meta WHERE name = 'side_index'");
      while (!fillStep(state.storage.sql, state.storage).finished);
    });
    expect(beside).toEqual(await entries(stub));
    expect(beside.length).toBeGreaterThan(0);
  });

  it("the meta answer says how far the fill has come", async () => {
    const stub = rowStore(env, "main");
    await runInDurableObject(stub, (_i, state) => {
      while (!fillStep(state.storage.sql, state.storage).finished);
    });
    expect((await stub.meta()).side_index).toEqual({ done: [...SIDE_TABLES], after: 0 });
  });

  it("a fill step that raises is a Sentry error and is raised again", async () => {
    const stub = env.ROW_STORE.get(env.ROW_STORE.idFromName(`fill-fails-${Date.now()}`)) as unknown as DurableObjectStub<RowStore>;
    await stub.inForce();
    // Its own fill (empty tables) done first, so no alarm of the runtime's runs meanwhile.
    while (await runDurableObjectAlarm(stub));
    await runInDurableObject(stub, async (instance, state) => {
      state.storage.sql.exec(
        "INSERT INTO meta (name, value) VALUES ('side_index', '{not json') ON CONFLICT(name) DO UPDATE SET value = excluded.value",
      );
      await expect(instance.alarm()).rejects.toThrow();
      expect(() => fillState(state.storage.sql)).toThrow();
    });
    expect(lines.error).toHaveBeenCalledTimes(1);
    expect(lines.error.mock.calls[0][1]).toEqual({ path: "row store: side index fill", family: "row_store" });
  });
});
