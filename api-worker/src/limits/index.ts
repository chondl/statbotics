// The limits on heavy clients (the design's "Heavy clients"; interfaces 8.4 and 10).
//
// A client is its IP address and user agent, named by its client id, a keyed hash that
// cannot be turned back into the address. Two limits:
// - a cap of 4 requests in flight, exact: each client has one `ClientQueue` object, and
//   each of its requests enters it before it is answered and leaves it after; a request
//   beyond the cap waits in that queue for up to 30 s and is then answered 429;
// - a budget of 600 requests a minute: acting, counted in each isolate separately; past it
//   the request is answered 429 with the time to wait. The line's figure is the queue
//   object's own count, every request of the client, whichever isolate it reached.
// With `LIMITS_ACT` 0 (phase 2) nothing waits and nothing is refused: the queue counts what
// would have waited or been refused, as if the cap held, and writes one `client-limits` line
// per client per five-minute interval in which it made a request. It then sets no timer and
// holds no call open, so nothing keeps its object awake between a client's requests: what
// would have waited past 30 s is found at the queue's next call. With `LIMITS_ACT` 1 the
// same counts are what waited and what was refused.
//
// A copy from a proxy (interfaces 10) is the proxy's client's request: only a request with
// a valid copy token, compared in constant time, is identified by its
// `x-statbotics-client-*` headers; any other by its own address and user agent.
import { DurableObject } from "cloudflare:workers";
import { API_SLOW_S, BOUNDS, BUCKETS, bucketOf, percentile } from "../latency";
import { writeLine } from "./sink";
// The copy token's one comparison, constant time (the phase 3 review's finding 13).
import { carriesCopyToken } from "../request_class";

export const CAP_IN_FLIGHT = 4;
export const QUEUE_WAIT_MS = 30_000;
export const BUDGET_PER_MINUTE = 600;
export const INTERVAL_MS = 5 * 60_000;
export const USER_AGENT_BYTES = 120;
// A ticket not left this long after it entered is dropped at the queue's next call and
// counted (`tickets_dropped`): longer than any answer takes, so only a ticket whose leave
// was lost (an invocation that ended, a failed call) is dropped.
export const TICKET_STALE_MS = 10 * 60_000;
const MINUTE_MS = 60_000;
const TOO_MANY = JSON.stringify({ detail: "Too Many Requests" });
// What the client id's key is derived from the Worker's secret with (HMAC-SHA-256).
const CLIENT_ID_LABEL = "statbotics client id v1";

/** Time as the limits read it: the tests move it, with the timers. */
export interface Clock {
  now(): number;
  /** Calls `fn` after `ms`; the function returned cancels it. */
  after(ms: number, fn: () => void): () => void;
}

export const realClock: Clock = {
  now: () => Date.now(),
  after: (ms, fn) => {
    const handle = setTimeout(fn, ms);
    return () => clearTimeout(handle);
  },
};

/** The bindings and settings the limits read (part of Env since the phase 2 join). */
export interface LimitsEnv {
  CLIENT_QUEUE: DurableObjectNamespace<ClientQueue>;
  LIMITS_ACT: string;
  COPY_TOKEN?: string;
  // The secret the client id's key is derived from (the row store's token, which the
  // Worker holds already); never written anywhere.
  ROW_STORE_TOKEN?: string;
}

export type EnterFacts = {
  client: string;
  /** This isolate's count of the client's requests in the current minute, this one included. */
  perMinute: number;
  acting: boolean;
  userAgent: string;
  country: string;
  asOrg: string;
};

/**
 * The queue object's own account of one `enter`, so a slow `queue_ms` can be told apart:
 * its time inside the object (`objectMs`: from the call's arrival to its answer, the start's
 * storage read and any wait for a turn included), the object's age at the call, whether the
 * call was this instance's first `enter` (a start), how long the start's storage read took,
 * and how long the object's latest write took to be confirmed (`syncMs`: an answer leaves the
 * object only once the writes before it are confirmed, Cloudflare's output gate; null until
 * one was measured). The time outside the object, `queue_ms − objectMs`, is the call's
 * journey to the object and back with that confirmation.
 */
export type ObjectTiming = { objectMs: number; ageMs: number; first: boolean; readyMs: number; syncMs: number | null };

