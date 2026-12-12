import { EventsData } from "../types/data";
import { Fetched } from "./core/fetched";
import { paths } from "./core/paths";
import { SETTLED } from "./core/store";
import { readFreshOrSettled } from "./storage";

// A season's event list is settled (contract 2.3): drawn from the store at once and
// checked in the background.
// eslint-disable-next-line import/prefer-default-export
export function getYearEvents(year: number): Promise<Fetched<EventsData>> {
  return readFreshOrSettled<EventsData>(paths.yearEvents(year), SETTLED);
}
