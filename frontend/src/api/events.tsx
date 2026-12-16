import { EventsData } from "../types/data";
import { Fetched } from "./core/fetched";
import { FileRead, readFile, seasonEventsFile } from "./core/pageReads";
import { readFreshOrSettled } from "./storage";

// A season's event list is fresh while one of its events is unsettled (it shows their
// live state), settled otherwise (contract 2.3).
export function getYearEvents(year: number): Promise<Fetched<EventsData>> {
  return readFile<EventsData>(seasonEventsFile(year), readFreshOrSettled);
}

// One of the Events order's files, as `eventsOrderFiles` (pageReads.ts) names it for this
// reader and season: each team's events, or another season's event coordinates.
export function getOrderFile<T>(f: FileRead): Promise<Fetched<T>> {
  return readFile<T>(f, readFreshOrSettled);
}