export type Entered = {
  /** The request's place in the queue, to leave by; null when refused. */
  ticket: string | null;
  outcome: "go" | "refused-queue" | "refused-budget";
  /** How long the request waited for its turn in the queue (0 when it went at once). */
  waitedMs: number;
  /** The object's account (`KeptLimits`); absent from a bare `ClientLimits`. */
  object?: ObjectTiming;
};

/** What a request's line carries of its `enter`: its wait for a turn and the object's account. */
export type QueueFacts = { waitedMs: number } & ObjectTiming;

export type ClientLimitsLine = { message: string; attributes: Record<string, string | number | boolean> };

export type Identity = { ip: string; userAgent: string; copy: boolean };

/**
 * An answered request's latency at the Worker, its time waiting on the row store, whether it
 * was a bulk page (its line's `size`, interfaces 16.7), and how many times the row store's
 * read for it was tried again (store_read.ts).
 */
export type Latency = { durationMs: number; storeWaitMs: number; bulk: boolean; storeRetries: number };

export type Admission = {
  client: string;
  /** A 429 to answer instead of the request (only with `LIMITS_ACT` 1), or null. */
  response: Response | null;
  /** What the queue added to the request, in milliseconds: the figure for the request's line. */
  queueMs: number;
  /**
   * The queue's account of it, for the request's line; null when the object gave none (an
   * object of the release before, during a deploy).
   */
  queue: QueueFacts | null;
  /** Leaves the queue with the answer's latency; call it once the answer is made, and keep the invocation open for it (`ctx.waitUntil` inside `observed`). */
  done: (latency: Latency) => Promise<void>;
};

// --- who a client is ----------------------------------------------------------------------

async function hmac(key: ArrayBuffer | Uint8Array, text: string): Promise<ArrayBuffer> {
  const k = await crypto.subtle.importKey("raw", key, { name: "HMAC", hash: "SHA-256" }, false, ["sign"]);
  return crypto.subtle.sign("HMAC", k, new TextEncoder().encode(text));
}

// The key of the client id, derived once per isolate and secret.
let derived: { secret: string; key: ArrayBuffer } | null = null;

/**
 * The first 16 hex of HMAC-SHA-256 of `ip + "\n" + user_agent`, keyed by a key derived from
 * the Worker's secret: the same client has the same id on every line, and no one without
 * the secret can try addresses against it.
 */
export async function clientId(ip: string, userAgent: string, secret: string | undefined): Promise<string> {
  if (secret === undefined || secret === "") {
    throw new Error("limits: the setting ROW_STORE_TOKEN is not set, so no client id can be made");
  }
  if (derived === null || derived.secret !== secret) {
    derived = { secret, key: await hmac(new TextEncoder().encode(secret), CLIENT_ID_LABEL) };
  }
  const bytes = new Uint8Array(await hmac(derived.key, `${ip}\n${userAgent}`));
  return [...bytes.slice(0, 8)].map((b) => b.toString(16).padStart(2, "0")).join("");
}

export type Named = { who: Identity; client: string };

/** The request's client and its id, made once per request (index.ts's line and `admit` share it). */
export async function clientOf(request: Request, env: Pick<LimitsEnv, "COPY_TOKEN" | "ROW_STORE_TOKEN">): Promise<Named> {
  const who = await identify(request, env.COPY_TOKEN);
  return { who, client: await clientId(who.ip, who.userAgent, env.ROW_STORE_TOKEN) };
}

function header(request: Request, name: string): string {
  const value = request.headers.get(name);
  if (value === null) throw new Error(`limits: the request has no ${name} header`);
  return value;
}

/**
 * The request's client. A client that sends no user agent is its address and an empty
 * agent; a request without its address (which Cloudflare always sets, and the proxy always
 * copies) is an error, never a client of its own.
 */
export async function identify(request: Request, copyToken: string | undefined): Promise<Identity> {
  if (await carriesCopyToken(request, { COPY_TOKEN: copyToken })) {
    return {
      ip: header(request, "x-statbotics-client-ip"),
      userAgent: request.headers.get("x-statbotics-client-ua") ?? "",
      copy: true,
    };
  }
  return { ip: header(request, "cf-connecting-ip"), userAgent: request.headers.get("user-agent") ?? "", copy: false };
}

