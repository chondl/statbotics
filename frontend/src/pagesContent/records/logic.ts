// The Records page's pure logic: the address's parameters (the Records interface, section
// 5), the rows a board shows from its record file (section 2), Show More and the edge
// lines. Erasable TypeScript; it imports only other import-free modules, by their .ts path.
// Tested by tests/records.test.mjs.
import type { Board } from "./boards";
// @ts-ignore TS2691: the ".ts" extension lets node's test runner load this module unbundled.
import { BOARDS, breakdownByYear, offeredIn } from "./boards.ts";
// @ts-ignore TS2691: the ".ts" extension lets node's test runner load this module unbundled.
import { matchesDistrict } from "../../components/caHalf.ts";
// @ts-ignore TS2691: the ".ts" extension lets node's test runner load this module unbundled.
import { inEurope } from "../../components/europe.ts";

export type Year = number | "all";

export type Params = {
  year: Year;
  week: number | null;
  country: string | null;
  state: string | null;
  district: string | null;
  playoff: "qual" | "elim" | null;
  side: "above" | "below";
  part: string | null;
};

export type Query = { [key: string]: string | string[] | undefined };

// currYear: the current season; defaultYear: the site's selected year, used when the
// address names none (or one the site does not hold); breakdown: the season's, from its
// record file once read, null before.
// `currBreakdown`: the current season's game has its score breakdown (BREAKDOWN_YEARS).
export type ParamsContext = { currYear: number; currBreakdown: boolean; defaultYear: number; breakdown: boolean | null };

// The Week filter's Offseason.
export const OFFSEASON_WEEK = 9;
// The season with no FRC season.
const NO_SEASON = 2021;
const FIRST_YEAR = 2002;
// Rows a board holds at most (boards 17 to 19 hold every row).
const MAX_ROWS = 30;
const FIRST_ROWS = 10;

const one = (v: string | string[] | undefined): string | null =>
  typeof v === "string" && v !== "" ? v : null;

// The boards a season offers, in the interface's order.
export function boardsOf(breakdown: boolean): Board[] {
  return BOARDS.filter((b: Board) => offeredIn(b, breakdown));
}

// EPA leaders' parts for a season: none without a breakdown.
export function partsFor(year: number, breakdown: boolean): string[] {
  if (!breakdown) return [];
  const parts = ["auto", "teleop", "endgame", "rp_1", "rp_2"];
  return year >= 2025 ? [...parts, "rp_3"] : parts;
}

function parseYear(raw: string | null, board: Board | null, ctx: ParamsContext): Year {
  if (raw === "all") return board && board.allTime ? "all" : ctx.currYear;
  const y = raw !== null && /^\d{4}$/.test(raw) ? Number(raw) : NaN;
  if (y >= FIRST_YEAR && y <= ctx.currYear && y !== NO_SEASON) return y;
  return ctx.defaultYear;
}

// The parameters of an address, with what the board does not offer dropped and values
// outside a parameter's list dropped. `board` null is the All records view (year only).
export function normalize(board: Board | null, query: Query, ctx: ParamsContext): Params {
  const year = parseYear(one(query.year), board, ctx);
  const out: Params = {
    year,
    week: null,
    country: null,
    state: null,
    district: null,
    playoff: null,
    side: "above",
    part: null,
  };
  if (!board) return out;

  const week = Number(one(query.week));
  if (board.weeks !== null && year !== "all") {
    if (board.weeks === "every" && Number.isInteger(week) && week >= 1 && week <= OFFSEASON_WEEK) out.week = week;
    if (board.weeks === "offseason" && week === OFFSEASON_WEEK) out.week = week;
  }
  if (board.region !== null) {
    out.country = one(query.country);
    out.state = one(query.state);
    if (board.region !== "listed") out.district = one(query.district);
  }
  const playoff = one(query.playoff);
  if (board.playoff && (playoff === "qual" || playoff === "elim")) out.playoff = playoff;
  if (board.switch === "side" && one(query.side) === "below") out.side = "below";
  if (board.switch === "part" && year !== "all") {
    const breakdown = ctx.breakdown === null ? breakdownByYear(year, ctx) : ctx.breakdown;
    const parts = partsFor(year, breakdown);
    const part = one(query.part);
    out.part = parts.length === 0 ? null : part !== null && parts.includes(part) ? part : "auto";
  }
  return out;
}

