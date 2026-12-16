# Feedback release 2: re-review of what changed after the last review

Written Tue 2026-12-15 17:16 PT. Subject: `git diff e64fac9e..HEAD` on `release/feedback-2`
at `001bfa32` (the merge of `origin/cph-staging` at `016b9624`, the reworked season's
order, the API latency line fixes, the collector's start reason and static check, the page
reports). Earlier reviews: [the release's review](feedback-release-2-review.md) and
[the match-order review](match-order-review.md).

**Verdict: ship.** No finding blocks the ship. 0 block the ship, 5 to fix soon after,
6 minor. Every finding below was verified by reading the code, by a contained test, or by
an experiment in the container or over the stored production tables, read-only. Where a
finding rests on a behaviour of production that the container cannot show, the finding
says so.

Terms used here as the code uses them: **the season's order** is what
`backend/src/data/match_order.py` computes; a match's **anchor** is the first part of its
key in that order; an event's **frame** is its dates widened by three days, inside its
season's year; a time is **kept** when the match is anchored at its own `Match.time`, and
a match is **placed** when it is not.

## Findings

### 1. Idle time can be counted as a loop stall, and then `api-slow` stands on a quiet API (fix soon after)

`ApiLatency.seen_at` (`backend/src/failures/api_lines.py:465`) treats a heartbeat that is
0.1 s late as a stall ending in this loop turn, and charges the time since the loop was
last seen running to the request as `waited_s`; `_beat` (`:612`) adds the same gap to
`stalled_s` and `stalls`. Nothing asks whether a request was in flight while the heartbeat
was late. The service runs with request-based CPU (`docs/superpowers/rig/BILLING.md:62`;
the design's line 177 says the process has CPU "only while a request is in flight"), so
between requests the heartbeat does not run on time.

Evidence: with the module's own test clocks and the real code
(`/tmp/claude-1000/s/048246113061/scratchpad/review6-c/test_exp.py::test_e1`), twelve
public requests 10 s apart, each taking 0.05 s, with no beat between them and the read
ahead of the overdue beat, give twelve slow-request lines of `duration_s 10.05, waited_s
10.0, timed_from stall`, a summary with `p90_s 10.09, stalled_s 114.55, stalls 12`, and
the note `api-slow`. In that case a client polling every 10 s keeps `api-slow` standing
and spends the slow lines' daily ceiling.

Not shown: that production's loop behaves this way. Two attempts to starve a real asyncio
process in the container did not reproduce the read running ahead of the overdue beat
(under `SIGSTOP` the beat ran first; under `SCHED_IDLE` beside a busy process the beats
were only 0.02 s late). The weaker form needs no ordering: any beat 0.1 s late while
nothing is in flight is counted into `stalled_s`, and a request first seen within
`AFTER_STALL_S` of it is charged the gap. What reaches visitors or API clients: nothing;
the cost is false figures in the API latency lines.

Smallest fix: count a late heartbeat as a stall, and give `waited_s`, only when a request
was in flight before the heartbeat ran late (`in_flight > 0` at the previous beat, or a
loop turn already under way); otherwise set `_last_seen` and record nothing. After the
ship, read `make api-latency` in the first hour: `stalls` on a quiet interval settles the
question either way.

### 2. A recovered stale-index read leaves no record (fix soon after)

`readAfter404` (`frontend/src/api/core/reader.ts`) answers `{ status: "ok" }` when the
index read at the fresh address names another file and that file reads. Nothing is
reported and nothing is counted: `retried` and `index_from` exist only on a `missing`
result (`errorReports.ts:102`). The three production reports that led to this change were
how the stale index was found. From now on any fault that leaves real browsers holding an
index older than the files it names (Cloudflare serving the index past its `max-age`; a
blob collection grace shorter than a cache's life, as on Tue 12-15) is recovered by every
browser with no report, at the cost of one uncached index read per page load. By the
Fallbacks lens the symptom disappears and nothing stays visible.

What stays visible, checked by reading and by `frontend/tests/fetchers.test.mjs` (61 pass):
a file missing from the current index still ends in the status line and its report, with
`retried yes`.

Smallest fix: when a read succeeds through the fresh index, send one report through the
collector under its existing limits (kind such as `stale-index-recovered`, tags
`index_cycle`, `index_age`, `index_from` of the index first used; fingerprint one per
kind), so the count tells whether stale indexes grow.

### 3. A rejection reason that throws when read stops the collector for the page load (fix soon after)

`render` reads `v.message` and `uncaughtOf`'s helpers use `instanceof` and `Array.isArray`
with no guard (`frontend/src/api/errorReports.ts:137-171`). Evidence
(`/tmp/claude-1000/s/048246113061/scratchpad/review6-de/render.mjs`, the real module): an
object with a throwing `message` getter, a revoked Proxy and a Proxy with a throwing trap
each throw; with such a value kept first, `start` rejects (`start REJECTED: getter`) and
the two reports queued after it are never sent (`sent: []`); later pushes throw inside the
event listener. The comment at `:151` says this is what the code avoids.

Smallest fix: wrap `uncaughtOf`'s body in a `try` that returns a fixed report
(`Uncaught value that could not be read`, fingerprint `["uncaught", "unreadable"]`) and
send each kept item in its own `try`, so one item cannot stop the rest. Both are new
flagged sites for the allowed-fallbacks list.

### 4. The static ContentDrawn check passes on an import that never renders (fix soon after)

`frontend/tests/contentDrawn.test.mjs` follows relative imports by a regular expression
and looks for the text `<ContentDrawn />` in any file reached. `DataStatus.tsx:33` renders
it on its `missing` branch only, so every page that reaches `DataStatus`, at any depth,
passes, whether or not its content marks itself drawn. The Compare page passes through
`DataStatus` alone; removing its real mark (`compare/tabs.tsx:41`) would not fail the
check. A comment holding the text, or an `import type`, satisfies it too (read from the
check's code; the three counter-examples passed a verbatim copy of its functions).

Smallest fix: leave `DataStatus.tsx` out of the files that satisfy the check, and require
the element in JSX outside comments (the TypeScript parser `fallbacks.test.mjs` already
uses).

### 5. `playoffs.fielded_teams` asks for an event's order without the event (fix soon after)

`backend/src/data/playoffs.py:485` calls `in_event_order(matches)`; line 613 calls
`in_event_order(matches, event)`. Without the event the frame is the whole year and
`sets_in_order` is false, so in the 8-alliance double elimination bracket a set with a
wrong time is ordered by that time, unlike the season's order. Evidence
(`/tmp/claude-1000/s/048246113061/scratchpad/review6-a/adversarial.py`, case 11): with
`sf5` timed before `sf1`, the season's order and `in_event_order(matches, event)` give
`sf1 … sf13`; `in_event_order(matches)` gives `sf5, sf1, sf2, …`. The effect is narrow:
"the alliance's latest played match" can be the wrong one while a bracket is being played
and a set's time is wrong, which changes the robots predicted for an alliance only when
its line-up changed between those matches.

Smallest fix: pass the event to `fielded_teams` and on to `in_event_order`.

### 6. Records orders completed matches among themselves, which can differ from the season's order (minor)

`records.match_boards` computes `placement` over completed matches only, and
`records_teams.season_team_records` over every match. `placement` orders what it is given,
so where times decide the order (sets outside the double elimination bracket), leaving a
match out can swap two others. Evidence (case 12 of the same script): with `qf1m1` 10:00,
`qf1m2` 01:00, `qf2m1` 05:00, the full event orders `qf2m1` before `qf1m2`; without
`qf1m1` the two swap. It touches only ties on a board, during an event. "Earlier match"
across events is well defined: keys are unique and compare by anchor, then event key,
then place in the event. Fix: compute the keys over all the season's matches and filter
afterwards; the server's filtered answer would then read the ordering fields of every
match, so weigh it against the cost.

### 7. A stall that ends after an interval's boundary is booked to the interval before (minor)

`_stalled_s` goes to whichever interval the next request closes
(`api_lines.py:526, 592`). Evidence: `test_exp.py::test_e4`, interval N's line carries
`stalled_s 7.5, stalls 1` for a stall that ended in N+1. Fix: tag each stall with its
interval when the beat records it.

### 8. The team page's immediate "Team not found" never marks content drawn (minor)

For `/team/abc` or a year outside the seasons, `teamPageReadable` is false
(`pageReads.ts:45`), no read runs and only `NotFound` renders (`team/main.tsx:93-109`), so
the collector starts by the bound, though `frontend/CLAUDE.md` lists a known "not found"
as content. Fix: render `<ContentDrawn />` beside `NotFound` there.

### 9. The past-season prefetch reads the fresh index after any failure of a team part file (minor)

In `prefetch` (`reader.ts`), `namedAnswered404(url, r, res ? res.status : 404)` passes 404
when there is no file answer, so a team part file that failed with any status (500, no
answer) starts the fresh read, against the rule "404, and only 404". Bounded by the one
fresh read per document. Fix: pass `r.httpStatus` when `r.url` is null.

### 10. "Once per page load" is once per document, and recovery lasts 60 s for a client that ignores "no-cache" (minor)

The reader is one object for the document's life (`storage.tsx:51`), so client-side
navigations share its single fresh read; that bounds the uncached reads and is the safer
of the two readings. For a client that answers the plain index address from its own old
copy, the held index is read again after `INDEX_TTL_MS` from the plain address, the old
copy returns, and `freshIndexAfter` gives no second fresh read (`freshIndex.at <
used.at`): pages opened in the same document after the first minute show the status line,
with `retried no`. A crawler loads one page per document, so the reported case is covered.
Fix: none needed; say "per document, and for the first minute" in `frontend/CLAUDE.md`.

### 11. Two tests can fail on a throttled machine (minor, not reproduced)

`test_api_lines.py:772-773` asserts `waited_s` and heartbeat lateness against a real
loop's scheduling within 0.1 s. Both passed here (backend suite 1,121 passed in 17 s).
Fix: widen the bound or drive the beat by the test clock.

## The hunt, area by area

**A. Match order.** No defect that puts a match in the wrong year or under another event.
The key carries the match's own event, and every anchor is a kept time inside the frame or
the event's first day clamped into it. Over the stored production tables, every season
2002 to 2026 (`review6-a/stored.py`): 0 matches outside their frame or year; keys unique;
the same order from reversed input; no team's sequence of events changed against
production's order; the events whose order changes are exactly the author's (2006: 1,
2015: 3, 2016: 2, 2017: 13, 2018: 2, 2019: 8, 2022: 1, 2023: 1, 2024: 2, 2025: 5,
2026: 1), and 2002 to 2005, 2007 to 2014 and 2020 are identical to production. The health
check `match_order` passes on 2006, 2013, 2017, 2019, 2024, 2025 and 2026.

Where matches land on adversarial events (`review6-a/adversarial.py`):

| Case | Where the matches land | Check |
|---|---|---|
| First time two days late, or in 1900 | qm1 placed first, at qm2's time; the rest kept | passes, event noted |
| qm31-80 a day early (the kept run is the wrong one) | whole event in schedule order, a day early, inside the frame | passes, noted |
| The same, the early times on a team's previous event's last day | the later event's matches are rated before the earlier event's for that team | **fails**, names the match |
| All times equal | schedule order, all kept | passes |
| All times missing | schedule order at the event's first day | passes, noted |
| Event at the year's end, times running into January | the January matches anchored at the last December time | passes, noted |
| Event on Jan 1, first times in the previous year | those matches at Jan 1 00:00 | passes, noted |
| Event of a season dated wholly in the next year | all at the season's last second | **fails** (empty frame) |
| One team at two events overlapping on a day | interleaved by time, as in production | passes |
| Division playoffs, or every division time, after Einstein | kept, so after Einstein | **fails** |
| One division match timed after Einstein | placed in its slot, before Einstein | passes, noted |
| Off-season event the same day as a regional | interleaved by time | passes (left alone by design) |
| Match added later, three days on / in June | the first kept at its time (inside the frame); the June one placed after it | passes, noted |
| Duplicate match numbers | by number, then key | passes |
| Round robin, one match timed early | by match number | passes, noted |
| Double elimination, a set timed early | set order | passes, noted |

So a consistent block of wrong times inside the frame can still put a team's matches at
one event before its matches at the event it played first, as production's sort by time
could without any bound; the check then fails the season and is heard. That remainder is
the design's, not a defect.

Cost: the keys of a season take 0.05 s for 2025's 23,855 matches and the sort 0.01 s; the
check takes 0.19 s; `in_event_order` nine times per event over the whole season 0.19 s.
A cycle computes the order about seven times (replay, `agg.py`, two checks, three in
Records and Noteworthy): well under a second, nothing quadratic, no cache needed. Partial
and full cycles both replay the whole season from the cycle's objects through
`season_order`, so they agree. Records: finding 6; the run's `start` is now the anchor and
is used only to sort, never published. Findings 5 and 6.

**B. Stale-index recovery.** No loop: one fresh read per document, shared by concurrent
reads, none when the index used is the fresh one or newer. A "known not found" (a team or
event the index does not name, an index naming no part file) sends no added request
(read from `namedAnswered404`; the suite's test agrees). Cache: at most one uncached index
read per document, only after a named file's 404; anyone can already ask the index with
any query string, so no new abuse path. A worse index: the fresh read replaces the held
one when it answers, and can be older than a plain read made after it only by its own
duration. Masking: a file missing from the current index is still reported; a recovered
read is silent (finding 2). Findings 2, 9, 10.

**C. Latency lines.** Over-count: a request first seen up to 0.1 s after a stall is
charged the whole stall plus at most 0.6 s, as designed and named an upper bound; idle
time is finding 1. No double count in summaries; misplacement is finding 7. One 6 s stall
with ten requests after it raises `api-slow`, which the design accepts. The request path
takes no lock and reads no store, about 0.2 µs per request; lock order is the same
everywhere; `in_flight` does not leak in uvicorn 0.23.2; the largest line is 1,287 bytes.
Findings 1, 7, 11.

**D. Static check and start reason.** Finding 4. The home page marks drawn only when its
body exists, so it starts by the bound while it waits for the visitor's place and by
nothing else; the reason is set once and a late mark changes nothing. Finding 8.

**E. Error catcher.** The head script is 165 bytes (limit 400) and only pushes
`[kind, event]`. Values that are not an Error are capped (60 characters, titles 99) and
scrubbed; a reason that differs each time keeps one fingerprint per kind and type.
Finding 3.

**F. The merge with `016b9624`.** Backend suite: 1,121 passed in 17 s. The merges
`57d7a6ed` and `1c075311` equal their automatic merges; `1b46eafe`'s resolutions keep
both sides. No model field changed since `016b9624`, so stored snapshots are accepted and
no season rebuilds because of this release. The Records switch to the season's order was
made in `1b46eafe`; the record files, Noteworthy, the server's filtered answer and
`fill-records` give the same order on both object types (experiment
`review6-fg/order_parity.py`). Past seasons' record files keep the order by `Match.time`
until they are republished, which is the owner's open choice. A failing health check
records the failure after the publish and does not stop the cycle. No finding.

**G. Guards and waits.** No allowed-fallbacks entry or pinned count changed. One
assertion loosened with a reason (`0 <= calls[0]`, `test_run_lines.py:977`);
`test_noteworthy_offseason.py` went with the code it tested and its coverage moved to
`test_records_answer.py`. Findings 4 and 11.

## Resolution (Tue 12-15 17:46 PT)

- Finding 1: a stall is the loop's heartbeat overdue while the watchdog ran on time; the
  watchdog reads every 0.1 s and keeps its own heartbeat, and a late step of its own (a
  frozen or starved process) counts as nothing (`25d6e098`).
- Finding 2: a recovered read sends `Page read through a stale index: <file> recovered`,
  level warning, fingerprint `["stale-index-recovered"]` (`d6854cb6`).
- Finding 3: an unreadable value is reported as `Uncaught value that could not be read
  (<kind>)`; each report is sent in its own `try` (`d6854cb6`).
- Finding 4: the static check follows rendered JSX and leaves `DataStatus` out; the page
  suite visits every page route and asserts `drawn` (`c9481c8b`).
- Finding 5: `in_event_order` takes the event, required (`264f7a9e`).
- Findings 7 and 11: stalls booked to the interval they ended in; the real-loop bounds
  widened (`25d6e098`). Finding 8 (`c9481c8b`), 9 and 10 (`d6854cb6`).
- Finding 6 left: computing the Records boards' order over every match would make the
  server's filtered answer read every match's ordering fields; it changes only ties on a
  board during an event.
