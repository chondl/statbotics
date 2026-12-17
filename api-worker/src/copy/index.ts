// The copy comparison, the API Worker's side of phase 2 (interfaces, sections 8.5 and 10).
//
// Each proxy in front of an API address sends a copy of a client's request here in the
// background, carrying the copy token and the server's status and SHA-256 of its answer.
// A request with a valid copy token is answered as any request (cache included); then, in
// the background, its answer is compared with the server's:
//
//   * the same status and SHA-256: `equal`;
//   * else the same request is fetched again from `SERVER_ORIGIN`. When that answer is not
//     the one the proxy saw (its status or SHA-256 changed: a publish between the two), the
//     copy is `server_changed`, not a difference; else the two answers are judged by
//     equalUnderTies: `equal_under_ties`, or `differ` with one `copy-difference` line
//     naming the first differing JSON pointer (at most COPY_LINES_PER_DAY a UTC day per
//     isolate; every difference is counted on the summary line).
//
// One `copy-summary` line per address and isolate for each interval with copies, written
// when a later copy finds the interval ended. A comparison that fails (the server's answer
// could not be fetched again) is counted `copy_failed` and its error is raised again, so it
// stays an error of the invocation's background work.
//
// A request carrying an invalid copy token (or any, while the Worker's own `COPY_TOKEN` is
// unset or empty) is 401 and compared with nothing. A request with no copy token is
// answered as it is. A request with a valid token and no `x-statbotics-server-*` header is
// a forwarded request (interfaces 16.4), and a copy of a passed-through or pipeline path is
// not compared (16.5): both are answered as any request. A copy of the synthetic test's
// request is compared and counted and writes no `copy-difference` line (16.5). The token is compared in constant time, digest against digest, and
// appears on no line.
import { percentDecode } from "../params";
import { SYNTHETIC_AGENT_PREFIX } from "../request_class";
import { familyOf, uncompared } from "../routes";
import { rowStore } from "../row_store";
import { equalUnderTies, orderUndefined, parseJson, rowKey } from "../compare";
import { isListRoute, sortValuesOf } from "../sort_values";
import type { Answer, Env } from "../types";

export const COPY_LINES_PER_DAY = 1000;
// The server asked again, bounded per isolate: at most this many fetches in flight, and this
// many in one summary interval. A copy that differs past either is counted `not_compared`,
// so the server is never sent a burst of its own requests again (the 33 bulk pages at once
// of one client would otherwise be sent twice).
export const COPY_REFETCHES_IN_FLIGHT = 4;
export const COPY_REFETCHES_PER_INTERVAL = 100;
// The interval of the summary lines: the API latency lines' (lines.API_SUMMARY_S).
export const COPY_SUMMARY_S = 300;
// A line's path and each value on it are cut to this many bytes (interfaces 8.5).
export const VALUE_BYTES = 200;
const DAY_MS = 86_400_000;

export const TOKEN_HEADER = "x-statbotics-copy-token";
const ADDRESS_HEADER = "x-statbotics-address";
const STATUS_HEADER = "x-statbotics-server-status";
const SHA_HEADER = "x-statbotics-server-sha256";
// Every header of the server's answer a copy carries starts so; a forwarded request has none.
const SERVER_HEADER_PREFIX = "x-statbotics-server-";
const CLIENT_UA_HEADER = "x-statbotics-client-ua";

const NOT_AUTHENTICATED = JSON.stringify({ detail: "Not authenticated" });

// The settings the copy reads (interfaces 1: `COPY_TOKEN`, a secret, and `SERVER_ORIGIN`,
// the server's own run.app address), beside the row store for the publish number.
export type CopyEnv = Pick<Env, "ROW_STORE"> & { COPY_TOKEN?: string; SERVER_ORIGIN?: string };

// Where the lines go: the lines module's copy line and its flush.
export type CopySink = {
  line(message: string, attributes: Record<string, string | number | boolean>): void;
  flush(ctx: Background): void;
};

// The part of an invocation's context the copy uses: its background work.
export type Background = Pick<ExecutionContext, "waitUntil">;

// The isolate's clock and the server, which the tests stand in for.
export const clock = { now: (): number => Date.now() };
export const server = { fetch: (url: string): Promise<Response> => fetch(url) };

type Counts = {
  copies: number;
  equal: number;
  equal_under_ties: number;
  differ: number;
  server_changed: number;
  copy_failed: number;
  // A page of a list whose order the server leaves to its plan that differs: not judged
  // here (the live comparison reads both whole lists for it), and no difference line.
  order_undefined: number;
  // A copy that differs past the ceiling on asking the server again.
  not_compared: number;
};

// The isolate's state: the open interval's counts per address, the day's lines, and the
// server's fetches again in flight and in the open interval.
let interval: number | null = null;
let counts = new Map<string, Counts>();
let day = -1;
let linesToday = 0;
let refetchesInFlight = 0;
let refetchesInInterval = 0;

