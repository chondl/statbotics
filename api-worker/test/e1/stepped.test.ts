// Whole-table sorts read in steps (option (e1) of the whole-table sorts findings,
// docs/superpowers/plans/2026-12-17-server-on-cloudflare-whole-table-sorts.md; src/stepped.ts).
//
// A stepped read answers the same bytes as the single query on the same rows, for every
// whole-table shape of the API fixture and for random tables made to tie, hold nulls and
// mixed text; the calls queued behind it run between its steps; no write lands between its
// steps; it reads no more rows than the single query beyond a fixed overhead; and every
// other read keeps the present path.
/// <reference types="vite/client" />
import { env, runInDurableObject } from "cloudflare:test";
import { afterEach, beforeAll, describe, expect, it, vi } from "vitest";
import { answerRead } from "../../src/queries";
import { ROUTES_BY_NAME } from "../../src/routes";
import { rowStore } from "../../src/row_store";
import { SCHEMA } from "../../src/schema";
import { servedTables } from "../../src/side_index";
import { compareValues, JSON_KEPT_MAX, readStepped, steppedPlan, STEPS } from "../../src/stepped";
import type { Meta, ReadRequest, UpsertRow } from "../../src/types";
import { BEGIN, load, reset, row } from "../w1/helpers";

vi.mock("../../src/lines", () => import("../w1/fake_lines"));

const META = { curr_year: 2027 } as Meta;
const RIDS = STEPS.rids;
afterEach(() => {
  STEPS.rids = RIDS;
  STEPS.observe = null;
});

const list = (route: string, query: string): ReadRequest => ({ route, params: { path: [], query: `?${query}` } });
const nothing = async () => {};

type Both = { single: string; singleRows: number; stepped: string | null; steppedRows: number; steps: number };

// For each request, the single query's answer and its rows read, and the stepped read's (or
// null when the request takes the present path), on the same rows; in one call of the row
// store. With `bodies` false, each answer is given as "same" or "differs" only.
async function bothOf(reqs: ReadRequest[], rids: number, bodies = true): Promise<Both[]> {
  return runInDurableObject(rowStore(env, "main"), async (_i, state) => {
    const sql = state.storage.sql;
    const counter = () => {
      const cursors: SqlStorageCursor<Record<string, SqlStorageValue>>[] = [];
      const counted = { exec: (q: string, ...b: unknown[]) => (cursors.push(sql.exec(q, ...b)), cursors.at(-1)) } as unknown as SqlStorage;
      return { counted, rows: () => cursors.reduce((n, c) => n + c.rowsRead, 0) };
    };
    STEPS.rids = rids;
    const out: Both[] = [];
    for (const req of reqs) {
      const a = counter();
      const single = answerRead(a.counted, req, META, 0, servedTables(sql));
      const plan = steppedPlan(sql, req, META, servedTables(sql));
      if (plan === null) {
        out.push({ single: bodies ? single.body : "", singleRows: a.rows(), stepped: null, steppedRows: 0, steps: 0 });
        continue;
      }
      const b = counter();
      const got = await readStepped(b.counted, plan, nothing);
      const same = got.body === single.body ? "same" : "differs";
      out.push({ single: bodies ? single.body : "same", singleRows: a.rows(), stepped: bodies ? got.body : same, steppedRows: b.rows(), steps: got.steps });
    }
    return out;
  });
}

const both = async (req: ReadRequest, rids: number): Promise<Both> => (await bothOf([req], rids))[0];

// The fixture's rows (backend/tests/data/api_fixture, as the answer comparison loads them).
const texts = import.meta.glob(["../../../backend/tests/data/api_fixture/rows.jsonl.gz.base64"], { query: "?raw", import: "default" }) as Record<string, () => Promise<string>>;
async function fixtureLines(): Promise<string[]> {
  const base64 = (await Object.values(texts)[0]()).replaceAll("\n", "");
  const bytes = Uint8Array.from(atob(base64), (c) => c.charCodeAt(0));
  const text = await new Response(new Blob([bytes]).stream().pipeThrough(new DecompressionStream("gzip"))).text();
  return text.split("\n").filter((l) => l !== "");
}

