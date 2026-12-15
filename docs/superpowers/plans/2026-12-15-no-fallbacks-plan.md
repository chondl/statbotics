# No fallbacks: build plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build the approved no-fallbacks design in three ships and a decommissioning: every
error reaches Sentry, work that never ran is seen through the failure record and the failure
check, the masking fallbacks are fixed at their cause, the way back and the blob addresses are
retired, releases record their commit, and two fallback guards stop new fallbacks. The seeing
ship and the failing ship go out the same night when the failing ship's gate holds.

**Architecture:** The server gains `src/failures/` (the failure record in the private bucket,
the failure check at `GET /v3/data/failures`, reporting through `sentry-sdk`) and
`src/settings.py`; every pipeline entry point runs inside `failures.run`. The rig gains a
standard-library Sentry sender, a Cloudflare object client for the private bucket, a ship that
builds both halves before it rolls, runs its checks after and keeps a ship log, and
`make sentry-setup`. The pages gain one collector (`errorReports.ts`, `@sentry/browser`
loaded after content is drawn), the release in the footer, and the status line where lists
used to go empty.

**Tech Stack:** Python 3.11 backend (FastAPI, pytest, boto3 for R2, `sentry-sdk`); Next.js 13
static export, TypeScript, `node:test`, Playwright page suite, `@sentry/browser`; rig scripts
in the Python standard library with `unittest`; GNU make and bash; GitHub Actions YAML.

**Spec:** [the short design](../specs/2026-12-11-no-fallbacks-design.md),
[the requirements](../specs/2026-12-11-no-fallbacks-design-requirements.md) and
[the details](../specs/2026-12-11-no-fallbacks-design-details.md). Every shape that crosses
between units is fixed in [the interfaces](2026-12-15-no-fallbacks-interfaces.md), whose terms
and section numbers this plan uses ("interfaces 3.3"). The plan's review is
[the plan review](2026-12-15-no-fallbacks-plan-review.md); its findings are folded in here.

## Global constraints

- **Pages read only static files**, with the exception worded exactly as the requirements'
  F13.6 gives it: a page may send error reports to Sentry and may fetch a team's robot photo
  from The Blue Alliance and the image host it names; it sends nothing else to any outside
  service. The robot photo helper stays exactly as it is.
- **`make ship` is the only deploy.** Units never ship, never run `gcloud`, `wrangler`,
  `make sentry-*`, or anything that reaches production, Cloudflare, Google Cloud, GitHub or
  Sentry. Only the coordinator does, at the steps this plan names.
- **Secrets are read from environment variables only** and never printed or written:
  `SENTRY_AUTH_TOKEN`, `POPCORNPENGUINS_CLOUDFLARE_API_TOKEN`, `TBA_AUTH_KEY`, the R2 key.
- **Sentry's free plan:** 5,000 errors a month, 5 GB of log lines, one uptime monitor, one cron
  monitor. Caps: a standing failure costs one error (F13.2); 10 errors a day per distinct route
  fault per process (`SENTRY_ERRORS_PER_DAY`); one page report per fingerprint per browser per
  day and 5 per page load (F13.6). Sentry being down never fails a run or a ship (F13.4).
- **Tests are fast and contained:** nothing reaches outside the container; no test's length is
  set by a production timer (`RETRY_WAIT_S`, `PUBLISH_READ_RETRY_S`, `failures.now()`,
  `site_store._now_ms`, the route cap's day, `failure_check.py --try-timeout` and
  `sentry_report.send`'s `timeout_s` are settings or clocks the tests set); a passing run
  prints little more than its count and time. The whole suite stays within a few minutes.
- **The release rule (F12.3):** the previous release can live with what the new one writes.
- Documents: plain, impersonal, the spec's names; Markdown cross-references as links.
- The review lens and the brief line of G5 are in every unit's brief and every review brief.

## Review focus

The five inputs no unit's main tests exercise that are most likely to bite a person, each
pinned by a test in the owning unit:

1. **Two server instances finishing one source's run in the same second** (a roll, or the
   uptime monitor waking a second instance): both changes survive, neither run fails. U1,
   `test_failures.py` "two instances writing one source keep both changes".
2. **A Sentry address that refuses or hangs** while a cycle records a failure, or while a ship
   step fails: the run and the ship end as they would without Sentry, with one printed line.
   U1 `test_sentry_server.py` "a refused or timed-out send is printed and the run's outcome is
   unchanged"; U6a `test_sentry_report.py` "a send that times out is printed" and
   `test_ship_target.py` "a report Sentry refuses is printed and the ship's exit code is
   unchanged".
3. **A browser with localStorage blocked** (private browsing): the collector still caps at 5
   reports per page load and draws per page load; nothing throws. U5-S,
   `errorReports.test.mjs` "with storage blocked, reports are capped per page load and nothing throws".
4. **An error whose text or stack frame holds a key or a storage host** (a boto3 error naming
   the R2 endpoint, a local variable holding the TBA key): nothing of it reaches Sentry, `/info`
   or the failure check. U1 `test_failures.py` F4.3/F13.3 test with the key in a frame's local
   variable too; U6a `test_ship_target.py` "a failing step's lines are sent with the TBA key and
   the Cloudflare token removed".
5. **The first ship after a long stay back** (the record exists but every daily source's last
   finish is old): the ship's failure check prints those as standing and passes. U1
   `test_failures.py` "a failure or lateness before `since` is standing"; U6a
   `test_failure_check.py` "a standing one is printed and does not fail".

## How the build runs

**Units** are cut by independence: each is built by one agent in its own worktree on
`build/nf-<unit>`, against the interfaces alone; the coordinator merges. File ownership and
the expected rebase conflicts are interfaces 11.

| When | Units that start together |
|---|---|
| after step 0 | U7, alone |
| after U7 has merged into `build/no-fallbacks` | seeing: U1, U4, U3, U2-S, U5-S, U6a, U6b, U6c; failing: U2-I, U5-F, U8 (its first task) |
| after U2-S has merged into `build/no-fallbacks` | U2-F, from that branch |
| after the seeing ship's merge | the coordinator rebases U2-I, U5-F and U8 onto `build/no-fallbacks-failing`; U8 does its second task |
| after the failing ship | U5-O, U7-R3; U8-C15 when F3.3 allows |

**Commands**, `<lane>` being the unit's worktree:

| Name | Command |
|---|---|
| B | `make -C <lane>/docs/superpowers/rig/deploy test-backend` |
| B1 | `uv run --directory <lane>/backend --no-project --python 3.11 --with-requirements requirements.txt --with pytest --with httpx==0.24.1 python -m pytest tests/<file> -q` |
| F | `make -C <lane>/docs/superpowers/rig/deploy test-frontend` |
| F1 | `node --test <lane>/frontend/tests/<file>` |
| D | `make -C <lane>/docs/superpowers/rig/deploy test-deploy` |
| D1 | `python3 -m unittest discover -s <lane>/docs/superpowers/rig/<folder> -p <file>` |
| P | `make -C <lane>/docs/superpowers/rig/deploy test-pages` (binds 6246 to 6248; one at a time) |
| all | `make -C <lane>/docs/superpowers/rig/deploy test` |

`PROD=False` comes from the conftest (interfaces 1.1), so B and B1 need no environment.
Set `UV_CACHE_DIR` to a private directory per unit. Frontend units run
`yarn install --frozen-lockfile` once in their own `frontend/` (step 0 adds a package).

**Measured on Mon 12-14 at about 23:40 PT**, at the branch head before step 0, in a container
with 8 CPUs and 12 GiB: B 601 tests, 6.6 s in pytest and 15.7 s with `uv`'s setup; F 15 s
(`node --test` 5.2 s, `tsc` 6.3 s, lint 3.4 s); D 39 tests, 0.3 s; P 55 tests, 135 s (36 s of
it the test export). All about 2 min 46 s. P dominates; new page tests join its existing
export rather than adding one.

