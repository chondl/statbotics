// The Events order's files (design section 3, R3.6): each team's events of a season, read
// for a reader who follows a team, and another season's event coordinates, read for a
// reader whose place is known. Import-free, erasable TypeScript.
//
// | Season | Each team's events | Coordinates |
// |---|---|---|
// | current | `team_to_events`, through the index | `lat`/`lng` on `events/{year}` |
// | another, from EVENT_PLACES_FIRST_SEASON | `team_to_events/{year}`, fixed | `event_places/{year}`, fixed |
// | another, before it | `team_to_events/{year}`, fixed | none |
import type { Freshness } from "./store";
import type { UnsettledWindow } from "./freshness";
// @ts-ignore TS2691: the ".ts" extension lets node's test runner load this module unbundled.
import { OWN_WINDOWS } from "./store.ts";

export const TEAM_EVENTS_PATH = "team_to_events";

// The first season with a places file: the declared list's `first_season` for
// `event_places/{year}` (tests/fetchers.test.mjs ties the two).
export const EVENT_PLACES_FIRST_SEASON = 2012;

export type TeamEventsFile = {
  teams: { [team: string]: string[] };
  unsettled?: UnsettledWindow[];
};

// An event's [lat, lng]; an event without known coordinates is not in the map.
export type EventPlacesFile = {
  places: { [key: string]: [number, number] };
  unsettled?: UnsettledWindow[];
};

// The season's list of each team's events.
export function teamEventsPath(year: number, currYear: number): string {
  return year === currYear ? TEAM_EVENTS_PATH : `${TEAM_EVENTS_PATH}/${year}`;
}

// Whether a season has a places file: every season but the current one (whose events file
// carries the coordinates), from EVENT_PLACES_FIRST_SEASON.
export function hasEventPlaces(year: number, currYear: number): boolean {
  return year !== currYear && year >= EVENT_PLACES_FIRST_SEASON;
}

export function eventPlacesPath(year: number): string {
  return `event_places/${year}`;
}

// The current season's file carries the season windows of the events `events/{year}` holds
// in `unsettled`, so it is fresh and settled exactly when the season's events file is
// (`seasonEventsFreshness`): a team registered during the season is found. A copy without
// them is missing data, as for every season-wide file. Another season's two files are
// season files (`SEASON_FILE`, pageReads.ts).
export const teamEventsFreshness: Freshness<TeamEventsFile> = OWN_WINDOWS;
