// An answer carries the headers the server's app gives the same request (interfaces 16.3),
// held against backend/tests/data/cors_vectors.json, which the server's own app made
// (backend/scripts/make_cors_vectors.py): its CORS headers, its redirect, its 405, its 404
// and its 500. The Worker adds only `x-statbotics-release` (and at the test address the
// row store's timing). A body's length is the runtime's to send, except where the server's
// answer has none to measure (a redirect, a `HEAD`), which the Worker names itself.
import { env } from "cloudflare:test";
import { beforeEach, describe, expect, it, vi } from "vitest";
import vectorsJson from "../../../backend/tests/data/cors_vectors.json";
import type { Env } from "../../src/types";
import * as lines from "../w1/fake_lines";
import { API_ORIGIN, call, get, load, reset, row } from "../w1/helpers";

vi.mock("../../src/lines", () => import("../w1/fake_lines"));

type Vector = {
  method: string;
  path: string;
  headers: Record<string, string>;
  server_error?: boolean;
  status: number;
  response_headers: [string, string][];
  body: string;
};
const VECTORS = vectorsJson as unknown as Vector[];
const ADDED = new Set(["x-statbotics-release"]);
const API_HOST = new URL(API_ORIGIN).host;

// A row store binding whose every call fails: the server's 500.
function unreachable(): Env["ROW_STORE"] {
  const fail = () => Promise.reject(new Error("the row store could not be reached"));
  return { idFromName: (name: string) => name, get: () => ({ read: fail, inForce: fail, meta: fail }) } as unknown as Env["ROW_STORE"];
}

// The headers to compare: every one but those the runtime measures (content-length, where
// the answer has a body the runtime sends) and those the Worker adds on purpose. A
// redirect's content type and length are not the app's as a client receives them: Google's
// front end gives it `content-type: text/html` and no length, which only a recorded answer
// shows (r1/public_answers.test.ts holds them).
function compared(headers: Iterable<[string, string]>, status: number, method: string): Record<string, string> {
  const measured = !(status === 307 || method === "HEAD");
  const out: Record<string, string> = {};
  for (const [name, value] of headers) {
    if (ADDED.has(name) || (measured && name === "content-length")) continue;
    if (status === 307 && (name === "content-length" || name === "content-type")) continue;
    out[name] = value;
  }
  return out;
}

beforeEach(async () => {
  await reset("main");
  lines.clearLines();
});

