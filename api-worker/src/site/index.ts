// The two page exceptions' answers (interfaces, section 7.5): the filtered Upcoming list
// (`/v3/site/upcoming_matches`) and the filtered match boards
// (`/v3/site/noteworthy_matches/{year}`), each the server's answer byte for byte.
//
// No board rule is written here: the pipeline gives each match its place on each board
// (`nb_<board>`, then `order_key`) and its row on each board (`board_rows`,
// backend/src/row_store/boards.py, from the one definition in src/site/records.py).
// This module chooses the scope's matches and sorts. Every body is spliced from the
// stored text, never rebuilt from columns, so numbers keep the server's form.
import type { Meta } from "../types";

export type UpcomingParams = {
  country?: string;
  state?: string;
  district?: string;
  elim?: "qual" | "elim";
  minutes: number;
  limit: number;
  metric: "predicted_time" | "max_epa" | "sum_epa" | "diff_epa" | "time";
};

export type NoteworthyParams = {
  country?: string;
  state?: string;
  district?: string;
  elim?: "qual" | "elim";
  week?: number;
};

type Answer = { status: number; body: string };
type Bound = string | number | null;

const SCORE_BOARDS = ["high_score", "combined_score", "losing_score"];
const PART_BOARDS = ["high_auto_score", "high_teleop_score", "high_endgame_score"];
const NEW_BOARDS = ["upsets", "blowouts", "closest_playoff"];
const TOP = 30;
const COMPOUND_TERMS = 5;
// The week filter's value for offseason events (src/site/records.py, OFFSEASON_WEEK).
const OFFSEASON_WEEK = 9;
const CA_HALVES = ["norcal", "socal"];
const OFFSEASON = "offseason";
const UPCOMING = "Upcoming";
// The Upcoming list starts five minutes before now; `minutes` -1 is the coming week.
const UPCOMING_FROM_S = 5 * 60;
const WEEK_MINUTES = 60 * 24 * 7;

const ELIM: Record<"qual" | "elim", number> = { qual: 0, elim: 1 };

// The event filters of both routes (src/db_duckdb/main.py `_event_filters`, and the
// same rule in src/site/records.py `event_in_scope`), on the events table as `e`.
function eventFilters(p: { country?: string; state?: string; district?: string }): [string[], Bound[]] {
  const where: string[] = [];
  const args: Bound[] = [];
  if (p.country !== undefined) {
    where.push("e.country = ?");
    args.push(p.country);
  }
  if (p.state !== undefined) {
    where.push("e.state = ?");
    args.push(p.state);
  }
  if (p.district === "regionals") {
    where.push("e.district IS NULL");
  } else if (p.district !== undefined && CA_HALVES.includes(p.district)) {
    where.push("e.district = 'ca'", "e.ca_half = ?");
    args.push(p.district);
  } else if (p.district !== undefined) {
    where.push("e.district = ?");
    args.push(p.district);
  }
  return [where, args];
}

// The sort of each metric, as the server's SQL (DuckDB: NULLs last in both directions,
// `greatest` passing over a NULL); with `predicted_time` the server gives no order and
// answers in its tables' order: the seasons as listed, each in its rows' order.
const UPCOMING_ORDER: Record<UpcomingParams["metric"], string> = {
  predicted_time: "",
  max_epa:
    "(CASE WHEN epa_red_score_pred IS NULL THEN epa_blue_score_pred WHEN epa_blue_score_pred IS NULL " +
    "THEN epa_red_score_pred ELSE max(epa_red_score_pred, epa_blue_score_pred) END) DESC NULLS LAST, ",
  sum_epa: "(epa_red_score_pred + epa_blue_score_pred) DESC NULLS LAST, ",
  diff_epa: "abs(epa_red_score_pred - epa_blue_score_pred) ASC NULLS LAST, ",
  time: "time ASC NULLS LAST, ",
};

export function answerUpcoming(sql: SqlStorage, p: UpcomingParams, meta: Meta, nowMs: number): Answer {
  const seasons = meta.upcoming_seasons;
  if (seasons === null) throw new Error("meta.upcoming_seasons is not set: no publish has been committed");
  if (seasons.length === 0) return { status: 200, body: "[]" };
  const start = Math.floor(nowMs / 1000) - UPCOMING_FROM_S;
  const minutes = p.minutes === -1 ? WEEK_MINUTES : p.minutes;
  const [eWhere, eArgs] = eventFilters(p);
  const where = ["m.year = ?", "e.year = ?", "m.status = ?", "m.predicted_time > ?", "m.predicted_time < ?", ...eWhere];
  if (p.elim !== undefined) where.push("m.elim = ?");
  const parts: string[] = [];
  const args: Bound[] = [];
  seasons.forEach((year, i) => {
    parts.push(
      `SELECT ${i} AS season, m.ord AS ord, m.body AS body, e.name AS event_name, m.time AS time, ` +
        "m.epa_red_score_pred AS epa_red_score_pred, m.epa_blue_score_pred AS epa_blue_score_pred " +
        `FROM matches m JOIN events e ON e.key = m.event WHERE ${where.join(" AND ")}`,
    );
    args.push(year, year, UPCOMING, start, start + 60 * minutes, ...eArgs);
    if (p.elim !== undefined) args.push(ELIM[p.elim]);
  });
  const query =
    `SELECT body, event_name FROM (${parts.join(" UNION ALL ")}) ` +
    `ORDER BY ${UPCOMING_ORDER[p.metric]}season, ord LIMIT ?`;
  const rows = sql.exec<{ body: string; event_name: string | null }>(query, ...args, p.limit).toArray();
  const items = rows.map((r) => `{"match":${r.body},"event_name":${JSON.stringify(r.event_name)}}`);
  return { status: 200, body: `[${items.join(",")}]` };
}

