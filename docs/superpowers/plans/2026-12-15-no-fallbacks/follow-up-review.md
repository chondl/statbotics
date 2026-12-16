# Review of the follow-up change (the store wait, the stall frames, the Makefile spans)

Written Tue 12-15 19:09 PT. Subject: `git diff origin/cph-staging...HEAD` on
`fix/blank-second-load` at commit `ef06ef57` (commits `c961da39`, `e69716bf`, `ef06ef57`).
The commit being added after them (a read that throws ends in the status line) is not
reviewed here.

Terms used below: the **store** is the browser's IndexedDB; the **store wait** is
`STORE_WAIT_MS` (2 s); a **silent store** is one that has not answered within the store
wait; the **store-silent report** is the collector's warning for it.

## Verdict

Nothing found blocks the ship. The store wait does what it says: a late answer of the
store is never used, the page draws once, and no promise is left unhandled. Four findings
to fix soon after, four minor.

| Severity | Count |
|---|---|
| blocks the ship | 0 |
| fix soon after | 4 |
| minor | 4 |

## How it was checked

- Read the three commits and the code they touch.
- A small experiment against the committed `store.ts` and `teamYear.ts` (fakes, a virtual
  clock; no file of the tree changed). Its figures are quoted in the findings.
- `make -n` of `runs`, `api-latency`, `pause-cron` and `bill-services`, with no value and
  with `HOURS=2 DAYS=9`.
- The store wait's unit tests (`node --test tests/store.test.mjs`, the six tests named
  "a store that…" and "every page read ends…"): pass, 0.26 s.
- Not run: the page suite (the author holds its lock), the backend suite, the rig suite.

## Fix soon after

### 1. The store waits of one page add up: the current-season team page sends its first request after 4 s and has its data after 6 s plus three network stages

Each look at the store waits the whole store wait anew; nothing remembers that the store
was silent a moment ago. On the current-season team page the looks come one after
another: `peekStored` of the season part (`readCurrentTeamYear`, `teamYear.ts:63`), then
the read of the season part, then the reads of the event files its row names.

Experiment, a store that never answers, virtual clock: `team/254` and the season part are
requested at 4 s, the event file at 6 s, the page has its data at 6 s plus the three
network reads. `storeSilent` was called 4 times.

The comment at `STORE_WAIT_MS` says the bound "leaves the page drawn well inside the page
collector's own bound (CONTENT_DRAWN_LIMIT_MS, 10 s)". For this page that holds only when
the three network stages together take under 4 s. Past it the collector starts at its
bound and the idle set does not start. The Teams page (one look) is as the comment says.

A store found silent could be treated as silent for the rest of the page load (one wait,
not one per look). That is a design choice, not made here.

### 2. The store-silent report says "the visitor saw the data", which is not always so

