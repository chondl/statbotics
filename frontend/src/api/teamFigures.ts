// The team figures parts' reads in the browser (core/teamFigures.ts): the current-season
// team page's read once its content is drawn, and team/{n} with its current season's row
// for the Summary view and the Compare chart. Imported only by those (team/main.tsx,
// team/summaryTabs.tsx, compare/multiYear.tsx), so no other page carries them.
import { CURR_YEAR } from "../constants";
import { TeamData } from "../types/data";
import { whenContentDrawn } from "../components/ContentDrawn";
import { Fetched } from "./core/fetched";
import { paths } from "./core/paths";
import { readTeamWithFigures, teamFiguresPartPath } from "./core/teamFigures";
import { teamPartStart } from "./core/teamParts";
import { SeasonPart, teamFreshness } from "./core/teamYear";
import { peekStored, readFreshOrSettled, readNow } from "./storage";
import { readTeam } from "./team";

// The current-season team page reads its team's team figures part once its content is
// drawn, not awaited and under its season part's windows (as team/{n} is read there), so a
// click to the Summary view finds it in memory and sends no request.
export function readTeamFiguresWhenDrawn(team: number, year: number): void {
  whenContentDrawn(async () => {
    const part = (await peekStored<SeasonPart>(paths.seasonPart(year, teamPartStart(team))))?.data;
    void readFreshOrSettled(teamFiguresPartPath(year, team), teamFreshness(part));
  });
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
