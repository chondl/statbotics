// The API Worker by address (interfaces 16.3): the publish protocol and the sort values read
// at the test address only, the server's `/` everywhere, and the pipeline's paths answered
// by no one at any address (the plan's decisions 24 and 25).
import { env } from "cloudflare:test";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import * as copy from "../../src/copy";
import type { Env } from "../../src/types";
import * as lines from "../w1/fake_lines";
import { API_ORIGIN, BEGIN, call, get, load, reset, row } from "../w1/helpers";

vi.mock("../../src/lines", () => import("../w1/fake_lines"));

const NOT_FOUND = '{"detail":"Not Found"}';
const LEGACY = "https://api-statbotics.iterativerefinement.com";
// A forwarded request as the legacy proxy sends it to the primary API address.
const FORWARDED = {
  "x-statbotics-copy-token": env.COPY_TOKEN as string,
  "x-statbotics-client-ip": "192.0.2.10",
  "x-statbotics-client-ua": "a client/1",
  "x-statbotics-address": "api-statbotics.iterativerefinement.com",
};

// A row store binding any use of which fails the test: what must reach no row store.
function untouchable(): Env["ROW_STORE"] {
  return {
    idFromName: () => {
      throw new Error("the row store was reached");
    },
    get: () => {
      throw new Error("the row store was reached");
    },
  } as unknown as Env["ROW_STORE"];
}

let fetched: string[] = [];
let refetched: string[] = [];
const realServer = copy.server.fetch;

beforeEach(async () => {
  await reset("main");
  lines.clearLines();
  copy._resetForTests();
  fetched = [];
  refetched = [];
  vi.spyOn(globalThis, "fetch").mockImplementation(async (input: RequestInfo | URL) => {
    fetched.push(String(input instanceof Request ? input.url : input));
    throw new Error("the server was reached");
  });
  copy.server.fetch = async (url: string) => {
    refetched.push(url);
    throw new Error("the server was asked again");
  };
});

afterEach(() => {
  vi.restoreAllMocks();
  copy.server.fetch = realServer;
});

