import { EventsData } from "../types/data";
import { Fetched } from "./core/fetched";
import { paths } from "./core/paths";
import { seasonEventsFreshness } from "./core/store";
import { readFreshOrSettled } from "./storage";

// A season's event list is fresh while one of its events is unsettled (it shows their
// live state), settled otherwise (contract 2.3).
// eslint-disable-next-line import/prefer-default-export
export function getYearEvents(year: number): Promise<Fetched<EventsData>> {
  return readFreshOrSettled<EventsData>(paths.yearEvents(year), seasonEventsFreshness);
}
