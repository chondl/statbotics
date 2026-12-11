// The row every match table draws, shared with the home page's live file (contract 5.4).
// Erasable TypeScript: type imports, and one import of another import-free module by its
// ".ts" path so that `node --test` and the site's build both resolve it.

import type { APIMatch } from "../types/api";
// @ts-ignore TS2691: the ".ts" extension lets node's test runner load this module unbundled.
import { matchLabel } from "./matchNames.ts";

export type MatchRowData = {
  key: string;
  name: string;
  red: number[];
  blue: number[];
  red_alliance: string | null;
  blue_alliance: string | null;
  red_score: number | null;
  blue_score: number | null;
  winner: "red" | "blue" | "tie" | null;
  pred_winner: "red" | "blue" | null;
  red_win_prob: number | null;
  red_score_pred: number | null;
  blue_score_pred: number | null;
  time: number;
  predicted_time: number | null;
  status: string;
};

const num = (v: unknown): number | null => (typeof v === "number" && !isNaN(v) ? v : null);

export function toMatchRowData(m: APIMatch): MatchRowData {
  const played = m.status === "Completed";
  const winner = played ? m.result?.winner : null;
  const predWinner = m.pred?.winner;
  return {
    key: m.key,
    name: matchLabel(m),
    red: m.alliances?.red?.team_keys ?? [],
    blue: m.alliances?.blue?.team_keys ?? [],
    red_alliance: m.red_alliance ?? null,
    blue_alliance: m.blue_alliance ?? null,
    red_score: played ? num(m.result?.red_score) : null,
    blue_score: played ? num(m.result?.blue_score) : null,
    winner: winner === "red" || winner === "blue" || winner === "tie" ? winner : null,
    pred_winner: predWinner === "red" || predWinner === "blue" ? predWinner : null,
    red_win_prob: num(m.pred?.red_win_prob),
    red_score_pred: num(m.pred?.red_score),
    blue_score_pred: num(m.pred?.blue_score),
    time: m.time,
    predicted_time: m.predicted_time ?? null,
    status: m.status,
  };
}

export type WinPrediction = {
  label: string; // "Red", "Blue", "Win", "Lose"
  pct: number; // whole percent
  color: "white" | "green" | "red";
  // What the color says, in words, for a screen reader and on hover; null before play.
  // The cell itself is color only: the row already shows who won in bold.
  outcome: string | null;
};

// The win prediction cell. On a team page in the Team perspective (`perspectiveTeam` set and
// in the match): the team's own chance, green when its alliance won. Everywhere else: the
// favorite and its chance, green when the favorite won. Ties are red; white before play.
export function winPrediction(row: MatchRowData, perspectiveTeam: number | null): WinPrediction {
  const p = Math.round((row.red_win_prob ?? 0.5) * 100);
  const favPct = p > 50 ? p : 100 - p;
  const fav = row.pred_winner ?? (p >= 50 ? "red" : "blue");
  const side =
    perspectiveTeam && row.red.includes(perspectiveTeam)
      ? "red"
      : perspectiveTeam && row.blue.includes(perspectiveTeam)
      ? "blue"
      : null;

  let label: string;
  let pct: number;
  let won: boolean | null;
  if (side) {
    label = fav === side ? "Win" : "Lose";
    pct = fav === side ? favPct : 100 - favPct;
    won = row.winner === null ? null : row.winner === side;
  } else {
    label = fav === "red" ? "Red" : "Blue";
    pct = favPct;
    won = row.winner === null ? null : row.winner === fav;
  }
  if (won === null) return { label, pct, color: "white", outcome: null };
  const outcome = side
    ? won
      ? "the team's alliance won"
      : "the team's alliance lost or tied"
    : won
    ? "the favorite won"
    : "the favorite lost or tied";
  return { label, pct, color: won ? "green" : "red", outcome };
}

export function winCell(
  row: MatchRowData,
  perspectiveTeam: number | null
): { text: string; color: "white" | "green" | "red"; title: string } {
  const w = winPrediction(row, perspectiveTeam);
  return { text: `${w.label} ${w.pct}%`, color: w.color, title: winTitle(w) };
}

// The width in px of the slot that holds a score's ranking point dots in a match table:
// as wide as the most dots the season awards, so every score in a column ends on one
// line. No slot before 2016, when no dots are drawn.
export function dotSlotWidth(year: number): number {
  if (year >= 2025) return 15;
  if (year >= 2016) return 10;
  return 0;
}

// Whether a season record has any match in it; "0-0-0" is not shown.
export function hasSeasonRecord(
  record: { wins?: number | null; losses?: number | null; ties?: number | null } | null | undefined
): boolean {
  return (record?.wins ?? 0) + (record?.losses ?? 0) + (record?.ties ?? 0) > 0;
}

// The Win Pred cell in words: "Red 84%: the favorite lost or tied".
export function winTitle(w: WinPrediction): string {
  const text = `${w.label} ${w.pct}%`;
  return w.outcome ? `${text}: ${w.outcome}` : text;
}
