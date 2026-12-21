// List reads in steps (option (e1) of the whole-table sorts findings,
// docs/superpowers/plans/2026-12-17-server-on-cloudflare-whole-table-sorts.md).
//
// The row store runs one call at a time, so a call queued behind a read that visits a whole
// table (about 20 s cold for the matches) used to wait for all of it. Every list read is
// now read along a walk: the rows its narrowest filter reaches, in an order an index of
// the schema (or the table, or the side index) holds, STEPS.rows visited at a time, each
// step one query. Before each step after the first the row store lets the calls queued
// behind the read run (row_store.ts). So no read visits more than one step's rows, plus its
// page's bodies, between two turns of the queue, whatever its filters, sort and offset.
//
// The answer is the single query's bytes (queries.ts `listSql`). Each step evaluates the
// request's whole filter on the rows it visits (`ok`); the rows that pass are merged by
// SQLite's order of values (`compareValues`), ties by `ord` (unique for the pipeline's
// rows), then `rid`. What a read holds between steps is bounded: at most `offset + limit`
// rows (rid, `ord`, sort value) and at most STEPS.keptBytes of them for a read that takes
// the turn, STEPS.otherKeptBytes for any other. A deeper page is found in passes, each keeping the
// next window of the order after the last one's end. A list with no `metric` walked in
// `ord`'s order holds nothing but its page: its rows come in the answer's order, so it
// counts the offset's rows and keeps the page's.
//
// Integers come out of the object's SQL interface as JavaScript numbers, so two integers
// past 2^53 that differ by less than their spacing compare equal here though SQLite orders
// them: no column the pipeline writes holds such a value (every value goes through JSON),
// and the years' JSON holds none.
import { eventsOfDistrict, pageParts, parsedList } from "./queries";
import { SCHEMA } from "./schema";
import type { Meta, ReadRequest } from "./types";

// The rows one step visits (about 1,700 leaf pages of the matches, cold about 0.2 s at
// Cloudflare by the findings' per-page cost); the most bytes a read keeps between steps
// (rid, `ord` and sort value of each kept row, as counted by `entryBytes`); and an observer
// the suite sets to see the steps.
// A read that does not take the turn (`takesTurn`) has a window of at most `otherWindow`
// rows and keeps at most `otherKeptBytes`.
export const STEPS: { rows: number; keptBytes: number; otherWindow: number; otherKeptBytes: number; observe: ((step: number) => void) | null } = {
  rows: 2000,
  keptBytes: 16 * 1024 * 1024,
  otherWindow: 2000,
  otherKeptBytes: 4 * 1024 * 1024,
  observe: null,
};

// The walks that visit a whole table.
export const wholeTable = (walk: string): boolean => walk === "rid" || walk === "ord" || walk.startsWith("sorted:");

// Whether a stepped read takes the turn (one at a time, row_store.ts): one that walks a
// whole table, or whose window (`offset + limit`) is deeper than STEPS.otherWindow (2,000
// rows). Any other walks one event, team, season, side index value or district's events,
// keeps at most 2,000 rows and STEPS.otherKeptBytes, and steps beside the turn's holder.
export function takesTurn(plan: ListPlan): boolean {
  return wholeTable(plan.walk.name) || plan.offset + plan.limit > STEPS.otherWindow;
}

const quote = (name: string) => `"${name.replaceAll('"', '""')}"`;
type SqlVal = string | number;

// A walk: the rows of `from` that `where` selects, in the order of `keys` (ascending, or
// all descending), read by keyset: each step the next STEPS.rows rows after the last
// step's keys. `monotone` says what the order follows: "ord" for the server's order, "sv"
// for the sort value, null for neither.
export type Walk = {
  name: string;
  from: string;
  where: string[];
  params: SqlVal[];
  keys: string[];
  desc: boolean;
  monotone: "ord" | "sv" | null;
};

export type ListPlan = {
  table: string;
  metric: string | undefined;
  sortValue: string;
  direction: "" | "ASC" | "DESC";
  limit: number;
  offset: number;
  // The request's filter as one expression, with its values; a district reached through
  // the row's event is left out of it and checked against `districtEvents`, read once.
  ok: string;
  okParams: SqlVal[];
  districtEvents: { sql: string; params: SqlVal[] } | null;
  // The walk, or (`events`) the walks through each of the district's events in turn.
  walk: Walk | { name: string; events: true; each: (event: string) => Walk };
};

// A sort by a column a filter fixes (`year=2020&metric=year`): every row it keeps has the
// same value, so its order is `ord`'s alone, as a list with no metric.
function fixed(parts: { metric: string | undefined; clauses: string[] }): boolean {
  return parts.metric !== undefined && parts.clauses.includes(`${quote(parts.metric)} = ?`);
}

