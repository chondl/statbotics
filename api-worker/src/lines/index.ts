// The API Worker's log lines and errors to Sentry (interfaces, section 8): the API latency
// lines in the server's shapes (backend/src/failures/api_lines.py), the publish probe's
// and the idle probe's lines, one Sentry error per route family and cause a day, and the
// test report. Everything goes to the server's Sentry project through @sentry/cloudflare,
// attribute `part: "api-worker"`.
//
// On the request path a call only counts into this isolate's figures or hands a line to
// the SDK, which holds it; `flush(ctx)` sends what is due inside the invocation's
// `waitUntil`. A line that cannot be built or sent is counted in `lines_dropped`, carried
// by every later summary line of the isolate, and fails no answer (`safely`, on the
// allowed-fallbacks list).
//
// With `SENTRY_DSN` empty no client is made and nothing is sent, as the server does with
// its own `SENTRY_DSN` empty (backend/src/failures/sentry.py); `make ship` always passes
// the server project's DSN, and `make api-worker-sentry-test` reads a line back.
import * as Sentry from "@sentry/cloudflare";
import { env } from "cloudflare:workers";
import type { StoreTiming } from "../types";

export type RequestFacts = {
  path: string;
  family: string;
  status: number;
  durationMs: number;
  storeMs: number | null;
  cached: boolean;
  colo: string;
  timing: StoreTiming | null;
  // What the limits' queue added to the request, in milliseconds; null when the request
  // did not wait on it (logging without acting, or a path the limits do not cover).
  queueMs: number | null;
};

// The two observers of phase 2 whose failure leaves the answer unchanged (index.ts).
export type Observer = "copy" | "limits";

export type PublishProbeFacts = {
  store: string;
  publish: number;
  table: string;
  batchRows: number;
  writeMs: number;
  lookupMs: number | null;
  pageMs: number | null;
  lookupStoreMs: number | null;
  pageStoreMs: number | null;
  probeFailed: "lookup" | "page" | "both" | null;
  colo: string;
};

export type IdleProbeFacts = {
  hourUtc: number;
  readMs: number;
  timing: StoreTiming;
  colo: string;
};

// The server's interval, slow threshold, path cut and histogram (api_lines.py: API_SUMMARY_S,
// API_SLOW_S, PATH_BYTES, BOUNDS, BUCKETS), so the readers sum both parts' buckets alike.
export const API_SUMMARY_S = 300;
export const API_SLOW_S = 1;
export const PATH_BYTES = 200;
export const BOUNDS = [0.05, 0.1, 0.25, 0.5, 1.0, 2.0, 5.0, 10.0, 30.0, 60.0, 300.0];
export const BUCKETS = ["b_0_05", "b_0_1", "b_0_25", "b_0_5", "b_1", "b_2", "b_5", "b_10", "b_30", "b_60", "b_300", "b_inf"];
// The row store's time on a request, in milliseconds, for `store_ms_p99`: a fixed
// histogram, so an isolate's figures stay a fixed size however many requests it answers.
const STORE_BOUNDS_MS = [1, 2, 5, 10, 20, 50, 100, 200, 500, 1000, 2000, 5000, 10000];
// How long a flush waits for the SDK's sends (the server's RUN_FLUSH_S).
const FLUSH_MS = 2000;
const DAY_MS = 86_400_000;
const PART = "api-worker";

type Post = (url: string, body: string | Uint8Array, headers: Record<string, string>) => Promise<number>;
type Settings = { dsn: string; release: string; now: () => number; post: Post };
type TransportFactory = NonNullable<Sentry.CloudflareOptions["transport"]>;
type TransportOptions = Parameters<TransportFactory>[0];

async function fetchPost(url: string, body: string | Uint8Array, headers: Record<string, string>): Promise<number> {
  const r = await fetch(url, { method: "POST", body, headers });
  await r.body?.cancel();
  return r.status;
}

class Histogram {
  counts = new Array<number>(BUCKETS.length).fill(0);
  store = new Array<number>(STORE_BOUNDS_MS.length + 1).fill(0);
  n = 0;
  c5xx = 0;
  c4xx = 0;
  c429 = 0;
  maxS = 0;
  storeMaxMs = 0;
  cacheHits = 0;