// The address's query: `year` always, the rest only when not the default, in the
// interface's order.
export function queryString(board: Board | null, p: Params): string {
  const pairs: [string, string | number | null][] = [["year", p.year]];
  if (board) {
    pairs.push(
      ["week", p.week],
      ["country", p.country],
      ["state", p.state],
      ["district", p.district],
      ["playoff", p.playoff],
      ["side", p.side === "below" ? "below" : null],
      ["part", p.part !== null && p.part !== "auto" ? p.part : null]
    );
  }
  return pairs
    .filter(([, v]) => v !== null)
    .map(([k, v]) => `${k}=${encodeURIComponent(String(v))}`)
    .join("&");
}

function asQuery(p: Params): Query {
  const q: Query = { year: String(p.year) };
  for (const k of ["week", "country", "state", "district", "playoff", "part"] as const) {
    if (p[k] !== null) q[k] = String(p[k]);
  }
  q.side = p.side;
  return q;
}

// A board's address. With ctx, the parameters are first fitted to the board (moving from
// one board to another drops what the target does not offer).
export function hrefFor(board: Board | null, p: Params, ctx?: ParamsContext): string {
  const fitted = ctx ? normalize(board, asQuery(p), { ...ctx, breakdown: null }) : p;
  const path = board ? `/records/${board.slug}` : "/records";
  return `${path}?${queryString(board, fitted)}`;
}

// The view of a board a file keeps under one key (section 2's variants).
export function variantOf(board: Board, p: Params, breakdown: boolean): string {
  switch (board.key) {
    case "best_records":
    case "most_matches":
    case "unpredictable_events":
      return p.week === OFFSEASON_WEEK ? "offseason" : "all";
    case "win_rate_vs_expected":
      return p.side;
    case "epa_leaders":
      return breakdown && p.part !== null ? p.part : "total";
    default:
      return "all";
  }
}

// A filter chosen in the filter row. A country clears state and district; a state clears
// the district; a district clears country and state (as the site's other filter rows do).
export function applyFilter(p: Params, key: string, value: string | number): Params {
  const v = value === "" ? null : String(value);
  switch (key) {
    case "week":
      return { ...p, week: v === null ? null : Number(v) };
    case "playoff":
      return { ...p, playoff: v === "qual" || v === "elim" ? v : null };
    case "country":
      return { ...p, country: v, state: null, district: null };
    case "state":
      return { ...p, state: v, district: null };
    case "district":
      return { ...p, district: v, country: v === null ? p.country : null, state: v === null ? p.state : null };
    case "side":
      return { ...p, side: v === "below" ? "below" : "above" };
    case "part":
      return { ...p, part: v };
    default:
      throw new Error(`no Records filter ${key}`);
  }
}

type Located = {
  country?: string | null;
  state?: string | null;
  district?: string | null;
  ca_half?: string | null;
};

// Whether a row's place (an event's, or a team's home) is in the chosen region.
export function inRegion(row: Located, p: Params): boolean {
  if (p.country !== null) {
    if (p.country === "Europe" ? !inEurope(row.country) : row.country !== p.country) return false;
  }
  if (p.state !== null && row.state !== p.state) return false;
  if (p.district !== null && !matchesDistrict(row, p.district)) return false;
  return true;
}

type TeamsFile<R> = {
  teams: R[];
  orders: { [board: string]: { [variant: string]: number[] } };
  counts: { [board: string]: { [variant: string]: number } };
};

