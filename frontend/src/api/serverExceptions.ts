// The only two page reads that reach the server: filtered Noteworthy and filtered
// Upcoming Matches. tests/guards.test.mjs holds this file to exactly two exports
// and keeps BACKEND_URL out of every other data module. Everything else a page
// shows is a prepared file read through storage.tsx.
import { BACKEND_URL } from "../constants";
import { NoteworthyData, UpcomingRow } from "../types/data";
import { Fetched } from "./core/fetched";

function filterQuery(f: { [key: string]: string | number | null | undefined }): string[] {
  return Object.keys(f)
    .filter((k) => f[k] !== null && f[k] !== undefined && f[k] !== "")
    .map((k) => `${k}=${encodeURIComponent(String(f[k]))}`);
}

async function readServer<T>(suffix: string): Promise<Fetched<T>> {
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
  const params = filterQuery({
    country: f.country,
    state: f.state,
    district: f.district,
    elim: f.elim,
    week: f.week,
  });
  const suffix = `/noteworthy_matches/${year}${params.length ? `?${params.join("&")}` : ""}`;
  return readServer<NoteworthyData>(suffix);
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
  const params = filterQuery({
    minutes: f.minutes,
    country: f.country,
    state: f.state,
    district: f.district,
    elim: f.elim,
  });
  const suffix = `/upcoming_matches?limit=20&metric=${sort}${
    params.length ? `&${params.join("&")}` : ""
  }`;
  return readServer<UpcomingRow[]>(suffix);
}
