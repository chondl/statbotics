// The home page's data (contract 5.6, amendment A5): two fixed files re-read with
// `cache: "no-cache"`, and the visitor's place from Cloudflare's trace address. Nothing
// here reaches the mirror's server.
import { parseTraceColo, visitorPlaceFrom } from "../home/trace";
import { HomeListing, HomeLive } from "../types/home";
import { Fetched } from "./core/fetched";
import { OWN_WINDOWS } from "./core/store";
import { readFixed, readFreshOrSettled } from "./storage";

export { parseTraceColo };

// The page's first read of each file goes through the fresh-or-settled rule (the files
// hold their windows in `unsettled`); the page's 60-second re-reads of live matches ask
// the data address each time, as a conditional request.
const firstReadDone = new Set<string>();

function readHomeFile<T>(path: string): Promise<Fetched<T>> {
  if (firstReadDone.has(path)) return readFixed<T>(path, { revalidate: true });
  firstReadDone.add(path);
  return readFreshOrSettled<T>(path, OWN_WINDOWS);
}

export function getHomeListing(): Promise<Fetched<HomeListing>> {
  return readHomeFile<HomeListing>("home/listing");
}

export function getHomeLive(): Promise<
  Fetched<HomeLive> & { visitor?: { lat: number; lng: number } | null }
> {
  return readHomeFile<HomeLive>("home/live");
}

// The visitor's place (visitorPlaceFrom in home/trace.ts), read from the site's own
// address. Used in the browser only, never stored or sent.
export function visitorPlace(): Promise<{ lat: number; lon: number } | null> {
  return visitorPlaceFrom((url) => fetch(url));
}
