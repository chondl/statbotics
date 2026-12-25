// The event and match pages' join of an event file with its season's season figures file
// `season_figures/{year}` (the season-file design, "Pages"): the file's `year` goes into
// the event's data and each team event's normalised EPA is computed from the file's table
// exactly as the pipeline computes it, so no component changes and every value shown is the
// one the event file carried. Until the old fields leave the event files the join replaces
// them, so no page reads them. Only the event and match pages, and the intent reads toward
// them, load this module.
// Erasable TypeScript; it imports only other import-free modules, by their .ts path:
// tests/seasonFigures.test.mjs holds normEpa to the pipeline's function over the shared
// vectors (backend/tests/data/norm_epa_vectors.json).
import type { APITeamEvent } from "../../types/api";
import type { EventData } from "../../types/data";
import type { NormEpaTable, SeasonFiguresFile } from "../../types/seasonFigures";
import type { Fetched } from "./fetched";
import type { UnsettledWindow } from "./freshness";
import type { Freshness } from "./store";
// @ts-ignore TS2691: the ".ts" extension lets node's test runner load this module unbundled.
import { paths } from "./paths.ts";
// @ts-ignore TS2691: the ".ts" extension lets node's test runner load this module unbundled.
import { carriesSeasonFigures, seasonFiguresFreshness, seasonFiguresPathOf } from "./seasonFiguresReads.ts";
// @ts-ignore TS2691: the ".ts" extension lets node's test runner load this module unbundled.
import { eventFreshness } from "./store.ts";

type Read = <T>(path: string, freshness: Freshness<T>) => Promise<Fetched<T>>;

// The pipeline's index of the first point not below x (Python's bisect_left).
function bisectLeft(points: number[], x: number): number {
  let lo = 0;
  let hi = points.length;
  while (lo < hi) {
    const mid = (lo + hi) >>> 1;
    if (points[mid] < x) lo = mid + 1;
    else hi = mid;
  }
  return lo;
}

// A team event's normalised EPA from its EPA: the copy of the pipeline's
// norm_epa_from_table (backend/src/models/epa/unitless.py), the same IEEE-754 operations in
// the same order, then its r(): Math.trunc(v + 0.5). bisect_left leaves x0 < x <= x1, so
// equal points never divide by zero.
export function normEpa(table: NormEpaTable, epa: number): number {
  const { epa: xs, norm: ys } = table;
  const i = bisectLeft(xs, epa);
  let v: number;
  if (i === 0) v = ys[0];
  else if (i === 101) v = ys[100];
  else {
    const x0 = xs[i - 1];
    const x1 = xs[i];
    const y0 = ys[i - 1];
    const y1 = ys[i];
    v = y0 + ((y1 - y0) * (epa - x0)) / (x1 - x0);
  }
  return Math.trunc(v + 0.5);
}

// The event's data as the page draws it. Both files must be in hand: a missing event file
// is the event's status line (or not_found), a missing season figures file the status line
// naming that file; there is no fallback to the event file's own old fields. A season with
// no table (no season team) has no normalised EPA, as the pipeline then stores none. When
// stored copies were served after failed reads, the result carries the older copy's time.
export function joinSeasonFigures(
  event: Fetched<EventData>,
  figures: Fetched<SeasonFiguresFile>
): Fetched<EventData> {
  if (event.status !== "ok") return event;
  if (figures.status !== "ok") return figures as Fetched<EventData>;
  const table = figures.data.norm_epa;
  const data: EventData = {
    ...event.data,
    year: figures.data.year,
    team_events: event.data.team_events.map(
      (te): APITeamEvent => ({
        ...te,
        epa: { ...te.epa, norm: (table ? normEpa(table, te.epa.total_points) : null) as number },
      })
    ),
  };
  const times = [event.storedAt, figures.storedAt].filter((t): t is number => t !== undefined);
  return times.length ? { status: "ok", data, storedAt: Math.min(...times) } : { status: "ok", data };
}

// Whether a season figures file and an event file come from the same publish (the design's
// Choice 3, decided Thu 2026-12-24: a page joins only matching files): the season figures
// file names the event file's digest, the one the event file's bytes have. A copy whose
// digest is not known (stored by an earlier build) or an event the file does not name does
// not match.
export function matching(
  key: string,
  event: Fetched<EventData>,
  figures: Fetched<SeasonFiguresFile>
): boolean {
  if (event.status !== "ok" || figures.status !== "ok") return false;
  const named = figures.data.event_digests?.[key];
  return named !== undefined && named === event.digest;
}

