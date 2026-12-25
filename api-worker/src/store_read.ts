// The Worker's reads of the row store, tried again where Cloudflare marks the failure
// retryable (Sentry STATBOTICS-SERVER-14: `Network connection lost.` after 19.9 s on Thu
// 2026-12-24, a 500 where the same read a moment later answered in 0.5 s).
//
// Cloudflare's documentation (developers.cloudflare.com/durable-objects/best-practices/
// error-handling and …/automatic-retries, read Fri 2026-12-25): an exception from a Durable
// Object call carries `retryable` (transient: the connection dropped, an internal error) and
// `overloaded` (never to be retried: retrying worsens it); one that reaches the caller with
// `retryable` set means the runtime's own retries ran out or the failure came after the
// request reached the object, which the runtime never retries; a caller may retry an
// idempotent request itself, with exponential backoff and few tries; and a stub that threw
// may be broken, so each try gets a new stub. A read is idempotent: it changes nothing in
// the row store.
//
// So a read is tried at most STORE_TRIES times, a new stub each time, only after a failure
// marked retryable and not overloaded, waiting min(maxMs, baseMs × 2^n × random) between tries
// (the documentation's sample's shape): together at most baseMs + 2 × baseMs = 150 ms, so a
// connection lost quickly is still answered within the 2 s and 5 s lines. The time a try
// itself takes is not ours to cut: the runtime never cancels a first attempt, and abandoning
// one would leave the row store, which answers one call at a time, still running it. Each
// retry is a `store-retry` log line (lines.storeRetry) and counts in the client's limits line
// (`store_retries`); a read that fails at every try raises `StoreReadFailed`, the server's
// 500 with one Sentry error (index.ts), carrying its retries.
import * as lines from "./lines";
import { rowStore } from "./row_store";
import type { Env, StoreName } from "./types";

export const STORE_TRIES = 3;

/** The waits between tries; the tests replace `wait` and `random`. */
export const retryTiming = {
  baseMs: 50,
  maxMs: 100,
  random: (): number => Math.random(),
  wait: (ms: number): Promise<void> => new Promise((resolve) => setTimeout(resolve, ms)),
};

/** A read of the row store that failed at each of its tries; `retries` is the tries less one. */
export class StoreReadFailed extends Error {
  constructor(
    readonly retries: number,
    readonly last: unknown,
  ) {
    super(`the row store's read failed at each of its ${retries + 1} tries: ${last instanceof Error ? last.message : String(last)}`, { cause: last });
    this.name = "StoreReadFailed";
  }
}

/** Whether Cloudflare marks the failure one to try again: retryable and not overloaded. */
export function retryable(err: unknown): boolean {
  const e = err as { retryable?: unknown; overloaded?: unknown } | null;
  return typeof e === "object" && e !== null && e.retryable === true && e.overloaded !== true;
}

/** How many times a read was tried again, from its answer or from what it raised. */
export function retriesOf(err: unknown): number {
  return err instanceof StoreReadFailed ? err.retries : 0;
}

/**
 * One read of the row store `store`, tried again as above. `path` names the request for the
 * log line. The value and the read's retries.
 */
export async function readStore<T>(
  env: Env,
  store: StoreName,
  path: string,
  read: (stub: ReturnType<typeof rowStore>) => Promise<T>,
): Promise<{ value: T; retries: number }> {
  const started = performance.now();
  let last: unknown = null;
  for (let attempt = 1; attempt <= STORE_TRIES; attempt++) {
    try {
      // A new stub for every try: one that threw may be broken.
      return { value: await read(rowStore(env, store)), retries: attempt - 1 };
    } catch (err) {
      if (!retryable(err)) {
        if (attempt === 1) throw err;
        throw new StoreReadFailed(attempt - 1, err);
      }
      last = err;
      if (attempt === STORE_TRIES) break;
      lines.storeRetry({
        path,
        attempt,
        tries: STORE_TRIES,
        elapsedMs: performance.now() - started,
        error: err instanceof Error ? err.message : String(err),
      });
      await retryTiming.wait(Math.min(retryTiming.maxMs, retryTiming.baseMs * 2 ** (attempt - 1) * retryTiming.random()));
    }
  }
  throw new StoreReadFailed(STORE_TRIES - 1, last);
}
