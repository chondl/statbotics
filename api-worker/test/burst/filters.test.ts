// The row store's filters (the burst findings, "The row store's filters"): every filter of
// the public routes is found through an index or the side index, never by reading a season
// or more; the side index changes no answer; a usual upsert writes one row; the rows held
// before the side index existed get their entries in bounded steps.
import { env, runDurableObjectAlarm, runInDurableObject } from "cloudflare:test";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { parseRequest } from "../../src/params";
import { answerRead, listSql } from "../../src/queries";
import { ROUTES_BY_NAME } from "../../src/routes";
import { rowStore, type RowStore } from "../../src/row_store";
import { SIDE_TABLES } from "../../src/schema";
import { fillState, fillStep, servedTables } from "../../src/side_index";
import type { Meta, UpsertRow } from "../../src/types";
import { FIXTURE } from "../w1/fixture";
import { BEGIN, load, reset, row } from "../w1/helpers";

vi.mock("../../src/lines", () => import("../w1/fake_lines"));

const ALL: ReadonlySet<string> = new Set(SIDE_TABLES);
const NONE: ReadonlySet<string> = new Set();

// Every list filter of the public routes, alone and with others, and how its page is found.
// `side`: through the side index; `index`: an index of the schema; `small`: a scan of a table
// of at most a few thousand rows (events, about 3,500 in all; the years).
const CASES: [string, string, "side" | "index" | "small"][] = [
  ["teams", "country=USA", "side"],
  ["teams", "state=CA", "side"],
  ["teams", "district=ca", "side"],
  ["teams", "district=norcal", "side"],
  ["teams", "active=true&state=CA&metric=norm_epa", "side"],
  ["team_years", "team=254", "index"],
  ["team_years", "year=2026", "index"],
  ["team_years", "country=USA", "side"],
  ["team_years", "state=CA&year=2026", "side"],
  ["team_years", "district=socal", "side"],
  ["team_years", "district=ca&metric=epa&ascending=true", "side"],
  ["events", "year=2026", "index"],
  ["events", "country=USA", "small"],
  ["events", "district=ca&type=district", "small"],
  ["events", "week=1", "small"],
  ["team_events", "team=254", "index"],
  ["team_events", "event=2026casj", "index"],
  ["team_events", "year=2026", "index"],
  ["team_events", "district=ca", "side"],
  ["team_events", "type=champs_div", "side"],
  ["team_events", "district=norcal&year=2026", "index"],
  ["team_events", "district=ca&week=1&metric=epa", "side"],
  ["matches", "team=254", "side"],
  ["matches", "team=254&year=2026", "side"],
  ["matches", "team=1678&year=2026&metric=red_score&ascending=false&limit=15", "side"],
  ["matches", "team=254&event=2026casj", "index"],
  ["matches", "event=2026casj", "index"],
  ["matches", "year=2026&elim=true", "index"],
  ["matches", "district=ca&year=2026", "index"],
  ["matches", "district=ca", "index"],
  ["years", "", "small"],
];

const EXTRA: Record<string, UpsertRow[]> = {
  teams: [row("teams", "118", "118", { team: 118, country: "USA", state: "TX", district: "fit", active: 1, norm_epa: 1800 }, '{"k":"118"}')],
};

function sqlOf(name: string, query: string, served: ReadonlySet<string>) {
  const def = ROUTES_BY_NAME[name];
  const p = parseRequest(def.path, [], def.query, `?${query}`, 2027);
  if (!p.ok) throw new Error(`${name}?${query}`);
  return listSql(def, p.values, served) as { sql: string; params: (string | number)[] };
}

async function fill(stub: DurableObjectStub<RowStore>): Promise<void> {
  await runInDurableObject(stub, (_i, state) => {
    while (!fillStep(state.storage.sql, state.storage).finished);
  });
}

