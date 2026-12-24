// The page a site address shows, and the reads that page makes first: one function per
// page kind, called by the page's own fetcher, by intent reads (core/intent.ts) and, for
// the header's pages, by the idle set (core/idleSet.ts), so they can never disagree.
// Erasable TypeScript; it imports only other import-free modules, by their .ts path.
import type { EventData, TeamData, TeamYearData } from "../../types/data";
import type { Fetched } from "./fetched";
// @ts-ignore TS2691: the ".ts" extension lets node's test runner load this module unbundled.
import { eventKeyOfMatch, paths, teamYearIsBuilt } from "./paths.ts";
// @ts-ignore TS2691: the ".ts" extension lets node's test runner load this module unbundled.
import { recordsFreshness, recordsSource } from "./records.ts";
import type { Freshness } from "./store";
// @ts-ignore TS2691: the ".ts" extension lets node's test runner load this module unbundled.
import { LIVE_LIST, OWN_WINDOWS, SEASON_FILE, SETTLED, eventFreshness, homeListingFreshness, seasonEventsFreshness, seasonFiguresFreshness } from "./store.ts";
import type { SeasonFiguresFile } from "../../types/seasonFigures";
// @ts-ignore TS2691: the ".ts" extension lets node's test runner load this module unbundled.
import { carriesSeasonFigures, joinSeasonFigures, seasonFiguresPathOf } from "./seasonFigures.ts";
// @ts-ignore TS2691: the ".ts" extension lets node's test runner load this module unbundled.
import { eventPlacesPath, hasEventPlaces, teamEventsFreshness, teamEventsPath } from "./teamEvents.ts";
// @ts-ignore TS2691: the ".ts" extension lets node's test runner load this module unbundled.
import { readCurrentTeamYear, readPastTeamYear } from "./teamYear.ts";

// The pages the header links to. Their address names no season: the Teams and Events
// pages open on the current season, the Records page on the current season's All records
// view, whose one source is a record file (never the mirror's server).
export type HeaderDestination =
  | { kind: "home" }
  | { kind: "teams"; year: number }
  | { kind: "events"; year: number }
  | { kind: "matches" }
  | { kind: "records"; source: { kind: "file"; path: string } };

export type Destination =
  | { kind: "team"; team: number; year: number }
  | { kind: "event"; key: string }
  | { kind: "match"; key: string; event: string }
  | HeaderDestination;

// One file a page reads, with the freshness it reads it under.
export type FileRead = { path: string; freshness: Freshness<any> };

// The header pages' files, each by the one function its page's fetcher reads it with.
export const homePaths = { listing: "home/listing", live: "home/live" };

// A home file: it holds its windows in `unsettled`.
export function homeFile(path: string): FileRead {
  return { path, freshness: path === homePaths.listing ? homeListingFreshness : OWN_WINDOWS };
}

// A season's team list (limit 100: its top-100 file, which every season has), judged by
// its own windows (SEASON_FILE).
export function seasonTeamsFile(year: number, limit: 100 | undefined, currYear: number): FileRead {
  return { path: paths.yearTeamYears(year, limit, currYear), freshness: SEASON_FILE };
}

// A season's event list: fresh while one of its events is unsettled.
export function seasonEventsFile(year: number): FileRead {
  return { path: paths.yearEvents(year), freshness: seasonEventsFreshness };
}

// Each team's events of a season (the Events order of a reader who follows a team): the
// current season's `team_to_events` by its own windows; another season's
// `team_to_events/{year}` as a season file (its windows while live, settled once past).
export function teamEventsFile(year: number, currYear: number): FileRead {
  return {
    path: teamEventsPath(year, currYear),
    freshness: year === currYear ? teamEventsFreshness : SEASON_FILE,
  };
}

// Another season's event coordinates (its "Near you" step), a season file.
export function eventPlacesFile(year: number): FileRead {
  return { path: eventPlacesPath(year), freshness: SEASON_FILE };
}

// The files the Events page reads for its order beside the season's events file, for this
// reader: each team's events for a reader who follows a team; another season's places file
// (from its first season) for a reader whose place is known. The current season's events
// carry their coordinates.
export function eventsOrderFiles(
  year: number,
  currYear: number,
  reader: { followsTeam: boolean; placeKnown: boolean }
): { teamEvents: FileRead | null; places: FileRead | null } {
  return {
    teamEvents: reader.followsTeam ? teamEventsFile(year, currYear) : null,
    places: reader.placeKnown && hasEventPlaces(year, currYear) ? eventPlacesFile(year) : null,
  };
}

// The order Upcoming Matches opens in.
export const UPCOMING_FIRST_SORT = "predicted_time";

