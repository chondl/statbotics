import { NoteworthyData, UpcomingRow } from "../types/data";
import { Fetched } from "./core/fetched";
import { paths } from "./core/paths";
import { SETTLED } from "./core/store";
import { readFreshOrSettled } from "./storage";

// Both lists are settled files (contract 2.3): drawn from the store at once and checked
// in the background.

// Unfiltered Noteworthy, for every season. Filtered Noteworthy is a server
// exception (serverExceptions.ts).
export function getNoteworthyMatches(year: number): Promise<Fetched<NoteworthyData>> {
  return readFreshOrSettled<NoteworthyData>(paths.noteworthy(year), SETTLED);
}

export type UpcomingSort = "predicted_time" | "max_epa" | "sum_epa" | "diff_epa";

// Unfiltered Upcoming Matches. Filtered Upcoming Matches is a server exception.
export function getUpcomingMatches(sort: UpcomingSort): Promise<Fetched<UpcomingRow[]>> {
  return readFreshOrSettled<UpcomingRow[]>(paths.upcoming(sort), SETTLED);
}