  add(e: RequestFacts): void {
    const seconds = Math.max(0, e.durationMs) / 1000;
    this.counts[bucketOf(BOUNDS, seconds)] += 1;
    this.n += 1;
    if (e.status >= 500) this.c5xx += 1;
    else if (e.status >= 400) {
      this.c4xx += 1;
      if (e.status === 429) this.c429 += 1;
    }
    this.maxS = Math.max(this.maxS, seconds);
    if (e.cached) this.cacheHits += 1;
    if (e.storeMs !== null) {
      this.store[bucketOf(STORE_BOUNDS_MS, e.storeMs)] += 1;
      this.storeMaxMs = Math.max(this.storeMaxMs, e.storeMs);
    }
  }
}

// The isolate's state.
let settings: Settings | null = null;
let client: Sentry.CloudflareClient | null | undefined;
let isolate = "";
let colo = "";
let interval: number | null = null;
let hists = new Map<string, Histogram>();
let dropped = 0;
let observeFailures = 0;
let errorDay = -1;
let errorsSent = new Set<string>();

function conf(): Settings {
  if (settings === null) {
    settings = { dsn: env.SENTRY_DSN, release: env.RELEASE_COMMIT, now: () => Date.now(), post: fetchPost };
  }
  return settings;
}

function isolateId(): string {
  // Made at first use: a Worker may not make random values outside a handler.
  if (isolate === "") isolate = crypto.randomUUID().replaceAll("-", "").slice(0, 12);
  return isolate;
}

// Replaces the row store's token and the copy token wherever they appear in what is sent.
function scrub<T>(x: T): T {
  let text = JSON.stringify(x);
  let changed = false;
  for (const token of [env.ROW_STORE_TOKEN, env.COPY_TOKEN]) {
    if (!token || !text.includes(token)) continue;
    text = text.split(token).join("[Filtered]");
    changed = true;
  }
  return changed ? (JSON.parse(text) as T) : x;
}

// The log and error items of a serialized envelope: what a refused send loses.
function itemsIn(body: string | Uint8Array): number {
  const text = typeof body === "string" ? body : new TextDecoder().decode(body);
  let n = 0;
  for (const line of text.split("\n")) {
    if (!line.startsWith('{"type":')) continue;
    const header = JSON.parse(line) as { type: string; item_count?: number };
    if (header.type === "log") n += header.item_count ?? 0;
    else if (header.type === "event") n += 1;
  }
  return n;
}

function transport(post: Post): TransportFactory {
  return (options: TransportOptions) => {
    const recordDroppedEvent: TransportOptions["recordDroppedEvent"] = (reason, category, count) => {
      // A send that failed is counted by the request below; these are the envelopes the
      // SDK never tried (backing off after a 429, a full queue).
      if (reason !== "network_error" && (category === "log_item" || category === "error")) {
        dropped += count ?? 1;
      }
      options.recordDroppedEvent(reason, category, count);
    };
    return Sentry.createTransport({ ...options, recordDroppedEvent }, async (request) => {
      let status: number;
      try {
        status = await post(options.url, request.body, { "content-type": "application/x-sentry-envelope" });
      } catch (e) {
        dropped += itemsIn(request.body);
        throw e;
      }
      if (status < 200 || status >= 300) dropped += itemsIn(request.body);
      return { statusCode: status };
    });
  };
}

function sentry(): Sentry.CloudflareClient | null {
  if (client !== undefined) return client;
  const s = conf();
  if (s.dsn === "") {
    client = null;
    return client;
  }
  const made = Sentry._INTERNAL_init({
    dsn: s.dsn,
    release: s.release,
    transport: transport(s.post),
    defaultIntegrations: false,
    integrations: [],
    // Nothing of a visitor: no user, address, cookie or header (the path and its query are
    // set on an error by `error` itself).
    dataCollection: { userInfo: false, cookies: false, httpHeaders: false, httpBodies: [], stackFrameVariables: false },
    sendClientReports: false,
    cacheClient: false,
    beforeSend: (event) => scrub(event),
    beforeSendLog: (log) => scrub(log),
  });
  if (made === undefined) throw new Error("the Sentry SDK made no client");
  client = made;
  return client;
}

// Runs `work`; a line that cannot be built is counted and printed, never thrown at the
// caller (interfaces 8: it fails no answer).
function safely(what: string, work: () => void): void {
  try {
    work();
  } catch (e) {
    dropped += 1;
    console.error(`lines: not sent: ${what} (${e instanceof Error ? e.name : typeof e})`);
  }
}

