import { EventsData } from "../types/data";
import { Fetched } from "./core/fetched";
import { paths } from "./core/paths";
import { seasonEventsFreshness } from "./core/store";
import { TEAM_EVENTS_PATH, TeamEventsFile, teamEventsFreshness } from "./core/teamEvents";
import { readFreshOrSettled } from "./storage";

// A season's event list is fresh while one of its events is unsettled (it shows their
// live state), settled otherwise (contract 2.3).
export function getYearEvents(year: number): Promise<Fetched<EventsData>> {
  return readFreshOrSettled<EventsData>(paths.yearEvents(year), seasonEventsFreshness);
}

// Each current-season team's events, for the Events order of a reader who follows a team
// (R3.6: the same freshness as the current season's event list).
export function getTeamEvents(): Promise<Fetched<TeamEventsFile>> {
  return readFreshOrSettled<TeamEventsFile>(TEAM_EVENTS_PATH, teamEventsFreshness);
}