function cfText(request: Request, field: "country" | "asOrganization"): string {
  const cf = request.cf as Record<string, unknown> | undefined;
  const value = cf?.[field];
  return typeof value === "string" ? value : "none";
}

// --- the budget, counted in this isolate for acting ------------------------------------------

let minute = -1;
let perMinute = new Map<string, number>();

function countInMinute(client: string, now: number): number {
  const m = Math.floor(now / MINUTE_MS);
  if (m !== minute) {
    minute = m;
    perMinute = new Map();
  }
  const n = (perMinute.get(client) ?? 0) + 1;
  perMinute.set(client, n);
  return n;
}

/** Tests: a fresh isolate. */
export function _resetForTests(): void {
  minute = -1;
  perMinute = new Map();
  derived = null;
}

function switchOn(value: string, name: string): boolean {
  if (value === "1") return true;
  if (value === "0") return false;
  throw new Error(`the setting ${name} is neither 0 nor 1`);
}

function tooMany(retryAfterS: number | null): Response {
  const headers: Record<string, string> = { "content-type": "application/json" };
  if (retryAfterS !== null) headers["retry-after"] = String(retryAfterS);
  return new Response(TOO_MANY, { status: 429, headers });
}

/**
 * Passes a request through its client's queue before it is answered. With `LIMITS_ACT` 0
 * the answer is never held or refused; with 1 it waits its turn, and a 429 is returned
 * when it waited 30 s or the isolate's budget for the client is spent.
 */
export async function admit(
  request: Request,
  env: LimitsEnv,
  ctx: ExecutionContext,
  clock: Clock = realClock,
  named: Promise<Named> = clientOf(request, env),
): Promise<Admission> {
  const started = clock.now();
  const acting = switchOn(env.LIMITS_ACT, "LIMITS_ACT");
  const { who, client } = await named;
  const count = countInMinute(client, started);
  const stub = env.CLIENT_QUEUE.get(env.CLIENT_QUEUE.idFromName(client));
  const entered = await stub.enter({
    client,
    perMinute: count,
    acting,
    userAgent: who.userAgent,
    country: cfText(request, "country"),
    asOrg: cfText(request, "asOrganization"),
  });
  const queueMs = clock.now() - started;
  const queue = entered.object === undefined ? null : { waitedMs: entered.waitedMs, ...entered.object };
  const ticket = entered.ticket;
  const done = (latency: Latency): Promise<void> => {
    if (ticket === null) return Promise.resolve();
    // The caller keeps the invocation open for it, inside `observed`, so a failed leave is
    // reported (index.ts); a bare waitUntil here would lose its rejection.
    return stub.leave(ticket, latency);
  };
  let response: Response | null = null;
  if (entered.outcome === "refused-budget") {
    response = tooMany(Math.ceil((MINUTE_MS - (started % MINUTE_MS)) / 1000));
  } else if (entered.outcome === "refused-queue") {
    response = tooMany(null);
  }
  return { client, response, queueMs, queue, done };
}

// --- one client's queue and its figures -------------------------------------------------------

/** One interval's figures, as kept between the queue object's starts. */
export type Figures = {
  client: string;
  start: number;
  requests: number;
  maxInFlight: number;
  maxPerMinute: number;
  wouldWait: number;
  // The longest and the total time a request waited (or, without acting, would have).
  wouldWaitMsMax: number;
  wouldWaitMsTotal: number;
  wouldRefuseQueue: number;
  wouldRefuseBudget: number;
  ticketsDropped: number;
  acting: boolean;
  userAgent: string;
  country: string;
  asOrg: string;
  // The interval's answered requests: their latency at the Worker in the latency lines'
  // buckets (lines.BOUNDS) and its maximum, and their time waiting on the row store.
  answered: number;
  latency: number[];
  latencyMaxMs: number;
  // Those of 1 s or more (lines.API_SLOW_S), each of which has a slow line.
  slow: number;
  storeWaitMsMax: number;
  storeWaitMsTotal: number;
  // The answered requests by size, and the bulk pages' latency in the same buckets and its
  // maximum: the complete record a latency verdict per size is read from.
  answeredOrdinary: number;
  answeredBulk: number;
  latencyBulk: number[];
  latencyBulkMaxMs: number;
  // The times the row store's reads for the interval's answered requests were tried again
  // (store_read.ts): each also a `store-retry` line.
  storeRetries: number;
};

