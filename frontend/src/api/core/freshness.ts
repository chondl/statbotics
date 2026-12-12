// The fresh-or-settled rule (contract 2.1 to 2.3): when a stored copy of a prepared
// file may be used with no request. Import-free, erasable TypeScript.

// [from_ms, until_ms): the interval during which an event is unsettled.
export type UnsettledWindow = [number, number];

// A fresh copy is current for one minute after it was read or checked.
export const FRESH_MS = 60_000;
// The current until of a settled copy when no unsettled window lies ahead.
export const SETTLED_UNTIL = Number.MAX_SAFE_INTEGER;

// An event's unsettled window from its "YYYY-MM-DD" dates; null when a date is missing
// or malformed.
export function eventWindow(
  startDate: string | null | undefined,
  endDate: string | null | undefined
): UnsettledWindow | null {
  void startDate;
  void endDate;
  throw new Error("not built");
}

// Whether a copy with these windows is fresh at now; unknown windows (null) are fresh.
export function isFresh(windows: UnsettledWindow[] | null, now: number): boolean {
  void windows;
  void now;
  throw new Error("not built");
}

// The smallest window start after now, or null.
export function nextUnsettledFrom(windows: UnsettledWindow[], now: number): number | null {
  void windows;
  void now;
  throw new Error("not built");
}

// Until when a copy read or checked at fetchedAt needs no request.
export function currentUntil(
  windows: UnsettledWindow[] | null,
  fetchedAt: number,
  now: number
): number {
  void windows;
  void fetchedAt;
  void now;
  throw new Error("not built");
}

// Dec 28 00:00 America/Los_Angeles of the trailing season, in ms.
export function trailingCloseMs(trailingYear: number): number {
  void trailingYear;
  throw new Error("not built");
}

// Whether a season is a live year at now: the current season, or the trailing season
// before its trailing close instant.
export function isLiveYearAt(year: number, currYear: number, now: number): boolean {
  void year;
  void currYear;
  void now;
  throw new Error("not built");
}
