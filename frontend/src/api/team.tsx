import { CURR_YEAR } from "../constants";
import { TeamData, TeamYearData } from "../types/data";
import { Fetched } from "./core/fetched";
import { readTeamPage } from "./core/pageReads";
import { isListedTeam, paths, unlistedIsNotFound } from "./core/paths";
import { Freshness } from "./core/store";
import { teamPartStart } from "./core/teamParts";
import { SeasonPart, teamFileFreshness } from "./core/teamYear";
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

// A team page's season, by readTeamPage (core/pageReads.ts), which intent reads use too:
// the current season is built from the team's season part and event files, with team/{n}
// read beside them; other seasons read team/{n}/{year}, and team/{n} only when that file
// cannot be read.
export async function getTeamYear(team: number, year: number): Promise<Fetched<TeamYearData>> {
  return readTeamPage(team, year, {
    currYear: CURR_YEAR,
    read: readFreshOrSettled,
    peek: peekStored,
    rehint,
    readTeam: (n, freshness) => readTeam(n, freshness),
    // Whether the team has the season is a question about now: a stored team/{n} of any
    // age must not answer it.
    teamNow: async (n) => {
      const result = await readNow<TeamData>(paths.team(n));
      if (result.status !== "missing") return result;
      return unlistedIsNotFound(result, await readTeamsList(), isListedTeam(n));
    },
  });
}
