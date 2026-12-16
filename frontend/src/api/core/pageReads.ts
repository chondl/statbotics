// The page a site address shows, and the reads that page makes first: one function per
// page kind, called by the page's own fetcher and by intent reads (core/intent.ts), so the
// two can never disagree. Erasable TypeScript; it imports only other import-free modules,
// by their .ts path.
import type { EventData, TeamData, TeamYearData } from "../../types/data";
import type { Fetched } from "./fetched";
// @ts-ignore TS2691: the ".ts" extension lets node's test runner load this module unbundled.
import { eventKeyOfMatch, paths, teamYearIsBuilt } from "./paths.ts";
import type { Freshness } from "./store";
// @ts-ignore TS2691: the ".ts" extension lets node's test runner load this module unbundled.
import { SEASON_FILE, SETTLED, eventFreshness } from "./store.ts";
// @ts-ignore TS2691: the ".ts" extension lets node's test runner load this module unbundled.
import { readCurrentTeamYear, readPastTeamYear } from "./teamYear.ts";

export type Destination =
  | { kind: "team"; team: number; year: number }
  | { kind: "event"; key: string }
  | { kind: "match"; key: string; event: string };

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
  return paths.event(d.kind === "match" ? d.event : d.key);
}

// An event page's and a match page's data file: fresh inside the event's own window.
export function readEventFile(key: string, read: Read): Promise<Fetched<EventData>> {
  return read<EventData>(paths.event(key), eventFreshness as Freshness<EventData>);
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
  if (d.kind !== "team") return readEventFile(d.kind === "match" ? d.event : d.key, deps.read);
  const first = await readTeamPage(d.team, d.year, deps);
  if (first.status !== "not_found") return first;
  const team = await (
    deps.readTeam ?? ((n: number, f: Freshness<TeamData>) => deps.read<TeamData>(paths.team(n), f))
  )(d.team, SETTLED);
  const next = lastSeasonOf(team, d.year);
  return next ? readTeamPage(d.team, next, deps) : first;
}
