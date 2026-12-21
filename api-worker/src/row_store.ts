// The row store: a SQLite-backed Durable Object (interfaces, sections 3, 5 and 7.2).
//
// It holds the six tables of schema.json, each row with its columns and its stored
// answer, and the table `meta`. The publish methods apply the publish protocol; `read`
// answers one public route's request from the tables, timed.
import { DurableObject } from "cloudflare:workers";
import { answerRead, pageRows } from "./queries";
import { ddl, indexedColumns, reconcile, SCHEMA, SIDE_TABLES, storedColumns } from "./schema";
import { entriesOf, fillState, fillStep, keepEntries, servedTables, sideColumns } from "./side_index";
import { listPlan, readList } from "./stepped";
import * as lines from "./lines";
import type { BeginBody, Env, Meta, ReadAnswer, ReadRequest, RowsBody, StoreName } from "./types";

// The row store's clock for the answers that depend on the time (the Upcoming list); the
// suite sets it to the clock its recorded answers were made at.
export const storeClock = { now: (): number => Date.now() };

// The longest list page that runs as soon as its turn comes; a longer one first lets the
// calls queued behind it go (`read`).
export const LOOKUP_ROWS = 100;

// The most upserts and deletes one batch may hold.
export const MAX_BATCH_ROWS = 1000;

const PUBLIC_META = [
  "in_force",
  "writing",
  "curr_year",
  "upcoming_seasons",
  "breakdown_seasons",
  "probe_year",
  "committed_at",
  // How far the side index's fill has come (side_index.ts `FillState`); a ship's check can
  // require `done` to name the four tables.
  "side_index",
] as const;
const PENDING_KEYS = ["curr_year", "upcoming_seasons", "breakdown_seasons", "probe_year"] as const;
const BEGIN_FIELDS: [keyof BeginBody, "string" | "int" | "list"][] = [
  ["schema", "string"],
  ["source", "string"],
  ["curr_year", "int"],
  ["upcoming_seasons", "list"],
  ["breakdown_seasons", "list"],
  ["probe_year", "int"],
];

// A call of the publish protocol refused: its status and the `detail` it answers.
export class Refused extends Error {
  constructor(
    readonly status: number,
    readonly detail: string,
  ) {
    super(`refused ${status}: ${detail}`);
  }
}

// A refusal as a row store method answers it. The methods answer a refusal rather than
// throw it: a refused call is the caller's error, not a fault of the row store, and an
// exception thrown across the object's boundary is logged as one.
export type Refusal = { refused: number; detail: string };

export function isRefusal(value: unknown): value is Refusal {
  return typeof value === "object" && value !== null && "refused" in value;
}

function refusable<T>(f: () => T): T | Refusal {
  try {
    return f();
  } catch (err) {
    if (err instanceof Refused) return { refused: err.status, detail: err.detail };
    throw err;
  }
}

const quote = (name: string) => `"${name.replaceAll('"', '""')}"`;
const isObject = (v: unknown): v is Record<string, unknown> => typeof v === "object" && v !== null && !Array.isArray(v);

function kindOk(kind: string, value: unknown): boolean {
  if (value === null) return true;
  if (kind === "bool") return value === 0 || value === 1;
  if (kind === "int") return typeof value === "number" && Number.isInteger(value);
  if (kind === "float") return typeof value === "number";
  return typeof value === "string"; // str, enum, json (JSON text)
}

export function checkTable(table: unknown): string {
  if (typeof table !== "string" || !(table in SCHEMA.tables)) throw new Refused(400, `unknown table: ${String(table)}`);
  return table;
}

