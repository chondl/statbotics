// The fresh-or-settled read function (contract 4.4): every page read of a prepared file
// goes through it. Order: the in-memory memo, then the store (IndexedDB), then the
// network by the file's address. Nothing here awaits the index before the store.
// Erasable TypeScript; it imports only other import-free modules, by their .ts path, and
// takes the store, localStorage, the reader and the clock as arguments.
import type { Fetched } from "./fetched";
import type { UnsettledWindow } from "./freshness";
import type { Reader } from "./reader";
// @ts-ignore TS2691: the ".ts" extension lets node's test runner load this module unbundled.
import { FRESH_MS, currentUntil, eventWindow, isFresh, seasonWindows } from "./freshness.ts";
// @ts-ignore TS2691: the ".ts" extension lets node's test runner load this module unbundled.
import { addressFor } from "./paths.ts";
// @ts-ignore TS2691: the ".ts" extension lets node's test runner load this module unbundled.
import { isFixedPath } from "./resolve.ts";
// @ts-ignore TS2691: the ".ts" extension lets node's test runner load this module unbundled.
import { HINT_PREFIX } from "../earlyReads.ts";

export const STORE_VERSION = "v7";
const OLD_PREFIX = "v6_";

// Where a file's unsettled windows come from (contract 2.3): the file holds them, or the
// caller supplies them (null: fresh; [] : settled).
export type Freshness<T> =
  | { kind: "own"; windows: (data: T) => UnsettledWindow[] | null }
  | { kind: "given"; windows: UnsettledWindow[] | null };

// A settled file: no windows (contract 2.3, "every other file").
export const SETTLED: { kind: "given"; windows: UnsettledWindow[] } = { kind: "given", windows: [] };

// The windows a file holds in its `unsettled` field; absent: unknown, so fresh.
export function ownWindows(data: unknown): UnsettledWindow[] | null {
  const windows = (data as { unsettled?: UnsettledWindow[] | null } | null)?.unsettled;
  return Array.isArray(windows) ? windows : null;
}

// A file whose `unsettled` field gives its windows.
export const OWN_WINDOWS = { kind: "own" as const, windows: ownWindows };

// An event file's own window; a missing or malformed date is fresh.
export const eventFreshness: Freshness<{ event: { start_date?: string; end_date?: string } }> = {
  kind: "own",
  windows: (data) => {
    const w = eventWindow(data?.event?.start_date, data?.event?.end_date);
    return w ? [w] : null;
  },
};

// A season's event list: the season windows of the events it holds (contract 2.2). It shows
// live state (event status, current week) while one of its events is unsettled; a past
// season's windows all lie behind now, so its list is settled.
export const seasonEventsFreshness: Freshness<{
  events?: { start_date?: string | null; end_date?: string | null }[];
}> = {
  kind: "own",
  windows: (data) => seasonWindows(Array.isArray(data?.events) ? data.events : []),
};

// Live lists whose files hold no windows (Upcoming Matches, and Noteworthy of the current
// season): fresh, since no file the page holds says when the season's events are settled.
export const LIVE_LIST: { kind: "given"; windows: null } = { kind: "given", windows: null };

// Noteworthy of a season: a live list for the current season, settled for every other.
export function noteworthyFreshness(year: number, currYear: number): Freshness<unknown> {
  return year === currYear ? LIVE_LIST : SETTLED;
}

// The record kept in the store at `v7_${path}`. `address`: the URL the data was read from
// through the index (a versioned or epoch key, so it names the content); absent or null
// for a live copy or a fixed address.
export type StoreRecord<T> = {
  data: T;
  fetchedAt: number;
  checkedAt: number;
  address?: string | null;
};

export type KeyValueStore = {
  get(key: string): Promise<unknown>;
  set(key: string, value: unknown): Promise<void>;
  del(key: string): Promise<void>;
  keys(): Promise<string[]>;
};

export type HintStorage = {
  setItem(key: string, value: string): void;
};

export type StoreDeps = {
  reader: Pick<Reader, "readWithAddress" | "resolve" | "readLive" | "manifest" | "prefetch">;
  store: KeyValueStore;
  // null when localStorage cannot be used; hints are then not written.
  hints: () => HintStorage | null;
  now: () => number;
  currYear: number;
  // Runs fn after the page's next idle moment.
  idle: (fn: () => void) => void;
  log?: (...args: unknown[]) => void;
};

type Answer = { result: Fetched<unknown>; fetchedAt: number };
type MemoEntry = { promise: Promise<Answer>; done: Answer | null };

export function windowsOf<T>(freshness: Freshness<T>, data: T): UnsettledWindow[] | null {
  if (freshness.kind === "given") return freshness.windows;
  try {
    return freshness.windows(data);
  } catch (e) {
    return null;
  }
}

