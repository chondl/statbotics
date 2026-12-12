import { APIShortEvent, APIShortTeam } from "../types/api";
import { Fetched } from "./core/fetched";
import { paths } from "./core/paths";
import { SETTLED } from "./core/store";
import { readFreshOrSettled } from "./storage";

// Every team and every event of every season. Also what tells an address for a team or
// event that does not exist from one whose file failed (`unlistedIsNotFound`). Both are
// settled files: drawn from the store at once and checked in the background, so a newly
// ingested event appears in search on the next load.
export function readTeamsList(): Promise<Fetched<APIShortTeam[]>> {
  return readFreshOrSettled<APIShortTeam[]>(paths.teamsAll(), SETTLED);
}

export function readEventsList(): Promise<Fetched<APIShortEvent[]>> {
  return readFreshOrSettled<APIShortEvent[]>(paths.eventsAll(), SETTLED);
}

export async function getAllTeams(): Promise<APIShortTeam[]> {
  const result = await readTeamsList();
  return result.status === "ok" ? result.data : [];
}

export async function getAllEvents(): Promise<APIShortEvent[]> {
  const result = await readEventsList();
  return result.status === "ok" ? result.data : [];
}
