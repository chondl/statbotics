import { iconPartPath } from "../components/teamIconLookup";
import { RETRY_FAILED_MS, makePartCache } from "./core/failedReads";
import { readFixed } from "./storage";

// A season's icon file for the teams from `start` (contract 2.3, 5.5).
export type IconPart = {
  year: number;
  start: number;
  teams: Record<string, { icon: string; white: boolean }>;
};

// Kept in memory for the visit. The browser's own cache keeps the files for a day
// (Cache-Control max-age=86400), so a new visit reads them without downloading. A file
// that cannot be read gives null (placeholders) and is read again by a load after
// RETRY_FAILED_MS, so paging through a table does not ask again at once, and one dropped
// connection does not leave placeholders until a reload.
const parts = makePartCache<IconPart>({
  read: async (key) => {
    const [year, start] = key.split("/").map(Number);
    const result = await readFixed<IconPart>(iconPartPath(year, start));
    return result.status === "ok" ? result.data : null;
  },
  now: () => Date.now(),
  retryMs: RETRY_FAILED_MS,
});

const keyOf = (year: number, start: number) => `${year}/${start}`;

// The part if it has already arrived (or null when it was read and missing); undefined
// while it has not been read. Lets a component draw a loaded icon on its first render.
export function peekIconPart(year: number, start: number): IconPart | null | undefined {
  return parts.peek(keyOf(year, start));
}

// Loads one icon file. Never throws: a file that cannot be read gives null.
export function loadIconPart(year: number, start: number): Promise<IconPart | null> {
  return parts.load(keyOf(year, start));
}
