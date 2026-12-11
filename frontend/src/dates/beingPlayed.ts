// Whether an event is being played, by the dates in its own time zone (contract 5.3).
// Import-free, erasable TypeScript: `now` and `currYear` come in as arguments.

type EventDates = { start_date: string; end_date: string; timezone?: string | null };

const DAY_MS = 24 * 60 * 60 * 1000;

function utcDate(t: Date): string {
  return t.toISOString().slice(0, 10);
}

function addDays(date: string, days: number): string {
  return utcDate(new Date(Date.parse(`${date}T00:00:00Z`) + days * DAY_MS));
}

// The calendar date ("YYYY-MM-DD") at `now` in an IANA time zone.
export function localDate(now: Date, timeZone: string): string {
  const parts = new Intl.DateTimeFormat("en-US", {
    timeZone,
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
  }).formatToParts(now);
  const get = (type: string) => parts.find((p) => p.type === type)?.value ?? "";
  return `${get("year")}-${get("month")}-${get("day")}`;
}

// The event's own date at `now`; null when it has no usable time zone.
function eventToday(e: EventDates, now: Date): string | null {
  if (!e.timezone) return null;
  try {
    return localDate(now, e.timezone);
  } catch (err) {
    return null;
  }
}

export function isBeingPlayed(e: EventDates, now: Date): boolean {
  const today = eventToday(e, now);
  if (today !== null) {
    return e.start_date <= today && today <= e.end_date;
  }
  // Without a time zone: any zone from UTC-12 to UTC+14 could be in the dates.
  const latest = utcDate(new Date(now.getTime() + 14 * 60 * 60 * 1000));
  const earliest = utcDate(new Date(now.getTime() - 12 * 60 * 60 * 1000));
  return e.start_date <= latest && e.end_date >= earliest;
}

// Listed on the home page: a current-season event being played or starting
// within four days of the event's own date.
export function isListed(e: EventDates & { year: number }, now: Date, currYear: number): boolean {
  if (e.year !== currYear) return false;
  if (isBeingPlayed(e, now)) return true;
  const today = eventToday(e, now) ?? utcDate(now);
  return e.start_date > today && e.start_date <= addDays(today, 4);
}
