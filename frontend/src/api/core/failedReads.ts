// A failed read is kept only for a short while, so one dropped connection does not leave
// a page on the status line (or icons on placeholders) until the visitor reloads.
// Import-free, erasable TypeScript: the clock and the interval come in as arguments.

// How long a failed read is kept before it is tried again.
export const RETRY_FAILED_MS = 30 * 1000;

export type Failure<R> = { result: R; at: number };

// Whether a failure recorded at `f.at` still stands at `now`.
export function failureStands(f: { at: number } | null | undefined, now: number, retryMs: number): boolean {
  return !!f && now - f.at < retryMs;
}

// The map without `key`: a page drops a season's failure when the visitor chooses it again.
export function withoutKey<R>(map: { [key: string]: R }, key: string): { [key: string]: R } {
  if (!Object.prototype.hasOwnProperty.call(map, key)) return map;
  const out = { ...map };
  delete out[key];
  return out;
}

// Files kept in memory for the visit by key, where a file that could not be read gives
// null. A null is kept for `retryMs` only; a later load reads the file again.
export function makePartCache<T>(deps: {
  read: (key: string) => Promise<T | null>;
  now: () => number;
  retryMs: number;
}) {
  const loaded: { [key: string]: { part: T | null; at: number } } = {};
  const pending: { [key: string]: Promise<T | null> } = {};
  const fresh = (key: string) => {
    const hit = loaded[key];
    return !!hit && (hit.part !== null || failureStands(hit, deps.now(), deps.retryMs));
  };
  return {
    // The part if it has arrived (null when it could not be read); undefined before.
    peek(key: string): T | null | undefined {
      return key in loaded ? loaded[key].part : undefined;
    },
    load(key: string): Promise<T | null> {
      if (fresh(key)) return Promise.resolve(loaded[key].part);
      if (!pending[key]) {
        pending[key] = deps
          .read(key)
          .catch(() => null)
          .then((part) => {
            loaded[key] = { part, at: deps.now() };
            delete pending[key];
            return part;
          });
      }
      return pending[key];
    },
  };
}
