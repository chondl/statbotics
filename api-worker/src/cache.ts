// The cache and the publish number (interfaces, section 7.3, and "Settled after the
// preparatory ship", "Bursts").
//
// Each isolate keeps the publish number in force and when it read it. A number under 5 s
// old is used as it is. A number 5 to 30 s old is used too, and read again in the
// background, so a request the cache holds never waits behind other clients' reads in the
// row store's queue (the burst findings, fault B). A number 30 s old or more, or none, is
// waited for. Every request that needs a reading while one is under way shares it: an
// isolate has at most one in-force read in flight. An answer is cached under the number in
// force when it was made, so a cached answer outlasts a publish's commit by at most 30 s.
//
// Identical requests that miss the cache at the same time in one isolate share one read of
// the row store: the first makes it, the others wait for its answer. A request whose shared
// read was made by a request that is gone makes its own (shared_read.ts).
import { IN_FORCE_MAX_AGE_MS } from "./cache_bound";
import * as lines from "./lines";
import { rowStore } from "./row_store";
import { GONE, share, waitFor, type SharedRead } from "./shared_read";
import type { Env, StoreTiming } from "./types";

export const IN_FORCE_TTL_MS = 5000;
// The oldest number used without waiting for a new one: the most a cached answer outlasts a
// publish's commit (cache_bound.ts, which the synthetic test's runner reads too).
export { IN_FORCE_MAX_AGE_MS };
export const CACHE_ORIGIN = "https://cache.statbotics.invalid";
export const KEPT_STATUSES: ReadonlySet<number> = new Set([200, 400, 404, 422]);
// Headers of one answer only: the row store's account of the read that made it.
const OWN_HEADERS = ["x-row-store-rows-read", "x-row-store-age-ms", "x-row-store-idle-ms"];
const STATUS_HEADER = "x-statbotics-cached-status";
// Headers a cache may add to what it gives back, which no answer of the server's carries,
// and the moment the answer was stored (the answer's own `date` is the moment it is given).
// `cf-cache-status` is left as Cloudflare sets it (interfaces 16.3).
const CACHE_HEADERS = ["age", "last-modified", "accept-ranges", "etag", "expires", "date"];

// The isolate's clock, which the tests move.
export const clock = { now: (): number => Date.now() };

let held: { inForce: number; at: number } | null = null;
// The isolate's one in-force read in flight, and how many requests wait for it.
let reading: SharedRead<number> | null = null;
// The reads in flight by cache key, and how many requests wait for each.
let inFlight = new Map<string, SharedRead<Made>>();

// Forget the publish number held and what is in flight (the tests start each case from a
// new isolate's state).
export function forget(): void {
  held = null;
  reading = null;
  inFlight = new Map();
}

/** Tests: how many requests wait on the in-force read, and on reads in flight. */
export function waitingForTests(): { inForce: number; reads: number } {
  let reads = 0;
  for (const r of inFlight.values()) reads += r.waiting;
  return { inForce: reading === null ? 0 : reading.waiting, reads };
}

// The isolate's in-force read, started when none is in flight. When the row store cannot be
// reached for it, the number held is used, so a request the cache holds is still answered
// (the design, docs/superpowers/specs/2026-12-16-server-on-cloudflare-design.md, "The API
// Worker and the row store": "When the row store cannot be reached, a request the cache
// holds is still answered and any other request fails with a 5xx, which is a Sentry
// issue"); every failed read is a Sentry error through lines.error, any request the cache
// does not hold is a 500, and with no number held every request fails. Ruled at the phase 1
// join (interfaces, "Settled at the phase 1 join"); tested in cache.test.ts "when the row
// store cannot be reached …".
function readInForce(env: Env, ctx: ExecutionContext, path: string, family: string): SharedRead<number> {
  if (reading !== null) return reading;
  const at = clock.now();
  const r = share(
    async () => {
      try {
        const n = await rowStore(env, "main").inForce();
        held = { inForce: n, at };
        return n;
      } catch (err) {
        if (held === null) throw err;
        lines.error(err, { path, family });
        return held.inForce;
      }
    },
    (ended) => {
      if (reading === ended) reading = null;
    },
  );
  reading = r;
  // The request that started the read keeps it alive, for the 30 s Cloudflare allows, so the
  // requests that share it are answered even when that request's client goes away first. The
  // outcome itself reaches every request awaiting `made`; this only holds the lifetime.
  ctx.waitUntil(
    r.made.then(
      () => undefined,
      () => undefined,
    ),
  );
  return r;
}

// The publish number for a request's key, and how long the request waited for it.
async function inForce(env: Env, ctx: ExecutionContext, path: string, family: string): Promise<{ number: number; waitedMs: number }> {
  const age = held === null ? null : clock.now() - held.at;
  if (held !== null && age !== null && age < IN_FORCE_MAX_AGE_MS) {
    if (age >= IN_FORCE_TTL_MS) readInForce(env, ctx, path, family);
    return { number: held.inForce, waitedMs: 0 };
  }
  const started = performance.now();
  for (;;) {
    const r = readInForce(env, ctx, path, family);
    const number = await waitFor(r);
    if (number !== GONE) return { number, waitedMs: performance.now() - started };
    if (reading === r) reading = null;
  }
}