// A batch as the protocol allows it, or the refusal naming its first fault.
export function checkRows(body: unknown): RowsBody {
  if (!isObject(body)) throw new Refused(400, "body is not JSON");
  const table = checkTable(body.table);
  const { upserts, deletes } = body;
  if (!Array.isArray(upserts)) throw new Refused(400, "bad row: upserts");
  if (!Array.isArray(deletes) || !deletes.every((k) => typeof k === "string")) throw new Refused(400, "bad row: deletes");
  if (upserts.length + deletes.length > MAX_BATCH_ROWS) throw new Refused(400, `batch over ${MAX_BATCH_ROWS} rows`);
  const stored = storedColumns(table);
  const names = new Set(stored.map(([c]) => c));
  for (const row of upserts) {
    if (!isObject(row)) throw new Refused(400, "bad row: upserts");
    for (const field of ["k", "ord", "cols", "h", "body"]) {
      const ok = field === "cols" ? isObject(row[field]) : typeof row[field] === "string";
      if (!ok) throw new Refused(400, `bad row: ${field}`);
    }
    const cols = row.cols as Record<string, unknown>;
    for (const name of Object.keys(cols)) {
      if (!names.has(name)) throw new Refused(400, `unknown column: ${table}.${name}`);
    }
    for (const [name] of stored) {
      if (!(name in cols)) throw new Refused(400, `missing column: ${table}.${name}`);
    }
    for (const [name, kind] of stored) {
      if (!kindOk(kind, cols[name])) throw new Refused(400, `bad value: ${table}.${name}`);
    }
  }
  return body as unknown as RowsBody;
}

export function checkBegin(body: unknown): BeginBody {
  if (!isObject(body)) throw new Refused(400, "body is not JSON");
  for (const [name, kind] of BEGIN_FIELDS) {
    const v = body[name];
    const ok =
      kind === "string"
        ? typeof v === "string"
        : kind === "int"
          ? typeof v === "number" && Number.isInteger(v)
          : Array.isArray(v);
    if (!ok) throw new Refused(400, `bad field: ${name}`);
  }
  return body as unknown as BeginBody;
}

async function sha256Hex(text: string): Promise<string> {
  const digest = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(text));
  return [...new Uint8Array(digest)].map((b) => b.toString(16).padStart(2, "0")).join("");
}

export class RowStore extends DurableObject<Env> {
  private readonly startedAt: number;
  private lastRequestAt: number | null = null;
  // The stepped read under way (at most one), write calls held for it, and the turn every
  // waiter awaits: a write waits while a stepped read is under way, and a stepped read
  // waits to start while another is under way or a write is held (`writeTurn`,
  // `steppedTurn`).
  private steppedReads = 0;
  private writesHeld = 0;
  private turn: { done: Promise<void>; open: () => void } | null = null;

  constructor(ctx: DurableObjectState, env: Env) {
    super(ctx, env);
    for (const statement of ddl()) ctx.storage.sql.exec(statement);
    reconcile(ctx.storage.sql);
    this.startedAt = Date.now();
    // Rows held before the side index existed get their entries in bounded steps, one an
    // alarm, so calls run between the steps.
    if (fillState(ctx.storage.sql).done.length < SIDE_TABLES.length) void ctx.storage.setAlarm(Date.now());
  }

  // One step of the side index's fill (side_index.ts), then the next step's alarm while
  // rows remain.
  // A step that raises is a Sentry error before it is raised again (Cloudflare then tries
  // the alarm again by its rule); how far the fill has come is the meta value `side_index`.
  async alarm(): Promise<void> {
    const step = await this.written(() => {
      try {
        return fillStep(this.ctx.storage.sql, this.ctx.storage);
      } catch (err) {
        lines.error(err, { path: "row store: side index fill", family: "row_store" });
        throw err;
      }
    });
    if (!step.finished) await this.ctx.storage.setAlarm(Date.now());
  }

  // Waits until the state of stepped reads and held writes changes.
  private changed(): Promise<void> {
    if (this.turn === null) {
      let open = () => {};
      const done = new Promise<void>((resolve) => (open = resolve));
      this.turn = { done, open };
    }
    return this.turn.done;
  }

  private wake(): void {
    const turn = this.turn;
    this.turn = null;
    if (turn !== null) turn.open();
  }

