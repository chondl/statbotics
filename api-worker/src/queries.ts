// The query shapes over the row store's schema (interfaces, section 7.1): one per reader
// of the server's src/db_duckdb/main.py the routes use, and the sort values read.
//
// A list is chosen by `rid` first and its stored answers read after: the page's rows are
// picked from the filter and sort columns alone (through the indexes where one serves),
// then each body is read by its primary key, so a sort never carries bodies. With no
// `metric` the order is `ord` (the server's order: seasons ascending, then the key); with
// one, rows without it are left out and ties are ordered by `ord`.
import { parseRequest } from "./params";
import type { Values } from "./params";
import { ROUTES_BY_NAME } from "./routes";
import type { RouteDef } from "./routes";
import { SCHEMA, SIDE_FILTERS } from "./schema";
import { answerNoteworthy, answerUpcoming } from "./site";
import type { NoteworthyParams, UpcomingParams } from "./site";
import type { Meta, ReadRequest } from "./types";

export type Answer = { status: number; body: string };

// The request a public route's read carries: its path parameters as matched and its
// query string as sent.
export type RouteParams = { path: string[]; query: string };
// The sort values of a list's rows (src/sort_values.ts).
export const SORT_VALUES = "sort_values";
export type SortValuesParams = { table: string; metric: string; keys: string[] };

const CA_HALVES = new Set(["norcal", "socal"]);
// No table served by the side index: every filter read from the table itself.
const NONE: ReadonlySet<string> = new Set();
const quote = (name: string) => `"${name.replaceAll('"', '""')}"`;
const detail = (text: string) => JSON.stringify({ detail: text });

// What a filter binds: a boolean as SQLite holds it.
const bound = (v: string | number | boolean): string | number => (typeof v === "boolean" ? (v ? 1 : 0) : v);

class Where {
  readonly clauses: string[] = [];
  readonly params: (string | number)[] = [];

  eq(column: string, value: string | number | boolean | undefined): void {
    if (value === undefined) return;
    this.clauses.push(`${quote(column)} = ?`);
    this.params.push(bound(value));
  }

  add(clause: string, ...params: (string | number)[]): void {
    this.clauses.push(clause);
    this.params.push(...params);
  }

  text(): string {
    return this.clauses.length === 0 ? "" : ` WHERE ${this.clauses.join(" AND ")}`;
  }
}

const asStr = (v: Values[string]) => v as string | undefined;
const asNum = (v: Values[string]) => v as number | undefined;

// `district` on a table with its own district and half columns.
function ownDistrict(w: Where, district: string | undefined): void {
  if (district === undefined) return;
  if (CA_HALVES.has(district)) w.add(`"district" = ? AND "ca_half" = ?`, "ca", district);
  else w.eq("district", district);
}

// The events of a district (and season): the filter of a table that reaches `district`
// through the row's event.
function districtEvents(district: string, year: number | undefined): Where {
  const inner = new Where();
  if (CA_HALVES.has(district)) inner.add(`"district" = ? AND "ca_half" = ?`, "ca", district);
  else inner.eq("district", district);
  inner.eq("year", year);
  return inner;
}

// `district` through the row's event, for a table without the column it needs.
function districtThroughEvents(w: Where, district: string, year: number | undefined): void {
  const inner = districtEvents(district, year);
  w.add(`"event" IN (SELECT k FROM "events"${inner.text()})`, ...inner.params);
}

// The query of the events a list's `district` reaches its rows through, in key order, or
// null when the list's table holds the district itself (as `filters` decides).
export function eventsOfDistrict(def: RouteDef, v: Values): { sql: string; params: (string | number)[] } | null {
  const district = asStr(v.district);
  if (district === undefined) return null;
  if (def.name !== "matches" && !(def.name === "team_events" && CA_HALVES.has(district))) return null;
  const inner = districtEvents(district, asNum(v.year));
  return { sql: `SELECT k FROM "events"${inner.text()} ORDER BY k`, params: inner.params };
}

