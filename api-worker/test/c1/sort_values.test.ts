// The sort values the live comparison reads (src/compare, `sortValueOf`): a list route's
// metric, by row key, as the row store sorts by it. The server's answers do not carry every
// sort value (a year's `foul_mean` before 2016, a match's `red_foul`, nested fields under
// other names), and its order of tied rows is its own (the live differences document), so
// the comparison asks the API Worker for the values of the rows both answers hold.
import { beforeAll, describe, expect, it, vi } from "vitest";
import { FIXTURE } from "../w1/fixture";
import { call, get, load, reset } from "../w1/helpers";

vi.mock("../../src/lines", () => import("../w1/fake_lines"));

const values = async (query: string) => {
  const r = await get(`/_compare/sort-values?${query}`);
  return { status: r.status, body: JSON.parse(r.body) as unknown, type: r.response.headers.get("content-type") };
};

describe("the sort values of a list route's rows", () => {
  beforeAll(async () => {
    await reset("main");
    await load(FIXTURE);
  });

  it("names each key's value of the metric; a key the table does not hold is left out", async () => {
    expect(await values("path=/v3/team_years&metric=epa&key=254_2026&key=2056_2026&key=9999_2026")).toEqual({
      status: 200,
      body: { values: { "254_2026": 70, "2056_2026": null } },
      type: "application/json",
    });
    expect((await values("path=/v3/matches&metric=blue_1&key=2026casj_qm1&key=2026casj_f1m1")).body).toEqual({
      values: { "2026casj_qm1": 1678, "2026casj_f1m1": 10 },
    });
  });

  it("reads `year`'s metrics from `cols`, and `year` from its own column", async () => {
    expect((await values("path=/v3/years&metric=score_mean&key=2019&key=2026")).body).toEqual({
      values: { "2019": 70, "2026": 101.5 },
    });
    expect((await values("path=/v3/years&metric=epa_99p&key=2026")).body).toEqual({ values: { "2026": null } });
    expect((await values("path=/v3/years&metric=year&key=2025")).body).toEqual({ values: { "2025": 2025 } });
  });

  it("refuses what is not a list route's metric", async () => {
    expect(await values("path=/v3/team_years&metric=nope&key=254_2026")).toEqual({
      status: 400,
      body: { detail: "metric nope is not a column of team_years" },
      type: "application/json",
    });
    expect((await values("path=/v3/team_year&metric=epa&key=254_2026")).status).toBe(404);
    expect((await values("path=/v3/team_years&key=254_2026")).status).toBe(400);
    expect((await values("path=/v3/team_years&metric=epa")).status).toBe(400);
    const many = Array.from({ length: 101 }, (_, i) => `key=${i}`).join("&");
    expect(await values(`path=/v3/teams&metric=norm_epa&${many}`)).toMatchObject({
      status: 400,
      body: { detail: "at most 100 keys" },
    });
  });

  it("is read only", async () => {
    const r = await call("POST", "/_compare/sort-values?path=/v3/teams&metric=norm_epa&key=254", { auth: "none" });
    expect(r.status).toBe(405);
  });
});
