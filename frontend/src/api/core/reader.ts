// The reader of prepared files (contract 4.1). Every page read goes through it, and
// it reaches only the bucket: there is no fallback to the server.
// Erasable TypeScript: type-only imports are erased, the one value import is the
// import-free resolve.ts by its .ts path, and every other dependency comes in as an
// argument.
import type { Fetched } from "./fetched";
import type { ManifestJson, ResolveDeps, Resolved, TeamPart } from "./resolve";
// @ts-ignore TS2691: the ".ts" extension lets node's test runner load this module unbundled.
import { liveKey } from "./resolve.ts";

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

// A read through the index with the address it was read from (null when none resolved).
export type AddressedRead<T> = { result: Fetched<T>; address: string | null };

export type Reader = {
  read<T>(path: string): Promise<Fetched<T>>;
  readWithAddress<T>(path: string): Promise<AddressedRead<T>>;
  // The address the current index gives a logical path, or null.
  resolve(path: string): Promise<string | null>;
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
  const inFlight: { [key: string]: Promise<unknown> } = {};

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

  // Whether the reader holds an index read less than INDEX_TTL_MS ago (or on its way).
  function indexHeld(): boolean {
    return index !== null && deps.now() - index.at <= INDEX_TTL_MS;
  }

  // The URL of a logical path through the index (and its team part), or null. `m` is the
  // index to resolve with; by default the current one.
  async function resolveUrl(
    path: string,
    m0?: Promise<ManifestJson | null>
  ): Promise<string | null> {
    const m = await (m0 ?? manifest());
    let r = deps.resolvePath(path, m, null, resolveDeps);
    if (r.kind === "need_part" && m) {
      const part = await teamPart(m, r.start);
      r = part ? deps.resolvePath(path, m, part, resolveDeps) : { kind: "missing" };
    }
    return r.kind === "url" ? r.url : null;
  }

  async function readOnce<T>(path: string): Promise<AddressedRead<T>> {
    const url = await resolveUrl(path);
    if (!url) return { result: { status: "missing", path }, address: null };
    const data = await getJson<T>(url, false);
    return {
      result: data === null ? { status: "missing", path } : { status: "ok", data },
      address: url,
    };
  }

  function dedupe<R>(key: string, run: () => Promise<R>): Promise<R> {
    if (!inFlight[key]) {
      inFlight[key] = run().finally(() => {
        delete inFlight[key];
      });
    }
    return inFlight[key] as Promise<R>;
  }

  function readWithAddress<T>(path: string): Promise<AddressedRead<T>> {
    return dedupe<AddressedRead<T>>(`read:${path}`, () => readOnce<T>(path));
  }

  return {
    read<T>(path: string) {
      return readWithAddress<T>(path).then((r) => r.result);
    },
    readWithAddress,
    resolve(path: string) {
      return resolveUrl(path).catch(() => null);
    },
    readLive<T>(path: string) {
      return dedupe<Fetched<T>>(`live:${path}`, async () => {
        const data = await getJson<T>(`${deps.bucketUrl}/${liveKey(path)}.bin`, true);
        return data === null ? { status: "missing", path } : { status: "ok", data };
      });
    },
    async prefetch(path: string) {
      // A season before the trailing one is past whatever the index says, and its files
      // move only when the season is rebuilt. Unless the reader already holds a current
      // index, its prefetch resolves with the browser's own copy of the index (no request
      // when the browser holds one): a prefetch alone never asks the data address for the
      // index. A stale copy costs at most a prefetch the later read does not use.
      const y = deps.yearFromPath(path);
      const past = y !== null && y < deps.currYear - 1;
      const cached =
        past && !indexHeld()
          ? getJson<ManifestJson>(`${deps.bucketUrl}/${INDEX_KEY}.bin`, false)
          : undefined;
      const url = await resolveUrl(path, cached);
      if (!url) return;
      try {
        // Reading the body puts the bytes in the browser's cache; they are not inflated.
        const res = await deps.fetch(url);
        if (res.ok) await res.arrayBuffer();
      } catch (e) {
        // A failed prefetch only means a later read asks again.
      }
    },
    readFixed<T>(path: string, opts?: { revalidate?: boolean }) {
      const revalidate = !!opts?.revalidate;
      return dedupe<Fetched<T>>(`fixed:${revalidate}:${path}`, async () => {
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
