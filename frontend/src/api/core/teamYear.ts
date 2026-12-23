// The current season's team page (contract 2.3; plan D6, D11): its season part, then the
// team's event files; the index and team/{n} are read beside them, never in front.
// Erasable TypeScript; it imports only other import-free modules, by their .ts path.
import type { APITeamEvent, APITeamYear } from "../../types/api";
import type { EventData, TeamData, TeamYearData } from "../../types/data";
import type { TeamFiguresPart } from "../../types/seasonFigures";
import type { Fetched } from "./fetched";
import type { UnsettledWindow } from "./freshness";
import type { Freshness } from "./store";
// @ts-ignore TS2691: the ".ts" extension lets node's test runner load this module unbundled.
import { LACKS_WINDOWS, SETTLED, eventFreshness, ownWindows } from "./store.ts";
// @ts-ignore TS2691: the ".ts" extension lets node's test runner load this module unbundled.
import { hasTeamYear, paths } from "./paths.ts";
// @ts-ignore TS2691: the ".ts" extension lets node's test runner load this module unbundled.
import { teamPartStart } from "./teamParts.ts";

// A season part, `team_years/{year}.part={start}`.
export type SeasonPart = {
  year: TeamYearData["year"];
  start: number;
  team_years: (APITeamYear & { event_keys: string[] })[];
  unsettled?: UnsettledWindow[];
};

type Read = <T>(path: string, freshness: Freshness<T>) => Promise<Fetched<T>>;
type Peek = <T>(path: string) => Promise<{ data: T; fetchedAt: number } | null>;

export const seasonPartFreshness: Freshness<SeasonPart> = { kind: "own", windows: ownWindows };

// team/{n} on the current-season team page: the windows of the team's season part. With
// no part held, or a held part without its windows (which is never drawn), team/{n} is
// fresh: it is asked again after its minute.
export function teamFreshness(part: SeasonPart | null | undefined): Freshness<TeamData> {
  const windows = part ? ownWindows(part) : null;
  return { kind: "given", windows: windows === LACKS_WINDOWS ? null : windows };
}

// team/{n}'s freshness by the page reading it: the current-season team page uses its
// season part's windows; every other page (past or trailing season, Compare) settled.
// There team/{n} is read only to name the team's seasons: a past or trailing season's
// rows in it are its end-of-season ratings, which offseason events never change (their
// EPA is sandboxed per event), and the team page's own data is team/{n}/{year}.
export function teamFileFreshness(
  year: number | undefined,
  currYear: number,
  part: SeasonPart | null | undefined
): Freshness<TeamData> {
  return year === currYear ? teamFreshness(part) : SETTLED;
}

export async function readCurrentTeamYear(
  team: number,
  year: number,
  deps: {
    read: Read;
    peek: Peek;
    // team/{n}, with the not_found rule of its fetcher.
    readTeam: (freshness: Freshness<TeamData>) => Promise<Fetched<TeamData>>;
    // Writes a held file's hint again under the given freshness (store.rehint).
    rehint?: (path: string, freshness: Freshness<TeamData>) => void;
  }
): Promise<Fetched<TeamYearData>> {
  const partPath = paths.seasonPart(year, teamPartStart(team));
  const held = await deps.peek<SeasonPart>(partPath);
  const teamP = deps.readTeam(teamFreshness(held?.data));
  const partP = deps.read<SeasonPart>(partPath, seasonPartFreshness);

  // The event files the held season part names are read beside it (D11); any event the
  // arriving row adds is read when it arrives.
  const eventReads = new Map<string, Promise<Fetched<EventData>>>();
  const readEvent = (key: string) => {
    if (!eventReads.has(key)) eventReads.set(key, deps.read<EventData>(paths.event(key), eventFreshness));
    return eventReads.get(key);
  };
  // Every row of a season part carries `event_keys` (the writer's); a held part's copy is
  // only a head start, so a team it does not hold starts nothing.
  const heldRow = held?.data?.team_years?.find((ty) => ty.team === team);
  if (heldRow) for (const key of heldRow.event_keys) readEvent(key);

  const part = await partP;
  if (part.status !== "ok") return part;
  const row = part.data.team_years.find((ty) => ty.team === team);
  if (!row) return { status: "not_found" };

  const eventResults = await Promise.all(row.event_keys.map(readEvent));
  const events: EventData[] = [];
  for (const r of eventResults) {
    if (r.status === "missing") return r;
    if (r.status !== "ok") return { status: "missing", path: "event" };
    events.push(r.data);
  }
  const teamResult = await teamP;
  if (teamResult.status !== "ok") return teamResult;
  // team/{n} was read under the held part's windows (none on a first visit: fresh). The
  // next load judges it by the part now in hand, so its hint follows that part; otherwise
  // the head script would ask for the index whenever the two disagree.
  deps.rehint?.(paths.team(team), teamFreshness(part.data));
  return { status: "ok", data: buildTeamYear(team, part.data, row, teamResult.data, events) };
}

