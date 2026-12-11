// Quick links beside an event's title and a team's name (spec item 9, contract 5.4).
// Erasable TypeScript: type imports, and the being-played rule (contract 5.3) by its ".ts" path.

import type { APIEvent } from "../types/api";
// @ts-ignore TS2691: the ".ts" extension lets node's test runner load this module unbundled.
import { isBeingPlayed, localDate } from "../dates/beingPlayed.ts";

export type QuickLink = { kind: "tba" | "first" | "webcast"; href: string; live?: boolean };

type LinkEvent = Pick<APIEvent, "key" | "year" | "start_date" | "end_date"> &
  Partial<Pick<APIEvent, "timezone" | "first_event_code" | "webcasts">>;

const TBA = "https://www.thebluealliance.com";
const FIRST = "https://frc-events.firstinspires.org";

// The event's own date at `now`; UTC without a usable time zone.
function eventToday(e: LinkEvent, now: Date): string {
  if (e.timezone) {
    try {
      return localDate(now, e.timezone);
    } catch (err) {
      // fall through to UTC
    }
  }
  return now.toISOString().slice(0, 10);
}

// A YouTube video id: 11 letters, digits, "-" or "_". Anything else from the data is
// not a recording and is never put into an address.
const YOUTUBE_ID = /^[A-Za-z0-9_-]{11}$/;

// The YouTube webcast of the event's last dated day; the first listed on that day.
function lastDayRecording(e: LinkEvent): string | null {
  let best: { channel: string; date: string | null } | null = null;
  for (const w of e.webcasts ?? []) {
    if (typeof w?.channel !== "string" || !YOUTUBE_ID.test(w.channel)) continue;
    if (best === null || (w.date ?? "") > (best.date ?? "")) best = w;
  }
  return best ? `https://www.youtube.com/watch?v=${encodeURIComponent(best.channel)}` : null;
}

export function eventLinks(e: LinkEvent, now: Date): QuickLink[] {
  const links: QuickLink[] = [{ kind: "tba", href: `${TBA}/event/${e.key}` }];
  if (e.first_event_code) {
    links.push({ kind: "first", href: `${FIRST}/${e.year}/${e.first_event_code}` });
  }
  if (isBeingPlayed(e, now)) {
    links.push({ kind: "webcast", href: `${TBA}/gameday/${e.key}`, live: true });
  } else if (e.end_date < eventToday(e, now)) {
    const recording = lastDayRecording(e);
    if (recording) links.push({ kind: "webcast", href: recording });
  }
  return links;
}

const TEAM_NUMBER_SPAN = 65536;
const FIRST_TEAM_PAGES_FROM = 2015;

const FIRST_SEASON = 2002;

// TBA for every team (a second robot links to its team): its season page, or its page with
// no year when `year` is not a season (the team page's Summary view passes -1). FIRST from
// 2015, never for a second robot, which is not a team at FIRST.
export function teamLinks(team: number, year: number): QuickLink[] {
  const base = team % TEAM_NUMBER_SPAN;
  const season = Number.isInteger(year) && year >= FIRST_SEASON;
  const links: QuickLink[] = [
    { kind: "tba", href: season ? `${TBA}/team/${base}/${year}` : `${TBA}/team/${base}` },
  ];
  if (team < TEAM_NUMBER_SPAN && year >= FIRST_TEAM_PAGES_FROM) {
    links.push({ kind: "first", href: `${FIRST}/${year}/team/${team}` });
  }
  return links;
}
