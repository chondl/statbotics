import { CURR_YEAR } from "../constants";
import { APITeamMatch } from "../types/api";
import { TeamYearsData } from "../types/data";
import { Fetched } from "./core/fetched";
import { paths } from "./core/paths";
import { readPrepared, ttlForYear } from "./storage";
import { getTeamYear } from "./team";

// limit is honored for the current season only (the top-100 file exists only
// there); other years read the whole team_years/{year} file.
export async function getYearTeamYears(
  year: number,
  limit?: 100
): Promise<Fetched<TeamYearsData>> {
  return readPrepared<TeamYearsData>(
    paths.yearTeamYears(year, limit, CURR_YEAR),
    await ttlForYear(year)
  );
}

export async function getTeamYearTeamMatches(
  year: number,
  team: number
): Promise<APITeamMatch[]> {
  const result = await getTeamYear(team, year);
  return result.status === "ok" ? result.data.team_matches ?? [] : [];
}
