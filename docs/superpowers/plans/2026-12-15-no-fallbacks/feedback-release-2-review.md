# Review of feedback release 2

Reviewed Tue 2026-12-15 13:10 PT: branch `release/feedback-2` at `e64fac9e`, the change
`git diff d456985...HEAD` (`d456985` is the merge base with `origin/cph-staging`, which
stood at `016b9624` when this was written). Only defects that were verified are listed:
by reading the code, by running contained tests, or by an experiment in the container.

**Verdict: ship.** No finding blocks the ship. Five are worth fixing soon after, eleven
are minor. The worker class and the timing code are safe on production's request path.

Two steps before the ship that are not defects:

- Merge `origin/cph-staging` into the branch. `git merge-tree` reports no conflict with
  `016b9624`; on the merged tree six backend test files (196 tests) and three deploy test
  files (79 tests) passed. Neither side changes `allowed_fallbacks.json`, `PINNED` or
  `prepared_files.json`.
- Run this release's `make check-prepared` against production again, straight before
  `make ship`. Inside `make ship` the check runs after the site is uploaded, and under this
  release a live season's file without `unsettled` windows is the status line on the page.
  The check passed against production earlier on Tue 12-15 (10,351 files); the other
  session has published since.

## The worker class and timing code on production's request path

Safe to ship. What that rests on:

- `src/serving.py` subclasses `uvicorn.workers.UvicornWorker`, the class production runs,
  and changes only `CONFIG_KWARGS["http"]` from `"auto"` to a subclass of `H11Protocol`.
  `httptools` and `uvloop` are not in `requirements.txt` (checked in the environment built
  from it), so `"auto"` already meant h11 on asyncio: the protocol is the same one with one
  line before `data_received`. uvicorn 0.23.2 `config.py:452-456` takes a class for `http`.
- The Dockerfile's start line differs only in `-k`: `-w 1 -t 1200 --bind :$PORT main:app`
  are unchanged; no thread, keep-alive or timeout setting was added or dropped.
- Experiment (`/tmp/claude-1000/s/048246113061/scratchpad/review4/serve_probe.py`): a real
  uvicorn server with the stamped protocol and the `ApiLatency` middleware on a small
  FastAPI app. Keep-alive with a second request after an idle second (second request timed
  0.002 s, not 1 s), a chunked streamed answer (5,000 bytes, timed to its last byte), an
  unmatched path, a route template, an exception in the app (500 counted, answer still
  sent), a client gone mid-stream and mid-wait, 40 concurrent requests, a 3.5 s stall of
  the loop, and shutdown (0.15 s, two summary lines sent). The in-flight count returned to
  0 after every case; the histogram held 2 keys; the process held two extra threads
  (`api-lines`, `api-stall-watchdog`), both daemon.
- Cost per request, measured: 1.0 microsecond for `arrive` plus `depart` under the
  threshold, 15 microseconds for a slow one. A burst of 3,000 requests costs 3 ms in all.
  The histogram's lock is taken only on the event-loop thread, so nothing contends for it.
- Nothing on the event-loop thread sends, reads a file or takes a lock that a flush holds:
  the request path takes `open_runs._lock` (held for a dictionary change) and its own lock,
  and puts a job on a queue. Lines, the metadata read and the note's record write are on
  the sender thread; the stall lines on the watchdog thread.
- Bookkeeping is bounded: 15 families by 2 states of fixed histograms per interval, 128
  kept stalls, one small context value per connection. The sender's queue is unbounded but
  holds one small job per slow request and empties unless the sender thread dies.
- `tests/test_startup.py` is not vacuous: it runs the Dockerfile's `CMD` with the real
  gunicorn and asserts `timed_from == "read"` on lines received by a fake Sentry, which
  only the stamped protocol produces. It and `tests/test_api_lines.py` passed (39 tests,
  5.1 s; slowest 1.3 s).

## Findings

### 1. Progress lines share the run lines' daily ceiling and can silence finish lines

Severity: fix soon after.

Evidence: `RUN_LINES_PER_DAY` is 3,000 per process (`backend/src/failures/sentry.py:175`)
and `Run._progress_line` sends through `sentry.run_line`, so progress, start and finish
lines count together. A run open all day sends 1,440 progress lines; the run lines design
puts an event day near 2,000 other lines. Past 3,000, finish lines are held until the UTC
day ends, so `make runs` loses its lines on the day a run is stuck. Arithmetic, not
observed.

Smallest fix: a ceiling of their own for progress lines (or a cap per run), so they never
take a finish line's place.

### 2. The server's durations leave out the stall time the report measured, and `api-slow` was calibrated with it

