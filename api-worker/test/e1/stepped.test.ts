// List reads in steps (option (e1) of the whole-table sorts findings,
// docs/superpowers/plans/2026-12-17-server-on-cloudflare-whole-table-sorts.md; src/stepped.ts).
//
// Every list read answers the single query's bytes (queries.ts `listSql`), for every
// whole-table shape of the API fixture, for every list route's shapes on a table made for
// them, and for random tables made to tie, hold nulls and mixed text; no read visits more
// than one step's rows between two turns of the queue; what a read keeps is bounded
// whatever its offset; one stepped read runs at a time and the calls queued behind it run
// between its steps; no write lands between its steps, and a write sent twice writes its
// rows once.
/// <reference types="vite/client" />
import { env, runInDurableObject } from "cloudflare:test";
import { afterEach, beforeAll, describe, expect, it, vi } from "vitest";
import { answerRead } from "../../src/queries";
import { ROUTES_BY_NAME } from "../../src/routes";
import { rowStore, turns, type RowStore } from "../../src/row_store";
import { SCHEMA, SIDE_TABLES } from "../../src/schema";
import { fillStep, servedTables } from "../../src/side_index";
import { compareValues, listPlan, readList, STEPS, takesTurn, wholeTable } from "../../src/stepped";
import type { Meta, ReadRequest, UpsertRow } from "../../src/types";
import { BEGIN, load, reset, row } from "../w1/helpers";

vi.mock("../../src/lines", () => import("../w1/fake_lines"));

const META = { curr_year: 2027 } as Meta;
const ROWS = STEPS.rows;
const KEPT_BYTES = STEPS.keptBytes;
afterEach(() => {
  STEPS.rows = ROWS;
  STEPS.keptBytes = KEPT_BYTES;
  STEPS.observe = null;
});

const list = (route: string, query: string): ReadRequest => ({ route, params: { path: [], query: `?${query}` } });

// Waits, a turn of the event loop at a time, until `ready` holds; a read that never gets
// there fails with `what` rather than hanging the test.
async function until(ready: () => boolean, what: string): Promise<void> {
  for (let i = 0; i < 100_000; i++) {
    if (ready()) return;
    await new Promise((resolve) => setTimeout(resolve, 0));
  }
  throw new Error(`never: ${what}`);
}

type Both = {
  single: string;
  singleRows: number;
  stepped: string | null;
  steppedRows: number;
  steps: number;
  passes: number;
  // The most rows read between two turns of the queue.
  longestRun: number;
  maxKept: number;
  maxKeptBytes: number;
  walk: string;
  turn: boolean;
};

// For each request, the single query's answer and rows read, and the stepped read's (null
// for a read that is not a list), on the same rows, in one call of the row store. With
// `bodies` false, each stepped answer is given as "same" or "differs" only.
async function bothOf(reqs: ReadRequest[], rows: number, bodies = true, served?: ReadonlySet<string>): Promise<Both[]> {
  return runInDurableObject(rowStore(env, "main"), async (_i, state) => {
    const sql = state.storage.sql;
    const counter = () => {
      const cursors: SqlStorageCursor<Record<string, SqlStorageValue>>[] = [];
      const counted = { exec: (q: string, ...b: unknown[]) => (cursors.push(sql.exec(q, ...b)), cursors.at(-1)) } as unknown as SqlStorage;
      return { counted, rows: () => cursors.reduce((n, c) => n + c.rowsRead, 0) };
    };
    STEPS.rows = rows;
    const tables = served === undefined ? servedTables(sql) : served;
    const out: Both[] = [];
    for (const req of reqs) {
      const a = counter();
      const single = answerRead(a.counted, req, META, 0, tables);
      const plan = listPlan(req, META, tables);
      const none = { stepped: null, steppedRows: 0, steps: 0, passes: 0, longestRun: 0, maxKept: 0, maxKeptBytes: 0, walk: "", turn: false };
      if (plan === null) {
        out.push({ single: bodies ? single.body : "", singleRows: a.rows(), ...none });
        continue;
      }
      const b = counter();
      const reading = readList(b.counted, plan);
      let longestRun = 0;
      let before = 0;
      let next = reading.next();
      for (;;) {
        longestRun = Math.max(longestRun, b.rows() - before);
        before = b.rows();
        if (next.done) break;
        next = reading.next();
      }
      const got = next.value;
      const same = got.body === single.body ? "same" : "differs";
      out.push({
        single: bodies ? single.body : "same",
        singleRows: a.rows(),
        stepped: bodies ? got.body : same,
        steppedRows: b.rows(),
        steps: got.steps,
        passes: got.passes,
        longestRun,
        maxKept: got.maxKept,
        maxKeptBytes: got.maxKeptBytes,
        walk: got.walk,
        turn: takesTurn(plan),
      });
    }
    return out;
  });
}