function log(message: string, attributes: Record<string, string | number | boolean>): void {
  const c = sentry();
  if (c === null) return;
  const scope = new Sentry.Scope();
  scope.setClient(c);
  Sentry.logger.info(message, { part: PART, isolate: isolateId(), ...attributes }, { scope });
}

// --- the figures ---------------------------------------------------------------------------

function bucketOf(bounds: number[], value: number): number {
  // As Python's bisect_left: the first bound at or above the value.
  let i = 0;
  while (i < bounds.length && bounds[i] < value) i += 1;
  return i;
}

// As api_lines.percentile: the bucket where the rank falls, interpolated inside it (the
// last bucket ends at the maximum), never above the maximum; 0 for no request.
export function percentile(counts: number[], bounds: number[], p: number, max: number): number {
  const total = counts.reduce((a, b) => a + b, 0);
  if (total === 0) return 0;
  const rank = p * total;
  let seen = 0;
  for (let i = 0; i < counts.length; i++) {
    const c = counts[i];
    if (c && seen + c >= rank) {
      const lo = i === 0 ? 0 : bounds[i - 1];
      let hi = i < bounds.length ? bounds[i] : max;
      if (lo <= max && max < hi) hi = max;
      return round3(Math.min(lo + ((hi - lo) * (rank - seen)) / c, max));
    }
    seen += c;
  }
  return round3(max);
}

function round3(x: number): number {
  return Math.round(x * 1000) / 1000;
}

function secs(s: number): string {
  if (s < 1) return `${s.toFixed(2)} s`;
  if (s < 100) return `${s.toFixed(1)} s`;
  return `${Math.round(s).toLocaleString("en-US")} s`;
}

function span(s: number): string {
  return s < 90 ? `${Math.round(s)} s` : `${Math.round(s / 60)} min`;
}

function cut(text: string, limit: number): string {
  const bytes = new TextEncoder().encode(text);
  if (bytes.length <= limit) return text;
  // Never inside a character: a partial last character is left out.
  return new TextDecoder().decode(bytes.slice(0, limit)).replace(/\uFFFD+$/, "");
}

function iso(ms: number): string {
  return new Date(ms).toISOString().replace(/\.\d{3}Z$/, "Z");
}

function timingAttrs(t: StoreTiming | null): Record<string, number | boolean> {
  if (t === null) return {};
  const out: Record<string, number | boolean> = { query_ms: t.query_ms, instance_age_ms: t.instance_age_ms, first: t.first };
  if (t.idle_ms !== null) out.idle_ms = t.idle_ms;
  return out;
}

function intervalOf(ms: number): number {
  return Math.floor(ms / (API_SUMMARY_S * 1000));
}

// The closed interval's lines, one per family, then a fresh interval.
function closeInterval(): void {
  if (interval === null || hists.size === 0) return;
  const closed = interval;
  const closedHists = hists;
  hists = new Map();
  for (const [family, h] of [...closedHists.entries()].sort(([a], [b]) => (a < b ? -1 : 1))) {
    safely("summary", () => {
      const p50 = percentile(h.counts, BOUNDS, 0.5, h.maxS);
      const p90 = percentile(h.counts, BOUNDS, 0.9, h.maxS);
      const attrs: Record<string, string | number | boolean> = {
        event: "summary",
        family,
        state: "none",
        count: h.n,
        count_5xx: h.c5xx,
        count_4xx: h.c4xx,
        count_429: h.c429,
        p50_s: p50,
        p90_s: p90,
        p99_s: percentile(h.counts, BOUNDS, 0.99, h.maxS),
        max_s: round3(h.maxS),
        interval_start: iso(closed * API_SUMMARY_S * 1000),
        interval_s: API_SUMMARY_S,
        colo,
        cache_hits: h.cacheHits,
        lines_dropped: dropped,
        observe_failed: observeFailures,
      };
      BUCKETS.forEach((b, i) => (attrs[b] = h.counts[i]));
      if (h.store.some((c) => c > 0)) {
        attrs.store_ms_p99 = percentile(h.store, STORE_BOUNDS_MS, 0.99, h.storeMaxMs);
      }
      const message =
        `API latency: ${family}, ${h.n.toLocaleString("en-US")} request${h.n === 1 ? "" : "s"} in ${span(API_SUMMARY_S)},` +
        ` median ${secs(p50)}, 90% ${secs(p90)}, max ${secs(h.maxS)} (API Worker)`;
      log(message, attrs);
    });
  }
}

