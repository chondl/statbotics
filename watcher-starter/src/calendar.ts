// The grant's calendar (the watcher design, "What is asked, every day of a live season";
// details, "Asking TBA"). Pure functions of the season's event lists and the calendar clock.
//
// The rules are the backend's, read from the same dates:
// - a watch day: an event of a live season within its dates, by `events_in_play`
//   (`backend/src/data/router.py`): start date at most the UTC date 14 hours ahead and end
//   date at least the UTC date 12 hours back;
// - settled: 84 hours after the end date's 00:00 UTC (`backend/src/site/freshness.py`);
// - a live season: the current season, and the one before it until Dec 28 00:00 Pacific of
//   its year (`backend/src/data/trailing.py`).
import type { Settings } from "./settings";

export type Event = { key: string; start_date: string; end_date: string };

// How often an event's paths are asked: `near` every cycle, `mid` every WATCHER_MID_S, `far`
// every WATCHER_FAR_S, `ended` (its matches only) every WATCHER_ENDED_S; `settled` never.
export type Tier = "near" | "mid" | "far" | "ended" | "settled";

const HOUR_MS = 3_600_000;
const DAY_MS = 24 * HOUR_MS;
const SETTLED_AFTER_END_MS = (24 + 12 + 48) * HOUR_MS;
const DATE = /^\d{4}-\d{2}-\d{2}$/;

// 00:00 UTC of a valid `YYYY-MM-DD`, or null.
export function midnightMs(value: unknown): number | null {
  if (typeof value !== "string" || !DATE.test(value)) return null;
  const [y, m, d] = value.split("-").map(Number);
  const ms = Date.UTC(y, m - 1, d);
  const back = new Date(ms);
  if (back.getUTCFullYear() !== y || back.getUTCMonth() !== m - 1 || back.getUTCDate() !== d) return null;
  return ms;
}

const utcDate = (ms: number): string => new Date(ms).toISOString().slice(0, 10);

export function dated(e: Event): boolean {
  return midnightMs(e.start_date) !== null && midnightMs(e.end_date) !== null;
}

// `events_in_play` for one event.
export function inWindow(e: Event, nowMs: number): boolean {
  const hi = utcDate(nowMs + 14 * HOUR_MS);
  const lo = utcDate(nowMs - 12 * HOUR_MS);
  return e.start_date <= hi && e.end_date >= lo;
}

export function settled(e: Event, nowMs: number): boolean {
  const end = midnightMs(e.end_date);
  return end !== null && nowMs >= end + SETTLED_AFTER_END_MS;
}

// An event's tier at the calendar time `nowMs`. An event without two valid dates never
// settles (the backend's rule) and is asked every cycle; the calendar names it (`undated`).
export function tierOf(e: Event, nowMs: number, s: Settings): Tier {
  if (!dated(e)) return "near";
  if (settled(e, nowMs)) return "settled";
  if (inWindow(e, nowMs)) return "near";
  if (e.end_date < utcDate(nowMs - 12 * HOUR_MS)) return "ended";
  const ahead = (midnightMs(e.start_date) as number) - nowMs;
  if (ahead <= s.nearDays * DAY_MS) return "near";
  if (ahead <= s.midDays * DAY_MS) return "mid";
  return "far";
}

// Whether `nowMs` is inside one of the stretches the rehearsal marks as without play
// (WITHOUT_PLAY, calendar times), during which no day is a watch day.
function withoutPlay(nowMs: number, s: Settings): boolean {
  return s.withoutPlay.some(([from, to]) => nowMs >= from && nowMs < to);
}

export function watchDay(events: Event[], nowMs: number, s: Settings): boolean {
  if (withoutPlay(nowMs, s)) return false;
  return events.some((e) => dated(e) && inWindow(e, nowMs));
}

// The watch windows of `events` in calendar ms, sorted, overlapping ones joined, with the
// rehearsal's stretches without play cut out: `[from, until)` pairs inside which `watchDay`
// is true. An event's window is `inWindow`'s solved for the time: from 14 hours before its
// start date's 00:00 UTC to 36 hours after its end date's. The failure check reads them
// from the calendar to judge the watcher's lateness, so a grant that stopped writing the
// calendar still leaves the watch days it knew.
export function watchWindows(events: Event[], s: Settings): [number, number][] {
  const spans = events
    .filter(dated)
    .map((e) => [(midnightMs(e.start_date) as number) - 14 * HOUR_MS, (midnightMs(e.end_date) as number) + 36 * HOUR_MS] as [number, number])
    .filter(([from, until]) => until > from)
    .sort((a, b) => a[0] - b[0]);
  const joined: [number, number][] = [];
  for (const [from, until] of spans) {
    const last = joined[joined.length - 1];
    if (last !== undefined && from <= last[1]) last[1] = Math.max(last[1], until);
    else joined.push([from, until]);
  }
  let out = joined;
  for (const [cutFrom, cutTo] of s.withoutPlay) {
    out = out.flatMap(([from, until]): [number, number][] => {
      if (cutTo <= from || cutFrom >= until) return [[from, until]];
      const kept: [number, number][] = [];
      if (cutFrom > from) kept.push([from, cutFrom]);
      if (cutTo < until) kept.push([cutTo, until]);
      return kept;
    });
  }
  return out;
}

// Dec 28 00:00 Pacific falls in standard time every year: 08:00 UTC.
export function trailingCloseMs(year: number): number {
  return Date.UTC(year, 11, 28, 8);
}

export function liveSeasons(current: number, nowMs: number): number[] {
  return nowMs < trailingCloseMs(current - 1) ? [current, current - 1] : [current];
}

// The Pacific calendar date and hour at `nowMs`.
const PACIFIC = new Intl.DateTimeFormat("en-CA", {
  timeZone: "America/Los_Angeles",
  year: "numeric",
  month: "2-digit",
  day: "2-digit",
  hour: "2-digit",
  hourCycle: "h23",
});

export function pacific(nowMs: number): { date: string; hour: number } {
  const parts = Object.fromEntries(PACIFIC.formatToParts(new Date(nowMs)).map((p) => [p.type, p.value]));
  return { date: `${parts.year}-${parts.month}-${parts.day}`, hour: Number(parts.hour) };
}

// The nightly pass's hour, 03:00 Pacific.
export const NIGHTLY_HOUR = 3;

// The Pacific date whose nightly pass is due at `nowMs`, or null: from 03:00 Pacific, once a
// date (`lastDate` is the date of the last pass started).
export function nightlyDue(nowMs: number, lastDate: string | null): string | null {
  const p = pacific(nowMs);
  if (p.hour < NIGHTLY_HOUR) return null;
  return p.date === lastDate ? null : p.date;
}
