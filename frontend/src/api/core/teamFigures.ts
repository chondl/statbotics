// The reads of the team figures parts `team_figures/{year}.part={start}` (the season-file
// design, "Pages"): the current-season rows of every team of a range, exactly as team/{n}
// carries them. Only the pages that read them (team, compare) load this module, so the
// scripts every page loads carry none of it.
// Erasable TypeScript; it imports only other import-free modules, by their .ts path.
import type { TeamData } from "../../types/data";
import type { TeamFiguresPart } from "../../types/seasonFigures";
import type { Fetched } from "./fetched";
import type { Freshness } from "./store";
// @ts-ignore TS2691: the ".ts" extension lets node's test runner load this module unbundled.
import { SETTLED } from "./store.ts";
// @ts-ignore TS2691: the ".ts" extension lets node's test runner load this module unbundled.
import { hasTeamYear } from "./paths.ts";
// @ts-ignore TS2691: the ".ts" extension lets node's test runner load this module unbundled.
import { teamPartStart } from "./teamParts.ts";

type Read = <T>(path: string, freshness: Freshness<T>) => Promise<Fetched<T>>;

// A team's team figures part.
export function teamFiguresPartPath(year: number, team: number): string {
  return `team_figures/${year}.part=${teamPartStart(team)}`;
}

// team/{n} for the Summary view and the Compare chart: its current season's row taken from
// the team's team figures part, read beside it, both settled (the current-season team page
// read both after its content was drawn, so a click from it finds them in memory). A team
// with no current-season row has nothing to take. A part that cannot be read is the status
// line naming it; a team with a current-season row and none in the part (one copy older
// than the other) has the part read once more from the network (`readNow`), and still
// without the row it is the status line naming the part. There is no fallback to the row
// team/{n} carries.
export async function readTeamWithFigures(
  team: number,
  currYear: number,
  deps: {
    read: Read;
    // team/{n} under the given freshness, with the not_found rule of its fetcher.
    readTeam: (freshness: Freshness<TeamData>) => Promise<Fetched<TeamData>>;
    readNow: <T>(path: string) => Promise<Fetched<T>>;
  }
): Promise<Fetched<TeamData>> {
  const partPath = teamFiguresPartPath(currYear, team);
  const teamP = deps.readTeam(SETTLED);
  const partP = deps.read<TeamFiguresPart>(partPath, SETTLED);
  const teamResult = await teamP;
  if (teamResult.status !== "ok" || !hasTeamYear(teamResult.data, currYear)) return teamResult;
  let part = await partP;
  if (part.status !== "ok") return part;
  let row = part.data.teams[String(team)];
  if (!row) {
    part = await deps.readNow<TeamFiguresPart>(partPath);
    if (part.status !== "ok") return part;
    row = part.data.teams[String(team)];
    if (!row) return { status: "missing", path: partPath, httpStatus: 200 };
  }
  const data: TeamData = {
    ...teamResult.data,
    team_years: teamResult.data.team_years.map((ty) => (ty.year === currYear ? (row as unknown as TeamData["team_years"][number]) : ty)),
  };
  const times = [teamResult.storedAt, part.storedAt].filter((t): t is number => t !== undefined);
  return times.length ? { status: "ok", data, storedAt: Math.min(...times) } : { status: "ok", data };
}