function filters(def: RouteDef, v: Values): Where {
  const w = new Where();
  const district = asStr(v.district);
  switch (def.name) {
    case "teams":
      for (const c of ["country", "state"]) w.eq(c, asStr(v[c]));
      ownDistrict(w, district);
      w.eq("active", v.active as boolean | undefined);
      break;
    case "team_years":
      for (const c of ["team", "year", "country", "state"]) w.eq(c, v[c] as string | number | undefined);
      ownDistrict(w, district);
      break;
    case "events":
      for (const c of ["year", "country", "state"]) w.eq(c, v[c] as string | number | undefined);
      ownDistrict(w, district);
      for (const c of ["type", "week"]) w.eq(c, v[c] as string | number | undefined);
      break;
    case "team_events":
      for (const c of ["team", "year", "event", "country", "state"]) w.eq(c, v[c] as string | number | undefined);
      if (district !== undefined && CA_HALVES.has(district)) districtThroughEvents(w, district, asNum(v.year));
      else w.eq("district", district);
      for (const c of ["type", "week"]) w.eq(c, v[c] as string | number | undefined);
      break;
    case "matches":
      for (const c of ["year", "event", "week"]) w.eq(c, v[c] as string | number | undefined);
      w.eq("elim", v.elim as boolean | undefined);
      if (district !== undefined) districtThroughEvents(w, district, asNum(v.year));
      if (v.team !== undefined) {
        const sides = ["red_1", "red_2", "red_3", "blue_1", "blue_2", "blue_3"];
        w.add(`(${sides.map((c) => `${quote(c)} = ?`).join(" OR ")})`, ...sides.map(() => v.team as number));
      }
      break;
    case "years":
      break;
  }
  return w;
}

// The SQL value a list is sorted by for `metric`, or the server's 400 when the metric is
// no column of the table. `year` holds its metrics in `cols`.
function sortValueSql(table: string, metric: string): string | Answer {
  if (!SCHEMA.tables[table].columns.some(([c]) => c === metric)) {
    return { status: 400, body: detail(`metric ${metric} is not a column of ${SCHEMA.tables[table].tablename}`) };
  }
  return table === "year" && metric !== "year" ? `json_extract("cols", '$."${metric}"')` : quote(metric);
}

// The filter a list page is found through in the side index (schema.ts SIDE_FILTERS), or
// null: none when the side index does not yet serve the table, and none when the request
// holds a filter an index of the schema serves (a team or an event of a table indexed by
// it). Of several, the first in SIDE_FILTERS's order, the most selective.
export function sideFilter(def: RouteDef, v: Values, served: ReadonlySet<string>): { col: string; val: string | number } | null {
  const own = SIDE_FILTERS[def.table];
  if (own === undefined || !served.has(def.table)) return null;
  for (const p of ["team", "event"]) if (v[p] !== undefined && !(p in own)) return null;
  for (const col of Object.keys(own)) {
    const val = v[col];
    if (val === undefined) continue;
    if (col === "district" && CA_HALVES.has(val as string)) {
      // A half of California: `district` "ca" where the table holds its half, else (through
      // the row's event) not a filter of the side index.
      if (def.name === "team_events") continue;
      return { col, val: "ca" };
    }
    return { col, val: bound(val as string | number | boolean) };
  }
  return null;
}

// One list page's parts: its table, the filter clauses and their values, the sort value and
// direction (none with no `metric`), the limit and offset, and the side filter it is found
// through (null for none). `listSql` makes the page's one query of them, and a whole-table
// sort (stepped.ts) its steps.
export type PageParts = {
  table: string;
  clauses: string[];
  params: (string | number)[];
  metric: string | undefined;
  sortValue: string;
  direction: "" | "ASC" | "DESC";
  limit: number;
  offset: number;
  side: { col: string; val: string | number } | null;
};

