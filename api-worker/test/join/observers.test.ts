// Phase 2's two observers on the API Worker's request path, as `index.ts` wires them: the
// limits (`limits/`, logging without acting) and the copy comparison (`copy/`). With
// `LIMITS_ACT` 0 neither may delay or change an answer; a failure inside either is
// counted and reaches Sentry through `lines.observeFailed` (the design's "How it is built
// and rolled out", phase 2: "a fault in it must not reach the client's answer").
import { createExecutionContext, env, runInDurableObject, waitOnExecutionContext } from "cloudflare:test";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import worker from "../../src/index";
import * as copy from "../../src/copy";
import { clientId } from "../../src/limits";
import { writeLine } from "../../src/limits/sink";
import type { Env } from "../../src/types";
import * as lines from "../w1/fake_lines";
import { get } from "../w1/helpers";

vi.mock("../../src/lines", () => import("../w1/fake_lines"));

const CLIENT = { "cf-connecting-ip": "192.0.2.10", "user-agent": "observer-test/1.0" };
const ROOT = '{"name":"Year V3 Router"}';

async function sha256Hex(text: string): Promise<string> {
  const digest = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(text));
  return [...new Uint8Array(digest)].map((b) => b.toString(16).padStart(2, "0")).join("");
}

async function copyHeaders(body: string, over: Record<string, string> = {}): Promise<Record<string, string>> {
  return {
    "cf-connecting-ip": "198.51.100.3",
    "x-statbotics-copy-token": env.COPY_TOKEN!,
    "x-statbotics-client-ip": "203.0.113.9",
    "x-statbotics-client-ua": "a-client/2.0",
    "x-statbotics-address": "api-statbotics.popcornpenguins.com",
    "x-statbotics-server-status": "200",
    "x-statbotics-server-sha256": await sha256Hex(body),
    "x-statbotics-server-ms": "41",
    ...over,
  };
}

const realServer = copy.server.fetch;

beforeEach(() => {
  lines.clearLines();
  copy._resetForTests();
});

afterEach(() => {
  copy.server.fetch = realServer;
});

describe("the limits, logging without acting", () => {
  it("with LIMITS_ACT 0 the answer does not wait for the client's queue", async () => {
    // A queue that never answers: the request is answered all the same.
    const hung = {
      idFromName: (name: string) => name,
      get: () => ({ enter: () => new Promise(() => undefined), leave: () => new Promise(() => undefined) }),
    } as unknown as Env["CLIENT_QUEUE"];
    const ctx = createExecutionContext();
    const response = await worker.fetch(
      new Request("https://api-test.statbotics.invalid/v3/", { headers: CLIENT }),
      { ...env, CLIENT_QUEUE: hung } as Env,
      ctx,
    );
    expect([response.status, await response.text()]).toEqual([200, ROOT]);
    expect(lines.request.mock.calls[0][0]).toMatchObject({ status: 200, queueMs: null });
  });

  it("with LIMITS_ACT 0 a request enters its client's queue and leaves it once answered", async () => {
    const r = await get("/v3/", { headers: { ...CLIENT, "user-agent": "enters-and-leaves/1.0" } });
    expect([r.status, r.body]).toEqual([200, ROOT]);
    const id = await clientId(CLIENT["cf-connecting-ip"], "enters-and-leaves/1.0", env.ROW_STORE_TOKEN);
    const stub = env.CLIENT_QUEUE.get(env.CLIENT_QUEUE.idFromName(id));
    const kept = await runInDurableObject(stub, async (_instance, state) => state.storage.get<Record<string, unknown>>("interval"));
    expect(kept).toMatchObject({ client: id, requests: 1, maxInFlight: 1, wouldWait: 0, acting: false });
    expect(lines.observeFailed).not.toHaveBeenCalled();
  });

  it("a failure inside the limits leaves the answer unchanged and is one observeFailed call naming the limits", async () => {
    // No CF-Connecting-IP: the limits cannot name the client and raise.
    const r = await get("/v3/", { headers: { "user-agent": "no-address/1.0" } });
    expect([r.status, r.body]).toEqual([200, ROOT]);
    expect(lines.observeFailed).toHaveBeenCalledTimes(1);
    expect(lines.observeFailed.mock.calls[0][1]).toEqual({ path: "/v3/", what: "limits" });
    expect(String(lines.observeFailed.mock.calls[0][0])).toContain("cf-connecting-ip");
    expect(lines.error).not.toHaveBeenCalled();
  });

  it("with LIMITS_ACT 1 the request passes the queue and what it added is queue_ms on its line", async () => {
    const r = await get("/v3/", { headers: { ...CLIENT, "user-agent": "acting/1.0" }, env: { LIMITS_ACT: "1" } });
    expect([r.status, r.body]).toEqual([200, ROOT]);
    const facts = lines.request.mock.calls[0][0] as { queueMs: number | null };
    expect(typeof facts.queueMs).toBe("number");
  });
});

