import { UpcomingRow } from "../types/data";
import { Fetched } from "./core/fetched";
import { paths } from "./core/paths";
import { LIVE_LIST } from "./core/store";
import { readFreshOrSettled } from "./storage";

// Upcoming Matches is a live list: fresh (contract 2.3).

export type UpcomingSort = "predicted_time" | "max_epa" | "sum_epa" | "diff_epa";

// Unfiltered Upcoming Matches. Filtered Upcoming Matches is a server exception.
export function getUpcomingMatches(sort: UpcomingSort): Promise<Fetched<UpcomingRow[]>> {
  return readFreshOrSettled<UpcomingRow[]>(paths.upcoming(sort), LIVE_LIST);
}