/** Who the figures are of, as the client's last enter gave it. */
type ClientFacts = Pick<Figures, "client" | "acting" | "userAgent" | "country" | "asOrg">;

function factsOf(f: Figures): ClientFacts {
  return { client: f.client, acting: f.acting, userAgent: f.userAgent, country: f.country, asOrg: f.asOrg };
}

// The latency buckets' names on the line: the API latency lines' (lines.BUCKETS), prefixed
// `lat_` (and `lat_bulk_` for the bulk pages'), over the same bounds (lines.BOUNDS).
const LAT_BUCKETS = BUCKETS.map((b) => `lat_${b}`);
const LAT_BULK_BUCKETS = BUCKETS.map((b) => `lat_bulk_${b}`);

type SizeKeys = "answeredOrdinary" | "answeredBulk" | "latencyBulk" | "latencyBulkMaxMs";
type LatencyKeys = "answered" | "latency" | "latencyMaxMs" | "slow" | "storeWaitMsMax" | "storeWaitMsTotal";
type RetryKeys = "storeRetries";

function noSizes(): Pick<Figures, SizeKeys> {
  return { answeredOrdinary: 0, answeredBulk: 0, latencyBulk: new Array<number>(LAT_BULK_BUCKETS.length).fill(0), latencyBulkMaxMs: 0 };
}

function noLatency(): Pick<Figures, LatencyKeys | SizeKeys | RetryKeys> {
  return { answered: 0, latency: new Array<number>(LAT_BUCKETS.length).fill(0), latencyMaxMs: 0, slow: 0, storeWaitMsMax: 0, storeWaitMsTotal: 0, ...noSizes(), storeRetries: 0 };
}

type OlderFigures = Omit<Figures, RetryKeys> | Omit<Figures, SizeKeys | RetryKeys> | Omit<Figures, LatencyKeys | SizeKeys | RetryKeys>;

/**
 * Figures kept by a release before latency was counted carry none: their interval goes on
 * with no latency counted for the requests answered before the deploy, which is what that
 * release measured. Figures kept before the split by size count those requests in
 * `answered` and in neither size, so the line's `answered` exceeds `answered_ordinary` +
 * `answered_bulk` by them, and the readers leave such a line out of a verdict by size.
 * Figures kept before the row store's retries were counted carry none: that release tried
 * no read again.
 */
export function keptFigures(saved: Figures | OlderFigures): Figures {
  if ("storeRetries" in saved) return saved;
  if ("answeredBulk" in saved) return { ...saved, storeRetries: 0 };
  if ("latency" in saved) return { ...saved, ...noSizes(), storeRetries: 0 };
  return { ...saved, ...noLatency() };
}

function latencyPercentile(f: Figures, p: number): number {
  return percentile(f.latency, BOUNDS, p, f.latencyMaxMs / 1000);
}


type Ticket = {
  arrived: number;
  state: "admitted" | "waiting" | "past-wait";
  cancel: (() => void) | null;
  resolve: ((e: Entered) => void) | null;
};

function cut(text: string, limit: number): string {
  const bytes = new TextEncoder().encode(text);
  if (bytes.length <= limit) return text;
  // Never inside a character: a partial last character is left out.
  return new TextDecoder().decode(bytes.slice(0, limit)).replace(/\uFFFD+$/, "");
}

function iso(ms: number): string {
  return new Date(ms).toISOString().replace(/\.\d{3}Z$/, "Z");
}

// Close to a limit: the cap reached (the next request would wait), or 80% of the budget.
export const CLOSE_PER_MINUTE = 480;

export type LimitsState = "refused" | "queued" | "close" | "clear";

/**
 * Whether the client was at a limit in the interval, the first that holds: `refused` (a
 * 429), `queued` (a request waited), `close` (`max_in_flight` at the cap, or 480 or more in
 * a minute), else `clear`. Without acting, what would have waited or been refused.
 */
