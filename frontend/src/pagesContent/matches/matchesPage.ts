// R4.8a: what the Matches page shows in place of its Upcoming list. Whether a match is
// scheduled is decided from the prepared file the page already reads (the unfiltered list),
// with no other request. Import-free, erasable TypeScript, tested by
// tests/matchesPage.test.mjs.

export type MatchesView = "loading" | "list" | "none-scheduled" | "none-fit";

export function matchesView(s: { loading: boolean; filtered: boolean; count: number }): MatchesView {
  if (s.loading) return "loading";
  if (s.count > 0) return "list";
  return s.filtered ? "none-fit" : "none-scheduled";
}

// The box when no match is scheduled: the bold lead, then the rest, whose last words
// "Records page" are a link to /records, then a full stop.
export const NONE_SCHEDULED_LEAD = "No matches are scheduled right now.";
export const NONE_SCHEDULED_REST =
  " During the season this page lists the next matches across all events, with predicted scores and each match's favorite. Past seasons' records are on the ";
export const NONE_SCHEDULED_LINK = "Records page";

export const NONE_FIT_TEXT = "No matches fit these filters.";
