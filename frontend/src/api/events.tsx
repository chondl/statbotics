import { EventsData } from "../types/data";
import { Fetched } from "./core/fetched";
import { readFile, seasonEventsFile, teamEventsFile } from "./core/pageReads";
import { TeamEventsFile } from "./core/teamEvents";
import { readFreshOrSettled } from "./storage";

// A season's event list is fresh while one of its events is unsettled (it shows their
// live state), settled otherwise (contract 2.3).
export function getYearEvents(year: number): Promise<Fetched<EventsData>> {
  return readFile<EventsData>(seasonEventsFile(year), readFreshOrSettled);
}

// Each current-season team's events, for the Events order of a reader who follows a team
// (R3.6: the same freshness as the current season's event list).
export function getTeamEvents(): Promise<Fetched<TeamEventsFile>> {
  return readFile<TeamEventsFile>(teamEventsFile, readFreshOrSettled);
}
