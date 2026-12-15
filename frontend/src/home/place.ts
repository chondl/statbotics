// The reader's place kept for the visit (R3.4): found once (trace.ts), then kept in the
// browser's session storage until the tab is closed and used by the home page and the
// Events page. It is never sent anywhere. Import-free, erasable TypeScript: the lookup and
// the storage come in as arguments.
// @ts-ignore TS2691: the ".ts" extension lets node's test runner load this module unbundled.
import { readJson, writeJson } from "../utils/safeStorage.ts";

export const PLACE_KEY = "statbotics.place.v1";

export type Place = { lat: number; lon: number };

function isPlace(p: unknown): p is Place {
  if (!p || typeof p !== "object" || Array.isArray(p)) return false;
  const { lat, lon } = p as { lat?: unknown; lon?: unknown };
  return typeof lat === "number" && typeof lon === "number" && isFinite(lat) && isFinite(lon);
}

// `known()`: the place kept earlier in the visit, or null. `lookup()`: the kept place, or
// else one lookup shared by every caller of the page; a place found is kept. A lookup that
// finds none keeps nothing, so a later page looks again. With storage blocked (null),
// every page looks it up (the design's degradation "storage blocked").
export function makePlaceLookup(
  find: () => Promise<Place | null>,
  storage: () => Storage | null
): { known: () => Place | null; lookup: () => Promise<Place | null> } {
  let pending: Promise<Place | null> | null = null;
  const known = (): Place | null => {
    const kept = readJson<unknown>(storage(), PLACE_KEY, null);
    return isPlace(kept) ? { lat: kept.lat, lon: kept.lon } : null;
  };
  const lookup = (): Promise<Place | null> => {
    const kept = known();
    if (kept) return Promise.resolve(kept);
    if (!pending) {
      pending = find().then((p) => {
        if (p) writeJson(storage(), PLACE_KEY, p);
        else pending = null;
        return p;
      });
    }
    return pending;
  };
  return { known, lookup };
}
