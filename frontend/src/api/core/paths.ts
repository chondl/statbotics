// The logical path of every prepared file a fetcher reads, and the pure choices
// the fetchers make over what they read. tests/fetchers.test.mjs checks every path
// here against backend/tests/data/prepared_files.json.
// Import-free, erasable TypeScript.

export const UPCOMING_SORTS = ["predicted_time", "max_epa", "sum_epa", "diff_epa"] as const;

export const paths = {
  teamsAll: () => "teams/all",
  eventsAll: () => "events/all",
  teamToEvents: () => "team_to_events",
  upcoming: (sort: string) => `upcoming_matches.limit=20.metric=${sort}`,
  yearEvents: (year: number) => `events/${year}`,
  // The top-100 file exists for the current season only.
  yearTeamYears: (year: number, limit: number | undefined, currYear: number) =>
    limit === 100 && year === currYear
      ? `team_years/${year}.limit=100.metric=epa`
      : `team_years/${year}`,
  event: (key: string) => `event/${key}`,
  noteworthy: (year: number) => `noteworthy_matches/${year}`,
  team: (team: number) => `team/${team}`,
  teamYear: (team: number, year: number) => `team/${team}/${year}`,
};

// The event a match key belongs to ("2026casj_qm3" -> "2026casj").
export function eventKeyOfMatch(key: string): string {
  return key.split("_")[0];
}

type EventFileLike<M, TM> = {
  year: unknown;
  event: unknown;
  team_events: unknown;
  matches: M[];
  team_matches: TM[];
};

// A match from its event's file; "not_found" when the event file lacks it.
export function matchFromEvent<M extends { key: string }, TM extends { match: string }>(
  eventData: EventFileLike<M, TM>,
  key: string
):
  | {
      status: "ok";
      data: { year: unknown; event: unknown; team_events: unknown; match: M; team_matches: TM[] };
    }
  | { status: "not_found" } {
  const match = eventData.matches.find((m) => m.key === key);
  if (!match) return { status: "not_found" };
  return {
    status: "ok",
    data: {
      year: eventData.year,
      event: eventData.event,
      team_events: eventData.team_events,
      match,
      team_matches: eventData.team_matches.filter((tm) => tm.match === key),
    },
  };
}

// Whether team/{team}'s team_years has an entry for the year.
export function hasTeamYear(teamData: { team_years?: { year: number }[] }, year: number): boolean {
  return (teamData.team_years ?? []).some((ty) => ty.year === year);
}

// The current season has no team/{team}/{year} file: its page is built from
// team/{team}, team_years/{year}, team_to_events and the team's event files.
export function teamYearIsBuilt(year: number, currYear: number): boolean {
  return year === currYear;
}
