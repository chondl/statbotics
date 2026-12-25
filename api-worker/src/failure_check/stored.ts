// The objects of the failure record in the private bucket and their checks, ported from
// backend/src/failures/__init__.py (`_parse_record`, `_parse_started`, `_parse_pause`,
// `_parse_calendar`, `_parse_alerted`, `_state`) and backend/src/writer_state.py (`parse`).
// An object that is not what this code reads is unreadable; the failure check names it
// `record-unreadable` and /info shows it unreadable, and nothing reads it as anything else.

export const PREFIX = "failures/";
export const STARTED_KEY = "failures/_started.json";
export const PAUSE_KEY = "failures/pause.json";
export const ALERTED_KEY = "failures/_alerted.json";
export const CALENDAR_KEY = "watcher/calendar.json";
export const WRITER_STATE_KEY = "watcher/writer_state.json";
export const REQUESTS_KEY = "watcher/requests.json";
export const INDEX_HEADER_KEY = "watcher/index_header.json";
export const SCHEMA = 1;

export function recordKey(source: string): string {
  return `${PREFIX}${source}.json`;
}

export class Unreadable extends Error {
  override name = "Unreadable";
}

type Obj = Record<string, unknown>;

export type Entry = { kind: string; subject: string | null; first: string; last: string; count: number } & Obj;
export type SourceRecord = {
  schema: number;
  source: string;
  last_started: string | null;
  last_finished: string | null;
  failures: Entry[];
  notes: Entry[];
  last_ok_by_season?: Record<string, string>;
  change_seen?: Record<string, string>;
} & Obj;
export type Started = { schema: number; started: string; sources?: Record<string, string> };
export type Pause = { schema: number; until: string };
export type Calendar = { schema: number; watch_windows: [number, number][]; written_ms: number } & Obj;
export type Alerted = { schema: number; alerted: Record<string, string> };
export type WriterState = {
  schema: number;
  writer: "tick" | "switching" | "watcher" | "returning";
  step: string;
  index_last_written_by: string;
  holder: string;
  starter: string;
  release: string | null;
  at: string | null;
  bound_at: string | null;
};

const ISO = /^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$/;

export function isIso(value: unknown): value is string {
  return typeof value === "string" && ISO.test(value);
}

function isObj(value: unknown): value is Obj {
  return value !== null && typeof value === "object" && !Array.isArray(value);
}

// Python's `isinstance(x, int)`, which a JSON `true` or `false` also passes.
function isPyInt(value: unknown): boolean {
  return typeof value === "boolean" || (typeof value === "number" && Number.isInteger(value));
}

function isStrictInt(value: unknown): value is number {
  return typeof value === "number" && Number.isInteger(value);
}

function json(text: string, key: string): unknown {
  try {
    return JSON.parse(text);
  } catch (e) {
    throw new Unreadable(`${key}: not JSON`, { cause: e });
  }
}

function entriesOk(entries: unknown): boolean {
  return (
    Array.isArray(entries) &&
    entries.every(
      (e) =>
        isObj(e) &&
        typeof e.kind === "string" &&
        (e.subject === undefined || e.subject === null || typeof e.subject === "string") &&
        isIso(e.first) &&
        isIso(e.last) &&
        isPyInt(e.count),
    )
  );
}

function isoMap(value: unknown): boolean {
  return isObj(value) && Object.values(value).every(isIso);
}

export function parseRecord(text: string, source: string): SourceRecord {
  const key = recordKey(source);
  const obj = json(text, key);
  const ok =
    isObj(obj) &&
    obj.schema === SCHEMA &&
    obj.source === source &&
    ["last_started", "last_finished", "failures", "notes"].every((k) => k in obj) &&
    ["last_started", "last_finished"].every((k) => obj[k] === null || isIso(obj[k])) &&
    entriesOk(obj.failures) &&
    entriesOk(obj.notes) &&
    ["last_ok_by_season", "change_seen"].every((k) => !(k in obj) || isoMap(obj[k]));
  if (!ok) throw new Unreadable(`${key}: not a schema ${SCHEMA} record`);
  return obj as SourceRecord;
}

/** The start file; `sources` (interface 3) is absent or a map of source to UTC time. */
export function parseStarted(text: string): Started {
  const obj = json(text, STARTED_KEY);
  if (!(isObj(obj) && obj.schema === SCHEMA && isIso(obj.started) && (!("sources" in obj) || isoMap(obj.sources)))) {
    throw new Unreadable(`${STARTED_KEY}: not a schema ${SCHEMA} object`);
  }
  return obj as Started;
}

export function parsePause(text: string): Pause {
  const obj = json(text, PAUSE_KEY);
  if (!(isObj(obj) && obj.schema === SCHEMA && isIso(obj.until))) {
    throw new Unreadable(`${PAUSE_KEY}: not a schema ${SCHEMA} object`);
  }
  return obj as Pause;
}

