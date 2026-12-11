import { EventsData } from "../types/data";
import { Fetched } from "./core/fetched";
import { readPrepared, ttlForYear } from "./storage";

// eslint-disable-next-line import/prefer-default-export
export async function getYearEvents(year: number): Promise<Fetched<EventsData>> {
  return readPrepared<EventsData>(`events/${year}`, await ttlForYear(year));
}
