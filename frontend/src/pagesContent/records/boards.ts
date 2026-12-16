// The 19 record boards (the Records interface, section 1): names, addresses, keys, board
// groups, filters and rows shown, and each board's help panel. Import-free, erasable
// TypeScript, tested by tests/records.test.mjs.
import type { RecordsPanelKey } from "../../help/panels";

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
  // The board's help panel (src/help/panels.ts), placed by the board's title line.
  panel: RecordsPanelKey;
};

type Given = Pick<Board, "title" | "slug" | "key" | "valueHeader" | "panel"> & Partial<Board>;

const match = (b: Given): Board => ({
  group: "match",
  rowType: "match",
  allTime: false,
  weeks: "every",
  region: "event",
  playoff: true,
  switch: null,
  needsBreakdown: false,
  rows: "upTo30",
  ...b,
});

const team = (b: Given): Board => ({
  group: "team",
  rowType: "team",
  allTime: false,
  weeks: null,
  region: "home",
  playoff: false,
  switch: null,
  needsBreakdown: false,
  rows: "upTo30",
  ...b,
});

const region = (b: Given & Pick<Board, "rowType">): Board => ({
  group: "region",
  allTime: false,
  weeks: null,
  region: null,
  playoff: false,
  switch: null,
  needsBreakdown: false,
  rows: "upTo30",
  ...b,
});

// The interface's table order: the order of the tabs, the board list and the All records view.
export const BOARDS: Board[] = [
  match({ title: "Highest scores", slug: "highest-scores", key: "high_score", valueHeader: "Score", panel: "records.high_score" }),
  match({
    title: "Highest combined scores",
    slug: "highest-combined-scores",
    key: "combined_score",
    valueHeader: "Combined",
    panel: "records.combined_score",
  }),
  match({
    title: "Highest losing scores",
    slug: "highest-losing-scores",
    key: "losing_score",
    valueHeader: "Losing Score",
    panel: "records.losing_score",
  }),
  match({
    title: "Highest auto scores",
    slug: "highest-auto-scores",
    key: "high_auto_score",
    valueHeader: "Auto",
    panel: "records.high_auto_score",
    needsBreakdown: true,
  }),
  match({
    title: "Highest teleop scores",
    slug: "highest-teleop-scores",
    key: "high_teleop_score",
    valueHeader: "Teleop",
    panel: "records.high_teleop_score",
    needsBreakdown: true,
  }),
  match({
    title: "Highest endgame scores",
    slug: "highest-endgame-scores",
    key: "high_endgame_score",
    valueHeader: "Endgame",
    panel: "records.high_endgame_score",
    needsBreakdown: true,
  }),
  match({ title: "Biggest upsets", slug: "biggest-upsets", key: "upsets", valueHeader: "Chance", panel: "records.upsets" }),
  match({ title: "Biggest blowouts", slug: "biggest-blowouts", key: "blowouts", valueHeader: "Margin", panel: "records.blowouts" }),
  match({
    title: "Closest playoff finishes",
    slug: "closest-playoff-finishes",
    key: "closest_playoff",
    valueHeader: "Margin",
    panel: "records.closest_playoff",
    playoff: false,
  }),
  team({
    title: "Best records",
    slug: "best-records",
    key: "best_records",
    valueHeader: "Win Rate",
    panel: "records.best_records",
    allTime: true,
    weeks: "offseason",
  }),
  team({
    title: "Win rate against expectation",
    slug: "win-rate-against-expectation",
    key: "win_rate_vs_expected",
    valueHeader: "Gap",
    panel: "records.win_rate_vs_expected",
    switch: "side",
  }),
  team({
    title: "Win streaks",
    slug: "win-streaks",
    key: "win_streaks",
    valueHeader: "Length",
    panel: "records.win_streaks",
    allTime: true,
  }),
  team({
    title: "Most matches played",
    slug: "most-matches-played",
    key: "most_matches",
    valueHeader: "Matches",
    panel: "records.most_matches",
    allTime: true,
    weeks: "offseason",
  }),
  team({ title: "EPA leaders", slug: "epa-leaders", key: "epa_leaders", valueHeader: "EPA", panel: "records.epa_leaders", switch: "part" }),
  team({
    title: "Most improved teams",
    slug: "most-improved-teams",
    key: "most_improved",
    valueHeader: "Score",
    panel: "records.most_improved",
  }),
  region({
    title: "Most unpredictable events",
    slug: "most-unpredictable-events",
    key: "unpredictable_events",
    rowType: "event",
    valueHeader: "Accuracy",
    panel: "records.unpredictable_events",
    weeks: "every",
    region: "event",
  }),
  region({
    title: "Best team of each region",
    slug: "best-team-of-each-region",
    key: "best_team_by_region",
    rowType: "region",
    valueHeader: "EPA",
    panel: "records.best_team_by_region",
    region: "listed",
    rows: "showAll",
  }),
  region({
    title: "Strongest countries",
    slug: "strongest-countries",
    key: "strongest_countries",
    rowType: "country",
    valueHeader: "Best 8",
    panel: "records.strongest_countries",
    rows: "all",
  }),
  region({
    title: "Districts against regionals",
    slug: "districts-against-regionals",
    key: "districts_vs_regionals",
    rowType: "district",
    valueHeader: "Median EPA",
    panel: "records.districts_vs_regionals",
    rows: "all",
  }),
];

export const GROUPS: { group: BoardGroup; label: string }[] = [
  { group: "match", label: "Match records" },
  { group: "team", label: "Team records" },
  { group: "region", label: "Event and region records" },
];

export function boardBySlug(slug: string): Board | null {
  return BOARDS.find((b) => b.slug === slug) ?? null;
}

// Whether the season offers the board: boards 4 to 6 need a score breakdown.
export function offeredIn(board: Board, breakdown: boolean): boolean {
  return breakdown || !board.needsBreakdown;
}

// A season's score breakdown before its record file says (the file's `breakdown` field
// decides once read): none before 2016, and the current season's only once its game's
// breakdown is known (`currBreakdown`: the season is in BREAKDOWN_YEARS), so no board
// appears and then goes when the file answers.
export function breakdownByYear(year: number, curr: { currYear: number; currBreakdown: boolean }): boolean {
  if (year === curr.currYear) return curr.currBreakdown;
  return year >= 2016;
}
