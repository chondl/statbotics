// The reader of prepared files (contract 4.1). Every page read goes through it, and
// it reaches only the bucket: there is no fallback to the server.
// Erasable TypeScript: type-only imports are erased, the value imports are import-free
// modules by their .ts path, and every other dependency comes in as an argument.
import type { Fetched, IndexFrom, IndexNote, ReadNote, RecoveredRead } from "./fetched";
import type { ManifestJson, ResolveDeps, Resolved, TeamPart } from "./resolve";
// @ts-ignore TS2691: the ".ts" extension lets node's test runner load this module unbundled.
import { addressKey } from "./fetched.ts";
// @ts-ignore TS2691: the ".ts" extension lets node's test runner load this module unbundled.
import { liveKey } from "./resolve.ts";
// @ts-ignore TS2691: the ".ts" extension lets node's test runner load this module unbundled.
import { addressFor } from "./paths.ts";

export const INDEX_KEY = "manifest";
export const INDEX_TTL_MS = 60 * 1000;
// The query string of the index's fresh address: the data address ignores it and answers
// the current index, while Cloudflare's cache keys on it, so a new value is a miss there
// (seen Tue 12-15), and a client that ignores "no-cache" cannot hold a copy of it.
export const FRESH_INDEX_QUERY = "fresh";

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
  // A read (or prefetch) that worked only through the index read at a fresh address: the
  // page collector reports it (reportRecoveredRead).
  recovered: (r: RecoveredRead) => void;
  // The first 12 hex digits of the SHA-256 of a file's bytes (as read, compressed): the
  // digest a versioned key ends with (the backend's publish.content_hash).
  digest: (bytes: ArrayBuffer) => Promise<string>;
};

// A file's data, null when it cannot be read, and the answer's status, null when none
// arrived; `digest`, an event file's (DIGESTED).
type Answer<T> = { data: T | null; httpStatus: number | null; digest?: string };

// The files whose digest the reader takes from their bytes: event files without the old
// fields (no `year`: the writer leaves the key out as a whole, with every team event's
// `epa.norm`), which a page joins only with the season figures file naming that digest (the
// season-file design's Choice 3: a page joins only matching files), wherever it read them
// (live copy, index, store). A file with the old fields is drawn from its own fields and
// never joined, so it costs no digest.
const DIGESTED = /^event\//;
const joined = (data: unknown) => (data as { year?: unknown } | null)?.year === undefined;

// The digest a versioned key's URL names (`v2/event/2027aaa.3f9a0c1b2d4e.bin`); null for
// another address (an epoch file, a live copy).
export function digestOfUrl(url: string | null): string | null {
  const m = url ? /\.([0-9a-f]{12})\.bin$/.exec(url) : null;
  return m ? m[1] : null;
}

// One file of a read through the index read now (readCurrent): its path, and the digest of
// the copy the page holds, when that copy need not be read again if the index names it.
export type CurrentFile = { path: string; unless?: string | null };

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
  // The index as a read's result, with what its read asked for: the one read within
  // INDEX_TTL_MS (including one read again at a fresh address after a 404), else a request.
  // Missing (path `manifest`, the answer's status) when it cannot be read.
  index(): Promise<IndexResult>;
  isLiveYear(y: number): Promise<boolean>;
  // The files as the index read now at an address no cache can hold names them, one index
  // read for all of them and the files in one stage after it: a file whose copy in hand the
  // index names by its digest (`unless`) is not read (null). The page joins an event file
  // and a season figures file of two publishes this way (Choice 3). The index read replaces
  // the held one.
  readCurrent(files: CurrentFile[]): Promise<(AddressedRead<unknown> | null)[]>;
};

// The index read, with what its read asked for (the address, the index's cycle and how it
// was read): a status line drawn from the index reports it.
export type IndexResult =
  | { status: "ok"; data: ManifestJson; read: ReadNote }
  | { status: "missing"; path: string; httpStatus: number | null; read: ReadNote };