export function pageParts(def: RouteDef, v: Values, served: ReadonlySet<string> = NONE): PageParts | Answer {
  const table = def.table;
  const w = filters(def, v);
  const side = sideFilter(def, v, served);
  const metric = asStr(v.metric);
  let sortValue = "NULL";
  let direction: PageParts["direction"] = "";
  if (metric !== undefined) {
    const value = sortValueSql(table, metric);
    if (typeof value !== "string") return value;
    sortValue = value;
    w.add(`${sortValue} IS NOT NULL`);
    direction = v.ascending === true ? "ASC" : "DESC";
  }
  const limit = v.limit === undefined ? 1000 : (v.limit as number);
  const offset = v.offset === undefined ? 0 : (v.offset as number);
  return { table, clauses: w.clauses, params: w.params, metric, sortValue, direction, limit, offset, side };
}

// The SQL of one list page: the page's rows by rid, then their bodies by primary key. With a
// side filter, the page's rows are read from the side index's entries of that filter.
export function listSql(def: RouteDef, v: Values, served: ReadonlySet<string> = NONE): { sql: string; params: (string | number)[] } | Answer {
  const parts = pageParts(def, v, served);
  if ("status" in parts) return parts;
  const { table, metric, sortValue, direction, limit, offset, side } = parts;
  const w = new Where();
  w.clauses.push(...parts.clauses);
  w.params.push(...parts.params);
  const order = metric === undefined ? "ord" : `sv ${direction}, ord`;
  let from = quote(table);
  let where = w.text();
  let params = w.params;
  if (side !== null) {
    const s = new Where();
    s.add("s.tbl = ? AND s.col = ? AND s.val = ?", table, side.col, side.val);
    if (SCHEMA.tables[table].seasonal && v.year !== undefined) s.add("s.yr = ?", v.year as number);
    // CROSS JOIN keeps the side index first: SQLite never reorders it.
    from = `side_index AS s CROSS JOIN ${quote(table)} AS t ON t.rid = s.rid`;
    where = ` WHERE ${[...s.clauses, ...w.clauses].join(" AND ")}`;
    params = [...s.params, ...w.params];
  }
  const page =
    `SELECT ${side === null ? "rid" : "t.rid"} AS rid, ${sortValue} AS sv, ord FROM ${from}${where} ` + `ORDER BY ${order} LIMIT ? OFFSET ?`;
  const outerOrder = metric === undefined ? "p.ord" : `p.sv ${direction}, p.ord`;
  return {
    sql: `SELECT r.body AS body FROM (${page}) AS p JOIN ${quote(table)} AS r ON r.rid = p.rid ORDER BY ${outerOrder}`,
    params: [...params, limit, offset],
  };
}

function list(sql: SqlStorage, def: RouteDef, v: Values, served: ReadonlySet<string>): Answer {
  const q = listSql(def, v, served);
  if ("status" in q) return q;
  const bodies = sql.exec<{ body: string }>(q.sql, ...q.params).toArray();
  return { status: 200, body: `[${bodies.map((r) => r.body).join(",")}]` };
}

// The one-row routes: each row's key `k` is its model's pk(), and the server's 404 body.
const ONE: Record<string, (v: Values) => { k: string; missing: string }> = {
  year: (v) => ({ k: String(v.year), missing: `Year ${v.year} not found` }),
  team: (v) => ({ k: String(v.team), missing: `Team ${v.team} not found` }),
  team_year: (v) => ({ k: `${v.team}_${v.year}`, missing: `Team year ${v.team} ${v.year} not found` }),
  event: (v) => ({ k: String(v.event), missing: `Event ${v.event} not found` }),
  team_event: (v) => ({ k: `${v.team}_${v.event}`, missing: `Team event ${v.team} ${v.event} not found` }),
  match: (v) => ({ k: String(v.match), missing: `Match ${v.match} not found` }),
};

function byKey(sql: SqlStorage, table: string, k: string): string | null {
  const rows = sql.exec<{ body: string }>(`SELECT body FROM ${quote(table)} WHERE k = ?`, k).toArray();
  return rows.length === 0 ? null : rows[0].body;
}