export function parseCalendar(text: string): Calendar {
  const obj = json(text, CALENDAR_KEY);
  const windows = isObj(obj) ? obj.watch_windows : undefined;
  const ok =
    isObj(obj) &&
    obj.schema === SCHEMA &&
    Array.isArray(windows) &&
    windows.every((w) => Array.isArray(w) && w.length === 2 && w.every(isStrictInt)) &&
    isStrictInt(obj.written_ms);
  if (!ok) throw new Unreadable(`${CALENDAR_KEY}: not a schema ${SCHEMA} object with watch_windows and written_ms`);
  return obj as Calendar;
}

export function parseAlerted(text: string): Alerted {
  const obj = json(text, ALERTED_KEY);
  if (!(isObj(obj) && obj.schema === SCHEMA && isoMap(obj.alerted))) {
    throw new Unreadable(`${ALERTED_KEY}: not a schema ${SCHEMA} object`);
  }
  return obj as Alerted;
}

/** Any JSON object, for /info's raw objects (the request list, the index header). */
export function parseObject(key: string): (text: string) => Obj {
  return (text) => {
    const obj = json(text, key);
    if (!isObj(obj)) throw new Unreadable(`${key}: not a JSON object`);
    return obj;
  };
}

// --- the switch record (backend/src/writer_state.py; writer_state_contract.json) ---------

const STEPS: Record<string, readonly string[]> = {
  tick: ["settled"],
  watcher: ["settled"],
  switching: ["prepared", "refusing", "paused", "drained", "adopted", "holder", "starter", "first-cycle"],
  returning: ["begun", "starter-removed", "returned", "holder-none", "rolled", "resumed", "full-cycle"],
};
const SETTLED: Record<string, Record<string, string>> = {
  tick: { index_last_written_by: "tick", holder: "none", starter: "absent" },
  watcher: { index_last_written_by: "watcher", holder: "required", starter: "deployed" },
};
export const ABSENT: WriterState = {
  schema: 1, writer: "tick", step: "settled", index_last_written_by: "tick", holder: "none", starter: "absent",
  release: null, at: null, bound_at: null,
};
const FIELDS = Object.keys(ABSENT).sort();
const RELEASE = /^[0-9a-f]{40}$/;

function writerProblem(obj: unknown): string | null {
  if (!isObj(obj)) return "not an object";
  if (JSON.stringify(Object.keys(obj).sort()) !== JSON.stringify(FIELDS)) return `fields ${Object.keys(obj).sort().join(", ")} are not ${FIELDS.join(", ")}`;
  if (obj.schema !== SCHEMA) return `schema ${String(obj.schema)} is not ${SCHEMA}`;
  const writer = obj.writer as string;
  if (!(typeof writer === "string" && writer in STEPS)) return `writer ${String(writer)} is not one of ${Object.keys(STEPS).join(", ")}`;
  if (!STEPS[writer].includes(obj.step as string)) return `step ${String(obj.step)} is not a step of ${writer}`;
  for (const [name, values] of [["index_last_written_by", ["tick", "watcher"]], ["holder", ["none", "required"]], ["starter", ["absent", "deployed"]]] as const) {
    if (!(values as readonly unknown[]).includes(obj[name])) return `${name} ${String(obj[name])} is not one of ${values.join(", ")}`;
  }
  if (!(typeof obj.release === "string" && RELEASE.test(obj.release))) return `release ${String(obj.release)} is not a commit`;
  if (!isIso(obj.at)) return `at ${String(obj.at)} is not a UTC time`;
  const settled = writer in SETTLED;
  if (settled && obj.bound_at !== null) return `a settled record (${writer}) has a bound`;
  if (!settled && !isIso(obj.bound_at)) return `a record in progress (${writer}) has no bound`;
  if (settled && Object.entries(SETTLED[writer]).some(([k, v]) => obj[k] !== v)) return `a settled ${writer} holds other facts than ${JSON.stringify(SETTLED[writer])}`;
  return null;
}

export function parseWriterState(text: string): WriterState {
  const obj = json(text, WRITER_STATE_KEY);
  const problem = writerProblem(obj);
  if (problem !== null) throw new Unreadable(`${WRITER_STATE_KEY}: ${problem}`);
  return obj as WriterState;
}

// --- reading ---------------------------------------------------------------------------

export type State<T> = { state: "absent" } | { state: "ok"; value: T } | { state: "unreadable" };

/**
 * One object as the failure check and /info read it (`_state` as built): absent, parsed, or
 * unreadable. They never raise for one object: an object that does not parse, or a bucket
 * that does not answer, is unreadable in their answer, the error printed to the Worker's log.
 */
export async function readState<T>(bucket: R2Bucket, key: string, parse: (text: string) => T): Promise<State<T>> {
  try {
    const got = await bucket.get(key);
    if (got === null) return { state: "absent" };
    return { state: "ok", value: parse(await got.text()) };
  } catch (e) {
    console.error(`failure check: ${key} unreadable: ${e instanceof Error ? `${e.name}: ${e.message}` : String(e)}`);
    return { state: "unreadable" };
  }
}
