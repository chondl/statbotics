# The seeing ship: adversarial review

Review of `git diff origin/cph-staging...HEAD` on `build/no-fallbacks`, finished Tue 12-15
02:05 PT, before the merge and `make ship`. It follows
[the build plan](../2026-12-15-no-fallbacks-plan.md) and
[the build record](build-record.md). Only defects that were verified are listed: by reading the
code, by the contained suites (backend 761 passed in 6.2 s, rig 166 passed in 8.4 s, frontend
unit files 93 passed; the page suite was not run), or by an experiment in the container.
Nothing outside the container was reached and no file but this one was created.

**Verdict: ship after one step, finding 1** (install the site's packages in the primary
checkout). Nothing else found would break production, stop a publish that happens today, or
show a visitor anything but the footer's release line. Findings 2 to 8 are to fix before the
failing ship; 9 to 17 are minor.

Counts: 1 blocks the ship, 7 fix before the failing ship, 9 minor.

## Findings

### 1. The primary checkout lacks the new site package, and `make ship` installs nothing

**Severity: blocks the ship** (the ship stops at `export-site`, before the roll; production is
not touched).

- Evidence: `frontend/package.json:22` adds `@sentry/browser` 11.27.0;
  `frontend/src/api/errorReports.ts:19` and `:227` import it. In the primary checkout
  (`/repos/popcornpenguins/statbotics`, on `cph-staging`) `frontend/node_modules` exists but
  has no `@sentry` folder.
- Experiment: `node -e "require.resolve('@sentry/browser', {paths: ['/repos/popcornpenguins/statbotics/frontend']})"`
  answers `MODULE_NOT_FOUND`; the same call for this lane resolves.
