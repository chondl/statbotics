import { CURR_YEAR } from "../constants";
import { APITeamMatch } from "../types/api";
import { TeamYearsData } from "../types/data";
import { Fetched } from "./core/fetched";
import { readPrepared, ttlForYear } from "./storage";
import { getTeamYear } from "./team";

// The top-100 file exists for the current season only; other years read the
// whole team_years/{year} file.
export async function getYearTeamYears(
  year: number,
  limit?: 100
): Promise<Fetched<TeamYearsData>> {
  const path =
    limit === 100 && year === CURR_YEAR
      ? `team_years/${year}.limit=100.metric=epa`
      : `team_years/${year}`;
  return readPrepared<TeamYearsData>(path, await ttlForYear(year));
}

export async function getTeamYearTeamMatches(
  year: number,
  team: number
): Promise<APITeamMatch[]> {
  const result = await getTeamYear(team, year);
  return result.status === "ok" ? result.data.team_matches ?? [] : [];
}