// The plan of a list read, or null for any other read and for a request the route refuses
// (both answered by `answerRead`).
export function listPlan(req: ReadRequest, meta: Meta, served: ReadonlySet<string>): ListPlan | null {
  const list = parsedList(req, meta);
  if (list === null) return null;
  const { def, values: v } = list;
  const parts = pageParts(def, v, served);
  if ("status" in parts) return null;
  const table = def.table;
  const t = `${quote(table)} AS t`;
  const leading = new Set(SCHEMA.tables[table].indexes.map((i) => i[0]));
  const byOrd = (name: string, where: string[], params: SqlVal[]): Walk => ({ name, from: t, where, params, keys: ["t.ord", "t.rid"], desc: false, monotone: "ord" });
  let okParts = parts;
  let walk: ListPlan["walk"];
  const events = eventsOfDistrict(def, v);
  if (events !== null) {
    // The district is checked against its events, read once, not by the filter of each
    // step (whose subquery would read the events again at every step).
    const rest = { ...v };
    delete rest.district;
    const without = pageParts(def, rest, served);
    if ("status" in without) return null;
    okParts = without;
  }
  if (v.event !== undefined && leading.has("event")) walk = byOrd("index:event", [`t."event" = ?`], [v.event as string]);
  else if (v.team !== undefined && leading.has("team")) walk = byOrd("index:team", [`t."team" = ?`], [v.team as number]);
  else if (parts.side !== null) {
    const where = ["s.tbl = ?", "s.col = ?", "s.val = ?"];
    const params: SqlVal[] = [table, parts.side.col, parts.side.val];
    // The keys are what follows the fixed part of the side index's key, so each step is
    // one range of it.
    let keys = ["s.yr", "s.rid"];
    if (SCHEMA.tables[table].seasonal && v.year !== undefined) {
      where.push("s.yr = ?");
      params.push(v.year as number);
      keys = ["s.rid"];
    }
    walk = { name: `side:${parts.side.col}`, from: `side_index AS s CROSS JOIN ${t} ON t.rid = s.rid`, where, params, keys, desc: false, monotone: null };
  } else if (events !== null) walk = { name: "events", events: true, each: (event) => byOrd("index:event", [`t."event" = ?`], [event]) };
  else if (v.year !== undefined && leading.has("year")) walk = byOrd("index:year", [`t."year" = ?`], [v.year as number]);
  else if (parts.metric === undefined || fixed(parts)) walk = byOrd("ord", [], []);
  else if (leading.has(parts.metric)) {
    const m = `t.${quote(parts.metric)}`;
    walk = { name: `sorted:${parts.metric}`, from: t, where: [`${m} IS NOT NULL`], params: [], keys: [m, "t.ord", "t.rid"], desc: parts.direction === "DESC", monotone: "sv" };
  } else walk = { name: "rid", from: t, where: [], params: [], keys: ["t.rid"], desc: false, monotone: null };
  return {
    table,
    metric: fixed(parts) ? undefined : parts.metric,
    sortValue: parts.sortValue,
    direction: parts.direction,
    limit: parts.limit,
    offset: parts.offset,
    ok: okParts.clauses.length === 0 ? "1" : okParts.clauses.join(" AND "),
    okParams: okParts.params,
    districtEvents: events,
    walk,
  };
}

type Visited = { rid: number; ord: string; sv: SqlStorageValue; ok: number; keys: SqlVal[] };
type Kept = { rid: number; ord: string; sv: SqlStorageValue };

// SQLite's class order of values: NULL, then numbers, then text, then blobs.
function classOf(v: SqlStorageValue): number {
  if (v === null) return 0;
  if (typeof v === "number" || typeof v === "bigint") return 1;
  if (typeof v === "string") return 2;
  return 3;
}

// A UTF-16 code unit mapped so that units compare as code points do (and so as SQLite's
// BINARY collation compares UTF-8 bytes): surrogates above U+E000..U+FFFF.
const unit = (u: number) => (u >= 0xe000 ? u - 0x800 : u >= 0xd800 ? u + 0x2000 : u);

function compareText(a: string, b: string): number {
  const n = Math.min(a.length, b.length);
  for (let i = 0; i < n; i++) {
    const x = a.charCodeAt(i);
    const y = b.charCodeAt(i);
    if (x !== y) return unit(x) - unit(y);
  }
  return a.length - b.length;
}

function compareBytes(a: ArrayBuffer, b: ArrayBuffer): number {
  const x = new Uint8Array(a);
  const y = new Uint8Array(b);
  const n = Math.min(x.length, y.length);
  for (let i = 0; i < n; i++) if (x[i] !== y[i]) return x[i] - y[i];
  return x.length - y.length;
}

