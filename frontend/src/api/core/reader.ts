// The reader of prepared files (contract 4.1). Every page read goes through it, and
// it reaches only the bucket: there is no fallback to the server.
// Import-free, erasable TypeScript: type-only imports are erased, and every
// dependency comes in as an argument.
import type { Fetched } from "./fetched";
import type { ManifestJson, ResolveDeps, Resolved, TeamPart } from "./resolve";

export const INDEX_KEY = "manifest";
export const INDEX_TTL_MS = 60 * 1000;

type FetchLike = (
  url: string,
  init?: { cache?: "no-cache" }
) => Promise<{ ok: boolean; status: number; arrayBuffer(): Promise<ArrayBuffer> }>;

export type ReaderDeps = {
  fetch: FetchLike;
  bucketUrl: string;
  currYear: number;
  inflate: (b: ArrayBuffer) => string;
  yearFromPath: (path: string) => number | null;
  now: () => number;
  resolvePath: (
    path: string,
    manifest: ManifestJson | null,
    part: TeamPart | null,
    deps: ResolveDeps
  ) => Resolved;
};

export type Reader = {
  read<T>(path: string): Promise<Fetched<T>>;
  // The file's live copy at its fixed address, asked with cache "no-cache"; missing on
  // any answer but 200.
  readLive<T>(path: string): Promise<Fetched<T>>;
  readFixed<T>(path: string, opts?: { revalidate?: boolean }): Promise<Fetched<T>>;
  // Resolves the path through the index and loads its bytes into the browser's cache;
  // nothing is inflated or parsed.
  prefetch(path: string): Promise<void>;
  manifest(): Promise<ManifestJson | null>;
  isLiveYear(y: number): Promise<boolean>;
};

export function makeReader(deps: ReaderDeps): Reader {
  const resolveDeps: ResolveDeps = {
    bucketUrl: deps.bucketUrl,
    currYear: deps.currYear,
    yearFromPath: deps.yearFromPath,
  };
  let index: { promise: Promise<ManifestJson | null>; at: number } | null = null;
  // Team part files are immutable (versioned keys): kept by URL for the visit.
  const parts: { [url: string]: Promise<TeamPart | null> } = {};
  const inFlight: { [key: string]: Promise<Fetched<unknown>> } = {};

  async function getJson<T>(url: string, revalidate: boolean): Promise<T | null> {
    try {
      const res = await deps.fetch(url, revalidate ? { cache: "no-cache" } : undefined);
      if (!res.ok) return null;
      return JSON.parse(deps.inflate(await res.arrayBuffer())) as T;
    } catch (e) {
      return null;
    }
  }

  function manifest(): Promise<ManifestJson | null> {
    const t = deps.now();
    if (!index || t - index.at > INDEX_TTL_MS) {
      const promise = getJson<ManifestJson>(`${deps.bucketUrl}/${INDEX_KEY}.bin`, true);
      const entry = { promise, at: t };
      index = entry;
      // A failed read is not kept: the next call tries again.
      promise.then((m) => {
        if (m === null && index === entry) index = null;
      });
    }
    return index.promise;
  }

  function teamPart(m: ManifestJson, start: number): Promise<TeamPart | null> {
    const key = m.team_parts?.[String(start)];
    if (!key) return Promise.resolve(null);
    const url = `${deps.bucketUrl}/${key}.bin`;
    if (!parts[url]) {
      const p = getJson<TeamPart>(url, false);
      parts[url] = p;
      p.then((v) => {
        if (v === null && parts[url] === p) delete parts[url];
      });
    }
    return parts[url];
  }

  async function readOnce<T>(path: string): Promise<Fetched<T>> {
    const m = await manifest();
    let r = deps.resolvePath(path, m, null, resolveDeps);
    if (r.kind === "need_part" && m) {
      const part = await teamPart(m, r.start);
      r = part ? deps.resolvePath(path, m, part, resolveDeps) : { kind: "missing" };
    }
    if (r.kind !== "url") return { status: "missing", path };
    const data = await getJson<T>(r.url, false);
    return data === null ? { status: "missing", path } : { status: "ok", data };
  }

  function dedupe<T>(key: string, run: () => Promise<Fetched<T>>): Promise<Fetched<T>> {
    if (!inFlight[key]) {
      inFlight[key] = run().finally(() => {
        delete inFlight[key];
      });
    }
    return inFlight[key] as Promise<Fetched<T>>;
  }

  return {
    read<T>(path: string) {
      return dedupe<T>(`read:${path}`, () => readOnce<T>(path));
    },
    readLive<T>(path: string): Promise<Fetched<T>> {
      void path;
      throw new Error("not built");
    },
    prefetch(path: string): Promise<void> {
      void path;
      throw new Error("not built");
    },
    readFixed<T>(path: string, opts?: { revalidate?: boolean }) {
      const revalidate = !!opts?.revalidate;
      return dedupe<T>(`fixed:${revalidate}:${path}`, async () => {
        const data = await getJson<T>(`${deps.bucketUrl}/${path}.bin`, revalidate);
        return data === null ? { status: "missing", path } : { status: "ok", data };
      });
    },
    manifest,
    async isLiveYear(y: number) {
      if (y === deps.currYear) return true;
      const m = await manifest();
      return m?.trailing_year != null && y === m.trailing_year;
    },
  };
}