// The scope's events (src/site/records.py `event_in_scope`): offseason events only in
// the offseason week, and then alone.
function scopeEvents(year: number, p: NoteworthyParams): [string, Bound[]] {
  const where = ["e.year = ?"];
  const args: Bound[] = [year];
  if (p.week === OFFSEASON_WEEK) {
    where.push("e.type = ?");
    args.push(OFFSEASON);
  } else {
    where.push("e.type IS NOT ?");
    args.push(OFFSEASON);
    if (p.week !== undefined) {
      where.push("e.week = ?");
      args.push(p.week);
    }
  }
  const [eWhere, eArgs] = eventFilters(p);
  return [`SELECT e.key FROM events e WHERE ${[...where, ...eWhere].join(" AND ")}`, [...args, ...eArgs]];
}

type BoardRow = { board: number; k: string; body: string; rec: string | null };

// Each board's rows in its order, by board. The season's matches are read once, in the order
// they are stored (`year`'s index), into the few columns the boards sort by; each board's
// TOP is chosen from those, and only the chosen matches' bodies are read. Reading them once
// a board (nine passes), or event by event (scattered over the table), was measured many
// times slower on a season of 24,000 matches: a match row is about 6 KB, and its board
// columns lie behind its long ones.
function readBoards(sql: SqlStorage, year: number, p: NoteworthyParams, boards: string[]): BoardRow[][] {
  const [events, eventArgs] = scopeEvents(year, p);
  const columns = boards.map((b) => `m."nb_${b}" AS "nb_${b}"`).join(", ");
  const top = boards.map((board, i) => {
    // Closest playoff finishes holds playoff matches whatever the scope's comp level.
    const elim = p.elim !== undefined && board !== "closest_playoff" ? ` AND elim = ${ELIM[p.elim]}` : "";
    return (
      `SELECT * FROM (SELECT ${i} AS board, '$.${board}' AS path, rid, "nb_${board}" AS place, order_key ` +
      `FROM scope WHERE "nb_${board}" IS NOT NULL${elim} ORDER BY place, order_key LIMIT ${TOP})`
    );
  });
  // Cloudflare's SQLite takes at most five terms in one compound SELECT.
  const groups: string[] = [];
  for (let i = 0; i < top.length; i += COMPOUND_TERMS) groups.push(`SELECT * FROM (${top.slice(i, i + COMPOUND_TERMS).join(" UNION ALL ")})`);
  const rows = sql.exec<BoardRow>(
    `WITH scope AS MATERIALIZED (SELECT m.rid AS rid, m.elim AS elim, m.order_key AS order_key, ${columns} ` +
      `FROM matches m WHERE m.year = ? AND m.event IN (${events})) ` +
      "SELECT t.board AS board, m.k AS k, m.body AS body, json_extract(m.board_rows, t.path) AS rec " +
      `FROM (${groups.join(" UNION ALL ")}) AS t JOIN matches m ON m.rid = t.rid ORDER BY t.board, t.place, t.order_key`,
    year,
    ...eventArgs,
  );
  const out: BoardRow[][] = boards.map(() => []);
  for (const row of rows) out[row.board].push(row);
  return out;
}

export function answerNoteworthy(sql: SqlStorage, year: number, p: NoteworthyParams, meta: Meta): Answer {
  if (meta.breakdown_seasons === null) throw new Error("meta.breakdown_seasons is not set: no publish has been committed");
  // The part boards from 2016 (src/site/records.py `match_boards`); in `records` only
  // for a season whose record files offer them (`record_boards`).
  const all = [...SCORE_BOARDS, ...PART_BOARDS, ...NEW_BOARDS];
  const boards = all.filter((b) => year >= 2016 || !PART_BOARDS.includes(b));
  const breakdown = meta.breakdown_seasons.includes(year);
  const offered = new Set(all.filter((b) => breakdown || !PART_BOARDS.includes(b)));
  const read = readBoards(sql, year, p, boards);
  const lists: string[] = [];
  const records: string[] = [];
  boards.forEach((board, i) => {
    const rows = read[i];
    lists.push(`${JSON.stringify(board)}:[${rows.map((r) => r.body).join(",")}]`);
    if (offered.has(board)) {
      const recs = rows.map((r) => {
        if (r.rec === null) throw new Error(`match ${r.k} is on the board ${board} and has no row of it in board_rows`);
        return r.rec;
      });
      records.push(`${JSON.stringify(board)}:[${recs.join(",")}]`);
    }
  });
  return { status: 200, body: `{${lists.join(",")},"records":{${records.join(",")}}}` };
}
