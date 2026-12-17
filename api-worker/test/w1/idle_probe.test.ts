// The idle probe (interfaces 7.7): the scheduled handler, every hour, reads the row store
// at fixed hours only, timed.
import { createExecutionContext, createScheduledController, env, waitOnExecutionContext } from "cloudflare:test";
import { beforeEach, describe, expect, it, vi } from "vitest";
import worker from "../../src/index";
import { PROBE_LOOKUP } from "../../src/queries";
import type { Env } from "../../src/types";
import * as lines from "./fake_lines";
import { FIXTURE } from "./fixture";
import { load, reset } from "./helpers";
import { recording } from "./probes";

vi.mock("../../src/lines", () => import("./fake_lines"));

async function tick(hourUtc: number, probe: string, binding: Env["ROW_STORE"]): Promise<void> {
  const controller = createScheduledController({ scheduledTime: Date.UTC(2026, 11, 17, hourUtc, 0, 3), cron: "0 * * * *" });
  const ctx = createExecutionContext();
  await worker.scheduled(controller, { ...env, ROW_STORE: binding, IDLE_PROBE: probe } as Env, ctx);
  await waitOnExecutionContext(ctx);
}

describe("the idle probe", () => {
  beforeEach(async () => {
    await reset("main");
    await load(FIXTURE);
    lines.clearLines();
  });

  it("the scheduled handler reads at 00, 01, 03, 07 and 15 UTC and at no other hour", async () => {
    const { binding, calls } = recording();
    for (let hour = 0; hour < 24; hour++) await tick(hour, "1", binding);
    expect(calls.map((c) => [c.store, c.method, c.req])).toEqual(
      [0, 1, 3, 7, 15].map(() => ["main", "read", { route: PROBE_LOOKUP, params: {} }]),
    );
    expect(lines.idleProbe.mock.calls.map(([fact]) => fact.hourUtc)).toEqual([0, 1, 3, 7, 15]);
    const fact = lines.idleProbe.mock.calls[1][0];
    expect(fact.readMs).toBeGreaterThanOrEqual(0);
    expect(fact.timing).toMatchObject({ first: false });
    expect(fact.timing.idle_ms).toBeGreaterThanOrEqual(0);
    expect(fact.colo).toBe("none");
  });

  it("with `IDLE_PROBE` 0 it reads nothing", async () => {
    const { binding, calls } = recording();
    for (const hour of [0, 1, 3, 7, 15]) await tick(hour, "0", binding);
    expect(calls).toEqual([]);
    expect(lines.idleProbe).not.toHaveBeenCalled();
  });
});