  // A write call's wait while stepped reads are under way: it runs when none is, so no write
  // lands between the steps of a read. The write itself then runs whole, as every write
  // does (`written`).
  private async writeTurn(): Promise<void> {
    this.writesHeld += 1;
    while (this.steppedReads > 0) await this.changed();
    this.writesHeld -= 1;
  }

  // A write call: after the stepped reads under way, then the stepped reads that waited for
  // it may start (`steppedTurn`).
  private async written<T>(write: () => T): Promise<T> {
    if (this.steppedReads > 0) await this.writeTurn();
    try {
      return write();
    } finally {
      this.wake();
    }
  }

  // A stepped read's wait while another is under way or a write is held: one stepped read
  // at a time (so one read's kept rows at a time), and a stream of them cannot hold a write
  // back for longer than the one under way when it came.
  private async steppedTurn(): Promise<void> {
    while (this.steppedReads > 0 || this.writesHeld > 0) await this.changed();
  }

  // When this request came, for the next one's idle time; null for the first since start.
  private touch(): number | null {
    const now = Date.now();
    const idle = this.lastRequestAt === null ? null : now - this.lastRequestAt;
    this.lastRequestAt = now;
    return idle;
  }

  private getMeta(name: string): unknown {
    const rows = this.ctx.storage.sql.exec<{ value: string }>("SELECT value FROM meta WHERE name = ?", name).toArray();
    return rows.length === 0 ? null : JSON.parse(rows[0].value);
  }

  private setMeta(name: string, value: unknown): void {
    this.ctx.storage.sql.exec(
      "INSERT INTO meta (name, value) VALUES (?, ?) ON CONFLICT(name) DO UPDATE SET value = excluded.value",
      name,
      JSON.stringify(value),
    );
  }

  private inForceNow(): number {
    const n = this.getMeta("in_force");
    return n === null ? 0 : (n as number);
  }

  async publishBegin(body: BeginBody): Promise<{ publish: number; in_force: number } | Refusal> {
    this.touch();
    return this.written(() => refusable(() => this.begin(body)));
  }

  private begin(body: BeginBody): { publish: number; in_force: number } {
    const begin = checkBegin(body);
    // A publish is opened only by a pipeline building rows for this row store's columns,
    // and only while every table has them (a table made with an older schema gains its
    // missing columns here and at the object's start).
    if (begin.schema !== SCHEMA.version) {
      throw new Refused(409, `schema ${begin.schema} is not the row store's ${SCHEMA.version}`);
    }
    const problems = reconcile(this.ctx.storage.sql);
    if (problems.length > 0) throw new Refused(409, `the row store's tables differ from its schema: ${problems.join("; ")}`);
    const opened = this.getMeta("opened");
    const n = (opened === null ? 0 : (opened as number)) + 1;
    this.ctx.storage.transactionSync(() => {
      this.setMeta("opened", n);
      this.setMeta("writing", n);
      this.setMeta("pending", Object.fromEntries(PENDING_KEYS.map((k) => [k, begin[k]])));
    });
    return { publish: n, in_force: this.inForceNow() };
  }

  async publishRows(
    n: number,
    body: RowsBody,
  ): Promise<{ upserted: number; deleted: number; rows_written: number } | Refusal> {
    this.touch();
    return this.written(() => refusable(() => this.rows(n, body)));
  }

