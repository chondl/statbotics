// What W1's tests share: the Worker called in process, the row stores emptied between
// cases, rows loaded through the publish protocol, and the log lines recorded.
//
// Each test file stands in for the lines module (unit W3's, interfaces 8) with
//   vi.mock("../../src/lines", () => import("./fake_lines"));
// so the calls W1 makes are recorded and nothing is sent.
import { createExecutionContext, env, runInDurableObject, waitOnExecutionContext } from "cloudflare:test";
import worker from "../../src/index";
import { forget } from "../../src/cache";
import { rowStore } from "../../src/row_store";
import { SCHEMA, TABLE_NAMES, storedColumns } from "../../src/schema";
import type { Env, StoreName, UpsertRow } from "../../src/types";

export const TOKEN = "contract-token";
// The test address, where the publish protocol is answered (interfaces 16.3).
export const ORIGIN = `https://${env.TEST_ADDRESS}`;
// The primary API address, where it is not.
export const API_ORIGIN = "https://api-statbotics.popcornpenguins.com";

export type CallOptions = {
  auth?: "token" | "wrong" | "none";
  body?: unknown;
  raw?: string;
  headers?: Record<string, string>;
  env?: Partial<Env>;
  // The origin asked (the test address unless given).
  origin?: string;
};

export async function call(method: string, path: string, options: CallOptions = {}): Promise<Response> {
  const { response, text } = await send(method, path, options);
  return new Response(method === "HEAD" || response.status === 307 ? null : text, response);
}

async function send(method: string, path: string, options: CallOptions): Promise<{ response: Response; text: string }> {
  const headers: Record<string, string> = { ...options.headers };
  const auth = options.auth === undefined ? "token" : options.auth;
  if (auth === "token") headers.authorization = `Bearer ${TOKEN}`;
  if (auth === "wrong") headers.authorization = "Bearer not-the-token";
  let body: string | undefined = options.raw;
  if (options.body !== undefined) body = JSON.stringify(options.body);
  if (body !== undefined) headers["content-type"] = "application/json";
  const request = new Request(`${options.origin ?? ORIGIN}${path}`, { method, headers, body });
  const ctx = createExecutionContext();
  const response = await worker.fetch(request, { ...env, ...options.env } as Env, ctx);
  const text = await response.text();
  await waitOnExecutionContext(ctx);
  return { response, text };
}

// A public request: its status, its body and the answer (its headers; its body read).
export async function get(path: string, options: CallOptions = {}): Promise<{ status: number; body: string; response: Response }> {
  const { response, text } = await send("GET", path, { auth: "none", ...options });
  return { status: response.status, body: text, response };
}

// Every row and meta entry of a row store removed, and the isolate's publish number
// forgotten, so a case starts from an empty row store. The publish numbers are kept
// unless `numbers` is "reset", so an answer cached by an earlier case (under its publish
// number) is never taken for a later case's.
export async function reset(store: StoreName = "main", numbers: "keep" | "reset" = "keep"): Promise<void> {
  forget();
  await runInDurableObject(rowStore(env, store), (_instance, state) => {
    for (const t of TABLE_NAMES) state.storage.sql.exec(`DELETE FROM "${t}"`);
    // The side index goes with its rows; its fill state (in meta) stays, so an emptied row
    // store is served by it as a new one is once its fill has run.
    state.storage.sql.exec("DELETE FROM side_index");
    if (numbers === "reset") state.storage.sql.exec("DELETE FROM meta");
    else state.storage.sql.exec("DELETE FROM meta WHERE name NOT IN ('opened', 'in_force', 'side_index')");
  });
}

export const BEGIN = {
  schema: SCHEMA.version,
  source: "cycle-current",
  curr_year: 2027,
  upcoming_seasons: [2027, 2026],
  breakdown_seasons: [2026],
  probe_year: 2026,
};

// A row's hash as the pipeline makes one, over its `ord`, columns and body (its own digest
// here, not the pipeline's SHA-256: only "same row, same hash" matters to the row store).
export function rowHash(ord: string, cols: Record<string, string | number | null>, body: string): string {
  const text = `${ord}\u001f${JSON.stringify(cols)}\u001f${body}`;
  let a = 0x811c9dc5;
  let b = 0x01000193;
  for (let i = 0; i < text.length; i++) {
    const c = text.charCodeAt(i);
    a = Math.imul(a ^ c, 0x01000193) >>> 0;
    b = Math.imul(b ^ c, 0x5bd1e995) >>> 0;
  }
  return a.toString(16).padStart(8, "0") + b.toString(16).padStart(8, "0");
}

// A row of `table` with every stored column null except those given.
export function row(table: string, k: string, ord: string, cols: Record<string, string | number | null>, body: string): UpsertRow {
  const full: Record<string, string | number | null> = {};
  const stored = storedColumns(table).map(([c]) => c);
  for (const c of Object.keys(cols)) if (!stored.includes(c)) throw new Error(`no column ${table}.${c}`);
  for (const c of stored) full[c] = c in cols ? cols[c] : null;
  return { k, ord, cols: full, h: rowHash(ord, full, body), body };
}

// Rows written through the protocol in one publish, then committed.
export async function load(tables: Record<string, UpsertRow[]>, store: StoreName = "main", begin = BEGIN): Promise<number> {
  const opened = await call("POST", `/_row-store/${store}/publish`, { body: begin });
  const { publish } = (await opened.json()) as { publish: number };
  for (const [table, rows] of Object.entries(tables)) {
    for (let i = 0; i < rows.length; i += 1000) {
      const r = await call("POST", `/_row-store/${store}/publish/${publish}/rows`, {
        body: { table, upserts: rows.slice(i, i + 1000), deletes: [] },
      });
      if (r.status !== 200) throw new Error(`load ${table}: ${r.status} ${await r.text()}`);
    }
  }
  await call("POST", `/_row-store/${store}/publish/${publish}/commit`, { body: {} });
  return publish;
}

export { SCHEMA };
