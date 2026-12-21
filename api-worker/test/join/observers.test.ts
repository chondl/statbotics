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

// The acting path at the entry (`LIMITS_ACT` 1, production's setting since Mon 2026-12-21).
// The suite's default stays 0 (vitest.config.ts): several suites send bursts from one client,
// which acting would queue on the real clock. So each case here sets 1 itself, with a
// stand-in for the `CLIENT_QUEUE` namespace whose calls the case controls.
describe("the limits, acting", () => {
  type Calls = { enter: number; leave: number };

  function queue(enter: () => Promise<unknown>, leave: () => Promise<void> = async () => undefined): { ns: Env["CLIENT_QUEUE"]; calls: Calls } {
    const calls: Calls = { enter: 0, leave: 0 };
    const ns = {
      idFromName: (name: string) => name,
      get: () => ({
        enter: () => (calls.enter++, enter()),
        leave: () => (calls.leave++, leave()),
      }),
    } as unknown as Env["CLIENT_QUEUE"];
    return { ns, calls };
  }

  async function acting(ns: Env["CLIENT_QUEUE"], headers: Record<string, string> = CLIENT): Promise<Response> {
    const ctx = createExecutionContext();
    const response = await worker.fetch(
      new Request("https://api-test.statbotics.invalid/v3/", { headers }),
      { ...env, LIMITS_ACT: "1", CLIENT_QUEUE: ns } as Env,
      ctx,
    );
    await waitOnExecutionContext(ctx);
    return response;
  }

  it("a fault in the limits is a 500 and one lines.error, never an answer without them", async () => {
    const { ns } = queue(() => Promise.reject(new Error("the queue object could not be reached")));
    const response = await acting(ns);
    expect(response.status).toBe(500);
    expect(lines.error).toHaveBeenCalledTimes(1);
    expect(String(lines.error.mock.calls[0][0])).toContain("the queue object could not be reached");
    expect(lines.observeFailed).not.toHaveBeenCalled();
  });

  it("a client over the limit is answered 429 with CORS and the release, compared with nothing, and leaves no ticket", async () => {
    const { ns, calls } = queue(async () => ({ ticket: null, outcome: "refused-queue" }));
    let asked = 0;
    copy.server.fetch = async () => (asked++, new Response(ROOT, { status: 200 }));
    const response = await acting(ns, { ...(await copyHeaders(ROOT)), origin: "https://example.org" });
    expect([response.status, await response.text()]).toEqual([429, '{"detail":"Too Many Requests"}']);
    expect(response.headers.get("retry-after")).toBeNull();
    expect(response.headers.get("access-control-allow-origin")).toBe("*");
    expect(response.headers.get("x-statbotics-release")).toBe(env.RELEASE_COMMIT);
    expect([asked, lines.copyLine.mock.calls.length, calls.leave]).toEqual([0, 0, 0]);
    expect(lines.request.mock.calls[0][0]).toMatchObject({ status: 429 });
  });

  it("a queued request is answered once its turn comes, and leaves its ticket after the answer", async () => {
    let release!: () => void;
    const turn = new Promise<void>((r) => (release = r));
    const { ns, calls } = queue(async () => (await turn, { ticket: "t1", outcome: "go" }));
    const pending = acting(ns);
    // Turns of the event loop until the request waits in its queue (no timer of production's).
    while (calls.enter === 0) await new Promise((r) => setTimeout(r, 0));
    expect([calls.enter, calls.leave]).toEqual([1, 0]);
    release();
    const response = await pending;
    expect([response.status, await response.text()]).toEqual([200, ROOT]);
    expect(calls.leave).toBe(1);
    expect(typeof (lines.request.mock.calls[0][0] as { queueMs: number }).queueMs).toBe("number");
  });

  it("a leave that fails after the answer is reported as the limits' failure, the answer unchanged", async () => {
    const { ns } = queue(
      async () => ({ ticket: "t1", outcome: "go" }),
      () => Promise.reject(new Error("the leave was lost")),
    );
    const response = await acting(ns);
    expect([response.status, await response.text()]).toEqual([200, ROOT]);
    expect(lines.observeFailed).toHaveBeenCalledTimes(1);
    expect(lines.observeFailed.mock.calls[0][1]).toEqual({ path: "/v3/", what: "limits" });
    expect(String(lines.observeFailed.mock.calls[0][0])).toContain("the leave was lost");
    expect(lines.error).not.toHaveBeenCalled();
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
