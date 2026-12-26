// What an intent read toward a team, event or match page loads before it reads
// (storage.tsx's startIntentRead, by a dynamic import): the store's companion reads for
// event files, and the event and match pages' first reads.
import type { Fetched } from "./core/fetched";
import { readEventFile } from "./core/seasonFigures";
import { rejoin } from "./rejoin";
import { installSeasonFigures } from "./seasonFiguresReads";
import type { Freshness } from "./storage";

export { installSeasonFigures };

// The event and match pages' first read, as an intent read makes it: a pair of two
// publishes is read again to match as the page's own read would (its note says `intent`).
export function readIntentEventFile(
  key: string,
  read: <T>(path: string, freshness: Freshness<T>) => Promise<Fetched<T>>
): Promise<unknown> {
  installSeasonFigures();
  return readEventFile(key, read, rejoin("intent"));
}
