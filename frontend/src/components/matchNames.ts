// Match names on the site (contract 5.4). Import-free, erasable TypeScript: only type imports.
// The backend owns the names (`display_name`); this module renders them, and keeps today's
// short names for files written before the round until every season is reprocessed.

import type { EventAlliances } from "../types/data";

type NamedMatch = {
  display_name?: string | null;
  match_name?: string | null;
  comp_level: string;
  set_number: number;
  match_number: number;
};

const SHORT_LEVEL: { [level: string]: string } = {
  qm: "Quals",
  ef: "Eighths",
  qf: "Quarters",
  sf: "Semis",
  f: "Finals",
};

// Today's short name: "Quals 13", "Semis 4-1", "Finals 1-2".
export function legacyMatchLabel(compLevel: string, matchNumber: number, setNumber: number): string {
  const level = SHORT_LEVEL[compLevel] ?? compLevel;
  return compLevel === "qm" ? `${level} ${matchNumber}` : `${level} ${setNumber}-${matchNumber}`;
}

export function matchLabel(m: NamedMatch): string {
  if (m.display_name) return m.display_name;
  return legacyMatchLabel(m.comp_level, m.match_number, m.set_number);
}

// The name where the words around it already say playoff (under a "Playoffs" heading, on
// an event's Playoff Matches tab): "Match 12", "Match 5 (Play 2)". Other names are as given.
export function matchLabelInPlayoffs(m: NamedMatch): string {
  return matchLabel(m).replace(/^Playoff Match /, "Match ");
}

// The match page's heading: the site's name, or today's long name before the round.
export function matchHeading(m: NamedMatch): string {
  return m.display_name || m.match_name || matchLabel(m);
}

// "Playoff Match 4 - 2026 FIRST California Northern State Championship - Statbotics".
export function matchPageTitle(m: NamedMatch, eventName: string): string {
  return `${matchHeading(m)} - ${eventName} - Statbotics`;
}

// "Alliance 3" for "A3", "Daly" for "DAL"; the chip itself when nothing names it.
export function chipTitle(chip: string, alliances: EventAlliances | null | undefined): string {
  const entry = alliances?.list?.find((a) => a.chip === chip);
  if (entry) return entry.name || `Alliance ${entry.number}`;
  const numbered = /^A(\d+)$/.exec(chip);
  if (numbered) return `Alliance ${numbered[1]}`;
  return chip;
}
