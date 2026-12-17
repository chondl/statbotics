// The documentation pages through the API Worker's fetch at an API address (settled at the
// phase 3 join): O1's copies answered after R1's preflight check, with the server's slash
// redirects to them, its CORS headers and the release's header.
import { env } from "cloudflare:test";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { COPIES } from "../../src/docs/copies";
import * as lines from "../w1/fake_lines";
import { API_ORIGIN, call, reset } from "../w1/helpers";

vi.mock("../../src/lines", () => import("../w1/fake_lines"));

const PATHS = ["/openapi.json", "/docs", "/redoc", "/docs/oauth2-redirect"];
const API_HOST = new URL(API_ORIGIN).host;

beforeEach(async () => {
  await reset("main");
  lines.clearLines();
});

describe("the documentation pages at an API address", () => {
  it("each page answers its copy with the release's header, and the CORS headers when asked with an `Origin`", async () => {
    for (const path of PATHS) {
      const r = await call("GET", path, { auth: "none", origin: API_ORIGIN, headers: { origin: "https://example.com" } });
      expect([path, r.status, r.headers.get("content-type"), await r.text()]).toEqual([
        path,
        200,
        COPIES.pages[path].contentType,
        COPIES.pages[path].body,
      ]);
      expect([path, r.headers.get("x-statbotics-release"), r.headers.get("access-control-allow-origin")]).toEqual([
        path,
        env.RELEASE_COMMIT,
        "*",
      ]);
    }
  });

  it("a preflight is the CORS middleware's, not the page's", async () => {
    const r = await call("OPTIONS", "/docs", {
      auth: "none",
      origin: API_ORIGIN,
      headers: { origin: "https://example.com", "access-control-request-method": "GET" },
    });
    expect([r.status, await r.text(), r.headers.get("access-control-allow-origin")]).toEqual([200, "OK", "https://example.com"]);
  });

  it("each page with one slash too many is the server's 307 to it, naming `https` and the address asked", async () => {
    for (const path of PATHS) {
      const r = await call("GET", `${path}/`, { auth: "none", origin: API_ORIGIN });
      expect([path, r.status, r.headers.get("location")]).toEqual([path, 307, `https://${API_HOST}${path}`]);
    }
  });
});