export function makeStore(deps: StoreDeps) {
  const memo = new Map<string, MemoEntry>();
  const lastCheck = new Map<string, number>();
  let cleaned = false;
  const log = deps.log ?? (() => undefined);

  const storeKey = (path: string) => `${STORE_VERSION}_${path}`;

  async function getRecord<T>(path: string): Promise<StoreRecord<T> | null> {
    try {
      const rec = (await deps.store.get(storeKey(path))) as StoreRecord<T> | undefined;
      if (!rec || typeof rec !== "object" || !("data" in rec)) return null;
      return rec;
    } catch (e) {
      return null;
    }
  }

  function writeHint(path: string, until: number) {
    try {
      deps.hints()?.setItem(`${HINT_PREFIX}${path}`, String(until));
    } catch (e) {
      // A full or blocked localStorage only costs a later early read.
    }
  }

  // Writes the record and the hint; neither is awaited by the reader of the data.
  function keep<T>(path: string, rec: StoreRecord<T>, freshness: Freshness<T>) {
    const at = deps.now();
    writeHint(path, currentUntil(windowsOf(freshness, rec.data), rec.checkedAt, at));
    let write: Promise<void>;
    try {
      write = deps.store.set(storeKey(path), rec);
    } catch (e) {
      return;
    }
    Promise.resolve(write).catch((e) => log("Error setting", e));
  }

  // At the first idle moment of a visit: every v6 entry is deleted, once.
  function cleanOldOnce() {
    if (cleaned) return;
    cleaned = true;
    deps.idle(async () => {
      try {
        const keys = await deps.store.keys();
        await Promise.all(
          keys.filter((k) => String(k).startsWith(OLD_PREFIX)).map((k) => deps.store.del(k))
        );
      } catch (e) {
        // Left for a later visit.
      }
    });
  }

  // One network read of a file by its address, with the URL it was read from when that
  // was through the index. A fixed address whose live read fails ends there: reading it
  // again without "no-cache" would take the browser's own, possibly old, copy as current.
  async function network<T>(
    path: string,
    heldFresh: boolean | null
  ): Promise<{ result: Fetched<T>; address: string | null }> {
    try {
      const address = addressFor(path, deps.currYear, deps.now(), heldFresh);
      if (address === "index") return await deps.reader.readWithAddress<T>(path);
      if (address === "probe") {
        // The live copy and the index together: a 404 continues through the index already
        // on its way, so a probe adds a request, not a stage.
        deps.reader.manifest().catch(() => null);
      }
      const live = await deps.reader.readLive<T>(path);
      if (live.status === "ok" || isFixedPath(path)) return { result: live, address: null };
      return await deps.reader.readWithAddress<T>(path);
    } catch (e) {
      return { result: { status: "missing", path }, address: null };
    }
  }

  // The background check of a settled copy: at most once per minute per file; it writes
  // the store and the hint, never the memo. It waits for two idle moments: the first can
  // come between the answer and the page drawing it, and the check must not compete with
  // the draw. A copy read through the index whose address the index still gives holds the
  // same bytes: nothing is read or written. Otherwise the file is read, inflated and
  // parsed once and written as is.
  function checkLater<T>(path: string, freshness: Freshness<T>, rec: StoreRecord<T>) {
    const t = deps.now();
    const last = lastCheck.get(path);
    if (last !== undefined && t - last < FRESH_MS) return;
    lastCheck.set(path, t);
    const check = async () => {
      if (rec.address && addressFor(path, deps.currYear, deps.now(), false) === "index") {
        if ((await deps.reader.resolve(path)) === rec.address) return;
      }
      const { result, address } = await network<T>(path, false);
      if (result.status !== "ok") return;
      const at = deps.now();
      keep(path, { data: result.data, fetchedAt: at, checkedAt: at, address }, freshness);
    };
    deps.idle(() => deps.idle(check));
  }

  async function load<T>(path: string, freshness: Freshness<T>): Promise<Answer> {
    cleanOldOnce();
    const rec = await getRecord<T>(path);
    const t = deps.now();
    let heldFresh: boolean | null = null;
    if (rec) {
      const windows = windowsOf(freshness, rec.data);
      heldFresh = isFresh(windows, t);
      // A fresh copy inside its minute, or a settled copy checked after its data last
      // settled: drawn at once. A settled copy is then checked in the background.
      if (t < currentUntil(windows, rec.checkedAt, t)) {
        if (!heldFresh && t - rec.checkedAt >= FRESH_MS) checkLater(path, freshness, rec);
        return { result: { status: "ok", data: rec.data }, fetchedAt: rec.checkedAt };
      }
    }
    const { result, address } = await network<T>(path, heldFresh);
    if (result.status === "ok") {
      keep(path, { data: result.data, fetchedAt: t, checkedAt: t, address }, freshness);
      lastCheck.set(path, t);
      return { result, fetchedAt: t };
    }
    if (rec) {
      log(`Served a stored copy after a failed read: ${path}`);
      return { result: { status: "ok", data: rec.data }, fetchedAt: rec.checkedAt };
    }
    return { result, fetchedAt: t };
  }

  function memoValid<T>(entry: MemoEntry, freshness: Freshness<T>): boolean {
    if (!entry.done) return true; // in flight: shared
    const { result, fetchedAt } = entry.done;
    if (result.status !== "ok") return false;
    const t = deps.now();
    return t < currentUntil(windowsOf(freshness, result.data as T), fetchedAt, t);
  }

  function readFreshOrSettled<T>(path: string, freshness: Freshness<T>): Promise<Fetched<T>> {
    const hit = memo.get(path);
    if (hit && memoValid(hit, freshness)) {
      return hit.promise.then((a) => a.result as Fetched<T>);
    }
    const entry: MemoEntry = { promise: load(path, freshness), done: null };
    memo.set(path, entry);
    entry.promise.then(
      (a) => {
        entry.done = a;
        if (a.result.status !== "ok" && memo.get(path) === entry) memo.delete(path);
      },
      () => {
        if (memo.get(path) === entry) memo.delete(path);
      }
    );
    return entry.promise.then((a) => a.result as Fetched<T>);
  }

  async function peekStored<T>(path: string): Promise<{ data: T; fetchedAt: number } | null> {
    const rec = await getRecord<T>(path);
    return rec ? { data: rec.data, fetchedAt: rec.fetchedAt } : null;
  }

  function prefetchFile(path: string): Promise<void> {
    return deps.reader.prefetch(path).catch(() => undefined);
  }

  return { readFreshOrSettled, peekStored, prefetchFile };
}

export type Store = ReturnType<typeof makeStore>;