const both = async (req: ReadRequest, rows: number): Promise<Both> => (await bothOf([req], rows))[0];

// The fixture's rows (backend/tests/data/api_fixture, as the answer comparison loads them).
const texts = import.meta.glob(["../../../backend/tests/data/api_fixture/rows.jsonl.gz.base64"], { query: "?raw", import: "default" }) as Record<string, () => Promise<string>>;
async function fixtureLines(): Promise<string[]> {
  const base64 = (await Object.values(texts)[0]()).replaceAll("\n", "");
  const bytes = Uint8Array.from(atob(base64), (c) => c.charCodeAt(0));
  const text = await new Response(new Blob([bytes]).stream().pipeThrough(new DecompressionStream("gzip"))).text();
  return text.split("\n").filter((l) => l !== "");
}

async function fill(stub: DurableObjectStub<RowStore>): Promise<void> {
  await runInDurableObject(stub, (_i, state) => {
    while (!fillStep(state.storage.sql, state.storage).finished);
  });
}

describe("a list read in steps answers the single query's bytes", () => {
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
    // Every metric with the filters that do not narrow, both directions; with no filter on
    // the default page, a short page, a deep one and one past the end, with a filter on a
    // page of 100. Offsets and limits of every size are the random tables' (below), every
    // filter the made tables' (further below).
    const pages = ["", "limit=7&offset=5&", "limit=50&offset=300&", "limit=3&offset=100000&"];
    const shapes: { route: string; query: string }[] = [];
    for (const route of routes) {
      const table = ROUTES_BY_NAME[route].table;
      for (const [metric] of SCHEMA.tables[table].columns) {
        for (const filter of extra[route] ?? [""]) {
          for (const page of filter === "" ? pages : ["limit=100&"]) {
            for (const ascending of ["true", "false"]) shapes.push({ route, query: `${filter}${page}metric=${metric}&ascending=${ascending}` });
          }
        }
      }
      for (const page of pages) shapes.push({ route, query: page.replace(/&$/, "") });
    }
    const results = await bothOf(shapes.map((s) => list(s.route, s.query)), 149, false);
    const differ = shapes.filter((_s, i) => results[i].stepped !== "same").map((s) => `${s.route}?${s.query}`);
    expect(differ, `${differ.length} of ${shapes.length} differ`).toEqual([]);
    expect(shapes.length).toBeGreaterThan(3000);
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
          year: pick([2025, 2026]),
          week: pick([1, 2, null]),
          key: random() < 0.15 ? null : text(),
          red_score: random() < 0.2 ? null : Math.floor(random() * 6) - 2,
          epa_win_prob: random() < 0.2 ? null : pick([0, 0.5, -0.25, 1, 1e-9, 2.5, Math.floor(random() * 3)]),
          pre_epas: random() < 0.2 ? null : JSON.stringify({ [text()]: Math.floor(random() * 3) }),
        };
        matches.push(row("matches", k, `${cols.year}\t${k}`, cols, JSON.stringify({ k })));
      }
      await load({ matches });
      // Gaps in the rids: some rows deleted, then written again at the end.
      const stub = rowStore(env, "main");
      const opened = (await stub.publishBegin(BEGIN)) as { publish: number };
      const gone = matches.filter(() => random() < 0.3);
      await stub.publishRows(opened.publish, { table: "matches", upserts: [], deletes: gone.map((m) => m.k) });
      await stub.publishRows(opened.publish, { table: "matches", upserts: gone.filter(() => random() < 0.5), deletes: [] });
      await stub.publishCommit(opened.publish);
      const queries = [];
      for (let q = 0; q < 60; q++) {
        const metric = pick(["metric=key&", "metric=red_score&", "metric=epa_win_prob&", "metric=pre_epas&", "metric=year&", ""]);
        const filter = pick(["", "year=2026&", "week=2&"]);
        queries.push(`${filter}${metric}ascending=${pick(["true", "false"])}&limit=${1 + Math.floor(random() * 60)}&offset=${Math.floor(random() * (n + 20))}`);
      }
      // A small budget of kept bytes too, so deep pages take passes.
      STEPS.keptBytes = pick([KEPT_BYTES, 2000, 600]);
      const results = await bothOf(queries.map((q) => list("matches", q)), 1 + Math.floor(random() * 64), false);
      queries.forEach((q, i) => {
        if (results[i].stepped !== "same") differ.push(`round ${round} n=${n} keptBytes=${STEPS.keptBytes}: ${q}`);
      });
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

