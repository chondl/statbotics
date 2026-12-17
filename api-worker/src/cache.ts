// The cache and the publish number (interfaces, section 7.3).
//
// Each isolate keeps the publish number in force and when it read it, and reads it again
// from the row store once that reading is 5 seconds old. An answer is cached under the
// number in force when it was made, so a cached answer outlasts a publish's commit by at
// most 5 seconds.
import * as lines from "./lines";
import { rowStore } from "./row_store";
import type { Env } from "./types";

export const IN_FORCE_TTL_MS = 5000;
export const CACHE_ORIGIN = "https://cache.statbotics.invalid";
export const KEPT_STATUSES: ReadonlySet<number> = new Set([200, 400, 404, 422]);
// Headers of one answer only: the row store's timing of the read that made it.
const OWN_HEADERS = ["x-row-store-query-ms", "x-row-store-age-ms", "x-row-store-idle-ms"];
const STATUS_HEADER = "x-statbotics-cached-status";
// Headers a cache may add to what it gives back, which no answer of the server's carries,
// and the moment the answer was stored (the answer's own `date` is the moment it is given).
// `cf-cache-status` is left as Cloudflare sets it (interfaces 16.3).
const CACHE_HEADERS = ["age", "last-modified", "accept-ranges", "etag", "expires", "date"];

// The isolate's clock, which the tests move.
export const clock = { now: (): number => Date.now() };

let held: { inForce: number; at: number } | null = null;

// Forget the publish number held (the tests start each case from a new isolate's state).
export function forget(): void {
  held = null;
}

// The publish number in force, read from the row store at most every 5 seconds. When the
// row store cannot be reached for it, the number held is used, so a request the cache
// holds is still answered (the design, docs/superpowers/specs/2026-12-16-server-on-
// cloudflare-design.md, "The API Worker and the row store": "When the row store cannot be
// reached, a request the cache holds is still answered and any other request fails with
// a 5xx, which is a Sentry issue"); every failed read is a Sentry error through
// lines.error, any request the cache does not hold is a 500, and with no number held
// every request fails. Ruled at the phase 1 join (interfaces, "Settled at the phase 1
// join"); tested in cache.test.ts "when the row store cannot be reached …".
async function inForce(env: Env, path: string, family: string): Promise<number> {
  const now = clock.now();
  if (held !== null && now - held.at < IN_FORCE_TTL_MS) return held.inForce;
  try {
    const n = await rowStore(env, "main").inForce();
    held = { inForce: n, at: now };
    return n;
  } catch (err) {
    if (held === null) throw err;
    lines.error(err, { path, family });
    return held.inForce;
  }
}

// How long an answer that depends on the time is kept: the Upcoming list, chosen from now
// minus five minutes (the server keeps its own for two).
export const TIMED_KEEP_MS = 60_000;

// What makes an answer's key besides the publish number: the path, the query as the route
// reads it (params.canonicalQuery), and for an answer that depends on the time, its minute.
export type KeyParts = { query: string; timed: boolean };

export function cacheKey(inForceNumber: number, path: string, parts: KeyParts, nowMs: number): string {
  const minute = parts.timed ? `/m${Math.floor(nowMs / TIMED_KEEP_MS)}` : "";
  return `${CACHE_ORIGIN}/${inForceNumber}${minute}${path}?${parts.query}`;
}

// An answer made for a request: its status, its body and its headers.
export type Made = { status: number; body: string; headers: Record<string, string> };

// The answer to a public route's request: from the cache when it holds it, else made by
// `answer` and put in the cache in the background when its status is kept. The answer's
// body is one string, from which both the client's answer and the cache's copy are made:
// no body is read back or held twice.
export async function answerCached(
  request: Request,
  env: Env,
  ctx: ExecutionContext,
  answer: () => Promise<Made>,
  family: string,
  parts: KeyParts,
): Promise<{ response: Response; cached: boolean }> {
  const url = new URL(request.url);
  const key = cacheKey(await inForce(env, `${url.pathname}${url.search}`, family), url.pathname, parts, clock.now());
  const hit = await caches.default.match(key);
  if (hit !== undefined) {
    const headers = new Headers(hit.headers);
    const status = Number(headers.get(STATUS_HEADER));
    // The answer as the server gives it (interfaces 16.3): none of what the cache adds.
    for (const name of [STATUS_HEADER, "cache-control", ...CACHE_HEADERS, ...OWN_HEADERS]) headers.delete(name);
    return { response: new Response(hit.body, { status, headers }), cached: true };
  }
  const made = await answer();
  if (KEPT_STATUSES.has(made.status)) {
    // The cache keeps an answer as a 200 holding its own status in a header: HTTP's
    // rules, which a cache may follow, store no 400 or 422 however long its max-age.
    const stored = new Headers(made.headers);
    stored.set(STATUS_HEADER, String(made.status));
    stored.set("cache-control", `public, max-age=${parts.timed ? TIMED_KEEP_MS / 1000 : 86400}`);
    for (const name of OWN_HEADERS) stored.delete(name);
    ctx.waitUntil(caches.default.put(key, new Response(made.body, { status: 200, headers: stored })));
  }
  return { response: new Response(made.body, { status: made.status, headers: made.headers }), cached: false };
}
