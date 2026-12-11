// Team icons (item 5): reading one team's icon out of a season's icon file, and the
// tile drawn behind it. Import-free, erasable TypeScript, tested by
// tests/teamIcons.test.mjs. The icon file shape is contract 2.3.

export type IconEntry = { icon: string; white: boolean };

type IconPartLike = { teams?: Record<string, IconEntry> } | null | undefined;

// The "Show team icons" setting of both bubble charts (contract 5.5).
export const SHOW_TEAM_ICONS_KEY = "statbotics.showTeamIcons.v1";

// Behind an avatar drawn in white.
export const DARK_TILE = "#4b5563";
// A team with no icon, or before its icon file arrives.
export const PLACEHOLDER_TILE = "#f3f4f6";

export function iconPartPath(year: number, start: number): string {
  return `icons/${year}/${start}`;
}

// The team's entry; the key is the team number (a second robot's packed id).
export function iconEntry(part: IconPartLike, team: number): IconEntry | null {
  const entry = part?.teams?.[String(team)];
  return entry && typeof entry.icon === "string" ? entry : null;
}

// The tile color behind an icon: the dark tile for white icons, the placeholder for
// none, nothing otherwise.
export function iconTile(entry: IconEntry | null): string | null {
  if (!entry) return PLACEHOLDER_TILE;
  return entry.white ? DARK_TILE : null;
}

// The team behind a search option: "/team/254" in the header search, a bare team
// number on the Compare page; null for an event.
export function teamOfOption(value: unknown): number | null {
  if (typeof value === "number") return Number.isInteger(value) && value > 0 ? value : null;
  if (typeof value !== "string") return null;
  const m = /^(?:\/team\/)?(\d+)$/.exec(value);
  return m ? Number(m[1]) : null;
}

// The stored setting: on unless it is the JSON value false.
export function showTeamIcons(stored: unknown): boolean {
  return stored !== false;
}
