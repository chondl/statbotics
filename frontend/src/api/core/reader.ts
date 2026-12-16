// The reader of prepared files (contract 4.1). Every page read goes through it, and
// it reaches only the bucket: there is no fallback to the server.
// Erasable TypeScript: type-only imports are erased, the one value import is the
// import-free resolve.ts by its .ts path, and every other dependency comes in as an
// argument.
import type { Fetched } from "./fetched";
import type { ManifestJson, ResolveDeps, Resolved, TeamPart } from "./resolve";
// @ts-ignore TS2691: the ".ts" extension lets node's test runner load this module unbundled.
import { liveKey } from "./resolve.ts";
// @ts-ignore TS2691: the ".ts" extension lets node's test runner load this module unbundled.
import { addressFor } from "./paths.ts";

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

// A file's data, null when it cannot be read, and the answer's status, null when none arrived.
type Answer<T> = { data: T | null; httpStatus: number | null };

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
  // An event the page does not know is settled: its live copy and its read through the
  // index together (D18); the live copy's 200 wins, anything else takes the index's file.
  readProbe<T>(path: string): Promise<AddressedRead<T>>;
  readFixed<T>(path: string, opts?: { revalidate?: boolean }): Promise<Fetched<T>>;
  // Resolves the path through the index and loads its bytes into the browser's cache;
  // nothing is inflated or parsed.
  prefetch(path: string): Promise<void>;
  manifest(): Promise<ManifestJson | null>;
  // The index the reader holds now (answered less than INDEX_TTL_MS ago), or null; never
  // a request.
  heldIndex(): ManifestJson | null;
  isLiveYear(y: number): Promise<boolean>;
};