// Two values in SQLite's order (ORDER BY with the BINARY collation).
export function compareValues(a: SqlStorageValue, b: SqlStorageValue): number {
  const ca = classOf(a);
  const cb = classOf(b);
  if (ca !== cb) return ca - cb;
  if (ca === 0) return 0;
  if (ca === 1) return a! < b! ? -1 : a! > b! ? 1 : 0;
  if (ca === 2) return compareText(a as string, b as string);
  return compareBytes(a as ArrayBuffer, b as ArrayBuffer);
}

// What a kept row counts against STEPS.keptBytes: its text at two bytes a unit, and a
// fixed share for the object and its number.
export function entryBytes(e: Kept): number {
  return 64 + 2 * e.ord.length + (typeof e.sv === "string" ? 2 * e.sv.length : e.sv instanceof ArrayBuffer ? e.sv.byteLength : 16);
}

// The steps of a walk (or of the walks through a district's events), each at most `rows`
// visited rows.
class Walker {
  private walks: Walk[] | null = null;
  private events: Set<string> | null = null;
  private at = 0;
  private after: SqlVal[] | null = null;
  done = false;

  constructor(
    private readonly sql: SqlStorage,
    private readonly plan: ListPlan,
  ) {}

  private sqlOf(w: Walk, first: boolean): string {
    const dir = w.desc ? " DESC" : "";
    const where = [...w.where];
    if (!first) where.push(`(${w.keys.join(", ")}) ${w.desc ? "<" : ">"} (${w.keys.map(() => "?").join(", ")})`);
    const keys = w.keys.map((k, i) => `${k} AS k${i}`).join(", ");
    const event = this.events === null ? "" : `t."event" AS event, `;
    return (
      `SELECT t.rid AS rid, t.ord AS ord, ${this.plan.sortValue} AS sv, ${event}CASE WHEN ${this.plan.ok} THEN 1 ELSE 0 END AS ok, ${keys} ` +
      `FROM ${w.from}${where.length === 0 ? "" : ` WHERE ${where.join(" AND ")}`} ORDER BY ${w.keys.map((k) => k + dir).join(", ")} LIMIT ?`
    );
  }

  step(rows: number): Visited[] {
    if (this.walks === null) {
      const p = this.plan.walk;
      const d = this.plan.districtEvents;
      if (d !== null) this.events = new Set(this.sql.exec<{ k: string }>(d.sql, ...d.params).toArray().map((r) => r.k));
      if ("events" in p) {
        if (this.events === null) throw new Error("a walk through events with no district");
        this.walks = [...this.events].map((k) => p.each(k));
      } else this.walks = [p];
    }
    const out: Visited[] = [];
    while (out.length < rows && this.at < this.walks.length) {
      const w = this.walks[this.at];
      const first = this.after === null;
      const want = rows - out.length;
      const bindings: SqlVal[] = [...this.plan.okParams, ...w.params];
      if (this.after !== null) bindings.push(...this.after);
      bindings.push(want);
      const got = this.sql.exec<Record<string, SqlStorageValue>>(this.sqlOf(w, first), ...bindings).toArray();
      for (const r of got) {
        const ok = r.ok === 1 && (this.events === null || this.events.has(r.event as string)) ? 1 : 0;
        out.push({ rid: r.rid as number, ord: r.ord as string, sv: r.sv, ok, keys: w.keys.map((_k, i) => r[`k${i}`] as SqlVal) });
      }
      if (got.length < want) {
        // The walk ended inside this step: the next one, from its start.
        this.at += 1;
        this.after = null;
      } else this.after = out[out.length - 1].keys;
    }
    if (this.at >= this.walks.length) this.done = true;
    return out;
  }
}

export type ListAnswer = { body: string; steps: number; passes: number; maxKept: number; maxKeptBytes: number; walk: string };