// One read of the index: its URL, its answer, when it was asked and how (IndexFrom);
// `data` once it answered.
type IndexRead = {
  url: string;
  promise: Promise<Answer<ManifestJson>>;
  at: number;
  from: IndexFrom;
  data: ManifestJson | null;
};

// A logical path resolved through an index: the file's URL, or null with the status that
// explains it; `failed`, the URL of the team part file whose answer that status is.
type Resolution = { url: string | null; httpStatus: number | null; failed: string | null };

export function makeReader(deps: ReaderDeps): Reader {
  const resolveDeps: ResolveDeps = {
    bucketUrl: deps.bucketUrl,
    currYear: deps.currYear,
    yearFromPath: deps.yearFromPath,
  };
  let index: IndexRead | null = null;
  // The index read at a fresh address after a file an index named answered 404: at most
  // one per page load (the reader lives as long as the document).
  let freshIndex: IndexRead | null = null;
  // Team part files are immutable (versioned keys): kept by URL for the visit.
  const parts: { [url: string]: Promise<Answer<TeamPart>> } = {};
  const inFlight: { [key: string]: Promise<unknown> } = {};

  // A response's body, inflated and parsed (data null on any failure), and for the file at
  // `path` the digest of its bytes when it is one the reader takes it of (DIGESTED).
  async function bodyOf<T>(
    res: { ok: boolean; arrayBuffer(): Promise<ArrayBuffer> } | null,
    path: string | null
  ): Promise<{ data: T | null; digest?: string }> {
    if (!res || !res.ok) return { data: null };
    let bytes: ArrayBuffer;
    let data: T;
    try {
      bytes = await res.arrayBuffer();
      data = JSON.parse(deps.inflate(bytes)) as T;
    } catch (e) {
      return { data: null };
    }
    return path !== null && DIGESTED.test(path) && joined(data)
      ? { data, digest: await deps.digest(bytes) }
      : { data };
  }

  // A file's data (null when it cannot be read) and the answer's status (null when no
  // answer arrived): a status line reports the status (requirements F13.6). `path`: the
  // logical path read, for its digest (bodyOf); null for the index and team part files.
  async function getAnswer<T>(
    url: string,
    revalidate: boolean,
    path: string | null
  ): Promise<Answer<T>> {
    let res: Awaited<ReturnType<FetchLike>>;
    try {
      res = await deps.fetch(url, revalidate ? { cache: "no-cache" } : undefined);
    } catch (e) {
      return { data: null, httpStatus: null };
    }
    return { ...(await bodyOf<T>(res, path)), httpStatus: res.status };
  }

  // A read's ok result: the data, and an event file's digest.
  function okOf<T>(a: { data: T; digest?: string }): Fetched<T> {
    return a.digest === undefined
      ? { status: "ok", data: a.data }
      : { status: "ok", data: a.data, digest: a.digest };
  }

  // A read of the index; a failed one is not kept as the held index.
  function readIndex(url: string, revalidate: boolean, from: IndexFrom): IndexRead {
    const entry: IndexRead = { url, promise: getAnswer<ManifestJson>(url, revalidate, null), at: deps.now(), from, data: null };
    entry.promise.then((a) => {
      entry.data = a.data;
    });
    return entry;
  }

  function indexRead(): IndexRead {
    const t = deps.now();
    if (!index || t - index.at > INDEX_TTL_MS) {
      const entry = readIndex(`${deps.bucketUrl}/${INDEX_KEY}.bin`, true, "network");
      index = entry;
      // A failed read is not kept: the next call tries again.
      entry.promise.then((a) => {
        if (a.data === null && index === entry) index = null;
      });
    }
    return index;
  }

  // The index of the minute: the plain read or, once read, the fresh one that replaced it
  // (freshIndexAfter).
  async function indexResult(): Promise<IndexResult> {
    const entry = indexRead();
    const a = await entry.promise;
    const address = addressKey(entry.url);
    const retried = entry.from === "fresh-address";
    if (a.data === null) {
      return { status: "missing", path: INDEX_KEY, httpStatus: a.httpStatus, read: { address, index: null, retried } };
    }
    const cycle = typeof a.data.cycle === "string" ? a.data.cycle : null;
    return { status: "ok", data: a.data, read: { address, index: { cycle, from: entry.from }, retried } };
  }

  function manifest(): Promise<ManifestJson | null> {
    return indexRead().promise.then((a) => a.data);
  }

  // The index read at an address no cache can hold, once per page load, after a file the
  // index `used` named answered 404; null when `used` is that read or came after it. Read,
  // it replaces the held index, so later reads resolve through it.
  function freshIndexAfter(used: IndexRead): IndexRead | null {
    if (used.from === "fresh-address") return null;
    if (!freshIndex) {
      const url = `${deps.bucketUrl}/${INDEX_KEY}.bin?${FRESH_INDEX_QUERY}=${deps.now()}`;
      const entry = readIndex(url, true, "fresh-address");
      freshIndex = entry;
      entry.promise.then((a) => {
        if (a.data !== null) index = entry;
      });
    }
    return freshIndex.at >= used.at ? freshIndex : null;
  }

  async function indexNote(read: IndexRead): Promise<IndexNote> {
    const m = (await read.promise).data;
    return { cycle: typeof m?.cycle === "string" ? m.cycle : null, from: read.from };
  }

  function teamPart(m: ManifestJson, start: number): { url: string | null; answer: Promise<Answer<TeamPart>> } {
    const key = m.team_parts?.[String(start)];
    // The index names no part file for these teams: absent, as a 404 would say.
    if (!key) return { url: null, answer: Promise.resolve({ data: null, httpStatus: 404 }) };
    const url = `${deps.bucketUrl}/${key}.bin`;
    if (!parts[url]) {
      const p = getAnswer<TeamPart>(url, false, null);
      parts[url] = p;
      p.then((a) => {
        if (a.data === null && parts[url] === p) delete parts[url];
      });
    }
    return { url, answer: parts[url] };
  }

  // Whether the reader holds an index read less than INDEX_TTL_MS ago (or on its way).
  function indexHeld(): boolean {
    return index !== null && deps.now() - index.at <= INDEX_TTL_MS;
  }

  // The URL of a logical path through an index (and its team part), or null with the
  // status that explains it: the index's or the part's when it could not be read, 404 when
  // the index names no such file.
  async function resolveIn(path: string, read: IndexRead): Promise<Resolution> {
    const a = await read.promise;
    const m = a.data;
    let r = deps.resolvePath(path, m, null, resolveDeps);
    if (r.kind === "need_part" && m) {
      const part = teamPart(m, r.start);
      const answer = await part.answer;
      if (answer.data === null) return { url: null, httpStatus: answer.httpStatus, failed: part.url };
      r = deps.resolvePath(path, m, answer.data, resolveDeps);
    }
    if (r.kind === "url") return { url: r.url, httpStatus: null, failed: null };
    return { url: null, httpStatus: m ? 404 : a.httpStatus, failed: null };
  }

  function resolveUrl(path: string): Promise<string | null> {
    return resolveIn(path, indexRead()).then((r) => r.url);
  }

  // A missing result with the status that explains it and what was asked, or the data.
  function fetched<T>(path: string, a: Answer<T>, read?: ReadNote): Fetched<T> {
    if (a.data !== null) return okOf({ data: a.data, digest: a.digest });
    return read
      ? { status: "missing", path, httpStatus: a.httpStatus, read }
      : { status: "missing", path, httpStatus: a.httpStatus };
  }

  async function missingVia<T>(
    path: string,
    httpStatus: number | null,
    url: string | null,
    read: IndexRead,
    retried: boolean
  ): Promise<AddressedRead<T>> {
    const note: ReadNote = { address: url && addressKey(url), index: await indexNote(read), retried };
    return { result: { status: "missing", path, httpStatus, read: note }, address: url };
  }

  // Whether a failed resolution or file answer is a 404 of a file the index named (the
  // file, or its team part file): the index may be stale.
  const namedAnswered404 = (url: string | null, r: Resolution, httpStatus: number | null) =>
    httpStatus === 404 && (url !== null || r.failed !== null);

  // After a file the index `used` named answered 404 (`first`): the index read at a fresh
  // address, and the file it names read when it names another address. The first answer
  // stands when no fresh read is due, when that read fails, or when it names the same file.
  async function readAfter404<T>(
    path: string,
    used: IndexRead,
    first: { url: string | null; failed: string | null }
  ): Promise<AddressedRead<T>> {
    const firstUrl = first.url ?? first.failed;
    const fresh = freshIndexAfter(used);
    if (!fresh) return missingVia<T>(path, 404, firstUrl, used, false);
    if ((await fresh.promise).data === null) return missingVia<T>(path, 404, firstUrl, used, true);
    const r = await resolveIn(path, fresh);
    if (!r.url) return missingVia<T>(path, r.httpStatus, r.failed, fresh, true);
    if (r.url === first.url) return missingVia<T>(path, 404, r.url, fresh, true);
    const a = await getAnswer<T>(r.url, false, path);
    if (a.data !== null) {
      await noteRecovered(path, used, firstUrl, fresh, r.url);
      return { result: okOf({ data: a.data, digest: a.digest }), address: r.url };
    }
    return missingVia<T>(path, a.httpStatus, r.url, fresh, true);
  }

  // A read that worked through the fresh index after `staleUrl`, named by `used`, answered
  // 404: handed to the collector, so a stale index stays heard.
  async function noteRecovered(
    path: string,
    used: IndexRead,
    staleUrl: string | null,
    fresh: IndexRead,
    url: string
  ): Promise<void> {
    deps.recovered({
      path,
      stale: await indexNote(used),
      staleAddress: staleUrl && addressKey(staleUrl),
      fresh: await indexNote(fresh),
      address: addressKey(url),
    });
  }

  async function readOnce<T>(path: string): Promise<AddressedRead<T>> {
    const used = indexRead();
    const r = await resolveIn(path, used);
    const a: Answer<T> = r.url
      ? await getAnswer<T>(r.url, false, path)
      : { data: null, httpStatus: r.httpStatus };
    if (a.data !== null)
      return { result: okOf({ data: a.data, digest: a.digest }), address: r.url };
    if (namedAnswered404(r.url, r, a.httpStatus)) return readAfter404<T>(path, used, r);
    return missingVia<T>(path, a.httpStatus, r.url ?? r.failed, used, false);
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
  // the read through the index, and a 404 of the file the index named reads the index
  // again at a fresh address (readAfter404).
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
    const used = indexRead();
    type Versioned = { r: Resolution; res: Res | null; httpStatus: number | null };
    const versioned = used.promise.then(async (): Promise<Versioned | null> => {
      if (liveOk === true) return null;
      const r = await resolveIn(path, used);
      if (!r.url) return { r, res: null, httpStatus: r.httpStatus };
      const res = await deps.fetch(r.url).catch(() => null);
      return { r, res, httpStatus: res ? res.status : null };
    });
    const liveBody = await bodyOf<T>(await live, path);
    if (liveBody.data !== null)
      return { result: okOf({ data: liveBody.data, digest: liveBody.digest }), address: null };
    const v = await versioned;
    // The live copy answered 200 but its body could not be read: read through the index.
    if (v === null) return readOnce<T>(path);
    const body = await bodyOf<T>(v.res, path);
    if (body.data !== null)
      return { result: okOf({ data: body.data, digest: body.digest }), address: v.r.url };
    if (namedAnswered404(v.r.url, v.r, v.httpStatus)) return readAfter404<T>(path, used, v.r);
    return missingVia<T>(path, v.httpStatus, v.r.url ?? v.r.failed, used, false);
  }

  // The index read now at an address no cache can hold, for readCurrent: shared while in
  // flight, else a new read. Read, it replaces the held index, so later reads resolve
  // through it.
  let indexNowRead: IndexRead | null = null;
  function indexNow(): IndexRead {
    if (indexNowRead) return indexNowRead;
    const entry = readIndex(
      `${deps.bucketUrl}/${INDEX_KEY}.bin?${FRESH_INDEX_QUERY}=${deps.now()}`,
      true,
      "fresh-address"
    );
    indexNowRead = entry;
    entry.promise.then((a) => {
      if (indexNowRead === entry) indexNowRead = null;
      if (a.data !== null) index = entry;
    });
    return entry;
  }

  async function readCurrent(files: CurrentFile[]): Promise<(AddressedRead<unknown> | null)[]> {
    const used = indexNow();
    return Promise.all(
      files.map(async (f): Promise<AddressedRead<unknown> | null> => {
        const r = await resolveIn(f.path, used);
        if (!r.url) return missingVia(f.path, r.httpStatus, r.failed, used, true);
        if (f.unless && digestOfUrl(r.url) === f.unless) return null;
        const a = await getAnswer<unknown>(r.url, false, f.path);
        if (a.data !== null)
          return { result: okOf({ data: a.data, digest: a.digest }), address: r.url };
        return missingVia(f.path, a.httpStatus, r.url, used, true);
      })
    );
  }

  // A fixed address or live copy read with cache "no-cache" when `revalidate`.
  async function readAt<T>(path: string, key: string, revalidate: boolean): Promise<Fetched<T>> {
    const url = `${deps.bucketUrl}/${key}.bin`;
    return fetched(path, await getAnswer<T>(url, revalidate, path), {
      address: addressKey(url),
      index: null,
      retried: false,
    });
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
      return dedupe<Fetched<T>>(`live:${path}`, () => readAt<T>(path, liveKey(path), true));
    },
    async prefetch(path: string) {
      // A season before the trailing one is past whatever the index says, and its files
      // move only when the season is rebuilt. Unless the reader already holds a current
      // index, its prefetch resolves with the browser's own copy of the index (no request
      // when the browser holds one): a prefetch alone never asks the data address for the
      // index. A stale copy whose file answers 404 reads the index at a fresh address, as
      // every read does (readAfter404).
      // A file the page reads at a fixed address (its live copy or its own address) is
      // prefetched there, the URL the page's read then asks for, never through the index
      // (so no index is read, and a 404 there reads no fresh index).
      const fixed = addressFor(path, deps.currYear, deps.now(), null) === "fixed";
      const y = deps.yearFromPath(path);
      const past = y !== null && y < deps.currYear - 1;
      const used = fixed
        ? null
        : past && !indexHeld()
          ? readIndex(`${deps.bucketUrl}/${INDEX_KEY}.bin`, false, "browser-copy")
          : indexRead();
      const r: Resolution = used
        ? await resolveIn(path, used)
        : { url: `${deps.bucketUrl}/${liveKey(path)}.bin`, httpStatus: null, failed: null };
      if (!r.url && !r.failed) return;
      try {
        // Reading the body puts the bytes in the browser's cache; they are not inflated.
        let url = r.url;
        let res = url ? await deps.fetch(url) : null;
        // No file answer: the team part file failed, with its own status.
        if (used && namedAnswered404(url, r, res ? res.status : r.httpStatus)) {
          const fresh = freshIndexAfter(used);
          url = fresh ? (await resolveIn(path, fresh)).url : null;
          res = url && url !== r.url ? await deps.fetch(url) : null;
          if (fresh && url && res && res.ok) await noteRecovered(path, used, r.url ?? r.failed, fresh, url);
        }
        if (res && res.ok) await res.arrayBuffer();
      } catch (e) {
        // A failed prefetch only means a later read asks again.
      }
    },
    readFixed<T>(path: string, opts?: { revalidate?: boolean }) {
      const revalidate = !!opts?.revalidate;
      return dedupe<Fetched<T>>(`fixed:${revalidate}:${path}`, () => readAt<T>(path, path, revalidate));
    },
    manifest,
    index: indexResult,
    readCurrent,
    async isLiveYear(y: number) {
      if (y === deps.currYear) return true;
      const m = await manifest();
      return m?.trailing_year != null && y === m.trailing_year;
    },
  };
}
