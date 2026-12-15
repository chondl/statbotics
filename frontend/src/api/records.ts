// The Records page's reads: one per view (core/records.ts decides which). A record file is
// read by the one read function; a match board with a week, a region or a Comp Level chosen
// asks the mirror's server through the filtered Noteworthy exception (the same request,
// whose answer carries the Records boards under `records`).
import { CURR_YEAR } from "../constants";
import { Fetched } from "./core/fetched";
import { RecordsSource, readRecordsView } from "./core/records";
import { getFilteredNoteworthyMatches } from "./serverExceptions";
import { readFreshOrSettled } from "./storage";

export function readRecords<T>(source: RecordsSource): Promise<Fetched<T>> {
  return readRecordsView<T>(source, {
    currYear: CURR_YEAR,
    read: readFreshOrSettled,
    readServer: getFilteredNoteworthyMatches,
  });
}
