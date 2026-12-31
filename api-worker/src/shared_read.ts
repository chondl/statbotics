// One read that several requests wait for (cache.ts: the publish number, and the answers in
// flight).
//
// Cloudflare ends a request's pending work 30 s after its client goes away, whatever
// `waitUntil` holds (developers.cloudflare.com/workers/runtime-apis/context, read Wed
// 2026-12-30), and a promise made by an ended request never settles: every request that
// awaits it, then or later, is thrown "This promise was created by a request that has since
// ended" (Sentry STATBOTICS-SERVER-1D and 1E, Wed 2026-12-30: reads that took 40 s to reach
// the row store). None of the ended request's own code runs any more, so it cannot say that
// its read is over, and the read would stay shared, failing every request, for as long as
// the isolate lives.
//
// `ended` tells the two apart: it is set by the read itself before its promise settles. A
// request thrown out of a read that has not ended was waiting for a request that is gone;
// it takes the read out and makes its own (`waitFor` answers `GONE`). A read that ended by
// failing fails each request that shares it, as before.
export type SharedRead<T> = { made: Promise<T>; waiting: number; ended: boolean };

export const GONE = Symbol("the request that made the read is gone");

/** Start a read to share; `over` runs when it ends, before those waiting are told. */
export function share<T>(read: () => Promise<T>, over: (r: SharedRead<T>) => void): SharedRead<T> {
  const r = { waiting: 0, ended: false } as SharedRead<T>;
  r.made = (async () => {
    try {
      return await read();
    } finally {
      r.ended = true;
      over(r);
    }
  })();
  return r;
}

/** The shared read's value, or `GONE` when the request that made it ended before it did. */
export async function waitFor<T>(r: SharedRead<T>): Promise<T | typeof GONE> {
  r.waiting += 1;
  try {
    return await r.made;
  } catch (err) {
    if (r.ended) throw err;
    return GONE;
  } finally {
    r.waiting -= 1;
  }
}
