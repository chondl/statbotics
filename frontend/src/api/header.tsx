import { APIShortEvent, APIShortTeam } from "../types/api";
import { Fetched } from "./core/fetched";
import { paths } from "./core/paths";
import { readPrepared } from "./storage";

// 15 min expiry: these feed the navbar search dropdown, and a long TTL hides
// newly ingested events (an offseason event appearing on event morning was
// invisible in search for up to a week).
const LIST_TTL_SECONDS = 60 * 15;

// Every team and every event of every season. Also what tells an address for a team or
// event that does not exist from one whose file failed (`unlistedIsNotFound`).
export function readTeamsList(): Promise<Fetched<APIShortTeam[]>> {
  return readPrepared<APIShortTeam[]>(paths.teamsAll(), LIST_TTL_SECONDS);
}

export function readEventsList(): Promise<Fetched<APIShortEvent[]>> {
  return readPrepared<APIShortEvent[]>(paths.eventsAll(), LIST_TTL_SECONDS);
}

export async function getAllTeams(): Promise<APIShortTeam[]> {
  const result = await readTeamsList();
  return result.status === "ok" ? result.data : [];
}

export async function getAllEvents(): Promise<APIShortEvent[]> {
  const result = await readEventsList();
  return result.status === "ok" ? result.data : [];
}
