// The only two page reads that reach the server: a filtered match board of the Records
// page and the filtered Upcoming list of the Matches page. The first asks the server's
// filtered Noteworthy route (`/noteworthy_matches/{year}`), whose answer carries the
// Records boards under `records`. tests/guards.test.mjs holds this file to exactly two exports
// and keeps BACKEND_URL out of every other data module. Everything else a page
// shows is a prepared file read through storage.tsx. With no filter set, neither
// asks the server: the unfiltered views read their prepared files.
import { BACKEND_URL } from "../constants";
import { NoteworthyData, UpcomingRow } from "../types/data";
import { Fetched } from "./core/fetched";
import { noteworthyPath, readServerAnswer, upcomingPath } from "./core/serverQuery";

async function readServer<T>(suffix: string | null): Promise<Fetched<T>> {
  if (suffix === null) return { status: "missing", path: "unfiltered: read the prepared file" };
  return readServerAnswer<T>(fetch, `${BACKEND_URL}${suffix}`, suffix);
}

export async function getFilteredRecordMatches(
  year: number,
  f: {
    country: string | null;
    state: string | null;
    district: string | null;
    elim: string | null;
    week: number | null;
  }
): Promise<Fetched<NoteworthyData>> {
  return readServer<NoteworthyData>(noteworthyPath(year, f));
}

export async function getFilteredUpcomingMatches(
  f: {
    country: string | null;
    state: string | null;
    district: string | null;
    elim: string | null;
    minutes: string | null;
  },
  sort: string
): Promise<Fetched<UpcomingRow[]>> {
  return readServer<UpcomingRow[]>(upcomingPath(f, sort));
}
