import { CURR_YEAR } from "../constants";
import { APITeamMatch } from "../types/api";
import { TeamYearsData } from "../types/data";
import { Fetched } from "./core/fetched";
import { readFile, seasonTeamsFile } from "./core/pageReads";
import { teamMatchesOf } from "./core/paths";
import { readFreshOrSettled } from "./storage";
import { getTeamYear } from "./team";

// limit 100 reads the season's top-100 file, which every season has. Every season's files
// are judged by their own windows (`unsettled`), which a live season's carry (SEASON_FILE).
export function getYearTeamYears(year: number, limit?: 100): Promise<Fetched<TeamYearsData>> {
  return readFile<TeamYearsData>(seasonTeamsFile(year, limit, CURR_YEAR), readFreshOrSettled);
}

// A team's matches of a season, for the line charts: missing when the file cannot be read.
export async function getTeamYearTeamMatches(
  year: number,
  team: number
): Promise<Fetched<APITeamMatch[]>> {
  return teamMatchesOf<APITeamMatch>(await getTeamYear(team, year));
}