describe("the row store's filters", () => {
  beforeEach(async () => {
    await reset("main");
    await load({ ...FIXTURE, teams: [...FIXTURE.teams, ...EXTRA.teams] });
    await fill(rowStore(env, "main"));
  });

  it("each filter's page is found through an index or the side index", async () => {
    await runInDurableObject(rowStore(env, "main"), (_i, state) => {
      for (const [name, query, how] of CASES) {
        const q = sqlOf(name, query, servedTables(state.storage.sql));
        const plan = state.storage.sql.exec<{ detail: string }>(`EXPLAIN QUERY PLAN ${q.sql}`, ...q.params).toArray().map((r) => r.detail).join(" | ");
        const table = ROUTES_BY_NAME[name].table;
        if (how === "side") expect([name, query, plan]).toEqual([name, query, expect.stringMatching(/^CO-ROUTINE p \| SEARCH s USING PRIMARY KEY \(tbl=\? AND col=\? AND val=\?/)]);
        if (how === "index") expect([name, query, plan]).toEqual([name, query, expect.stringMatching(new RegExp(`SEARCH ${table} USING (COVERING )?INDEX`))]);
        if (how !== "small") expect([name, query, plan]).not.toEqual([name, query, expect.stringMatching(new RegExp(`SCAN ${table}( |$)`))]);
      }
    });
  });

  it("the side index changes no answer", async () => {
    await runInDurableObject(rowStore(env, "main"), (_i, state) => {
      const meta = { curr_year: 2027 } as Meta;
      const empty: string[] = [];
      for (const [name, query] of CASES) {
        const req = { route: name, params: { path: [], query: `?${query}` } };
        const before = answerRead(state.storage.sql, req, meta, 0, NONE);
        const after = answerRead(state.storage.sql, req, meta, 0, ALL);
        expect([name, query, after]).toEqual([name, query, before]);
        if (before.body === "[]") empty.push(`${name}?${query}`);
      }
      // Every case but these finds rows in the fixture, so the comparison holds rows.
      expect(empty).toEqual([]);
    });
  });

  it("rows written: a usual upsert one, the same row again none, a new match eleven, a changed team three", async () => {
    const stub = rowStore(env, "main");
    const match = (score: number, red1 = 254) =>
      row("matches", "2026casj_qm9", "2026\t2026casj_qm9", { key: "2026casj_qm9", year: 2026, event: "2026casj", week: 1, elim: 0, red_1: red1, red_2: 1, red_3: 2, blue_1: 3, blue_2: 4, blue_3: 5, red_score: score }, `{"k":"2026casj_qm9","s":${score}}`);
    const written = async (upserts: UpsertRow[], deletes: string[] = []) => {
      const opened = (await stub.publishBegin(BEGIN)) as { publish: number };
      const r = (await stub.publishRows(opened.publish, { table: "matches", upserts, deletes })) as { rows_written: number };
      await stub.publishCommit(opened.publish);
      return r.rows_written;
    };
    // A new match: the row, its key's index and the schema's three indexes, and one side
    // index entry for each of its six teams.
    expect(await written([match(0)])).toBe(11);
    // The usual publish: scores and predictions change, the teams and indexed columns do not.
    expect(await written([match(50)])).toBe(1);
    // The same row again (its hash the held row's): nothing to write.
    expect(await written([match(50)])).toBe(0);
    // A team changes: the row, one side index entry removed and one added.
    expect(await written([match(50, 999)])).toBe(3);
    // The answers follow the change.
    const r = await stub.read({ route: "matches", params: { path: [], query: "?team=999&year=2026" } });
    expect(JSON.parse(r.body).map((m: { k: string }) => m.k)).toEqual(["2026casj_qm9"]);
    const gone = await stub.read({ route: "matches", params: { path: [], query: "?team=254&year=2026" } });
    expect(JSON.parse(gone.body).map((m: { k: string }) => m.k)).not.toContain("2026casj_qm9");
    // A delete takes its entries with it.
    await written([], ["2026casj_qm9"]);
    const none = await stub.read({ route: "matches", params: { path: [], query: "?team=999" } });
    expect(none.body).toBe("[]");
  });

  it("a row store whose fill is not done sets an alarm at its start, and each alarm runs one step", async () => {
    const stub = env.ROW_STORE.get(env.ROW_STORE.idFromName(`fill-${Date.now()}`)) as unknown as DurableObjectStub<RowStore>;
    // Its first call starts it; its fill (four empty tables) takes one alarm a table.
    await stub.inForce();
    let alarms = 0;
    while (await runDurableObjectAlarm(stub)) alarms += 1;
    // At most one a table (the local runtime may run an alarm due now by itself first).
    expect(alarms).toBeLessThanOrEqual(SIDE_TABLES.length);
    expect(await runInDurableObject(stub, (_i, state) => fillState(state.storage.sql).done)).toEqual([...SIDE_TABLES]);
  });

  it("the rows held before the side index get their entries in bounded steps, answers unchanged throughout", async () => {
    const stub = rowStore(env, "main");
    const meta = { curr_year: 2027 } as Meta;
    // As at the first start after the ship: rows, no entries, no fill done.
    const entriesByWrites = await runInDurableObject(stub, (_i, state) => {
      const all = state.storage.sql.exec("SELECT * FROM side_index ORDER BY tbl, col, val, yr, rid").toArray();
      state.storage.sql.exec("DELETE FROM side_index");
      state.storage.sql.exec("DELETE FROM meta WHERE name = 'side_index'");
      return all;
    });
    const expected = await runInDurableObject(stub, (_i, state) =>
      CASES.map(([name, query]) => answerRead(state.storage.sql, { route: name, params: { path: [], query: `?${query}` } }, meta, 0, NONE)),
    );
    const STEP = 2;
    let steps = 0;
    for (;;) {
      const step = await runInDurableObject(stub, (_i, state) => {
        const s = fillStep(state.storage.sql, state.storage, STEP);
        const served = servedTables(state.storage.sql);
        const answers = CASES.map(([name, query]) => answerRead(state.storage.sql, { route: name, params: { path: [], query: `?${query}` } }, meta, 0, served));
        return { ...s, answers };
      });
      steps += 1;
      expect(step.rows).toBeLessThanOrEqual(STEP);
      expect(step.answers).toEqual(expected);
      if (step.finished) break;
    }
    // Six matches and six team events (three full steps and an empty one each), five team
    // years and five teams (two full steps and a short one each).
    expect(steps).toBe(4 + 4 + 3 + 3);
    const filled = await runInDurableObject(stub, (_i, state) => state.storage.sql.exec("SELECT * FROM side_index ORDER BY tbl, col, val, yr, rid").toArray());
    expect(filled).toEqual(entriesByWrites);
    expect(await runInDurableObject(stub, (_i, state) => fillState(state.storage.sql).done)).toEqual([...SIDE_TABLES]);
  });
});
