// EPA Change: how far one match moved a team's EPA (spec item 8). Import-free, erasable
// TypeScript. The change is post_epa - epa from the team's team match; anything that is not
// a played, rated match is a dash.

type TeamMatchEpa = { team?: number; match?: string; status?: string; epa: number | null; post_epa: number | null };

export type EpaChangeText = { text: string; trend: "up" | "down" | "flat" | null };

export function epaChange(tm: TeamMatchEpa | null | undefined): number | null {
  if (!tm) return null;
  if (tm.status !== undefined && tm.status !== "Completed") return null;
  if (typeof tm.epa !== "number" || typeof tm.post_epa !== "number") return null;
  return tm.post_epa - tm.epa;
}

export function epaChangeFor(
  teamMatches: TeamMatchEpa[] | null | undefined,
  team: number,
  matchKey: string
): number | null {
  const tm = (teamMatches ?? []).find((t) => t.team === team && t.match === matchKey);
  return epaChange(tm);
}

// "+13.4", "−2.6" (a minus sign), "0.0"; a dash when there is no change to show.
export function formatEpaChange(change: number | null): EpaChangeText {
  if (change === null || change === undefined || isNaN(change)) return { text: "–", trend: null };
  const tenths = Math.sign(change) * Math.round(Math.abs(change) * 10);
  if (tenths === 0) return { text: "0.0", trend: "flat" };
  const abs = (Math.abs(tenths) / 10).toFixed(1);
  return tenths > 0 ? { text: `+${abs}`, trend: "up" } : { text: `−${abs}`, trend: "down" };
}

type TeamEventEpa = { epa?: { total_points?: number | null; stats?: { start?: number | null } | null } | null };

// The event block's line "EPA: 331.7 -> 343.4 (+11.7)": null when either end is unknown.
export function eventEpaLine(
  te: TeamEventEpa | null | undefined
): { start: string; end: string; change: EpaChangeText } | null {
  const start = te?.epa?.stats?.start;
  const end = te?.epa?.total_points;
  if (typeof start !== "number" || typeof end !== "number") return null;
  return { start: start.toFixed(1), end: end.toFixed(1), change: formatEpaChange(end - start) };
}