export function _resetForTests(): void {
  interval = null;
  counts = new Map();
  day = -1;
  linesToday = 0;
  refetchesInFlight = 0;
  refetchesInInterval = 0;
}

// `synthetic`: a copy of the synthetic test's request, compared and counted but written on
// no `copy-difference` line, since the synthetic test classifies its own (interfaces 16.5).
type Copy = { address: string; serverStatus: number; serverSha256: string; synthetic: boolean };

async function digest(text: string): Promise<ArrayBuffer> {
  return crypto.subtle.digest("SHA-256", new TextEncoder().encode(text));
}

async function sha256Hex(text: string): Promise<string> {
  return [...new Uint8Array(await digest(text))].map((b) => b.toString(16).padStart(2, "0")).join("");
}

async function tokenValid(given: string, env: CopyEnv): Promise<boolean> {
  const own = env.COPY_TOKEN;
  if (own === undefined || own === "") return false;
  const [a, b] = await Promise.all([digest(given), digest(own)]);
  return crypto.subtle.timingSafeEqual(a, b);
}

function header(request: Request, name: string): string {
  const value = request.headers.get(name);
  if (value === null || value === "") throw new Error(`a copy without the header ${name}`);
  return value;
}

function copyOf(request: Request): Copy {
  const status = header(request, STATUS_HEADER);
  if (!/^[1-5][0-9][0-9]$/.test(status)) throw new Error(`a copy whose header ${STATUS_HEADER} is not a status`);
  // Written by the proxies as 64 lowercase hex characters (interfaces 10).
  const sha = header(request, SHA_HEADER);
  if (!/^[0-9a-f]{64}$/.test(sha)) throw new Error(`a copy whose header ${SHA_HEADER} is not a SHA-256 in lowercase hex`);
  const agent = request.headers.get(CLIENT_UA_HEADER);
  return {
    address: header(request, ADDRESS_HEADER),
    serverStatus: Number(status),
    serverSha256: sha,
    synthetic: agent !== null && agent.startsWith(SYNTHETIC_AGENT_PREFIX),
  };
}

// An answer's content type as compared: an answer without the header is named so on both
// sides alike, and so differs from any answer that has one.
// A body that is a JSON list, or null (not JSON, or JSON of another shape).
function jsonList(text: string): unknown[] | null {
  const parsed = parseJson(text);
  return Array.isArray(parsed) ? parsed : null;
}

function contentTypeOf(r: Response): string {
  const value = r.headers.get("content-type");
  return value === null ? "no content-type" : value;
}

function cut(text: string, limit: number = VALUE_BYTES): string {
  const bytes = new TextEncoder().encode(text);
  if (bytes.length <= limit) return text;
  // Never inside a character: a partial last character is left out.
  return new TextDecoder().decode(bytes.slice(0, limit)).replace(/\uFFFD+$/, "");
}

function iso(ms: number): string {
  return new Date(ms).toISOString().replace(/\.\d{3}Z$/, "Z");
}

// The summary lines of the interval that has ended, one per address, then a fresh one.
function due(sink: CopySink, nowMs: number): void {
  const idx = Math.floor(nowMs / (COPY_SUMMARY_S * 1000));
  if (interval !== null && idx !== interval) {
    const start = iso(interval * COPY_SUMMARY_S * 1000);
    for (const [address, c] of counts) {
      sink.line(
        `Copy comparison: ${address}, ${c.copies} cop${c.copies === 1 ? "y" : "ies"} in ${COPY_SUMMARY_S / 60} min,` +
          ` ${c.equal} equal, ${c.equal_under_ties} equal under ties, ${c.differ} differ,` +
          ` ${c.server_changed} server changed, ${c.copy_failed} failed, ${c.order_undefined} of an order` +
          ` the server leaves open, ${c.not_compared} not compared`,
        { event: "copy-summary", address, interval_start: start, interval_s: COPY_SUMMARY_S, ...c },
      );
    }
    counts = new Map();
    refetchesInInterval = 0;
  }
  interval = idx;
}

function countsOf(address: string): Counts {
  let c = counts.get(address);
  if (c === undefined) {
    c = {
      copies: 0,
      equal: 0,
      equal_under_ties: 0,
      differ: 0,
      server_changed: 0,
      copy_failed: 0,
      order_undefined: 0,
      not_compared: 0,
    };
    counts.set(address, c);
  }
  return c;
}

/**
 * The answer to a request, as `answer` makes it; for a copy, its comparison with the
 * server's scheduled in the background. Throws for a copy that names no server status,
 * SHA-256 or address, or while `SERVER_ORIGIN` is unset: a fault of the deploy, which the
 * caller answers as any request that raises.
 */
