// The store's companion reads for event files in the browser (core/seasonFiguresReads.ts):
// installed before a page reads an event file. Imported by the fetchers that read event
// files (event.tsx, team.tsx) and, lazily, by intent reads toward those pages
// (intentPageReads.ts), so a page that reads none of these files loads none of their code:
// the scripts every page loads stay as small as before (tests/pages/sharedScripts.test.mjs).
import { seasonFiguresCompanions } from "./core/seasonFiguresReads";
import { installCompanions } from "./storage";

// Installs the store's companion reads for event files, once; every fetcher that reads an
// event file calls it first (the store refuses an event file's read before it).
export function installSeasonFigures(): void {
  installCompanions(seasonFiguresCompanions);
}