// A made world: ten seasons, each of eight events (half of them in the district `fim`, a
// quarter in the California half `norcal`), their matches, team events and team years,
// and the teams, so every filter of every list route selects some rows and none selects
// more than a season.
const SEASONS = [2016, 2017, 2018, 2019, 2020, 2021, 2022, 2023, 2024, 2025];
const TEAMS = Array.from({ length: 120 }, (_x, i) => i + 1);
async function world(): Promise<void> {
  await reset("main");
  const where = (team: number) => (team % 4 === 0 ? { country: "USA", state: "CA", district: "ca", ca_half: "norcal" } : team % 4 === 1 ? { country: "USA", state: "MI", district: "fim", ca_half: null } : team % 4 === 2 ? { country: "USA", state: "TX", district: null, ca_half: null } : { country: "Canada", state: "ON", district: null, ca_half: null });
  const tables: Record<string, UpsertRow[]> = { teams: [], team_years: [], events: [], team_events: [], matches: [], year: [] };
  for (const team of TEAMS) tables.teams.push(row("teams", String(team), String(team), { team, ...where(team), active: team % 3 === 0 ? 0 : 1, norm_epa: 1500 + (team % 17) * 10 }, JSON.stringify({ team })));
  for (const year of SEASONS) {
    tables.year.push(row("year", String(year), `${year}\t${year}`, { year, cols: JSON.stringify({ score_mean: year % 7 }) }, JSON.stringify({ year })));
    for (const team of TEAMS.filter((t) => t % 2 === year % 2 || t % 5 === 0)) {
      tables.team_years.push(row("team_years", `${team}_${year}`, `${year}\t${team}_${year}`, { team, year, ...where(team), epa: (team * year) % 41 }, JSON.stringify({ team, year })));
    }
    for (let e = 0; e < 8; e++) {
      const key = `${year}e${e}`;
      const place = e % 2 === 0 ? { country: "USA", state: "MI", district: "fim", ca_half: null } : e % 4 === 1 ? { country: "USA", state: "CA", district: "ca", ca_half: "norcal" } : { country: "USA", state: "TX", district: null, ca_half: null };
      const type = place.district === null ? "regional" : "district";
      const week = e % 4;
      tables.events.push(row("events", key, `${year}\t${key}`, { year, key, ...place, type, week, time: e }, JSON.stringify({ key })));
      const at = TEAMS.filter((t) => (t + e + year) % 6 === 0);
      for (const team of at) {
        tables.team_events.push(row("team_events", `${team}_${key}`, `${year}\t${team}_${key}`, { team, year, event: key, country: place.country, state: place.state, district: place.district, type, week, epa: (team + e) % 13 }, JSON.stringify({ team, key })));
      }
      for (let m = 0; m < 6; m++) {
        const k = `${key}_qm${m}`;
        const sides = [0, 1, 2, 3, 4, 5].map((s) => at[(m + s) % at.length]);
        tables.matches.push(row("matches", k, `${year}\t${k}`, { year, event: key, week, elim: m >= 4 ? 1 : 0, key: k, red_1: sides[0], red_2: sides[1], red_3: sides[2], blue_1: sides[3], blue_2: sides[4], blue_3: sides[5], red_score: (m * 7 + e) % 11, time: m }, JSON.stringify({ k })));
      }
    }
  }
  await load(tables);
}

