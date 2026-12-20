// index.ts gives the request's line its client and its waits on the row store, and gives
// the client's queue the answer's latency when the request leaves it (the burst findings,
// docs/superpowers/plans/2026-12-17-server-on-cloudflare-burst-findings.md, fault D).
import { env, runInDurableObject } from "cloudflare:test";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { clientId } from "../../src/limits";
import * as lines from "../w1/fake_lines";
import { FIXTURE } from "../w1/fixture";
import { get, load, reset } from "../w1/helpers";

vi.mock("../../src/lines", () => import("../w1/fake_lines"));

const CLIENT = { "cf-connecting-ip": "192.0.2.44", "user-agent": "wiring-test/1.0" };

describe("the request's line and the client's queue", () => {
  beforeEach(async () => {
    await reset("main");
    await load(FIXTURE);
    lines.clearLines();
  });

  it("the line names the client and its waits; the queue counts the answer's latency", async () => {
    const r = await get("/v3/team/254", { headers: CLIENT });
    expect(r.status).toBe(200);
    const id = await clientId(CLIENT["cf-connecting-ip"], CLIENT["user-agent"], env.ROW_STORE_TOKEN);
    const line = lines.request.mock.calls.at(-1)?.[0];
    expect(line).toMatchObject({ client: id, cached: false });
    expect(line.inForceMs).toBeGreaterThanOrEqual(0);
    expect(line.storeMs).toBeGreaterThanOrEqual(0);
    const stub = env.CLIENT_QUEUE.get(env.CLIENT_QUEUE.idFromName(id));
    const kept = await runInDurableObject(stub, async (_i, state) => state.storage.get<Record<string, unknown>>("interval"));
    expect(kept).toMatchObject({ client: id, requests: 1, answered: 1 });
  });

  it("a request the limits cannot name has a line without a client, and the failure is the observer's", async () => {
    const r = await get("/v3/team/254", { headers: { "user-agent": "no-address/1.0" } });
    expect(r.status).toBe(200);
    expect(lines.request.mock.calls.at(-1)?.[0]).toMatchObject({ client: null });
    expect(lines.observeFailed).toHaveBeenCalledTimes(1);
  });
});