Severity: fix soon after (the text and what the owner should expect; the code does what
the design's "Terms" says).

Evidence: in the experiment a request sent while the loop was held was answered to the
client after 2.51 s and timed by the server at 0.005 s, because its bytes were read only
after the stall. The report's figures with a run open (90th percentile 140 s) and the
`api-slow` threshold's evidence ("172 intervals over 5 s in 30 days, 5.7 a day, 100 with
a run open", design section "The leading indicator") come from Cloud Run's request log,
which includes that wait. The summary lines and `make api-latency` will therefore show a
run-open 90th percentile far under 140 s, requests delayed by a run will often be counted
in state `none` (the run has closed by the time they are read), and `api-slow` will stand
much less often than 5.7 times a day. The stall lines are what carries this time.

Smallest fix: say this in the design's `api-slow` section and in DEPLOY.md §7, and have
`make api-latency` print the stalls' total time beside the percentiles.

### 3. `in_flight` reads 0 for requests queued behind each other

Severity: fix soon after.

Evidence: experiment, 40 concurrent requests to an `async def` route that blocks 0.05 s:
durations rose from 0.05 s to 1.22 s and every slow line had `in_flight` 0.
`Latency.arrive` (`backend/src/failures/api_lines.py:407-417`) counts a request when the
middleware first runs it, and a route that never yields runs start to end before the next
task's middleware starts. The public API's routes are `async def` with synchronous reads
(`backend/src/api/match.py:82-98`), so the burst the design names ("23 in flight") would
read "(0 in flight)". The watchdog still sees the request that holds the loop (count 1),
so stall detection is unaffected.

Smallest fix: count a request as in flight from `StampedProtocol.data_received` (or keep
a second count of requests read and not yet answered) and use it for the attribute.

### 4. A slow line copies two request fields without a length limit

Severity: fix soon after.

Evidence: `api_lines.py:456` keeps the whole `CF-Worker` header (`cf_worker`) and
`api_lines.py:462` the whole method, which is also in the message; `path` and `client` are
cut at 200 and 80 characters. h11 accepts about 16 KB of headers. The run.app address is
public, so a caller that makes its own requests slow (a burst of `/v3/matches`) can send
5,000 lines a day of about 16 KB each: 80 MB a day, half the month's 5 GB in a month.

Smallest fix: cut both at `CLIENT_CHARS`.

### 5. No page test tells `<ContentDrawn />` starting the collector from the 10 s bound starting it

Severity: fix soon after.

Evidence: `frontend/tests/pages/requests.test.mjs:510, 566, 609, 638` wait up to
`LIMIT_MS + 15000` (35 s; `LIMIT_MS` went from 5 s to 20 s). The bound fires at 10 s
(`frontend/src/api/core/contentDrawn.ts:13`), so each test still passes on a page that
never marks. The tests do still prove the collector does not start before the content.

Smallest fix: let the page probe record which of the two started the collector, and assert
"mark" on the pages under test. Time stays out of the pass criterion.

### 6. The match-ordering rule changes `Match.time` at about 545 events whose order does not change

Severity: minor (a cost to know before any reprocess of past seasons).

Evidence: old and new placement run over every match list in the TBA pickle cache at
`/tmp/claude-1000/s/048246113061/scratchpad/alhu/cache/x`: 2,716 events, 241,107 matches.
567 events differ: 21 were out of round order and are now in order; 2025txsg's untimed
semifinals now follow its timed ones; 545 keep their order and get new time values, since
an untimed round is now placed after the latest placed match of the round before, not the
latest qualification match (`2010arc_qf1m1`: 1271289911 to 1271290055). No placed time is
outside its event's dates by more than a day except 2019nyli2, which comes from TBA's
qualification times in both versions. No match moves past another event's matches outside
the 21 fixed events. The rule is deterministic. The cost: the API's `time` changes, and a
reprocess of nearly any 2002-2013 season advances its year epoch.

Smallest fix: accept it and say so in the republish decision, or anchor each untimed
round on the latest qualification match as before.

### 7. A match of a malformed shape now fails its event's read

Severity: minor.

Evidence: `match_times` (`backend/src/tba/read_tba.py:459-472`) reads `key`, `set_number`
and `match_number` of every match before `_match_teams` (`:497`) can mark one unreadable
and skip it; the code at the merge base read only `time` and `comp_level` there.

Smallest fix: in `match_times`, leave out the matches `_match_teams` rejects.

### 8. A progress line can follow its run's finish line, or say `running` after the outcome is set

Severity: minor.

Evidence: `_Progress.stop` sets the event and does not join; the thread checks it once and
then builds and sends (`backend/src/failures/__init__.py`, `_Progress._loop`). `stop` runs
in `run`'s `finally`, after the end writes, which can take several tries at R2.

Smallest fix: stop the progress thread before the run closes, and skip the line when the
run's outcome is set.

### 9. A pipelined request is timed from the earlier request's read

Severity: minor (Cloud Run's front end does not pipeline).

Evidence: experiment, a second request sent 0.6 s after a 1 s request on one connection:
its true wait was about 0.4 s, its line said 1.009 s. uvicorn starts the next request's
task from the earlier task's context (`h11_impl.py:312-331`), which holds the earlier
stamp.

Smallest fix: none needed; a sentence in `src/serving.py`.

### 10. `.gitignore` covers neither core files nor `*.pyc` outside two folders

Severity: minor.

Evidence: `git check-ignore` prints nothing for `backend/core`, `backend/core.123`,
`backend/src/x.pyc` and the research scripts' `__pycache__`. The history is clean: the
largest object in `d456985..HEAD` is `2025alhu/matches.json` (177,825 bytes), and no name
holds `core`, `.pyc` or `__pycache__` apart from the folder `frontend/src/api/core`.

Smallest fix: add `core.[0-9]*`, `/backend/core`, `__pycache__/` and `*.pyc` to the root
`.gitignore` (not a bare `core`, which would hide `frontend/src/api/core/`).

### 11. The allowed-fallbacks entry for `_safely` names a case with no test and no design sentence

Severity: minor.

Evidence: the entry says it covers the `api-slow` note's record not being written;
`api_lines.py:590` lets `RecordUnwritable` reach `_safely`, which prints and counts it.
Its test only makes `family()` raise, and the design's "What a line never does" speaks of
lines, not the record. A lost note shows only as a traceback in the log and one more in
`sentry_drops`.

Smallest fix: a test that fails the record write, and a sentence in the design.

### 12. One test depends on the machine's speed

Severity: minor.

Evidence: `backend/tests/test_run_lines.py:948` asserts `0 < calls[0]`; `flush_run_lines`
sets its deadline before taking the lock, so a thread held 50 ms passes a timeout of 0.

Smallest fix: assert `0 <= calls[0] <= 0.05`.

### 13. `backend/CLAUDE.md` says the worker timeout is tested

Severity: minor.

Evidence: `backend/CLAUDE.md:723` lists "the worker timeout" among what
`tests/test_startup.py` runs; the test's docstring (`:287-291`) says it is not tested.

Smallest fix: drop the words.

### 14. The design's figure for every line at its ceiling is low

Severity: minor.

Evidence: the design's "The ceilings" gives 5.6 MB a day with 1,550 summary lines. By
construction one instance can send 15 families by 2 states by 288 intervals, 8,640 lines:
about 7.2 MB, 11.5 MB a day with slow and stall lines at their ceilings, 7% of the month,
and about 9% with the run lines' 3,000. Still inside the allowance.

Smallest fix: correct the sentence.

### 15. A browser's stored copy of a past season from before this release does not cover one failed read

Severity: minor.

Evidence: such a copy has no windows field, is passed over and read again
(`frontend/src/api/core/store.ts:326`); if that one read fails the visitor gets the status
line, not the stored copy (`:356`). Only the first visit after the release.

Smallest fix: none needed.

### 16. Three page states never mark and start the collector at the 10 s bound

Severity: minor.

Evidence: a team "not found" page; an Upcoming or team Overview result of `not_found`
(`frontend/src/pagesContent/matches/upcoming.tsx:132-134`,
`frontend/src/pagesContent/team/summaryTabs.tsx:52-53`); the home page while its listed
body waits for the visitor's place. Compare marks after `teams/all`, before its chart
data: slightly early, with the tabs already drawn.

Smallest fix: render `<ContentDrawn />` beside each "not found" line.

## What was checked, by hunt area

1. **Serving path**: read `src/serving.py`, `api_lines.py`, `main.py`'s wiring and
   uvicorn 0.23.2's worker, config and h11 protocol; ran the experiment above and the two
   test files. Findings 2, 3, 4, 9.
2. **Stall detection**: the stack is file, line and function only (no variables), at most
   40 frames (24 frames, 904 bytes in the experiment); the start line is sent and flushed
   on the watchdog thread, never the loop; pairs are bounded at one a minute and 100 a day.
   Not checkable in the container: how the watchdog behaves when Cloud Run withholds CPU.
3. **Sentry cost and secrets**: every line is a log line, none an error; secrets are
   scrubbed (a test puts one in a query string); summaries use families and slow lines use
   route templates; no network address is read. Findings 4, 14.
4. **Pages**: an empty windows list is settled; a past season's file needs no windows; the
   live seasons come from the index's `trailing_year`, cleared only after the season is
   republished as past; the start is one-shot per load and the 10 s timer covers a hidden
   tab. Store, content-drawn, fallback and guard tests passed (113). Findings 5, 15, 16.
5. **Progress lines**: one daemon thread per run, ended on close and on an exception; no
   nested locks; flush bounded at 2 s. `test_run_lines.py` and `test_match_order.py`
   passed (67, 3.9 s). Findings 1, 8.
6. **Match-ordering rule**: old against new over 2,716 events. Findings 6, 7.
7. **Guards and history**: `PINNED` matches the list; both new entries carry their
   backing; no check left `make ship`; `check_prepared.py` cannot pass for want of a live
   season; no added test reaches the network. Findings 10, 11, 12, 13.
8. **Going back**: `d456985` reads only its own sources' records and named settings, so
   `failures/api.json` and the five settings are ignored; a rollback rebuilds the image, so
   the old start line returns. Requirement F12.3 is met.