  // A batch's upserts and deletes. An upsert of a row the table holds rewrites the row's
  // indexes only when a column one of them holds changes: SQLite rewrites an index whose
  // column an UPDATE sets, whether or not its value changes, and each index entry is a row
  // written. The side index's entries of a row are kept in the same way (side_index.ts).
  // An upsert whose hash is the held row's writes nothing: `h` is the pipeline's digest of
  // the row's `ord`, columns and body (interfaces 3), so the row is already as sent. A batch
  // sent again (its first copy timed out at the client and still ran) so writes no row,
  // and its deletes find no row.
  private rows(n: number, body: RowsBody): { upserted: number; deleted: number; rows_written: number } {
    const batch = checkRows(body);
    if (this.getMeta("writing") !== n) throw new Refused(409, `publish ${n} is not open`);
    const t = batch.table;
    const table = quote(t);
    const cols = storedColumns(t).map(([c]) => c);
    const indexed = indexedColumns(t);
    const side = sideColumns(t);
    // The columns read of a row the table holds: its rid, its hash, its indexed columns and
    // the side index's.
    const held = [...new Set(["ord", "h", ...cols.filter((c) => indexed.has(c)), ...side])];
    const all = ["ord", ...cols, "h", "body"];
    const unindexed = all.filter((c) => c !== "ord" && !indexed.has(c));
    const insert = `INSERT INTO ${table} (${["k", ...all].map(quote).join(", ")}) VALUES (${["k", ...all].map(() => "?").join(", ")}) RETURNING rid`;
    const setAll = `UPDATE ${table} SET ${all.map((c) => `${quote(c)} = ?`).join(", ")} WHERE rid = ?`;
    const setUnindexed = `UPDATE ${table} SET ${unindexed.map((c) => `${quote(c)} = ?`).join(", ")} WHERE rid = ?`;
    const read = `SELECT rid, ${held.map(quote).join(", ")} FROM ${table} WHERE k = ?`;
    const sql = this.ctx.storage.sql;
    let written = 0;
    let deleted = 0;
    this.ctx.storage.transactionSync(() => {
      for (const row of batch.upserts) {
        const value = (c: string): unknown => (c === "ord" ? row.ord : c === "h" ? row.h : c === "body" ? row.body : row.cols[c]);
        const before = sql.exec<Record<string, string | number | null>>(read, row.k).toArray();
        if (before.length === 0) {
          const cursor = sql.exec<{ rid: number }>(insert, row.k, ...all.map(value));
          const rid = cursor.toArray()[0].rid;
          written += cursor.rowsWritten + keepEntries(sql, t, rid, [], entriesOf(t, row.cols));
          continue;
        }
        const old = before[0];
        if (old.h === row.h) continue;
        const rid = old.rid as number;
        const same = held.every((c) => c === "ord" ? old.ord === row.ord : !indexed.has(c) || old[c] === row.cols[c]);
        written += same
          ? sql.exec(setUnindexed, ...unindexed.map(value), rid).rowsWritten
          : sql.exec(setAll, ...all.map(value), rid).rowsWritten;
        written += keepEntries(sql, t, rid, entriesOf(t, old), entriesOf(t, row.cols));
      }
      for (const k of batch.deletes) {
        const before = sql.exec<Record<string, string | number | null>>(read, k).toArray();
        if (before.length === 0) continue;
        const old = before[0];
        written += keepEntries(sql, t, old.rid as number, entriesOf(t, old), []);
        written += sql.exec(`DELETE FROM ${table} WHERE rid = ?`, old.rid).rowsWritten;
        deleted += 1;
      }
    });
    return { upserted: batch.upserts.length, deleted, rows_written: written };
  }

  async publishCommit(n: number): Promise<{ publish: number } | Refusal> {
    this.touch();
    return this.written(() => refusable(() => this.commit(n)));
  }

  private commit(n: number): { publish: number } {
    const opened = this.getMeta("opened");
    if (opened === null || n < 1 || n > (opened as number)) throw new Refused(409, `publish ${n} was never opened`);
    if (this.getMeta("writing") === n) {
      const pending = this.getMeta("pending") as Record<string, unknown>;
      this.ctx.storage.transactionSync(() => {
        this.setMeta("in_force", Math.max(this.inForceNow(), n));
        for (const k of PENDING_KEYS) this.setMeta(k, pending[k]);
        this.setMeta("writing", null);
        this.setMeta("committed_at", new Date().toISOString());
      });
    }
    return { publish: n };
  }

  private season(table: string, year: number | null): [string, string][] {
    const t = checkTable(table);
    const sql = this.ctx.storage.sql;
    const rows = SCHEMA.tables[t].seasonal
      ? sql.exec<{ k: string; h: string }>(`SELECT k, h FROM ${quote(t)} WHERE year = ? ORDER BY k`, year).toArray()
      : sql.exec<{ k: string; h: string }>(`SELECT k, h FROM ${quote(t)} ORDER BY k`).toArray();
    return rows.map((r) => [r.k, r.h]);
  }