function one(sql: SqlStorage, def: RouteDef, v: Values): Answer {
  const { k, missing } = ONE[def.name](v);
  const body = byKey(sql, def.table, k);
  return body === null ? { status: 404, body: detail(missing) } : { status: 200, body };
}

function site(sql: SqlStorage, def: RouteDef, v: Values, meta: Meta, nowMs: number): Answer {
  const scope = {
    country: asStr(v.country),
    state: asStr(v.state),
    district: asStr(v.district),
    elim: v.elim as "qual" | "elim" | undefined,
  };
  if (def.name === "upcoming") {
    const p: UpcomingParams = {
      ...scope,
      minutes: v.minutes as number,
      limit: v.limit as number,
      metric: v.metric as UpcomingParams["metric"],
    };
    return answerUpcoming(sql, p, meta, nowMs);
  }
  const p: NoteworthyParams = { ...scope, week: asNum(v.week) };
  // The season is read as a number, as before integers past 2^53 became bigints (params.ts).
  return answerNoteworthy(sql, Number(v.year), p, meta);
}

// The sort values of a list's rows by key (the live comparison's `sortValueOf`,
// src/sort_values.ts): `{"values": {k: value}}`, a key the table does not hold left out.
function sortValues(sql: SqlStorage, table: string, metric: string, keys: string[]): Answer {
  const value = sortValueSql(table, metric);
  if (typeof value !== "string") return value;
  const values: Record<string, unknown> = {};
  if (keys.length > 0) {
    const rows = sql
      .exec<{ k: string; v: string | number | null }>(
        `SELECT k, ${value} AS v FROM ${quote(table)} WHERE k IN (${keys.map(() => "?").join(", ")})`,
        ...keys,
      )
      .toArray();
    for (const r of rows) values[r.k] = r.v;
  }
  return { status: 200, body: JSON.stringify({ values }) };
}

// The most rows a read's answer may hold: a list page's limit (1,000 when none is given),
// 0 for any other read and for a request the route refuses.
export function pageRows(req: ReadRequest, meta: Meta): number {
  const def = ROUTES_BY_NAME[req.route];
  if (def === undefined || def.kind !== "list" || meta.curr_year === null) return 0;
  const { path, query } = req.params as RouteParams;
  const parsed = parseRequest(def.path, path, def.query, query, meta.curr_year);
  if (!parsed.ok) return 0;
  return parsed.values.limit === undefined ? 1000 : (parsed.values.limit as number);
}

// One read of the row store: a public route's request, or the sort values read.
// A public route's list request as parsed: its route and values, or null for any other read
// (the sort values read, a route of another kind, a request the route refuses).
export function parsedList(req: ReadRequest, meta: Meta): { def: RouteDef; values: Values } | null {
  const def = ROUTES_BY_NAME[req.route];
  if (def === undefined || def.kind !== "list" || meta.curr_year === null) return null;
  const { path, query } = req.params as RouteParams;
  const parsed = parseRequest(def.path, path, def.query, query, meta.curr_year);
  return parsed.ok ? { def, values: parsed.values } : null;
}

export function answerRead(sql: SqlStorage, req: ReadRequest, meta: Meta, nowMs: number, served: ReadonlySet<string> = NONE): Answer {
  if (req.route === SORT_VALUES) {
    const { table, metric, keys } = req.params as SortValuesParams;
    return sortValues(sql, table, metric, keys);
  }
  const def = ROUTES_BY_NAME[req.route];
  if (def === undefined) throw new Error(`no route named ${req.route}`);
  if (meta.curr_year === null) throw new Error("the row store holds no curr_year: no publish has been committed");
  const { path, query } = req.params as RouteParams;
  const parsed = parseRequest(def.path, path, def.query, query, meta.curr_year);
  if (!parsed.ok) return { status: parsed.status, body: parsed.body };
  if (def.kind === "one") return one(sql, def, parsed.values);
  if (def.kind === "list") return list(sql, def, parsed.values, served);
  return site(sql, def, parsed.values, meta, nowMs);
}