export async function answerWithCopy(
  request: Request,
  env: CopyEnv,
  ctx: Background,
  answer: () => Promise<Response>,
  sink: CopySink,
): Promise<Response> {
  const given = request.headers.get(TOKEN_HEADER);
  if (given === null) return answer();
  if (!(await tokenValid(given, env))) {
    return new Response(NOT_AUTHENTICATED, { status: 401, headers: { "content-type": "application/json" } });
  }
  // A forwarded request (interfaces 16.4): the legacy proxy's client's own request, sent
  // with the token and no server's answer to compare with. Answered, never compared.
  if (![...request.headers.keys()].some((name) => name.startsWith(SERVER_HEADER_PREFIX))) return answer();
  // A passed-through path's body moves with every run, and a pipeline path is never asked
  // of the server from here (interfaces 16.5; the plan's decision 24).
  if (uncompared(percentDecode(new URL(request.url).pathname))) return answer();
  const origin = env.SERVER_ORIGIN;
  if (origin === undefined || origin === "") throw new Error("the setting SERVER_ORIGIN is not set");
  const facts = copyOf(request);
  const response = await answer();
  const body = await response.text();
  const worker: Answer = {
    status: response.status,
    contentType: contentTypeOf(response),
    body,
  };
  ctx.waitUntil(compare(request.url, origin, facts, worker, env, ctx, sink));
  return new Response(body, response);
}

async function compare(
  requestUrl: string,
  origin: string,
  facts: Copy,
  worker: Answer,
  env: CopyEnv,
  ctx: Background,
  sink: CopySink,
): Promise<void> {
  due(sink, clock.now());
  const c = countsOf(facts.address);
  c.copies += 1;
  try {
    if (worker.status === facts.serverStatus && (await sha256Hex(worker.body)) === facts.serverSha256) {
      c.equal += 1;
      return;
    }
    const url = new URL(requestUrl);
    if (refetchesInFlight >= COPY_REFETCHES_IN_FLIGHT || refetchesInInterval >= COPY_REFETCHES_PER_INTERVAL) {
      c.not_compared += 1;
      return;
    }
    refetchesInFlight += 1;
    refetchesInInterval += 1;
    let serverAnswer: Answer;
    try {
      const again = await server.fetch(`${origin}${url.pathname}${url.search}`);
      serverAnswer = { status: again.status, contentType: contentTypeOf(again), body: await again.text() };
    } finally {
      refetchesInFlight -= 1;
    }
    if (serverAnswer.status !== facts.serverStatus || (await sha256Hex(serverAnswer.body)) !== facts.serverSha256) {
      c.server_changed += 1;
      return;
    }
    let verdict = equalUnderTies(url, serverAnswer, worker);
    if (verdict.kind === "differ") {
      const metric = url.searchParams.getAll("metric").at(-1);
      const rows = [jsonList(serverAnswer.body), jsonList(worker.body)];
      if (metric !== undefined && rows[0] !== null && rows[1] !== null && isListRoute(url.pathname)) {
        // Judged as the live comparison judges: by the row store's sort values, which the
        // answers do not all show.
        const keys = [...new Set(rows.flat().map((r) => rowKey(url.pathname, r)).filter((k): k is string => k !== undefined))];
        const values = await sortValuesOf(env, url.pathname, metric, keys);
        verdict = equalUnderTies(url, serverAnswer, worker, (k) => values.get(k));
      } else if (orderUndefined(url) && (url.searchParams.has("limit") || url.searchParams.has("offset"))) {
        c.order_undefined += 1;
        return;
      }
    }
    if (verdict.kind === "equal") c.equal += 1;
    else if (verdict.kind === "ties") c.equal_under_ties += 1;
    else {
      c.differ += 1;
      if (!facts.synthetic) await differenceLine(url, facts, serverAnswer, worker, verdict, env, sink);
    }
  } catch (e) {
    c.copy_failed += 1;
    throw e;
  } finally {
    sink.flush(ctx);
  }
}

async function differenceLine(
  url: URL,
  facts: Copy,
  serverAnswer: Answer,
  worker: Answer,
  verdict: { pointer?: string; a?: string; b?: string },
  env: CopyEnv,
  sink: CopySink,
): Promise<void> {
  const today = Math.floor(clock.now() / DAY_MS);
  if (today !== day) {
    day = today;
    linesToday = 0;
  }
  if (linesToday >= COPY_LINES_PER_DAY) return;
  linesToday += 1;
  const inForce = await rowStore(env as Env, "main").inForce();
  const path = cut(`${url.pathname}${url.search}`);
  const pointer = verdict.pointer === undefined ? "" : verdict.pointer;
  const attrs: Record<string, string | number | boolean> = {
    event: "copy-difference",
    address: facts.address,
    family: familyOf(percentDecode(url.pathname)),
    path,
    server_status: serverAnswer.status,
    worker_status: worker.status,
    pointer,
    in_force: inForce,
  };
  // A side with nothing at the pointer has no value on the line.
  if (verdict.a !== undefined) attrs.server_value = cut(verdict.a);
  if (verdict.b !== undefined) attrs.worker_value = cut(verdict.b);
  const at = pointer === "" ? "the whole answer" : pointer;
  sink.line(`Copy differs: ${path} at ${at} (server ${attrs.server_value}, API Worker ${attrs.worker_value})`, attrs);
}