**Rules for every unit.** Read the spec sections the unit cites, the whole interfaces page,
and [CLAUDE.md](../../../CLAUDE.md), [backend/CLAUDE.md](../../../backend/CLAUDE.md),
[frontend/CLAUDE.md](../../../frontend/CLAUDE.md). Do not change a shape of the interfaces; if
one is unworkable, take the nearest workable one and put it first in the report under
"Interface deviations". Tests first, named as below. Edit files only with the Edit and Write
tools; shell commands are one plain command with absolute paths, no `cd … &&`, no `rm` on
paths built from variables, no `eval`, no heredocs that write files, no `pkill -f`. Classify
every flagged site in the unit's files (interfaces 8) and leave the pins alone, reporting the
counts. A designed degradation neither the audit nor the spec decided is not shipped; it goes
in the report under "Undecided degradations". Finish with B, F or D (whichever the unit
touches) passing and lint clean, quoting the last lines. Report: branch, last commit, done,
not done, interface deviations, undecided degradations, the list's counts, files touched
outside ownership, what the coordinator does at the ship.

**Build record:** `docs/superpowers/plans/2026-12-15-no-fallbacks/build-record.md`, written by
the coordinator: each step done by hand, its command and the line that shows its result. Each
ship's output is its ship log (interfaces 7.2), kept in the primary checkout's ignored
`docs/superpowers/rig/deploy/ship-logs/`; the record names the file and quotes its last line,
`ship: ok` or `ship: failed (…)`. The gates read the ship logs.

---

## Ship 1: the seeing ship

**Carries** (change-over 2): F2, F4 (F4.6 included), F5 except F5.6's backend parts, F6.3's
writers, F9, F11.2, F12, F13, round 1 of G1, G2 except its rehearsal cases, G3 to G5; and,
before it, F11.1 and F11.3/F11.4. The plan adds the health checks of F2.4, F6.3 and F6.4 and
the event correction table's time zones (decision 3), run read-only against production first.
A visitor sees only the footer's release.

### U7 Guards and rules (lands first, alone)

Requirements: G1 round 1, G2's `for_each`, G3's test of the settings files, G4, G5 (its
`DEPLOY.md` line is U6a's), F9.1 in `backend/CLAUDE.md`, the rule that whoever merges ships at
once, the tenet's exception as worded in F13.6. Files: interfaces 11, row U7.

- [ ] Write `backend/tests/test_allowed_fallbacks.py` and `frontend/tests/fallbacks.test.mjs`:
      "no unlisted fallback"; "no stale entry"; "each kept entry's test and deciding section
      exist"; "counts equal their pins"; one sample test per allowed shape (named not-found to
      absent value, HTTP error to status in a rig check script, bounded retry that raises).
      Scope exactly as the details' guard table: Python handlers with no `raise` in
      `backend/src`, `backend/main.py`, `rig/deploy/*.py`, `rig/smoke/`, `rig/verify/`,
      `backend/scripts/make_location_tables.py`; frontend `catch` blocks and `.catch(` in
      `frontend/src`; empty-value defaults in `frontend/src/api/**`; environment reads with a
      default outside `backend/src/settings.py` and `frontend/next.config.js`. The Python
      guard also asserts the round-2 end state once the list's `"round"` key reads 2 and round
      3's at 3 (the coordinator sets the key at each ship). Run B1, F1: fail.
- [ ] Write `allowed_fallbacks.json` (`"round": 1`): every flagged site `baseline`, except the
      14 designed degradations' sites, F13.4's and the robot photo helper's catch (decided in
      F13.6), which are `kept` with their spec anchors, and M27's three `unfixed`. Run: pass.
      Commit.
- [ ] Write `backend/tests/test_documents.py`: "the firm rule, the lens and the guards' scope
      are in their files" (G4's and F13.6's exception text verbatim in the root `CLAUDE.md`,
      the lens in its "Fallbacks" section, the guards' globs as above); "no document promises a
      fallback to the site API" (F9.1, `backend/CLAUDE.md`); "`TBA_KEY` appears in no document".
      Edit the root `CLAUDE.md` (section "Fallbacks"; the tenet's exception; "The guards:";
      "whoever merges ships at once"; "`make ship-check` runs after it" becomes "the checks run
      inside `make ship`") and `backend/CLAUDE.md` (F9.1). B1 passes. Commit.
- [ ] Add `for_each` to `prepared_files.json` for `team/{n}` (`listed_team`) and the event file
      (`listed_event`); `test_declared_list.py` "every `for_each` file exists for every listed
      entity of the rehearsal". B passes. Commit.

### U1 Failure record and Sentry on the server

Requirements: F4.1 to F4.3, F13.1 to F13.3, the health checks of F2.4, F6.3 and F6.4 and their
read-only run against production (`check_health.py`), `RELEASE_COMMIT` and `FAILURES` in
`/info`, `invariants.last_results` gone (F5.7), F5.7's documents, the mirror targets' mentions
in `backend/CLAUDE.md` and `DATA-REFRESH.md`, and round 1's classification of `main.py`,
`invariants.py` and `invariants_event.py` to `kept` or fixed (round 2 requires them empty of
`baseline`). Files: interfaces 11, row U1. Produces interfaces 3, 4, 5.1.

- [ ] `test_failures.py`, against `private`, `failures.now()` and `RETRY_WAIT_S = 0`: "a killed
      run reads as not finished"; "a change seen with no finished cycle is late"; "an unreadable
      record, or an absent `_started.json`, is failing"; "a source with no object is late by its
      rule from `_started.json`"; "a run that raises writes its failures, `run-failed` and no
      finish"; "a nested run joins the outer one"; "a record write that fails fails the run";
      "a lost race re-applies the run's own change, then fails"; "two instances writing one
      source keep both changes"; "a failure stays visible for its window after a success"; "a
      swept season stays failing until a reprocess of that season succeeds"; "a failure or
      lateness before `since` is standing"; "a pause window holds lateness until its end; an
      expired one is ignored"; "a trailing cycle's health check results leave the current
      season's in place" (F4.2); "a failing fake whose error holds a Cloudflare R2 host and the
      TBA key, in its message and in a frame's local variable, sends neither to Sentry, the
      failure check's answer or `/info`"; "a failure first recorded is one Sentry error with its
      traceback, release, source, kind and subject"; "the same failure at the next run is a
      Sentry log line"; "a source found newly late is one Sentry error, and none the next time
      it is asked"; "a note is a Sentry log line". B1: fail.
- [ ] Implement `src/failures/__init__.py` (interfaces 3.3). B1 passes. Commit.
- [ ] `test_sentry_server.py`: "the eleventh error of one kind in a day from a route is a
      Sentry log line" (the day a clock); "a refused or timed-out send is printed and the run's
      outcome is unchanged"; "no request header, query string or user reaches the sender";
      "`init` is idempotent and sends nothing with an empty `SENTRY_DSN`". Implement
      `src/failures/sentry.py` (interfaces 5.1) and its `--test` entry. Commit.
- [ ] `test_failure_route.py`: "the failure check answers 200 or 503 with interfaces 4's shape";
      "the failure check answers while a cycle is held" (a stand-in holding `PIPELINE_LOCK` on
      another thread). `test_info_and_api_page.py`: "`/info` shows `RELEASE_COMMIT` and
      `FAILURES`"; "`/info` has none of the old flags". Implement `route.py`; in `main.py` mount
      it, call `sentry.init()`, send uncaught route errors through `route_error`; classify
      `main.py`'s two handlers. Commit.
- [ ] `test_invariants.py`: "an unknown district, an event without valid dates and an invalid
      time zone each fail"; "a failing health check records `health-check-failed` with the
      season". `test_check_health.py` (against `fake_gcs.py` holding a snapshot made with
      `snapshot.serialize`): "every failing check is printed and the exit is 1; all holding
      prints `health: ok`". Implement in `invariants.py`, `invariants_event.py` and
      `backend/scripts/check_health.py` (downloads `snapshot.snapshot_key(year)` for the live
      seasons, `snapshot.deserialize`, runs every health check, writes nothing). Update
      `backend/CLAUDE.md` and `DATA-REFRESH.md` (the failure check instead of the flags; no
      removed make target named). B passes. Commit.

### U4 Settings

Requirements: F5.1, F5.2, F9.1's `HIST_EPOCH` comment, G3's backend half. Files: interfaces 11,
row U4. Produces interfaces 1.1.

