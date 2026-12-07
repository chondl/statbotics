// Options for the navbar's team and event search. No imports, erasable TS
// only, so node:test can load it (tests/searchOptions.test.mjs).

export type SearchOption = { value: string; label: string };

type TeamEntry = { team: string; name: string; active: boolean };
type EventEntry = { key: string; name: string };

// A list may be missing: the fetch returns undefined when both the bucket and
// the backend fail, and that must leave search empty rather than crash the
// page. The inputs are React state, so they are copied before sorting.
export function buildSearchOptions(
  teams: TeamEntry[] | null | undefined,
  events: EventEntry[] | null | undefined,
  formatTeam: (team: string) => string
): SearchOption[] {
  const teamOptions = (teams ?? [])
    .filter((team) => team.active)
    .sort((a, b) => parseInt(a.team) - parseInt(b.team))
    .map((team) => ({
      value: `/team/${team.team}`,
      label: `${formatTeam(team.team)} | ${team.name}`,
    }));

  const eventOptions = [...(events ?? [])]
    .sort((a, b) => parseInt(b.key.slice(0, 4)) - parseInt(a.key.slice(0, 4)))
    .map((event) => ({
      value: `/event/${event.key}`,
      label: `${event.key.slice(0, 4)} ${event.name}`,
    }));

  return [...teamOptions, ...eventOptions];
}