// A value of each filter that selects rows of the made world.
const VALUES: Record<string, string[]> = {
  team: ["4"],
  year: ["2020"],
  event: ["2020e1"],
  week: ["2"],
  elim: ["true"],
  district: ["fim", "norcal"],
  country: ["USA"],
  state: ["CA"],
  type: ["district"],
  active: ["true"],
};
// Per route, a metric no index leads with, and one an index leads with (none for the
// tables indexed by `ord` alone).
const METRICS: Record<string, string[]> = {
  matches: ["red_score", "year"],
  team_events: ["epa", "team"],
  team_years: ["epa", "year"],
  teams: ["norm_epa"],
  events: ["week", "year"],
  years: ["year"],
};

// Every list route's shapes: each subset of its filters (each value of each), with no
// metric and with each metric, both directions on a short page past an offset.
function shapes(): ReadRequest[] {
  const out: ReadRequest[] = [];
  for (const route of Object.keys(METRICS)) {
    const filters = Object.keys(ROUTES_BY_NAME[route].query).filter((p) => !["metric", "ascending", "limit", "offset"].includes(p));
    let subsets: string[][] = [[]];
    for (const f of filters) subsets = subsets.flatMap((s) => [s, ...VALUES[f].map((v) => [...s, `${f}=${v}`])]);
    for (const s of subsets) {
      for (const metric of ["", ...METRICS[route].flatMap((m) => [`metric=${m}&ascending=true`, `metric=${m}&ascending=false`])]) {
        out.push(list(route, [...s, metric, "limit=5&offset=3"].filter((x) => x !== "").join("&")));
      }
    }
  }
  return out;
}

describe("every list route's shapes, on a table made for them", () => {
  beforeAll(world);

  it("answer the single query's bytes, read no more than one step's rows between two turns of the queue, and take the turn only when they walk a whole table", async () => {
    const reqs = shapes();
    const events = await runInDurableObject(rowStore(env, "main"), (_i, state) => state.storage.sql.exec<{ n: number }>(`SELECT count(*) AS n FROM "events"`).one().n);
    const turnWalks = new Set<string>();
    const otherWalks = new Set<string>();
    for (const [served, rows] of [
      [new Set<string>(), 20],
      [new Set(SIDE_TABLES), 20],
      [new Set(SIDE_TABLES), 7],
    ] as [Set<string>, number][]) {
      if (served.size > 0) await fill(rowStore(env, "main"));
      const results = await bothOf(reqs, rows, false, served);
      const differ: string[] = [];
      const long: string[] = [];
      const more: string[] = [];
      const turn: string[] = [];
      reqs.forEach((req, i) => {
        const r = results[i];
        const query = (req.params as { query: string }).query;
        const shape = `${req.route}${query} (${r.walk}, side index ${served.size > 0 ? "served" : "not served"}, steps of ${rows})`;
        if (r.stepped !== "same") differ.push(shape);
        // Every page here is 8 rows deep, so a read takes the turn exactly when its walk
        // visits a whole table.
        (r.turn ? turnWalks : otherWalks).add(r.walk.replace(/:.*/, ":"));
        if (r.turn !== wholeTable(r.walk)) turn.push(shape);
        // The bound: a step's rows, each an index entry and the row it names; the page's
        // five bodies; for a district reached through events, the events table once; and
        // the two rows SQLite counts besides.
        const throughEvents = query.includes("district=") && (req.route === "matches" || (req.route === "team_events" && query.includes("district=norcal")));
        const bound = 2 * rows + 5 + (throughEvents ? events : 0) + 2;
        if (r.longestRun > bound) long.push(`${shape}: ${r.longestRun} rows in one run, bound ${bound}`);
        // Rows read: at most twice the single query's (a walk that can end early reads up to
        // as many again as it has read), the events table once for a district reached
        // through events, and one a step. A walk through a district's events reads all of
        // their rows, where the single query may walk the server's order and stop at the
        // page: those are left out here (their figures are in the interfaces text).
        if (r.walk !== "events" && r.steppedRows > 2 * r.singleRows + (throughEvents ? events : 0) + r.steps + 1) more.push(`${shape}: ${r.steppedRows} rows read in ${r.steps} steps, the single query ${r.singleRows}`);
      });
      expect(more, `${more.length} of ${reqs.length} read more rows than the single query and the steps`).toEqual([]);
      expect(differ, `${differ.length} of ${reqs.length} differ`).toEqual([]);
      expect(long, `${long.length} of ${reqs.length} read past the bound`).toEqual([]);
      expect(turn).toEqual([]);
    }
    expect([...turnWalks].sort()).toEqual(["ord", "rid", "sorted:"]);
    expect([...otherWalks].sort()).toEqual(["events", "index:", "side:"]);
    // Each table is far larger than the bound, so a whole-table read in one run would fail it.
    expect(reqs.length).toBeGreaterThan(1500);
  }, 120_000);
});