describe("the API Worker by address", () => {
  it("at an API address `/_row-store/…` and `/_compare/sort-values` are the server's 404 and reach no row store", async () => {
    const asked = ["/_row-store/main/publish", "/_row-store/main/meta", "/_compare/sort-values?path=/v3/teams&metric=norm_epa&key=254"];
    for (const origin of [API_ORIGIN, LEGACY]) {
      for (const path of asked) {
        for (const method of ["GET", "POST"]) {
          const body = method === "POST" ? BEGIN : undefined;
          const r = await call(method, path, { origin, body, env: { ROW_STORE: untouchable() } });
          expect([origin, method, path, r.status, await r.text()]).toEqual([origin, method, path, 404, NOT_FOUND]);
        }
      }
    }
    // A forwarded request is at an API address whatever host it reached.
    for (const path of asked) {
      const r = await call("POST", path, { body: BEGIN, headers: FORWARDED, env: { ROW_STORE: untouchable() } });
      expect([path, r.status, await r.text()]).toEqual([path, 404, NOT_FOUND]);
    }
    expect(lines.error).not.toHaveBeenCalled();
    expect(lines.request.mock.calls.every(([facts]) => facts.family !== "row_store" && facts.family !== "compare")).toBe(true);
  });

  it("at the test address they answer as in phase 2", async () => {
    const publish = await load({ teams: [row("teams", "254", "254", { team: 254, norm_epa: 2100 }, '{"k":"254"}')] });
    const meta = await call("GET", "/_row-store/main/meta");
    expect(meta.status).toBe(200);
    expect(JSON.parse(await meta.text())).toMatchObject({ in_force: publish });
    const values = await get("/_compare/sort-values?path=/v3/teams&metric=norm_epa&key=254");
    expect([values.status, JSON.parse(values.body)]).toEqual([200, { values: { "254": 2100 } }]);
    expect(lines.request.mock.calls.map(([facts]) => facts.family)).toEqual(expect.arrayContaining(["row_store", "compare"]));
  });

  it("the `x-row-store-*` headers are on answers at the test address only", async () => {
    await load({
      teams: [
        row("teams", "254", "254", { team: 254 }, '{"k":"254"}'),
        row("teams", "1678", "1678", { team: 1678 }, '{"k":"1678"}'),
        row("teams", "4414", "4414", { team: 4414 }, '{"k":"4414"}'),
      ],
    });
    const names = ["x-row-store-rows-read", "x-row-store-age-ms", "x-row-store-idle-ms"];
    const atTest = await get("/v3/team/254");
    const atPrimary = await get("/v3/team/1678", { origin: API_ORIGIN });
    const forwarded = await get("/v3/team/4414", { headers: FORWARDED });
    for (const name of names) {
      expect([name, atTest.response.headers.get(name) !== null]).toEqual([name, true]);
      expect([name, atPrimary.response.headers.get(name)]).toEqual([name, null]);
      expect([name, forwarded.response.headers.get(name)]).toEqual([name, null]);
    }
    expect([atPrimary.status, atPrimary.body]).toEqual([200, '{"k":"1678"}']);
    expect([forwarded.status, forwarded.body]).toEqual([200, '{"k":"4414"}']);
  });

  it('`/` answers the server\'s `{"Hello":"World"}`', async () => {
    for (const origin of [API_ORIGIN, LEGACY, undefined]) {
      const r = await get("/", { origin, env: { ROW_STORE: untouchable() } });
      expect([origin, r.status, r.body, r.response.headers.get("content-type")]).toEqual([
        origin,
        200,
        '{"Hello":"World"}',
        "application/json",
      ]);
    }
    const refused = await call("POST", "/", { auth: "none" });
    expect([refused.status, await refused.text(), refused.headers.get("allow")]).toEqual([405, '{"detail":"Method Not Allowed"}', "GET"]);
  });

  it("`/v3/data/*` other than `/v3/data/failures`, and `/v3/site/update_curr_year`, are the server's 404 at every address and reach neither the server nor the row store", async () => {
    const paths = [
      "/v3/data/",
      "/v3/data",
      "/v3/data/update_curr_year",
      "/v3/data/reset_all_years?refresh_tba=true",
      "/v3/data/reset_curr_year",
      "/v3/data/update_curr_year_debug",
      "/v3/data/revalidate_tba",
      "/v3/data/refresh_teams",
      "/v3/data/update_icons?full=true",
      "/v3/data/gc_blobs?dry_run=false",
      "/v3/data/update_trailing_year",
      "/v3/data/close_trailing_year",
      "/v3/data/failures/x",
      "/v3/site/update_curr_year?force=true",
      "/v3/site/update_curr_year/",
      // A run of leading slashes is one, as the server routes it (r1/public_answers.json).
      "//v3/data/update_curr_year",
      "///v3/site/update_curr_year",
    ];
    // A copy as the primary proxy sends it, the server's answer named as another's, so a
    // comparison would ask the server again.
    const copied = {
      "x-statbotics-copy-token": env.COPY_TOKEN as string,
      "x-statbotics-client-ip": "192.0.2.11",
      "x-statbotics-client-ua": "a client/1",
      "x-statbotics-address": "api-statbotics.popcornpenguins.com",
      "x-statbotics-server-status": "200",
      "x-statbotics-server-sha256": "0".repeat(64),
      "x-statbotics-server-ms": "5",
    };
    for (const path of paths) {
      for (const [label, options] of [
        ["test", {}],
        ["primary", { origin: API_ORIGIN }],
        ["legacy", { origin: LEGACY }],
        ["forwarded", { headers: FORWARDED }],
        ["copy", { headers: copied }],
      ] as const) {
        const r = await get(path, { ...options, env: { ROW_STORE: untouchable() } });
        expect([label, path, r.status, r.body]).toEqual([label, path, 404, NOT_FOUND]);
      }
    }
    expect(fetched).toEqual([]);
    expect(refetched).toEqual([]);
    expect(lines.error).not.toHaveBeenCalled();
    expect(lines.observeFailed.mock.calls.filter(([, facts]) => facts.what === "copy")).toEqual([]);
  });
});
