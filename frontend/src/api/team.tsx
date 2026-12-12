import { CURR_YEAR } from "../constants";
import { TeamData, TeamYearData } from "../types/data";
import { Fetched } from "./core/fetched";
import { isListedTeam, paths, teamYearIsBuilt, unlistedIsNotFound } from "./core/paths";
import { Freshness, SETTLED } from "./core/store";
import { teamPartStart } from "./core/teamParts";
import {
  SeasonPart,
  readCurrentTeamYear,
  readPastTeamYear,
  teamFileFreshness,
} from "./core/teamYear";
import { readTeamsList } from "./header";
import { peekStored, readFreshOrSettled, readNow, rehint } from "./storage";

// team/{n} by the freshness the page gives it; not_found when the file cannot be read
// and `teams/all` holds no such team.
async function readTeam(team: number, freshness: Freshness<TeamData>): Promise<Fetched<TeamData>> {
  const result = await readFreshOrSettled<TeamData>(paths.team(team), freshness);
  if (result.status !== "missing") return result;
  return unlistedIsNotFound(result, await readTeamsList(), isListedTeam(team));
}

// team/{n}. On the current-season team page (year = the current season) it is fresh by
// the windows of the team's held season part; on every other page it is settled.
export async function getTeam(team: number, year?: number): Promise<Fetched<TeamData>> {
  const part =
    year === CURR_YEAR
      ? (await peekStored<SeasonPart>(paths.seasonPart(year, teamPartStart(team))))?.data
      : null;
  return readTeam(team, teamFileFreshness(year, CURR_YEAR, part));
}

// The current season has no team/{team}/{year} file: its page is built from the team's
// season part and event files, with team/{n} read beside them. Other seasons read
// team/{n}/{year}, and team/{n} only when that file cannot be read (readPastTeamYear).
export async function getTeamYear(team: number, year: number): Promise<Fetched<TeamYearData>> {
  if (teamYearIsBuilt(year, CURR_YEAR)) {
    return readCurrentTeamYear(team, year, {
      read: readFreshOrSettled,
      peek: peekStored,
      readTeam: (freshness) => readTeam(team, freshness),
      rehint,
    });
  }
  return readPastTeamYear(
    year,
    readFreshOrSettled<TeamYearData>(paths.teamYear(team, year), SETTLED),
    // Whether the team has the season is a question about now: a stored team/{n} of any
    // age must not answer it.
    async () => {
      const result = await readNow<TeamData>(paths.team(team));
      if (result.status !== "missing") return result;
      return unlistedIsNotFound(result, await readTeamsList(), isListedTeam(team));
    }
  );
}