// A table of `n` matches.
async function matchesOf(n: number): Promise<void> {
  await reset("main");
  const matches = [];
  for (let i = 0; i < n; i++) {
    const k = `2026m${String(i).padStart(5, "0")}`;
    matches.push(row("matches", k, `2026\t${k}`, { year: 2026, key: k, red_score: i % 7, pre_epas: JSON.stringify({ k, pad: "x".repeat(200) }) }, JSON.stringify({ k })));
  }
  await load({ matches });
}

const SORT = list("matches", "metric=red_score&limit=50");
const lookup = (k: string): ReadRequest => ({ route: "match", params: { path: [k], query: "" } });
// The steps of a walk of `n` rows, `rows` a step: one more when it ends on a step's edge,
// to find that it ended.
const stepsOf = (n: number, rows: number) => Math.floor(n / rows) + 1;

describe("what a read keeps", () => {
  beforeAll(() => matchesOf(1200));

  it("is bounded by STEPS.keptBytes whatever the offset: a deep page is found in passes", async () => {
    STEPS.keptBytes = 20_000;
    for (const query of ["metric=pre_epas&offset=1100&limit=40", "metric=key&ascending=true&offset=1000&limit=100", "metric=red_score&offset=1199&limit=1000"]) {
      const r = await both(list("matches", query), 100);
      expect([query, r.stepped]).toEqual([query, r.single]);
      expect(r.maxKeptBytes, query).toBeLessThanOrEqual(20_000);
      expect(r.passes, query).toBeGreaterThan(1);
    }
  });

  it("an offset past the end answers what the single query answers, in one pass", async () => {
    for (const query of ["metric=key&offset=1000000000&limit=1000", "metric=pre_epas&offset=5000", "offset=999999&limit=1"]) {
      const r = await both(list("matches", query), 100);
      expect([query, r.stepped]).toEqual([query, "[]"]);
      expect(r.single).toBe("[]");
    }
  });

  it("the review's four whole-table reads are read in steps: an indexed sort with a filter that rarely holds, at a deep offset, a deep offset with no metric, a JSON sort past 10,000", async () => {
    for (const query of ["week=8&elim=false&metric=year&limit=10", "metric=year&limit=10&offset=1100", "limit=1&offset=999999", "metric=pre_epas&offset=10000"]) {
      const r = await both(list("matches", query), 100);
      expect([query, r.stepped]).toEqual([query, r.single]);
      expect(r.steps, query).toBeGreaterThan(1);
      expect(r.longestRun, query).toBeLessThanOrEqual(2 * 100 + 10 + 2);
    }
  });

  it("a list with no metric walked in the server's order keeps its page alone", async () => {
    const r = await both(list("matches", "offset=900&limit=7"), 100);
    expect(r.stepped).toBe(r.single);
    expect(r.maxKept).toBe(7);
    expect(r.walk).toBe("ord");
  });
});