describe("the copy comparison", () => {
  it("a copy whose answer matches the server's is answered as any request and counted equal", async () => {
    const r = await get("/v3/", { headers: await copyHeaders(ROOT) });
    expect([r.status, r.body]).toEqual([200, ROOT]);
    expect(lines.observeFailed).not.toHaveBeenCalled();
  });

  it("a copy whose comparison fails is answered as any request, its failure counted and reported", async () => {
    copy.server.fetch = async () => {
      throw new Error("the server could not be reached again");
    };
    const r = await get("/v3/", { headers: await copyHeaders("[]") });
    expect([r.status, r.body]).toEqual([200, ROOT]);
    expect(lines.observeFailed).toHaveBeenCalledTimes(1);
    expect(lines.observeFailed.mock.calls[0][1]).toEqual({ path: "/v3/", what: "copy" });
    expect(lines.error).not.toHaveBeenCalled();
  });

  it("a copy that names no server SHA-256 is answered as any request, its failure reported", async () => {
    const headers = await copyHeaders(ROOT);
    delete headers["x-statbotics-server-sha256"];
    const r = await get("/v3/", { headers });
    expect([r.status, r.body]).toEqual([200, ROOT]);
    expect(lines.observeFailed).toHaveBeenCalledTimes(1);
    expect(lines.observeFailed.mock.calls[0][1]).toEqual({ path: "/v3/", what: "copy" });
    expect(lines.request).toHaveBeenCalledTimes(1);
  });

  it("a copy with an invalid token is 401 and compared with nothing", async () => {
    const r = await get("/v3/", { headers: await copyHeaders(ROOT, { "x-statbotics-copy-token": "forged" }) });
    expect([r.status, r.body]).toEqual([401, '{"detail":"Not authenticated"}']);
    expect(lines.copyLine).not.toHaveBeenCalled();
  });

  it("a route that fails inside a copy is the server's 500 and one lines.error, not an observer's failure", async () => {
    const fail = () => Promise.reject(new Error("the row store could not be reached"));
    const unreachable = {
      idFromName: (name: string) => name,
      get: () => ({ read: fail, inForce: fail, meta: fail }),
    } as unknown as Env["ROW_STORE"];
    copy.server.fetch = async () => new Response("{}", { status: 200 });
    const r = await get("/v3/team_year/254/2026", {
      headers: await copyHeaders("{}"),
      env: { ROW_STORE: unreachable },
    });
    expect([r.status, r.body]).toEqual([500, '{"detail":"Internal Server Error"}']);
    expect(lines.error).toHaveBeenCalledTimes(1);
    expect(lines.error.mock.calls[0][1]).toEqual({ path: "/v3/team_year/254/2026", family: "team_year" });
    expect(lines.request.mock.calls[0][0]).toMatchObject({ status: 500, family: "team_year" });
  });
});

describe("the limits' line", () => {
  it("a queue's client-limits line goes through the lines module and is sent in the queue's own waitUntil", () => {
    const ctx = { waitUntil: vi.fn() };
    writeLine({ message: "Client limits: c1", attributes: { event: "client-limits", client: "c1" } }, ctx);
    expect(lines.clientLimits).toHaveBeenCalledWith("Client limits: c1", { event: "client-limits", client: "c1" });
    expect(lines.flush).toHaveBeenCalledWith(ctx);
  });
});

describe("the request line", () => {
  it("a request answered through both observers has one request line and one flush", async () => {
    const ctx = createExecutionContext();
    const response = await worker.fetch(
      new Request("https://api-test.statbotics.invalid/v3/", { headers: await copyHeaders(ROOT) }),
      env as Env,
      ctx,
    );
    await response.text();
    await waitOnExecutionContext(ctx);
    expect(lines.request).toHaveBeenCalledTimes(1);
    expect(lines.flush).toHaveBeenCalled();
  });
});
