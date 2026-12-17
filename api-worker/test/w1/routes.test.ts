// The public routes over a handful of hand-made rows loaded through the protocol
// (interfaces 7.1): each answers from the row store `main` with the rows' stored
// answers, and the server's bodies for what is absent or asked wrongly.
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { Env } from "../../src/types";
import * as lines from "./fake_lines";
import { FIXTURE, keysOf } from "./fixture";
import { get, load, reset, row } from "./helpers";

vi.mock("../../src/lines", () => import("./fake_lines"));

const RELEASE = "0".repeat(40);

describe("the public routes", () => {
  beforeEach(async () => {
    await reset("main");
    await reset("replay");
    lines.clearLines();
    await load(FIXTURE, "main");
    // The replay row store holds other rows: no public route reads it.
    await load({ year: [row("year", "2026", "2026\t2026", { year: 2026, cols: "{}" }, '{"k":"replay"}')] }, "replay");
  });

  it("each of the 12 routes and the seven roots answers from `main`", async () => {
    const cases: [string, string[]][] = [
      ["/v3/year/2026", ["2026"]],
      ["/v3/years", ["2019", "2025", "2026"]],
      ["/v3/team/254", ["254"]],
      ["/v3/teams", ["1678", "2056", "254", "4414"]],
      ["/v3/team_year/254/2026", ["254_2026"]],
      ["/v3/team_years?year=2026", ["1678_2026", "2056_2026", "254_2026", "4414_2026"]],
      ["/v3/event/2026casj", ["2026casj"]],
      ["/v3/events?year=2026", ["2026caoc", "2026casj", "2026cmptx", "2026onto"]],
      ["/v3/team_event/254/2026casj", ["254_2026casj"]],
      ["/v3/team_events?team=254", ["254_2025casj", "254_2026casj", "254_2026cmptx"]],
      ["/v3/match/2026casj_qm1", ["2026casj_qm1"]],
      ["/v3/matches?team=1678", ["2026casj_f1m1", "2026casj_qm1"]],
    ];
    for (const [path, keys] of cases) {
      const r = await get(path);
      expect([path, r.status, keysOf(r.body)]).toEqual([path, 200, keys]);
      expect(r.response.headers.get("content-type")).toBe("application/json");
    }
    // A list is the stored answers joined, byte for byte.
    expect((await get("/v3/years")).body).toBe('[{"k":"2019"},{"k":"2025"},{"k":"2026"}]');
    expect((await get("/v3/year/2026")).body).toBe('{"k":"2026"}');
    // The server's roots: /v3/ answers its Year router's root; the entities' own roots
    // are no route of the server's.
    expect(await get("/v3/")).toMatchObject({ status: 200, body: '{"name":"Year V3 Router"}' });
    for (const root of ["year", "team", "team_year", "event", "team_event", "match"]) {
      expect(await get(`/v3/${root}/`)).toMatchObject({ status: 404, body: '{"detail":"Not Found"}' });
    }
  });

  it("an absent row is the server's 404 body", async () => {
    const cases: [string, string][] = [
      ["/v3/year/2024", "Year 2024 not found"],
      ["/v3/team/9999", "Team 9999 not found"],
      ["/v3/team_year/254/2024", "Team year 254 2024 not found"],
      ["/v3/event/2026xxxx", "Event 2026xxxx not found"],
      ["/v3/team_event/1678/2025casj", "Team event 1678 2025casj not found"],
      ["/v3/match/2026casj_qm99", "Match 2026casj_qm99 not found"],
      ["/v3/team/09999", "Team 9999 not found"],
      ["/v3/team/1.0", "Team 1 not found"],
    ];
    for (const [path, detail] of cases) {
      const r = await get(path);
      expect([path, r.status, JSON.parse(r.body)]).toEqual([path, 404, { detail }]);
    }
  });

  it("an unknown metric is the server's 400 body naming the table", async () => {
    const cases: [string, string][] = [
      ["/v3/teams?metric=epa", "metric epa is not a column of teams"],
      ["/v3/years?metric=nope", "metric nope is not a column of years"],
      ["/v3/matches?metric=nb_high_score", "metric nb_high_score is not a column of matches"],
      ["/v3/team_years?metric=", "metric  is not a column of team_years"],
    ];
    for (const [path, detail] of cases) {
      const r = await get(path);
      expect([path, r.status, r.body]).toEqual([path, 400, JSON.stringify({ detail })]);
    }
  });

  it("`/v3/data/*` but the failure check, `/v3/site/update_curr_year` and unknown paths are 404", async () => {
    for (const path of ["/v3/data/update_curr_year", "/v3/site/update_curr_year", "/v3/data/", "/v3/nothing", "/v3//teams"]) {
      const r = await get(path);
      expect([path, r.status, r.body]).toEqual([path, 404, '{"detail":"Not Found"}']);
    }
  });

  it("every answer carries `x-statbotics-release`; with an `Origin`, the server's CORS headers but on a 500", async () => {
    const origin = { origin: "https://example.org" };
    for (const path of ["/v3/teams", "/v3/team/1", "/v3/teams?limit=0", "/v3/teams?metric=x", "/v3/nothing", "/v3/teams/", "/v3/"]) {
      const r = await get(path, { headers: origin });
      expect([path, r.response.headers.get("access-control-allow-origin")]).toEqual([path, "*"]);
      expect([path, r.response.headers.get("x-statbotics-release")]).toEqual([path, RELEASE]);
    }
    const failing = await get("/v3/teams?country=Nowhere", { env: { ROW_STORE: unreachable() } as Partial<Env>, headers: origin });
    expect(failing.status).toBe(500);
    expect(failing.response.headers.get("access-control-allow-origin")).toBeNull();
    expect(failing.response.headers.get("x-statbotics-release")).toBe(RELEASE);
  });

  it("a request the row store fails is a 500 and one call of `lines.error`", async () => {
    // The row store raises: a read before any publish was committed has no curr_year.
    await reset("main");
    const r = await get("/v3/teams?country=USA");
    expect([r.status, r.body]).toEqual([500, '{"detail":"Internal Server Error"}']);
    expect(lines.error).toHaveBeenCalledTimes(1);
    expect(lines.error.mock.calls[0][1]).toEqual({ path: "/v3/teams?country=USA", family: "teams" });
    expect(String(lines.error.mock.calls[0][0])).toContain("no curr_year");
    // The row store cannot be reached.
    lines.clearLines();
    const unreached = await get("/v3/team_year/254/2026", { env: { ROW_STORE: unreachable() } as Partial<Env> });
    expect([unreached.status, unreached.body]).toEqual([500, '{"detail":"Internal Server Error"}']);
    expect(lines.error).toHaveBeenCalledTimes(1);
    expect(lines.error.mock.calls[0][1]).toEqual({ path: "/v3/team_year/254/2026", family: "team_year" });
    expect(lines.request).toHaveBeenCalledTimes(1);
    expect(lines.request.mock.calls[0][0]).toMatchObject({ status: 500, family: "team_year" });
  });
});

// A row store binding whose every call fails, as one that cannot be reached.
function unreachable(): Env["ROW_STORE"] {
  const fail = () => Promise.reject(new Error("the row store could not be reached"));
  return {
    idFromName: (name: string) => name,
    get: () => ({ read: fail, inForce: fail, meta: fail }),
  } as unknown as Env["ROW_STORE"];
}