- [ ] `test_settings.py`: "`PROD` unset or not exactly True or False refuses"; "each required
      setting, missing in production, raises naming it"; "tunables take their listed defaults";
      "`--list service`, `--list job` and `--list roll` print exactly interfaces 1.1's names";
      "the `HIST_EPOCH` comment promises no fallback to the site API". `test_startup.py`: "the
      start command exits before gunicorn starts" (the `CMD`'s settings step with a missing
      setting in a subprocess; exit 1 and the named setting; gunicorn never imported). B1: fail.
- [ ] Implement `settings.py`; `constants.py` reads `PROD` through `mode()` and `BACKEND_URL`
      through `required`, its `HIST_EPOCH` comment no longer promises the site API; the
      `Dockerfile`'s `CMD` runs `python3 -m src.settings --check server` then `exec gunicorn`.
      B passes. Commit.

### U3 TBA and location data

Requirements: F2.1 to F2.5, F5.5's code (the backend's key), F6.4's correction table, F11.1's
builder, round 1 for `data/tba.py`. Files: interfaces 11, row U3. Consumes interfaces 3.3
(`failures.current()`), 2 (evidence key).

- [ ] Extend `fake_tba.py` with `status(path, code)` and `timeout(path)`, its `SEEN` (null
      alliances and partial lists, 2026isios, Tue 12-08) and `BELIEVED` (401, 403, 429 and
      timeouts as TBA documents them) lists.
- [ ] Tests (backend): `test_offseason_ingest.py` "an outage or a 429 keeps the previous
      inclusion and is a note"; "a 404 or an empty list is not viable"; "an unparseable match is
      not counted and is a failure"; "the failure clears with a readable answer or 48 hours
      after the event"; "an event correction table entry replaces TBA's time zone".
      `test_tba_fetch.py` "an outage keeps the stored rankings"; "a 401 or 403 is
      `tba-rejected`"; "an unidentifiable ranking row is a failure"; "an outage leaves the
      viability probe without a result" (the details place it in `test_tba_sweep.py`, U2-S's
      file; the probe's code is U3's); "no TBA key in the backend's source" (no 64-character key
      literal under `backend/src`). `test_tba_evidence.py` "one object per distinct body per
      path per day, with four headers, never the request's"; "a body not JSON or over 1 MB is
      refused with a note". B1: fail.
- [ ] Implement in `src/tba/main.py` and `read_tba.py` one answer type telling outage, 429,
      401/403, "no such thing" and unreadable apart; the `AUTH_KEY` literal leaves
      `src/tba/constants.py` (the key comes only from `settings.required("TBA_AUTH_KEY")`);
      evidence writes through `site_store.private()`. Commit.
- [ ] `test_locations.py` "a team FIRST has no address for is placed by TBA's city, as an
      event's city is"; "a team neither places fails the builder, naming it"; the existing
      "tables equal their remake from evidence" passes. Implement in
      `make_location_tables.py`. B passes. Commit.

### U2-S Publish path, seeing part

Requirements: F4.5, F4.6, F4.9, F11.2, every entry point of interfaces 3.3's table run in its
source, F5.7's module globals, F6.3's writers, the evidence deletion of F2.5 in the blob
collection. Files: interfaces 11, row U2-S. Consumes interfaces 3.3. Does not edit
`avatars.py` or `icons.py` (U2-I's): the icon update's run is entered in `router.py`.

- [ ] Tests (backend, asserting through `failures_seen`): `test_route_failures.py` (new) "a
      tick whose gate probe or sync failed answers 5xx"; "a failed reprocess answers 5xx and
      keeps the season failing"; "a failed blob collection answers 5xx"; "a failed team refresh
      answers 5xx"; "a failed icon update answers 5xx" (`avatars.update_icons` replaced by one
      that raises); "every entry point of the table runs in its source, and a busy skip writes
      nothing". `test_gc.py` (new) "the collection finishes and the server answers meanwhile";
      "the blob collection deletes evidence of a closed season". `test_snapshot_format.py`
      "each of the three states gives its outcome at each caller". `test_rollover_rehearsal.py`
      "the live seasons' season-wide files carry their windows". B1: fail.
