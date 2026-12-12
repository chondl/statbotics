import { CURR_YEAR } from "../constants";
import { NoteworthyData, UpcomingRow } from "../types/data";
import { Fetched } from "./core/fetched";
import { paths } from "./core/paths";
import { LIVE_LIST, noteworthyFreshness } from "./core/store";
import { readFreshOrSettled } from "./storage";

// Upcoming Matches and the current season's Noteworthy are live lists: fresh (contract
// 2.3). Noteworthy of any other season is settled.

// Unfiltered Noteworthy, for every season. Filtered Noteworthy is a server
// exception (serverExceptions.ts).
export function getNoteworthyMatches(year: number): Promise<Fetched<NoteworthyData>> {
  return readFreshOrSettled<NoteworthyData>(
    paths.noteworthy(year),
    noteworthyFreshness(year, CURR_YEAR)
  );
}

export type UpcomingSort = "predicted_time" | "max_epa" | "sum_epa" | "diff_epa";

// Unfiltered Upcoming Matches. Filtered Upcoming Matches is a server exception.
export function getUpcomingMatches(sort: UpcomingSort): Promise<Fetched<UpcomingRow[]>> {
  return readFreshOrSettled<UpcomingRow[]>(paths.upcoming(sort), LIVE_LIST);
}
