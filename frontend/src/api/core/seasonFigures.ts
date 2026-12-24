// The event and match pages' join of an event file with its season's season figures file
// `season_figures/{year}` (the season-file design, "Pages"): the file's `year` goes into
// the event's data and each team event's normalised EPA is computed from the file's table
// exactly as the pipeline computes it, so no component changes and every value shown is the
// one the event file carried. Until the old fields leave the event files the join replaces
// them, so no page reads them.
// Import-free (type-only imports aside), erasable TypeScript: tests/seasonFigures.test.mjs holds normEpa to the
// pipeline's function over the shared vectors (backend/tests/data/norm_epa_vectors.json).
import type { APITeamEvent } from "../../types/api";
import type { EventData } from "../../types/data";
import type { NormEpaTable, SeasonFiguresFile } from "../../types/seasonFigures";
import type { Fetched } from "./fetched";

// The season figures file of an event's season (`event/2027casj` -> `season_figures/2027`).
export function seasonFiguresPathOf(eventPath: string): string {
  return `season_figures/${eventPath.slice("event/".length, "event/".length + 4)}`;
}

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