- [ ] Implement: pipeline routes in `src/data/router.py` become plain `def` and enter their
      runs; `reprocess_year` calls `sentry.init()` and enters `job-reprocess` with its season;
      `read_snapshot` returns `Absent | Unreadable | Refused | Loaded` and the gate starts a
      full cycle for absent or refused (F4.6's table); the tick calls `failures.change_seen`
      and treats a set `chain_pending` as a change seen; the module globals `seed_incomplete`,
      `publish_skipped`, `partial_skipped`, `home.last_error`, `site_store.live_copies_error`
      go, each condition becoming `run.fail` or `run.note`; windows written into the current
      and trailing seasons' season-wide files. B passes. Commit.

### U5-S Pages, seeing part

Requirements: F5.4, F12.1's footer and meta, F13.6, the collector's line in
`frontend/CLAUDE.md`. Files: interfaces 11, row U5-S. Produces interfaces 5.4, 6.1.

- [ ] `errorReports.test.mjs` (fake transport, fake storage, a clock): "an uncaught error and a
      status line each make one report, with the path and status"; "a second identical error the
      same day sends nothing; a sixth report in one page load sends nothing"; "a browser outside
      the share sends nothing"; "a report carries no cookie"; "with storage blocked, reports are
      capped per page load and nothing throws"; "the keeper script is at most 400 bytes".
      `guards.test.mjs`: "only `errorReports.ts` names Sentry's address; only `utils.tsx` names
      The Blue Alliance's"; "the export refuses to build without its six settings;
      `constants.tsx` has no production default"; "every page's footer carries the commit".
      F1: fail.
- [ ] Implement `errorReports.ts`, the keeper in `_document.tsx`, the meta, the footer in
      `_app.tsx`, `httpStatus` where an answer arrives, `DataStatus` reporting,
      `next.config.js`'s refusal. F passes. Commit.
- [ ] Page suite: `tests/pages/fakeSentry.mjs` on port 6246 (its `SEEN`/`BELIEVED` lists); the
      test export gets the six settings with `SENTRY_DSN` at the fake. `requests.test.mjs`: "no
      request for the collector's script starts before content is drawn, and the script comes
      from the site"; "a missing file's status line reaches the fake Sentry with its path". P
      passes. Commit.

### U6a Ship, releases and record tools

Requirements: F4.1's rig part, F4.4, F4.10, F5.3, F5.6's rig parts, F11.3's tool, F12.1's rig
part, F12.4, F12.5 (both archives written, Google's read), F13.4, the ship log and its last
line, `run-job`, `archive-compare`, `sentry-test`, the uptime monitor's values and the month's
Sentry use in `DEPLOY.md` §2 (F13.5, F13.6), G5's line in `DEPLOY.md` §2, and every target of
interfaces 7.1 marked U6a. Files: interfaces 11, row U6a.

- [ ] `test_ship_target.py` (fake `gcloud`, `wrangler`, `curl`, `git` on `PATH`, logging their
      arguments): "`ship` builds the image and the export and fetches the upload tool before the
      roll"; "the roll's `--update-env-vars` names equal `--list roll`" and "keeps every other
      setting"; "the roll is refused when the live service lacks a setting it must hold"; "the
      reprocess job is given every required setting"; "the second part runs all three checks
      and the last line is `ship: failed (…)` with a non-zero exit when one fails, `ship: ok`
      otherwise"; "the whole output is in a new ship log"; "a failed step or check is reported
      with the commit and the failing lines"; "a report Sentry refuses is printed and the ship's
      exit code is unchanged"; "a failing step's lines are sent with the TBA key and the
      Cloudflare token removed"; "`schedule` creates or updates all five jobs from the sources
      table"; "`run-job` runs the named source's job and refuses a source without one";
      "`pause-cron` and `resume-cron` pause and resume the jobs and write and delete the window;
      `reprocess-year` resumes them on failure"; "`private-bucket` creates the bucket once, with
      no public address"; "`private-bucket-check` never prints the key" (the fake `gcloud`
      returns a planted key; it appears in no output); "`sentry-test` creates the job with
      `--list job`'s settings plus `RELEASE_COMMIT` and `SENTRY_DSN`, and deletes it"; "no
      mirror target or step remains"; "no target reads `R2_MIRROR`". `test_failure_check.py`:
      "a failure for this release exits non-zero; a standing one is printed and does not"; "no
      answer after three tries is failing"; "`--init` writes `_started.json` only if absent";
      "it sends its own user agent"; "`--ran-since` passes only when every named source finished
      after it". `test_site_static.py`: "`shipped` writes the commit and the live time into the
      build's entry"; "the archive is read and written in the private bucket with no `gcloud
      storage` command"; "while both archives are written, a build is in both"; "`copy` copies
      only what is missing, `builds.json` last, and a second run changes nothing"; "`list`
      prints the same lines for two archives holding the same builds".
      `test_sentry_report.py`: "an envelope carries the release and tags"; "`checkin` calls the
      cron address"; "a send that times out is printed". `test_r2_api.py` (from
      `testdata/r2/`): each call's request and the answer it reads. `test_rig_documents.py`:
      "`DEPLOY.md` §2's Reviewed item points to the lens"; "`DEPLOY.md` names no removed make
      target". D1 each: fail.
- [ ] Implement `r2_api.py` (with `--probe`), `sentry_report.py`, `failure_check.py`,
      `settings_check.py`, `site_static.py` (`open_archive`, `copy`, `list`), the Makefile
      targets and `deploy.sh scheduler` from `sources.json`; delete `copy_gcs_to_r2.py` and its
      test. `TEST_DEPLOY` discovers `rig/deploy` only. D passes. Commit.
- [ ] `DEPLOY.md`: §1 the new ship order and the ship log; §2 "Sentry use read"
      (`make sentry-usage`), the "Reviewed" item pointing to the lens, the checks inside
      `make ship`; §3 pause windows and the passages on `SERVICE_R2_MIRROR` and the mirror
      tools (today lines 205 to 208, 351, 418, 432 to 456) rewritten; the uptime monitor's
      values; §9 `SENTRY_AUTH_TOKEN`. D passes. Commit.

### U6b Checks

Requirements: F4.7, F4.8, F3.5's check of 11 icon files per season, the ship check's commit
line (F12.1), F11.4's tools, F3.6's first check (`icons_compare.py`). Files: interfaces 11,
row U6b.

- [ ] Tests (rig): `test_check_prepared.py` "unreadable dates are a miss"; "no default epoch";
      "each file the declared list names for the pages is checked"; "presence comes from the
      index" (requests counted: the index, team parts, 20 sampled files); "a season without its
      11 icon files is a miss"; `test_ship_check.py` "the Worker rule reads the configuration,
      with no wait"; "a server or page naming another commit fails the check"; "without
      `--commit` it prints `commit: not asked`"; "the previous build is read from an `r2://`
      archive"; `test_icons_compare.py` "a differing MD5 is printed and fails". D1: fail.
      Implement (`ship_check.py` reads through `site_static.open_archive`). D passes. Commit.

### U6c Sentry setup and workflows

Requirements: F13.9, F13.10, F13.8's tool, `sentry-usage` and `sentry-recent`, the workflow's
`PROD`. Files: interfaces 11, row U6c. Produces interfaces 5.3, 7.4.

- [ ] `test_sentry_setup.py` against `FakeSentry` built from `testdata/sentry/`: "`sentry-setup`
      creates what is absent, corrects what differs and changes nothing else"; "it fails naming
      what Sentry refuses"; "the token appears in no output or file"; "the uptime monitor is
      created only when the failure check answers 200 or 503"; "it writes the two DSNs into the
      rig settings file"; "`usage` prints each project's accepted errors of 5,000"; "`recent`
      prints title, project, release and last seen". `test_proxy_logs.py` (fake opener): "it
      changes the log export and nothing else of the script". `test_workflows.py`: "every file
      under `.github/workflows/` ends with the step that reports a failed run"; "the location
      workflow checks in after checkout and before the report step"; "its test step sets
      `PROD` to False"; "no workflow names a Sentry secret". D1: fail.
- [ ] Implement `sentry_setup.py` (Sentry's interface at `SENTRY_HOST`, organisation
      `SENTRY_ORG`; alert rules as detectors and workflows), `proxy_logs.py`, and the steps in
      both workflow files (interfaces 5.3). D passes. Commit.

---

## Ship 2: the failing ship

**Carries:** F1, F3.1 (smoke and verify included), F3.6's switch (F3.5), F5.6's backend parts,
F6, F8.1, F8.3, F10, G2's rehearsal cases, round 2 of G1; the build archive read from the
private bucket (F12.5); `deploy.sh proxy`, `deploy.sh blobs-retire` and
`make unversioned-delete` added, not run. Its units are built during the seeing ship's build
(table under "How the build runs").

### U2-F Publish path, failing part (stacked on U2-S)

Requirements: F1.1 to F1.10, F5.6's backend parts, F6.2's writer, F8.1 and F8.3's deletions
and the read that licenses them, G2's rehearsal cases, the unversioned copies' writing ending
(F3.1, C6), the ping route (C9), round 2 in every file of `backend/src/{google,data,site,db_duckdb}`
that U2-I, U8 and U1 do not own (today: `data/{main,router,sweep}.py`,
`google/{site_store,snapshot,storage,trailing_publish}.py`, `site/{freshness,home}.py`,
`db_duckdb/main.py`). Files: interfaces 11, row U2-F.

- [ ] First task, before the deletions: `test_check_shims.py` (against `fake_gcs.py`) "a season
      missing a field is named; all present prints `check-shims: ok`"; then
      `backend/scripts/check_shims.py` (reads through `GCS_BUCKET` with ADC: every season's
      event files for `display_name`, `alliances`, `pre_elim`; the live seasons' snapshot
      format; every season's tables for `ca_half`; one line per season). Commit; the
      coordinator runs it (below).
- [ ] Tests (backend): `test_rollover_rehearsal.py` "a store failure at each publish step stops
      the cycle there, writes no snapshot and is recorded"; "the next cycle writes what the
      stopped one did not, follow-on files included"; "a failed cycle writes no snapshot, and
      the next tick sees the change again"; "the snapshot is the last write"; "a file that cannot
      be built keeps its old copy and every other file publishes"; "every later cycle builds it
      again until it builds"; "no unversioned copy is written"; G2's six awkward cases (an
      inactive team, 604B, team 10500, an offseason event, an event with no matches, 2021).
      `test_publish_failures.py` (new) "a table read that fails for under 35 s costs nothing; one
      that keeps failing stops the cycle" (`PUBLISH_READ_RETRY_S=0,0,0`); "a publish without the
      teams list is an error"; "a partial seed read fails the cycle". `test_team_blob_gate.py`
      "a team page a stopped cycle did not publish is published by the next cycle".
      `test_live_copies.py` "a differing live copy is repaired at the tick and is a failure after
      15 minutes". `test_home_files.py` "a failed home write stops the cycle, and the next cycle
      writes the home files". `test_noteworthy_render.py` "the current season's Noteworthy and
      Upcoming files come from the cycle's objects". `test_duckdb_sync.py` (new) "a failed index
      read fails the read"; "a season with tables and no file is an error".
      `test_manifest_integrity.py` "every index carries `hist_epoch`". `test_site_store.py`
      "production has no mirror-off mode". `test_gc.py` "the blob collection deletes nothing
      under `icons/`". `test_ping.py` "the ping route answers 404; the gate's tests still pass".
      B1: fail.
- [ ] Implement in the files of its row; remove `_best_effort`, the skip branches,
      `publish_home_best_effort`, `legacy_uploads` and its assertions, `mirror_mode()`'s `"off"`,
      `require_service_mirror_mode`, `SERVICE_R2_MIRROR`, the JSON snapshot reader (C5), the
      no-rows answer (C14), and `storage.py`'s import of `site/match.py`'s readers. Report the
      document sentences that change (the coordinator applies them at the join). B passes. Commit.

### U2-I Icon files in R2 only

Requirements: F3.5 (the switch of F3.6 step 2), F10.2, M29 (F1.1 in `write_past_icons`),
round 2 in `avatars.py` and `icons.py`. Files: interfaces 11, row U2-I.

- [ ] Tests (backend): `test_team_icons.py` "icon files are read and written in R2 only; an
      earlier season's are read for a team without an avatar"; "a refused avatar keeps the
      latest earlier icon and is logged"; "a past season's icon write failure is recorded and
      fails the reprocess". `test_icon_sheets.py` "sheets are built from the R2 icon files".
      B1: fail. Implement in `icons.py`, `avatars.py`, keeping `avatars.update_icons(full)`'s
      name. B passes. Commit.

### U5-F Pages, failing part

Requirements: F6.1, F6.2's and F6.3's page parts, F8.1's reader removal, F10.1, round 2 in
`frontend/src/api`. Files: interfaces 11, row U5-F (rebased; expected conflicts listed there).

- [ ] Tests: `fetchers.test.mjs` "search, Compare and charts get missing, never `[]`";
      `resolve.test.mjs` "an index without `hist_epoch` is missing"; `store.test.mjs` "such a
      file without windows is missing"; "an event without valid dates is read fresh"; "a stored
      copy served after a failed read carries its time" (`storedAt`); `requests.test.mjs` "a
      missing `teams/all` shows the status line in search"; "the page shows the not-updated
      line with the date in the browser's language and time zone" (Playwright `locale` `en-US`,
      `timezoneId` `America/Los_Angeles`: `Could not update this page's data. Showing a copy
      from Fri, Dec 11, 7:41 PM.`). F1, then P: fail. Implement. F and P pass. Commit.