describe("the row store's queue during a stepped read", () => {
  beforeAll(() => matchesOf(1200));

  it("a lookup sent while the read is under way is answered between two of its steps", async () => {
    const stub = rowStore(env, "main");
    STEPS.rows = 4;
    let step = 0;
    STEPS.observe = (s) => void (step = s);
    const order: string[] = [];
    const sort = stub.read(SORT).then((r) => (order.push(`sort after step ${r.timing.steps}`), r));
    // Sent with the sort: answered at its first turn.
    const early = stub.read(lookup("2026m00001")).then(() => order.push(`early lookup at step ${step}`));
    // Sent once the read has taken three steps.
    await until(() => step >= 3, "the sort's third step");
    const late = stub.read(lookup("2026m00002")).then(() => order.push(`late lookup at step ${step}`));
    const [answer] = await Promise.all([sort, early, late]);
    const steps = stepsOf(1200, 4);
    expect(answer.timing.steps).toBe(steps);
    expect(order[0]).toBe("early lookup at step 1");
    expect(order[1]).toMatch(/^late lookup at step \d+$/);
    const at = Number(order[1].split(" ").at(-1));
    expect(at).toBeGreaterThanOrEqual(3);
    expect(at).toBeLessThan(steps);
    expect(order[2]).toBe(`sort after step ${steps}`);
  });

  it("one stepped read at a time: a second waits its turn while lookups and short lists still go between steps", async () => {
    const stub = rowStore(env, "main");
    STEPS.rows = 10;
    const order: string[] = [];
    let steps = 0;
    STEPS.observe = () => void (steps += 1);
    const first = stub.read(SORT).then((r) => (order.push("first sort"), r));
    await until(() => steps >= 2, "the first sort's second step");
    const second = stub.read(list("matches", "metric=key&limit=10")).then((r) => (order.push("second sort"), r));
    const short = stub.read(list("matches", "year=2026&event=none")).then(() => order.push("short list"));
    const look = stub.read(lookup("2026m00003")).then(() => order.push("lookup"));
    const [a, b] = await Promise.all([first, second, short, look]);
    expect(order.slice(-2)).toEqual(["first sort", "second sort"]);
    expect(order.slice(0, 2).sort()).toEqual(["lookup", "short list"]);
    expect(a.timing.steps).toBe(stepsOf(1200, 10));
    // The second read's first step ran, found more, and read again from the start in its turn.
    expect(b.timing.steps).toBe(stepsOf(1200, 10));
  });

  it("a step that fails fails its read alone; the next write and read run", async () => {
    const stub = rowStore(env, "main");
    STEPS.rows = 50;
    STEPS.observe = (s) => {
      if (s === 5) throw new Error("step 5 failed");
    };
    // Read inside the object, so the failure is seen here rather than crossing the call.
    const failed = await runInDurableObject(stub, (instance) => instance.read(SORT).then(() => "answered", (err: Error) => err.message));
    expect(failed).toBe("step 5 failed");
    STEPS.observe = null;
    const opened = (await stub.publishBegin(BEGIN)) as { publish: number };
    await stub.publishCommit(opened.publish);
    expect((await stub.read(SORT)).timing.steps).toBe(stepsOf(1200, 50));
  });
});

// Two seasons of matches, 1,000 of 2025 and 200 of 2026, and 300 team years.
async function twoSeasons(): Promise<void> {
  await reset("main");
  const matches = [];
  for (let i = 0; i < 1200; i++) {
    const year = i < 1000 ? 2025 : 2026;
    const k = `${year}m${String(i).padStart(5, "0")}`;
    matches.push(row("matches", k, `${year}\t${k}`, { year, key: k, week: i % 4, time: (i * 37) % 1000, red_score: i % 7 }, JSON.stringify({ k })));
  }
  const team_years = [];
  for (let team = 1; team <= 300; team++) {
    const year = team <= 100 ? 2025 : 2026;
    team_years.push(row("team_years", `${team}_${year}`, `${year}\t${team}_${year}`, { team, year, epa: team % 13 }, JSON.stringify({ team, year })));
  }
  await load({ matches, team_years });
}

