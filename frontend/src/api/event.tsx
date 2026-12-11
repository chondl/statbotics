import { APITeamMatch } from "../types/api";
import { EventData } from "../types/data";
import { Fetched } from "./core/fetched";
import { paths } from "./core/paths";
import { readPrepared, ttlForYear } from "./storage";
import { yearFromPath } from "./yearFromPath";

export async function getEvent(key: string): Promise<Fetched<EventData>> {
  const path = paths.event(key);
  return readPrepared<EventData>(path, await ttlForYear(yearFromPath(path)));
}

export async function getTeamEventTeamMatches(
  team: number,
  event: string
): Promise<APITeamMatch[]> {
  const result = await getEvent(event);
  if (result.status !== "ok") return [];
  return (result.data.team_matches ?? []).filter((tm) => tm.team === team);
}
