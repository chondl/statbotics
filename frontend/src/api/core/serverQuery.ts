// The server paths of the two server exceptions (src/api/serverExceptions.ts), or null
// when no filter is set: an unfiltered read goes to the prepared files, never the server.
// Import-free, erasable TypeScript.
import type { Fetched } from "./fetched";

type Filters = { [key: string]: string | number | null | undefined };

function filterQuery(f: Filters): string[] {
  return Object.keys(f)
    .filter((k) => f[k] !== null && f[k] !== undefined && f[k] !== "")
    .map((k) => `${k}=${encodeURIComponent(String(f[k]))}`);
}

export function noteworthyPath(
  year: number,
  f: { country: string | null; state: string | null; district: string | null; elim: string | null; week: number | null }
): string | null {
  const params = filterQuery({
    country: f.country,
    state: f.state,
    district: f.district,
    elim: f.elim,
    week: f.week,
  });
  if (!params.length) return null;
  return `/noteworthy_matches/${encodeURIComponent(String(year))}?${params.join("&")}`;
}

export function upcomingPath(
  f: { country: string | null; state: string | null; district: string | null; elim: string | null; minutes: string | null },
  sort: string
): string | null {
  const params = filterQuery({
    minutes: f.minutes,
    country: f.country,
    state: f.state,
    district: f.district,
    elim: f.elim,
  });
  if (!params.length) return null;
  return `/upcoming_matches?limit=20&metric=${encodeURIComponent(sort)}&${params.join("&")}`;
}

type ServerAnswer = { ok: boolean; status: number; json(): Promise<unknown> };

// The server's answer to a filtered tab. D9: when the server cannot be reached, answers an
// error or answers unreadably, the tab is missing and shows the status line (with the
// answer's status, null when none arrived), never an empty list.
export async function readServerAnswer<T>(
  get: (url: string) => Promise<ServerAnswer>,
  url: string,
  path: string
): Promise<Fetched<T>> {
  let httpStatus: number | null = null;
  try {
    const res = await get(url);
    httpStatus = res.status;
    if (res.ok) return { status: "ok", data: (await res.json()) as T };
  } catch (e) {
    // The status line shows (D9).
  }
  return { status: "missing", path, httpStatus };
}