- `EXPORT_CMD` (`docs/superpowers/rig/deploy/Makefile:182`) runs `yarn export` only. No step of
  `ship` installs packages, and step 15 of the plan ("merge it, pull the primary checkout,
  `make ship`") names no install. `DEPLOY.md:162` lists installed packages as a prerequisite
  only.
- Smallest fix: after the pull, run `yarn install --frozen-lockfile` in the primary checkout's
  `frontend/`, then `make ship`. Lasting fix: make that command the first part of `EXPORT_CMD`.

### 2. A failure that recurs less often than its visibility time is a new Sentry error every time

**Severity: fix before the failing ship** (F13.2: "a standing failure costs one Sentry error").

- Evidence: `backend/src/failures/__init__.py:393-406` (`_standing`) counts as standing only a
  stored failure that is still visible, and `:472` drops a failure from the stored object once
  its visibility time has passed. The tick's visibility is 15 minutes
  (`backend/src/failures/sources.json`), but outside event dates the gate probes once an hour
  (`backend/src/data/router.py:308`), and the probe is the only place where
  `snapshot-unreadable`, `read-failed` (the manifest), `write-failed home` and the trailing
  probe's failures are recorded. Cycle sources are visible for 60 minutes and cycles can be
  hours apart.
- Experiment (`/tmp/claude-1000/s/048246113061/scratchpad/review/exp_sentry_volume.py`, the
  record on the in-memory private bucket, a moved clock, the sender replaced):
  - the tick failing at each hourly probe for 24 h: **24 Sentry errors**;
  - the tick failing at every tick for 24 h: 1 Sentry error (as designed);
  - a trailing cycle whose health check fails, one cycle every 2 h for 24 h: **12 Sentry
    errors**, and 12 more titled `failure check: cycle-trailing failed` when the failure check
    is asked every 5 minutes (`alert`, `:653-682`, forgets an item as soon as it leaves
    `failing`).
- Cost: one persistent fault met only at the hourly probe is up to 48 Sentry errors a day,
  about 1,440 a month of the 5,000. The three health checks known to fail on 2026 cost two
  Sentry errors for each trailing cycle until the window closes on Mon 12-28; that is small.
- Smallest fix: keep a failure in the stored object, and an entry in `_alerted.json`, for a
  fixed time after it was last seen (7 days, say) that is longer than any gap between runs,
  and let `_standing` and `alert` treat every stored entry as already reported; the failure
  check keeps judging by the visibility time. The quick partial fix is the tick's `visible`
  at 75 minutes.

### 3. A past season whose health check fails is reprocessed at every sweep visit and stays failing

**Severity: fix before the failing ship.**

- Evidence: `backend/src/data/invariants.py:130-132` records `health-check-failed` in the run
  the thread is in; a sweep's reprocess joins the sweep's run, so
  `backend/src/data/sweep.py:132-143` reads the health check's failure as a failed reprocess:
  it adds `reprocess:{year}` to the errors, sets `reprocessed` false and does not record the
  changed paths' ETags. The reprocess itself published (`process_year` records and goes on).
- Effect: the same paths answer 200 again at the season's next visit, so the season is
  reprocessed again, with its chained full current-season cycle, at every visit for as long as
  the check fails. The route answers 500 each time, and because `job-tba-sweep` is visible
  "until the season next reprocesses successfully" (`sources.json`,
  `failures/__init__.py:325-330`, `:469-470`), the failure check answers 503 for good.
- It will happen: `playoff_team_without_alliance` and `epa_pre_elim_mismatch` fail on 2026
  today (build record, step 13) and are not limited to live seasons
  (`backend/src/data/invariants_event.py:84-116`), so 2026 meets this at its first changed
  sweep visit after Mon 12-28. Whether any season from 2002 to 2025 fails a check is not
  known; `make health-check-live` covers only the live seasons.
- Smallest fix: in `sweep.py`, treat the reprocess as failed only when it raised or recorded a
  failure other than `health-check-failed`, and record the ETags otherwise; decide separately
  whether a past season's health check failure should hold the failure check at 503.

### 4. `/info` shows raw exception text in `TRAILING_STATUS`

**Severity: fix before the failing ship** (F4.3: the failure check's answer and `/info` hold
only source, kind, subject and times).

- Evidence: `backend/src/data/main.py:786` and `:870` store
  `error=f"{type(e).__name__}: {e}"` in `trailing/status.json`, and `backend/main.py:113`
  returns that object in the public `/info`. The text of a store error can name the R2
  storage host (botocore's connection errors quote the endpoint address, which holds the
  account id). The code predates this change, but the seeing ship is the one that makes the
  promise, and the trailing cycle now raises in more cases (a full cycle stops on a TBA fault).
- Smallest fix: store `type(e).__name__` only, as `router.py:421` now does for the gate's answer.

### 5. Three status lines report the wrong file and the wrong status, and the home page's are not reported at all

**Severity: fix before the failing ship** (F13.6: every status line a page shows, with the
prepared file's path and the answer's status). A visitor sees no difference.

- Evidence: `frontend/src/pagesContent/matches/noteworthy.tsx:162`,
  `frontend/src/pagesContent/matches/upcoming.tsx:132` and
  `frontend/src/pagesContent/team/summaryTabs.tsx:51` build their own `missing` result with a
  path of their own and no `httpStatus`, so the report says `network` whatever the answer was.
- The home page shows its status line through `MissingLine`
  (`frontend/src/pagesContent/home/parts.tsx:94`), which reports nothing; its error boundary
  (`frontend/src/pagesContent/home/contain.tsx:21-25`) catches a render error and only writes
  it to the console, so the keeper never sees it.
- Smallest fix: pass the reader's own result to `DataStatus` at the three places; give
  `MissingLine` a path and status and have it call `reportStatusLine`; report the caught error
  in `componentDidCatch`.

### 6. The test hook `failures.OBSERVED` grows for as long as the server runs

**Severity: fix before the failing ship.**

- Evidence: `backend/src/failures/__init__.py:79` is a module list appended to at every run's
  start (`:502`), every fail, note and clear (`:419`, `:427`, `:434`) and every escaped
  exception (`:443`); only the test fixture empties it. A cycle clears `tba-unreadable` once
  for each event's matches it reads (`backend/src/tba/read_tba.py`, `tba_main.readable`), so
  the list gains hundreds of entries a cycle. The growth in bytes was not measured.
- Smallest fix: `OBSERVED` is `None` outside tests and appended to only when set.

### 7. A failed record write at the tick's end drops the cycle the tick had scheduled

**Severity: fix before the failing ship.**

- Evidence: `backend/src/data/router.py:396-397`: the tick's run ends inside the `with`; when
  its end write raises `RecordUnwritable` (`failures/__init__.py:525`), the exception leaves
  the route before it returns, so the background tasks holding the cycle's call to itself are
  never run (the comment at `:399-401` says why the route avoids raising elsewhere). Outside
  event dates the next probe is an hour later, so one failed write to the private bucket
  delays that update by up to an hour. Long runs (`_held_run`, `:63`) do not start at all when
  the start write fails; that is the spec's rule ("a run whose record write fails fails").
- Smallest fix: catch `RecordUnwritable` around the tick's `with` and answer 500 with
  `background=background_tasks`, as the route already does for a recorded failure.

### 8. Two `kept` entries of the allowed-fallbacks list name tests that never reach their handler

**Severity: fix before the failing ship** (G1: each kept entry's test exercises its failure).

- `backend/src/data/avatars.py:133` (`make_icon`, `except Exception`): every bad input of the
  named test is refused before that line.
- `backend/src/data/main.py:676` (`except ReadTimeout: pass`): the named test replaces the
  whole of `_schedule_reset_curr_year`; no test mentions `ReadTimeout`.
- Three more entries name a test that reaches a neighbouring branch while another test does
  reach the handler (`snapshot.read_snapshot` refused: `test_snapshot_format.py:177`;
  `tba/main.open_run`: `test_tba_fetch.py:233-240`; `read_tba.get_event_alliances`:
  `test_playoffs.py:189-191`): repoint them.
- Smallest fix: a 40 by 40 PNG with a valid header and truncated data for the first; a
  `requests.get` that raises `ReadTimeout` for the second.

### 9. The ship's failure check can end `ship: failed (failure-check)` on the known 2026 health checks

**Severity: minor** (a true report, but it reads as a failed ship).

- Evidence: `failures/__init__.py:574-578`: a failure is standing only when first recorded
  before `since`; the record starts with this ship, so a trailing cycle that runs between the
  roll and the failure check (about six minutes: the ship check took five) records
  `health-check-failed 2026` as new. The cycle still publishes: `invariants.py:131-132` only
  records, and `data/main.py:706-711` marks the answer failed after the work.
- Verified as asked: the three failing checks only record. They stop no publish in this ship.
- Smallest fix: none needed; whoever reads the ship log should expect this line as possible.

### 10. The tick reads as late while one pipeline holds the lock for more than 15 minutes

**Severity: minor.**

- Evidence: `router.py:394-395` answers busy before entering the tick's run, so nothing is
  written, and the tick is late 15 minutes after its last finish (`sources.json`). A full
  current-season cycle followed at once by a full trailing cycle is 12 to 14 minutes by the
  details' own figures; a sweep's reprocess with its chained cycle is longer. The result is a
  503 and one Sentry error `failure check: tick late` each time.
- Smallest fix: write the tick's finish on a busy answer too, or raise the tick's lateness.

### 11. `reset_all_years` no longer keeps other pipelines out

**Severity: minor** (a manual operation; not part of this ship).

- Evidence: `router.py:73-77` is now a plain `def` and takes no lock; `reset_all_years`
  (`data/main.py:301-338`) never took `PIPELINE_LOCK`. On `origin/cph-staging` the route was
  `async def` and held the event loop for its whole run, which kept every tick and job out.
  Now ticks keep running and can start a partial current-season cycle beside it.
- Smallest fix: run it through `_held_run`, or state in the backfill guide that
  `make pause-cron` is required.

### 12. The legacy ping route writes the record on the event loop

**Severity: minor.**

- Evidence: `router.py:494-509` is `async def` and enters `failures.run("tick")`, whose end
  write reads and puts an R2 object (and can wait a second in `_pace`) on the event loop
  thread; a slow private bucket holds every request meanwhile, and a failed write turns the
  202 into a 500. It also moves the tick's `last_finished` without a tick having run. No page
  of the current site calls the route.
- Smallest fix: leave the ping outside the record (it schedules a real tick, which records).

### 13. A query string inside an error's text reaches Sentry

**Severity: minor** (F13.3 says no query string; none found today carries a secret).

- Experiment (`/tmp/claude-1000/s/048246113061/scratchpad/review/exp_sentry_init.py`, the real
  `sentry_sdk.init` against a local listener): with a message holding an R2 address and the
  TBA key in the text and in a frame's local variable, the key, both R2 keys and the R2 host
  were removed and no frame variable, user or IP address was sent; the text
  `?X-Amz-Signature=abc` after the removed host was sent, and so was `server_name`.
  The same run shows `init` works with the production settings and a refused send prints
  `sentry: not sent: network` and raises nothing.
- Smallest fix: in `sentry.scrub`, cut `?…` from anything shaped like a URL; set
  `server_name=""` in `init`.

### 14. The route cap counts by the error's text

**Severity: minor.**

- Evidence: `backend/src/failures/sentry.py:212` keys the cap on `(type, text, top frame,
  day)`. Experiment: 200 errors differing only in their text were 200 Sentry errors. No route
  was found that reaches the cap with text a caller controls: the public API and site routes
  catch everything in `src/utils/decorators.py:8-35` and answer 500 themselves, so they send
  nothing to Sentry at all.
- Smallest fix: key on type and top frame only.

### 15. One unprintable error kept before the collector starts loses the whole batch

**Severity: minor.**

- Evidence: `frontend/src/api/errorReports.ts:76-77`: `String(error)` throws on an object with
  no prototype, inside `start()`'s loop over the kept errors (`:206`), so later kept errors and
  waiting status lines are not sent. Experiment (sub-agent,
  `/tmp/claude-1000/s/048246113061/scratchpad/fe-review/nullproto.mjs`): `start rejected:
  Cannot convert object to primitive value`, nothing sent. The page is unaffected.
- Smallest fix: a `try` around `String(error)` that returns a fixed text.

### 16. `make sentry-test` cannot fail

**Severity: minor.**

- Evidence: `docs/superpowers/rig/deploy/sentry_report.py` (`test` returns 0 when the send
  fails) and `backend/src/failures/sentry.py:223-228` (`--test` returns 0 because `_send`
  swallows the failure). The command whose job is to prove delivery reports success with
  nothing delivered; step 18 of the plan reads the errors back, which covers it by hand.
- Smallest fix: exit 1 in the two test modes when the send was not accepted.

### 17. Smaller weaknesses in the guards

**Severity: minor.**

- `backend/tests/test_allowed_fallbacks.py:265-274` matches a site by file, function, snippet
  and kind with no line: `snapshot.read_snapshot` has two identical handlers, one `kept` and
  one `baseline`, and which is which is undefined.
- `backend/scripts/check_health.py` (run by `make health-check-live`) is outside the guard's
  scope; it has no flagged site today.
- `backend/tests/test_tba_cache.py:415-421` would pass if `hydrate` stopped blocking the
  upload (it only looks for `WARNING`).
- The `tba/main.open_run` entry says in its own condition that the spec did not decide it;
  `failures.in_run()` makes the handler unnecessary (`backend/src/tba/main.py:176`).

## What was checked, by hunt area

1. **Production at and after `make ship`.** `settings.py` against `deploy.sh`, the roll's
   three settings and the Dockerfile's `CMD`; `settings_check.py` (names only, before the
   roll); a revision missing a setting never takes traffic, so the roll fails safely. The real
   `sentry_sdk.init` with production-shaped settings (finding 13's experiment). Every
   `settings.required` name is in `REQUIRED_SERVICE`. The five scheduled routes in ordinary
   operation: none answers 500 or raises unless a failure is recorded; the snapshot's model
   fingerprint is unchanged by this diff, so the first tick loads both snapshots and starts no
   full cycle. The lock: busy skips write nothing; runs are entered after the lock; no
   `failures.current()` is reached from a pool thread. The record: one read and one put a
   tick, R2 timeouts 5 s and 20 s with five tries, far inside the 1800 s deadline (findings 7,
   10, 12). The failure check: plain `def`, never raises in `verdict`, eleven small reads. The
   export's six settings against `EXPORT_CMD` and `ship.env` (loaded `next.config.js` with the
   real values: accepted). The ship's second part (finding 9); `--commit` against the meta and
   `/info`. Going back: the previous release ignores the new settings, the new keys of
   `builds.json`, the `unsettled` field of the trailing season's files and the private bucket.
   Found: 1.
2. **Behaviour beyond the promise.** `tba/main.py`, `read_tba.py`, `data/tba.py`,
   `data/main.py`, `sweep.py`, `router.py`, `snapshot.py`, `site_store.py`, `storage.py`,
   `home.py`: a 404 for alliances or rankings and a 304 keep what is stored, as before; a
   `null` rankings answer is none; an offseason event TBA does not answer for keeps its
   inclusion; health check failures only record. What changed is what F2 and F4.6 assign to
   this ship (a full cycle stops on a TBA fault instead of publishing from nothing; an absent
   or refused snapshot starts a full cycle; an unreadable one fails the tick). No failing-ship
   behaviour found (no stop on a storage failure, no route removed, icon files still written
   to both stores). Found: 3, 11.
3. **Sentry volume and secrets.** Findings 2, 4, 13, 14. The page caps were read and tested by
   the sub-agent: one report per fingerprint per browser per day, five per page load, also
   with storage blocked; fingerprints hold no time, query or build id.
4. **The page collector.** The keeper is four statements and under 400 bytes; Sentry's
   library is a type import and one dynamic import after the first reads; nothing runs during
   the export; `utils.tsx` is unchanged against `origin/cph-staging`; no new request to the
   mirror's server; the `fetch(` and import lists are unchanged. Found: 5, 15.
5. **Guards.** Every changed test file under `backend/tests` and `rig/deploy` compared with
   `origin/cph-staging`: no assertion loosened or skipped; the conftest still refuses Google,
   TBA and the R2 settings, and its new fixtures open no run. The 12 `kept` entries each
   checked against their test. Found: 8, 16, 17.
6. **Tests.** No test reaches the network (fakes bind port 0 or use 127.0.0.1:9), none waits
   on a production timer, none depends on today's date, the trailing close or the year change.
   Found: none.
