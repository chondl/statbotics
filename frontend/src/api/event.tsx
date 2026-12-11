import { APITeamMatch } from "../types/api";
import { EventData } from "../types/data";
import { Fetched } from "./core/fetched";
import { paths, unlistedIsNotFound } from "./core/paths";
import { readEventsList } from "./header";
import { readPrepared, ttlForYear } from "./storage";
import { yearFromPath } from "./yearFromPath";

// not_found when the file cannot be read and `events/all` holds no such event.
export async function getEvent(key: string): Promise<Fetched<EventData>> {
  const path = paths.event(key);
  const result = await readPrepared<EventData>(path, await ttlForYear(yearFromPath(path)));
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