describe("a stepped read answers the single query's bytes", () => {
  it("for every metric of every list route of the API fixture, both directions, offsets and limits", async () => {
    await reset("main");
    const lines = await fixtureLines();
    const tables: Record<string, UpsertRow[]> = {};
    for (const line of lines.slice(1)) {
      const batch = JSON.parse(line) as { table: string; upserts: UpsertRow[] };
      tables[batch.table] = [...(tables[batch.table] ?? []), ...batch.upserts];
    }
    await load(tables, "main", JSON.parse(lines[0]));
    const routes = ["matches", "team_events", "team_years", "teams", "events", "years"];
    const extra: Record<string, string[]> = { matches: ["", "week=1&", "elim=true&", "week=8&elim=false&"], team_events: ["", "week=2&"] };
    // Every shape (a route, its filters that do not narrow and a metric: what sets the rows
    // read) in both directions; with no filter on the default page, a short page, a deep one
    // and one past the end, with a filter on a page of 100. Offsets and limits of every size
    // are the random tables' (below).
    const pages = ["", "limit=7&offset=5&", "limit=50&offset=300&", "limit=3&offset=100000&"];
    const shapes: { route: string; query: string; shape: string; deepJson: boolean }[] = [];
    for (const route of routes) {
      const table = ROUTES_BY_NAME[route].table;
      for (const [metric, kind] of SCHEMA.tables[table].columns) {
        for (const filter of extra[route] ?? [""]) {
          for (const page of filter === "" ? pages : ["limit=100&"]) {
            for (const ascending of ["true", "false"]) {
              const query = `${filter}${page}metric=${metric}&ascending=${ascending}`;
              shapes.push({ route, query, shape: `${route}?${filter}metric=${metric}`, deepJson: kind === "json" && page.includes("offset=100000") });
            }
          }
        }
      }
    }
    const results = await bothOf(shapes.map((s) => list(s.route, s.query)), 149, false);
    const differ: string[] = [];
    const present = new Set<string>();
    let compared = 0;
    shapes.forEach((s, i) => {
      const r = results[i];
      if (r.stepped === null) {
        // The present path: a JSON column's sort keeping more than JSON_KEPT_MAX rows, and
        // the sorts an index answers, named below.
        if (!s.deepJson) present.add(s.shape);
        return;
      }
      compared += 1;
      if (r.stepped !== r.single) differ.push(`${s.route}?${s.query}`);
    });
    expect(differ, `${differ.length} of ${compared} differ`).toEqual([]);
    // Sorts by a column an index of the schema leads with, and a sort by the column a filter
    // fixes (then in the order of `ord`, by its index): SQLite walks an index and stops once
    // the page is full, so these keep the present path.
    expect([...present].sort()).toEqual([
      "events?metric=year",
      "matches?elim=true&metric=elim",
      "matches?elim=true&metric=event",
      "matches?elim=true&metric=year",
      "matches?metric=event",
      "matches?metric=year",
      "matches?week=1&metric=event",
      "matches?week=1&metric=week",
      "matches?week=1&metric=year",
      "matches?week=8&elim=false&metric=elim",
      "matches?week=8&elim=false&metric=event",
      "matches?week=8&elim=false&metric=week",
      "matches?week=8&elim=false&metric=year",
      "team_events?metric=event",
      "team_events?metric=team",
      "team_events?metric=year",
      "team_events?week=2&metric=event",
      "team_events?week=2&metric=team",
      "team_events?week=2&metric=week",
      "team_events?week=2&metric=year",
      "team_years?metric=team",
      "team_years?metric=year",
    ]);
    expect(compared).toBeGreaterThan(3000);
  }, 120_000);

  it("for random tables of ties, nulls, gaps of rid and text beyond the basic plane", async () => {
    let seed = 6238;
    const random = () => ((seed = (seed * 16807) % 2147483647) - 1) / 2147483646;
    const pick = <T>(xs: readonly T[]): T => xs[Math.floor(random() * xs.length)];
    const pieces = ["a", "b", "B", "é", "\u00ff", "\ue000", "\uffff", "\u{1f600}", "\u{10000}", "z", "", "0", "-1"];
    const text = () => Array.from({ length: Math.floor(random() * 3) }, () => pick(pieces)).join("");
    const differ: string[] = [];
    for (let round = 0; round < 6; round++) {
      await reset("main");
      const n = 40 + Math.floor(random() * 260);
      const matches = [];
      for (let i = 0; i < n; i++) {
        const k = `m${String(i).padStart(4, "0")}`;
        const cols = {
          year: 2026,
          key: random() < 0.15 ? null : text(),
          red_score: random() < 0.2 ? null : Math.floor(random() * 6) - 2,
          epa_win_prob: random() < 0.2 ? null : pick([0, 0.5, -0.25, 1, 1e-9, 2.5, Math.floor(random() * 3)]),
          pre_epas: random() < 0.2 ? null : JSON.stringify({ [text()]: Math.floor(random() * 3) }),
        };
        matches.push(row("matches", k, `${pick(["2025", "2026"])}\t${k}`, cols, JSON.stringify({ k })));
      }
      await load({ matches });
      // Gaps in the rids: some rows deleted, then written again at the end.
      const stub = rowStore(env, "main");
      const opened = (await stub.publishBegin(BEGIN)) as { publish: number };
      const gone = matches.filter(() => random() < 0.3);
      await stub.publishRows(opened.publish, { table: "matches", upserts: [], deletes: gone.map((m) => m.k) });
      await stub.publishRows(opened.publish, { table: "matches", upserts: gone.filter(() => random() < 0.5), deletes: [] });
      await stub.publishCommit(opened.publish);
      for (let q = 0; q < 60; q++) {
        const query = `metric=${pick(["key", "red_score", "epa_win_prob", "pre_epas"])}&ascending=${pick(["true", "false"])}&limit=${1 + Math.floor(random() * 60)}&offset=${Math.floor(random() * (n + 20))}`;
        const r = await both(list("matches", query), 1 + Math.floor(random() * 64));
        expect(r.stepped, query).not.toBeNull();
        if (r.stepped !== r.single) differ.push(`round ${round} n=${n}: ${query}`);
      }
    }
    expect(differ).toEqual([]);
  }, 120_000);

  it("orders values as SQLite does: nulls, numbers, text by code point, blobs", async () => {
    const values: SqlStorageValue[] = [null, -1, 0, 0.5, 1, 2, "", "B", "a", "\ue000", "\uffff", "\u{10000}", "\u{1f600}", new Uint8Array([0]).buffer, new Uint8Array([1]).buffer];
    // Each value written to a table of no declared type and sorted by SQLite.
    const sqliteOrder = await runInDurableObject(rowStore(env, "main"), (_i, state) => {
      const sql = state.storage.sql;
      sql.exec("CREATE TABLE order_check (v, i INTEGER)");
      values.forEach((v, i) => sql.exec("INSERT INTO order_check VALUES (?, ?)", v, i));
      const order = sql.exec<{ i: number }>("SELECT i FROM order_check ORDER BY v, i").toArray().map((r) => r.i);
      sql.exec("DROP TABLE order_check");
      return order;
    });
    const ours = [...values.keys()].sort((a, b) => compareValues(values[a], values[b]) || a - b);
    expect(ours).toEqual(sqliteOrder);
  });
});

