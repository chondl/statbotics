// The Events order (design section 3, R3.1): within each event group of the current
// season, events a followed team is registered at, then followed events, then the nearest
// events within NEAR_MILES of the reader's place, then the rest in the base order; a past
// season keeps the base order (groups.ts). Import-free,
// erasable TypeScript, tested by tests/eventsOrder.test.mjs. The two tests it shares with
// the home page (distance, registration) are homeLogic.ts's, one definition each.
import type { ReadNote } from "../../api/core/fetched";
import type { BeingPlayedRule, GroupName, GroupedEvent } from "./groups";
// @ts-ignore TS2691: the ".ts" extension lets node's test runner load this module unbundled.
import { GROUP_NAMES, groupEvents } from "./groups.ts";
// @ts-ignore TS2691: the ".ts" extension lets node's test runner load this module unbundled.
import { followedTeamAt, kmFromPlace } from "../../home/homeLogic.ts";
// @ts-ignore TS2691: the ".ts" extension lets node's test runner load this module unbundled.
import { isLiveYearAt } from "../../api/core/freshness.ts";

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
  followEvents: string[];
  // Each current-season team's events (`team_to_events`); null when the page did not read
  // it (no followed team) or could not (the design's degradation "team-events list
  // unreadable": the order goes without the followed-teams step).
  teamEvents: { [team: string]: string[] } | null;
  // The reader's place; null when not known when the page ordered (no "Near you").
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
    const d = kmFromPlace(inputs.place, e);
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
// the events left after the filters. A season other than the current one, or no inputs,
// gives the base order with no labels.
export function orderEvents<T extends OrderedEvent>(
  events: T[],
  inputs: OrderInputs | null,
  season: { year: number; currYear: number; now: Date; rule: BeingPlayedRule }
): OrderedGroups<T> {
  const base = groupEvents(events, season.now, season.rule);
  const labels: { [key: string]: CardLabel } = {};
  if (!inputs || season.year !== season.currYear) return { groups: base, labels };
  const teamsAt = inputs.teamEvents ? teamsByEvent(inputs.teamEvents) : {};
  const groups = {} as { [name in GroupName]: T[] };
  for (const name of GROUP_NAMES) {
    groups[name] = orderGroup(base[name], inputs, teamsAt, labels);
  }
  return { groups, labels };
}

// R3.3: the moment the page orders, once per load, and the inputs it fixes then. Null
// while the follows are not read yet, the current season's events file has not been read
// or failed, or (for a reader with a followed team) `team_to_events` has not answered. The
// place is the one known at that moment; one that arrives later is not used. A failed
// `team_to_events` read gives the order without the followed-teams step.
export function orderInputsWhenReady(s: {
  followReady: boolean;
  followTeams: number[];
  followEvents: string[];
  eventsAnswered: boolean;
  teamEvents: { status: "ok"; data: { teams: { [team: string]: string[] } } } | { status: string } | null;
  place: { lat: number; lon: number } | null;
}): OrderInputs | null {
  if (!s.followReady || !s.eventsAnswered) return null;
  const wantsTeamEvents = s.followTeams.length > 0;
  if (wantsTeamEvents && s.teamEvents === null) return null;
  const teamEvents =
    wantsTeamEvents && s.teamEvents !== null && s.teamEvents.status === "ok"
      ? (s.teamEvents as { data: { teams: { [team: string]: string[] } } }).data.teams
      : null;
  return {
    followTeams: s.followTeams,
    followEvents: s.followEvents,
    teamEvents,
    place: s.place,
  };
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