export function makeReader(deps: ReaderDeps): Reader {
  const resolveDeps: ResolveDeps = {
    bucketUrl: deps.bucketUrl,
    currYear: deps.currYear,
    yearFromPath: deps.yearFromPath,
  };
  // The index, read with `cache: "no-cache"` and kept INDEX_TTL_MS; `data` once it answered.
  let index: { promise: Promise<Answer<ManifestJson>>; at: number; data: ManifestJson | null } | null = null;
  // Team part files are immutable (versioned keys): kept by URL for the visit.
  const parts: { [url: string]: Promise<Answer<TeamPart>> } = {};
  const inFlight: { [key: string]: Promise<unknown> } = {};

  // A response's body, inflated and parsed; null on any failure.
  async function bodyJson<T>(res: { ok: boolean; arrayBuffer(): Promise<ArrayBuffer> } | null) {
    if (!res || !res.ok) return null;
    try {
      return JSON.parse(deps.inflate(await res.arrayBuffer())) as T;
    } catch (e) {
      return null;
    }
  }

  // A file's data (null when it cannot be read) and the answer's status (null when no
  // answer arrived): a status line reports the status (requirements F13.6).
  async function getAnswer<T>(url: string, revalidate: boolean): Promise<Answer<T>> {
    let res: Awaited<ReturnType<FetchLike>>;
    try {
      res = await deps.fetch(url, revalidate ? { cache: "no-cache" } : undefined);
    } catch (e) {
      return { data: null, httpStatus: null };
    }
    return { data: await bodyJson<T>(res), httpStatus: res.status };
  }

  function indexAnswer(): Promise<Answer<ManifestJson>> {
    const t = deps.now();
    if (!index || t - index.at > INDEX_TTL_MS) {
      const promise = getAnswer<ManifestJson>(`${deps.bucketUrl}/${INDEX_KEY}.bin`, true);
      const entry: { promise: Promise<Answer<ManifestJson>>; at: number; data: ManifestJson | null } = {
        promise,
        at: t,
        data: null,
      };
      index = entry;
      // A failed read is not kept: the next call tries again.
      promise.then((a) => {
        if (a.data === null && index === entry) index = null;
        else entry.data = a.data;
      });
    }
    return index.promise;
  }

  function heldIndex(): ManifestJson | null {
    if (!index || deps.now() - index.at > INDEX_TTL_MS) return null;
    return index.data;
  }

  function manifest(): Promise<ManifestJson | null> {
    return indexAnswer().then((a) => a.data);
  }

  function teamPart(m: ManifestJson, start: number): Promise<Answer<TeamPart>> {
    const key = m.team_parts?.[String(start)];
    // The index names no part file for these teams: absent, as a 404 would say.
    if (!key) return Promise.resolve({ data: null, httpStatus: 404 });
    const url = `${deps.bucketUrl}/${key}.bin`;
    if (!parts[url]) {
      const p = getAnswer<TeamPart>(url, false);
      parts[url] = p;
      p.then((a) => {
        if (a.data === null && parts[url] === p) delete parts[url];
      });
    }
    return parts[url];
  }

  // Whether the reader holds an index read less than INDEX_TTL_MS ago (or on its way).
  function indexHeld(): boolean {
    return index !== null && deps.now() - index.at <= INDEX_TTL_MS;
  }

  // The URL of a logical path through the index (and its team part), or null with the
  // status that explains it: the index's or the part's when it could not be read, 404 when
  // the index names no such file. `a0` is the index to resolve with; by default the current one.
  async function resolveAnswer(
    path: string,
    a0?: Promise<Answer<ManifestJson>>
  ): Promise<{ url: string | null; httpStatus: number | null }> {
    const a = await (a0 ?? indexAnswer());
    const m = a.data;
    let r = deps.resolvePath(path, m, null, resolveDeps);
    if (r.kind === "need_part" && m) {
      const part = await teamPart(m, r.start);
      if (part.data === null) return { url: null, httpStatus: part.httpStatus };
      r = deps.resolvePath(path, m, part.data, resolveDeps);
    }
    if (r.kind === "url") return { url: r.url, httpStatus: null };
    return { url: null, httpStatus: m ? 404 : a.httpStatus };
  }

  function resolveUrl(path: string, a0?: Promise<Answer<ManifestJson>>): Promise<string | null> {
    return resolveAnswer(path, a0).then((r) => r.url);
  }

  // A missing result with the status that explains it, or the data.
  function fetched<T>(path: string, a: Answer<T>): Fetched<T> {
    return a.data === null
      ? { status: "missing", path, httpStatus: a.httpStatus }
      : { status: "ok", data: a.data };
  }

  async function readOnce<T>(path: string): Promise<AddressedRead<T>> {
    const r = await resolveAnswer(path);
    if (!r.url) return { result: { status: "missing", path, httpStatus: r.httpStatus }, address: null };
    return { result: fetched(path, await getAnswer<T>(r.url, false)), address: r.url };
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

  // A probe (plan D18): the live copy and the index are asked together, and the file's
  // read through the index starts as soon as the index is in hand, without waiting for
  // the live copy's answer, so a 404 adds a request but no stage. Only a live copy that
  // has already answered 200 when the index arrives saves that request. A 200 wins: a
  // versioned response already on its way is left unread (no inflate, no parse; its bytes
  // are immutable, so at most they land in the browser's cache). Any other answer takes
  // the read through the index.
  async function probeOnce<T>(path: string): Promise<AddressedRead<T>> {
    type Res = Awaited<ReturnType<FetchLike>>;
    let liveOk: boolean | null = null;
    const live = deps.fetch(`${deps.bucketUrl}/${liveKey(path)}.bin`, { cache: "no-cache" }).then(
      (res) => {
        liveOk = res.ok;
        return res as Res | null;
      },
      () => {
        liveOk = false;
        return null;
      }
    );
    const index = indexAnswer();
    type Versioned = { url: string | null; res: Res | null; httpStatus: number | null };
    const versioned = index
      .then(async (): Promise<Versioned | null> => {
        if (liveOk === true) return null;
        const r = await resolveAnswer(path, index);
        if (!r.url) return { url: null, res: null, httpStatus: r.httpStatus };
        const res = await deps.fetch(r.url).catch(() => null);
        return { url: r.url, res, httpStatus: res ? res.status : null };
      });
    const liveData = await bodyJson<T>(await live);
    if (liveData !== null) return { result: { status: "ok", data: liveData }, address: null };
    const v = await versioned;
    // The live copy answered 200 but its body could not be read: read through the index.
    if (v === null) return readOnce<T>(path);
    const data = await bodyJson<T>(v.res);
    return { result: fetched(path, { data, httpStatus: v.httpStatus }), address: v.url };
  }

  return {
    read<T>(path: string) {
      return readWithAddress<T>(path).then((r) => r.result);
    },
    readWithAddress,
    readProbe<T>(path: string) {
      return dedupe<AddressedRead<T>>(`probe:${path}`, () => probeOnce<T>(path));
    },
    resolve(path: string) {
      return resolveUrl(path).catch(() => null);
    },
    readLive<T>(path: string) {
      return dedupe<Fetched<T>>(`live:${path}`, async () =>
        fetched(path, await getAnswer<T>(`${deps.bucketUrl}/${liveKey(path)}.bin`, true))
      );
    },
    async prefetch(path: string) {
      // A season before the trailing one is past whatever the index says, and its files
      // move only when the season is rebuilt. Unless the reader already holds a current
      // index, its prefetch resolves with the browser's own copy of the index (no request
      // when the browser holds one): a prefetch alone never asks the data address for the
      // index. A stale copy costs at most a prefetch the later read does not use.
      // A file the page reads at a fixed address (its live copy or its own address) is
      // prefetched there, the URL the page's read then asks for, never through the index.
      const fixed = addressFor(path, deps.currYear, deps.now(), null) === "fixed";
      const y = deps.yearFromPath(path);
      const past = y !== null && y < deps.currYear - 1;
      const cached =
        past && !fixed && !indexHeld()
          ? getAnswer<ManifestJson>(`${deps.bucketUrl}/${INDEX_KEY}.bin`, false)
          : undefined;
      const url = fixed ? `${deps.bucketUrl}/${liveKey(path)}.bin` : await resolveUrl(path, cached);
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
      return dedupe<Fetched<T>>(`fixed:${revalidate}:${path}`, async () =>
        fetched(path, await getAnswer<T>(`${deps.bucketUrl}/${path}.bin`, revalidate))
      );
    },
    manifest,
    heldIndex,
    async isLiveYear(y: number) {
      if (y === deps.currYear) return true;
      const m = await manifest();
      return m?.trailing_year != null && y === m.trailing_year;
    },
  };
}