export function hasRegion(p: Params): boolean {
  return p.country !== null || p.state !== null || p.district !== null;
}

// A team board's rows, from either file of its pair: its ranking for the variant, narrowed
// by the team's home when a region is set (then the file holds every qualifying team), the
// first 30. `qualifying`: the variant's qualifying teams (`counts`); `total`: the teams the
// board lists, `qualifying` with no region, the narrowed count with one.
export function teamBoardRows<R extends { team: number } & Located>(
  file: TeamsFile<R>,
  board: Board,
  variant: string,
  p: Params
): { rows: R[]; total: number; qualifying: number } {
  const order = file.orders[board.key]?.[variant];
  if (!Array.isArray(order)) throw new Error(`records: no ranking ${board.key}.${variant} in the file`);
  const qualifying = file.counts[board.key]?.[variant];
  if (typeof qualifying !== "number") throw new Error(`records: no count ${board.key}.${variant} in the file`);
  const byTeam = new Map(file.teams.map((r) => [r.team, r]));
  const rows = order.map((n) => {
    const row = byTeam.get(n);
    if (!row) throw new Error(`records: ${board.key}.${variant} names team ${n}, which the file does not hold`);
    return row;
  });
  if (!hasRegion(p)) return { rows: rows.slice(0, MAX_ROWS), total: qualifying, qualifying };
  const narrowed = rows.filter((r) => inRegion(r, p));
  return { rows: narrowed.slice(0, MAX_ROWS), total: narrowed.length, qualifying };
}

type RegionsFile = { boards: { [board: string]: { [variant: string]: unknown[] } } };

// An event or region board's rows from the file: Most unpredictable events narrowed by
// week and the event's place (first 30), Best team of each region by Country and State
// (every region), the other two whole.
export function eventBoardRows<R>(file: RegionsFile, board: Board, variant: string, p: Params): { rows: R[]; total: number } {
  const all = file.boards[board.key]?.[variant];
  if (!Array.isArray(all)) throw new Error(`records: no board ${board.key}.${variant} in the file`);
  let rows = all as (R & Located & { week?: number })[];
  if (board.key === "unpredictable_events") {
    rows = rows.filter((r) => (p.week === null || p.week === OFFSEASON_WEEK || r.week === p.week) && inRegion(r, p));
    rows = rows.slice(0, MAX_ROWS);
  } else if (board.region === "listed") {
    rows = rows.filter((r) => inRegion(r, p));
  }
  return { rows, total: rows.length };
}

// Show More appears only when a board that has it holds more than 10 rows.
export function showMoreOffered(board: Board, total: number): boolean {
  return board.rows !== "all" && total > FIRST_ROWS;
}

export function visibleCount(board: Board, total: number, more: boolean): number {
  if (board.rows === "all" || more) return total;
  return Math.min(FIRST_ROWS, total);
}

const count = (n: number) => String(n).replace(/\B(?=(\d{3})+(?!\d))/g, ",");

export function showingLine(shown: number, total: number): string {
  return `Showing ${count(shown)} of ${count(total)}.`;
}

// A match board's value box: the green box, with the text in the colour of the side that
// holds the value (`value_side`), else the box's own green. One text colour, so the
// stylesheet's order never decides it.
export function matchValueClass(side: "red" | "blue" | null): string {
  const text = side === "red" ? "text-red-500" : side === "blue" ? "text-blue-600" : "text-green-800";
  return `bg-green-100 ${text}`;
}