export function limitsState(f: Figures): LimitsState {
  if (f.wouldRefuseQueue + f.wouldRefuseBudget > 0) return "refused";
  if (f.wouldWait > 0) return "queued";
  if (f.maxInFlight >= CAP_IN_FLIGHT || f.maxPerMinute >= CLOSE_PER_MINUTE) return "close";
  return "clear";
}

/** The `client-limits` line of one client's interval (interfaces 8.4). It holds no address. */
export function lineOf(f: Figures): ClientLimitsLine {
  const state = limitsState(f);
  const attributes = {
    event: "client-limits",
    client: f.client,
    user_agent: cut(f.userAgent, USER_AGENT_BYTES),
    country: f.country,
    as_org: f.asOrg,
    interval_start: iso(f.start),
    requests: f.requests,
    max_in_flight: f.maxInFlight,
    max_per_minute: f.maxPerMinute,
    would_wait: f.wouldWait,
    would_wait_ms_max: f.wouldWaitMsMax,
    would_wait_ms_total: f.wouldWaitMsTotal,
    would_refuse_queue: f.wouldRefuseQueue,
    would_refuse_budget: f.wouldRefuseBudget,
    tickets_dropped: f.ticketsDropped,
    acting: f.acting ? 1 : 0,
    limits_state: state,
    answered: f.answered,
    lat_p50_s: latencyPercentile(f, 0.5),
    lat_p99_s: latencyPercentile(f, 0.99),
    lat_max_s: Math.round(f.latencyMaxMs) / 1000,
    lat_slow: f.slow,
    store_wait_ms_max: Math.round(f.storeWaitMsMax),
    store_wait_ms_total: Math.round(f.storeWaitMsTotal),
    ...Object.fromEntries(LAT_BUCKETS.map((b, i) => [b, f.latency[i]])),
    answered_ordinary: f.answeredOrdinary,
    answered_bulk: f.answeredBulk,
    lat_bulk_max_s: Math.round(f.latencyBulkMaxMs) / 1000,
    ...Object.fromEntries(LAT_BULK_BUCKETS.map((b, i) => [b, f.latencyBulk[i]])),
    store_retries: f.storeRetries,
  };
  const message =
    `Client limits: ${f.client}, ${f.requests} request${f.requests === 1 ? "" : "s"} in 5 min,` +
    ` at most ${f.maxInFlight} in flight (cap ${CAP_IN_FLIGHT}) and ${f.maxPerMinute} in a minute` +
    ` (budget ${BUDGET_PER_MINUTE}); ${f.wouldWait} ${f.acting ? "waited" : "would have waited"}` +
    ` (at most ${Math.round(f.wouldWaitMsMax / 1000)} s),` +
    ` ${f.wouldRefuseQueue + f.wouldRefuseBudget} ${f.acting ? "refused" : "would have been refused"};` +
    ` p99 ${latencyPercentile(f, 0.99)} s, max ${Math.round(f.latencyMaxMs) / 1000} s; ${state}`;
  return { message, attributes };
}

/**
 * One client's queue: its requests in flight, those waiting, and the current interval's
 * figures. Without acting, a request beyond the cap is answered at once but stays in the
 * queue's order as if it waited, so a later end of an earlier request is when it would have
 * started; one still in that order 30 s after it arrived would have been refused, which the
 * queue finds at its next call (no timer: nothing keeps the object awake for it).
 */
export class ClientLimits {
  private tickets = new Map<string, Ticket>();
  private order: string[] = [];
  private admitted = 0;
  private figures: Figures | null;
  // The client's requests in the current minute, every isolate's (the line's figure).
  private minute = -1;
  private inMinute = 0;
  // The client this object queues and its facts (the last enter's), known from its kept
  // interval or its first enter: every interval's figures carry them, also one opened by an
  // answer, a wait's end or a refusal after the interval its requests entered in.
  private who: ClientFacts | null;

  constructor(
    private clock: Clock,
    private write: (line: ClientLimitsLine) => void,
    saved: Figures | null = null,
    private changed: (f: Figures | null) => void = () => undefined,
  ) {
    this.figures = saved;
    this.who = saved === null ? null : factsOf(saved);
  }

  /** The requests waiting their turn (or, without acting, in its order). */
  waiting(): number {
    return this.order.length;
  }

