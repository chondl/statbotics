import { APITeamMatch } from "../types/api";
import { EventData } from "../types/data";
import { Fetched } from "./core/fetched";
import { teamMatchesOf, unlistedIsNotFound } from "./core/paths";
import { readEventFile } from "./core/seasonFigures";
import { readEventsList } from "./header";
import { rejoin } from "./rejoin";
import { installSeasonFigures } from "./seasonFiguresReads";
import { readFreshOrSettled } from "./storage";

// An event file is fresh inside its own unsettled window, settled outside it; read by
// readEventFile (core/seasonFigures.ts), which intent reads use too, and joined there
// with its season's season figures file (a missing one is the status line naming it).
// not_found when the event file cannot be read and `events/all` holds no such event.
export async function getEvent(key: string): Promise<Fetched<EventData>> {
  installSeasonFigures();
  const result = await readEventFile(key, readFreshOrSettled, rejoin("page"));
  if (result.status !== "missing") return result;
  return unlistedIsNotFound(result, await readEventsList(), (e) => e?.key === key);
}

// A team's matches at an event, for the line chart: missing when the file cannot be read.
export async function getTeamEventTeamMatches(
  team: number,
  event: string
): Promise<Fetched<APITeamMatch[]>> {
  return teamMatchesOf<APITeamMatch>(await getEvent(event), team);
}