// A pair that did not match, read again to match, and how it went: the page collector's
// note `season-figures-mismatch`. `waitedMs`: from the mismatch seen to the pair in hand;
// `reread`: the files read again (the season figures file alone when the event file in hand
// is the current publish's, else both); `outcome`: the visitor's data, or the status line
// when even the current index named no matching pair (a defect at the writer).
export type FiguresMismatch = {
  path: string;
  waitedMs: number;
  reread: "season-figures" | "both";
  outcome: "data" | "status-line";
  read: "page" | "intent";
};

// The note's log line (the collector's `season-figures-mismatch`, errorReports.ts): its title
// and first step, made here so that their text stays out of the scripts every page loads.
export function mismatchNote(
  m: FiguresMismatch
): FiguresMismatch & { title: string; firstStep: string } {
  const count =
    "The lines are one a browser a day; mismatches counts every pair this browser met since its last line " +
    "(`make figures-mismatch`). A growing count is more visitors waiting for it.";
  const firstStep =
    m.outcome === "status-line"
      ? "First step: find why the current index names a season figures file and an event file of two publishes " +
        `(the writer); the visitor saw the status line, which has its own report. ${count}`
      : `First step: none for one line: the visitor saw the data, after waiting waited_ms for the read again. ${count}`;
  return { ...m, title: `Page read a matching season figures file again: ${m.path}`, firstStep };
}

// A store's readCurrent (core/store.ts).
type ReadCurrent = (
  files: { path: string; freshness: Freshness<unknown>; unless?: string | null }[]
) => Promise<(Fetched<unknown> | null)[]>;

// What an event read needs to read a matching pair when the two it holds do not match.
export type Rejoin = {
  readCurrent: ReadCurrent;
  now: () => number;
  mismatched: (m: FiguresMismatch) => void;
  read: "page" | "intent";
};

// An event page's and a match page's data: the event file, fresh inside the event's own
// window, joined with its season's season figures file, read with it in the same stage
// (core/companions.ts) and judged by the event's window. The page draws once, when both
// are in hand; either missing is the status line naming it. An event file that carries the
// season figures itself (`carriesSeasonFigures`: written with the old fields embedded) is
// drawn from its own fields as soon as it is in hand: the store reads no season figures
// file for such a copy drawn with no request, and the one a network read asked for in its
// stage is not waited for. Two files of different publishes (`matching`) are never joined:
// the pair is read once more through the index read now (`rejoin`).
export async function readEventFile(
  key: string,
  read: Read,
  rejoin: Rejoin
): Promise<Fetched<EventData>> {
  const path = paths.event(key);
  const event = read<EventData>(path, eventFreshness as Freshness<EventData>);
  const figures = read<SeasonFiguresFile>(seasonFiguresPathOf(path), seasonFiguresFreshness(path) as Freshness<SeasonFiguresFile>);
  const e = await event;
  if (e.status === "ok" && carriesSeasonFigures(e.data)) return e;
  const f = await figures;
  if (e.status !== "ok" || f.status !== "ok" || matching(key, e, f)) return joinSeasonFigures(e, f);
  return rejoined(key, e, rejoin);
}

// A pair of two publishes made to match (Choice 3): one read through the index read now at
// an address no cache can hold, which names the current publish's season figures file and
// event file, both read in one stage after it; the event file only when that index names
// another digest than the copy in hand. Through one index the two match, unless the writer
// wrote them apart: then the status line, naming the season figures file, and never the
// values of two publishes.
async function rejoined(
  key: string,
  e: Fetched<EventData>,
  rejoin: Rejoin
): Promise<Fetched<EventData>> {
  const t = rejoin.now();
  const path = paths.event(key);
  const figuresPath = seasonFiguresPathOf(path);
  const own = e.status === "ok" ? e : null;
  const windows = own ? (eventFreshness.windows(own.data) as UnsettledWindow[] | null) : null;
  const [ev, fig] = await rejoin.readCurrent([
    { path, freshness: eventFreshness as Freshness<unknown>, unless: own?.digest ?? null },
    { path: figuresPath, freshness: { kind: "given", windows } },
  ]);
  const event = (ev ?? e) as Fetched<EventData>;
  const figures = fig as Fetched<SeasonFiguresFile>;
  const apart = event.status === "ok" && figures.status === "ok" && !matching(key, event, figures);
  const out: Fetched<EventData> = apart
    ? { status: "missing", path: figuresPath, httpStatus: 200 }
    : joinSeasonFigures(event, figures);
  rejoin.mismatched({
    path,
    waitedMs: rejoin.now() - t,
    reread: ev ? "both" : "season-figures",
    outcome: out.status === "ok" ? "data" : "status-line",
    read: rejoin.read,
  });
  return out;
}
