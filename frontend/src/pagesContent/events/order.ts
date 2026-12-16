// The Events order (design section 3, R3.1): within each event group of every season,
// events a followed team is registered at, then followed events, then the nearest events
// within NEAR_MILES of the reader's place, then the rest in the base order (groups.ts).
// Another season orders by its own files (`team_to_events/{year}`, `event_places/{year}`
// from 2012, api/core/teamEvents.ts), with no followed events step. Import-free,
// erasable TypeScript, tested by tests/eventsOrder.test.mjs. The two tests it shares with
// the home page (distance, registration) are homeLogic.ts's, one definition each.
import type { Fetched, ReadNote } from "../../api/core/fetched";
import type { BeingPlayedRule, GroupName, GroupedEvent } from "./groups";
// @ts-ignore TS2691: the ".ts" extension lets node's test runner load this module unbundled.
import { GROUP_NAMES, groupEvents } from "./groups.ts";
// @ts-ignore TS2691: the ".ts" extension lets node's test runner load this module unbundled.
import { followedTeamAt, kmFromPlace } from "../../home/homeLogic.ts";
// @ts-ignore TS2691: the ".ts" extension lets node's test runner load this module unbundled.
import { isLiveYearAt } from "../../api/core/freshness.ts";
// @ts-ignore TS2691: the ".ts" extension lets node's test runner load this module unbundled.
import { hasEventPlaces } from "../../api/core/teamEvents.ts";
// @ts-ignore TS2691: the ".ts" extension lets node's test runner load this module unbundled.
import { eventsOrderFiles } from "../../api/core/pageReads.ts";

// "Near you": in each group, at most NEAR_COUNT events within NEAR_MILES of the reader's
// place, nearest first. An event farther away is never moved up or labelled.
export const NEAR_COUNT = 8;
export const NEAR_MILES = 500;
const KM_PER_MILE = 1.609344;
export const NEAR_KM = NEAR_MILES * KM_PER_MILE;

// Whether an event this far away (km) is within reach of "Near you"; exactly NEAR_MILES is.
export function withinNear(km: number): boolean {
  return km <= NEAR_KM;
}

export type CardLabel = "Following" | "Near you";

export type OrderInputs = {
  followTeams: number[];
  // Followed events: the current season's only, none on another season.
  followEvents: string[];
  // Each team's events of the season (`team_to_events`, or `team_to_events/{year}`); null
  // when the page did not read it (no followed team) or could not (the design's
  // degradation "team-events list unreadable": the order goes without the followed-teams
  // step).
  teamEvents: { [team: string]: string[] } | null;
  // Another season's event coordinates (`event_places/{year}`); null on the current
  // season, whose events carry `lat` and `lng`.
  places: { [key: string]: [number, number] } | null;
  // The reader's place; null when not known when the page ordered, or on a season with no
  // coordinates (no "Near you").
  place: { lat: number; lon: number } | null;
};

export type OrderedEvent = GroupedEvent & { lat?: number | null; lng?: number | null };

export type OrderedGroups<T> = {
  groups: { [name in GroupName]: T[] };
  labels: { [key: string]: CardLabel };
};

// The teams registered at each event, from each team's events.
function teamsByEvent(teamEvents: { [team: string]: string[] }): { [key: string]: number[] } {
  const out: { [key: string]: number[] } = {};
  for (const team of Object.keys(teamEvents)) {
    for (const key of teamEvents[team]) {
      if (!out[key]) out[key] = [];
      out[key].push(Number(team));
    }
  }
  return out;
}

// An event's coordinates: on the event (the current season) or in another season's places
// file, where an event without known coordinates has no entry (never one of the nearest).
function coordinatesOf(
  e: OrderedEvent,
  places: { [key: string]: [number, number] } | null | undefined
): { lat?: number | null; lng?: number | null } {
  if (!places) return e;
  const p = Object.prototype.hasOwnProperty.call(places, e.key) ? places[e.key] : null;
  return p === null ? { lat: null, lng: null } : { lat: p[0], lng: p[1] };
}