function due(now: number): void {
  const idx = intervalOf(now);
  if (interval !== null && idx !== interval) closeInterval();
  interval = idx;
}

// --- the six calls (interfaces 8) -----------------------------------------------------------

/** Every answered request: counted into its family's figures; a slow one is a line. */
export function request(e: RequestFacts): void {
  safely("request", () => {
    const family = e.family;
    due(conf().now());
    colo = e.colo;
    let h = hists.get(family);
    if (h === undefined) {
      h = new Histogram();
      hists.set(family, h);
    }
    h.add(e);
    const seconds = e.durationMs / 1000;
    if (seconds >= API_SLOW_S) {
      const attrs: Record<string, string | number | boolean> = {
        event: "slow",
        family,
        path: cut(e.path, PATH_BYTES),
        status: e.status,
        duration_s: round3(seconds),
        cached: e.cached,
        colo: e.colo,
        ...timingAttrs(e.timing),
      };
      if (e.storeMs !== null) attrs.store_ms = e.storeMs;
      if (e.queueMs !== null) attrs.queue_ms = e.queueMs;
      const store = e.storeMs === null ? "" : `, the row store ${Math.round(e.storeMs)} ms`;
      log(`Slow API answer: ${attrs.path} took ${secs(seconds)} (API Worker, ${e.status}${store})`, attrs);
    }
  });
}

/** One line per batch of a publish (interfaces 7.6, 8.2). */
export function publishProbe(e: PublishProbeFacts): void {
  safely("publish-probe", () => {
    const attrs: Record<string, string | number | boolean> = {
      event: "publish-probe",
      store: e.store,
      publish: e.publish,
      table: e.table,
      batch_rows: e.batchRows,
      write_ms: e.writeMs,
      colo: e.colo,
    };
    if (e.lookupMs !== null) attrs.lookup_ms = e.lookupMs;
    if (e.pageMs !== null) attrs.page_ms = e.pageMs;
    if (e.lookupStoreMs !== null) attrs.lookup_store_ms = e.lookupStoreMs;
    if (e.pageStoreMs !== null) attrs.page_store_ms = e.pageStoreMs;
    if (e.probeFailed !== null) attrs.probe_failed = e.probeFailed;
    const lookup = e.lookupMs === null ? "lookup failed" : `lookup ${Math.round(e.lookupMs)} ms`;
    const page = e.pageMs === null ? "page failed" : `page ${Math.round(e.pageMs)} ms`;
    log(
      `Publish probe: ${e.store} publish ${e.publish}, ${e.table} ${e.batchRows} rows written in ` +
        `${Math.round(e.writeMs)} ms; ${lookup}, ${page}`,
      attrs,
    );
  });
}

/** One line per hourly idle probe (interfaces 7.7, 8.3). */
export function idleProbe(e: IdleProbeFacts): void {
  safely("idle-probe", () => {
    const attrs: Record<string, string | number | boolean> = {
      event: "idle-probe",
      hour_utc: e.hourUtc,
      read_ms: e.readMs,
      colo: e.colo,
      ...timingAttrs(e.timing),
    };
    const hour = String(e.hourUtc).padStart(2, "0");
    const gap =
      e.timing.idle_ms === null
        ? "the row store's first request since it started"
        : `after ${span(e.timing.idle_ms / 1000)} idle`;
    log(`Idle probe at ${hour} UTC: read in ${Math.round(e.readMs)} ms (query ${Math.round(e.timing.query_ms)} ms), ${gap}`, attrs);
  });
}

