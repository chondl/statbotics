# No fallbacks: code-grounded adversarial review

Review of [the no-fallbacks design](2026-12-11-no-fallbacks-design.md) and
[its details file](2026-12-11-no-fallbacks-design-details.md) against
[the fallback audit](../research/2026-12-11-fallback-audit/fallback-audit.md), the code of
`cph-staging` at `8f67bc0` (the state the design starts from) and the rule files. Written
Fri 2026-12-11 23:25 PT. Terms are the design's. Outside systems and failure modes belong to
the other review; where a defect here touches one, only the part the code shows is claimed.

Every defect below was checked against the file named in its evidence. Counts come from a
syntax-tree and pattern count over `8f67bc0`; the production reading is one GET of
`https://api-statbotics.popcornpenguins.com/info` on Fri 12-11 23:20 PT.

## Defects, most serious first

### 1. The failure record can lose failures, and the design does not say what happens when it does

**Where:** R4.1, R4.3, "New entities and identifiers" (the failure record).

**Evidence.**

- The failure record is one object in Google's storage, and the design files "every read
  and write failure" of Google's storage in it (details, "Outside systems: the fakes"). A
  failure of Google's storage cannot be written to Google's storage. The design does not
  say what `record_failure` does when its own write fails. The two possible builds are a
  catch that carries on (a fallback, and the failure is lost) or a raise that replaces the
  original error.
- A process that is killed records nothing. That is the failure mode of M13 itself
  (gunicorn kills the worker). R4.3's lateness rule covers a scheduled source, but a cycle
  is not one: the gate starts it as a background call whose answer is discarded
  (`backend/src/data/router.py`, `update_curr_year_background`: `requests.get(...)` with no
  status read), and cycles run only when TBA changed, so no "last success older than its
  schedule allows" can be stated for them. A cycle that dies from memory or a timeout at
  every attempt leaves no entry and no late source.
- "An entry closes when its source next succeeds" makes a failure that comes and goes
  invisible to the failure check: an entry opened by one tick and closed by the next is
  never open when the check runs. The schedule of `statbotics-health` is not given, so the
  window cannot be judged. `count` keeps the history, but no requirement fails on it.
- `record_failure(source, ...)` and `record_success(source)` each write the one object.
  R1.1 gives a source per file (`cycle:2027:events/all`), R4.1 says an entry closes on
  success, and R1.7 has the public API's read path record (M18). So a cycle makes one
  conditional write per file it owns, from up to 32 upload threads
  (`storage.py`, `UPLOAD_WORKERS = 32`), and a failing API request path writes once per
  request. The design's own table lists generation preconditions as believed, not seen; the
  write rate one object accepts is not addressed at all.

**Smallest fix.** State the outcome when the record cannot be written (the original error
still fails its caller, and the lost write is itself seen, for example by the answer of the
scheduled call). Open an entry when a cycle or job starts and close it when it ends, so a
killed process leaves an open entry. Make the failure check fail on an entry that opened
since the check last ran, whether or not it has closed. Collect a cycle's outcomes in memory
and write the record once per cycle.

### 2. The checks inside `make ship` fail from the first ship, on failures the ship did not cause

**Where:** R4.1, R4.3, R4.4, Change-over step 1 ("Behaviour does not change").

**Evidence.**

- Production `/info` on Fri 12-11 23:20 PT reads
  `"INVARIANTS":{"ca_team_without_half":{"year":2027,"count":2,"examples":["12476","7335"]}}`.
  R4.1 moves every `/info` flag, health check results included, into the failure record;
  R4.3 fails on an open entry; R4.4 makes `make ship` exit non-zero. A health check that
  fails on data stays open until the data changes, so every ship exits non-zero until
  someone fixes two teams' location data.
- The nightly blob collection fails every night (M13) and its fix is in U2, which ships at
  step 2. Between step 1 and the first night after step 2, the failure check fails.
