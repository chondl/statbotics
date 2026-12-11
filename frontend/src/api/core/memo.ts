// Prepared files kept in memory for the visit, so two reads of one file on a page make one
// request: concurrent reads share the request, and later reads within the file's time to
// live share its answer. Only an "ok" answer is kept. Import-free, erasable TypeScript.

type Status = { status: string };

export function makeMemo(now: () => number) {
  const entries = new Map<string, { expiry: number; promise: Promise<any> }>();
  return {
    get<R extends Status>(key: string, ttlSeconds: number, load: () => Promise<R>): Promise<R> {
      const hit = entries.get(key);
      if (hit && now() <= hit.expiry) return hit.promise as Promise<R>;
      const promise = load();
      const entry = { expiry: Number.POSITIVE_INFINITY, promise };
      entries.set(key, entry);
      promise.then(
        (r) => {
          if (r.status === "ok") entry.expiry = now() + 1000 * ttlSeconds;
          else if (entries.get(key) === entry) entries.delete(key);
        },
        () => {
          if (entries.get(key) === entry) entries.delete(key);
        }
      );
      return promise;
    },
  };
}
