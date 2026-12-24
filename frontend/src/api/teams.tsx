import { CURR_YEAR } from "../constants";
import { TeamYearsData } from "../types/data";
import { Fetched } from "./core/fetched";
import { readFile, seasonTeamsFile } from "./core/pageReads";
import { readFreshOrSettled } from "./storage";

// limit 100 reads the season's top-100 file, which every season has. Every season's files
// are judged by their own windows (`unsettled`), which a live season's carry (SEASON_FILE).
export function getYearTeamYears(year: number, limit?: 100): Promise<Fetched<TeamYearsData>> {
  return readFile<TeamYearsData>(seasonTeamsFile(year, limit, CURR_YEAR), readFreshOrSettled);
}
