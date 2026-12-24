// The reads of the season figures file `season_figures/{year}` (the season-file design,
// "Pages"): an event page's and a match page's first reads, and the store's companion rule
// that reads an event file's season figures file with it. Only the pages that read event
// files (event, match, team) and the intent reads toward them load this module
// (api/seasonFiguresReads.ts), so the scripts every page loads carry none of it.
// Import-free (type-only imports aside), erasable TypeScript.
import type { EventData } from "../../types/data";
import type { SeasonFiguresFile } from "../../types/seasonFigures";
import type { Fetched } from "./fetched";
import type { Companions, Freshness, StoreCore } from "./store";
// @ts-ignore TS2691: the ".ts" extension lets node's test runner load this module unbundled.
import { makeCompanions } from "./companions.ts";
// @ts-ignore TS2691: the ".ts" extension lets node's test runner load this module unbundled.
import { paths } from "./paths.ts";
// @ts-ignore TS2691: the ".ts" extension lets node's test runner load this module unbundled.
import { carriesSeasonFigures, joinSeasonFigures, seasonFiguresPathOf } from "./seasonFigures.ts";
// @ts-ignore TS2691: the ".ts" extension lets node's test runner load this module unbundled.
import { eventFreshness } from "./store.ts";

type Read = <T>(path: string, freshness: Freshness<T>) => Promise<Fetched<T>>;

// The store's companion reads for event files (`companion` on eventFreshness): each event
// file's companion is its season's season figures file, not read for a copy that carries
// the season figures itself (`carriesSeasonFigures`: written with the old fields embedded).
export function seasonFiguresCompanions(core: StoreCore): Companions {
  return makeCompanions(core, { pathOf: seasonFiguresPathOf, carries: carriesSeasonFigures });
}

// The season figures file read for the event file at eventPath: judged by that event's
// window, read as and when the event file is.
export function seasonFiguresFreshness(eventPath: string): Freshness<unknown> {
  return { kind: "of", path: eventPath };
}

// An event page's and a match page's data: the event file, fresh inside the event's own
// window, joined with its season's season figures file, read with it in the same stage
// (core/companions.ts) and judged by the event's window. The page draws once, when both
// are in hand; either missing is the status line naming it. An event file that carries the
// season figures itself (`carriesSeasonFigures`: written with the old fields embedded) is
// drawn from its own fields as soon as it is in hand: the store reads no season figures
// file for such a copy drawn with no request, and the one a network read asked for in its
// stage is not waited for.
export async function readEventFile(key: string, read: Read): Promise<Fetched<EventData>> {
  const path = paths.event(key);
  const event = read<EventData>(path, eventFreshness as Freshness<EventData>);
  const figures = read<SeasonFiguresFile>(seasonFiguresPathOf(path), seasonFiguresFreshness(path) as Freshness<SeasonFiguresFile>);
  const e = await event;
  if (e.status === "ok" && carriesSeasonFigures(e.data)) return e;
  return joinSeasonFigures(e, await figures);
}
