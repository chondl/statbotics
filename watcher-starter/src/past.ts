// Past-season runs, the grant's side (the watcher-in-production plan, interface 6; the design
// details, "Past-season runs"; the contract backend/tests/data/watcher_grant_contract.json,
// `past_runs`). Pure: the grant keeps the state, starts the containers and calls the watcher.
//
// - The queue: each past-season request taken from the request list (requests.ts), and the
//   trailing season's window close, which the grant queues itself at Dec 28 00:00 Pacific.
// - One run at a time, as instance `past-{year}-{serial}` (`serial` counts the grant's
//   past-season starts, from 1), at the nightly pass's size with a watcher's container settings.
// - Its result, `POST /past-done`, is kept until it can be handed to the watcher (`POST /past`,
//   the same body): on a watch day only once a nightly pass that began after the result came
//   has ended, so the nightly check and the running watcher always read the same past copy and
//   no match day's cycle carries a whole render; on a day without play at once when no pass
//   runs. Handed, it is kept until the watcher reports its install finished (`GET /past`: the
//   season's rows sent, the index written, the files settled), and handed again to the next
//   watcher if the one it was handed to ends first; no run of its season starts meanwhile.
// - A request equal to one already queued and not running is dropped; one run of a window
//   close the grant had to drop makes the season's next run a window close; a run past
//   PAST_RUN_LIMIT_MS is stopped, as a run that ended without a result.
// - A run whose container ends without a result is the failure `past-run-ended` of the source
//   `past-season-run` (subject the season), in failures/past-season-run.json: its request runs
//   once more, then is dropped. A result of the season clears it.
import { liveSeasons, trailingCloseMs } from "./calendar";
import type { Note } from "./record";
import type { Request } from "./requests";

export const PAST_ENTRYPOINT = ["python", "-m", "src.watcher.past_run"];
// How many runs of one request end without a result before it is dropped.
export const PAST_TRIES = 2;
// How long a run may take before the grant stops its container, which then counts as a run
// ended without a result: the reprocess job's hour, which its run lines are judged against.
export const PAST_RUN_LIMIT_MS = 3_600_000;
const INSTANCE = /^past-([0-9]{4})-([1-9][0-9]*)$/;

export type Queued = { id: string; year: number; close: boolean; rows_only: boolean; by: string; at: string; ended: number };
// `started_ms`: when its container was started (the time limit counts from it); `stopping`:
// the grant stopped it at its limit.
export type PastRun = { name: string; id: string; year: number; serial: number; done: boolean; starting?: boolean; started_ms?: number; stopping?: boolean };
export type PastResult = { year: number; serial: number; epoch: number; close: boolean; rows: true | "whole" };
// A result kept for the watcher, with the nightly pass it must wait for on a watch day: the
// date of the last pass begun when it came, and whether that pass was still running then (its
// end is then enough). `handed`: the watcher instance it was handed to, which keeps it until
// that watcher reports its install finished (`GET /past`); absent, it is still to hand (never
// handed, or the instance it was handed to ended first).
export type Waiting = { result: PastResult; night: string | null; during_pass: boolean; handed?: string };

export type PastState = {
  queue: Queued[];
  running: PastRun | null;
  serial: number;
  results: Waiting[];
  // The ids of the request list's entries taken at the last read, so an entry the write-back
  // did not remove (the list changed meanwhile) is not taken twice.
  taken: string[];
  // The last trailing season whose window close was queued, or known done (null before the
  // grant's first cycle).
  closed: number | null;
  // A trailing season whose window close was dropped after PAST_TRIES runs ended without a
  // result: the next past-season run of that season is a window close (absent in a state saved
  // before it was kept: none).
  close_owed?: number | null;
  // The source `past-season-run`'s record: its failures stand until a result of the season.
  record: Record<string, Note>;
};

export const freshPast = (): PastState => ({ queue: [], running: null, serial: 0, results: [], taken: [], closed: null, close_owed: null, record: {} });

// Whether a result of `year` is kept for the watcher (handed or not, not yet reported
// installed): no run of the season starts meanwhile, so a second run never reads the season's
// epoch before the first's result is installed and writes files under an epoch pages read.
export function resultKept(state: PastState, year: number): boolean {
  return state.results.some((w) => w.result.year === year);
}

// Whether `r` asks what a request already queued and not running asks (the same season, close
// and rows-only): it would run whole a second time for nothing.
export function sameAsQueued(state: PastState, r: { year: number | null; close: boolean; rows_only: boolean }): boolean {
  return state.queue.some((q) => q.id !== state.running?.id && q.year === r.year && q.close === r.close && q.rows_only === r.rows_only);
}

export function queued(r: Request): Queued {
  return { id: r.id, year: r.year as number, close: r.close, rows_only: r.rows_only, by: r.by, at: r.at, ended: 0 };
}

export function pastName(year: number, serial: number): string {
  return `past-${year}-${serial}`;
}

export function isPastName(name: string): boolean {
  return INSTANCE.test(name);
}

export function pastCommand(q: Queued): string[] {
  return [...PAST_ENTRYPOINT, "--year", String(q.year), ...(q.close ? ["--close"] : []), ...(q.rows_only ? ["--rows-only"] : [])];
}

// Whether `year` is a past season at the calendar time `cal`: before the oldest live season.
export function isPast(year: number, current: number, cal: number): boolean {
  return year < Math.min(...liveSeasons(current, cal));
}

