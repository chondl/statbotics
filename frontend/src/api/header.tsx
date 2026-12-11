import { APIShortEvent, APIShortTeam } from "../types/api";
import { paths } from "./core/paths";
import { readPrepared } from "./storage";

// 15 min expiry: these feed the navbar search dropdown, and a long TTL hides
// newly ingested events (an offseason event appearing on event morning was
// invisible in search for up to a week).
const LIST_TTL_SECONDS = 60 * 15;

export async function getAllTeams(): Promise<APIShortTeam[]> {
  const result = await readPrepared<APIShortTeam[]>(paths.teamsAll(), LIST_TTL_SECONDS);
  return result.status === "ok" ? result.data : [];
}

export async function getAllEvents(): Promise<APIShortEvent[]> {
  const result = await readPrepared<APIShortEvent[]>(paths.eventsAll(), LIST_TTL_SECONDS);
  return result.status === "ok" ? result.data : [];
}
