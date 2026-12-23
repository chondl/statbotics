// The source `starter`'s failure record, `failures/starter.json` in the private bucket, in
// the shape every source's record has (`backend/src/failures/__init__.py`, `_parse_record`):
// the failure check reads it beside the others, judges each entry by the source's `visible`
// rule (`backend/src/failures/sources.json`) and sends a failure to Sentry. Pure: the grant
// keeps the notes and writes the record when it changes.
//
// A purge Cloudflare refused is the failure `purge-failed` (subject `purge`); every other
// note (an ask of TBA refused or failed, an instance that ended uncleanly, a call the
// watcher refused) is a note of the record.

export const RECORD_KEY = "failures/starter.json";
export const FAILURE_KINDS = ["purge-failed"];

// A note of the source `starter`: what failed, its subject, since when, how often.
export type Note = { kind: string; subject: string; first_ms: number; last_ms: number; count: number; detail: string };

// The failure check's time form: UTC to the second, `YYYY-MM-DDTHH:MM:SSZ`.
export function iso(ms: number): string {
  return new Date(Math.floor(ms / 1000) * 1000).toISOString().slice(0, 19) + "Z";
}

export function recordOf(notes: Note[]) {
  const entry = (n: Note) => ({ kind: n.kind, subject: n.subject, first: iso(n.first_ms), last: iso(n.last_ms), count: n.count, detail: n.detail });
  const sorted = [...notes].sort((a, b) => (a.kind + " " + a.subject < b.kind + " " + b.subject ? -1 : 1));
  return {
    schema: 1,
    source: "starter",
    // The starter runs no run of the backend's: its lateness is never judged.
    last_started: null,
    last_finished: null,
    failures: sorted.filter((n) => FAILURE_KINDS.includes(n.kind)).map(entry),
    notes: sorted.filter((n) => !FAILURE_KINDS.includes(n.kind)).map(entry),
  };
}