  async check(table: string, year: number | null): Promise<{ count: number; checksum: string } | Refusal> {
    this.touch();
    const pairs = refusable(() => this.season(table, year));
    if (isRefusal(pairs)) return pairs;
    return { count: pairs.length, checksum: await sha256Hex(pairs.map(([k, h]) => `${k}\t${h}\n`).join("")) };
  }

  async keys(table: string, year: number | null): Promise<[string, string][] | Refusal> {
    this.touch();
    return refusable(() => this.season(table, year));
  }

  private metaNow(): Meta {
    const out: Record<string, unknown> = {};
    for (const name of PUBLIC_META) out[name] = this.getMeta(name);
    out.in_force = this.inForceNow();
    return out as Meta;
  }

  async meta(): Promise<Meta> {
    this.touch();
    return this.metaNow();
  }

  async inForce(): Promise<number> {
    this.touch();
    return this.inForceNow();
  }

  // A list read is read in steps of at most STEPS.rows visited rows (stepped.ts). Its first
  // step runs at once; a read that needs more is a stepped read: one at a time, and before
  // each later step the calls queued behind it run. No write lands between its steps
  // (`writeTurn`), so its answer is one moment's rows. A list page of more than LOOKUP_ROWS
  // rows first lets every call already queued behind it run (the burst findings, fault C).
  async read(req: ReadRequest): Promise<ReadAnswer> {
    const idle = this.touch();
    const age = Date.now() - this.startedAt;
    const cursors: SqlStorageCursor<Record<string, SqlStorageValue>>[] = [];
    const sql = this.ctx.storage.sql;
    const counted = {
      exec: (query: string, ...bindings: unknown[]) => {
        const cursor = sql.exec(query, ...bindings);
        cursors.push(cursor);
        return cursor;
      },
    } as unknown as SqlStorage;
    const timing = (steps: number) => ({
      rows_read: cursors.reduce((n, c) => n + c.rowsRead, 0),
      instance_age_ms: age,
      idle_ms: idle,
      first: idle === null,
      steps,
    });
    const turn = () => new Promise((resolve) => setTimeout(resolve, 0));
    if (pageRows(req, this.metaNow()) > LOOKUP_ROWS) await turn();
    // The meta values and the tables the side index serves, read once for the read.
    let meta = this.metaNow();
    let served = servedTables(sql);
    let plan = listPlan(req, meta, served);
    if (plan === null) {
      const answer = answerRead(counted, req, meta, storeClock.now(), served);
      return { status: answer.status, body: answer.body, timing: timing(0) };
    }
    let reading = readList(counted, plan);
    let next = reading.next();
    if (!next.done && (this.steppedReads > 0 || this.writesHeld > 0)) {
      // More than one step while another stepped read is under way or a write waits: this
      // read waits its turn, then reads again from the start, as writes may land meanwhile.
      await this.steppedTurn();
      meta = this.metaNow();
      served = servedTables(sql);
      plan = listPlan(req, meta, served);
      if (plan === null) throw new Error(`no list plan for ${req.route} after its turn`);
      reading = readList(counted, plan);
      next = reading.next();
    }
    if (!next.done) {
      this.steppedReads += 1;
      try {
        while (!next.done) {
          await turn();
          next = reading.next();
        }
      } finally {
        this.steppedReads -= 1;
        this.wake();
      }
    }
    return { status: 200, body: next.value.body, timing: timing(next.value.steps) };
  }
}

// Every stub of a row store is got here, with the eastern North America hint
// (an object never moves once created; the hint matters at its first request).
export function rowStore(env: Env, name: StoreName): DurableObjectStub<RowStore> {
  return env.ROW_STORE.get(env.ROW_STORE.idFromName(name), { locationHint: "enam" });
}
