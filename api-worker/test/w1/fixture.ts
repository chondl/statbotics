// A handful of hand-made rows of every table, loaded through the publish protocol. Each
// row's stored answer is a small JSON object naming the row, so a test reads which rows
// an answer holds and in what order.
import type { UpsertRow } from "../../src/types";
import { row } from "./helpers";

const body = (k: string) => JSON.stringify({ k });

const seasonal = (table: string, year: number, k: string, cols: Record<string, string | number | null>) =>
  row(table, k, `${String(year).padStart(4, "0")}\t${k}`, { year, ...cols }, body(k));

export const YEARS: UpsertRow[] = [
  row("year", "2025", "2025\t2025", { year: 2025, cols: JSON.stringify({ score_mean: 80.5, epa_max: 90 }) }, body("2025")),
  row("year", "2026", "2026\t2026", { year: 2026, cols: JSON.stringify({ score_mean: 101.5, epa_max: null }) }, body("2026")),
  row("year", "2019", "2019\t2019", { year: 2019, cols: JSON.stringify({ score_mean: 70, epa_max: 95 }) }, body("2019")),
];

export const TEAMS: UpsertRow[] = [
  row("teams", "254", "254", { team: 254, country: "USA", state: "CA", district: "ca", ca_half: "norcal", active: 1, norm_epa: 2100 }, body("254")),
  row("teams", "1678", "1678", { team: 1678, country: "USA", state: "CA", district: "ca", ca_half: "norcal", active: 1, norm_epa: 2100 }, body("1678")),
  row("teams", "4414", "4414", { team: 4414, country: "USA", state: "CA", district: "ca", ca_half: "socal", active: 1, norm_epa: 1900 }, body("4414")),
  row("teams", "2056", "2056", { team: 2056, country: "Canada", state: "ON", district: "ont", active: 0, norm_epa: null }, body("2056")),
];

export const TEAM_YEARS: UpsertRow[] = [
  seasonal("team_years", 2025, "254_2025", { team: 254, country: "USA", state: "CA", district: "ca", ca_half: "norcal", epa: 60 }),
  seasonal("team_years", 2026, "254_2026", { team: 254, country: "USA", state: "CA", district: "ca", ca_half: "norcal", epa: 70 }),
  seasonal("team_years", 2026, "1678_2026", { team: 1678, country: "USA", state: "CA", district: "ca", ca_half: "norcal", epa: 70 }),
  seasonal("team_years", 2026, "4414_2026", { team: 4414, country: "USA", state: "CA", district: "ca", ca_half: "socal", epa: 65 }),
  seasonal("team_years", 2026, "2056_2026", { team: 2056, country: "Canada", state: "ON", district: "ont", epa: null }),
];

export const EVENTS: UpsertRow[] = [
  seasonal("events", 2025, "2025casj", { key: "2025casj", country: "USA", state: "CA", district: "ca", ca_half: "norcal", type: "district", week: 2 }),
  seasonal("events", 2026, "2026casj", { key: "2026casj", country: "USA", state: "CA", district: "ca", ca_half: "norcal", type: "district", week: 1 }),
  seasonal("events", 2026, "2026caoc", { key: "2026caoc", country: "USA", state: "CA", district: "ca", ca_half: "socal", type: "district", week: 3 }),
  seasonal("events", 2026, "2026onto", { key: "2026onto", country: "Canada", state: "ON", district: "ont", type: "district", week: 1 }),
  seasonal("events", 2026, "2026cmptx", { key: "2026cmptx", country: "USA", state: "TX", district: null, type: "champs_div", week: 8 }),
];

export const TEAM_EVENTS: UpsertRow[] = [
  seasonal("team_events", 2025, "254_2025casj", { team: 254, event: "2025casj", district: "ca", type: "district", week: 2, epa: 55 }),
  seasonal("team_events", 2026, "254_2026casj", { team: 254, event: "2026casj", district: "ca", type: "district", week: 1, epa: 70 }),
  seasonal("team_events", 2026, "1678_2026casj", { team: 1678, event: "2026casj", district: "ca", type: "district", week: 1, epa: 72 }),
  seasonal("team_events", 2026, "4414_2026caoc", { team: 4414, event: "2026caoc", district: "ca", type: "district", week: 3, epa: 66 }),
  seasonal("team_events", 2026, "2056_2026onto", { team: 2056, event: "2026onto", district: "ont", type: "district", week: 1, epa: null }),
  seasonal("team_events", 2026, "254_2026cmptx", { team: 254, event: "2026cmptx", district: null, type: "champs_div", week: 8, epa: 72 }),
];

const sides = (red: number[], blue: number[]) => ({
  red_1: red[0],
  red_2: red[1],
  red_3: red[2],
  blue_1: blue[0],
  blue_2: blue[1],
  blue_3: blue[2],
});

export const MATCHES: UpsertRow[] = [
  seasonal("matches", 2025, "2025casj_qm1", { key: "2025casj_qm1", event: "2025casj", week: 2, elim: 0, ...sides([254, 1, 2], [3, 4, 5]), red_score: 50 }),
  seasonal("matches", 2026, "2026casj_qm1", { key: "2026casj_qm1", event: "2026casj", week: 1, elim: 0, ...sides([254, 1, 2], [1678, 4, 5]), red_score: 90 }),
  seasonal("matches", 2026, "2026casj_f1m1", { key: "2026casj_f1m1", event: "2026casj", week: 1, elim: 1, ...sides([7, 8, 9], [10, 1678, 11]), red_score: 120 }),
  seasonal("matches", 2026, "2026caoc_qm1", { key: "2026caoc_qm1", event: "2026caoc", week: 3, elim: 0, ...sides([4414, 1, 2], [3, 4, 5]), red_score: 90 }),
  seasonal("matches", 2026, "2026onto_qm1", { key: "2026onto_qm1", event: "2026onto", week: 1, elim: 0, ...sides([2056, 1, 2], [3, 4, 5]), red_score: null }),
  seasonal("matches", 2026, "2026cmptx_qm1", { key: "2026cmptx_qm1", event: "2026cmptx", week: 8, elim: 0, ...sides([254, 1, 2], [3, 4, 5]), red_score: 130 }),
];

export const FIXTURE: Record<string, UpsertRow[]> = {
  year: YEARS,
  events: EVENTS,
  team_years: TEAM_YEARS,
  team_events: TEAM_EVENTS,
  matches: MATCHES,
  teams: TEAMS,
};

// The keys an answer's rows name, in order.
export function keysOf(text: string): string[] {
  const value = JSON.parse(text) as { k: string } | { k: string }[];
  return Array.isArray(value) ? value.map((r) => r.k) : [value.k];
}
