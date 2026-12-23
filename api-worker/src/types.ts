// Shapes shared by the API Worker's modules (interfaces, sections 5, 7 and 8). Written
// at step 0; a change is an interface deviation, made by the coordinator.
import type { ClientQueue } from "./limits";
import type { RowStore } from "./row_store";

export interface Env {
  ROW_STORE: DurableObjectNamespace<RowStore>;
  RELEASE_COMMIT: string;
  SENTRY_DSN: string;
  // Phase 3 (interfaces 16.3): the test address's host, passed by `make ship` as --var.
  TEST_ADDRESS: string;
  // The match-day rehearsal: the Worker script's own name, the first part of every cache key
  // (cache.ts), passed by `make ship` as --var (production's script) or in the rehearsal
  // Worker's generated configuration (docs/superpowers/rig/deploy/matchday_worker.py).
  WORKER_NAME: string;
  ROW_STORE_TOKEN?: string;
  // The match-day watcher (row_store/holder.ts): whether a publish opening carries the write
  // right's holder number, "required" or "none", passed by `make ship` as --var.
  ROW_STORE_HOLDER: string;
  // Phase 2 (interfaces 8.4, 10): one queue object per client; the limits' switch, "0"
  // logging without acting and "1" acting; the server's own run.app address, which the copy
  // comparison asks again; the copy token, a secret set by `make copy-token`, absent until
  // then (a copy is then refused 401).
  CLIENT_QUEUE: DurableObjectNamespace<ClientQueue>;
  LIMITS_ACT: string;
  SERVER_ORIGIN: string;
  COPY_TOKEN?: string;
}

// Phase 3 (interfaces 16.3): the address a client asked, and a request's size: `bulk` for
// a list request with `limit=1000`, `ordinary` otherwise. Derived by request_class.ts.
export type Address = "primary" | "legacy" | "test";
export type Size = "ordinary" | "bulk";

export type StoreName = "main" | "replay";
export const STORE_NAMES: readonly StoreName[] = ["main", "replay"];

export type Meta = {
  in_force: number;
  writing: number | null;
  curr_year: number | null;
  upcoming_seasons: number[] | null;
  breakdown_seasons: number[] | null;
  probe_year: number | null;
  committed_at: string | null;
  // How far the side index's fill has come: the tables done, and where it is in the next.
  side_index: { done: string[]; after: number } | null;
};

export type BeginBody = {
  // The column version the pipeline built its rows for (schema.json's `version`).
  schema: string;
  source: string;
  curr_year: number;
  upcoming_seasons: number[];
  breakdown_seasons: number[];
  probe_year: number;
  // The write right's holder number, only where ROW_STORE_HOLDER is "required".
  holder?: number;
};

export type UpsertRow = {
  k: string;
  ord: string;
  cols: Record<string, string | number | null>;
  h: string;
  body: string;
};

export type RowsBody = { table: string; upserts: UpsertRow[]; deletes: string[] };

// The row store's account of one read. Its clock does not move during synchronous work, so
// a query's own time cannot be read inside the object (Cloudflare's "Performance and
// timers"): `rows_read` is the query's work instead, the rows SQLite read for it. The
// object's age and idle time are as its clock reads them when the read starts: reads run
// one after another without the clock moving read the same age, with `idle_ms` 0. A list
// read (stepped.ts) gives its `steps`, its `passes`, its `walk` and whether it took the
// `turn`; any other read 0, 0, null and false. A run is the reads the object handles
// without its clock moving: `run_reads_before` is the reads its run ended before it
// arrived and every read that ended between its arrival and its end (a list page that
// yields, a stepped read, a read waiting for the turn), and `run_rows_before` the rows they
// read, so a read's wait behind others is told apart from its own work (`rows_read`).
export type StoreTiming = {
  rows_read: number;
  instance_age_ms: number;
  idle_ms: number | null;
  first: boolean;
  steps: number;
  passes: number;
  walk: string | null;
  turn: boolean;
  run_reads_before: number;
  run_rows_before: number;
};

// A read the row store answers: a route's parsed request (W1 fixes its fields).
export type ReadRequest = { route: string; params: Record<string, unknown> };
export type ReadAnswer = { status: number; body: string; timing: StoreTiming };

// An answer as the answer comparison sees it (interfaces 9.4).
export type Answer = { status: number; contentType: string; body: string };
export type Verdict = { kind: "equal" | "ties" | "differ"; pointer?: string; a?: string; b?: string };
