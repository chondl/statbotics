// What the event and match pages' first read (core/seasonFigures.ts readEventFile) needs to
// read a matching pair when the event file and season figures file it holds are of two
// publishes (the season-file design's Choice 3). Imported only by the event pages' fetcher
// (event.tsx) and the intent reads' readers (intentPageReads.ts), never by the team page,
// whose scripts do not carry the join (frontend/CLAUDE.md, "Code only some pages need").
import { type Rejoin, mismatchNote } from "./core/seasonFigures";
import { reportFiguresMismatch } from "./errorReports";
import { readCurrent } from "./storage";

// For a page's read (`page`) or an intent read toward the page (`intent`): the store's read
// through the index read now, the clock, and the collector's note.
export function rejoin(read: "page" | "intent"): Rejoin {
  return { read, readCurrent, now: () => Date.now(), mismatched: (m) => reportFiguresMismatch(mismatchNote(m)) };
}