  /** When the current interval ends, or null with none open. */
  intervalEnd(): number | null {
    return this.figures === null ? null : this.figures.start + INTERVAL_MS;
  }

  /** Writes the interval's line once it has ended. */
  close(): void {
    this.expire();
    const f = this.figures;
    if (f === null || this.clock.now() < f.start + INTERVAL_MS) return;
    this.figures = null;
    this.changed(null);
    if (f.requests > 0 || f.answered > 0 || f.wouldRefuseQueue > 0 || f.ticketsDropped > 0) this.write(lineOf(f));
  }

  private current(who: ClientFacts): Figures {
    this.close();
    return this.opened(who);
  }

  // The open interval's figures, or new ones for the clock's interval with none open; it
  // closes nothing, so `expire` (inside `close`) counts what it finds into the interval
  // being closed, before its line is written.
  private opened(who: ClientFacts): Figures {
    if (this.figures === null) {
      this.figures = {
        start: Math.floor(this.clock.now() / INTERVAL_MS) * INTERVAL_MS,
        requests: 0,
        // Requests still in flight from the interval before count in this one.
        maxInFlight: this.tickets.size,
        maxPerMinute: 0,
        wouldWait: 0,
        wouldWaitMsMax: 0,
        wouldWaitMsTotal: 0,
        wouldRefuseQueue: 0,
        wouldRefuseBudget: 0,
        ticketsDropped: 0,
        ...who,
        ...noLatency(),
      };
    }
    return this.figures;
  }

  // The figures a ticket's wait is counted in when it ends: the open interval's, or a new
  // one's when the interval its request entered in was closed meanwhile. A ticket exists
  // only after an enter, so its client is known.
  private waitFigures(): Figures {
    if (this.who === null) throw new Error("limits: a ticket of a queue that has seen no enter");
    return this.opened(this.who);
  }

  // A request's wait has ended (it started, was refused, or, without acting, was answered
  // before its turn): it counts as one that waited, with the time it waited when that is
  // known, in the interval in which the wait ended, so a line's waits and their times are
  // the same requests.
  private waitEnded(ms: number | null): Figures {
    const f = this.waitFigures();
    f.wouldWait += 1;
    if (ms !== null) this.waited(f, ms);
    return f;
  }

  // An answered request's latency, counted in the interval in which it is answered. A leave
  // that reaches an object started again since its enter, which has seen no request of the
  // client yet, is not counted: the object does not know whose line it would be.
  private answered(latency: Latency): void {
    if (this.who === null) return;
    const f = this.current(this.who);
    const seconds = Math.max(0, latency.durationMs) / 1000;
    f.answered += 1;
    f.latency[bucketOf(BOUNDS, seconds)] += 1;
    f.latencyMaxMs = Math.max(f.latencyMaxMs, latency.durationMs);
    if (seconds >= API_SLOW_S) f.slow += 1;
    f.storeWaitMsMax = Math.max(f.storeWaitMsMax, latency.storeWaitMs);
    f.storeWaitMsTotal += latency.storeWaitMs;
    // A leave sent by an isolate of the release before (during a deploy) carries no retries:
    // that release tried no read again.
    if (latency.storeRetries !== undefined) f.storeRetries += latency.storeRetries;
    if (latency.bulk) {
      f.answeredBulk += 1;
      f.latencyBulk[bucketOf(BOUNDS, seconds)] += 1;
      f.latencyBulkMaxMs = Math.max(f.latencyBulkMaxMs, latency.durationMs);
    } else f.answeredOrdinary += 1;
    this.changed(f);
  }

  private waited(f: Figures, ms: number): void {
    f.wouldWaitMsMax = Math.max(f.wouldWaitMsMax, ms);
    f.wouldWaitMsTotal += ms;
  }

  // Without acting: every request in the order that has been there 30 s would have been
  // refused then. Any ticket not left within TICKET_STALE_MS is dropped (its leave was lost).
  private expire(): void {
    const now = this.clock.now();
    for (const id of [...this.order]) {
      const t = this.tickets.get(id) as Ticket;
      if (t.resolve === null && now - t.arrived >= QUEUE_WAIT_MS) this.pastWait(id);
    }
    for (const [id, t] of [...this.tickets]) {
      if (now - t.arrived < TICKET_STALE_MS || !this.tickets.has(id)) continue;
      const f = this.figures;
      if (f !== null) {
        f.ticketsDropped += 1;
        this.changed(f);
      }
      this.remove(id);
    }
  }

