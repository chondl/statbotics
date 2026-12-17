// The query shapes (interfaces 7.1): orders, filters and the plan of a page's read.
import { env, runInDurableObject } from "cloudflare:test";
import { beforeAll, describe, expect, it, vi } from "vitest";
import { listSql } from "../../src/queries";
import { ROUTES } from "../../src/routes";
import { rowStore } from "../../src/row_store";
import { SCHEMA } from "../../src/schema";
import { FIXTURE, keysOf } from "./fixture";
import { get, load, reset, row } from "./helpers";

vi.mock("../../src/lines", () => import("./fake_lines"));

const keys = async (path: string) => {
  const r = await get(path);
  expect([path, r.status]).toEqual([path, 200]);
  return keysOf(r.body);
};

describe("the query shapes", () => {
  beforeAll(async () => {
    await reset("main");
    await load({
      ...FIXTURE,
      // A team year of a team the teams table does not hold.
      team_years: [...FIXTURE.team_years, row("team_years", "9999_2026", "2026\t9999_2026", { year: 2026, team: 9999 }, '{"k":"9999_2026"}')],
    });
  });

  it("with no metric the order is `ord`", async () => {
    expect(await keys("/v3/team_years")).toEqual(["254_2025", "1678_2026", "2056_2026", "254_2026", "4414_2026", "9999_2026"]);
    expect(await keys("/v3/matches?limit=3&offset=1")).toEqual(["2026caoc_qm1", "2026casj_f1m1", "2026casj_qm1"]);
    expect(await keys("/v3/events?ascending=true")).toEqual(["2025casj", "2026caoc", "2026casj", "2026cmptx", "2026onto"]);
    expect(await keys("/v3/teams?offset=4")).toEqual([]);
  });

  it("with a metric, rows without it are left out and ties are ordered by `ord`", async () => {
    expect(await keys("/v3/team_years?year=2026&metric=epa")).toEqual(["1678_2026", "254_2026", "4414_2026"]);
    expect(await keys("/v3/team_years?year=2026&metric=epa&ascending=false")).toEqual(["1678_2026", "254_2026", "4414_2026"]);
    expect(await keys("/v3/team_years?year=2026&metric=epa&ascending=true")).toEqual(["4414_2026", "1678_2026", "254_2026"]);
    expect(await keys("/v3/team_years?year=2026&metric=epa&limit=1&offset=1")).toEqual(["254_2026"]);
    expect(await keys("/v3/matches?metric=red_score")).toEqual(["2026cmptx_qm1", "2026casj_f1m1", "2026caoc_qm1", "2026casj_qm1", "2025casj_qm1"]);
    expect(await keys("/v3/teams?metric=norm_epa&ascending=1")).toEqual(["4414", "1678", "254"]);
  });

  it("`year`'s metric is read from `cols`", async () => {
    expect(await keys("/v3/years?metric=epa_99p")).toEqual(["2019", "2025"]);
    expect(await keys("/v3/years?metric=score_mean&ascending=true")).toEqual(["2019", "2025", "2026"]);
    expect(await keys("/v3/years?metric=year")).toEqual(["2026", "2025", "2019"]);
  });

  it("`/v3/matches` filters any district through events; `/v3/team_events` filters the halves through events", async () => {
    expect(await keys("/v3/matches?district=ont")).toEqual(["2026onto_qm1"]);
    expect(await keys("/v3/matches?district=norcal")).toEqual(["2025casj_qm1", "2026casj_f1m1", "2026casj_qm1"]);
    expect(await keys("/v3/matches?district=norcal&year=2026&elim=false")).toEqual(["2026casj_qm1"]);
    expect(await keys("/v3/matches?district=socal&team=4414")).toEqual(["2026caoc_qm1"]);
    expect(await keys("/v3/matches?district=ca")).toEqual(["2025casj_qm1", "2026caoc_qm1", "2026casj_f1m1", "2026casj_qm1"]);
    expect(await keys("/v3/team_events?district=socal")).toEqual(["4414_2026caoc"]);
    expect(await keys("/v3/team_events?district=norcal&year=2026")).toEqual(["1678_2026casj", "254_2026casj"]);
    expect(await keys("/v3/team_events?district=ont")).toEqual(["2056_2026onto"]);
    expect(await keys("/v3/team_events?type=champs_div&week=8")).toEqual(["254_2026cmptx"]);
    // The tables with their own half column filter on it.
    expect(await keys("/v3/teams?district=socal")).toEqual(["4414"]);
    expect(await keys("/v3/team_years?district=norcal&year=2026")).toEqual(["1678_2026", "254_2026"]);
    expect(await keys("/v3/events?district=norcal")).toEqual(["2025casj", "2026casj"]);
    expect(await keys("/v3/teams?active=false")).toEqual(["2056"]);
    expect(await keys("/v3/teams?country=USA&state=CA&district=ca")).toEqual(["1678", "254", "4414"]);
  });

  it("`teams` reads the newest season's rows", async () => {
    // The teams table holds the newest season's teams only; a team seen only in a
    // season's team years is no team of /v3/team or /v3/teams.
    expect(await keys("/v3/teams")).toEqual(["1678", "2056", "254", "4414"]);
    expect((await get("/v3/team/9999")).status).toBe(404);
    expect(await keys("/v3/team_years?team=9999")).toEqual(["9999_2026"]);
  });

  it("a metric sort reads no body before the page is chosen", async () => {
    const shapes = ROUTES.filter((r) => r.kind === "list").flatMap((def) => {
      const metric = def.table === "year" ? "score_mean" : SCHEMA.tables[def.table].columns.find(([c]) => c === "epa" || c === "red_score" || c === "norm_epa")?.[0];
      return [
        { def, values: {} },
        { def, values: { metric, ascending: true } },
        { def, values: { metric, year: 2026, district: "norcal", limit: 10, offset: 5 } },
      ];
    });
    expect(shapes.length).toBe(18);
    const plans = await runInDurableObject(rowStore(env, "main"), (_i, state) =>
      shapes.map(({ def, values }) => {
        const q = listSql(def, values);
        if ("status" in q) throw new Error(`refused ${def.name}`);
        const plan = state.storage.sql.exec<{ detail: string }>(`EXPLAIN QUERY PLAN ${q.sql}`, ...q.params).toArray();
        return { name: def.name, table: def.table, sql: q.sql, plan: plan.map((p) => p.detail) };
      }),
    );
    for (const { name, table, sql, plan } of plans) {
      // The page is chosen from rid, the sort value and ord alone ...
      const page = /FROM \((.*)\) AS p JOIN/.exec(sql);
      expect([name, page !== null]).toEqual([name, true]);
      expect([name, /\bbody\b/.test((page as RegExpExecArray)[1])]).toEqual([name, false]);
      // ... and each body is then read by its primary key.
      expect([name, plan.some((d) => d.startsWith(`SEARCH r USING INTEGER PRIMARY KEY`))]).toEqual([name, true]);
      expect([name, plan.some((d) => d === `SCAN r`)]).toEqual([name, false]);
      expect(table in SCHEMA.tables).toBe(true);
    }
  });
});
