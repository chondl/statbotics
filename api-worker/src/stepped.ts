// Whole-table sorts read in steps (option (e1) of the whole-table sorts findings,
// docs/superpowers/plans/2026-12-17-server-on-cloudflare-whole-table-sorts.md).
//
// A list sorted by `metric` that no filter narrows makes SQLite read every row of its table
// (its plan is `SCAN <table>`), about 20 s cold for the matches. The row store runs one call
// at a time, so every call behind such a read used to wait for all of it. A stepped read
// reads the table by ranges of `rid` instead, STEPS.rids at a time; each step keeps the best
// `offset + limit` rows so far, and before each step the read lets the calls queued behind it
// run (an await of a timer, which opens the object's input gate). The answer is the same
// bytes as the single query's: each step's rows come in SQLite's own order, the kept rows are
// merged by SQLite's order of values (`compareValues`), ties by `ord`, which is unique.
//
// Writes do not land between steps: the row store holds every write call while a stepped
// read is under way, and a stepped read waits to start while a write is held
// (row_store.ts, `writeTurn`). So a stepped answer is the table at one moment, between two
// write calls, as the single query's is.
import { pageParts, parsedList } from "./queries";
import { SCHEMA } from "./schema";
import type { Meta, ReadRequest } from "./types";

// The rids one step reads (about 1,700 leaf pages of the matches, cold about 0.2 s at
// Cloudflare by the findings' per-page cost), and an observer the suite sets to see the steps.
export const STEPS: { rids: number; observe: ((step: number) => void) | null } = { rids: 2000, observe: null };

// A sort by a JSON column keeps its values (up to about 4 KB each) in the object's memory
// while it reads; past this many kept rows the single query answers it instead, as before.
export const JSON_KEPT_MAX = 10_000;

const quote = (name: string) => `"${name.replaceAll('"', '""')}"`;

export type SteppedPlan = {
  table: string;
  clauses: string[];
  params: (string | number)[];
  sortValue: string;
  direction: "ASC" | "DESC";
  limit: number;
  offset: number;
  // The rows each step keeps: `offset + limit`.
  keep: number;
};

// The stepped plan of a read, or null when the read takes the present path: anything but a
// list sorted by `metric` and found through no side filter, a page whose query SQLite
// answers by anything but reading its whole table, and a sort by a JSON column keeping more
// than JSON_KEPT_MAX rows.
export function steppedPlan(sql: SqlStorage, req: ReadRequest, meta: Meta, served: ReadonlySet<string>): SteppedPlan | null {
  const list = parsedList(req, meta);
  if (list === null) return null;
  const parts = pageParts(list.def, list.values, served);
  if ("status" in parts || parts.metric === undefined || parts.side !== null || parts.direction === "") return null;
  const keep = parts.offset + parts.limit;
  const kind = SCHEMA.tables[parts.table].columns.find(([c]) => c === parts.metric);
  if (kind !== undefined && kind[1] === "json" && keep > JSON_KEPT_MAX) return null;
  const where = parts.clauses.length === 0 ? "" : ` WHERE ${parts.clauses.join(" AND ")}`;
  const page = `SELECT rid, ${parts.sortValue} AS sv, ord FROM ${quote(parts.table)}${where} ORDER BY sv ${parts.direction}, ord LIMIT ? OFFSET ?`;
  const plan = sql.exec<{ detail: string }>(`EXPLAIN QUERY PLAN ${page}`, ...parts.params, parts.limit, parts.offset).toArray();
  if (!plan.some((r) => r.detail === `SCAN ${parts.table}`)) return null;
  return {
    table: parts.table,
    clauses: parts.clauses,
    params: parts.params,
    sortValue: parts.sortValue,
    direction: parts.direction,
    limit: parts.limit,
    offset: parts.offset,
    keep,
  };
}

type Kept = { rid: number; sv: SqlStorageValue; ord: string };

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

// The kept rows and a step's rows, each already in the page's order, merged; the first
// `keep` of them.
function merge(kept: Kept[], step: Kept[], keep: number, sign: number): Kept[] {
  const out: Kept[] = [];
  let i = 0;
  let j = 0;
  while (out.length < keep && (i < kept.length || j < step.length)) {
    if (j === step.length) out.push(kept[i++]);
    else if (i === kept.length) out.push(step[j++]);
    else {
      const c = sign * compareValues(kept[i].sv, step[j].sv) || compareText(kept[i].ord, step[j].ord);
      out.push(c <= 0 ? kept[i++] : step[j++]);
    }
  }
  return out;
}

// A stepped read's answer and how many steps it took. `pause` runs before each step: the
// row store's lets queued calls run; the suite's may do nothing.
export async function readStepped(sql: SqlStorage, plan: SteppedPlan, pause: () => Promise<void>): Promise<{ body: string; steps: number }> {
  const table = quote(plan.table);
  // Each end alone, which SQLite reads from the table's first or last row (min and max in
  // one select would read every row).
  const span = sql
    .exec<{ lo: number | null; hi: number | null }>(`SELECT (SELECT min(rid) FROM ${table}) AS lo, (SELECT max(rid) FROM ${table}) AS hi`)
    .toArray()[0];
  const where = plan.clauses.map((c) => `${c} AND `).join("");
  const stepSql =
    `SELECT rid, ${plan.sortValue} AS sv, ord FROM ${table} WHERE ${where}rid >= ? AND rid < ? ` +
    `ORDER BY sv ${plan.direction}, ord LIMIT ?`;
  const sign = plan.direction === "ASC" ? 1 : -1;
  let kept: Kept[] = [];
  let steps = 0;
  if (span.lo !== null && span.hi !== null) {
    for (let start = span.lo; start <= span.hi; start += STEPS.rids) {
      await pause();
      const rows = sql.exec<Kept>(stepSql, ...plan.params, start, start + STEPS.rids, plan.keep).toArray();
      kept = merge(kept, rows, plan.keep, sign);
      steps += 1;
      if (STEPS.observe !== null) STEPS.observe(steps);
    }
  }
  const page = kept.slice(plan.offset, plan.offset + plan.limit);
  if (page.length === 0) return { body: "[]", steps };
  // The page's bodies, each by its rid: one row read each, as the single query's join reads
  // (a list of rids or a table-valued function reads each twice).
  const bodies = page.map((r) => sql.exec<{ body: string }>(`SELECT body FROM ${table} WHERE rid = ?`, r.rid).one().body);
  return { body: `[${bodies.join(",")}]`, steps };
}
