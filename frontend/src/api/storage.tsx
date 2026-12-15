import { del, get, keys, set } from "idb-keyval";
import pako from "pako";

import { BUCKET_URL, CURR_YEAR } from "../constants";
import { log } from "../utils";
import { Fetched } from "./core/fetched";
import type { Gate } from "./core/intent";
import { Destination, readPageFirst } from "./core/pageReads";
import { Reader, makeReader } from "./core/reader";
import { resolvePath } from "./core/resolve";
import { Freshness, STORE_VERSION, Store, makeStore } from "./core/store";
import { earlyScript, makeEarlyHandover } from "./earlyReads";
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

// Runs `fn` at an idle moment after the page's first reads are done (the page collector's
// start, _app.tsx).
export function afterFirstReads(fn: () => void): void {
  handover.afterFirstReads(fn);
}

// The reader's requests: one the head script already sent is taken (once) instead of
// sending it again.
function send(url: string, init?: { cache?: "no-cache" }): Promise<Response> {
  return handover.take(url, init) ?? fetch(url, init);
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
    });
  }
  return reader;
}

function localStorageOrNull(): Storage | null {
  try {
    return typeof window === "undefined" ? null : window.localStorage;
  } catch (e) {
    return null;
  }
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
      log,
    });
  }
  return store;
}

// A live year refreshes continuously: the current year, or the trailing year
// while the backend's trailing window is open (manifest.trailing_year).
export function isLiveYear(year: number): Promise<boolean> {
  return handover.track(getReader().isLiveYear(year));
}

// Reads a prepared file by the fresh-or-settled rule (contract 2.3, 4.4): the memo, then
// the store, then the network. A fresh copy past its minute is not drawn; a settled copy
// checked after its data settled is drawn at once and checked in the background. When the data address cannot be read,
// a stored copy of any age is served, with its time, and the page says so (storedCopies.ts).
export function readFreshOrSettled<T>(path: string, freshness: Freshness<T>): Promise<Fetched<T>> {
  return handover.track(getStore().readFreshOrSettled<T>(path, freshness)).then((result) => {
    if (result.status === "ok" && result.storedAt !== undefined) noteStoredCopy(result.storedAt);
    return result;
  });
}

// An intent read (intentReads.ts): the destination page's first reads, through the same
// read function, memo and store as the page's own, each file read through the gate that
// bounds the requests in flight. Not tracked by the early-read handover: they are not the
// shown page's first reads.
export function startIntentRead(destination: Destination, gate: Gate): Promise<unknown> {
  const s = getStore();
  return readPageFirst(destination, {
    currYear: CURR_YEAR,
    read: <T,>(path: string, freshness: Freshness<T>) =>
      gate(path, () => s.readFreshOrSettled<T>(path, freshness, { intent: true })),
    peek: s.peekStored,
    rehint: s.rehint,
  });
}

// The file as the data address gives it now: no memo, no stored copy, nothing written.
export function readNow<T>(path: string): Promise<Fetched<T>> {
  return getStore().readNow<T>(path);
}

// Writes the hint of a file the page holds in memory again under the given freshness.
export function rehint<T>(path: string, freshness: Freshness<T>): void {
  getStore().rehint<T>(path, freshness);
}

// The store's copy of a file, of any age, or null. Counted as one of the page's first reads
// (the current-season team page peeks before it reads), so the page collector does not
// start while it is on its way.
export function peekStored<T>(path: string): Promise<{ data: T; fetchedAt: number } | null> {
  return handover.track(getStore().peekStored<T>(path));
}

// Loads a file's bytes into the browser's cache without inflating or parsing them.
export function prefetchFile(path: string): Promise<void> {
  return getStore().prefetchFile(path);
}

// Reads a file at a fixed address (home/…, icons/…, icon_sheets/…). With revalidate, the
// browser asks the data address whether its copy is current (`cache: "no-cache"`).
export function readFixed<T>(path: string, opts?: { revalidate?: boolean }): Promise<Fetched<T>> {
  return handover.track(getReader().readFixed<T>(path, opts));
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
