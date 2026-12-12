import { APITeamMatch } from "../types/api";
import { EventData } from "../types/data";
import { Fetched } from "./core/fetched";
import { readEventFile } from "./core/pageReads";
import { unlistedIsNotFound } from "./core/paths";
import { readEventsList } from "./header";
import { readFreshOrSettled } from "./storage";

// An event file is fresh inside its own unsettled window, settled outside it; read by
// readEventFile (core/pageReads.ts), which intent reads use too.
// not_found when the file cannot be read and `events/all` holds no such event.
export async function getEvent(key: string): Promise<Fetched<EventData>> {
  const result = await readEventFile(key, readFreshOrSettled);
  if (result.status !== "missing") return result;
  return unlistedIsNotFound(result, await readEventsList(), (e) => e?.key === key);
}

export async function getTeamEventTeamMatches(
  team: number,
  event: string
): Promise<APITeamMatch[]> {
  const result = await getEvent(event);
  if (result.status !== "ok") return [];
  return (result.data.team_matches ?? []).filter((tm) => tm.team === team);
}
