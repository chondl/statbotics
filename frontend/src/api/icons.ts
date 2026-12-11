import { iconPartPath } from "../components/teamIconLookup";
import { readFixed } from "./storage";

// A season's icon file for the teams from `start` (contract 2.3, 5.5).
export type IconPart = {
  year: number;
  start: number;
  teams: Record<string, { icon: string; white: boolean }>;
};

// Kept in memory for the visit. The browser's own cache keeps the files for a day
// (Cache-Control max-age=86400), so a new visit reads them without downloading.
const loaded: { [key: string]: IconPart | null } = {};
const pending: { [key: string]: Promise<IconPart | null> } = {};

const keyOf = (year: number, start: number) => `${year}/${start}`;

// The part if it has already arrived (or null when it was read and missing); undefined
// while it has not been read. Lets a component draw a loaded icon on its first render.
export function peekIconPart(year: number, start: number): IconPart | null | undefined {
  return loaded[keyOf(year, start)];
}

// Loads one icon file. Never throws: a file that cannot be read gives null, and the
// pages show placeholders. A failed read is kept for the visit too, so paging through
// a table never asks again for a file that is not there.
export function loadIconPart(year: number, start: number): Promise<IconPart | null> {
  const key = keyOf(year, start);
  if (key in loaded) return Promise.resolve(loaded[key]);
  if (!pending[key]) {
    pending[key] = readFixed<IconPart>(iconPartPath(year, start))
      .then((result) => {
        const part = result.status === "ok" ? result.data : null;
        loaded[key] = part;
        return part;
      })
      .catch(() => null)
      .finally(() => {
        delete pending[key];
      });
  }
  return pending[key];
}