// A past or trailing season's team page: its one data file is team/{n}/{year}, which holds
// the team as well as its season, so team/{n} is not read for it. A team-year file exists
// only for a season the team played, so when it cannot be read, team/{n} (which every
// listed team has) tells the two cases apart: not_found when the team has no such season
// or is no team, the status line when the file should exist. team/{n} failing too is the
// status line, never a guess.
export async function readPastTeamYear(
  year: number,
  teamYear: Promise<Fetched<TeamYearData>>,
  readTeam: () => Promise<Fetched<TeamData>>
): Promise<Fetched<TeamYearData>> {
  const ty = await teamYear;
  if (ty.status !== "missing") return ty;
  const team = await readTeam();
  if (team.status !== "ok") return team;
  return hasTeamYear(team.data, year) ? ty : { status: "not_found" };
}

// A team's team figures part, `team_figures/{year}.part={start}`: the current-season rows
// of every team of its range, exactly as team/{n} carries them (the season-file design).
export function teamFiguresPartPath(year: number, team: number): string {
  return `team_figures/${year}.part=${teamPartStart(team)}`;
}

// team/{n} for the Summary view and the Compare chart: its current season's row taken from
// the team's team figures part, read beside it, both settled (the current-season team page
// read both after its content was drawn, so a click from it finds them in memory). A team
// with no current-season row has nothing to take. A part that cannot be read is the status
// line naming it; a team with a current-season row and none in the part (one copy older
// than the other) has the part read once more from the network (`readNow`), and still
// without the row it is the status line naming the part. There is no fallback to the row
// team/{n} carries.
export async function readTeamWithFigures(
  team: number,
  currYear: number,
  deps: {
    read: Read;
    // team/{n} under the given freshness, with the not_found rule of its fetcher.
    readTeam: (freshness: Freshness<TeamData>) => Promise<Fetched<TeamData>>;
    readNow: <T>(path: string) => Promise<Fetched<T>>;
  }
): Promise<Fetched<TeamData>> {
  const partPath = teamFiguresPartPath(currYear, team);
  const teamP = deps.readTeam(SETTLED);
  const partP = deps.read<TeamFiguresPart>(partPath, SETTLED);
  const teamResult = await teamP;
  if (teamResult.status !== "ok" || !hasTeamYear(teamResult.data, currYear)) return teamResult;
  let part = await partP;
  if (part.status !== "ok") return part;
  let row = part.data.teams[String(team)];
  if (!row) {
    part = await deps.readNow<TeamFiguresPart>(partPath);
    if (part.status !== "ok") return part;
    row = part.data.teams[String(team)];
    if (!row) return { status: "missing", path: partPath, httpStatus: 200 };
  }
  const data: TeamData = {
    ...teamResult.data,
    team_years: teamResult.data.team_years.map((ty) => (ty.year === currYear ? (row as unknown as TeamData["team_years"][number]) : ty)),
  };
  const times = [teamResult.storedAt, part.storedAt].filter((t): t is number => t !== undefined);
  return times.length ? { status: "ok", data, storedAt: Math.min(...times) } : { status: "ok", data };
}

// The team's season page from its season part row, team file and event files.
export function buildTeamYear(
  team: number,
  part: SeasonPart,
  row: APITeamYear,
  teamData: TeamData,
  events: EventData[]
): TeamYearData {
  const matches = events.flatMap((event) =>
    event.matches
      .filter(
        (match) =>
          match.alliances.red.team_keys.includes(team) ||
          match.alliances.blue.team_keys.includes(team)
      )
      .sort((a, b) => a.time - b.time)
  );
  const teamMatches = events
    .flatMap((event) => event.team_matches.filter((match) => match.team === team))
    .sort((a, b) => a.time - b.time);
  const getEarliestMatch = (teamEvent: APITeamEvent) =>
    matches
      .filter((match) => match.event === teamEvent.event)
      .map((match) => match.time)
      .sort((a, b) => a - b)[0];
  const teamEvents = events
    .map((event) => event.team_events.find((e) => e.team === team))
    .filter((te): te is APITeamEvent => !!te)
    .sort((a, b) => {
      const aTime = getEarliestMatch(a);
      const bTime = getEarliestMatch(b);
      if (a.week !== b.week) return a.week - b.week;
      if (aTime !== bTime) return aTime - bTime;
      return a.time - b.time;
    });
  return {
    year: part.year,
    team: teamData.team,
    team_year: row,
    team_events: teamEvents,
    matches,
    team_matches: teamMatches,
  };
}
