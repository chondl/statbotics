// The home page's data (contract 5.6, amendment A5): two fixed files re-read with
// `cache: "no-cache"`, and the visitor's place from Cloudflare's trace address. Nothing
// here reaches the mirror's server.
import { makePlaceLookup } from "../home/place";
import { parseTraceColo, visitorPlaceFrom } from "../home/trace";
import { HomeListing, HomeLive } from "../types/home";
import { sessionStorageOrNull } from "../utils/safeStorage";
import { Fetched } from "./core/fetched";
import { homeFile, homePaths, readFile } from "./core/pageReads";
import { readFixed, readFreshOrSettled } from "./storage";

export { parseTraceColo };

// The page's first read of each file goes through the fresh-or-settled rule (the files
// hold their windows in `unsettled`); the page's 60-second re-reads of live matches ask
// the data address each time, as a conditional request.
const firstReadDone = new Set<string>();

function readHomeFile<T>(path: string): Promise<Fetched<T>> {
  if (firstReadDone.has(path)) return readFixed<T>(path, { revalidate: true });
  firstReadDone.add(path);
  return readFile<T>(homeFile(path), readFreshOrSettled);
}

export function getHomeListing(): Promise<Fetched<HomeListing>> {
  return readHomeFile<HomeListing>(homePaths.listing);
}

export function getHomeLive(): Promise<
  Fetched<HomeLive> & { visitor?: { lat: number; lng: number } | null }
> {
  return readHomeFile<HomeLive>(homePaths.live);
}

// The visitor's place (visitorPlaceFrom in home/trace.ts), read from the site's own
// address on the first page of a visit that needs it, then kept in the browser's session
// storage for the rest of the visit (home/place.ts) and used by the home page and the
// Events page. Never sent anywhere.
const place = makePlaceLookup(
  () => visitorPlaceFrom((url) => fetch(url)),
  () => sessionStorageOrNull()
);

export function visitorPlace(): Promise<{ lat: number; lon: number } | null> {
  return place.lookup();
}

// The place kept earlier in the visit, or null; asks nothing.
export function keptVisitorPlace(): { lat: number; lon: number } | null {
  return place.known();
}
