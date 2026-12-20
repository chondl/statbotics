// The passed-through paths (interfaces 16.5): `/info` and the failure check answered with the
// server's own answer, read from its own address. The server is the runtime's `fetch`,
// stood in for here, so nothing leaves the machine; its time-out is set to a fraction of a
// second.
import { env } from "cloudflare:test";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { SERVER_PATH_TIMEOUT_MS, SERVER_PATHS, timing } from "../../src/server_paths";
import * as lines from "../w1/fake_lines";
import { API_ORIGIN, call, get, reset } from "../w1/helpers";

vi.mock("../../src/lines", () => import("../w1/fake_lines"));

type Asked = { url: string; method: string; headers: Record<string, string> };
let asked: Asked[] = [];
// What the stand-in server answers next: a Response, or a function making the answer.
let answer: (signal: AbortSignal | null | undefined) => Promise<Response> = async () => new Response("{}");

function serverAnswers(make: (signal: AbortSignal | null | undefined) => Promise<Response>): void {
  answer = make;
}

beforeEach(async () => {
  await reset("main");
  lines.clearLines();
  asked = [];
  timing.timeoutMs = 50;
  vi.spyOn(globalThis, "fetch").mockImplementation(async (input: RequestInfo | URL, init?: RequestInit) => {
    const request = new Request(input, init);
    asked.push({ url: request.url, method: request.method, headers: Object.fromEntries(request.headers) });
    return answer(init?.signal);
  });
});

afterEach(() => {
  vi.restoreAllMocks();
  timing.timeoutMs = SERVER_PATH_TIMEOUT_MS;
});

const INFO = '{"RELEASE_COMMIT":"abc","FAILURES":{}}';

describe("the passed-through paths", () => {
  it("are `/info` and `/v3/data/failures`, given 30 s", () => {
    expect([...SERVER_PATHS].sort()).toEqual(["/info", "/v3/data/failures"]);
    expect(SERVER_PATH_TIMEOUT_MS).toBe(30_000);
  });

  it("`/info` and `/v3/data/failures?since=…` answer the server's status, content type and bytes, a 503 included", async () => {
    serverAnswers(async () => new Response(INFO, { headers: { "content-type": "application/json", "x-cloud-trace-context": "t" } }));
    for (const origin of [API_ORIGIN, undefined]) {
      const r = await get("/info", { origin });
      expect([r.status, r.body, r.response.headers.get("content-type")]).toEqual([200, INFO, "application/json"]);
      expect(r.response.headers.get("x-cloud-trace-context")).toBeNull();
    }
    const failing = '{"status":"failing","sources":{"tick":"late"}}';
    serverAnswers(async () => new Response(failing, { status: 503, headers: { "content-type": "application/json; charset=utf-8" } }));
    const r = await get("/v3/data/failures?since=2026-12-17T00:00:00Z", { origin: API_ORIGIN });
    expect([r.status, r.body, r.response.headers.get("content-type")]).toEqual([503, failing, "application/json; charset=utf-8"]);
    expect(asked.map((a) => a.url)).toEqual([
      `${env.SERVER_ORIGIN}/info`,
      `${env.SERVER_ORIGIN}/info`,
      `${env.SERVER_ORIGIN}/v3/data/failures?since=2026-12-17T00:00:00Z`,
    ]);
    expect(lines.request.mock.calls.map(([facts]) => [facts.family, facts.status, facts.cached])).toEqual([
      ["server_path", 200, false],
      ["server_path", 200, false],
      ["server_path", 503, false],
    ]);
  });

  it("the query is passed whole and no client header but `user-agent` is sent", async () => {
    serverAnswers(async () => new Response("{}", { headers: { "content-type": "application/json" } }));
    await get("/v3/data/failures?since=2026-12-17T00%3A00%3A00Z&since=x&b=%2F", {
      origin: API_ORIGIN,
      headers: { "user-agent": "uptime/1", cookie: "a=1", authorization: "Bearer x", origin: "https://example.org", "x-forwarded-for": "192.0.2.1" },
    });
    expect(asked).toEqual([
      {
        url: `${env.SERVER_ORIGIN}/v3/data/failures?since=2026-12-17T00%3A00%3A00Z&since=x&b=%2F`,
        method: "GET",
        headers: { accept: "application/json", "user-agent": "uptime/1" },
      },
    ]);
  });

  it("a run of leading slashes is one: `//info` asks the server for `/info` (r1/public_answers.json)", async () => {
    serverAnswers(async () => new Response(INFO, { headers: { "content-type": "application/json" } }));
    const r = await get("//info?x=1", { origin: API_ORIGIN });
    expect([r.status, r.body]).toEqual([200, INFO]);
    expect(asked.map((a) => a.url)).toEqual([`${env.SERVER_ORIGIN}/info?x=1`]);
    expect(lines.request.mock.calls.map(([facts]) => facts.family)).toEqual(["server_path"]);
  });

  it("another method is the server's 405 and the server is not asked", async () => {
    const posted = await call("POST", "/info", { auth: "none", origin: API_ORIGIN });
    expect([posted.status, await posted.text(), posted.headers.get("allow")]).toEqual([405, '{"detail":"Method Not Allowed"}', "GET"]);
    const head = await call("HEAD", "/v3/data/failures", { auth: "none" });
    expect([head.status, head.headers.get("content-length")]).toEqual([405, "31"]);
    expect(asked).toEqual([]);
  });

  it("a passed-through path is never cached", async () => {
    for (const body of ['{"n":1}', '{"n":2}', '{"n":3}']) {
      serverAnswers(async () => new Response(body, { headers: { "content-type": "application/json" } }));
      const r = await get("/info", { origin: API_ORIGIN });
      expect(r.body).toBe(body);
    }
    expect(asked).toHaveLength(3);
  });

  it("a server that does not answer within `SERVER_PATH_TIMEOUT_MS`, or answers no HTTP, is a 500 with the server's body and one `lines.error`", async () => {
    serverAnswers(
      (signal) =>
        new Promise<Response>((_resolve, reject) => {
          signal?.addEventListener("abort", () => reject(signal.reason));
        }),
    );
    const late = await get("/info", { origin: API_ORIGIN });
    expect([late.status, late.body]).toEqual([500, '{"detail":"Internal Server Error"}']);
    expect(lines.error).toHaveBeenCalledTimes(1);
    expect(lines.error.mock.calls[0][1]).toEqual({ path: "/info", family: "server_path" });
    expect(String(lines.error.mock.calls[0][0])).toContain("did not answer /info within 50 ms");

    lines.clearLines();
    serverAnswers(async () => {
      throw new TypeError("Network connection lost.");
    });
    const broken = await get("/v3/data/failures?since=x", { origin: API_ORIGIN });
    expect([broken.status, broken.body]).toEqual([500, '{"detail":"Internal Server Error"}']);
    expect(lines.error).toHaveBeenCalledTimes(1);
    expect(lines.error.mock.calls[0][1]).toEqual({ path: "/v3/data/failures?since=x", family: "server_path" });
  });
});
