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

// The isolate's clock, which the tests move.
export const clock = { now: (): number => Date.now() };

let held: { inForce: number; at: number } | null = null;

// Forget the publish number held (the tests start each case from a new isolate's state).
export function forget(): void {
  held = null;
}

// The publish number in force, read from the row store at most every 5 seconds. When the
// row store cannot be reached for it, the number held is used, so a request the cache
// holds is still answered (the design: "When the row store cannot be reached, a request
// the cache holds is still answered and any other request fails with a 5xx"); the failed
// read is one Sentry error, and with no number held the request fails.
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

export function cacheKey(inForceNumber: number, url: URL): string {
  return `${CACHE_ORIGIN}/${inForceNumber}${url.pathname}?${url.search.slice(1)}`;
}

// The answer to a public route's request: from the cache when it holds it, else made by
// `answer` and put in the cache in the background when its status is kept.
export async function answerCached(
  request: Request,
  env: Env,
  ctx: ExecutionContext,
  answer: () => Promise<Response>,
  family = "other",
): Promise<{ response: Response; cached: boolean }> {
  const url = new URL(request.url);
  const key = cacheKey(await inForce(env, `${url.pathname}${url.search}`, family), url);
  const hit = await caches.default.match(key);
  if (hit !== undefined) {
    const headers = new Headers(hit.headers);
    const status = Number(headers.get(STATUS_HEADER));
    for (const name of [STATUS_HEADER, "cache-control", ...OWN_HEADERS]) headers.delete(name);
    return { response: new Response(hit.body, { status, headers }), cached: true };
  }
  const response = await answer();
  if (KEPT_STATUSES.has(response.status)) {
    // The body is read once, as text, and both answers are made from that one string.
    // The cache keeps an answer as a 200 holding its own status in a header: HTTP's
    // rules, which a cache may follow, store no 400 or 422 however long its max-age.
    const body = await response.text();
    const stored = new Response(body, { status: 200, headers: response.headers });
    stored.headers.set(STATUS_HEADER, String(response.status));
    stored.headers.set("cache-control", "public, max-age=86400");
    for (const name of OWN_HEADERS) stored.headers.delete(name);
    ctx.waitUntil(caches.default.put(key, stored));
    return { response: new Response(body, { status: response.status, headers: response.headers }), cached: false };
  }
  return { response, cached: false };
}
