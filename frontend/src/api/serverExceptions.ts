// The only two page reads that reach the server: filtered Noteworthy and filtered
// Upcoming Matches. tests/guards.test.mjs holds this file to exactly two exports
// and keeps BACKEND_URL out of every other data module. Everything else a page
// shows is a prepared file read through storage.tsx. With no filter set, neither
// asks the server: the unfiltered views read their prepared files.
import { BACKEND_URL } from "../constants";
import { NoteworthyData, UpcomingRow } from "../types/data";
import { Fetched } from "./core/fetched";
import { noteworthyPath, upcomingPath } from "./core/serverQuery";

async function readServer<T>(suffix: string | null): Promise<Fetched<T>> {
  if (suffix === null) return { status: "missing", path: "unfiltered: read the prepared file" };
  try {
    const res = await fetch(`${BACKEND_URL}${suffix}`);
    if (res.ok) return { status: "ok", data: (await res.json()) as T };
  } catch (e) {
    // fall through to missing
  }
  return { status: "missing", path: suffix };
}

export async function getFilteredNoteworthyMatches(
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