// The trailing season whose window close the grant queues now, or null. At the grant's first
// cycle a window already closed is recorded as done (the tick closed it, as it closes 2026 when
// the writer switch comes after Mon 2026-12-28 00:00 PT); the first ready watcher corrects that
// when it still holds the season (`closeOwedByWatcher`). A grant whose first cycle comes before
// the instant queues the close at it.
export function closeDue(state: PastState, current: number, cal: number): number | null {
  const trailing = current - 1;
  const closedNow = cal >= trailingCloseMs(trailing);
  if (state.closed === null) {
    state.closed = closedNow ? trailing : trailing - 1;
    return null;
  }
  return closedNow && state.closed < trailing ? trailing : null;
}

// The seasons a ready watcher computes, from its `GET /ready` answer (`{"ready": true,
// "live_years": [...]}`, the contract's `grant_to_container`; the watcher's `past.live_years`,
// read from its past copy): null for an answer of another shape.
export function readyYears(body: string): number[] | null {
  let parsed: unknown;
  try {
    parsed = JSON.parse(body);
  } catch {
    return null;
  }
  const years = (parsed as { live_years?: unknown } | null)?.live_years;
  if (!Array.isArray(years) || !years.every((y) => Number.isInteger(y))) return null;
  return years as number[];
}

// A ready watcher that still computes the trailing season after its window's close instant
// holds it unretired: its past copy lacks the season, so no window close was installed (the
// grant's first cycle came after the instant and took the close as the tick's, while the tick,
// paused by a writer switch, never ran it). The grant then owes the close, which `closeDue`
// queues at once. Nothing changes while a close is queued, running, kept or owed, or when the
// watcher holds only the current season. True when it changed the record.
export function closeOwedByWatcher(state: PastState, liveYears: number[], current: number, cal: number): boolean {
  const trailing = current - 1;
  if (cal < trailingCloseMs(trailing) || !liveYears.includes(trailing)) return false;
  if (state.closed !== null && state.closed < trailing) return false;
  if (closePending(state) || state.close_owed === trailing) return false;
  state.closed = trailing - 1;
  return true;
}

// Whether a waiting result may be handed to the watcher now. A window close's result goes as
// soon as no pass runs, whatever the day: until it is installed the watcher holds the retiring
// season as last computed while the past copy lacks it, so no nightly pass may run meanwhile
// (`closePending`), and the tick's window close too is one whole render on its day.
export function handable(w: Waiting, watch: boolean, nightly: { date: string | null; name: string | null }): boolean {
  if (nightly.name !== null) return false;
  if (!watch || w.result.close) return true;
  return w.during_pass || nightly.date !== w.night;
}

// Whether a window close is queued, running or its result not yet reported installed: no
// nightly pass starts meanwhile.
export function closePending(state: PastState): boolean {
  return state.queue.some((q) => q.close) || state.results.some((w) => w.result.close);
}

export type Reply = { status: number; body: unknown };

// The results a watcher's `GET /past` answer reports finished, or null when the answer is not
// of the contract's shape (`{"finished": [{"year", "serial"}], "installing": [...]}`).
export function finishedOf(text: string): { year: number; serial: number }[] | null {
  let obj: unknown;
  try {
    obj = JSON.parse(text);
  } catch {
    return null;
  }
  const finished = (obj as { finished?: unknown } | null)?.finished;
  const installing = (obj as { installing?: unknown } | null)?.installing;
  const shaped = (xs: unknown) =>
    Array.isArray(xs) && xs.every((x) => typeof x === "object" && x !== null && Number.isInteger((x as PastResult).year) && Number.isInteger((x as PastResult).serial));
  if (!shaped(finished) || !shaped(installing)) return null;
  return (finished as { year: number; serial: number }[]).map((x) => ({ year: x.year, serial: x.serial }));
}

// A run's result, checked: null when it is accepted, else the answer refusing it.
export function refusal(state: PastState, instance: string, body: unknown, current: number, cal: number): Reply | null {
  const m = INSTANCE.exec(instance);
  if (m === null) return { status: 403, body: { detail: `instance ${instance} is not a past-season run` } };
  const b = body as Record<string, unknown> | null;
  const shaped =
    typeof b === "object" &&
    b !== null &&
    !Array.isArray(b) &&
    Object.keys(b).sort().join(",") === "close,epoch,rows,serial,year" &&
    Number.isInteger(b.year) &&
    Number.isInteger(b.serial) &&
    Number.isInteger(b.epoch) &&
    (b.epoch as number) >= 0 &&
    typeof b.close === "boolean" &&
    (b.rows === true || b.rows === "whole");
  if (!shaped) return { status: 400, body: { detail: 'the result must be {"year", "serial", "epoch", "close", "rows": true | "whole"}' } };
  const r = b as PastResult;
  if (!isPast(r.year, current, cal)) return { status: 400, body: { detail: `${r.year} is a live season` } };
  const run = state.running;
  if (run === null || run.name !== instance) {
    return { status: 409, body: { detail: `instance ${instance} is not the past-season run the grant started` } };
  }
  if (r.year !== run.year || r.serial !== run.serial) {
    return { status: 400, body: { detail: `the result names ${r.year} and serial ${r.serial}, not the run's ${run.year} and ${run.serial}` } };
  }
  if (run.done) return { status: 409, body: { detail: `instance ${instance} has handed its result` } };
  // The run's request stays queued until its result is taken.
  const q = state.queue.find((x) => x.id === run.id) as Queued;
  if (r.close !== q.close || r.rows !== (q.rows_only ? "whole" : true)) {
    return { status: 400, body: { detail: `the result's close and rows are not those of the run asked (close ${q.close}, rows-only ${q.rows_only})` } };
  }
  return null;
}
