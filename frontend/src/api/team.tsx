import { CURR_YEAR } from "../constants";
import { APITeamMatch } from "../types/api";
import { TeamData, TeamYearData } from "../types/data";
import { Fetched } from "./core/fetched";
import { readTeamPage } from "./core/pageReads";
import { isListedTeam, paths, teamMatchesOf, unlistedIsNotFound } from "./core/paths";
import { Freshness } from "./core/store";
import { readTeamWithFigures, teamFiguresPartPath } from "./core/teamFigures";
import { teamPartStart } from "./core/teamParts";
import { SeasonPart, teamFileFreshness, teamFreshness } from "./core/teamYear";
import { whenContentDrawn } from "../components/ContentDrawn";
import { readTeamsList } from "./header";
import { installSeasonFigures } from "./seasonFiguresReads";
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
// cannot be read. The current season's event files bring their season figures file with
// them (installSeasonFigures).
export async function getTeamYear(team: number, year: number): Promise<Fetched<TeamYearData>> {
  installSeasonFigures();
  const result = await readTeamPage(team, year, {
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
  if (year === CURR_YEAR && result.status === "ok") readTeamFiguresWhenDrawn(team, year);
  return result;
}

// The current-season team page reads its team's team figures part once its content is
// drawn, not awaited and under its season part's windows (as team/{n} is read there), so a
// click to the Summary view finds it in memory and sends no request.
function readTeamFiguresWhenDrawn(team: number, year: number): void {
  whenContentDrawn(async () => {
    const part = (await peekStored<SeasonPart>(paths.seasonPart(year, teamPartStart(team))))?.data;
    void readFreshOrSettled(teamFiguresPartPath(year, team), teamFreshness(part));
  });
}

// A team's matches of a season, for the line charts: missing when the file cannot be read.
// Here and not beside the Teams page's list (teams.tsx), so that page's own script does
// not carry the team page's reads.
export async function getTeamYearTeamMatches(
  year: number,
  team: number
): Promise<Fetched<APITeamMatch[]>> {
  return teamMatchesOf<APITeamMatch>(await getTeamYear(team, year));
}

// team/{n} for the Summary view and the Compare chart: its current season's row from the
// team's team figures part (readTeamWithFigures, core/teamFigures.ts). Both are read settled,
// as team/{n} is everywhere but the current-season team page.
export function getTeamWithFigures(team: number): Promise<Fetched<TeamData>> {
  return readTeamWithFigures(team, CURR_YEAR, {
    read: readFreshOrSettled,
    readTeam: (freshness) => readTeam(team, freshness),
    readNow,
  });
}