// A list read's answer, a step at a time: each `yield` is a point between two steps where
// the row store may let queued calls run; the first step runs before the first yield.
export function* readList(sql: SqlStorage, plan: ListPlan): Generator<number, ListAnswer, void> {
  const sign = plan.direction === "ASC" || plan.direction === "" ? 1 : -1;
  // The answer's order; `rid` last, so a pass's edge is exact even if two rows share `ord`
  // (which the pipeline's keys never do, and which SQLite would order as it found them).
  const order = (a: Kept, b: Kept) => sign * compareValues(a.sv, b.sv) || compareText(a.ord, b.ord) || a.rid - b.rid;
  const keptBytes = takesTurn(plan) ? STEPS.keptBytes : STEPS.otherKeptBytes;
  let steps = 0;
  let passes = 0;
  let maxKept = 0;
  let maxKeptBytes = 0;
  const page: Kept[] = [];
  const monotone = "events" in plan.walk ? null : plan.walk.monotone;
  const counting = plan.metric === undefined && monotone === "ord";
  const pageEnd = plan.offset + plan.limit;
  // A walk that can end early asks first only as many rows as the page could need, then as
  // many again as it has read, up to STEPS.rows: it reads at most about twice the rows the
  // single query would. Any other walk reads every row it reaches, STEPS.rows a step.
  let visitedSoFar = 0;
  const stepRows = (early: boolean) => (early ? Math.min(STEPS.rows, Math.max(pageEnd, visitedSoFar)) : STEPS.rows);

  if (counting) {
    // Rows come in the answer's order: count the offset's, keep the page's.
    const walker = new Walker(sql, plan);
    let rank = 0;
    passes = 1;
    while (!walker.done && page.length < plan.limit) {
      if (steps > 0) yield steps;
      const visited = walker.step(stepRows(true));
      visitedSoFar += visited.length;
      steps += 1;
      for (const r of visited) {
        if (r.ok !== 1) continue;
        if (rank >= plan.offset && page.length < plan.limit) page.push(r);
        rank += 1;
      }
      maxKept = Math.max(maxKept, page.length);
      if (STEPS.observe !== null) STEPS.observe(steps);
    }
  } else {
    // Passes: each keeps the best rows after the last pass's window, as many as the page
    // still needs and its kept bytes allow.
    let skipped = 0;
    let after: Kept | null = null;
    for (;;) {
      passes += 1;
      const walker = new Walker(sql, plan);
      let kept: Kept[] = [];
      let cap = pageEnd - skipped;
      let matched = 0;
      let complete = true;
      while (!walker.done) {
        if (steps > 0) yield steps;
        const visited = walker.step(stepRows(monotone === "sv"));
        visitedSoFar += visited.length;
        steps += 1;
        // Each passing row made a kept row once; the merge keeps those objects.
        const fresh: Kept[] = visited
          .filter((r) => r.ok === 1 && (after === null || order(r, after) > 0))
          .map((r) => ({ rid: r.rid, ord: r.ord, sv: r.sv }))
          .sort(order);
        matched += fresh.length;
        // The kept rows and the step's, merged; the first `cap` that fit the bytes.
        const merged: Kept[] = [];
        let bytes = 0;
        let i = 0;
        let j = 0;
        while (merged.length < cap && (i < kept.length || j < fresh.length)) {
          const takeKept = j === fresh.length || (i < kept.length && order(kept[i], fresh[j]) <= 0);
          const next = takeKept ? kept[i] : fresh[j];
          const b = entryBytes(next);
          if (merged.length > 0 && bytes + b > keptBytes) {
            // The bytes are spent: this pass's window ends here. The rows kept are still
            // the best so many of every row seen, and no later row may enter past them.
            cap = merged.length;
            break;
          }
          if (takeKept) i += 1;
          else j += 1;
          merged.push(next);
          bytes += b;
        }
        kept = merged;
        maxKept = Math.max(maxKept, kept.length);
        maxKeptBytes = Math.max(maxKeptBytes, bytes);
        if (STEPS.observe !== null) STEPS.observe(steps);
        // A walk in the sort value's order ends once its rows can no longer enter: walked
        // ascending its order is the answer's (value, then `ord`), so once past the last
        // kept row; walked descending, `ord` runs backwards within a value, so once past
        // the last kept row's value.
        const last = visited.at(-1);
        if (monotone === "sv" && last !== undefined && kept.length >= cap && !walker.done) {
          const tail = kept[kept.length - 1];
          const past = sign > 0 ? order(last, tail) >= 0 : sign * compareValues(last.sv, tail.sv) > 0;
          if (past) {
            complete = false;
            break;
          }
        }
      }
      // The window holds the ranks skipped .. skipped + kept.length.
      for (let r = Math.max(plan.offset, skipped); r < Math.min(pageEnd, skipped + kept.length); r++) page.push(kept[r - skipped]);
      if (skipped + kept.length >= pageEnd) break;
      if (complete && kept.length === matched) break;
      if (kept.length === 0) break;
      skipped += kept.length;
      after = kept[kept.length - 1];
    }
  }
  const table = quote(plan.table);
  // The page's bodies, each by its rid: one row read each.
  const bodies = page.map((r) => sql.exec<{ body: string }>(`SELECT body FROM ${table} WHERE rid = ?`, r.rid).one().body);
  const name = plan.walk.name;
  return { body: `[${bodies.join(",")}]`, steps, passes, maxKept, maxKeptBytes, walk: name };
}
