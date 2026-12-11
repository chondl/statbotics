// STUB made by FE-4 so the home page builds before FE-2's file lands (contract 5.4).
// FE-2 owns this file: at merge, take FE-2's version.
import type { APIMatch } from "../types/api";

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

export function toMatchRowData(m: APIMatch): MatchRowData {
  const done = m.status === "Completed";
  return {
    key: m.key,
    name: m.display_name || m.match_name,
    red: (m.alliances?.red?.team_keys ?? []) as number[],
    blue: (m.alliances?.blue?.team_keys ?? []) as number[],
    red_alliance: m.red_alliance ?? null,
    blue_alliance: m.blue_alliance ?? null,
    red_score: done ? m.result?.red_score ?? null : null,
    blue_score: done ? m.result?.blue_score ?? null : null,
    winner: done ? ((m.result?.winner as MatchRowData["winner"]) ?? null) : null,
    pred_winner: (m.pred?.winner as MatchRowData["pred_winner"]) ?? null,
    red_win_prob: m.pred?.red_win_prob ?? null,
    red_score_pred: m.pred?.red_score ?? null,
    blue_score_pred: m.pred?.blue_score ?? null,
    time: m.time,
    predicted_time: m.predicted_time ?? null,
    status: m.status,
  };
}

export function winCell(
  row: MatchRowData,
  perspectiveTeam: number | null
): { text: string; color: "white" | "green" | "red"; mark: "check" | "cross" | null } {
  const p = row.red_win_prob ?? 0.5;
  const favRed = row.pred_winner ? row.pred_winner === "red" : p >= 0.5;
  const pct = Math.round(100 * (favRed ? p : 1 - p));
  const text = `${favRed ? "Red" : "Blue"} ${pct}%`;
  if (row.winner === null) return { text, color: "white", mark: null };
  const right = row.winner === (favRed ? "red" : "blue");
  return { text, color: right ? "green" : "red", mark: right ? "check" : "cross" };
}
