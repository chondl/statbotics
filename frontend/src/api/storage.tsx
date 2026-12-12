import { get, set } from "idb-keyval";
import pako from "pako";

import { BUCKET_URL, CURR_YEAR } from "../constants";
import { log } from "../utils";
import { Fetched } from "./core/fetched";
import type { UnsettledWindow } from "./core/freshness";
import { makeMemo } from "./core/memo";
import { Reader, makeReader } from "./core/reader";
import { resolvePath } from "./core/resolve";
import { yearFromPath } from "./yearFromPath";

// Every page read is a read of a prepared file in the bucket. Nothing here reaches
// the server: the two server calls that remain live in serverExceptions.ts.

export const version = "v6";

export function decompress(buffer: ArrayBuffer | Uint8Array) {
  const bytes = buffer instanceof Uint8Array ? buffer : new Uint8Array(buffer);
  return JSON.parse(pako.inflate(bytes, { to: "string" }));
}

let reader: Reader | null = null;

function getReader(): Reader {
  if (!reader) {
    reader = makeReader({
      fetch: (url, init) => fetch(url, init),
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

// A live year refreshes continuously: the current year, or the trailing year
// while the backend's trailing window is open (manifest.trailing_year).
export function isLiveYear(year: number): Promise<boolean> {
  return getReader().isLiveYear(year);
}

// Seconds a copy is kept in IndexedDB: a minute for live years, an hour otherwise.
export async function ttlForYear(year: number | null): Promise<number> {
  if (year === null) return 60;
  return (await isLiveYear(year)) ? 60 : 60 * 60;
}

async function cacheGet(key: string): Promise<{ data: any; expiry: number } | null> {
  try {
    const [expiry, data] = await Promise.all([get(`${key}_expiry`), get(key)]);
    if (!expiry || data === undefined) return null;
    return { data, expiry };
  } catch (e) {
    return null;
  }
}

async function cachePut(key: string, data: any, ttlSeconds: number) {
  try {
    await set(`${key}_expiry`, Date.now() + 1000 * ttlSeconds);
    await set(key, data);
  } catch (e) {
    log("Error setting", e);
  }
}

// Reads a prepared file by logical path, kept in IndexedDB for ttlSeconds. When the
// bucket cannot be read, a stale copy is served if there is one.
// Reads of one file on a page share one request (the match page reads its event file
// for the match and again for the event's alliances and other matches).
const memo = makeMemo(() => Date.now());

export function readPrepared<T>(path: string, ttlSeconds: number): Promise<Fetched<T>> {
  return memo.get(path, ttlSeconds, () => readPreparedOnce<T>(path, ttlSeconds));
}

async function readPreparedOnce<T>(path: string, ttlSeconds: number): Promise<Fetched<T>> {
  const key = `${version}_${path}`;
  const cached = await cacheGet(key);
  if (cached && Date.now() <= cached.expiry) {
    return { status: "ok", data: cached.data as T };
  }
  const result = await getReader().read<T>(path);
  if (result.status === "ok") {
    await cachePut(key, result.data, ttlSeconds);
    return result;
  }
  if (cached) {
    log(`Served stale cache: ${path}`);
    return { status: "ok", data: cached.data as T };
  }
  return result;
}

// Reads a file at a fixed address (home/…, icons/…). With revalidate, the browser
// asks the bucket whether its copy is current (`cache: "no-cache"`).
export function readFixed<T>(path: string, opts?: { revalidate?: boolean }): Promise<Fetched<T>> {
  return getReader().readFixed<T>(path, opts);
}

// Where a file's unsettled windows come from (contract 2.3): the file holds them, or the
// caller supplies them (null: fresh).
export type Freshness<T> =
  | { kind: "own"; windows: (data: T) => UnsettledWindow[] | null }
  | { kind: "given"; windows: UnsettledWindow[] | null };

// Reads a prepared file by the fresh-or-settled rule (contract 4.4).
export function readFreshOrSettled<T>(path: string, freshness: Freshness<T>): Promise<Fetched<T>> {
  void path;
  void freshness;
  throw new Error("not built");
}

// The store's copy of a file, of any age, or null.
export function peekStored<T>(path: string): Promise<{ data: T; fetchedAt: number } | null> {
  void path;
  throw new Error("not built");
}

// Loads a file's bytes into the browser's cache without inflating or parsing them.
export function prefetchFile(path: string): Promise<void> {
  void path;
  throw new Error("not built");
}

// The address of an icon sheet image from its key in a sheet index.
export function iconSheetUrl(sheetKey: string): string {
  void sheetKey;
  throw new Error("not built");
}

// An image at the data address as a Blob, or null when it cannot be read.
export function readImageBlob(url: string): Promise<Blob | null> {
  void url;
  throw new Error("not built");
}

// The connection hint and head script that _document.tsx puts in the HTML's head.
export function earlyHead(): { preconnect: string; script: string } {
  throw new Error("not built");
}
