import { del, get, keys, set } from "idb-keyval";
import pako from "pako";

import { BUCKET_URL, CURR_YEAR } from "../constants";
import { log } from "../utils";
import { localStorageOrNull } from "../utils/safeStorage";
import { Fetched } from "./core/fetched";
import type { Gate } from "./core/intent";
import { makeQuiet } from "./core/idleSet";
import { Destination, FileRead, PageReadDeps, isHeader, readPageFirst } from "./core/pageReads";
import { followsTeam } from "../home/useFollow";
import { IndexResult, Reader, makeReader } from "./core/reader";
import { resolvePath } from "./core/resolve";
import { Freshness, STORE_VERSION, Store, makeStore } from "./core/store";
import { earlyScript, makeEarlyHandover } from "./earlyReads";
import { reportCaughtError, reportRecoveredRead, reportStoreSilent } from "./errorReports";
import { noteStoredCopy } from "./storedCopies";
import { yearFromPath } from "./yearFromPath";

// Every page read is a read of a prepared file at the data address. Nothing here
// reaches the server: the two server calls that remain live in serverExceptions.ts.

export type { Freshness } from "./core/store";

// Store keys are `v7_${path}`, one record `{ data, fetchedAt, checkedAt }` per file.
export const version = STORE_VERSION;

export function decompress(buffer: ArrayBuffer | Uint8Array) {
  const bytes = buffer instanceof Uint8Array ? buffer : new Uint8Array(buffer);
  return JSON.parse(pako.inflate(bytes, { to: "string" }));
}

function earlyReads(): { [url: string]: Promise<Response> } | undefined {
  return typeof window === "undefined" ? undefined : (window as any).__statboticsEarly;
}

function afterIdle(fn: () => void) {
  if (typeof window !== "undefined" && "requestIdleCallback" in window) {
    (window as any).requestIdleCallback(() => fn());
  } else {
    setTimeout(fn, 0);
  }
}

// The page's first reads take the head script's requests; the rest are dropped after them.
const handover = makeEarlyHandover<Response>(earlyReads, afterIdle);

// The page's reads in flight, for the idle set, which starts at an idle moment with none.
const quiet = makeQuiet(afterIdle);

// A page read: counted by the early-read handover and by the idle set's quiet.
function track<P>(read: Promise<P>): Promise<P> {
  return quiet.track(handover.track(read));
}

// Runs fn at the browser's next idle moment with no page read in flight.
export function whenQuiet(fn: () => void): void {
  quiet.when(fn);
}

// The reader's requests: one the head script already sent is taken (once) instead of
// sending it again.
function send(url: string, init?: { cache?: "no-cache" }): Promise<Response> {
  return handover.take(url, init) ?? fetch(url, init);
}

// The first 12 hex digits of the SHA-256 of a file's bytes (the reader's `digest`), by the
// browser's own Web Crypto: every page is served over https, where it exists.
async function sha256First12(bytes: ArrayBuffer): Promise<string> {
  const hash = new Uint8Array(await crypto.subtle.digest("SHA-256", bytes));
  let hex = "";
  for (let i = 0; i < 6; i++) hex += hash[i].toString(16).padStart(2, "0");
  return hex;
}

let reader: Reader | null = null;

function getReader(): Reader {
  if (!reader) {
    reader = makeReader({
      fetch: send,
      bucketUrl: BUCKET_URL,
      currYear: CURR_YEAR,
      inflate: (b) => pako.inflate(new Uint8Array(b), { to: "string" }),
      yearFromPath,
      now: () => Date.now(),
      resolvePath,
      recovered: reportRecoveredRead,
      digest: sha256First12,
    });
  }
  return reader;
}

let store: Store | null = null;

function getStore(): Store {
  if (!store) {
    store = makeStore({
      reader: getReader(),
      store: {
        get: (k) => get(k),
        set: (k, v) => set(k, v),
        del: (k) => del(k),
        keys: async () => (await keys()).map(String),
      },
      hints: localStorageOrNull,
      now: () => Date.now(),
      currYear: CURR_YEAR,
      idle: afterIdle,
      timer: (fn, ms) => {
        const id = setTimeout(fn, ms);
        return () => clearTimeout(id);
      },
      storeSilent: reportStoreSilent,
      readThrew: reportCaughtError,
      log,
    });
  }
  return store;
}

// A live year refreshes continuously: the current year, or the trailing year
// while the backend's trailing window is open (manifest.trailing_year).
export function isLiveYear(year: number): Promise<boolean> {
  return track(getReader().isLiveYear(year));
}

// The index as a read's result, with what its read asked for: the one of the minute, else a
// request. The Events page reads its `trailing_windows` (leftover 5.2) while the previous
// season can still be open.
export function readIndex(): Promise<IndexResult> {
  return track(getReader().index());
}

