// The Alliances and Playoff Matches tabs' state (spec item 1). Import-free, erasable TypeScript.

import type { EventAlliances } from "../../../types/data";

// Tabs show when a playoff match exists, when alliances exist, or when every qualification
// match is played and the event has not ended (alliance selection is next). The Alliances
// tab needs alliances, except in that waiting moment.
export function playoffTabs(input: {
  matches: { elim: boolean; status: string }[];
  allianceCount: number;
  today: string;
  endDate: string;
}): { alliances: boolean; playoffs: boolean } {
  const anyPlayoff = input.matches.some((m) => m.elim);
  const quals = input.matches.filter((m) => !m.elim);
  const qualsDone =
    quals.length > 0 && quals.every((m) => m.status === "Completed") && input.today <= input.endDate;
  const shown = anyPlayoff || input.allianceCount > 0 || qualsDone;
  return {
    alliances: shown && (input.allianceCount > 0 || !anyPlayoff),
    playoffs: shown,
  };
}

const BRACKET_TYPES = [10, 11, 9];

// "Alliance selection under way": picks still missing and no playoff match yet. For the
// formats the backend can judge, its `complete` flag; for others, an alliance short of three.
export function selectionUnderway(
  alliances: { complete: boolean; division: boolean; list: { teams: number[] }[] } | null | undefined,
  playoffType: number | null | undefined,
  anyPlayoff: boolean
): boolean {
  if (!alliances || alliances.division || anyPlayoff || alliances.list.length === 0) return false;
  if (playoffType !== null && playoffType !== undefined && BRACKET_TYPES.includes(playoffType)) {
    return !alliances.complete;
  }
  return alliances.list.some((a) => (a.teams ?? []).length < 3);
}

export const WAITING_HEAD = "Alliance selection is next.";
export const WAITING_SUB = "Qualification matches are over.";
export const UNDERWAY_LINE = "Alliance selection under way";
export const BRACKET_WAITING_LINE = "The playoff bracket starts after alliance selection.";

export function waitingLine(playoffType: number | null | undefined): string {
  const count = playoffType === 11 ? "four" : "eight";
  return `The ${count} alliances appear here a few minutes after The Blue Alliance posts them. Reload the page to check.`;
}

// ">99%" and "<1%" at the ends: no bracket is a certainty.
export function formatWinEvent(p: number | null | undefined): string | null {
  if (p === null || p === undefined || isNaN(p)) return null;
  if (p >= 0.995) return ">99%";
  if (p < 0.01) return "<1%";
  return `${Math.round(p * 100)}%`;
}

export type AllianceRow = {
  number: number;
  label: string; // the alliance number, or the division's name
  chip: string;
  teams: (number | null)[]; // captain, pick 1, pick 2, pick 3 (or the backup robot)
  epas: (number | null)[]; // null: no pick, or the team was never fielded here
  total: number; // captain + pick 1 + the higher of pick 2 and pick 3, rounded
  winEvent: string | null;
  record: string | null;
};

export function allianceRows(
  alliances: EventAlliances,
  epaByTeam: { [team: number]: number | null | undefined }
): AllianceRow[] {
  return alliances.list.map((a) => {
    const picks = a.teams ?? [];
    const pick3 = picks[3] ?? a.backup?.in ?? null;
    const teams = [picks[0] ?? null, picks[1] ?? null, picks[2] ?? null, pick3];
    const epas = teams.map((t) => {
      if (t === null) return null;
      const v = epaByTeam[t];
      return typeof v === "number" ? v : null;
    });
    const e = epas.map((v) => v ?? 0);
    return {
      number: a.number,
      label: alliances.division && a.name ? a.name : String(a.number),
      chip: a.chip,
      teams,
      epas,
      total: Math.round(e[0] + e[1] + Math.max(e[2], e[3])),
      winEvent: formatWinEvent(a.win_event),
      record: a.record ? `${a.record.wins}-${a.record.losses}-${a.record.ties}` : null,
    };
  });
}

