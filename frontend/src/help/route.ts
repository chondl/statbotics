// Which season a help panel describes, from the page's address. Import-free, erasable
// TypeScript.
//   /event/2026cancmp, /match/2026cancmp_qm25  -> 2026 (the key's year)
//   /team/254/2026                              -> 2026
//   anything else (Teams, Events, Matches, a team's Summary, Compare, home) -> fallback,
//   the year the page has chosen, or the current season.
export function helpYear(pathname: string, fallback: number): number {
  const path = (pathname || "").split(/[?#]/)[0];
  let m = path.match(/^\/(?:event|match)\/(\d{4})[a-z0-9_]/i);
  if (m) return Number(m[1]);
  m = path.match(/^\/team\/\d+\/(\d{4})\/?$/);
  if (m) return Number(m[1]);
  return fallback;
}

// "Before Week 1": the current season with no team-year that has played a match.
export function isBeforeWeek1(
  teamYears: { record?: { wins?: number; losses?: number; ties?: number; count?: number } }[] | null
): boolean {
  if (!teamYears || teamYears.length === 0) return false;
  return teamYears.every((ty) => {
    const r = ty.record;
    if (!r) return true;
    const count = typeof r.count === "number" ? r.count : (r.wins ?? 0) + (r.losses ?? 0) + (r.ties ?? 0);
    return count === 0;
  });
}