// Reads a prepared file by the fresh-or-settled rule (contract 2.3, 4.4): the memo, then
// the store, then the network. A fresh copy past its minute is not drawn; a settled copy
// checked after its data settled is drawn at once and checked in the background. When the data address cannot be read,
// a stored copy of any age is served, with its time, and the page says so (storedCopies.ts).
export function readFreshOrSettled<T>(path: string, freshness: Freshness<T>): Promise<Fetched<T>> {
  return track(getStore().readFreshOrSettled<T>(path, freshness)).then((result) => {
    if (result.status === "ok" && result.storedAt !== undefined) noteStoredCopy(result.storedAt);
    return result;
  });
}

// An intent read (intentReads.ts): the destination page's first reads, through the same
// read function, memo and store as the page's own, each file read through the gate that
// bounds the requests in flight. Not tracked by the early-read handover: they are not the
// shown page's first reads.
// A team, event or match page reads event files, whose reads (intentPageReads.ts) are
// loaded first: only then, so a page with no intent toward one loads none of their code.
// A companion read (`of`) is weighed beside its file.
export function startIntentRead(destination: Destination, gate: Gate): Promise<unknown> {
  const s = getStore();
  const deps: PageReadDeps = {
    currYear: CURR_YEAR,
    read: <T,>(path: string, freshness: Freshness<T>) =>
      gate(
        path,
        () => s.readFreshOrSettled<T>(path, freshness, { intent: true }),
        freshness.kind === "of" ? freshness.path : undefined
      ),
    peek: s.peekStored,
    rehint: s.rehint,
    followsTeam: followsTeam(),
  };
  if (isHeader(destination)) return readPageFirst(destination, deps);
  return prepareIntentReads().then((m) => {
    m.installSeasonFigures();
    return readPageFirst(destination, { ...deps, readEventFile: m.readIntentEventFile });
  });
}

// The readers an intent read toward a team, event or match page needs (intentPageReads.ts,
// a chunk no page's HTML names), loaded ahead once the first page is drawn and the browser is
// idle (intentReads.ts), so that intent read does not first wait for their code. webpack
// keeps a loaded chunk; a chunk that failed to load is asked for again at the next call.
export function prepareIntentReads() {
  return import("./intentPageReads");
}

// Installs the store's companion reads (core/companions.ts), once: by the fetchers that
// read event files, through seasonFiguresReads.ts.
export function installCompanions(make: Parameters<Store["installCompanions"]>[0]): void {
  getStore().installCompanions(make);
}

// A head start of the idle set (core/idleSet.ts): the file's bytes by the byte-only path,
// unless the page holds the file as current. Not a page read: not tracked.
export function headStart(f: FileRead): Promise<void> {
  return getStore().headStart(f.path, f.freshness);
}

// The file as the data address gives it now: no memo, no stored copy, nothing written.
export function readNow<T>(path: string): Promise<Fetched<T>> {
  return getStore().readNow<T>(path);
}

// Files as the index read now at an address no cache can hold names them, each kept and
// made the memo's copy (core/store.ts readCurrent): an event or match page's read of a
// matching pair (the season-file design's Choice 3).
export function readCurrent(
  files: Parameters<Store["readCurrent"]>[0]
): ReturnType<Store["readCurrent"]> {
  return track(getStore().readCurrent(files));
}

// Writes the hint of a file the page holds in memory again under the given freshness.
export function rehint<T>(path: string, freshness: Freshness<T>): void {
  getStore().rehint<T>(path, freshness);
}

// The store's copy of a file, of any age, or null. Counted as one of the page's first reads
// (the current-season team page peeks before it reads), so the page collector does not
// start while it is on its way.
export function peekStored<T>(path: string): Promise<{ data: T; fetchedAt: number } | null> {
  return track(getStore().peekStored<T>(path));
}

// Loads a file's bytes into the browser's cache without inflating or parsing them.
export function prefetchFile(path: string): Promise<void> {
  return getStore().prefetchFile(path);
}

// Reads a file at a fixed address (home/…, icons/…, icon_sheets/…). With revalidate, the
// browser asks the data address whether its copy is current (`cache: "no-cache"`).
export function readFixed<T>(path: string, opts?: { revalidate?: boolean }): Promise<Fetched<T>> {
  return track(getReader().readFixed<T>(path, opts));
}

// The address of an icon sheet image from its key in a sheet index.
export function iconSheetUrl(sheetKey: string): string {
  return `${BUCKET_URL}/${sheetKey}.webp`;
}

// An image at the data address as a Blob, or null when it cannot be read.
export async function readImageBlob(url: string): Promise<Blob | null> {
  try {
    const res = await fetch(url);
    return res.ok ? await res.blob() : null;
  } catch (e) {
    return null;
  }
}

// Whether an image at the data address loads: its bytes are read into the browser's cache,
// so a CSS background of the same address that follows uses them.
export async function probeImage(url: string): Promise<boolean> {
  try {
    const res = await fetch(url);
    if (!res.ok) return false;
    await res.arrayBuffer();
    return true;
  } catch (e) {
    return false;
  }
}

// The connection hint and head script that _document.tsx puts in the HTML's head.
export function earlyHead(): { preconnect: string; script: string } {
  return {
    preconnect: BUCKET_URL,
    script: earlyScript({ bucket: BUCKET_URL, currYear: CURR_YEAR }),
  };
}