- R2.2 keeps the TBA catches and records each unreadable answer. When such an entry closes
  is not defined (the answer is cached and not asked for again), so it can stay open.
- `make reprocess-year` pauses all five schedulers for the length of its job
  (`Makefile` `pause-cron`); R4.3 says a paused scheduler shows as late.
- `DEPLOY.md` §2 asks for a clean ship; the root `CLAUDE.md` has agents ship without
  asking. An agent facing a ship that always exits non-zero will learn to ignore the exit,
  or will "fix" the check.

**Smallest fix.** Say which entries fail a ship: for example those opened after the ship
began, plus any season-data entry. Say what a standing, known entry is (a health check
failing on data) and how it is acknowledged, as an owner's choice with its backing, since it
adds a state. Say when an R2.2 entry closes. Correct step 1's "Behaviour does not change".

### 3. R5 depends on `PROD`, which itself defaults to off

**Where:** R5.1, R5.2, G3.

**Evidence.** `backend/src/constants.py:5`: `PROD = os.getenv("PROD", "False") == "True"`.
Everything R5 calls "production" is decided by it. With `PROD` unset the code is in local
mode: bucket `site_dev_v1` (`storage.py:42`), `BACKEND_URL` `http://localhost:8001`
(`constants.py:14-16`) and the in-memory `FakeMirror`, whose writes vanish
(`site_store.py`, `mirror_mode()` returns `"fake"`). A job created without `PROD=True`
would run a whole reprocess and write the R2 side nowhere. The helper cannot raise
unconditionally either: the test suites import these modules with none of the settings set
and rely on the fake mode. The design names seven settings and never mentions `PROD`.

**Smallest fix.** Add an outcome: the mode is stated, never defaulted (`PROD` must be
exactly `True` or `False`; the image's start command and each job's command fail when it is
unset), and say that the required settings are required when `PROD` is `True`. Add `PROD`
to R5.3's comparison.

### 4. The failure check cannot answer while a cycle runs

**Where:** R4.3, R4.4, choice C.

**Evidence.** The server is one gunicorn worker (`backend/Dockerfile`: `-w 1`). The cycle
routes are `async def` and call the pipeline synchronously (`router.py`:
`update_curr_year_endpoint`, `reset_curr_year_endpoint`, `revalidate_tba_endpoint`,
`refresh_teams_endpoint`), so the event loop is held for the whole cycle; the file's own
comment on the trailing routes says plain `def` is what keeps the loop serving. The design
gives a partial cycle as 10 to 51 s and a full one as four to six minutes. During those,
`GET /v3/data/health` gets no answer. The design does not say what a timeout of the route
means to `make ship`, to `make health` or to the scheduled call. R9.1 moves only the blob
collection off the event loop.

**Smallest fix.** State the outcome: the failure check answers while any pipeline runs
(verified by a test that holds a cycle and calls the route), and say that no answer counts
as failing only after a stated number of tries.

### 5. The units are not independent, and the interfaces between them are not fixed

**Where:** "Units of work" in both files.

**Evidence.**

