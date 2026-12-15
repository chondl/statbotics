// Match names on the site (contract 5.4). Import-free, erasable TypeScript: only type imports.
// The backend owns the names (`display_name`, in every season's event files); this module
// renders them.

import type { EventAlliances } from "../types/data";

type NamedMatch = { display_name: string };

export function matchLabel(m: NamedMatch): string {
  return m.display_name;
}

// The name where the words around it already say playoff (under a "Playoffs" heading, on
// an event's Playoff Matches tab): "Match 12", "Match 5 (Play 2)". Other names are as given.
export function matchLabelInPlayoffs(m: NamedMatch): string {
  return matchLabel(m).replace(/^Playoff Match /, "Match ");
}

// The match page's heading: the site's name.
export function matchHeading(m: NamedMatch): string {
  return matchLabel(m);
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