// The line a board or card shows in place of rows: no matches played yet in the season,
// or (a team board) no team at the board's minimum. Null when the board draws its rows,
// an empty table included.
export function edgeLine(
  file: { played: boolean },
  board: Board,
  qualifying: number,
  year: Year
): string | null {
  const inYear = year === "all" ? "" : ` in ${year}`;
  if (!file.played) return `No matches played yet${inYear}`;
  if (board.key === "most_improved" && qualifying === 0) {
    // Teams can have their 12 matches with none ranked: a season with no earlier one to
    // start from (2002).
    return `No team is ranked${inYear} yet: Most improved teams needs 12 matches and an earlier season to start from.`;
  }
  if (board.group === "team" && qualifying === 0) {
    const minimum = year === "all" && board.key === "best_records" ? 100 : 12;
    return `No team has played ${minimum} matches yet${inYear}`;
  }
  return null;
}

const fixed = (v: number | null | undefined, digits: number): string =>
  typeof v === "number" ? v.toFixed(digits) : "–";
export const signed = (v: number | null | undefined, digits: number): string =>
  typeof v === "number" ? `${v > 0 ? "+" : ""}${v.toFixed(digits)}` : "–";
const percent = (v: number | null | undefined): string => (typeof v === "number" ? `${v.toFixed(1)}%` : "–");

// The board's value of a row, as the green box shows it.
export function valueText(board: Board, row: any, variant: string): string {
  const off = variant === "offseason";
  switch (board.key) {
    case "upsets":
      return percent(row.value);
    case "best_records":
      return percent(off ? row.off?.win_rate : row.win_rate);
    case "win_rate_vs_expected":
      return signed(row.gap, 1);
    case "win_streaks":
      return String(row.streak);
    case "most_matches":
      return String(off ? row.off?.matches : row.matches);
    case "epa_leaders":
      if (variant === "total") return fixed(row.epa, 1);
      return fixed(row.parts?.[variant], variant.startsWith("rp_") ? 2 : 1);
    case "most_improved":
      return signed(row.improved?.score, 2);
    case "unpredictable_events":
      return percent(row.accuracy);
    case "best_team_by_region":
      return fixed(row.epa, 1);
    case "strongest_countries":
      return fixed(row.best8, 1);
    case "districts_vs_regionals":
      return fixed(row.median, 1);
    default:
      return String(row.value);
  }
}

// A record as the site writes it: "15-0-0".
export function recordText(r: { w: number; l: number; t: number }): string {
  return `${r.w}-${r.l}-${r.t}`;
}

// An event's name from a record file's `event_names`, which covers every event key its
// rows name: a key it lacks is the writer's fault, and an error, not a key shown as a name.
export function eventNameOf(names: { [key: string]: string }, key: string): string {
  const name = names[key];
  if (typeof name !== "string") throw new Error(`records: event_names lacks ${key}`);
  return name;
}

// A win streak's events: "A to B", or "A" when it stayed at one event.
export function streakSpan(names: { [key: string]: string }, r: { streak_first_event: string; streak_last_event: string }): string {
  const first = eventNameOf(names, r.streak_first_event);
  const last = eventNameOf(names, r.streak_last_event);
  return first === last ? first : `${first} to ${last}`;
}

// One end of a win streak, as its First Match or Last Match cell shows it: the match's
// page, the event's name, and the match's name under it.
export type StreakRow = {
  streak_first: string;
  streak_first_name: string;
  streak_first_event: string;
  streak_last: string;
  streak_last_name: string;
  streak_last_event: string;
};
export function streakEnd(
  names: { [key: string]: string },
  r: StreakRow,
  end: "first" | "last"
): { href: string; event: string; match: string } {
  const [key, match, event] =
    end === "first"
      ? [r.streak_first, r.streak_first_name, r.streak_first_event]
      : [r.streak_last, r.streak_last_name, r.streak_last_event];
  return { href: `/match/${key}`, event: eventNameOf(names, event), match };
}

// "4 events", "1 event".
export function eventCount(n: number): string {
  return `${n} ${n === 1 ? "event" : "events"}`;
}

// "Week 3", or "Offseason".
export function weekLabel(week: number): string {
  return week === OFFSEASON_WEEK ? "Offseason" : `Week ${week}`;
}
