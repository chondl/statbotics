// The failure check's verdict and /info's FAILURES, ported from backend/src/failures/__init__.py
// (`verdict`, `_visible`, `public_record`) with the judging of the watcher-in-production plan's
// interface 3: the group of sources judged is the one the switch record's `writer` names
// (writer_state_contract.json, `judged`); each rule counts from the later of the source's last
// finish (the calendar's time for `calendar-age`) and its entry in failures/_started.json's
// `sources`; a judged source without an entry is the item `no-start`; `writer-switch` is late
// once the record's `bound_at` has passed. Held to backend/tests/data/failure_check_vectors.json.
//
// The watch windows are read on the wall clock: the API Worker runs no rehearsal clock plan.
import { BY_WRITER, groupSources } from "./sources";
import type { Source } from "./sources";
import {
  ABSENT,
  CALENDAR_KEY,
  PAUSE_KEY,
  parseCalendar,
  parsePause,
  parseRecord,
  parseStarted,
  parseWriterState,
  readState,
  recordKey,
  STARTED_KEY,
  WRITER_STATE_KEY,
} from "./stored";
import type { Entry, SourceRecord, State, WriterState } from "./stored";

export type Item = { source: string; reason: string; kind: string | null; subject: string | null; at: string | null };
export type Verdict = { ok: boolean; failing: Item[]; standing: Item[]; paused_until: string | null; checked: string };

// A failure that stays until it is cleared, whatever its source's window.
const UNTIL_CLEARED = new Set(["render-failed", "tba-gone"]);
const MINUTE_MS = 60_000;

export function parseIso(text: string): number {
  return Date.parse(text);
}

export function iso(ms: number): string {
  return new Date(Math.floor(ms / 1000) * 1000).toISOString().replace(/\.000Z$/, "Z");
}

const NONE: Readonly<Record<string, string>> = Object.freeze({});

// A map field the object's schema makes optional (a record's `last_ok_by_season` and
// `change_seen`, the start file's `sources`): absent, it holds no entry. The parsers have
// already refused one present and malformed (stored.ts).
function optionalMap(m: Record<string, string> | undefined): Readonly<Record<string, string>> {
  if (m === undefined) return NONE;
  return m;
}

function laterOf(a: number | null, b: number): number {
  return a === null || b > a ? b : a;
}

function laterIso(a: string | undefined, b: string): string {
  return a === undefined || b > a ? b : a;
}

/** Whether a stored failure still counts at `at` (sources.json's `visible`). */
export function visible(source: Source, entry: Entry, at: number, okBySeason: Record<string, string>): boolean {
  if (source.visible.counted === false) return false;
  if (UNTIL_CLEARED.has(entry.kind)) return true;
  const last = parseIso(entry.last);
  if (source.visible.until === "season-reprocessed") {
    const subject = entry.subject;
    if (typeof subject === "string" && /^\d{4}$/.test(subject)) {
      const ok = okBySeason[subject];
      return ok === undefined || parseIso(ok) <= last;
    }
    return at <= last + (source.late.minutes as number) * MINUTE_MS;
  }
  return at <= last + (source.visible.minutes as number) * MINUTE_MS;
}

/** What the verdict reads: the switch record first, then what its group needs. */
export type Read = {
  started: State<ReturnType<typeof parseStarted>>;
  pause: State<ReturnType<typeof parsePause>>;
  writerState: State<WriterState>;
  // The judged group's name, or null when the switch record is unreadable (nothing judged).
  group: string | null;
  sources: Source[];
  records: Map<string, State<SourceRecord>>;
  calendar: State<ReturnType<typeof parseCalendar>> | null;
};

export async function read(bucket: R2Bucket): Promise<Read> {
  const [started, pause, stored] = await Promise.all([
    readState(bucket, STARTED_KEY, parseStarted),
    readState(bucket, PAUSE_KEY, parsePause),
    readState(bucket, WRITER_STATE_KEY, parseWriterState),
  ]);
  const writerState: State<WriterState> = stored.state === "absent" ? { state: "ok", value: { ...ABSENT } } : stored;
  const group = writerState.state === "ok" ? BY_WRITER[writerState.value.writer] : null;
  // An unreadable switch record judges no group: the check is failing through `writer_state`.
  const sources: Source[] = [];
  if (group !== null) sources.push(...groupSources(group));
  const states = await Promise.all(sources.map((s) => readState(bucket, recordKey(s.name), (t) => parseRecord(t, s.name))));
  const records = new Map(sources.map((s, n) => [s.name, states[n]]));
  const needsCalendar = sources.some((s) => s.late.rule === "watch-day" || s.late.rule === "calendar-age");
  const calendar = needsCalendar ? await readState(bucket, CALENDAR_KEY, parseCalendar) : null;
  return { started, pause, writerState, group, sources, records, calendar };
}

/**
 * The failure check's answer at `now` (ms). `currYear` is asked only when a change seen by
 * the tick must be told apart by season (the rule `change-seen`).
 */
