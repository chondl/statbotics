// The source `starter`'s failure record, `failures/starter.json` in the private bucket, in
// the shape every source's record has (`backend/src/failures/__init__.py`, `_parse_record`):
// the failure check reads it beside the others, judges each entry by the source's `visible`
// rule (`backend/src/failures/sources.json`) and sends a failure to Sentry. Pure: the grant
// keeps the notes and writes the record when it changes.
//
// Failures, each a thing that stays broken or is lost until someone acts, so the failure
// check fails while it is visible: a purge Cloudflare refused (`purge-failed`, subject
// `purge`); a request list that breaks the contract, refused whole, so no request is taken
// until it is mended (`requests-refused`, subject the list's key); a request dropped because
// it asked a past-season run of a live season (`request-refused`, subject the season); a
// past-season result the watcher refused, kept and offered again each cycle
// (`past-refused`, subject `watcher`). Every other note (an ask of TBA refused or failed, an
// instance that ended uncleanly, another call the watcher refused, each tried again by
// itself) is a note of the record.

export const RECORD_KEY = "failures/starter.json";
export const FAILURE_KINDS = ["purge-failed", "requests-refused", "request-refused", "past-refused"];
// The source `past-season-run`'s record, which the grant writes too (past.ts): a past-season run
// whose container ended without a result.
export const PAST_RECORD_KEY = "failures/past-season-run.json";
export const PAST_FAILURE_KINDS = ["past-run-ended"];

// A note of the source `starter`: what failed, its subject, since when, how often.
export type Note = { kind: string; subject: string; first_ms: number; last_ms: number; count: number; detail: string };

// The failure check's time form: UTC to the second, `YYYY-MM-DDTHH:MM:SSZ`.
export function iso(ms: number): string {
  return new Date(Math.floor(ms / 1000) * 1000).toISOString().slice(0, 19) + "Z";
}

export function recordOf(notes: Note[], source: "starter" | "past-season-run") {
  const failureKinds = source === "starter" ? FAILURE_KINDS : PAST_FAILURE_KINDS;
  const entry = (n: Note) => ({ kind: n.kind, subject: n.subject, first: iso(n.first_ms), last: iso(n.last_ms), count: n.count, detail: n.detail });
  const sorted = [...notes].sort((a, b) => (a.kind + " " + a.subject < b.kind + " " + b.subject ? -1 : 1));
  return {
    schema: 1,
    source,
    // The grant runs no run of the backend's: neither source's lateness is judged.
    last_started: null,
    last_finished: null,
    failures: sorted.filter((n) => failureKinds.includes(n.kind)).map(entry),
    notes: sorted.filter((n) => !failureKinds.includes(n.kind)).map(entry),
  };
}
