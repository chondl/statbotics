// Early reads (contract 4.5): the first data requests of a page, sent by a small script
// in the HTML's head while the page's scripts load. It reads only the data address.
// Import-free, erasable TypeScript.

// localStorage key prefix of a hint: until when the store's copy of a file needs no request.
export const HINT_PREFIX = "statbotics.current.v1:";
// The global holding each early read's promise by URL, until the reader takes it.
export const EARLY_GLOBAL = "__statboticsEarly";
export const EARLY_SCRIPT_MAX_BYTES = 1200;

// The absolute URLs a page at loc requests early (with cache "no-cache").
export function earlyRequests(
  loc: { pathname: string; search: string; hash: string },
  now: number,
  hint: (path: string) => number | null,
  cfg: { bucket: string; currYear: number }
): string[] {
  void loc;
  void now;
  void hint;
  void cfg;
  throw new Error("not built");
}

// The handover: a reader's request with cache "no-cache" whose URL the head script
// already requested takes that request's promise, once (the entry is deleted).
// Undefined: no early read for it, so the caller sends its own request.
export function takeEarly<R>(
  url: string,
  init: { cache?: "no-cache" } | undefined,
  early: { [url: string]: Promise<R> } | undefined | null
): Promise<R> | undefined {
  if (!early || init?.cache !== "no-cache" || !Object.prototype.hasOwnProperty.call(early, url)) {
    return undefined;
  }
  const p = early[url];
  delete early[url];
  return p;
}

// The head script's text: an IIFE of at most EARLY_SCRIPT_MAX_BYTES that starts each
// early read and keeps its promise in window[EARLY_GLOBAL].
export function earlyScript(cfg: { bucket: string; currYear: number }): string {
  void cfg;
  throw new Error("not built");
}