describe("the turn", () => {
  it("is held by one read at a time: three waiting reads and a held write go in arrival order", async () => {
    await twoSeasons();
    const stub = rowStore(env, "main");
    STEPS.rows = 10;
    turns.most = turns.held;
    let steps = 0;
    STEPS.observe = () => void (steps += 1);
    const opened = (await stub.publishBegin(BEGIN)) as { publish: number };
    const order: string[] = [];
    const sort = (name: string, query: string) => stub.read(list("matches", query)).then((r) => (order.push(name), r));
    const s1 = sort("S1", "metric=key&limit=5");
    await until(() => steps >= 3, "the first sort's third step");
    const s2 = sort("S2", "metric=red_score&limit=5");
    const s3 = sort("S3", "metric=time&limit=5");
    const k = "2025m00000";
    const write = stub
      .publishRows(opened.publish, { table: "matches", upserts: [row("matches", k, `2025\t${k}`, { year: 2025, key: "zzz", week: 0, time: 0, red_score: 0 }, JSON.stringify({ k, written: true }))], deletes: [] })
      .then(() => order.push("W"));
    const s4 = sort("S4", "metric=key&limit=5");
    const [, , , , last] = await Promise.all([s1, s2, s3, write, s4]);
    await stub.publishCommit(opened.publish);
    expect(order).toEqual(["S1", "S2", "S3", "W", "S4"]);
    expect(turns.most).toBe(1);
    // The read sent after the write answers the rows it wrote.
    expect(JSON.parse(last.body)[0]).toEqual({ k, written: true });
  });

  it("is not taken by a list that walks one season: those step beside a whole-table sort and are answered before it", async () => {
    await twoSeasons();
    const stub = rowStore(env, "main");
    STEPS.rows = 10;
    let steps = 0;
    STEPS.observe = () => void (steps += 1);
    const order: string[] = [];
    const sort = stub.read(list("matches", "metric=key&limit=5")).then((r) => (order.push("whole-table sort"), r));
    await until(() => steps >= 3, "the sort's third step");
    const reads = [
      ["season and week", list("matches", "year=2026&week=2")],
      ["season sorted", list("team_years", "year=2026&metric=epa")],
      ["1,000-row page", list("matches", "year=2026&metric=time&limit=1000")],
    ] as const;
    const others = reads.map(([name, req]) => stub.read(req).then((r) => (order.push(name), r)));
    const [whole, ...answers] = await Promise.all([sort, ...others]);
    expect(order.at(-1)).toBe("whole-table sort");
    expect(whole.timing).toMatchObject({ turn: true, walk: "rid" });
    for (const a of answers) {
      expect(a.timing.turn).toBe(false);
      expect(a.timing.walk).toBe("index:year");
      expect(a.timing.steps).toBeGreaterThan(1);
    }
  });
});

