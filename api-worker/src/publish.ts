// The publish protocol's Worker side (interfaces, section 5).
//
// Every call carries the row store token as a bearer token, compared in constant time; a
// missing or wrong token, or a Worker holding none, is 401 with nothing read or written.
// The call is handed to the row store its path names (`main` or `replay`). A refusal
// answers the protocol's status and `detail`; nothing of the request's headers is kept
// or logged.
import * as lines from "./lines";
import { lastValues } from "./params";
import { checkTable, isRefusal, Refused, rowStore } from "./row_store";
import { SCHEMA } from "./schema";
import { STORE_NAMES } from "./types";
import type { Env, StoreName } from "./types";

const NOT_AUTHENTICATED = JSON.stringify({ detail: "Not authenticated" });
const NOT_FOUND = JSON.stringify({ detail: "Not Found" });

function answer(status: number, value: unknown): Response {
  return new Response(typeof value === "string" ? value : JSON.stringify(value), {
    status,
    headers: { "content-type": "application/json" },
  });
}

// A row store method's answer: its value, or the refusal it answered.
function done(value: unknown): Response {
  if (isRefusal(value)) {
    return answer(value.refused, value.code === undefined ? { detail: value.detail } : { detail: value.detail, code: value.code });
  }
  return answer(200, value);
}

// A setting that is 1 or 0; any other value is a fault of the deploy, named.
export function switchOn(value: string, name: string): boolean {
  if (value === "1") return true;
  if (value === "0") return false;
  throw new Error(`the setting ${name} is neither 0 nor 1`);
}

async function digest(text: string): Promise<ArrayBuffer> {
  return crypto.subtle.digest("SHA-256", new TextEncoder().encode(text));
}

async function authorised(request: Request, env: Env): Promise<boolean> {
  const token = env.ROW_STORE_TOKEN;
  if (token === undefined || token === "") return false;
  const given = request.headers.get("authorization");
  if (given === null) return false;
  const [a, b] = await Promise.all([digest(given), digest(`Bearer ${token}`)]);
  return crypto.subtle.timingSafeEqual(a, b);
}

async function bodyOf(request: Request): Promise<unknown> {
  const text = await request.text();
  try {
    return JSON.parse(text);
  } catch {
    throw new Refused(400, "body is not JSON");
  }
}

function seasonOf(table: string, query: Map<string, string>): number | null {
  if (!SCHEMA.tables[table].seasonal) return null;
  const year = query.get("year");
  if (year === undefined || !/^[0-9]+$/.test(year)) throw new Refused(400, "bad field: year");
  return Number(year);
}

async function call(
  request: Request,
  env: Env,
  store: StoreName,
  rest: string[],
  query: Map<string, string>,
): Promise<Response> {
  const method = request.method;
  const stub = rowStore(env, store);
  if (method === "GET" && rest.length === 1 && rest[0] === "meta") return answer(200, await stub.meta());
  if (method === "GET" && rest.length === 1 && (rest[0] === "check" || rest[0] === "keys")) {
    const table = checkTable(query.get("table"));
    const year = seasonOf(table, query);
    if (rest[0] === "keys") {
      const keys = await stub.keys(table, year);
      return isRefusal(keys) ? done(keys) : answer(200, { keys });
    }
    const checked = await stub.check(table, year);
    if (isRefusal(checked)) return done(checked);
    const { count, checksum } = checked;
    return answer(200, { table, year, count, checksum });
  }
  if (method === "POST" && rest.length === 1 && rest[0] === "publish") {
    return done(await stub.publishBegin((await bodyOf(request)) as never));
  }
  if (method === "POST" && rest.length === 1 && rest[0] === "sentry-test" && store === "main") {
    lines.sentryTest();
    return answer(200, { sent: true });
  }
  if (method === "POST" && rest.length === 3 && rest[0] === "publish" && /^[0-9]+$/.test(rest[1])) {
    const n = Number(rest[1]);
    if (rest[2] === "rows") return done(await stub.publishRows(n, (await bodyOf(request)) as never));
    if (rest[2] === "commit") return done(await stub.publishCommit(n));
  }
  return answer(404, NOT_FOUND);
}

export async function handlePublish(request: Request, env: Env): Promise<Response> {
  if (!(await authorised(request, env))) return answer(401, NOT_AUTHENTICATED);
  const url = new URL(request.url);
  const [, , store, ...rest] = url.pathname.split("/");
  if (!(STORE_NAMES as readonly string[]).includes(store)) return answer(404, NOT_FOUND);
  try {
    return await call(request, env, store as StoreName, rest, lastValues(url.search));
  } catch (err) {
    // A refusal made in the Worker (a body that does not parse, an unknown table).
    if (!(err instanceof Refused)) throw err;
    return answer(err.status, { detail: err.detail });
  }
}
