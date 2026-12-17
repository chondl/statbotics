// Forwarded requests and copies at the API Worker (interfaces 16.4 and 16.5): the legacy
// proxy forwards a client's request with the copy token and the client's address and user
// agent; the API Worker answers it as the client's own, counts it under that client, and
// compares nothing. A copy (with the server's answer named) is compared as in phase 2, but
// for a passed-through path; the synthetic test's copies write no difference line.
import { env, runInDurableObject } from "cloudflare:test";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import * as copy from "../../src/copy";
import { clientId } from "../../src/limits";
import * as lines from "../w1/fake_lines";
import { API_ORIGIN, get, load, reset, row } from "../w1/helpers";

vi.mock("../../src/lines", () => import("../w1/fake_lines"));

const ROOT = '{"name":"Year V3 Router"}';
const TOKEN = env.COPY_TOKEN as string;
const PROXY = { "cf-connecting-ip": "198.51.100.1", "user-agent": "legacy-proxy" };

function forwarded(ip: string, ua: string, over: Record<string, string> = {}): Record<string, string> {
  return {
    ...PROXY,
    "x-statbotics-copy-token": TOKEN,
    "x-statbotics-client-ip": ip,
    "x-statbotics-client-ua": ua,
    "x-statbotics-address": "api-statbotics.iterativerefinement.com",
    ...over,
  };
}

async function sha256Hex(text: string): Promise<string> {
  const digest = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(text));
  return [...new Uint8Array(digest)].map((b) => b.toString(16).padStart(2, "0")).join("");
}

async function copied(serverBody: string, ua = "a client/1"): Promise<Record<string, string>> {
  return {
    "cf-connecting-ip": "198.51.100.2",
    "x-statbotics-copy-token": TOKEN,
    "x-statbotics-client-ip": "203.0.113.30",
    "x-statbotics-client-ua": ua,
    "x-statbotics-address": "api-statbotics.popcornpenguins.com",
    "x-statbotics-server-status": "200",
    "x-statbotics-server-sha256": await sha256Hex(serverBody),
    "x-statbotics-server-ms": "12",
  };
}

// The figures of a client's queue object, or undefined when the client made no request.
async function queueOf(ip: string, ua: string): Promise<Record<string, unknown> | undefined> {
  const id = await clientId(ip, ua, env.ROW_STORE_TOKEN);
  const stub = env.CLIENT_QUEUE.get(env.CLIENT_QUEUE.idFromName(id));
  return runInDurableObject(stub, async (_instance, state) => state.storage.get<Record<string, unknown>>("interval"));
}

let refetched: string[] = [];
let passed: string[] = [];
const realServer = copy.server.fetch;

beforeEach(async () => {
  await reset("main");
  lines.clearLines();
  copy._resetForTests();
  refetched = [];
  passed = [];
  copy.server.fetch = async (url: string) => {
    refetched.push(url);
    return new Response(ROOT, { status: 200, headers: { "content-type": "application/json" } });
  };
  vi.spyOn(globalThis, "fetch").mockImplementation(async (input: RequestInfo | URL) => {
    passed.push(String(input instanceof Request ? input.url : input));
    return new Response('{"n":1}', { headers: { "content-type": "application/json" } });
  });
});

afterEach(() => {
  vi.restoreAllMocks();
  copy.server.fetch = realServer;
});

const differences = () => lines.copyLine.mock.calls.filter(([, attrs]) => attrs.event === "copy-difference");

describe("forwarded requests", () => {
  it("a request with a valid copy token and the `x-statbotics-client-*` headers but no `x-statbotics-server-*` header is a forwarded request: answered as the client's own, its client taken from the headers, never compared", async () => {
    for (const origin of [API_ORIGIN, undefined]) {
      const ip = origin === undefined ? "192.0.2.41" : "192.0.2.40";
      const r = await get("/v3/", { origin, headers: forwarded(ip, "their client/3") });
      expect([r.status, r.body]).toEqual([200, ROOT]);
      expect(await queueOf(ip, "their client/3")).toMatchObject({ requests: 1 });
    }
    expect(await queueOf(PROXY["cf-connecting-ip"], PROXY["user-agent"])).toBeUndefined();
    expect(refetched).toEqual([]);
    expect(lines.copyLine).not.toHaveBeenCalled();
    expect(lines.observeFailed).not.toHaveBeenCalled();
    expect(lines.request.mock.calls.map(([facts]) => facts.address)).toEqual(["legacy", "legacy"]);
  });

  it("a forwarded request with an invalid token is 401", async () => {
    const r = await get("/v3/", { origin: API_ORIGIN, headers: forwarded("192.0.2.42", "x/1", { "x-statbotics-copy-token": "forged" }) });
    expect([r.status, r.body]).toEqual([401, '{"detail":"Not authenticated"}']);
    expect(refetched).toEqual([]);
  });

  it("a request with no token is identified by its own address whatever `x-statbotics-client-*` it carries", async () => {
    const headers = forwarded("192.0.2.43", "claimed/1");
    delete headers["x-statbotics-copy-token"];
    headers["cf-connecting-ip"] = "198.51.100.43";
    headers["user-agent"] = "its own/1";
    const r = await get("/v3/", { origin: API_ORIGIN, headers });
    expect([r.status, r.body]).toEqual([200, ROOT]);
    expect(await queueOf("198.51.100.43", "its own/1")).toMatchObject({ requests: 1 });
    expect(await queueOf("192.0.2.43", "claimed/1")).toBeUndefined();
    expect(lines.request.mock.calls.map(([facts]) => facts.address)).toEqual(["primary"]);
  });
});

describe("copies", () => {
  it("a copy (with the `x-statbotics-server-*` headers) is compared as in phase 2", async () => {
    await load({});
    // The server's answer named as another's: the comparison asks the server again.
    const r = await get("/v3/", { headers: await copied("[]") });
    expect([r.status, r.body]).toEqual([200, ROOT]);
    expect(refetched).toEqual([`${env.SERVER_ORIGIN}/v3/`]);
    expect(lines.observeFailed).not.toHaveBeenCalled();
  });

  it("a copy of a passed-through path is answered and not compared", async () => {
    for (const path of ["/info", "/v3/data/failures?since=x"]) {
      const r = await get(path, { headers: await copied("{}") });
      expect([path, r.status, r.body]).toEqual([path, 200, '{"n":1}']);
    }
    expect(passed).toEqual([`${env.SERVER_ORIGIN}/info`, `${env.SERVER_ORIGIN}/v3/data/failures?since=x`]);
    expect(refetched).toEqual([]);
    expect(lines.copyLine).not.toHaveBeenCalled();
    expect(lines.observeFailed).not.toHaveBeenCalled();
  });

  it("a copy whose client user agent is the synthetic test's writes no `copy-difference` line", async () => {
    await load({ teams: [row("teams", "254", "254", { team: 254 }, '{"k":"254"}')] });
    const server = '{"k":"other"}';
    copy.server.fetch = async (url: string) => {
      refetched.push(url);
      return new Response(server, { status: 200, headers: { "content-type": "application/json" } });
    };
    // A client's copy that differs writes its line; the synthetic test's is compared too,
    // and writes none.
    await get("/v3/team/254", { headers: await copied(server) });
    expect(differences()).toHaveLength(1);
    await get("/v3/team/254", { headers: await copied(server, "statbotics-synthetic-test/1") });
    expect(refetched).toHaveLength(2);
    expect(differences()).toHaveLength(1);
    expect(lines.observeFailed).not.toHaveBeenCalled();
  });
});
