// The query shapes over the row store's schema (interfaces, section 7.1): one per reader
// of the server's src/db_duckdb/main.py the routes use, and the two probe reads.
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
import { SCHEMA } from "./schema";
import { answerNoteworthy, answerUpcoming } from "./site";
import type { NoteworthyParams, UpcomingParams } from "./site";
import type { Meta, ReadRequest } from "./types";

export type Answer = { status: number; body: string };

// The request a public route's read carries: its path parameters as matched and its
// query string as sent.
export type RouteParams = { path: string[]; query: string };
// The probe reads (interfaces 7.6 and 7.7): one team year by key (the row 254 of
// `probe_year` when no key is given), and the bulk page of `probe_year`'s matches.
export const PROBE_LOOKUP = "probe_lookup";
export const PROBE_PAGE = "probe_page";
// The sort values of a list's rows (src/sort_values.ts).
export const SORT_VALUES = "sort_values";
export type SortValuesParams = { table: string; metric: string; keys: string[] };

const CA_HALVES = new Set(["norcal", "socal"]);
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

// `district` through the row's event, for a table without the column it needs.
function districtThroughEvents(w: Where, district: string, year: number | undefined): void {
  const inner = new Where();
  if (CA_HALVES.has(district)) inner.add(`"district" = ? AND "ca_half" = ?`, "ca", district);
  else inner.eq("district", district);
  inner.eq("year", year);
  w.add(`"event" IN (SELECT k FROM "events"${inner.text()})`, ...inner.params);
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

// The SQL of one list page: the page's rows by rid, then their bodies by primary key.
export function listSql(def: RouteDef, v: Values): { sql: string; params: (string | number)[] } | Answer {
  const table = def.table;
  const w = filters(def, v);
  const metric = asStr(v.metric);
  let sortValue = "NULL";
  let direction = "";
  if (metric !== undefined) {
    const value = sortValueSql(table, metric);
    if (typeof value !== "string") return value;
    sortValue = value;
    w.add(`${sortValue} IS NOT NULL`);
    direction = v.ascending === true ? "ASC" : "DESC";
  }
  const order = metric === undefined ? "ord" : `sv ${direction}, ord`;
  const limit = v.limit === undefined ? 1000 : (v.limit as number);
  const offset = v.offset === undefined ? 0 : (v.offset as number);
  const page =
    `SELECT rid, ${sortValue} AS sv, ord FROM ${quote(table)}${w.text()} ` + `ORDER BY ${order} LIMIT ? OFFSET ?`;
  const outerOrder = metric === undefined ? "p.ord" : `p.sv ${direction}, p.ord`;
  return {
    sql: `SELECT r.body AS body FROM (${page}) AS p JOIN ${quote(table)} AS r ON r.rid = p.rid ORDER BY ${outerOrder}`,
    params: [...w.params, limit, offset],
  };
}

function list(sql: SqlStorage, def: RouteDef, v: Values): Answer {
  const q = listSql(def, v);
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
  return answerNoteworthy(sql, v.year as number, p, meta);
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

function probeYear(meta: Meta): number {
  if (meta.probe_year === null) throw new Error("the row store holds no probe_year: no publish has been committed");
  return meta.probe_year;
}

// One read of the row store: a public route's request, or a probe read.
export function answerRead(sql: SqlStorage, req: ReadRequest, meta: Meta, nowMs: number): Answer {
  if (req.route === PROBE_LOOKUP) {
    const k = typeof req.params.k === "string" ? req.params.k : `254_${probeYear(meta)}`;
    const body = byKey(sql, "team_years", k);
    return body === null ? { status: 404, body: detail(`Team year ${k} not found`) } : { status: 200, body };
  }
  if (req.route === PROBE_PAGE) {
    return list(sql, ROUTES_BY_NAME.matches, { year: probeYear(meta), limit: 1000 });
  }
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
  if (def.kind === "list") return list(sql, def, parsed.values);
  return site(sql, def, parsed.values, meta, nowMs);
}