// A table of `n` matches whose `key` sort reads every row.
async function matchesOf(n: number): Promise<void> {
  await reset("main");
  const matches = [];
  for (let i = 0; i < n; i++) {
    const k = `2026m${String(i).padStart(5, "0")}`;
    matches.push(row("matches", k, `2026\t${k}`, { year: 2026, key: k, red_score: i % 7 }, JSON.stringify({ k })));
  }
  await load({ matches });
}

const SORT = list("matches", "metric=red_score&limit=50");
const lookup = (k: string): ReadRequest => ({ route: "match", params: { path: [k], query: "" } });

describe("the row store's queue during a stepped read", () => {
  beforeAll(() => matchesOf(1200));

  it("a lookup sent while the read is under way is answered between two of its steps", async () => {
    const stub = rowStore(env, "main");
    STEPS.rids = 4;
    let step = 0;
    STEPS.observe = (s) => void (step = s);
    const order: string[] = [];
    const sort = stub.read(SORT).then((r) => (order.push(`sort after step ${r.timing.steps}`), r));
    // Sent with the sort: answered at its first pause.
    const early = stub.read(lookup("2026m00001")).then(() => order.push(`early lookup at step ${step}`));
    // Sent once the read has taken three steps.
    while (step < 3) await new Promise((resolve) => setTimeout(resolve, 0));
    const late = stub.read(lookup("2026m00002")).then(() => order.push(`late lookup at step ${step}`));
    const [answer] = await Promise.all([sort, early, late]);
    expect(answer.timing.steps).toBe(300);
    expect(order[0]).toBe("early lookup at step 0");
    expect(order[1]).toMatch(/^late lookup at step \d+$/);
    const at = Number(order[1].split(" ").at(-1));
    expect(at).toBeGreaterThanOrEqual(3);
    expect(at).toBeLessThan(300);
    expect(order[2]).toBe("sort after step 300");
  });

  it("a write sent between steps waits for the read, which answers the rows as they were; lookups still go first", async () => {
    await matchesOf(1200);
    const stub = rowStore(env, "main");
    const before = await both(SORT, RIDS);
    STEPS.rids = 4;
    let step = 0;
    STEPS.observe = (s) => void (step = s);
    const opened = (await stub.publishBegin(BEGIN)) as { publish: number };
    const order: string[] = [];
    const sort = stub.read(SORT).then((r) => (order.push("sort"), r));
    while (step < 3) await new Promise((resolve) => setTimeout(resolve, 0));
    // One row the read has passed and one it has not reach the top of the sort, and one
    // row of the top goes.
    const upserts = ["2026m00000", "2026m01100"].map((k) => row("matches", k, `2026\t${k}`, { year: 2026, key: k, red_score: 99 }, JSON.stringify({ k, s: 99 })));
    const write = stub.publishRows(opened.publish, { table: "matches", upserts, deletes: ["2026m00006"] }).then((r) => (order.push(`write at step ${step}`), r));
    const commit = stub.publishCommit(opened.publish).then(() => order.push("commit"));
    const look = stub.read(lookup("2026m00003")).then(() => order.push("lookup"));
    // A second whole-table sort sent while the write is held starts after it.
    const after = stub.read(SORT).then((r) => (order.push("second sort"), r));
    const [answer, , , , second] = await Promise.all([sort, write, commit, look, after]);
    expect(answer.body).toBe(before.single);
    expect(order.indexOf("lookup")).toBeLessThan(order.indexOf("sort"));
    expect(order.slice(order.indexOf("sort"))).toEqual(["sort", "write at step 300", "commit", "second sort"]);
    const now = await both(SORT, RIDS);
    expect(now.single).not.toBe(before.single);
    expect(second.body).toBe(now.single);
    expect(JSON.parse(second.body).slice(0, 2)).toEqual([{ k: "2026m00000", s: 99 }, { k: "2026m01100", s: 99 }]);
  });
});

