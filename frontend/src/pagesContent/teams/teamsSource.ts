// Which list the Teams page draws from: the season's top-100 file or the full season.
// Import-free, erasable TypeScript, tested by tests/firstView.test.mjs.
//
// The default Teams view (no query parameter other than `year`, no hash) draws from the
// top-100 file. Its full season is not inflated or parsed until an action needs it, so no
// numbers change after the page appears and a phone does no whole-season work unasked.
// Any other address draws once from the full season.

// The address the visitor arrived at.
export type TeamsView = {
  query: Record<string, string | string[] | undefined>;
  hash: string;
};

// What the visitor did since: a table action, or opening a tab (by its slug).
export type TeamsAction = "sort" | "search" | "filter" | "page" | "csv" | { tab: string };

// The tab the top 100 draws.
const TOP_TAB = "insights";

export function isDefaultTeamsView(view: TeamsView): boolean {
  if (view.hash.replace(/^#/, "") !== "") return false;
  return Object.keys(view.query).every((k) => k === "year");
}

export function needsSeason(action: TeamsAction | null): boolean {
  if (action === null) return false;
  if (typeof action === "object") return action.tab !== TOP_TAB;
  return true;
}

export function teamsSource(view: TeamsView, action: TeamsAction | null): "top" | "full" {
  return isDefaultTeamsView(view) && !needsSeason(action) ? "top" : "full";
}
