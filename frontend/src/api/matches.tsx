import { NoteworthyData, UpcomingRow } from "../types/data";
import { Fetched } from "./core/fetched";
import { paths } from "./core/paths";
import { LIVE_LIST, SEASON_FILE } from "./core/store";
import { readFreshOrSettled } from "./storage";

// Noteworthy of every season is judged by its own windows, those of the events its boards
// are drawn from, which a live season's file carries (SEASON_FILE). Upcoming Matches is a
// live list: fresh (contract 2.3).

// Unfiltered Noteworthy, for every season. Filtered Noteworthy is a server
// exception (serverExceptions.ts).
export function getNoteworthyMatches(year: number): Promise<Fetched<NoteworthyData>> {
  return readFreshOrSettled<NoteworthyData>(paths.noteworthy(year), SEASON_FILE);
}

export type UpcomingSort = "predicted_time" | "max_epa" | "sum_epa" | "diff_epa";

// Unfiltered Upcoming Matches. Filtered Upcoming Matches is a server exception.
export function getUpcomingMatches(sort: UpcomingSort): Promise<Fetched<UpcomingRow[]>> {
  return readFreshOrSettled<UpcomingRow[]>(paths.upcoming(sort), LIVE_LIST);
}
