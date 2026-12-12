import { CURR_YEAR } from "../constants";
import { APITeamMatch } from "../types/api";
import { TeamYearsData } from "../types/data";
import { Fetched } from "./core/fetched";
import { paths } from "./core/paths";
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

export async function getTeamYearTeamMatches(year: number, team: number): Promise<APITeamMatch[]> {
  const result = await getTeamYear(team, year);
  return result.status === "ok" ? result.data.team_matches ?? [] : [];
}
