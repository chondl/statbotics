// A listed team that has not played a match: its team/{n} holds no season (the writer
// gives every listed team one, empty until its first season). Import-free, erasable
// TypeScript, tested by tests/neverPlayed.test.mjs.

type TeamRead =
  | { status: "ok"; data: { team_years: unknown[] } }
  | { status: "missing" | "not_found" };

export function neverPlayed(team: TeamRead): boolean {
  return team.status === "ok" && team.data.team_years.length === 0;
}

// `team` as the page shows the number (formatTeamNumber).
export function neverPlayedLine(team: string): string {
  return `Team ${team} has not played a match yet.`;
}

export function homeLine(team: {
  city?: string | null;
  state?: string | null;
  country?: string | null;
}): string {
  return [team.city, team.state, team.country].filter((part) => !!part).join(", ");
}