### U8 Retirement

Requirements: F3.1 (everything the way-back table gives U8, smoke and verify included), F3.2's
neighbours kept, `deploy.sh proxy`, `deploy.sh blobs-retire`, `make unversioned-delete` (F3.7,
F3.8), the cleanup policy's rule (live after `make cleanup-policy`), the archive read switched
to the private bucket (`ship.env`'s two lines, interfaces 6.2), `TEST_DEPLOY` over
`rig/smoke` and `rig/verify`, the way back in every document, the page routes of
`site/{event,match,team,team_year}.py` and the site router's root, round 2 in those files.
Files: interfaces 11, row U8.

- [ ] First task (from the commit after U7): `test_site_routes.py` "the site router serves only
      the two filtered routes"; "the two filtered routes answer"; `test_retirement.py` (fake
      `gcloud`, `wrangler`, `curl`) "`blobs-retire` deletes the two Workers, their routes and
      records and checks each answer"; "`unversioned-delete` deletes exactly the paths the index
      lists and no other object"; "`proxy` uploads one script whose map names only the API's
      address"; `rig/smoke/test_smoke.py` "smoke reads through the index and the public API";
      `rig/verify/test_trailing.py` "a miss at the data address fails, with no second address".
      B1, D1: fail. Implement in its disjoint files (route handlers removed, the `_read_*`
      builders kept; `unversioned_delete.py`; smoke and verify; delete `frontend/Dockerfile`,
      the `start` script, `verify/capture_baseline.py`, `verify/compare_verification.py`).
      Commit.
- [ ] Second task, after the coordinator's rebase onto `build/no-fallbacks-failing`:
      `test_retirement.py` "no target or `deploy.sh` step names the old service, and every
      Cloudflare call checks its answer"; `test_documents.py` "no document describes the way
      back or keeps Google's layout for it". Implement the Makefile's removed targets,
      `unversioned-delete`, `TEST_DEPLOY`'s two discovers, `deploy.sh proxy` and
      `blobs-retire` and its removed steps, `ship.env`'s archive lines, the cleanup policy, and
      the documents; apply U2-F's reported sentences. B, D pass. Commit.

---

## The coordinator, from now to the failing ship

Each command's result line goes in the build record. Times between steps are whatever the
work takes; nothing waits on a calendar.

**Before the units**

1. The calibration (interfaces 10.1): read-only calls to Sentry and Cloudflare, answers saved
   under `rig/deploy/testdata/`, placeholders for anything personal.
2. Step 0 (interfaces 12); `all` passes. U7; merge; `all` passes.
3. Start the eleven units of the second row of the start table.

**During the build**

4. Merge each seeing unit into `build/no-fallbacks` as it finishes (U2-S as early as possible),
   setting the pins from the units' counts. When U2-S has merged, start U2-F from that branch.
5. When U2-F's first task lands: run `uv run --directory <lane>/backend --no-project --python
   3.11 --with-requirements requirements.txt python scripts/check_shims.py` with
   `GCS_BUCKET=statbotics-staging-site`; for each season it names, `make reprocess-year
   YEAR=<y>` from the primary checkout (today's code); again until `check-shims: ok`.
6. The seeing join: every seeing unit merged; at the join add to `test_documents.py` "no
   document names a removed make target" over `DEPLOY.md`, `DATA-REFRESH.md` and
   `backend/CLAUDE.md`; `all` passes on `build/no-fallbacks`.

**Before the seeing ship**

7. `[ -n "$SENTRY_AUTH_TOKEN" ] && echo set`, likewise for the two Cloudflare variables. A
   missing one: stop and name it to the owner.
8. `make sentry-setup`: projects, cron monitor, alerts, spike protection, filters; the uptime
   monitor reports "not created" (the failure check answers 404). Commit `ship.env` with the
   two DSNs. The second calibration for Sentry: compare the setup's answers with
   `testdata/sentry/`, correct `FakeSentry` and the script where they differ, D passes.
   Anything Sentry refused goes to the owner.
9. `make private-bucket`; `make private-bucket-check` (a refusal: the owner widens the server's
   R2 key in Cloudflare's dashboard); `python3 docs/superpowers/rig/deploy/r2_api.py --probe
   statbotics-private` compared with `testdata/r2/`, fakes corrected, D passes.
10. `make archive-copy` (the one copy, F12.5); `make archive-compare` exits 0.
11. Remake the location tables with U3's builder: `python3 backend/scripts/make_location_tables.py
    --live` with `TBA_AUTH_KEY` set; B; commit (F11.1).
12. `make schedule`, then `make resume-cron` (F4.10, F11.3); read back with `gcloud scheduler
    jobs list --location us-central1 --project statbotics-staging
    --format='table(name,state,schedule,attemptDeadline,httpTarget.uri)'`: five `ENABLED`,
    1800 s, `run.app`.
13. Read-only checks against production as the ship will run them (F11.4): `make ship-check`,
    `make check-prepared`, and `make health-check-live` (every health check over the live
    seasons' published snapshots). Every condition is fixed on the ship branch: an event or
    district the health checks name goes into the event correction table or the district list
    (U3's files, edited by the coordinator at the join); a fix that needs the owner goes to the
    owner. Run the three again until they pass or only owner items remain.
14. `make icons-compare` prints `275 of 275 match` (F3.6 step 1).
15. Open the pull request, merge it, pull the primary checkout, `make ship`. The ship log's last
    line is `ship: ok`. Note the ship's start time `T`.

**After the seeing ship**

16. `make sentry-setup` again: the uptime monitor is created; its first result read back.
17. `make proxy-logs-export` (F13.8); a refusal is a dashboard setting for the owner.
18. Test errors, each read back with `make sentry-recent MIN=30`: `make sentry-test` (server and
    rig); a page (`playwright-cli open https://statbotics.popcornpenguins.com/`, then
    `playwright-cli eval "setTimeout(() => { throw new Error('page test error') })"`); the proxy
    Worker (decision 10).
19. The location workflow by hand: `gh workflow run location-tables.yml --repo chondl/statbotics
    --ref cph-staging`, its check-ins read on the cron monitor; a branch whose copy of the
    workflow fails at its first step after checkout, run there, its report read; the branch
    deleted.
20. Bring the owner, in one list, every "Undecided degradation" the units reported. If there
    are any, the failing ship waits for the answer.

### Gate to the failing ship

The spec's condition: "once the record has seen one run of each scheduled source (a run the
coordinator starts by hand counts)". The coordinator makes it true the same night:

21. The tick runs every five minutes by itself. Run each daily job once, one at a time, each
    after the previous has finished (they share the pipeline lock, and a busy skip records
    nothing): `make run-job SOURCE=job-blob-collection`, then `job-tba-sweep`, then
    `job-team-refresh`, then `job-icon-update`; after each, repeat `python3
    docs/superpowers/rig/deploy/failure_check.py --url https://api-statbotics.popcornpenguins.com
    --ran-since T --sources <that source>` until it exits 0.
22. If `failure_check.py … --ran-since T --sources cycle-current` fails (no change seen since
    the ship), `make reprocess-curr-year` and repeat it until it exits 0.
