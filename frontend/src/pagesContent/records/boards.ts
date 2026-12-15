// The 19 record boards (the Records interface, section 1): names, addresses, keys, board
// groups, filters and rows shown. Import-free, erasable TypeScript, tested by
// tests/records.test.mjs.

export type BoardGroup = "match" | "team" | "region";

export type RowType = "match" | "team" | "event" | "region" | "country" | "district";

// Which weeks the Week filter lists: every week and Offseason, or only All and Offseason.
export type Weeks = "every" | "offseason" | null;

// What the region filters narrow: where the event was held, the team's home, or the
// regions listed (Country and State only).
export type Region = "event" | "home" | "listed" | null;

// How many rows a board shows: 10 and Show More to 30, 10 and Show More to every row, or
// every row with no button.
export type Rows = "upTo30" | "showAll" | "all";

export type Board = {
  title: string;
  slug: string;
  key: string;
  group: BoardGroup;
  rowType: RowType;
  allTime: boolean;
  weeks: Weeks;
  region: Region;
  playoff: boolean;
  switch: "side" | "part" | null;
  // Offered only for a season with a score breakdown (boards 4 to 6).
  needsBreakdown: boolean;
  rows: Rows;
  // The value column's header on a match board, the value's name elsewhere.
  valueHeader: string;
  // The board's help panel (src/help/panels.ts).
  panel: string;
};

const match = (
  title: string,
  slug: string,
  key: string,
  valueHeader: string,
  panel: string,
  opts: { needsBreakdown?: boolean; playoff?: boolean } = {}
): Board => ({
  title,
  slug,
  key,
  group: "match",
  rowType: "match",
  allTime: false,
  weeks: "every",
  region: "event",
  playoff: opts.playoff ?? true,
  switch: null,
  needsBreakdown: opts.needsBreakdown ?? false,
  rows: "upTo30",
  valueHeader,
  panel,
});

const team = (
  title: string,
  slug: string,
  key: string,
  valueHeader: string,
  panel: string,
  opts: { allTime?: boolean; weeks?: Weeks; switch?: "side" | "part" | null } = {}
): Board => ({
  title,
  slug,
  key,
  group: "team",
  rowType: "team",
  allTime: opts.allTime ?? false,
  weeks: opts.weeks ?? null,
  region: "home",
  playoff: false,
  switch: opts.switch ?? null,
  needsBreakdown: false,
  rows: "upTo30",
  valueHeader,
  panel,
});

const region = (
  title: string,
  slug: string,
  key: string,
  rowType: RowType,
  valueHeader: string,
  panel: string,
  opts: { weeks?: Weeks; region?: Region; rows?: Rows }
): Board => ({
  title,
  slug,
  key,
  group: "region",
  rowType,
  allTime: false,
  weeks: opts.weeks ?? null,
  region: opts.region ?? null,
  playoff: false,
  switch: null,
  needsBreakdown: false,
  rows: opts.rows ?? "upTo30",
  valueHeader,
  panel,
});

// The interface's table order: the order of the tabs, the board list and the All records view.
export const BOARDS: Board[] = [
  match("Highest scores", "highest-scores", "high_score", "Score", "records.high_score"),
  match("Highest combined scores", "highest-combined-scores", "combined_score", "Combined", "records.combined_score"),
  match("Highest losing scores", "highest-losing-scores", "losing_score", "Losing Score", "records.losing_score"),
  match("Highest auto scores", "highest-auto-scores", "high_auto_score", "Auto", "records.high_auto_score", {
    needsBreakdown: true,
  }),
  match("Highest teleop scores", "highest-teleop-scores", "high_teleop_score", "Teleop", "records.high_teleop_score", {
    needsBreakdown: true,
  }),
  match("Highest endgame scores", "highest-endgame-scores", "high_endgame_score", "Endgame", "records.high_endgame_score", {
    needsBreakdown: true,
  }),
  match("Biggest upsets", "biggest-upsets", "upsets", "Chance", "records.upsets"),
  match("Biggest blowouts", "biggest-blowouts", "blowouts", "Margin", "records.blowouts"),
  match("Closest playoff finishes", "closest-playoff-finishes", "closest_playoff", "Margin", "records.closest_playoff", {
    playoff: false,
  }),
  team("Best records", "best-records", "best_records", "Win Rate", "records.best_records", {
    allTime: true,
    weeks: "offseason",
  }),
  team(
    "Win rate against expectation",
    "win-rate-against-expectation",
    "win_rate_vs_expected",
    "Gap",
    "records.win_rate_vs_expected",
    { switch: "side" }
  ),
  team("Win streaks", "win-streaks", "win_streaks", "Length", "records.win_streaks", { allTime: true }),
  team("Most matches played", "most-matches-played", "most_matches", "Matches", "records.most_matches", {
    allTime: true,
    weeks: "offseason",
  }),
  team("EPA leaders", "epa-leaders", "epa_leaders", "EPA", "records.epa_leaders", { switch: "part" }),
  team("Most improved teams", "most-improved-teams", "most_improved", "Score", "records.most_improved"),
  region(
    "Most unpredictable events",
    "most-unpredictable-events",
    "unpredictable_events",
    "event",
    "Accuracy",
    "records.unpredictable_events",
    { weeks: "every", region: "event" }
  ),
  region(
    "Best team of each region",
    "best-team-of-each-region",
    "best_team_by_region",
    "region",
    "EPA",
    "records.best_team_by_region",
    { region: "listed", rows: "showAll" }
  ),
  region("Strongest countries", "strongest-countries", "strongest_countries", "country", "Best 8", "records.strongest_countries", {
    rows: "all",
  }),
  region(
    "Districts against regionals",
    "districts-against-regionals",
    "districts_vs_regionals",
    "district",
    "Median EPA",
    "records.districts_vs_regionals",
    { rows: "all" }
  ),
];

export const GROUPS: { group: BoardGroup; label: string }[] = [
  { group: "match", label: "Match records" },
  { group: "team", label: "Team records" },
  { group: "region", label: "Event and region records" },
];

export function boardBySlug(slug: string): Board | null {
  return BOARDS.find((b) => b.slug === slug) ?? null;
}

export function boardByKey(key: string): Board | null {
  return BOARDS.find((b) => b.key === key) ?? null;
}

// Whether the season offers the board: boards 4 to 6 need a score breakdown.
export function offeredIn(board: Board, breakdown: boolean): boolean {
  return breakdown || !board.needsBreakdown;
}

// A season's score breakdown before its record file says (the file's `breakdown` field
// decides once read): none before 2016.
export function breakdownByYear(year: number): boolean {
  return year >= 2016;
}
