import { EventsData } from "../types/data";
import { Fetched } from "./core/fetched";
import { paths } from "./core/paths";
import { readPrepared, ttlForYear } from "./storage";

// eslint-disable-next-line import/prefer-default-export
export async function getYearEvents(year: number): Promise<Fetched<EventsData>> {
  return readPrepared<EventsData>(paths.yearEvents(year), await ttlForYear(year));
}