23. `failure_check.py … --ran-since T --sources
    tick,cycle-current,job-blob-collection,job-tba-sweep,job-team-refresh,job-icon-update`
    exits 0.
24. `make archive-compare` exits 0; if not, `make archive-copy` and again.
25. **The hold rule.** Read `make info` (`FAILURES`), `make failure-check` and
    `make sentry-recent MIN=<minutes since T>`. Ship the failing ship only if no failure stands
    that it would turn into a stopped update: on `tick`, `cycle-current`, `cycle-trailing`,
    `job-icon-update` or `job-reprocess`, no standing `read-failed`, `write-failed`,
    `live-copy-behind` or `snapshot-unreadable`, and no Sentry error from `statbotics-server`
    since `T` about a store call, a table read or the EPA seed. Otherwise fix the cause (a
    seeing-ship release with the fix, through its own pull request and `make ship`) or hold.

### The failing ship

26. Cut `build/no-fallbacks-failing` from `cph-staging`. Merge U2-F (built on the seeing
    ship's branch). Rebase U2-I, U5-F and U8 onto it, resolving the conflicts interfaces 11
    names; resume U8 for its second task and merge it. Set the list's `"round"` to 2 and the
    pins; `all` passes, which includes the round-2 assertion.
27. Pull request, merge, pull, `make ship`; the ship log ends `ship: ok`.
28. After it: `make cleanup-policy`; `make run-job SOURCE=job-icon-update` and its `--ran-since`
    check, and check-prepared's `ok` in the ship log (F3.6 step 2).

### Gate to the one-address ship

The spec's condition: "once check-prepared has passed inside both ships before it". Checked by
`grep -l '^check-prepared: ok' docs/superpowers/rig/deploy/ship-logs/<seeing log>
docs/superpowers/rig/deploy/ship-logs/<failing log>` naming both files and `tail -1` of each
reading `ship: ok`. The short design's "tests of the live site have passed inside both earlier
deploys" is the same condition with the ship check included; `ship: ok` covers it.

---

## Ship 3: the one-address ship

**Carries:** F7.1, F8.2, round 3 of G1; C15 when F3.3 allows (below). Units start together
from `build/no-fallbacks-one-address`.

### U5-O Pages, one address

Requirements: F7.1, F8.2, round 3 in `frontend/src`. Files: interfaces 11, row U5-O.

- [ ] `store.test.mjs` "a season part's live copy that answers 404 shows the status line and
      reads no index"; "an event read as unsettled that misses still reads through the index";
      "no code reads or deletes `v6_` entries". F1: fail. Implement in `store.ts`; move every
      frontend `baseline` entry to `kept` or fix it. F and P pass. Commit.

### U7-R3 Round 3 classification

Requirements: G1 round 3: no `baseline` entry left. Files: interfaces 11, row U7-R3 (on the
merged failing ship's list: today `backend/src/tba`, `backend/src/utils`, the rig scripts).

- [ ] For each remaining entry: rewrite it to an allowed shape, fix it, or keep it with its
      condition, visibility, test and deciding section; a degradation not decided goes in the
      report. The coordinator sets `"round"` to 3. B, D pass. Commit.

### U8-C15 `team_to_events` (F3.3)

Joins the first ship at which `python3 docs/superpowers/rig/deploy/site_static.py list
--archive r2://statbotics-private/site-builds` lists no build older than
`DEIkw-IAEQy8sVABxMlKz`, no earlier than Fri 12-18 20:01 PT; the one-address ship if it comes
after that, else a later ship. Tests: `test_declared_list.py` and the rehearsal without the
entry; `test_team_parts.py` keeps its `team_to_events` case. The coordinator records the
`list` output before the merge.

### By hand around the one-address ship

Merge, `all`, pull request, merge, pull, `make ship`; the ship log ends `ship: ok`. Afterwards
the coordinator empties `SITE_ARCHIVE_ALSO` in `ship.env` through the next pull request (the
build archive is then written to the private bucket only).

### Gate to the decommissioning

The spec's condition: "After the one-address ship is live and checked (F3.4)". Checked by that
ship log's last line `ship: ok`.

## The decommissioning (coordinator)

The requirements' ten steps, in order, each expected answer seen before the next:

1. `make site-route-show` prints `statbotics.popcornpenguins.com/* -> statbotics-site`.
2. `docs/superpowers/rig/deploy/deploy.sh proxy`; read the script back: a map with only
   `api-statbotics.popcornpenguins.com`.
3. `gcloud logging read 'resource.type="cloud_run_revision" AND resource.labels.service_name="statbotics-web-pp" AND httpRequest.requestUrl:*' --freshness 7d --limit 50 --project statbotics-staging`: nothing, or crawlers only.
4. `gcloud beta run domain-mappings list --region us-central1 --project statbotics-staging`
   lists 0; `gcloud scheduler jobs list --location us-central1 --project statbotics-staging`
   names no `statbotics-web-pp`; `gcloud run services describe statbotics-web-pp --region
   us-central1 --project statbotics-staging` shows no setting or secret.
5. `gcloud run services delete statbotics-web-pp --region us-central1 --project statbotics-staging`.
6. `gcloud artifacts packages delete statbotics-web-pp --repository statbotics --location us-central1 --project statbotics-staging`.
7. The blob Worker's requests for the last seven days near zero (Cloudflare's per-Worker count,
   as on Mon 12-14). Risen: `wrangler tail statbotics-blob-proxy`, and the owner decides.
8. `docs/superpowers/rig/deploy/deploy.sh blobs-retire`; both `blobs-statbotics` names stop
   resolving (`dig +short blobs-statbotics.popcornpenguins.com` prints nothing).
9. `make unversioned-delete`.
10. `gcloud storage rm --recursive gs://statbotics-staging-site/icons/ gs://statbotics-staging-site/site-builds/ --project statbotics-staging`.

Then a pull request removing `site-route-show` and `site_route.py` (F3.2's last row).

---

## Verification

Commands as under "How the build runs". Every guarantee of the spec, its test (named as the
spec's details name it, with the file moves of decision 11), the command and the owning unit.

| Requirement | Test | Cmd | Unit |
|---|---|---|---|
| F1.1, F1.6 | `test_rollover_rehearsal.py` "a store failure at each publish step stops the cycle there, writes no snapshot and is recorded"; "the next cycle writes what the stopped one did not, follow-on files included" | B | U2-F |
| F1.2 | `test_publish_failures.py` "a publish without the teams list is an error" | B | U2-F |
| F1.3 | `test_team_blob_gate.py` "a team page a stopped cycle did not publish is published by the next cycle" | B | U2-F |
| F1.4 | `test_rollover_rehearsal.py` "a failed cycle writes no snapshot, and the next tick sees the change again"; "the snapshot is the last write" | B | U2-F |
| F1.5 | `test_live_copies.py` "a differing live copy is repaired at the tick and is a failure after 15 minutes"; `test_home_files.py` "a failed home write stops the cycle, and the next cycle writes the home files" | B | U2-F |
| F1.7 | `test_publish_failures.py` "a partial seed read fails the cycle"; `test_duckdb_sync.py` "a failed index read fails the read"; "a season with tables and no file is an error" | B | U2-F |
| F1.8 | `test_noteworthy_render.py` "the current season's Noteworthy and Upcoming files come from the cycle's objects" | B | U2-F |
| F1.9 | `test_rollover_rehearsal.py` "a file that cannot be built keeps its old copy and every other file publishes"; "every later cycle builds it again until it builds" | B | U2-F |
| F1.10 | `test_publish_failures.py` "a table read that fails for under 35 s costs nothing; one that keeps failing stops the cycle" | B | U2-F |
| F2.1, F2.2 | `test_offseason_ingest.py` "an outage or a 429 keeps the previous inclusion and is a note"; "a 404 or an empty list is not viable"; `test_tba_fetch.py` "an outage leaves the viability probe without a result"; "an outage keeps the stored rankings" | B | U3 |
| F2.3 | `test_tba_fetch.py` "a 401 or 403 is `tba-rejected`"; "an unidentifiable ranking row is a failure"; `test_offseason_ingest.py` "an unparseable match is not counted and is a failure"; "the failure clears with a readable answer or 48 hours after the event" | B | U3 |
| F2.4, F6.3, F6.4 | `test_invariants.py` "an unknown district, an event without valid dates and an invalid time zone each fail"; `test_check_health.py`; `make health-check-live` before the seeing ship, in the build record | B | U1, coordinator |
| F2.5 | `test_tba_evidence.py` "one object per distinct body per path per day, with four headers, never the request's"; "a body not JSON or over 1 MB is refused with a note"; `test_gc.py` "the blob collection deletes evidence of a closed season" | B | U3, U2-S |
| F3.1 | `test_site_routes.py` "the site router serves only the two filtered routes"; `test_ping.py` "the ping route answers 404; the gate's tests still pass"; `test_rollover_rehearsal.py` "no unversioned copy is written"; `test_documents.py` "no document describes the way back or keeps Google's layout for it"; `test_retirement.py` "no target or `deploy.sh` step names the old service, and every Cloudflare call checks its answer"; `rig/smoke/test_smoke.py` "smoke reads through the index and the public API"; `rig/verify/test_trailing.py` "a miss at the data address fails, with no second address" | B, D | U8, U2-F |
| F3.2 | `test_site_routes.py` "the two filtered routes answer" | B | U8 |
| F3.3 | the coordinator's `site_static.py list` before the merge, in the build record | — | coordinator |
| F3.4 | the decommissioning's expected answers, in the build record | — | coordinator |
| F3.5 | `test_team_icons.py` "icon files are read and written in R2 only; …"; `test_icon_sheets.py` "sheets are built from the R2 icon files"; `test_gc.py` "the blob collection deletes nothing under `icons/`"; `test_check_prepared.py` "a season without its 11 icon files is a miss" | B, D | U2-I, U2-F, U6b |
| F3.6 | `test_icons_compare.py` "a differing MD5 is printed and fails"; `make icons-compare` before the seeing ship; check-prepared and the icon update after the failing ship; step 10 of the decommissioning; in the build record | D | U6b, coordinator |
| F3.7, F3.8 | `test_retirement.py` "`blobs-retire` deletes …"; "`unversioned-delete` deletes exactly the paths the index lists and no other object" | D | U8 |
| F4.1 | `test_failures.py` (the lateness, record, race, window, `since`, pause and nesting cases of U1's first task); `test_ship_target.py` "`pause-cron` and `resume-cron` …; `reprocess-year` resumes them on failure" | B, D | U1, U6a |
| F4.2 | `test_failures.py` "a trailing cycle's health check results leave the current season's in place" | B | U1 |
| F4.3, F13.3 | `test_failures.py` "a failing fake whose error holds a Cloudflare R2 host and the TBA key, in its message and in a frame's local variable, sends neither …"; `test_sentry_server.py` "no request header, cookie, user or secret reaches the sender" and "a secret value in a query string is removed" | B | U1 |
| F4.4 | `test_failure_check.py` "a failure for this release exits non-zero; a standing one is printed and does not"; "`--init` writes `_started.json` only if absent"; "it sends its own user agent"; `test_ship_target.py` "the second part runs all three checks and the last line is `ship: failed (…)` …" | D | U6a |
| F4.5 | `test_route_failures.py` the five "a failed … answers 5xx" cases | B | U2-S |
| F4.6 | `test_snapshot_format.py` "each of the three states gives its outcome at each caller" | B | U2-S |
| F4.7, F4.8 | `test_check_prepared.py` "unreadable dates are a miss"; "no default epoch"; "each file the declared list names for the pages is checked"; "presence comes from the index"; `test_ship_check.py` "the Worker rule reads the configuration, with no wait" | D | U6b |
| F4.9, F11.2 | `test_failure_route.py` "the failure check answers while a cycle is held"; `test_gc.py` "the collection finishes and the server answers meanwhile" | B | U1, U2-S |
| F4.10, F11.3 | `test_ship_target.py` "`schedule` creates or updates all five jobs from the sources table"; the read-back of step 12 | D | U6a |
| F5.1, F5.2 | `test_settings.py` "`PROD` unset or not exactly True or False refuses"; "each required setting, missing in production, raises naming it"; `test_startup.py` "the start command exits before gunicorn starts" | B | U4 |
| F5.3 | `test_ship_target.py` "the roll is refused when the live service lacks a setting it must hold"; "the reprocess job is given every required setting"; "the roll's `--update-env-vars` names equal `--list roll`" | D | U6a |
| F5.4 | `guards.test.mjs` "the export refuses to build without its six settings; `constants.tsx` has no production default" | F | U5-S |
| F5.5 | `test_tba_fetch.py` "no TBA key in the backend's source" | B | U3 |
| F5.6 | `test_site_store.py` "production has no mirror-off mode"; `test_ship_target.py` "no mirror target or step remains"; "no target reads `R2_MIRROR`" | B, D | U2-F, U6a |
| F5.7 | `test_info_and_api_page.py` "`/info` has none of the old flags" | B | U1 |
| F6.1 | `fetchers.test.mjs` "search, Compare and charts get missing, never `[]`"; `requests.test.mjs` "a missing `teams/all` shows the status line in search" | F, P | U5-F |
| F6.2 | `resolve.test.mjs` "an index without `hist_epoch` is missing"; `test_manifest_integrity.py` "every index carries `hist_epoch`" | F, B | U5-F, U2-F |
| F6.3 | `test_rollover_rehearsal.py` "the live seasons' season-wide files carry their windows"; `store.test.mjs` "such a file without windows is missing"; "an event without valid dates is read fresh" | B, F | U2-S, U5-F |
| F6.4 | `test_offseason_ingest.py` "an event correction table entry replaces TBA's time zone" | B | U3 |
| F7.1 | `store.test.mjs` "a season part's live copy that answers 404 shows the status line and reads no index"; "an event read as unsettled that misses still reads through the index" | F | U5-O |
| F8.1, F8.3 | `test_check_shims.py` "a season missing a field is named; all present prints `check-shims: ok`"; the coordinator's run before the deletions merge, in the build record; then the fallback guards | B | U2-F, coordinator |
| F8.2 | `store.test.mjs` "no code reads or deletes `v6_` entries" | F | U5-O |
| F9.1, G4, G5 | `test_documents.py` "no document promises a fallback to the site API"; "the firm rule, the lens and the guards' scope are in their files"; "`TBA_KEY` appears in no document"; `test_settings.py` "the `HIST_EPOCH` comment promises no fallback to the site API"; `test_rig_documents.py` "`DEPLOY.md` §2's Reviewed item points to the lens" | B, D | U7, U4, U6a |
| F10.1 | `store.test.mjs` "a stored copy served after a failed read carries its time"; `requests.test.mjs` "the page shows the not-updated line with the date in the browser's language and time zone" | F, P | U5-F |
| F10.2 | `test_team_icons.py` "a refused avatar keeps the latest earlier icon and is logged" | B | U2-I |
| F11.1 | `test_locations.py` "a team FIRST has no address for is placed by TBA's city, as an event's city is"; "a team neither places fails the builder, naming it"; "tables equal their remake from evidence" | B | U3 |
| F11.4 | the read-only run of step 13, in the build record | — | coordinator |
| F12.1 | `test_site_static.py` "`shipped` writes the commit and the live time into the build's entry"; `test_ship_check.py` "a server or page naming another commit fails the check"; `guards.test.mjs` "every page's footer carries the commit"; `test_info_and_api_page.py` "`/info` shows `RELEASE_COMMIT` and `FAILURES`" | D, F, B | U6a, U6b, U5-S, U1 |
| F12.2 | the operator's steps; `git diff <commit> -- backend frontend docs/superpowers/rig` prints nothing and `all` passes | — | — |
| F12.3 | the state table and the review lens; no test | — | — |
| F12.4 | `test_ship_target.py` "`ship` builds the image and the export and fetches the upload tool before the roll"; the printed time read from each ship log | D | U6a |
| F12.5 | `test_site_static.py` "the archive is read and written in the private bucket with no `gcloud storage` command"; "while both archives are written, a build is in both"; "`copy` copies only what is missing …"; "`list` prints the same lines …"; `test_ship_check.py` "the previous build is read from an `r2://` archive"; `test_ship_target.py` "`private-bucket` creates the bucket once, with no public address"; `make archive-compare` before each ship that switches, in the build record | D | U6a, U6b, U8 |
| F13.1, F13.2 | `test_failures.py` "a failure first recorded is one Sentry error …"; "the same failure at the next run is a Sentry log line"; "a source found newly late is one Sentry error, and none the next time it is asked"; "a note is a Sentry log line"; `test_sentry_server.py` "the eleventh error of one kind in a day from a route is a Sentry log line" | B | U1 |
| F13.4 | `test_ship_target.py` "a failed step or check is reported with the commit and the failing lines"; "a report Sentry refuses is printed and the ship's exit code is unchanged"; `test_sentry_report.py` "a send that times out is printed" | D | U6a |
| F13.5, F13.10 | `test_sentry_setup.py` "`sentry-setup` creates what is absent, corrects what differs and changes nothing else"; "it fails naming what Sentry refuses"; "the token appears in no output or file"; "the uptime monitor is created only when the failure check answers 200 or 503"; the monitors' first results read back, in the build record | D | U6c |
| F13.6 | `errorReports.test.mjs` (U5-S's cases); `guards.test.mjs` "only `errorReports.ts` names Sentry's address; only `utils.tsx` names The Blue Alliance's"; `requests.test.mjs` "no request for the collector's script starts before content is drawn, and the script comes from the site"; the page-load harness's time to content before and after the seeing ship, in the build record | F, P | U5-S |
| F13.7, F13.8 | `test_proxy_logs.py` "it changes the log export and nothing else of the script"; the test errors read back after the seeing ship, in the build record | D | U6c, coordinator |
| F13.9 | `test_workflows.py` "every file under `.github/workflows/` ends with the step that reports a failed run"; "the location workflow checks in after checkout and before the report step"; "its test step sets `PROD` to False"; "no workflow names a Sentry secret"; the two runs after the seeing ship, in the build record | D | U6c |
| G1, G3 | `test_allowed_fallbacks.py`, `fallbacks.test.mjs` "no unlisted fallback"; "no stale entry"; "each kept entry's test and deciding section exist"; "counts equal their pins"; the round-2 and round-3 end states, asserted from their ships on | B, F | U7, then every unit |
| G2 | `test_declared_list.py` "every `for_each` file exists for every listed entity of the rehearsal"; the rehearsal's six awkward cases | B | U7, U2-F |

**Make targets the checks need** are interfaces 7.1, each with the unit that adds it;
`check_shims.py` has no target and is run by its command line.

**Outside systems and their fakes** (interfaces 10): Sentry, a default and a recording sender
on the server (new, step 0 and U1), an opener with refusal and timeout switches on the rig
(new, U6a), `FakeSentry` built from the calibration (new, U6c), an injected transport and
`fakeSentry.mjs` for the pages (new, U5-S); Cloudflare R2, `site_store.FakeMirror` for the site
bucket (exists) and the private bucket (`PRIVATE_FAKE`, new, step 0), an opener for `r2_api.py`
built from the calibration and fake `wrangler`/`curl` (new, U6a, U6b, U6c, U8); Google's
storage, `fake_gcs.py` (exists, extended by U2-S and U2-F) and a fake `gcloud` (new, U6a); TBA,
`fake_tba.py` (exists, gains status codes and timeouts, U3); GitHub, none needed:
`test_workflows.py` reads the files (U6c). Each fake carries its `SEEN` and `BELIEVED` lists;
steps 1, 8 and 9 calibrate the Sentry and R2 fakes.

## Decisions this plan makes that the spec did not

1. **Units re-cut.** U2 becomes U2-S (seeing), U2-F and U2-I (failing); U6 becomes U6a, U6b,
   U6c; U5 runs in each ship; U7-R3 and U8-C15 added.
2. **The failing ship's units are built during the seeing ship's build** (the owner's wish to
   ship both the same night). U2-I and U8's first task own files no seeing unit edits; U5-F is
   rebased with named conflicts; U2-F is stacked on U2-S, because nearly every file it changes
   is U2-S's and a rebase would redo U2-S's work by hand. U8 writes its Makefile, `deploy.sh`
   and document changes after its rebase.
3. **The health checks of F2.4, F6.3 and F6.4 and the correction table's time zones ship in the
   seeing ship**, after `make health-check-live` has run them read-only over production's
   snapshots and the coordinator has corrected what they name.
4. **The roll sets `SENTRY_DSN` and `R2_PRIVATE_BUCKET`** with `RELEASE_COMMIT`, from the rig
   settings file; the names are `SET_BY_ROLL`, and a test compares the recipe with it.
5. **Make targets added:** `private-bucket-check`, `run-job`, `archive-compare`,
   `health-check-live`, `sentry-test`, `sentry-usage`, `sentry-recent`, `proxy-logs-export`,
   `icons-compare`, `archive-copy`.
6. **Reporting libraries:** the server uses `sentry-sdk` (frame variables off), the pages
   `@sentry/browser` bundled and imported after content is drawn, the rig and the workflows a
   standard-library sender. Step 0 adds both packages; the PR says so (F12.3).
7. **One new stored object, `failures/_alerted.json`**, remembers what was already sent as
   newly late, so a restart or a second instance does not send it again. It is not in the
   spec's "New entities and identifiers" and goes to the owner at hand-off with the other
   costs below.
8. **The failure record's open points** (interfaces 3.3): failures are written on every exit,
   the finish only on a normal one; an escaped exception is a new kind, `run-failed`, which
   the spec's kinds table lacks; a run takes a `season`; nested runs join; every entry point
   has its source; `change_seen` is written into `tick.json`.
9. **`make test-deploy`** discovers `rig/deploy` in the seeing ship and adds `rig/smoke` and
   `rig/verify` in the failing ship with their first tests: `unittest discover` over a folder
   with no test exits 5, and over the rig's root finds nothing (its folders have no
   `__init__.py`).
10. **The proxy Worker's test error:** its script has no path a caller can make throw, so the
    coordinator reads back an ordinary invocation's exported log in Sentry and records that no
    exception could be caused; the Worker is not changed for a test.
11. **Names and file moves:** the backend route-cap test is `test_sentry_server.py` (the
    details' `test_sentry_setup.py` is the rig's setup test; the rig's sender is tested in
    `test_sentry_report.py`); F4.5's five cases are in `test_route_failures.py`, F3.1's router
    cases in `test_site_routes.py` and its rig cases in `test_retirement.py`, so no two units
    own one test file; the rig settings file is `ship.env`; the build record and the ship logs
    as under "How the build runs"; Sentry projects `statbotics-server` and `statbotics-pages`;
    cron monitor `location-tables`, margin and runtime 30 min each; the page suite's fake
    Sentry on 6246.
12. **The shared allowed-fallbacks list:** one entry per line, each unit edits only its files'
    entries, the coordinator sets the pins and the `"round"` key at each merge.
13. **The ship check's commit line runs only with `--commit`**, printing `commit: not asked`
    otherwise, so the read-only run before the seeing ship (F11.4) does not fail on a line it
    cannot judge yet.
14. **`check_shims.py`** (U2-F) is the read F8.1 and F8.3 call for, with its own test.
15. **Calibration before step 0 and after the first writes**, saved under `rig/deploy/testdata/`.

Costs this plan adds, for the owner at hand-off: `_alerted.json`; the targets of decision 5;
the per-merge pin reconciliation; two `make sentry-setup` runs; the calibration files.

## What the spec gets wrong or leaves out (checked against the code)

1. **`make test-deploy` over the whole rig** cannot work by widening `-s` (decision 9).
2. **No step sets `SENTRY_DSN` or `R2_PRIVATE_BUCKET` on the service**, so F5.3 would refuse
   the seeing ship's roll (decision 4).
3. **No tool tests the server's R2 key on the private bucket** (decision 5).
4. **F6's ship** differs between the change-over and U1's scope (decision 3).
5. **The one-address gate** is "check-prepared has passed" in the requirements and "the tests
   of the live site have passed" in the short design; the plan's gate covers both.
6. **U8's place** after U2 is a consequence of file overlap the spec resolves by waiting
   (decision 2).
7. **The details name `test_sentry_setup.py` for a server route cap** (decision 11).
8. **The proxy Worker cannot be made to throw** without changing it (decision 10).
9. **The kinds table has no kind for a run that failed outside a store, TBA or a file**, and
   the sources table needs a run's season (decision 8).