describe("writes against a stepped read", () => {
  it("a write sent between steps waits for the read, which answers the rows as they were; lookups still go first", async () => {
    await matchesOf(1200);
    const stub = rowStore(env, "main");
    const before = await both(SORT, ROWS);
    STEPS.rows = 4;
    let step = 0;
    STEPS.observe = (s) => void (step = s);
    const opened = (await stub.publishBegin(BEGIN)) as { publish: number };
    const order: string[] = [];
    const sort = stub.read(SORT).then((r) => (order.push("sort"), r));
    await until(() => step >= 3, "the sort's third step");
    // One row the read has passed and one it has not reach the top of the sort, and one
    // row of the top goes.
    const upserts = ["2026m00000", "2026m01100"].map((k) => row("matches", k, `2026\t${k}`, { year: 2026, key: k, red_score: 99 }, JSON.stringify({ k, s: 99 })));
    const write = stub.publishRows(opened.publish, { table: "matches", upserts, deletes: ["2026m00006"] }).then((r) => (order.push("write"), r));
    const commit = stub.publishCommit(opened.publish).then(() => order.push("commit"));
    // A lookup sent after the write runs before it: the write waits for the read and for
    // every read that arrives while the read runs.
    const look = stub.read(lookup("2026m00003")).then(() => order.push("lookup"));
    // A second stepped read sent while the write is held starts after it.
    const after = stub.read(SORT).then((r) => (order.push("second sort"), r));
    const [answer, , , , second] = await Promise.all([sort, write, commit, look, after]);
    expect(answer.body).toBe(before.single);
    expect(order.indexOf("lookup")).toBeLessThan(order.indexOf("sort"));
    expect(order.slice(order.indexOf("sort"))).toEqual(["sort", "write", "commit", "second sort"]);
    const now = await both(SORT, ROWS);
    expect(now.single).not.toBe(before.single);
    expect(second.body).toBe(now.single);
    expect(JSON.parse(second.body).slice(0, 2)).toEqual([{ k: "2026m00000", s: 99 }, { k: "2026m01100", s: 99 }]);
  });

  it("a batch sent again while the first copy is held (its client timed out) writes its rows once; the tables are exact", async () => {
    await matchesOf(1200);
    const stub = rowStore(env, "main");
    STEPS.rows = 4;
    let step = 0;
    STEPS.observe = (s) => void (step = s);
    const opened = (await stub.publishBegin(BEGIN)) as { publish: number };
    const sort = stub.read(SORT);
    await until(() => step >= 3, "the sort's third step");
    const upserts = ["2026m00010", "2026m00011"].map((k) => row("matches", k, `2026\t${k}`, { year: 2026, key: k, red_score: 50 }, JSON.stringify({ k, s: 50 })));
    upserts.push(row("matches", "2026new", "2026\t2026new", { year: 2026, key: "2026new", red_score: 1 }, JSON.stringify({ k: "2026new" })));
    const batch = { table: "matches", upserts, deletes: ["2026m00020"] };
    const firstCopy = stub.publishRows(opened.publish, batch);
    const secondCopy = stub.publishRows(opened.publish, batch);
    const [, one, two] = await Promise.all([sort, firstCopy, secondCopy]);
    await stub.publishCommit(opened.publish);
    // The first copy, as the runtime counts it: two updates of a row each, a new row with
    // its key's and the schema's three index entries, and a delete (one).
    expect(one).toEqual({ upserted: 3, deleted: 1, rows_written: 2 + 5 + 1 });
    // The second: every row already as sent, the deleted one gone.
    expect(two).toEqual({ upserted: 3, deleted: 0, rows_written: 0 });
    const keys = (await stub.keys("matches", 2026)) as unknown as [string, string][];
    const held = new Map(keys);
    expect(held.size).toBe(1200);
    expect(held.has("2026m00020")).toBe(false);
    for (const u of upserts) expect(held.get(u.k)).toBe(u.h);
  });

  it("the side index's fill (the alarm) waits for a stepped read", async () => {
    await matchesOf(1200);
    const stub = rowStore(env, "main");
    STEPS.rows = 4;
    let step = 0;
    STEPS.observe = (s) => void (step = s);
    const order: string[] = [];
    const sort = stub.read(SORT).then(() => order.push("sort"));
    await until(() => step >= 3, "the sort's third step");
    const alarm = runInDurableObject(stub, (instance) => instance.alarm()).then(() => order.push("alarm"));
    await Promise.all([sort, alarm]);
    expect(order).toEqual(["sort", "alarm"]);
  });
});

describe("rows read", () => {
  it("a whole-table sort read in steps reads its rows once and its page's bodies: fewer than the single query", async () => {
    await matchesOf(1200);
    const figures: string[] = [];
    for (const query of ["metric=key&limit=100", "metric=red_score&ascending=true&limit=1000&offset=150", "metric=key&offset=5000"]) {
      for (const rows of [ROWS, 100, 7]) {
        const r = await both(list("matches", query), rows);
        figures.push(`${query} rows=${rows}: single ${r.singleRows}, stepped ${r.steppedRows} in ${r.steps} steps`);
        expect(r.stepped).toBe(r.single);
        const page = JSON.parse(r.single).length;
        // Each row of the table once, each body of the page once.
        // (and one for the last step's empty read when the walk ends on a step's edge).
        expect(r.steppedRows, figures.at(-1)).toBe(1200 + page + (1200 % rows === 0 ? 1 : 0));
        expect(r.singleRows, figures.at(-1)).toBe(2 * 1200 + page);
      }
    }
    // The row store's own count, on its log line and header, is the same.
    STEPS.rows = 100;
    const read = await rowStore(env, "main").read(list("matches", "metric=key&limit=100"));
    expect(read.timing).toMatchObject({ rows_read: 1200 + 100 + 1, steps: stepsOf(1200, 100) });
  });
});

describe("reads that are not lists", () => {
  beforeAll(() => matchesOf(300));

  it("take the single query, with no steps", async () => {
    const stub = rowStore(env, "main");
    for (const req of [lookup("2026m00001"), lookup("none"), { route: "year", params: { path: ["2026"], query: "" } }]) {
      expect([req, await both(req, ROWS).then((r) => r.stepped)]).toEqual([req, null]);
      expect([req, (await stub.read(req)).timing.steps]).toEqual([req, 0]);
    }
  });
});
