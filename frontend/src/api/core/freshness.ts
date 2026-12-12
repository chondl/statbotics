// The fresh-or-settled rule (contract 2.1 to 2.3): when a stored copy of a prepared
// file may be used with no request. Import-free, erasable TypeScript.

// [from_ms, until_ms): the interval during which an event is unsettled.
export type UnsettledWindow = [number, number];

// A fresh copy is current for one minute after it was read or checked.
export const FRESH_MS = 60_000;
// The current until of a settled copy when no unsettled window lies ahead.
export const SETTLED_UNTIL = Number.MAX_SAFE_INTEGER;

const HOUR_MS = 3_600_000;
// The gate widens an event's dates by 14 h before and 12 h after for every time zone;
// an event settles 48 h after that.
const BEFORE_MS = 14 * HOUR_MS;
const AFTER_END_DAY_MS = (24 + 12 + 48) * HOUR_MS;

// 00:00 UTC of a "YYYY-MM-DD" date, or null when it is not one.
function dayMs(date: string | null | undefined): number | null {
  if (typeof date !== "string") return null;
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(date);
  if (!m) return null;
  const [y, mo, d] = [Number(m[1]), Number(m[2]), Number(m[3])];
  const ms = Date.UTC(y, mo - 1, d);
  const back = new Date(ms);
  if (back.getUTCFullYear() !== y || back.getUTCMonth() !== mo - 1 || back.getUTCDate() !== d) {
    return null;
  }
  return ms;
}

// An event's unsettled window from its "YYYY-MM-DD" dates; null when a date is missing
// or malformed (the caller then treats the event as fresh: a request is the safe error).
export function eventWindow(
  startDate: string | null | undefined,
  endDate: string | null | undefined
): UnsettledWindow | null {
  const start = dayMs(startDate);
  const end = dayMs(endDate);
  if (start === null || end === null) return null;
  return [start - BEFORE_MS, end + AFTER_END_DAY_MS];
}

// Season windows (contract 2.2): every event's window, sorted by start and merged when the
// next one starts before the current one ends. An event without two valid dates is left
// out, as the backend leaves it out of a file's `unsettled` field.
export function seasonWindows(
  events: { start_date?: string | null; end_date?: string | null }[]
): UnsettledWindow[] {
  const ws = events
    .map((e) => eventWindow(e?.start_date, e?.end_date))
    .filter((w): w is UnsettledWindow => w !== null)
    .sort((a, b) => a[0] - b[0]);
  const out: UnsettledWindow[] = [];
  for (const w of ws) {
    const last = out[out.length - 1];
    if (last && w[0] <= last[1]) last[1] = Math.max(last[1], w[1]);
    else out.push([w[0], w[1]]);
  }
  return out;
}

// Whether a copy with these windows is fresh at now; unknown windows (null) are fresh.
export function isFresh(windows: UnsettledWindow[] | null, now: number): boolean {
  if (windows === null) return true;
  return windows.some(([from, until]) => from <= now && now < until);
}

// The smallest window start after now, or null.
export function nextUnsettledFrom(windows: UnsettledWindow[], now: number): number | null {
  let next: number | null = null;
  for (const [from] of windows) {
    if (from > now && (next === null || from < next)) next = from;
  }
  return next;
}

// The end of the latest window that closed at or before now (the moment the copy's data
// last settled), or null when none has.
export function lastSettledAt(windows: UnsettledWindow[], now: number): number | null {
  let last: number | null = null;
  for (const [, until] of windows) {
    if (until <= now && (last === null || until > last)) last = until;
  }
  return last;
}

// Until when a copy read or checked at fetchedAt needs no request, judged at now: a
// fresh copy for one minute; a settled one until the next window opens, but only when it
// was checked at or after the moment its data last settled. A settled copy checked
// before that moment may hold data that changed afterwards: it is already expired.
export function currentUntil(
  windows: UnsettledWindow[] | null,
  fetchedAt: number,
  now: number
): number {
  if (windows === null || isFresh(windows, now)) return fetchedAt + FRESH_MS;
  const settledAt = lastSettledAt(windows, now);
  if (settledAt !== null && fetchedAt < settledAt) return fetchedAt;
  return nextUnsettledFrom(windows, now) ?? SETTLED_UNTIL;
}

// Dec 28 00:00 America/Los_Angeles of the trailing season, in ms (Pacific standard
// time, UTC−8, holds in late December).
export function trailingCloseMs(trailingYear: number): number {
  return Date.UTC(trailingYear, 11, 28, 8, 0);
}

// Whether a season is a live year at now: the current season, or the trailing season
// before its trailing close instant.
export function isLiveYearAt(year: number, currYear: number, now: number): boolean {
  if (year === currYear) return true;
  return year === currYear - 1 && now < trailingCloseMs(year);
}
