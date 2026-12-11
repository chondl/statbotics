// The color rules of table cells and the key under tables (choice 4). Import-free,
// erasable TypeScript. A level is an index into CONDITIONAL_COLORS (`Table/shared.tsx`):
// 0 bottom 25%, 1 no color, 2 top 25%, 3 top 10%, 4 top 1%.

export type Percentiles =
  | { p99?: number; p90?: number; p75?: number; p25?: number }
  | null
  | undefined;

export const RP_COLUMN_IDS = ["rp_1_epa", "rp_2_epa", "rp_3_epa"];

export function isRPColumn(id: string): boolean {
  return RP_COLUMN_IDS.includes(id);
}

// RP columns use fixed cutoffs, not the season's percentiles.
export function rpColorLevel(value: number): number {
  if (value < 0.5) return 1;
  if (value < 0.75) return 2;
  if (value <= 1) return 3;
  return 4;
}

// The key's line for RP columns, one entry per colored level.
export const RP_KEY: { level: number; text: string }[] = [
  { level: 1, text: "< 0.5" },
  { level: 2, text: "0.5 - 0.75" },
  { level: 3, text: "0.75 - 1" },
  { level: 4, text: "> 1" },
];

export const PERCENTILE_KEY: { level: number; text: string }[] = [
  { level: 0, text: "0 - 25" },
  { level: 1, text: "25 - 75" },
  { level: 2, text: "75 - 90" },
  { level: 3, text: "90 - 99" },
  { level: 4, text: "99 - 100" },
];

function hasPercentiles(stats: Percentiles): boolean {
  return (
    !!stats &&
    [stats.p25, stats.p75, stats.p90, stats.p99].every((v) => typeof v === "number" && isFinite(v))
  );
}

// A cell's level against the season's percentiles (times `multiplier`); `reverse` when a
// lower value is better. Null when the season has no percentiles for the column: the cell
// is left without color rather than drawn as the top 1%.
export function epaColorLevel(
  value: number,
  stats: Percentiles,
  multiplier: number = 1,
  reverse: boolean = false
): number | null {
  if (!hasPercentiles(stats)) return null;
  const s = stats as { p99: number; p90: number; p75: number; p25: number };
  const cut = [s.p25, s.p75, s.p90, s.p99].map((p) => multiplier * p);
  for (let i = 0; i < 4; i++) {
    if (reverse ? value > cut[i] : value < cut[i]) return i;
  }
  return 4;
}