// The function an error was raised in: the first frame of its stack.
function raisedIn(err: Error): string {
  for (const line of (err.stack ?? "").split("\n").slice(1)) {
    const m = /^\s*at (?:async )?([^\s(]+) /.exec(line);
    if (m) return m[1];
    if (/^\s*at /.test(line)) return "?";
  }
  return "?";
}

/**
 * A request that failed (a 5xx): one Sentry error per route family and cause (error type
 * and the function that raised it) a UTC day per isolate, with the path and its query
 * and never a header. Later ones of the day are counted by the summary's `count_5xx`.
 */
export function error(err: unknown, facts: { path: string; family: string }): void {
  safely("error", () => {
    captureOnce(err, facts.path, {
      fingerprint: "api-worker-request",
      subject: facts.family,
      tags: { family: facts.family },
      title: `API request failed: ${facts.family} (API Worker)`,
    });
  });
}

const OBSERVER_TITLES: Record<Observer, string> = {
  copy: "The copy comparison failed, the answer unchanged (API Worker)",
  limits: "The limits failed, the answer unchanged (API Worker)",
};

/**
 * A failure inside one of phase 2's observers (the copy comparison, the limits), whose
 * request was answered as if the observer were not there (index.ts, `observed`): counted
 * as `observe_failed` on every later summary line of the isolate, and one Sentry error per
 * observer and cause a UTC day per isolate, with the path and its query and never a header.
 */
export function observeFailed(err: unknown, facts: { path: string; what: Observer }): void {
  safely("observe-failed", () => {
    observeFailures += 1;
    captureOnce(err, facts.path, {
      fingerprint: "api-worker-observer",
      subject: facts.what,
      tags: { observer: facts.what },
      title: OBSERVER_TITLES[facts.what],
    });
  });
}

// One Sentry error per fingerprint kind, subject and cause (error type and the function
// that raised it) a UTC day per isolate.
function captureOnce(
  err: unknown,
  url: string,
  how: { fingerprint: string; subject: string; tags: Record<string, string>; title: string },
): void {
  const e = err instanceof Error ? err : new Error(String(err));
  const fn = raisedIn(e);
  const now = conf().now();
  const day = Math.floor(now / DAY_MS);
  if (day !== errorDay) {
    errorDay = day;
    errorsSent = new Set();
  }
  const key = `${how.fingerprint}\n${how.subject}\n${e.name}\n${fn}`;
  if (errorsSent.has(key)) return;
  const c = sentry();
  if (c === null) return;
  errorsSent.add(key);
  const scope = new Sentry.Scope();
  scope.setClient(c);
  scope.setTags({ part: PART, subject: how.subject, ...how.tags });
  scope.setFingerprint([how.fingerprint, how.subject, e.name, fn]);
  const title = how.title;
  scope.addEventProcessor((event) => {
    event.request = { url };
    const values = event.exception?.values;
    if (values !== undefined && values.length > 0) {
      const last = values[values.length - 1];
      last.value = `${title} — ${last.value}`;
    }
    return event;
  });
  c.captureException(e, undefined, scope);
}

/** A line of the copy comparison (interfaces 8.5): `copy-summary` and `copy-difference`. */
export function copyLine(message: string, attributes: Record<string, string | number | boolean>): void {
  safely("copy", () => log(message, attributes));
}

/** The `client-limits` line of one client's interval (interfaces 8.4), written by its queue. */
export function clientLimits(message: string, attributes: Record<string, string | number | boolean>): void {
  safely("client-limits", () => log(message, attributes));
}

/** One `sentry-test` log line and one test error (the route of interfaces 7.1). */
export function sentryTest(): void {
  safely("sentry-test", () => {
    const c = sentry();
    if (c === null) return;
    const release = conf().release.slice(0, 12);
    log(`Test log line from the API Worker (release ${release}) sentry-test`, { event: "sentry-test", kind: "test" });
    const scope = new Sentry.Scope();
    scope.setClient(c);
    scope.setTags({ part: PART, kind: "test" });
    scope.setFingerprint(["api-worker test error"]);
    c.captureException(new Error(`Test report from the API Worker (release ${release})`), undefined, scope);
  });
}

/**
 * Sends what is due, in `waitUntil`: the lines of an interval that has ended, and every
 * line and error the SDK holds. Called at the end of every request and scheduled run.
 */
export function flush(ctx: Pick<ExecutionContext, "waitUntil">): void {
  safely("flush", () => {
    due(conf().now());
    const c = sentry();
    if (c === null) return;
    ctx.waitUntil(c.flush(FLUSH_MS));
  });
}

/** Tests: a fresh isolate with these settings (a recording `post`, a clock). */
export function _setForTests(s: Settings): void {
  settings = s;
  client = undefined;
  isolate = "";
  colo = "";
  interval = null;
  hists = new Map();
  dropped = 0;
  observeFailures = 0;
  errorDay = -1;
  errorsSent = new Set();
}