function orderGroup<T extends OrderedEvent>(
  base: T[],
  inputs: OrderInputs,
  teamsAt: { [key: string]: number[] },
  labels: { [key: string]: CardLabel }
): T[] {
  const placed = new Set<string>();
  const take = (list: T[], label: CardLabel) => {
    list.forEach((e) => {
      placed.add(e.key);
      labels[e.key] = label;
    });
    return list;
  };
  const step1 = take(
    base.filter((e) => followedTeamAt(teamsAt[e.key] ?? [], inputs.followTeams)),
    "Following"
  );
  const step2 = take(
    base.filter((e) => !placed.has(e.key) && inputs.followEvents.includes(e.key)),
    "Following"
  );
  const rest = base.filter((e) => !placed.has(e.key));
  if (!inputs.place) return [...step1, ...step2, ...rest];

  // The events within NEAR_MILES, nearest first (equal distances keep the base order: the
  // sort is stable), at most NEAR_COUNT; every other event stays in the base order.
  const km = new Map<string, number>();
  rest.forEach((e) => {
    const d = kmFromPlace(inputs.place, coordinatesOf(e, inputs.places));
    if (d !== null && withinNear(d)) km.set(e.key, d);
  });
  const nearest = take(
    rest
      .filter((e) => km.has(e.key))
      .sort((a, b) => (km.get(a.key) as number) - (km.get(b.key) as number))
      .slice(0, NEAR_COUNT),
    "Near you"
  );
  return [...step1, ...step2, ...nearest, ...rest.filter((e) => !placed.has(e.key))];
}

// The three event groups in the Events order, with each moved card's label. `events` are
// the events left after the filters. No inputs (the order is not worked out yet) gives the
// base order with no labels.
export function orderEvents<T extends OrderedEvent>(
  events: T[],
  inputs: OrderInputs | null,
  season: { now: Date; rule: BeingPlayedRule }
): OrderedGroups<T> {
  const base = groupEvents(events, season.now, season.rule);
  const labels: { [key: string]: CardLabel } = {};
  if (!inputs) return { groups: base, labels };
  const teamsAt = inputs.teamEvents ? teamsByEvent(inputs.teamEvents) : {};
  const groups = {} as { [name in GroupName]: T[] };
  for (const name of GROUP_NAMES) {
    groups[name] = orderGroup(base[name], inputs, teamsAt, labels);
  }
  return { groups, labels };
}

// R3.3, for every season: the moment the page orders, once per load of a season, and the
// inputs it fixes then.
//   - "wait": the follows are not read yet, the season's events file has not been read or
//     failed, a follower's list of each team's events has not answered, or the places file
//     asked for has not answered.
//   - "read-places": another season from 2012 whose places file was not asked for with the
//     events file (the place was not known then) and the place is known now: the page asks
//     for it and orders when it answers.
//   - "missing": the places file could not be read: the page's status line (no degradation
//     is decided for it).
//   - "order": the inputs. The place is the one known at that moment; one that arrives
//     later is not used. A failed list of each team's events gives the order without the
//     followed-teams step (the design's degradation "team-events list unreadable").
// The place itself is never waited for: when it is not known at that moment, another season
// asks no places file and has no "Near you".
type TeamEventsResult = Fetched<{ teams: { [team: string]: string[] } }>;
type PlacesResult = Fetched<{ places: { [key: string]: [number, number] } }>;
export type OrderStep =
  | { kind: "wait" }
  | { kind: "read-places" }
  | { kind: "missing"; result: Fetched<unknown> }
  | { kind: "order"; inputs: OrderInputs };

// The follows a season's order uses, fixed when its reads start.
export type OrderStart = { followTeams: number[]; followEvents: string[] };

// When the page starts a season's order reads (the follows are read, the season is known):
// the files to read for this reader (`eventsOrderFiles`) and the follows the order then
// uses. A follow made in another tab afterwards changes neither: it takes effect at the
// next load, and the step never waits for a read nobody started.
export function orderReadsStart(
  year: number,
  currYear: number,
  follow: { teams: number[]; events: string[] },
  place: { lat: number; lon: number } | null
): { files: ReturnType<typeof eventsOrderFiles>; started: OrderStart } {
  return {
    files: eventsOrderFiles(year, currYear, { followsTeam: follow.teams.length > 0, placeKnown: place !== null }),
    started: { followTeams: follow.teams, followEvents: follow.events },
  };
}