`getRecord` is the one place that reports, and three callers reach it:
`load` (a page read), `peekStored` and `holdsCurrent` (the idle set's `headStart`). The
report's title is "Page read past a browser store that did not answer: <path>" and its
first step says "the visitor saw the data, read from the network after 2 s".

- When the network read then fails, the visitor saw the status line, not the data. Worse
  than before the change in one respect that the allowed-fallbacks entry does not say: the
  stored copy cannot be served either (`rec` is null), so the visitor gets the status line
  where a readable store would have given "Could not update… showing a copy from…".
  F15.3 names this loss for a store that cannot be read; the entry's `visible` text does
  not repeat it for a silent store.
- From `headStart` and `peekStored` no page read happened at all. Experiment:
  `headStart("home/listing")` with a silent store calls `storeSilent` with that path. With
  one fingerprint and one report per browser per UTC day, the single report a browser
  sends can name an idle-set file the visitor never opened, on a `page` that does not
  read it.

The report cannot tell these apart: it carries no tag for the caller or for how the read
ended.

### 3. With a silent store the idle set downloads every one of its files, held or not

`headStart` asks `holdsCurrent`, which answers false for a silent store, so
`prefetchFile` runs for each idle-set file even when the store holds a current copy
(experiment: one `prefetch home/listing` at 2 s). Before the change a held store sent
nothing here. The bytes go to the browser's cache and nothing is drawn wrongly; the cost
is the idle set's files once per visit for a browser whose store is slow or held. Not
named in the allowed-fallbacks entry or in `frontend/CLAUDE.md`.

### 4. The degradation is not in the design document its entry points to

The allowed-fallbacks entry for `makeStore.getRecord` now reads "cannot be read, or does
not answer within STORE_WAIT_MS" and gives
`2026-12-11-no-fallbacks-design-requirements.md#f15-…` as `decided_in`. F15.3 there says
only "A store that cannot be read … is read as empty"; it has no time bound, no 2 s, and
no report. The root `CLAUDE.md` rule is that a degradation is the owner's decision,
written in the design document. If the owner decided the store wait, F15.3 should say so
(the bound, the report, the loss of the stored copy when the network also fails, the idle
set's extra reads); if not, it belongs in
[the undecided degradations](undecided-degradations.md). Also, the entry's `snippet`
(`} catch (e) {`) is the handler for a store that throws; the silent branch is the
`if (rec === SILENT) … return null` above it, which no guard flags.

## Minor

### 5. No measured figure supports 2 s for a slow device

The page-load research
(`docs/superpowers/research/2026-12-11-page-load-performance/`) has no store open time and
no store read time as such ("the store read … not measured",
`page-load-performance-details.md:139`). What it has: frames of 51 ms and 119 ms in the
store's read (`after-the-build-details.md:228, 271`) and an awaited store write of 2 to
18 ms (`page-load-performance.md:512`), all on the harness machine. So "a store answers in
milliseconds" is measured for a desktop only. For a browser whose store takes longer than
the store wait, every load reads the network in place of a settled stored copy
(experiment: 3 loads, 3 network reads, where a readable store sends none), and the
store-silent report is the only instrument. Its count is bounded: one per browser per UTC
day (fingerprint `["store-silent"]`, one issue whatever the file), only from browsers
inside `SENTRY_REPORT_SHARE`; a browser whose localStorage is blocked sends one per page
load. So the count says how many browsers, not how many loads; the first step's "count
these against the page loads" overstates what it can show.

### 6. The page test waits out the production value of the store wait

`frontend/tests/pages/requests.test.mjs`, "a second load whose browser store does not
answer…": the second `pg.load(path, { how: "reload" })` sets no clock and the test never
moves one, so the test's length includes the real 2 s of `STORE_WAIT_MS`. The unit tests
are right (the timer is a dependency the test runs; no real time). The page test could
pause the page's clock and run it forward by the store wait, as the content-drawn bound's
test does with `clock.runFor(CONTENT_DRAWN_LIMIT_MS)`.

### 7. `make api-latency` takes an empty string for a frame as a frame

`sentry_setup.py:797`: `top = [start[k] for k in STALL_TOP if start.get(k) is not None]`.
If Sentry answers `""` rather than null for an attribute a line lacks, an older line (the
joined `stack`) gives `top == ["", "", ""]`, which is truthy: the joined stack is not
read and the line prints " |  | ". The neighbouring code already allows for both
(`start["pipeline_open"] or "no run"`, `start["stack"] or ""`). What Sentry answers was
not checked (nothing outside the container was reached); `if start.get(k)` covers both.

### 8. Each look at the store leaves a 2 s timer that is never cleared

`storeAnswer` starts a timer per look and does not cancel it when the store answers. It
does no harm when it fires (the race is already decided; verified), also after the page
is left. It is noted because, in a page test with the clock paused and then run forward
past 2 s while a look at the store is still pending, the timer would win the race and
produce a store-silent report and a network read that depend on machine speed. No such
failure was observed (the page suite was not run).

## Checked, no defect

**The store wait.**

- A late answer of the store is discarded: experiment, the store answering a stale copy
  after the wait, gives the network's data, one draw, one network read, and a later read
  of the same file takes the memo (the network's data). The store's entry is overwritten
  by the network's fresher copy (`keep`), never the reverse.
- A late rejection of the store is handled (`Promise.race` holds it): no unhandled
  rejection in the experiment.
- Writes to the store are not awaited (`keep`), and the `v6_` clean-up runs in an idle
  callback of its own: a held store blocks neither.
- The memo shares one read per file, so one file has one wait however many callers.

**The stall frames.**

- At most `STACK_FRAMES` (40) attributes `stack_00` … `stack_39`, plus `frames`; the names
  are plain letters, digits and underscore.
- Each frame is file, line and function only (`stack_of`); no variable or argument.
- Every frame passes the mirror's scrubber: `sentry.api_line` scrubs the whole line and
  `scrub` walks the attribute values (a test holds it).
- `MAX_LINE_BYTES` is the documented maximum of a slow-request line, not of a stall line;
  the stall line's frames had no cap of their own before the change either.
- `make api-latency` asks for `stack_00`…`stack_02` and `stack`, and reads the joined
  stack when the three are absent (subject to finding 7).

**The Makefile.**

| Target | No value | `HOURS=2 DAYS=9` |
|---|---|---|
| `runs` | `--hours 24` | `--hours 2` |
| `api-latency` | `--hours 24` | `--hours 2` (HOURS wins; `DAYS=7` alone gives `--days 7`, by the test) |
| `pause-cron` | `--pause 6` | `--pause 2` |
| `bill`, `bill-services` | `INTERVAL 30 DAY` | `INTERVAL 9 DAY` |

`HOURS` and `DAYS` are used by no other target of the Makefile.

**The tests.** The store wait's unit tests fail on the code before the change (the
`timer` dependency is never called, and the read never ends). They use no real time. The
Makefile tests assert the exact arguments. The stall tests assert that `stack` is gone
and each frame is apart.
