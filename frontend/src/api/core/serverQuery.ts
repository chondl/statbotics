// The server paths of the two server exceptions (src/api/serverExceptions.ts), or null
// when no filter is set: an unfiltered read goes to the prepared files, never the server.
// Import-free, erasable TypeScript.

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