export function orderStep(s: {
  year: number;
  currYear: number;
  // The follows fixed when the reads started; null: not started yet.
  started: OrderStart | null;
  eventsAnswered: boolean;
  teamEvents: TeamEventsResult | null;
  placesAsked: boolean;
  places: PlacesResult | null;
  place: { lat: number; lon: number } | null;
}): OrderStep {
  if (s.started === null || !s.eventsAnswered) return { kind: "wait" };
  const { followTeams, followEvents } = s.started;
  const wantsTeamEvents = followTeams.length > 0;
  if (wantsTeamEvents && s.teamEvents === null) return { kind: "wait" };
  const teamEvents = wantsTeamEvents && s.teamEvents !== null && s.teamEvents.status === "ok" ? s.teamEvents.data.teams : null;
  const current = s.year === s.currYear;
  const common = {
    followTeams,
    followEvents: current ? followEvents : [],
    teamEvents,
  };
  if (current) return { kind: "order", inputs: { ...common, places: null, place: s.place } };
  if (!hasEventPlaces(s.year, s.currYear) || (!s.placesAsked && s.place === null)) {
    return { kind: "order", inputs: { ...common, places: null, place: null } };
  }
  if (s.places === null) return s.placesAsked ? { kind: "wait" } : { kind: "read-places" };
  if (s.places.status !== "ok") return { kind: "missing", result: s.places };
  return { kind: "order", inputs: { ...common, places: s.places.data.places, place: s.place } };
}

// Leftover 5.2 on the page: whether one of the index's `trailing_windows` (each a
// trailing-season event's [from, until) in ms) holds now. Only then does the page read
// the trailing season's events.
export function trailingWindowOpen(windows: { [key: string]: [number, number] }, now: number): boolean {
  return Object.keys(windows).some((k) => windows[k][0] <= now && now < windows[k][1]);
}

// Whether the current season's Events page reads the index for the previous season: only
// while the previous season can still be open (it is a live year: from the rollover until
// its close instant, freshness.ts). The rest of the year the page requests nothing more.
export function trailingWantsIndex(now: number, currYear: number): boolean {
  return isLiveYearAt(currYear - 1, currYear, now);
}

// What the page does about the previous season once the index has answered:
//   - "missing": the index could not be read (its read's result), or it carries no
//     `trailing_windows`. The writer always writes the field (empty once no
//     previous-season event is open), so its absence is missing data: the status line,
//     reported for `manifest` (an answer of 200 without the field, as the store reports a
//     file without its windows), with what the index's read asked for (its address, its
//     cycle and how it was read), so the report tells an old index from a writer that
//     left the field out.
//   - "read": one of its windows holds now: read the previous season's event list.
//   - "none": none holds now.
type MissingResult = { status: "missing"; path: string; httpStatus: number | null; read: ReadNote };
export type TrailingStep = { kind: "none" } | { kind: "read" } | { kind: "missing"; result: MissingResult };

export function trailingStep(
  index:
    | { status: "ok"; data: { trailing_windows?: { [key: string]: [number, number] } | null }; read: ReadNote }
    | MissingResult,
  now: number
): TrailingStep {
  if (index.status === "missing") return { kind: "missing", result: index };
  const windows = index.data.trailing_windows;
  if (windows === undefined || windows === null) {
    return { kind: "missing", result: { status: "missing", path: "manifest", httpStatus: 200, read: index.read } };
  }
  return trailingWindowOpen(windows, now) ? { kind: "read" } : { kind: "none" };
}

// The trailing season's events being played: they join the current season's Ongoing
// group, ordered with its events.
export function trailingOngoing<T extends GroupedEvent>(
  events: T[],
  now: Date,
  rule: BeingPlayedRule
): T[] {
  return events.filter((e) => rule.isBeingPlayed(e, now));
}
