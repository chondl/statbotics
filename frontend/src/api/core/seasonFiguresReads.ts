// The season figures file `season_figures/{year}` as the store reads it (the season-file
// design, "Pages"): an event file's companion, its season's season figures file, read with
// it by the store's companion reads (core/companions.ts). Only the pages that read event
// files (event, match, team) and the intent reads toward them load this module, through
// api/seasonFiguresReads.ts, so the scripts every page loads carry none of it; the event and
// match pages' join is apart (core/seasonFigures.ts), so the team page does not carry it.
// Import-free (type-only imports aside), erasable TypeScript.
import type { Companions, Freshness, StoreCore } from "./store";
// @ts-ignore TS2691: the ".ts" extension lets node's test runner load this module unbundled.
import { makeCompanions } from "./companions.ts";

// The season figures file of an event's season (`event/2027casj` -> `season_figures/2027`).
export function seasonFiguresPathOf(eventPath: string): string {
  return `season_figures/${eventPath.slice("event/".length, "event/".length + 4)}`;
}

// Whether an event file carries the season figures itself: written while the old fields
// were embedded (every past season's file, a live season's until ship 3, and any copy a
// browser stored before), it holds `year` and each team event's `epa.norm`, the very values
// the join would compute, from the same publish. Such a file is drawn from its own fields and
// needs no season figures file; only a file written without them (`left_out`) does. This is
// the file's own data, not a second address: nothing is read in its place, and a file
// without the fields is joined or is the status line. The keys are present or absent as a
// whole (the writer's `event_file_left_out`); `norm` may be null (a season with no table).
export function carriesSeasonFigures(data: unknown): boolean {
  const d = data as { year?: unknown; team_events?: { epa?: object | null }[] } | null;
  if (!d || d.year === undefined || !Array.isArray(d.team_events)) return false;
  return d.team_events.every((te) => !!te.epa && "norm" in te.epa);
}

// The store's companion reads for event files (`companion` on eventFreshness): each event
// file's companion is its season's season figures file, not read for a copy that carries
// the season figures itself.
export function seasonFiguresCompanions(core: StoreCore): Companions {
  return makeCompanions(core, { pathOf: seasonFiguresPathOf, carries: carriesSeasonFigures });
}

// The season figures file read for the event file at eventPath: judged by that event's
// window, read as and when the event file is.
export function seasonFiguresFreshness(eventPath: string): Freshness<unknown> {
  return { kind: "of", path: eventPath };
}