describe("the server's headers", () => {
  it("with no `Origin` an answer has no `access-control-*` header, with one it has the headers the vector of that origin and method has, a preflight included", async () => {
    expect(VECTORS.length).toBeGreaterThanOrEqual(19);
    for (const v of VECTORS) {
      const label = `${v.method} ${v.path} ${JSON.stringify(v.headers)}`;
      const r = await call(v.method, v.path, {
        auth: "none",
        origin: API_ORIGIN,
        headers: v.headers,
        env: v.server_error ? { ROW_STORE: unreachable() } : {},
      });
      const want = compared(v.response_headers, v.status, v.method);
      if (want.location !== undefined) want.location = want.location.replace("http://testserver", `https://${API_HOST}`);
      expect([label, r.status, await r.text()]).toEqual([label, v.status, v.method === "HEAD" ? "" : v.body]);
      expect([label, compared(r.headers, r.status, v.method)]).toEqual([label, want]);
    }
  });

  it("an answer from the cache carries no `age`, `last-modified` or `accept-ranges`", async () => {
    await load({ teams: [row("teams", "254", "254", { team: 254 }, '{"k":"254"}')] });
    const first = await get("/v3/team/254", { origin: API_ORIGIN });
    const second = await get("/v3/team/254", { origin: API_ORIGIN });
    const asked = lines.request.mock.calls.filter(([facts]) => facts.path === "/v3/team/254");
    expect(asked.map(([facts]) => facts.cached)).toEqual([false, true]);
    expect([second.status, second.body]).toEqual([200, first.body]);
    // `cf-cache-status` is Cloudflare's to set, on the allowed list of the synthetic test.
    expect(second.response.headers.get("cf-cache-status")).toBe("HIT");
    const headers = compared(second.response.headers, 200, "GET");
    delete headers["cf-cache-status"];
    expect(headers).toEqual({ "content-type": "application/json" });
  });

  it("a `Range` header is ignored: 200 and the whole body", async () => {
    await load({ teams: [row("teams", "254", "254", { team: 254 }, '{"k":"254"}')] });
    for (let i = 0; i < 2; i++) {
      const r = await get("/v3/team/254", { origin: API_ORIGIN, headers: { range: "bytes=0-3" } });
      expect([r.status, r.body, r.response.headers.get("content-range")]).toEqual([200, '{"k":"254"}', null]);
    }
  });

  it("`If-None-Match` and `If-Modified-Since` are answered 200 with the whole body", async () => {
    await load({ teams: [row("teams", "254", "254", { team: 254 }, '{"k":"254"}')] });
    await get("/v3/team/254", { origin: API_ORIGIN });
    for (const headers of <Record<string, string>[]>[{ "if-none-match": "*" }, { "if-modified-since": "Wed, 01 Jan 2020 00:00:00 GMT" }]) {
      const r = await get("/v3/team/254", { origin: API_ORIGIN, headers });
      expect([JSON.stringify(headers), r.status, r.body]).toEqual([JSON.stringify(headers), 200, '{"k":"254"}']);
    }
  });

  it("a slash redirect (307) carries the `content-type` and no `content-length`, as a client receives the server's, and a `location` naming `https` and the address asked", async () => {
    // The server's redirect as a client receives it: `content-type: text/html`, no length,
    // an empty body (chunked on HTTP/1.1) (public_answers.json; the app in-process gives
    // no content type and a length of 0, which Google's front end changes).
    for (const [origin, host] of [
      [API_ORIGIN, API_HOST],
      ["https://api-statbotics.iterativerefinement.com", "api-statbotics.iterativerefinement.com"],
      [`https://${env.TEST_ADDRESS}`, env.TEST_ADDRESS],
    ]) {
      for (const method of ["GET", "HEAD"]) {
        const r = await call(method, "/v3/years/?limit=1&x=%2F", { auth: "none", origin });
        expect([method, r.status, r.headers.get("location"), r.headers.get("content-type"), r.headers.get("content-length")]).toEqual([
          method,
          307,
          `https://${host}/v3/years?limit=1&x=%2F`,
          "text/html",
          null,
        ]);
      }
    }
    // A forwarded request names the API address it carries, not the host it reached.
    const forwarded = await call("GET", "/info/", {
      auth: "none",
      headers: {
        "x-statbotics-copy-token": env.COPY_TOKEN as string,
        "x-statbotics-client-ip": "192.0.2.20",
        "x-statbotics-client-ua": "a client/1",
        "x-statbotics-address": "api-statbotics.iterativerefinement.com",
      },
    });
    expect([forwarded.status, forwarded.headers.get("location")]).toEqual([307, "https://api-statbotics.iterativerefinement.com/info"]);
    // A header naming an address, without the copy token, is not believed.
    const untrusted = await call("GET", "/v3/", { auth: "none", origin: API_ORIGIN, headers: { "x-statbotics-address": "example.org" } });
    expect(untrusted.status).toBe(200);
    const slash = await call("GET", "/v3", { auth: "none", origin: API_ORIGIN, headers: { "x-statbotics-address": "example.org" } });
    expect(slash.headers.get("location")).toBe(`https://${API_HOST}/v3/`);
  });

  it("a `HEAD` answered 405 carries the server's `content-length`", async () => {
    for (const path of ["/", "/v3/", "/v3/teams", "/v3/team/254", "/info"]) {
      const r = await call("HEAD", path, { auth: "none", origin: API_ORIGIN });
      expect([path, r.status, r.headers.get("content-length"), r.headers.get("content-type"), r.headers.get("allow")]).toEqual([
        path,
        405,
        "31",
        "application/json",
        "GET",
      ]);
    }
  });

  // Settled at the phase 3 join: the synthetic test's fixture run found a `HEAD` of an
  // unknown path without the server's length.
  it("a `HEAD` answered 404 carries the server's `content-length` and no body", async () => {
    for (const path of ["/v3/nowhere", "/v3/data/update_curr_year", "/_row-store/main/meta"]) {
      const r = await call("HEAD", path, { auth: "none", origin: API_ORIGIN });
      expect([path, r.status, r.headers.get("content-length"), r.headers.get("content-type"), await r.text()]).toEqual([
        path,
        404,
        "22",
        "application/json",
        "",
      ]);
    }
  });
});