  enter(e: EnterFacts): Promise<Entered> {
    const now = this.clock.now();
    this.who = { client: e.client, acting: e.acting, userAgent: e.userAgent, country: e.country, asOrg: e.asOrg };
    const f = this.current(this.who);
    Object.assign(f, this.who);
    f.requests += 1;
    const m = Math.floor(now / MINUTE_MS);
    if (m !== this.minute) {
      this.minute = m;
      this.inMinute = 0;
    }
    this.inMinute += 1;
    f.maxPerMinute = Math.max(f.maxPerMinute, this.inMinute);
    // Acting refuses by the isolate's count (the design's budget, kept at each location);
    // the line counts what the client sent, every isolate's.
    if (e.acting ? e.perMinute > BUDGET_PER_MINUTE : this.inMinute > BUDGET_PER_MINUTE) {
      f.wouldRefuseBudget += 1;
      if (e.acting) {
        this.changed(f);
        return Promise.resolve({ ticket: null, outcome: "refused-budget", waitedMs: 0 });
      }
    }
    const id = crypto.randomUUID();
    const t: Ticket = { arrived: now, state: "admitted", cancel: null, resolve: null };
    this.tickets.set(id, t);
    f.maxInFlight = Math.max(f.maxInFlight, this.tickets.size);
    if (this.admitted < CAP_IN_FLIGHT && this.order.length === 0) {
      this.admitted += 1;
      this.changed(f);
      return Promise.resolve({ ticket: id, outcome: "go", waitedMs: 0 });
    }
    t.state = "waiting";
    this.order.push(id);
    this.changed(f);
    // Without acting it is answered at once, waiting for nothing.
    if (!e.acting) return Promise.resolve({ ticket: id, outcome: "go", waitedMs: 0 });
    t.cancel = this.clock.after(QUEUE_WAIT_MS, () => this.pastWait(id));
    return new Promise((resolve) => {
      t.resolve = resolve;
    });
  }

  private pastWait(id: string): void {
    const t = this.tickets.get(id);
    if (t === undefined || t.state !== "waiting") return;
    this.order = this.order.filter((x) => x !== id);
    t.cancel = null;
    const f = this.waitEnded(QUEUE_WAIT_MS);
    f.wouldRefuseQueue += 1;
    this.changed(f);
    if (t.resolve !== null) {
      // Acting: refused, and no longer in flight.
      this.tickets.delete(id);
      t.resolve({ ticket: null, outcome: "refused-queue", waitedMs: this.clock.now() - t.arrived });
    } else {
      // Not acting: it is being answered; it leaves when its answer is made.
      t.state = "past-wait";
    }
  }

  /** A request's answer is made: it leaves the queue, and its latency is counted. A ticket
   * this object never gave, or already dropped, removes nothing. */
  leave(id: string, latency: Latency): void {
    // What passed its 30 s before now is judged first, so no request is promoted late.
    this.expire();
    this.remove(id);
    this.answered(latency);
  }

  private remove(id: string): void {
    const t = this.tickets.get(id);
    if (t === undefined) return;
    this.tickets.delete(id);
    if (t.cancel !== null) t.cancel();
    if (t.state === "waiting") {
      // Without acting, answered before its turn: it would have waited at least until now,
      // how long more is not known.
      this.order = this.order.filter((x) => x !== id);
      this.changed(this.waitEnded(null));
    }
    if (t.state === "admitted") {
      this.admitted -= 1;
      this.promote();
    }
  }

  private promote(): void {
    while (this.admitted < CAP_IN_FLIGHT && this.order.length > 0) {
      const id = this.order.shift() as string;
      const t = this.tickets.get(id) as Ticket;
      if (t.cancel !== null) t.cancel();
      t.cancel = null;
      t.state = "admitted";
      this.admitted += 1;
      const waited = this.clock.now() - t.arrived;
      this.changed(this.waitEnded(waited));
      if (t.resolve !== null) t.resolve({ ticket: id, outcome: "go", waitedMs: waited });
    }
  }
}