export async function verdict(r: Read, now: number, since: number | null, currYear: () => Promise<number>): Promise<Verdict> {
  const failing: Item[] = [];
  const standing: Item[] = [];
  const add = (item: Item, first: string | null) => {
    if (since !== null && first !== null && parseIso(first) < since) standing.push(item);
    else failing.push(item);
  };
  const bare = (source: string, reason: string): Item => ({ source, reason, kind: null, subject: null, at: null });

  if (r.started.state !== "ok") failing.push(bare("_started", "record-unreadable"));
  // No start file: every source is already failing through `_started`, so none is no-start.
  const entries: Readonly<Record<string, string>> | null = r.started.state === "ok" ? optionalMap(r.started.value.sources) : null;

  let pausedUntil: string | null = null;
  if (r.pause.state === "unreadable") failing.push(bare("pause", "record-unreadable"));
  else if (r.pause.state === "ok" && parseIso(r.pause.value.until) > now) pausedUntil = r.pause.value.until;

  if (r.writerState.state === "unreadable") failing.push(bare("writer_state", "record-unreadable"));
  const record = r.writerState.state === "ok" ? r.writerState.value : null;

  const records = new Map<string, SourceRecord | null>();
  for (const s of r.sources) {
    const st = r.records.get(s.name) as State<SourceRecord>;
    if (st.state === "unreadable") {
      failing.push(bare(s.name, "record-unreadable"));
      continue;
    }
    records.set(s.name, st.state === "ok" ? st.value : null);
  }

  const okBySeason: Record<string, string> = {};
  for (const name of ["job-tba-sweep", "job-reprocess"]) {
    const obj = records.get(name);
    if (obj === undefined || obj === null) continue;
    for (const [season, t] of Object.entries(optionalMap(obj.last_ok_by_season))) {
      okBySeason[season] = laterIso(okBySeason[season], t);
    }
  }

  let windows: [number, number][] = [];
  let calendarWritten: number | null = null;
  let calendarUnreadable = false;
  if (r.calendar !== null) {
    if (r.calendar.state === "unreadable") {
      failing.push(bare("calendar", "record-unreadable"));
      calendarUnreadable = true;
    } else if (r.calendar.state === "ok") {
      windows = r.calendar.value.watch_windows;
      calendarWritten = r.calendar.value.written_ms;
    }
  }
  const watchDay = (at: number) => windows.some(([start, until]) => start <= at && at < until);

  const tick = records.get("tick");
  const tickSeen = tick === undefined || tick === null ? NONE : optionalMap(tick.change_seen);

  for (const src of r.sources) {
    const name = src.name;
    if (!records.has(name)) continue;
    const obj = records.get(name) as SourceRecord | null;
    const entryIso = entries === null ? undefined : entries[name];
    if (entries !== null && entryIso === undefined) add(bare(name, "no-start"), null);
    if (src.visible.counted === false) continue;
    const finished = obj === null ? null : obj.last_finished;
    const start = obj === null ? null : obj.last_started;
    const rule = src.late.rule;

    if (obj !== null) {
      for (const e of obj.failures) {
        if (visible(src, e, now, okBySeason)) {
          add({ source: name, reason: "failed", kind: e.kind, subject: e.subject ?? null, at: e.last }, e.first);
        }
      }
    }

    // A rule with no minutes (`switch-bound`, `calendar-age`) has no run time of its own: its
    // lateness is its whole judgement.
    if (rule !== "never" && src.late.minutes !== undefined && start !== null && (finished === null || finished < start)) {
      const at = parseIso(start) + src.late.minutes * MINUTE_MS;
      if (now > at) add({ ...bare(name, "not-finished"), at: iso(at) }, iso(at));
    }

    if (pausedUntil !== null) continue;
    let lateAt: number | null = null;
    if (rule === "switch-bound") {
      if (record !== null && record.bound_at !== null) lateAt = parseIso(record.bound_at);
    } else if (entryIso !== undefined) {
      const entry = parseIso(entryIso);
      const fin = finished === null ? null : parseIso(finished);
      if (rule === "no-finish") {
        lateAt = laterOf(fin, entry) + (src.late.minutes as number) * MINUTE_MS;
      } else if (rule === "change-seen") {
        const seasons = Object.keys(tickSeen);
        let pending: number[] = [];
        if (seasons.length > 0) {
          const curr = String(await currYear());
          const judged = name === "cycle-current" ? [curr] : seasons.filter((s) => s !== curr);
          pending = judged
            .filter((s) => s in tickSeen && (finished === null || finished < tickSeen[s]))
            .map((s) => parseIso(tickSeen[s]));
        }
        if (pending.length > 0) lateAt = laterOf(Math.min(...pending), entry) + (src.late.minutes as number) * MINUTE_MS;
      } else if (rule === "calendar-age" && !calendarUnreadable) {
        // The grant writes the calendar at every cycle: one older than the rule's seconds, or
        // none since the starter began to be judged, is a grant that is not cycling.
        lateAt = laterOf(calendarWritten, entry) + (src.late.seconds as number) * 1000;
      } else if (rule === "watch-day" && watchDay(now)) {
        // The watcher's run finishes a step at every cycle.
        lateAt = laterOf(fin, entry) + (src.late.seconds as number) * 1000;
      }
    }
    if (lateAt !== null && now > lateAt) add({ ...bare(name, "late"), at: iso(lateAt) }, iso(lateAt));
  }

  return { ok: failing.length === 0, failing, standing, paused_until: pausedUntil, checked: iso(now) };
}

/**
 * /info's FAILURES: each judged source's record without `change_seen`, with only the failures
 * still visible (by the record's own seasons reprocessed); `{"unreadable": true}` for one that
 * does not parse; an absent record left out.
 */
export function publicRecord(r: Read, now: number): Record<string, unknown> {
  const out: Record<string, unknown> = {};
  for (const src of r.sources) {
    const st = r.records.get(src.name) as State<SourceRecord>;
    if (st.state === "unreadable") {
      out[src.name] = { unreadable: true };
      continue;
    }
    if (st.state === "absent") continue;
    const obj = st.value;
    const ok = optionalMap(obj.last_ok_by_season);
    const shown: Record<string, unknown> = { ...obj, failures: obj.failures.filter((e) => visible(src, e, now, ok)) };
    const kept: Record<string, unknown> = {};
    for (const k of ["last_started", "last_finished", "last_run", "last_ok_by_season", "failures", "notes"]) {
      if (k in shown) kept[k] = shown[k];
    }
    out[src.name] = kept;
  }
  return out;
}