- **U7 runs beside the units whose code it lists.** U7 fills the allowed-fallbacks list
  from today's code and starts "first", in parallel with U1, U4, U5 and U6, with U2 and U3
  soon after. Those units remove or move the very handlers the entries anchor to ("the
  enclosing function and a snippet"), in worktrees where the list does not exist. "Each
  unit edits only its own entries" cannot be done. At the join the guards fail on every
  moved anchor.
- **Files with two owners.** `backend/src/google/storage.py`: U2, U4 (the `GCS_BUCKET`
  default is line 42 of it, and U4 does not own the file) and U8. `site_store.py`: U2 owns
  "the live-copy sync"; the mirror mode R5.1 removes (`mirror_mode`, `_backend`) has no
  owner. `backend/src/data/invariants.py`: U1 and U3. `backend/src/data/router.py`: U2 and
  U8 (the ping route). `backend/src/constants.py`: U4, and U7 for R9.2's comment. The
  deploy `Makefile`: U6, U4 (`reprocess-year`) and U1 (`make health`). `deploy.sh`: U6 and
  U4. `test_rollover_rehearsal.py`: U2 (R1.6) and U7 (G2's awkward cases live in its
  fixture, `TEAMS` at line 59). The root `CLAUDE.md`: U7, and choice A's edits (U6 or U8).
- **Requirements with no owner.** R6 is U5, which owns frontend files only. R6.2's "every
  index the pipeline writes carries it" (`test_manifest_integrity.py`) and the health
  checks of R6.3 and R6.4 (`test_invariants.py`) are backend work.
- **Interfaces left open.** The record's source names are given by three examples, not a
  grammar or a list; U2, U3 and U6 each invent names, and U1's lateness rule needs to know
  every scheduled source and its interval. Where R4.2's per-season health check results
  are kept is not said. The failure check's `late` and `open` items have no shape. The
  retry setting of choice B option 2 has no name.

**Smallest fix.** Land U7's guards and list first, as U1's first commit is landed first.
Give each shared file one owner, or name the exact function each unit may touch. Assign the
backend parts of R6. Fix the source grammar, the list of scheduled sources with their
intervals (one file both `deploy.sh` and the failure check read, since the schedules are in
`deploy.sh` today), and the store of R4.2.

### 6. The allowed-fallbacks list starts very large, and its guards can be satisfied without stopping anything

**Where:** G1, G3.

**Evidence, counts at `8f67bc0`.**

| What the guards flag | Count |
|---|---|
| Python handlers with no `raise` in the body: `backend/src` 58, `backend/main.py` 2, `rig/deploy/*.py` 10 | 70 |
| The same in `backend/scripts` (not in the design's scope) | 2 |
| `catch` blocks in `frontend/src` 44, `.catch(` handlers 11 | 55 |
| `?? []`, `\|\| []`, `?? {}`, `\|\| {}` in all of `frontend/src` | 51 |
| The same in `frontend/src/api/**`, the guard's stated scope | 5 |
| Environment reads in `backend/src` (10) and the frontend (6, four with a default) | 16 |

The design's "about 68" and "52" agree with this; its "42 `catch`" leaves out the `.catch(`
handlers it says the guard sees. Its 52 defaults are counted over all of `frontend/src`,
while the guard looks only in `frontend/src/api/**`, where there are 5: "each becomes an
entry or is removed" cannot hold for the other 46 without the guard seeing them.

- The list starts with between 130 and 180 entries. Each must name "its test", and the
  guard fails on "an entry whose test does not exist". The audit found many of these with
  no test (D5 is one). U7 must write over a hundred tests or name tests that exist and
  show nothing; the guard checks only that the name exists.
- The 32 masking fallbacks are on the list from U7's first commit until their unit removes
  them. The list has no kind for "to be removed" and no field naming the requirement that
  removes it, so the guard cannot tell a kept fallback from one awaiting its fix.
- **The list can grow freely.** The model it "follows", `serverExceptions.ts`, is kept by
  `guards.test.mjs:147`, `assert.equal(exports.length, 2)`: a fixed number. Nothing fixes
  the allowed-fallbacks list. An agent that adds a catch adds an entry and a test name in
  the same change, and every guard passes.
- **What passes every guard** (beyond what the design lists as unseen): a handler with a
  `raise` on one branch only (`except E: if strict: raise` then `return default`); a
  `return` inside `finally`; `contextlib.suppress`; a wrapper function that catches, with
  callers that use its `None` (the existing `_best_effort` pattern, moved to a new name
  with one entry covering every caller); `.then(ok, () => [])`; `Promise.allSettled`;
  `Array.isArray(x) ? x : []` if "a ternary to an empty value" is matched by text; and the
  215 `.get(key, default)` calls in `backend/src`. `if team_obj is None: continue`
  (`storage.py`, in the team page loop) is the M32 class of defect and is unseen.
- `|| true`, `2>/dev/null` and a `-` recipe prefix occur 17 times in the deploy `Makefile`
  and 14 times in `deploy.sh`; the new `statbotics-health` job would be created by the same
  `create ... 2>/dev/null || true` lines.

**Smallest fix.** Two kinds of entry. A kept fallback (the designed degradations and the
few masking ones kept by R2.2, R6.3, R6.4) carries a condition, a visibility and a test.
Everything else is a baseline: file, function and kind only, with no test, which may shrink
and never grow. The guard fails when the baseline grows, and when a kept entry does not
name the design document section that decided it (the guard checks the section exists).
State the guard's scope for defaults as all of `frontend/src`, or correct the count.

### 7. Choice A: the body is written for option 2, and "previous" is not defined

**Where:** R3, choice A, Change-over step 4, U6 and U8.

**Evidence.** R3.1 to R3.3 begin "Under the recommended option". The change-over's step 4,
U6's scope (R3.1, R3.2) and U8 exist only under option 2. Option 1 gets one sentence ("those
edits describe the rebuild and its check instead") with no target name, no check, no test
and no unit; option 3 does not say when C6 to C11 go or what replaces step 4. The owner
cannot see what is built under options 1 and 3.

"The previous shipped build" is not defined after a failed ship. `site_static.py` marks a
build shipped when the upload succeeds, before any check (`Makefile`, `ship-site`). If good
build A is followed by bad build B and a fix-forward C that is also bad, "previous" is B.
After `make site-reship-previous` has run, running it again puts the bad build back.

**Smallest fix.** Under each option list the requirements, units and change-over steps.
Define the build the way back restores as the last build whose three checks passed, and
record that in the archive.

### 8. Choice B: one option is missing, option 3 is described as milder than the code makes it, and option 2 has no figures

**Where:** choice B, R1.1.

**Evidence.**

- **A cause-level option is missing.** The current-season publish reads Noteworthy through
  DuckDB (`storage.py`, `get_noteworthy_matches`, from `src/db_duckdb`), that is from the
  tables the previous cycle published, since this cycle's tables go out in the same index
  write later (`_fold_parquet`, then `_publish`). The past-season publish renders the same
  list from the cycle's own objects with no read (`render_noteworthy(objs)` in
  `render_site_blobs`). Rendering the current season's list the same way removes the read
  that can fail. The design's own firm rule says to fix the writer; choice B offers only
  ways to cope with the failed read.
- **Option 3 says "one stale list for a tick".** The next tick runs a cycle only when its
  probe sees a change at TBA (`router.py`, `_curr_year_gate`: no new data answers
  `skipped`), and outside event dates the probe itself runs hourly. The cycle's snapshot is
  written after a partial publish, so nothing brings the next cycle forward. The list is
  stale until TBA next changes, not for a tick.
- "Marked for the next cycle" is new durable state that is not in "New entities and
  identifiers". Every side list is rendered at every cycle already, so the mark is either
  unneeded or is the thing that forces the next tick to run a cycle; the design does not
  say which.
- Option 2 gives no number of tries and no total wait, so its cost against the five-minute
  tick and the pipeline lock cannot be judged from the page.
- R1.4 says a failed cycle leaves its snapshot unwritten. The home files are written after
  the snapshot (`data/main.py:177-181` and `302-306`), so a home-file failure handled under
  option 1 or 2 cannot meet R1.4 as the code is ordered.

**Smallest fix.** Add the option "render from the cycle's own objects, so there is no read"
for each file where it applies, and say which files have no such option (those that need
other seasons). Correct option 3's cost. Give option 2 its figures as a setting with a
value. Say where home files sit relative to the snapshot.

### 9. R4.7's Worker rule is not stated, and the counts it uses cannot decide alone

**Where:** R4.7, details "Verification" (`test_ship_check.py` "the Worker rule fails on its
own").

**Evidence.** `ship_check.py:286` prints, per Worker, "invocations in the last N min
(includes other visitors)". The two Workers it counts are `statbotics-proxy` and
`statbotics-blob-proxy` (`ship_check.py:222`). `statbotics-proxy` serves the API address
for every API client (`deploy.sh`, `MAP` in `deploy_cf_target`; `DEPLOY.md` line 13), so
its count rises whenever anyone calls the API. A rule "fails when the count rises" fails on
other people's traffic. The design gives no rule, so the test cannot be written from it.

**Smallest fix.** State the rule. The ship check already fails on any request its own
browser makes to the server; either that is the rule and the Worker counts go, or the count
is filtered to the site's and the data address's host names.

### 10. R4.6 leaves a missing current-season snapshot silent, and conflicts with D8

**Where:** R4.6, D8.

**Evidence.** `read_snapshot` (`snapshot.py:140-149`) returns `None` for absent, download
error and refused format alike, and four callers act on `None`: the gate
(`_curr_year_gate`: 200 `skipped`), the partial cycle (`_update_curr_year_held`: returns,
`PARTIAL_SKIPPED`), the trailing gate (`trailing_gate_action`: a full trailing cycle, D8)
and `_refresh_teams_held` (reads DuckDB instead, which its own comment says can be 30 s
old). R4.6 states what "unreadable" and "refused" do, not what "absent" does. In production
an absent current-season snapshot means every partial cycle is skipped until a full reset,
which is M24's harm; under R4.6 as written it still answers 200. D8 keeps "trailing
snapshot unreadable: a full trailing cycle" while R4.6 says "unreadable fails the cycle".

**Smallest fix.** A table of the three states against the four callers, with the outcome
and whether it enters the record.

### 11. R5.3 compares a script the ship does not run, and the R2 "off" mode's parts are not retired

**Where:** R5.1, R5.3, "Security" ("A missing setting stops a deploy at the server step"),
"Differences from the code as built".

**Evidence.**

- `make ship` rolls the service with `gcloud run services update --image` (`Makefile:186`),
  which keeps the live service's settings; `deploy.sh`'s `step_backend` is not on the ship
  path. R5.3's test compares `deploy.sh` with the helper, so it can pass while the live
  service lacks a setting.
- R5.1 ends the mode with the R2 mirror off. The parts built around that mode are not
  listed for removal: `mirror_mode()`'s `"off"` and every `if backend is None: return` in
  `site_store.py`; `require_service_mirror_mode` and `SERVICE_R2_MIRROR`; the Makefile's
  `job-mirror-check` and the `r2env` branch of `reprocess-year`; `r2_ready` and its two
  branches in `deploy.sh`; `/info` `R2_MIRROR`; the `mirror-env` order in the Makefile's
  comment. The first sits in a file U4 does not own.
- `test_startup.py` is listed under `make test-deploy`, which runs
  `python3 -m unittest discover` with the system Python and no backend packages
  (`Makefile:538`). It cannot run gunicorn or import the app.
- gunicorn binds its port before the worker imports the app, which is what the design's
  own start-up note saw. R5.2's outcome is right; it needs the settings read before
  gunicorn starts, and the test must be able to run that step with nothing installed.

**Smallest fix.** R5.3 compares the helper's list with what creates each process, and the
seeing ship reads the live service's settings names once before it rolls (a read-only
`gcloud run services describe`, in the checklist). List the "off" mode's parts under
"Differences". Put the start-up test under the backend suite, or state that the start
command's settings step runs with the standard library only.

### 12. Statements about the code that are wrong or out of date

| Where in the design | What the code shows |
|---|---|
| Opening: "The starting state is branch `build/page-load-3`"; "Out of scope: M32 … (branch `build/page-load-3`)" | The branch was merged: `cph-staging` is at `8f67bc0` (pull request 90). The spec's own worktree branch `spec/no-fallbacks` is at `70bca17`, without the fix batch, so a unit cut from it starts from the wrong state |
| Details, Cloud Scheduler row: "the five scheduled calls and their times (`deploy.sh`)" | `deploy.sh` `step_scheduler` creates four jobs. `statbotics-gc` is created by no file (`DEPLOY.md` §7 says `make schedule` creates four). The one job known to fail has its schedule in no code |
| G1: "42 `catch` in the frontend" | 44 `catch` blocks and 11 `.catch(` handlers, both of which the guard is said to see |
| G1: "52 empty-value defaults; each becomes an entry or is removed" | 51 in all of `frontend/src`; 5 inside the guard's scope `frontend/src/api/**` |
| R1.3: "the snapshot never records a team as published" | The snapshot holds the cycle's objects, not a record of what was published; the team gate infers from it (`_team_render_set`). The outcome wanted is R1.3's first half |
| R3.3, C10: "the 11 page routes … other than the two filtered ones" | `backend/src/site/` has 12 page routes and the router's root `/`. Removing 11 and keeping two leaves the count right only if the root is one of the 11 |
| G2: "check-prepared checks presence for every listed entity" as new | At `8f67bc0` `check_prepared.py` already checks `team/{n}` for every listed team in the team part files and reads a sample of 20. R4.8 does not say whether "presence" means named by the index or answering, which decides whether a ship makes tens of requests or one per team-season |
| R7.1: "Events keep their probe" | Two event reads fall through today: the probe, and a live read of an event the page takes as unsettled, which goes to the index on a miss (`store.ts`, `network`: `readLive` then `readWithAddress`). The second must stay too: the comment at `knownFresh` relies on it for an event that has just settled. "Principles this touches" says so; R7.1 does not |

### 13. Names: "health" is used for two things, and `record_success` already exists

**Where:** Terms, "New entities and identifiers".

**Evidence.** The design defines a **health check** as an invariant over a season's objects
and the **failure check** as the route. It then names the failure check's route
`/v3/data/health`, its target `make health`, its scheduler job `statbotics-health`, its
package `backend/src/health/`, and its object `health/failures.json`. `record_success`
exists in `backend/src/tba/cache.py:164` with another meaning (it records an ETag), and is
called from `sweep.py`, which U2 edits to call the new one.

**Smallest fix.** Name the route, target, job, package and object after the failure check.
Give the two functions names that cannot be taken for the TBA cache's.

### 14. The record's messages are public and are raw error text

**Where:** "New entities and identifiers", "Security".

**Evidence.** The record is in a public bucket, `/info` shows it and the 503 body lists the
open entries. Every existing flag it replaces is built as `f"{type(e).__name__}: {e}"`
(`site_store.py:594`, `home.py:551`, `router.py` in the gate's 500 body). The design
asserts the record "holds nothing that is not public" and gives no way it is kept so, and
no test.

**Smallest fix.** The record's `message` is the error's type and a fixed text chosen by the
caller; the full text goes to the log. One test asserts it.

### 15. Smaller gaps

- **R4.5, the sweep keeps its cursor on a failed season.** The audit asked only that a
  failed sweep be seen. Keeping the cursor means one season that always fails stops the
  round of all others (`sweep.py`, one season a day). That is a trade-off made in the body.
- **R8.2's end condition is a date.** Nothing says what enforces it; a guard that fails
  after a date fails a suite by the calendar.
- **Evidence objects** have no end: nothing deletes them (`gc_versioned_blobs` lists only
  `v2/`), the `{date}`'s time zone is not given, and two answers for one path on one day
  share a name.
- **The frontend's settings** have defaults too (`next.config.js:10-14`,
  `constants.tsx:11-16`; `BUCKET_URL` defaults to the production data address). R5 covers
  the backend only; G3's "anywhere" will list them without a requirement deciding them.

## Coverage of the audit's 61 items

All 61 appear in the details file's three tables (M1 to M32, D1 to D14, C1 to C15), and the
three documents of P10 are under R9.2. None is missing. Items mapped to a requirement that
does not yet fix the cause as written:

- **M24** (defect 10): the absent state still answers 200.
- **M31** (defect 9): no rule stated.
- **M5 to M8** (defect 3): the mode they depend on still defaults.
- **M13**: fixed for the blob collection; a killed process in general still records nothing
  (defect 1).
- **M4** for Noteworthy (defect 8): the read that fails could be removed.
- **M14 to M16**: kept with a stated reason and end condition, which is a legitimate
  disposition; when their entries close is undefined (defect 2).

Requirements that are a fallback or add one: `record_failure` when its write fails
(defect 1); entries that close themselves (defect 1); choice B option 3, which is offered to
the owner as a choice and so is legitimate, but is described as shorter-lived than it is
(defect 8).

## Per-lens dispositions

1. **Identity and entities.** Finding. The section "New entities and identifiers" exists.
   It lacks the grammar of a source name, the store of R4.2's per-season results, the mark
   of choice B option 3, the name of the whole-site archive, the schedule of
   `statbotics-health`, and the evidence object's date zone (defects 5, 8, 15).
2. **Single source of knowledge.** Finding. Each scheduled source's interval would exist in
   `deploy.sh` and again in the failure check's lateness rule, and `statbotics-gc`'s is in
   neither (defects 5, 12). The required settings exist in the helper, `deploy.sh` and the
   Makefile; R5.3's test guards that mirror, against the wrong side (defect 11).
3. **State layer and caching.** Finding. The failure record is new correctness-critical
   state; its write path, its loss and its write rate are not settled (defect 1). Checked:
   the record and the evidence are not caches of anything else, and no manual warming step
   is added.
4. **Config, secrets and environment.** Finding. `PROD` (defect 3). Checked: the settings
   helper is one typed surface with a named home; R5.4 removes a secret from source; no new
   secret is added; the design fails closed on a missing setting.
5. **Layering and placement.** Pass with one note. Checked: no new SDK, no route crosses an
   authentication line (every route here is public already), the health checks stay in
   `invariants.py`. Note: the API's read path writing to the pipeline's failure record
   (R1.7, M18) gives the public API a write to the pipeline's store on each failing
   request.
6. **Succession.** Finding. The R2 "off" mode's parts are not listed for retirement
   (defect 11). Checked: the `/info` flags, the way back's cluster under option 2 and the
   sentences of `CLAUDE.md` and `DEPLOY.md` are named for removal or edit; whether
   `make ship-check` stays as its own target is not said.
7. **Vocabulary and naming.** Finding. "health" and `record_success` (defect 13).
8. **Security invariants.** Finding, small. Raw error text reaches a public object and a
   client-bound body (defect 14). The design does state which invariants it touches (the
   tenet, secrets). Checked: no privileged action moves; no secret lands in a tracked file;
   evidence objects hold TBA's public answers only.
9. **Proportionality.** Findings, and one recommendation to cut. The named adversary is a
   careless coding agent, which this repository's history shows is real, so guards are
   warranted. The costs the design does not count: an allowed list of 130 to 180 entries
   with a test each (defect 6, cut to a baseline plus a short kept list); a ship that
   exits non-zero on standing failures (defect 2); a new state "acknowledged" if defect 2
   is fixed that way; one scheduler job, one alert policy and one calibration run as
   operator steps, which the design does list. R4.8 and G2's per-entity check in production
   is worth its cost only if "presence" is read from the index, as today's `team/{n}` check
   does.

## What a determined or careless agent could still do after this design

- Add a fallback with an entry and a test name in one change (defect 6).
- Write any of the unseen shapes listed under defect 6.
- Catch a failure, call `record_failure`, and carry on: the guard sees a handler that does
  not raise, but an entry "recorded in the failure record" reads as compliant, and the
  entry closes at the next success (defect 1).
- Weaken a guard by narrowing its scope constant or adding a path to an ignore list inside
  the guard's own file; nothing pins the guards' scope. A line in `test_documents.py`
  could pin the scope globs the way it pins the firm rule's text.