/** The part of a Durable Object's state the queue uses. */
export interface QueueState {
  storage: {
    get<T>(key: string): Promise<T | undefined>;
    put<T>(key: string, value: T): Promise<void>;
    delete(key: string): Promise<boolean>;
    setAlarm(at: number): Promise<void>;
    /** Resolves once every write made so far is confirmed. */
    sync(): Promise<void>;
  };
  waitUntil(promise: Promise<unknown>): void;
}

/**
 * One client's queue with its interval's figures kept in the object's storage, so its line
 * is written by the alarm at the interval's end even when the object was started again
 * meanwhile. Requests in flight are not kept: their tickets are random, so a request that
 * entered before a restart and leaves after it removes nothing of the new object's.
 */
export class KeptLimits {
  private core: ClientLimits;
  private alarmAt: number | null = null;
  readonly ready: Promise<void>;
  // The object's account of each `enter` (ObjectTiming).
  private readonly startedAt: number;
  private readyMs = 0;
  private entered = false;
  private syncMs: number | null = null;
  private syncing = false;

  constructor(
    private state: QueueState,
    private clock: Clock,
    private writer: (line: ClientLimitsLine) => void,
  ) {
    const startedAt = clock.now();
    this.startedAt = startedAt;
    this.core = this.made(null);
    this.ready = (async () => {
      const saved = await state.storage.get<Figures>("interval");
      this.core = this.made(saved === undefined ? null : keptFigures(saved));
      this.alarmAt = this.core.intervalEnd();
      this.readyMs = clock.now() - startedAt;
    })();
  }

  // How long a write takes to be confirmed, measured on one write at a time.
  private timeSync(): void {
    if (this.syncing) return;
    this.syncing = true;
    const t = this.clock.now();
    this.state.waitUntil(
      this.state.storage.sync().then(
        () => {
          this.syncMs = this.clock.now() - t;
          this.syncing = false;
        },
        (err: unknown) => {
          this.syncing = false;
          throw err;
        },
      ),
    );
  }

  private made(saved: Figures | null): ClientLimits {
    return new ClientLimits(this.clock, this.writer, saved, (f) => this.keep(f));
  }

  private keep(f: Figures | null): void {
    const storage = this.state.storage;
    if (f === null) {
      this.state.waitUntil(storage.delete("interval"));
      return;
    }
    this.state.waitUntil(storage.put("interval", f));
    const end = f.start + INTERVAL_MS;
    if (this.alarmAt !== end) {
      this.alarmAt = end;
      this.state.waitUntil(storage.setAlarm(end));
    }
    this.timeSync();
  }

  async enter(e: EnterFacts): Promise<Entered> {
    const arrived = this.clock.now();
    const first = !this.entered;
    this.entered = true;
    await this.ready;
    const entered = await this.core.enter(e);
    const object: ObjectTiming = {
      objectMs: this.clock.now() - arrived,
      ageMs: arrived - this.startedAt,
      first,
      readyMs: this.readyMs,
      syncMs: this.syncMs,
    };
    return { ...entered, object };
  }

  async leave(ticket: string, latency: Latency): Promise<void> {
    await this.ready;
    this.core.leave(ticket, latency);
  }

  async alarm(): Promise<void> {
    await this.ready;
    this.alarmAt = null;
    this.core.close();
    // An alarm that ran before its interval's end is set again for that end.
    const end = this.core.intervalEnd();
    if (end !== null) {
      this.alarmAt = end;
      await this.state.storage.setAlarm(end);
    }
  }
}

/** The `ClientQueue` Durable Object (binding `CLIENT_QUEUE`), one per client id. */
export class ClientQueue extends DurableObject {
  private kept: KeptLimits;

  constructor(ctx: DurableObjectState, env: unknown) {
    super(ctx, env as never);
    this.kept = new KeptLimits(ctx, realClock, (line) => writeLine(line, ctx));
    void ctx.blockConcurrencyWhile(() => this.kept.ready);
  }

  enter(e: EnterFacts): Promise<Entered> {
    return this.kept.enter(e);
  }

  leave(ticket: string, latency: Latency): Promise<void> {
    return this.kept.leave(ticket, latency);
  }

  alarm(): Promise<void> {
    return this.kept.alarm();
  }
}
