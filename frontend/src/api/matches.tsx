import { NoteworthyData, UpcomingRow } from "../types/data";
import { Fetched } from "./core/fetched";
import { readPrepared, ttlForYear } from "./storage";

// Unfiltered Noteworthy, for every season. Filtered Noteworthy is a server
// exception (serverExceptions.ts).
export async function getNoteworthyMatches(year: number): Promise<Fetched<NoteworthyData>> {
  return readPrepared<NoteworthyData>(`noteworthy_matches/${year}`, await ttlForYear(year));
}

export type UpcomingSort = "predicted_time" | "max_epa" | "sum_epa" | "diff_epa";

// Unfiltered Upcoming Matches. Filtered Upcoming Matches is a server exception.
export async function getUpcomingMatches(sort: UpcomingSort): Promise<Fetched<UpcomingRow[]>> {
  return readPrepared<UpcomingRow[]>(`upcoming_matches.limit=20.metric=${sort}`, 60);
}
