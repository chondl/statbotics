// The page exceptions' vectors (backend/scripts/make_board_vectors.py): rows of a recorded
// season with the server's answers over them. Loaded straight into a row store's tables.
import { env, runInDurableObject } from "cloudflare:test";
import vectorsJson from "../../../backend/tests/data/row_store_board_vectors.json";
import { rowStore } from "../../src/row_store";
import { storedColumns } from "../../src/schema";
import type { Meta } from "../../src/types";

type Row = { k: string; ord: string; cols: Record<string, string | number | null>; body: string };
type Asked = { request: string; status: number; sha256: string; length: number; keys: unknown; body?: string };
export type Vectors = {
  now_ms: number;
  year: number;
  meta: Meta;
  rows: { events: Row[]; matches: Row[] };
  upcoming: (Asked & { params: Record<string, unknown> })[];
  noteworthy: (Asked & { year: number; params: Record<string, unknown> })[];
};

export const VECTORS = vectorsJson as unknown as Vectors;

function load(sql: SqlStorage, table: string, rows: Row[]): void {
  const cols = storedColumns(table).map(([c]) => c);
  const names = ["k", "ord", ...cols, "h", "body"].map((c) => `"${c}"`).join(", ");
  const marks = ["k", "ord", ...cols, "h", "body"].map(() => "?").join(", ");
  for (const row of rows) {
    const values = cols.map((c) => {
      if (!(c in row.cols)) throw new Error(`vector row ${row.k} has no column ${c}`);
      return row.cols[c];
    });
    sql.exec(`INSERT INTO "${table}" (${names}) VALUES (${marks})`, row.k, row.ord, ...values, "0".repeat(16), row.body);
  }
}

// Runs `f` on the row store's SQL with the vectors' rows loaded (each test's storage
// may start empty, so the rows are loaded when the matches table has none).
export async function withVectors<T>(f: (sql: SqlStorage) => T): Promise<T> {
  return runInDurableObject(rowStore(env, "main"), (_instance, state) => {
    const sql = state.storage.sql;
    if (sql.exec<{ n: number }>('SELECT count(*) AS n FROM "matches"').one().n === 0) {
      load(sql, "events", VECTORS.rows.events);
      load(sql, "matches", VECTORS.rows.matches);
    }
    return f(sql);
  });
}

export async function sha256(text: string): Promise<string> {
  const digest = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(text));
  return [...new Uint8Array(digest)].map((b) => b.toString(16).padStart(2, "0")).join("");
}

export function byteLength(text: string): number {
  return new TextEncoder().encode(text).length;
}
