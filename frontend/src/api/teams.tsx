import { CURR_YEAR } from "../constants";
import { APITeamMatch } from "../types/api";
import { TeamYearsData } from "../types/data";
import { Fetched } from "./core/fetched";
import { paths, teamMatchesOf } from "./core/paths";
import { OWN_WINDOWS, SETTLED } from "./core/store";
import { readFreshOrSettled } from "./storage";
import { getTeamYear } from "./team";

// limit 100 reads the season's top-100 file, which every season has. The current
// season's files hold their own windows (`unsettled`); every other season's are settled.
export function getYearTeamYears(year: number, limit?: 100): Promise<Fetched<TeamYearsData>> {
  return readFreshOrSettled<TeamYearsData>(
    paths.yearTeamYears(year, limit, CURR_YEAR),
    year === CURR_YEAR ? OWN_WINDOWS : SETTLED
  );
}

// A team's matches of a season, for the line charts: missing when the file cannot be read.
export async function getTeamYearTeamMatches(
  year: number,
  team: number
): Promise<Fetched<APITeamMatch[]>> {
  return teamMatchesOf<APITeamMatch>(await getTeamYear(team, year));
}
