// The logical path of every prepared file a fetcher reads, and the pure choices
// the fetchers make over what they read. tests/fetchers.test.mjs checks every path
// here against backend/tests/data/prepared_files.json.
// Erasable TypeScript; it imports only other import-free modules, by their .ts path.
import type { Fetched } from "./fetched";
// @ts-ignore TS2691: the ".ts" extension lets node's test runner load this module unbundled.
import { isLiveYearAt } from "./freshness.ts";
// @ts-ignore TS2691: the ".ts" extension lets node's test runner load this module unbundled.
import { isFixedPath } from "./resolve.ts";

export const UPCOMING_SORTS = ["predicted_time", "max_epa", "sum_epa", "diff_epa"] as const;

export const paths = {
  teamsAll: () => "teams/all",
  eventsAll: () => "events/all",
  upcoming: (sort: string) => `upcoming_matches.limit=20.metric=${sort}`,
  yearEvents: (year: number) => `events/${year}`,
  // Every season has a top-100 file; currYear is kept for the callers' shape.
  yearTeamYears: (year: number, limit: number | undefined, currYear: number) => {
    void currYear;
    return limit === 100 ? `team_years/${year}.limit=100.metric=epa` : `team_years/${year}`;
  },
  event: (key: string) => `event/${key}`,
  team: (team: number) => `team/${team}`,
  teamYear: (team: number, year: number) => `team/${team}/${year}`,
  // One of the current season's 11 season parts, by thousand team numbers.
  seasonPart: (year: number, start: number) => `team_years/${year}.part=${start}`,
  // The sheet index of one season's icon sheet for one team part.
  iconSheetIndex: (year: number, start: number) => `icon_sheets/${year}/${start}`,
};

// Where a page reads a file from the network (contract 4.2): "fixed" at its live copy or
// own address, "probe" the live copy and the index together, "index" through the index.
export type Address = "fixed" | "index" | "probe";

// heldFresh: true when the page holds a fresh copy, false a settled one, null none.
export function addressFor(
  path: string,
  currYear: number,
  now: number,
  heldFresh: boolean | null
): Address {
  if (isFixedPath(path)) return "fixed";
  if (path === `team_years/${currYear}.limit=100.metric=epa`) return "fixed";
  if (path.startsWith(`team_years/${currYear}.part=`)) return "fixed";
  // An event file, and its season's season figures file, which is read where the event is
  // (heldFresh then says what the page holds of that event).
  const event = /^(?:event|season_figures)\/(\d{4})/.exec(path);
  if (event && isLiveYearAt(Number(event[1]), currYear, now)) {
    if (heldFresh === true) return "fixed";
    if (heldFresh === null) return "probe";
  }
  return "index";
}

// The most requests one read of path can send, by its address when the page holds nothing:
// a live copy or fixed address 1; a probe 3 (the live copy, the index, the file); through
// the index 2 (the index and the file), and 3 for team files (also their team part file).
// A season figures file is read only beside its event file, whose read asks for the index:
// one request fewer.
export function maxRequests(path: string, currYear: number, now: number): number {
  const address = addressFor(path, currYear, now, null);
  if (address === "fixed") return 1;
  const besideEvent = path.startsWith("season_figures/") ? 1 : 0;
  if (address === "probe") return 3 - besideEvent;
  return (path.startsWith("team/") ? 3 : 2) - besideEvent;
}

// The event a match key belongs to ("2026casj_qm3" -> "2026casj").
export function eventKeyOfMatch(key: string): string {
  return key.split("_")[0];
}

type EventFileLike<M, TM> = {
  year: unknown;
  event: unknown;
  team_events: unknown;
  matches: M[];
  team_matches: TM[];
};

// A match from its event's file; "not_found" when the event file lacks it.
export function matchFromEvent<M extends { key: string }, TM extends { match: string }>(
  eventData: EventFileLike<M, TM>,
  key: string
):
  | {
      status: "ok";
      data: { year: unknown; event: unknown; team_events: unknown; match: M; team_matches: TM[] };
    }
  | { status: "not_found" } {
  const match = eventData.matches.find((m) => m.key === key);
  if (!match) return { status: "not_found" };
  return {
    status: "ok",
    data: {
      year: eventData.year,
      event: eventData.event,
      team_events: eventData.team_events,
      match,
      team_matches: eventData.team_matches.filter((tm) => tm.match === key),
    },
  };
}

// An address for an event or a team that does not exist: its file cannot be read (the
// index holds no entry for it), which alone looks like a file that should exist and failed.
// The site's list of every event (`events/all`) or team (`teams/all`), which the header
// already reads, tells them apart: read, and without the key, the result is not_found
// ("Event not found"); otherwise it stays missing (the status line).
export function unlistedIsNotFound<R extends { status: string }, E>(
  result: R,
  list: { status: "ok"; data: E[] } | { status: "missing" | "not_found" },
  isIt: (entry: E) => boolean
): R | { status: "not_found" } {
  if (result.status !== "missing" || list.status !== "ok") return result;
  return list.data.some(isIt) ? result : { status: "not_found" };
}

// The entry of `teams/all` for a team (its `team` is a number or a string).
export function isListedTeam(team: number): (entry: { team: unknown }) => boolean {
  return (entry) => String(entry?.team) === String(team);
}

// Whether team/{team}'s team_years has an entry for the year. Every team file carries
// team_years (the writer's, backend/src/site/team.py).
export function hasTeamYear(teamData: { team_years: { year: number }[] }, year: number): boolean {
  return teamData.team_years.some((ty) => ty.year === year);
}

// A line chart's team matches: those of a read team-year or event file, of one team when
// given. A file that could not be read stays missing (F6.1), never an empty list.
export function teamMatchesOf<M extends { team: number }>(
  result: Fetched<{ team_matches: M[] }>,
  team?: number
): Fetched<M[]> {
  if (result.status !== "ok") return result;
  const all = result.data.team_matches;
  const data = team === undefined ? all : all.filter((tm) => tm.team === team);
  return result.storedAt === undefined
    ? { status: "ok", data }
    : { status: "ok", data, storedAt: result.storedAt };
}

// The current season has no team/{team}/{year} file: its page is built from the team's
// season part, its event files and team/{team} (core/teamYear.ts).
export function teamYearIsBuilt(year: number, currYear: number): boolean {
  return year === currYear;
}
