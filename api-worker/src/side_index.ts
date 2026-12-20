// The side index (schema.ts SIDE_FILTERS): its entries for a row, their upkeep on each write,
// and the fill of the rows the row store held before it existed, in bounded steps.
import { SCHEMA, SIDE_FILTERS, SIDE_TABLES } from "./schema";

export type SideEntry = { col: string; val: string | number; yr: number };

// The most rows one step of the fill reads.
export const FILL_STEP_ROWS = 2000;

const quote = (name: string) => `"${name.replaceAll('"', '""')}"`;

/** Every column the side index reads of a table's row: its filters' columns and `year`. */
export function sideColumns(table: string): string[] {
  const filters = SIDE_FILTERS[table];
  if (filters === undefined) return [];
  const cols = new Set<string>(Object.values(filters).flat());
  if (SCHEMA.tables[table].seasonal) cols.add("year");
  return [...cols];
}

/** A row's entries: each filter's distinct non-null values, under the row's season (0 for a table without seasons). */
export function entriesOf(table: string, cols: Record<string, unknown>): SideEntry[] {
  const filters = SIDE_FILTERS[table];
  if (filters === undefined) return [];
  const yr = SCHEMA.tables[table].seasonal ? (cols.year as number) : 0;
  const out: SideEntry[] = [];
  for (const [col, columns] of Object.entries(filters)) {
    const seen = new Set<string | number>();
    for (const c of columns) {
      const v = cols[c];
      if (v === null || v === undefined || seen.has(v as string | number)) continue;
      seen.add(v as string | number);
      out.push({ col, val: v as string | number, yr });
    }
  }
  return out;
}

const keyOf = (e: SideEntry) => `${e.col}\u0000${typeof e.val}\u0000${e.val}\u0000${e.yr}`;

/** Brings a row's entries from `before` to `after`, writing only those that differ. */
export function keepEntries(sql: SqlStorage, table: string, rid: number, before: SideEntry[], after: SideEntry[]): number {
  const had = new Map(before.map((e) => [keyOf(e), e]));
  const has = new Map(after.map((e) => [keyOf(e), e]));
  let written = 0;
  for (const [k, e] of had) {
    if (!has.has(k)) written += sql.exec("DELETE FROM side_index WHERE tbl = ? AND col = ? AND val = ? AND yr = ? AND rid = ?", table, e.col, e.val, e.yr, rid).rowsWritten;
  }
  for (const [k, e] of has) {
    if (!had.has(k)) written += sql.exec("INSERT OR IGNORE INTO side_index (tbl, col, val, yr, rid) VALUES (?, ?, ?, ?, ?)", table, e.col, e.val, e.yr, rid).rowsWritten;
  }
  return written;
}

/** How far the fill has come: the tables whose every row has its entries, and where it is in the next. */
export type FillState = { done: string[]; after: number };

export function fillState(sql: SqlStorage): FillState {
  const rows = sql.exec<{ value: string }>("SELECT value FROM meta WHERE name = 'side_index'").toArray();
  return rows.length === 0 ? { done: [], after: 0 } : (JSON.parse(rows[0].value) as FillState);
}

/** The tables the side index serves now: those the fill has finished. */
export function servedTables(sql: SqlStorage): ReadonlySet<string> {
  return new Set(fillState(sql).done);
}

/**
 * One step of the fill: the entries of at most FILL_STEP_ROWS rows of the first table not yet
 * done, after the last row it filled. Returns whether the fill is finished. Entries a write
 * made already are left as they are (`INSERT OR IGNORE`).
 */
export function fillStep(
  sql: SqlStorage,
  storage: { transactionSync<T>(f: () => T): T },
  stepRows = FILL_STEP_ROWS,
): { finished: boolean; rows: number; written: number } {
  const state = fillState(sql);
  const table = SIDE_TABLES.find((t) => !state.done.includes(t));
  if (table === undefined) return { finished: true, rows: 0, written: 0 };
  const cols = sideColumns(table);
  return storage.transactionSync(() => {
    const rows = sql
      .exec<Record<string, string | number | null>>(
        `SELECT rid, ${cols.map(quote).join(", ")} FROM ${quote(table)} WHERE rid > ? ORDER BY rid LIMIT ?`,
        state.after,
        stepRows,
      )
      .toArray();
    let written = 0;
    for (const r of rows) written += keepEntries(sql, table, r.rid as number, [], entriesOf(table, r));
    const next: FillState =
      rows.length < stepRows ? { done: [...state.done, table], after: 0 } : { done: state.done, after: rows[rows.length - 1].rid as number };
    sql.exec(
      "INSERT INTO meta (name, value) VALUES ('side_index', ?) ON CONFLICT(name) DO UPDATE SET value = excluded.value",
      JSON.stringify(next),
    );
    return { finished: next.done.length === SIDE_TABLES.length, rows: rows.length, written };
  });
}