// How long an answer that depends on the time is kept: the Upcoming list, chosen from now
// minus five minutes (the server keeps its own for two).
export const TIMED_KEEP_MS = 60_000;

// What makes an answer's key besides the script's name and the publish number: the path, the
// query as the route reads it (params.canonicalQuery), and for an answer that depends on the
// time, its minute.
export type KeyParts = { query: string; timed: boolean };

// The key begins with the Worker script's own name (WORKER_NAME, which `make ship` passes):
// the API Worker and the match-day rehearsal's Worker, built from this source and answering
// on one zone, are taken to share one cache, and an answer one cached under a publish number
// the other also reaches must never be the other's (the match-day rehearsal's design, "The
// changes in production code").
export function cacheKey(workerName: string, inForceNumber: number, path: string, parts: KeyParts, nowMs: number): string {
  const minute = parts.timed ? `/m${Math.floor(nowMs / TIMED_KEEP_MS)}` : "";
  return `${CACHE_ORIGIN}/${workerName}/${inForceNumber}${minute}${path}?${parts.query}`;
}

// An answer made for a request: its status, its body, its headers, the row store's account
// of the read that made it, and how many times that read was tried again (store_read.ts).
export type Made = { status: number; body: string; headers: Record<string, string>; timing: StoreTiming; retries: number };

// What a public route's request reports of its answer: whether the cache held it, the time
// it waited for the publish number, and, for one the cache did not hold, the time it waited
// for the row store's answer (its own read, or the identical one in flight) and that read's
// account.
export type CachedAnswer = {
  response: Response;
  cached: boolean;
  inForceMs: number;
  storeMs: number | null;
  timing: StoreTiming | null;
  // The retries of the read the answer waited for (its own, or the identical one in flight);
  // 0 for one the cache held.
  storeRetries: number;
};

// The answer to a public route's request: from the cache when it holds it, else made by
// `answer` (or by the identical request in flight) and put in the cache in the background
// when its status is kept. The answer's body is one string, from which every client's
// answer and the cache's copy are made: no body is read back or held twice.
export async function answerCached(
  request: Request,
  env: Env,
  ctx: ExecutionContext,
  answer: () => Promise<Made>,
  family: string,
  parts: KeyParts,
): Promise<CachedAnswer> {
  const name = env.WORKER_NAME;
  if (name === undefined || name === "") throw new Error("the setting WORKER_NAME is not set");
  const url = new URL(request.url);
  const n = await inForce(env, ctx, `${url.pathname}${url.search}`, family);
  const key = cacheKey(name, n.number, url.pathname, parts, clock.now());
  const hit = await caches.default.match(key);
  if (hit !== undefined) {
    const headers = new Headers(hit.headers);
    const status = Number(headers.get(STATUS_HEADER));
    // The answer as the server gives it (interfaces 16.3): none of what the cache adds.
    for (const name of [STATUS_HEADER, "cache-control", ...CACHE_HEADERS, ...OWN_HEADERS]) headers.delete(name);
    return { response: new Response(hit.body, { status, headers }), cached: true, inForceMs: n.waitedMs, storeMs: null, timing: null, storeRetries: 0 };
  }
  const started = performance.now();
  let made: Made | typeof GONE = GONE;
  while (made === GONE) {
    let shared = inFlight.get(key);
    if (shared === undefined) {
      // The read leaves the map however it ends; a failed one fails each request waiting on it.
      shared = share(answer, (ended) => {
        if (inFlight.get(key) === ended) inFlight.delete(key);
      });
      inFlight.set(key, shared);
      // The request that made it keeps it alive (`waitUntil`, for the 30 s Cloudflare allows),
      // so a read shared by other requests settles for them even when its own client goes away
      // first: the runtime ends a request's pending work at a disconnect unless `waitUntil`
      // holds it.
      ctx.waitUntil(
        shared.made.then(
          (m) => {
            if (KEPT_STATUSES.has(m.status)) ctx.waitUntil(caches.default.put(key, stored(m, parts)));
          },
          () => undefined,
        ),
      );
    }
    made = await waitFor(shared);
    if (made === GONE && inFlight.get(key) === shared) inFlight.delete(key);
  }
  return {
    response: new Response(made.body, { status: made.status, headers: made.headers }),
    cached: false,
    inForceMs: n.waitedMs,
    storeMs: performance.now() - started,
    timing: made.timing,
    storeRetries: made.retries,
  };
}

// The cache keeps an answer as a 200 holding its own status in a header: HTTP's rules,
// which a cache may follow, store no 400 or 422 however long its max-age.
function stored(made: Made, parts: KeyParts): Response {
  const headers = new Headers(made.headers);
  headers.set(STATUS_HEADER, String(made.status));
  headers.set("cache-control", `public, max-age=${parts.timed ? TIMED_KEEP_MS / 1000 : 86400}`);
  for (const name of OWN_HEADERS) headers.delete(name);
  return new Response(made.body, { status: 200, headers });
}