describe("rows read", () => {
  it("a stepped read reads the single query's rows and a fixed overhead", async () => {
    await matchesOf(1200);
    const figures: string[] = [];
    for (const query of ["metric=key&limit=100", "metric=red_score&ascending=true&limit=1000&offset=150", "metric=key&offset=5000"]) {
      for (const rids of [RIDS, 100, 7]) {
        const r = await both(list("matches", query), rids);
        figures.push(`${query} rids=${rids}: single ${r.singleRows}, stepped ${r.steppedRows} in ${r.steps} steps`);
        expect(r.stepped).toBe(r.single);
        // The two ends of the rids, and one more for each step after the first (SQLite
        // counts one row more than it visits for each scan, as the single query's one).
        expect(r.steppedRows, figures.at(-1)).toBe(r.singleRows + r.steps + 1);
      }
    }
    // The row store's own count, on its log line and header, is the same.
    STEPS.rids = 100;
    const read = await rowStore(env, "main").read(list("matches", "metric=key&limit=100"));
    expect(read.timing).toMatchObject({ rows_read: 2 * 1200 + 100 + 12 + 1, steps: 12 });
  });
});

describe("the present path", () => {
  beforeAll(() => matchesOf(300));

  it("every read that does not read a whole table takes it, with no steps", async () => {
    const stub = rowStore(env, "main");
    const present: ReadRequest[] = [
      lookup("2026m00001"),
      list("matches", "limit=50"),
      list("matches", "week=1"),
      list("matches", "year=2026&metric=key"),
      list("matches", "event=2026casj&metric=key"),
      list("matches", "team=254&metric=key"),
      list("matches", "district=ca&metric=key"),
      list("team_years", "team=254&metric=epa"),
      list("team_events", "year=2026&metric=epa"),
      list("teams", "state=CA&metric=norm_epa"),
      // A sort by a JSON column keeping more rows than JSON_KEPT_MAX.
      list("matches", `metric=pre_epas&limit=10&offset=${JSON_KEPT_MAX}`),
    ];
    for (const req of present) {
      const def = ROUTES_BY_NAME[req.route];
      expect(def, req.route).toBeDefined();
      expect([req, await both(req, RIDS).then((r) => r.stepped)]).toEqual([req, null]);
      expect([req, (await stub.read(req)).timing.steps]).toEqual([req, 0]);
    }
    // At JSON_KEPT_MAX rows kept, the same sort is read in steps.
    expect((await stub.read(list("matches", `metric=pre_epas&limit=10&offset=${JSON_KEPT_MAX - 10}`))).timing.steps).toBeGreaterThan(0);
    expect((await stub.read(SORT)).timing.steps).toBeGreaterThan(0);
  });
});