// Unfiltered Upcoming Matches in one order: a live list, fresh.
export function upcomingFile(sort: string): FileRead {
  return { path: paths.upcoming(sort), freshness: LIVE_LIST };
}

// The Records page's All records view of the current season: its record holders file.
export function recordsFirstSource(currYear: number): { kind: "file"; path: string } {
  const none = { week: null, country: null, state: null, district: null, playoff: null };
  return recordsSource(null, { year: currYear, ...none }, currYear) as { kind: "file"; path: string };
}

export function readFile<T>(f: FileRead, read: Read): Promise<Fetched<T>> {
  return read<T>(f.path, f.freshness as Freshness<T>);
}

// The files a header page reads first. `followsTeam`: the reader follows a team;
// `placeKnown`: the reader's place is known (only another season's Events page reads a
// file for it; a header link opens the current season).
export function pageFiles(
  d: HeaderDestination,
  ctx: { currYear: number; followsTeam: boolean; placeKnown?: boolean }
): FileRead[] {
  if (d.kind === "home") return [homeFile(homePaths.listing), homeFile(homePaths.live)];
  if (d.kind === "teams") return [seasonTeamsFile(d.year, 100, ctx.currYear)];
  if (d.kind === "events") {
    const order = eventsOrderFiles(d.year, ctx.currYear, {
      followsTeam: ctx.followsTeam,
      placeKnown: ctx.placeKnown === true,
    });
    return [seasonEventsFile(d.year), ...[order.teamEvents, order.places].filter((f): f is FileRead => f !== null)];
  }
  if (d.kind === "matches") return [upcomingFile(UPCOMING_FIRST_SORT)];
  return [{ path: d.source.path, freshness: recordsFreshness(d.source.path, ctx.currYear) }];
}

const HEADER_PAGES: { [pathname: string]: (currYear: number) => HeaderDestination } = {
  "": () => ({ kind: "home" }),
  "/teams": (currYear) => ({ kind: "teams", year: currYear }),
  "/events": (currYear) => ({ kind: "events", year: currYear }),
  "/matches": () => ({ kind: "matches" }),
  "/records": (currYear) => ({ kind: "records", source: recordsFirstSource(currYear) }),
};

function isHeader(d: Destination): d is HeaderDestination {
  return d.kind !== "team" && d.kind !== "event" && d.kind !== "match";
}

type Read = <T>(path: string, freshness: Freshness<T>) => Promise<Fetched<T>>;
type Peek = <T>(path: string) => Promise<{ data: T; fetchedAt: number } | null>;

export type PageReadDeps = {
  currYear: number;
  read: Read;
  peek: Peek;
  rehint?: (path: string, freshness: Freshness<TeamData>) => void;
  // team/{n} under the given freshness. The page's fetcher adds its not_found rule (which
  // reads teams/all when the file cannot be read); by default the plain read.
  readTeam?: (team: number, freshness: Freshness<TeamData>) => Promise<Fetched<TeamData>>;
  // team/{n} as the data address gives it now, asked only when a past season's team-year
  // file cannot be read. By default unasked: the result stays missing.
  teamNow?: (team: number) => Promise<Fetched<TeamData>>;
  // The reader follows a team (the Events page then reads team_to_events too).
  followsTeam?: boolean;
  // The reader's place is known (another season's Events page then reads its places file).
  placeKnown?: boolean;
};

// The season a team page shows for its address's season part (absent on /team/{n}): -1 or
// none is the current season; any other is held to 2002 through the current season.
export function teamPageYear(param: string | string[] | undefined, currYear: number): number {
  return param && !Array.isArray(param) && param !== "-1"
    ? Math.min(Math.max(Number(param), 2002), currYear)
    : currYear;
}

// Whether a team page reads anything for this team and season.
export function teamPageReadable(team: number, year: number, currYear: number): boolean {
  return !isNaN(team) && year >= 2002 && year <= currYear;
}

// An address segment that can name a season or a key: letters, digits, "_" and "-" only.
// Any other segment (an encoded character included) names no data page.
function decode(segment: string): string | null {
  return /^[A-Za-z0-9_-]+$/.test(segment) ? segment : null;
}

// The data page an in-site address shows, or null for any other page. Team pages of a
// number that is not plain digits (a second robot) are left out.
export function destinationOf(pathname: string, currYear: number): Destination | null {
  const p = pathname.replace(/\/+$/, "");
  const header = Object.prototype.hasOwnProperty.call(HEADER_PAGES, p) ? HEADER_PAGES[p] : null;
  if (header) return header(currYear);
  const team = /^\/team\/(\d+)(?:\/([^/]+))?$/.exec(p);
  if (team) {
    const n = Number(team[1]);
    const year = teamPageYear(team[2] === undefined ? undefined : decode(team[2]) ?? "", currYear);
    return teamPageReadable(n, year, currYear) ? { kind: "team", team: n, year } : null;
  }
  const page = /^\/(event|match)\/([^/]+)$/.exec(p);
  const key = page ? decode(page[2]) : null;
  if (!page || !key) return null;
  return page[1] === "event"
    ? { kind: "event", key }
    : { kind: "match", key, event: eventKeyOfMatch(key) };
}

