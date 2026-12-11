import { CURR_YEAR } from "../constants";
import { APITeamEvent } from "../types/api";
import { EventData, TeamData, TeamYearData } from "../types/data";
import { Fetched } from "./core/fetched";
import { hasTeamYear, isListedTeam, paths, teamYearIsBuilt, unlistedIsNotFound } from "./core/paths";
import { getEvent } from "./event";
import { readTeamsList } from "./header";
import { readPrepared, ttlForYear } from "./storage";
import { getYearTeamYears } from "./teams";

// not_found when the file cannot be read and `teams/all` holds no such team.
export async function getTeam(team: number): Promise<Fetched<TeamData>> {
  const result = await readPrepared<TeamData>(paths.team(team), 60);
  if (result.status !== "missing") return result;
  return unlistedIsNotFound(result, await readTeamsList(), isListedTeam(team));
}

// The current season has no team/{team}/{year} file: the page is built from
// team/{team}, team_years/{year}, team_to_events and the team's event files.
async function buildCurrentTeamYear(
  team: number,
  year: number,
  teamData: TeamData
): Promise<Fetched<TeamYearData>> {
  const [teamYears, teamToEvents] = await Promise.all([
    getYearTeamYears(year),
    readPrepared<{ [team: string]: string[] }>(paths.teamToEvents(), 60),
  ]);
  if (teamYears.status !== "ok") return teamYears;
  if (teamToEvents.status !== "ok") return teamToEvents;
  const teamYear = teamYears.data.team_years.find((ty) => ty.team === team);
  if (!teamYear) return { status: "not_found" };

  const eventResults = await Promise.all(
    (teamToEvents.data[String(team)] ?? []).map((key) => getEvent(key))
  );
  const events: EventData[] = [];
  for (const r of eventResults) {
    if (r.status === "missing") return r;
    if (r.status !== "ok") return { status: "missing", path: "event" };
    events.push(r.data);
  }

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
      if (a.week !== b.week) {
        return a.week - b.week;
      } else if (aTime !== bTime) {
        return aTime - bTime;
      } else {
        return a.time - b.time;
      }
    });
  return {
    status: "ok",
    data: {
      year: teamYears.data.year,
      team: teamData.team,
      team_year: teamYear,
      team_events: teamEvents,
      matches,
      team_matches: teamMatches,
    },
  };
}

// not_found when team/{team} loads and its team_years has no entry for the year.
export async function getTeamYear(team: number, year: number): Promise<Fetched<TeamYearData>> {
  const teamResult = await getTeam(team);
  if (teamResult.status !== "ok") return teamResult;
  if (!hasTeamYear(teamResult.data, year)) {
    return { status: "not_found" };
  }
  if (teamYearIsBuilt(year, CURR_YEAR)) {
    return buildCurrentTeamYear(team, year, teamResult.data);
  }
  return readPrepared<TeamYearData>(paths.teamYear(team, year), await ttlForYear(year));
}