// Destinations that make the same first reads have the same key: a match page and its
// event page read the one event file.
export function destinationKey(d: Destination): string {
  if (d.kind === "team") return `team/${d.team}/${d.year}`;
  if (d.kind === "home" || d.kind === "matches") return d.kind;
  if (d.kind === "teams" || d.kind === "events") return `${d.kind}/${d.year}`;
  if (d.kind === "records") return `records:${d.source.path}`;
  return paths.event(d.kind === "match" ? d.event : d.key);
}

// An event page's and a match page's data: the event file, fresh inside the event's own
// window, joined with its season's season figures file, read with it in the same stage
// (store.ts, "Companions") and judged by the event's window. The page draws once, when
// both are in hand; either missing is the status line naming it. An event file that
// carries the season figures itself (`carriesSeasonFigures`: written with the old fields
// embedded) is drawn from its own fields as soon as it is in hand: the store reads no
// season figures file for such a copy drawn with no request, and the one a network read
// asked for in its stage is not waited for.
export async function readEventFile(key: string, read: Read): Promise<Fetched<EventData>> {
  const path = paths.event(key);
  const event = read<EventData>(path, eventFreshness as Freshness<EventData>);
  const figures = read<SeasonFiguresFile>(seasonFiguresPathOf(path), seasonFiguresFreshness(path) as Freshness<SeasonFiguresFile>);
  const e = await event;
  if (e.status === "ok" && carriesSeasonFigures(e.data)) return e;
  return joinSeasonFigures(e, await figures);
}

// A team page's season: the current season is built from its season part, event files and
// team/{n} (readCurrentTeamYear); any other season reads team/{n}/{year}, judged by its own
// windows while its season is live (SEASON_FILE), and team/{n} only when that file cannot
// be read (readPastTeamYear).
export function readTeamPage(
  team: number,
  year: number,
  deps: PageReadDeps
): Promise<Fetched<TeamYearData>> {
  const readTeam =
    deps.readTeam ?? ((n: number, f: Freshness<TeamData>) => deps.read<TeamData>(paths.team(n), f));
  if (teamYearIsBuilt(year, deps.currYear)) {
    return readCurrentTeamYear(team, year, {
      read: deps.read,
      peek: deps.peek,
      readTeam: (freshness: Freshness<TeamData>) => readTeam(team, freshness),
      rehint: deps.rehint,
    });
  }
  const teamNow =
    deps.teamNow ??
    ((n: number) => Promise.resolve<Fetched<TeamData>>({ status: "missing", path: paths.team(n) }));
  return readPastTeamYear(year, deps.read<TeamYearData>(paths.teamYear(team, year), SEASON_FILE), () =>
    teamNow(team)
  );
}

// The season a team page moves to when the team has no entry for the season asked
// (pagesContent/team/main.tsx): the team's last season, when that is another one.
export function lastSeasonOf(team: Fetched<TeamData>, year: number): number | null {
  if (team.status !== "ok") return null;
  const years = team.data.team_years;
  const last = years.length ? Math.max(...years.map((ty) => ty.year)) : null;
  return last && last !== year ? last : null;
}

// The reads a destination's page makes first, with nothing it does after a failed read.
// A team page whose team has no entry for the season moves to its last season, by team/{n}
// read settled (getTeam) and lastSeasonOf; the intent read follows it there.
export async function readPageFirst(d: Destination, deps: PageReadDeps): Promise<unknown> {
  if (isHeader(d)) {
    const files = pageFiles(d, {
      currYear: deps.currYear,
      followsTeam: !!deps.followsTeam,
      placeKnown: !!deps.placeKnown,
    });
    return Promise.all(files.map((f) => readFile(f, deps.read)));
  }
  if (d.kind !== "team") return readEventFile(d.kind === "match" ? d.event : d.key, deps.read);
  const first = await readTeamPage(d.team, d.year, deps);
  if (first.status !== "not_found") return first;
  const team = await (
    deps.readTeam ?? ((n: number, f: Freshness<TeamData>) => deps.read<TeamData>(paths.team(n), f))
  )(d.team, SETTLED);
  const next = lastSeasonOf(team, d.year);
  return next ? readTeamPage(d.team, next, deps) : first;
}
