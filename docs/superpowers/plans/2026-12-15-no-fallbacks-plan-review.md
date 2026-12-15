# No fallbacks: adversarial review of the build plan

Reviewed Tue 2026-12-15 00:07 PT, before any code. Reviewed:
[the build plan](2026-12-15-no-fallbacks-plan.md) and
[the interfaces](2026-12-15-no-fallbacks-interfaces.md), against
[the short design](../specs/2026-12-11-no-fallbacks-design.md),
[the requirements](../specs/2026-12-11-no-fallbacks-design-requirements.md),
[the details](../specs/2026-12-11-no-fallbacks-design-details.md) and the code at `14257a2`.
Terms are the requirements file's and the interfaces'. Nothing outside the container was
reached; every finding below was checked against a file or a command run here, and where a
part of a finding could not be checked it says so.

**Count: 15 findings.** Seven (1 to 7) must be folded in before units start: each makes a
unit unable to finish inside its ownership, makes a ship's test gate fail, or leaves two
units to guess the same thing. Findings 8 to 11 must be folded in before the seeing ship
rolls. Findings 12 to 15 are small. All fixes are edits to the plan or the interfaces; none
reopens the spec.

## Findings, most serious first

### 1. The seeing ship's `make test-deploy` fails: two of its three discovers find no test

The plan has U6a make `TEST_DEPLOY` run `unittest discover` once each over `rig/deploy`,
`rig/smoke` and `rig/verify` in the seeing ship (plan, U6a's second task; interfaces 7.1, row
`test-deploy`). The only tests of `rig/smoke` and `rig/verify` are
`rig/smoke/test_smoke.py` and `rig/verify/test_trailing.py`, which U8 writes in the failing
ship. Today those folders hold `smoke.py`, `trailing.py`, `capture_baseline.py`,
`compare_verification.py` and no test file.

Evidence: `python3 -m unittest discover -s docs/superpowers/rig -p "test_*.py"` run here prints
`NO TESTS RAN` and exits 5 (Python 3.12.3). A discover that finds nothing is a failure, so
`make test-deploy`, `make test` and the test gate fail on the seeing ship's branch. (The same
run confirms the plan's decision 9: a discover at the rig's root finds 0 tests.)

Smallest fix: in the seeing ship `TEST_DEPLOY` runs the discover over `rig/deploy` only; U8
adds the discovers over `rig/smoke` and `rig/verify` in the failing ship, with the tests that
make them non-empty. Do not make an empty discover pass.

### 2. U4's `PROD` refusal breaks the backend suite and the weekly location workflow, in files U4 does not own

Interfaces 1.1: `mode()` raises `MissingSetting("PROD")` when `PROD` is unset, and U4 makes
`constants.py` read `PROD` through `mode()` at import. `PROD` is set nowhere the tests run:

- `backend/tests/conftest.py` sets no environment variable (its only `PROD` is
  `monkeypatch.setattr(site_store, "PROD", False)`, line 38); owner U1.
- `TEST_BACKEND` (`Makefile` line 536) and the plan's command B1 pass no `PROD`; the
  Makefile's owner is U6a.
- `.github/workflows/location-tables.yml`, step "Test the remade tables", runs
  `python -m pytest tests/test_location_tables.py tests/test_locations.py` with no `PROD`;
  `test_locations.py` imports `src.data.locations`, which imports `src.constants`
  (`backend/src/data/locations.py` line 18); owner U6c.
- This container's shell has `PROD` unset (checked by name).

So after U4, every backend test fails at import unless a file of U1 or U6a changes, and from
the seeing ship's merge on, the weekly workflow fails at its test step whenever a table
changed, so a changed location table never merges. `LOCAL_DEFAULTS` cannot help: `PROD` is
what selects local mode.

Smallest fix: step 0 puts `os.environ.setdefault("PROD", "False")` at the top of
`backend/tests/conftest.py`, before any `src` import, and the interfaces say so in section 10;
interfaces 5.3 gives U6c `env: PROD: "False"` on the workflow's test step, with a line in
`test_workflows.py` for it.

### 3. The ship check reads the build archive through `site_static.GcsArchive`; the failing ship's switch to the private bucket has no owner for it

`docs/superpowers/rig/deploy/ship_check.py` line 229:
`builds = site_static.GcsArchive(a.archive).read_builds()`, and `make ship-check` passes
`--archive $(SITE_ARCHIVE)` (`Makefile` line 522). Interfaces 6.2 switches the archive that is
read to `r2://statbotics-private/site-builds` in the failing ship, and gives only
`site_static.py`'s command line, not the Python names another script imports.

- In the seeing ship U6a rewrites `site_static.py` while U6b owns `ship_check.py`; nothing
  tells U6b which name to import, or U6a to keep `GcsArchive`.
- In the failing ship U8 owns the Makefile and `site_static.py`; no unit owns
  `ship_check.py` (U6b is seeing-only; interfaces 11, row U8). With the archive an `r2://`
  address, the ship check either raises or checks no file of the previous build, inside
  `make ship`, whose exit status the next gate reads.

Smallest fix: interfaces 6.2 adds `site_static.open_archive(url) -> Archive` with
`read_builds()`, for both address kinds, written by U6a in the seeing ship; U6b's
`ship_check.py` calls it and `test_ship_check.py` gains "the previous build is read from an
`r2://` archive".

### 4. U2-S cannot pass the backend suite alone: `/info` still reads the globals it removes

U2-S removes `seed_incomplete`, `publish_skipped`, `partial_skipped`, `home.last_error` and
`site_store.live_copies_error` (plan, U2-S's second task). `backend/main.py` lines 119 to 132
read exactly those in `/info`, and `main.py` and `test_info_and_api_page.py` belong to U1,
which drops those lines on its own branch. Both units start from the same commit, so on
U2-S's branch `/info` raises `AttributeError` and U2-S cannot "finish with B passing" without
editing U1's file.

Smallest fix: step 0 removes the six flag lines and `R2_MIRROR` from `/info` and their
assertions (they are stubs' work, and the seeing ship removes them anyway), or U2-S starts
after U1 has merged. The first keeps the units parallel.

### 5. Interfaces 3.3 leaves six things two units must agree on unsaid

Each is something U1 builds one way and U2-S, U3 or U6a must assume, and the step-0 stubs
hide the difference because other units assert only on `OBSERVED`.

1. **What is stored when an exception escapes a run.** 3.3 says only "the record keeps the
   start without a finish and the exception goes to Sentry". F1.1 needs a stopped cycle
   "recorded with the file's path", and U2-S's routes "answer 5xx when the run failed". If
   U2-S calls `run.fail(...)` and then raises inside the `with`, nothing says the gathered
   failures are written, so production would show only lateness, 20 minutes to 26 hours later.
   Fix: state that failures and notes gathered so far are written on every exit, and that
   `last_finished` is written only on a normal exit.
2. **A run has no season.** `run(source, *, long)` takes no subject, yet the sources table
   needs `job-reprocess` with "subject the season" and `job-tba-sweep` failing "until that
   season next reprocesses successfully" (3.1 `"until": "season-reprocessed"`). U1 cannot tell
   which season a successful reprocess was. Fix: `run(source, *, long=False, season=None)`,
   and the stored object keeps the last successful finish per season.
3. **Nesting and the routes no job calls.** `current()` "raises outside a run", and U3's TBA
   code calls it. The plan's test covers only "each scheduled route". `/v3/data/reset_curr_year`,
   `/reset_all_years`, the debug route, `update_trailing_year` and `close_trailing_year`
   (`backend/src/data/router.py` lines 42 to 125) and the chain thread's call
   (`backend/src/data/main.py` line 678) have no source named, and `reprocess_year` is one
   function run both by the sweep and by the job (`Makefile` lines 234 to 236), so a run
   inside a run happens. An unwrapped entry point would raise in production from U3's code.
   Fix: a table in the interfaces, entry point to source, and one sentence on nesting (the
   inner `run` joins the outer one).
4. **No kind for "the job's work failed".** `KINDS_FAILURE` has none that fits a failed
   sweep reprocess or blob collection that was not a store call. Fix: name the kind each of
   U2-S's five "answers 5xx" cases records, or say that they record none and are seen as
   late.
5. **Who calls `sentry.init()` and wraps the reprocess job.** 5.1 says "the job driver"; the
   driver is a `python -c` line in the Makefile (`REPROCESS_DRIVER`, line 263; U6a) calling
   `data/main.py` (U2-S). Fix: `reprocess_year` itself enters the run and calls `init()`;
   U6a leaves the driver line as it is.
6. **The default sender in tests.** Section 10 says the conftest "makes `SENDER` raise unless
   a test asks for `sentry_sent`"; 5.1 says "a send that fails is printed and dropped". Either
   the raise is swallowed (the guard does nothing and every other unit's failing-path test
   prints a line, against the quiet-suite rule) or it propagates (U2-S's and U3's tests,
   written against stubs that do nothing, fail at the merge). Fix: the default test sender
   keeps what it is given in a list nobody reads; reaching the network is prevented by the
   empty local `SENTRY_DSN`, which 1.1 already states.

### 6. `make ship 2>&1 | tee …` hides the ship's exit status, and the gates read `/tmp`

The plan runs every ship as `make ship 2>&1 | tee /tmp/nf-ship-<name>.log` and its gates
require "both ships' `make ship` having exited 0" and `grep` those `/tmp` files. A pipeline's
status is its last command's, so the status the coordinator sees is `tee`'s, 0 even when a
check failed; and the failing ship waits about a day on the daily jobs, while the container's
`/tmp` is not kept between sessions. Nothing else in the plan records the status.

Smallest fix: U6a's `ship` recipe prints a last line `ship: ok` or `ship: failed (<checks>)`
(tested in `test_ship_target.py`); the coordinator tees to a file beside the build record,
and each gate greps that file for `ship: ok`.

### 7. Round 2 must leave no `baseline` entry in three files no failing-ship unit is charged with

The spec's round 2 end state covers `backend/src/data`, `backend/src/site` and
`backend/main.py` whole; the Python guard asserts it from the failing ship on. Counted here
by syntax tree (handlers with no `raise`; 60 in `backend/src` and `main.py`):

| File | Handlers | Owner in the failing ship |
|---|---|---|
| `backend/main.py` | 2 | U8, whose requirements name no round 2; U2-F's list is "`google`, `data`, `site` (its files), `db_duckdb`" |
| `backend/src/data/invariants.py` | 1 | none (U1 is seeing-only) |
| `backend/src/site/freshness.py` | 1 | none in any ship |

Unless the seeing ship's units happen to classify them, the failing ship's merge fails the
guard or someone edits outside ownership. Smallest fix: U1 classifies `main.py`'s and
`invariants.py`'s entries in round 1 (it rewrites both files anyway), `site/freshness.py`
joins U2-S's and U2-F's rows, and the plan's U2-F line reads "every file of the six round-2
folders that U2-I and U8 do not own".

### 8. The health checks moved into the seeing ship are not run against production data first

Decision 3 ships the checks of F2.4, F6.3 and F6.4 in the seeing ship because "they only
record". Recording a `health-check-failed` makes the failure check answer 503: the uptime
monitor mails, and a cycle that finishes during the ship's second part fails `make ship` for
this release, whose exit 0 the one-address gate needs. An unknown district or a bad time zone
is cleared only by a code or table change, which is another ship. The plan's step 8 runs the
ship check and check-prepared read-only, not these checks.

Not verified: whether production data fails any of the three today; that needs production.
Verified: no step of the plan finds out before the ship.

Smallest fix: one step before the seeing ship, beside step 8: run the three new checks
read-only over the live seasons' published objects (the coordinator has the credentials that
`check_shims.py` will use), and put every event or district they name into the event
correction table or the district list on the ship branch.

### 9. Three fakes of outside systems are written from belief, with first contact at the ship's hand steps; one script has no test at all

- `sentry_setup.py` and its `FakeSentry` (U6c) rest on Sentry's interface for projects,
  detectors, workflows and monitors, which the requirements list as believed and partly
  unpublished. U6c may not reach Sentry, so it writes both the script and the fake from
  recollection; the first real call is the coordinator's step 3.
- `r2_api.py` (U6a) is Cloudflare's object interface with the account token, also believed
  ("fast enough for the build archive").
- `proxy_logs.py` (U6c) changes a setting of `statbotics-proxy`, the Worker in front of every
  API call, and no test or fake is named for it anywhere in the plan.

`SENTRY_AUTH_TOKEN` and both Cloudflare variables are present in this environment (checked
by name, no value read), so the coordinator can calibrate before the units start.

Smallest fix: step 0 gains a calibration by the coordinator: read-only calls to Sentry's
interface and to Cloudflare's object interface, the answers' shapes saved as fixture files
that `FakeSentry` and the `R2Api` tests are built from, each marked seen. `proxy_logs.py`
gets a test against a fake opener ("it changes the log export and nothing else of the
script"), and its real run stays the coordinator's.

### 10. Check 1: requirements and commands with no contained test

The Verification section exists and maps every F and G requirement. Every make target it
names either exists today (`test-backend`, `test-frontend`, `test-deploy`, `test-pages`,
`test`, `ship`, `ship-check`, `check-prepared`, `cleanup-policy`, `site-route-show`,
`reprocess-year`, `pause-cron`, `resume-cron`, `schedule`, `update-icons`) or is assigned in
interfaces 7.1. What has no contained test:

| What | State in the plan |
|---|---|
| F3.3, F3.4, F11.4, F12.2, F12.3, F13.7, F13.8 | steps by hand with an expected answer, as the spec has them; acceptable |
| F8.1, F8.3 | command "B" is given but no test is named; `check_shims.py`, whose `ok` licenses deleting three readers, has no test although `fake_gcs.py` exists. Add `test_check_shims.py`: "a season missing a field is named; all present prints ok" |
| G5's line in `DEPLOY.md` §2 | U7's `test_documents.py` cannot assert it (U6a writes the line later); no test. Add it to U6a's tests |
| `site_static.py copy` (`make archive-copy`) and `list` (the F3.3 gate) | implemented by U6a, no test named |
| `make private-bucket-check` | reads the server's R2 key from Secret Manager "never printed"; no test of that claim |
| `make sentry-test`, `sentry-usage`, `sentry-recent`, `proxy-logs-export` | no test named (`test_sentry_setup.py` covers `setup` only) |
| "A Sentry address that refuses or hangs" (Review focus 2) | only the refusal is tested; `sentry_report.send` has no timeout in interfaces 5.2. Add a timeout argument and "a send that times out is printed" |

### 11. Nothing checks that the two build archives hold the same builds before the reader switches

The seeing ship reads Google's archive and writes both; the failing ship reads the private
bucket's. The one copy is step 5 before the seeing ship. A ship of other work between step 5
and step 10, or a stay back on the release before the seeing ship (whose code writes Google's
only), leaves a retained build that the private bucket lacks; the failing ship would then
upload without that build's script files, and pages a browser kept from it break for up to
4 hours.

Smallest fix: the gate to the failing ship adds
`site_static.py list --archive gs://…` and `list --archive r2://…` printing the same lines;
if they differ, `make archive-copy` again (the copy is safe to rerun only if `copy` is
written so; say so in 6.2).

### 12. The mirror tools leave the Makefile in the seeing ship; their documents are not in U6a's list

U6a removes `mirror-env`, `mirror-copy` and `job-mirror-check` (interfaces 7.1). `DEPLOY.md`
describes them at lines 205 to 208 (`SERVICE_R2_MIRROR=r2`), 351 (the turn-on order), 418 and
432 to 456; `DATA-REFRESH.md` §8 is linked from there. U6a's `DEPLOY.md` task lists §1, §2,
§3's pause windows, the monitor's values and §9's token only, and its test "no mirror target
or step remains" reads the Makefile. Smallest fix: add those passages to U6a's document task
and a `test_documents.py`-style line "no document names a removed make target".

### 13. Small ownership contradictions

- Interfaces 8 has every unit "update the pins", so all eight seeing-ship units edit the same
  `PINNED` line in U7's two test files and every merge conflicts. Fix: units leave the pins
  alone and report their counts; the coordinator sets the pins at each merge.
- Interfaces 7.1 says the Makefile is U6a's, and its row `check-prepared`, `ship-check` says
  "changed by U6b". Fix: U6a writes those recipes; U6b owns only the scripts.
- U8 edits the `start` script in `frontend/package.json` while U5-F owns `frontend/**`:
  different lines of one file. Tolerable; say so in section 11.

### 14. The claimed spec problem about The Blue Alliance is real; three details of the plan's account need correcting

Verified, precisely:

- **What is fetched.** `frontend/src/utils.tsx` lines 66 to 76, `readTBA`: a `fetch` of
  `https://www.thebluealliance.com/api/v3` + path, with the header `X-TBA-Auth-Key`. Its one
  caller, `getMediaUrl` (lines 80 to 98), asks `/team/frc{team}/media/{year}`: the JSON list
  of a team's media for a season. From the item marked `preferred` it returns `direct_url`
  when the item's type is `imgur`, else `null`; any error becomes `null` (lines 82 to 86).
- **Where it is used.** The team page's overview, once per load
  (`frontend/src/pagesContent/team/overview.tsx` line 73), and the match page's photo row,
  once per team of the match, in sequence (`getMediaUrls`,
  `frontend/src/pagesContent/match/[match_id]/imageRow.tsx` line 21).
- **The key.** `TBA_API_KEY`, a 64-character literal at `frontend/src/constants.tsx` line 25,
  inlined into the site's scripts. Its SHA-256 equals that of the one 64-character literal in
  `backend/src/tba/constants.py` (line 7, `AUTH_KEY`); it differs from the `TBA_AUTH_KEY` in
  this environment (digests compared, nothing printed). So it is upstream's public key, not
  the server's.

Corrections to the plan's text:

1. **There is a second outside service.** The address returned is an Imgur one, and both
   callers put it in `<Image src=… unoptimized>` (`overview.tsx` line 233, `imageRow.tsx`
   line 40), so the browser also requests the photo from Imgur. The exception's sentence is
   false on two counts, and the owner's choice must cover both.
2. **The audit does list the site.**
   [The audit's details](../research/2026-12-11-fallback-audit/fallback-audit-details.md),
   line 69: "`frontend/src/utils.tsx:84` TBA photo helper catch: a team photo from TBA, third
   party", among sites examined and not counted. The plan's "a fallback the audit does not
   list" should read "the audit examined and did not count".
3. **The existing guard allows it on purpose.** `frontend/tests/guards.test.mjs` line 98
   exempts `utils.tsx` ("The Blue Alliance's team photos") and `frontend/CLAUDE.md` names
   the exemption. U5-S's "only `errorReports.ts` names Sentry's address" leaves that
   exemption standing, so the exception's last sentence, "a frontend test keeps it the only
   one", is not what the test shows.

The handling (commit the approved wording, list the sites as `baseline`, tell the owner)
is sound in direction, with one change: the choice goes to the owner at step 0, as its own
section of the plan with the three options and what a visitor sees under each, not "with the
undecided degradations" after the seeing ship, because U7 commits a sentence known to be
false into the root `CLAUDE.md` before then.

The other decisions and claimed problems, checked:

| Plan item | Verdict |
|---|---|
| Decision 9, problem 2 (`test-deploy` over the rig) | real, confirmed by the run in finding 1; the handling needs finding 1's fix |
| Decision 4, problem 3 (the roll sets `SENTRY_DSN`, `R2_PRIVATE_BUCKET`) | real: the details' roll sets `RELEASE_COMMIT` only; sound. The roll's three names are written in the recipe and in `SET_BY_ROLL`; have the test compare the two |
| Decision 5, problem 4 (`private-bucket-check`) | real; sound, with finding 10's test |
| Decision 3, problem 5 (health checks in the seeing ship) | real difference in the spec; the handling needs finding 8 |
| Problem 6 (the one-address gate's wording) | real; the gate needs finding 6 |
| Decision 2, problem 7 (U8 beside U2-F) | sound: `legacy_uploads` is in `publish.py`, `storage.py` and three tests of U2-F's; the ping route is in `data/router.py`; no file is shared |
| Decision 11, problem 8 (`test_sentry_setup.py` named twice) | real; sound |
| Decision 10, problem 9 (the proxy Worker cannot throw) | real: the script in `deploy.sh` lines 403 to 414 has no failing path a caller controls; sound |
| Decision 7 (`_alerted.json`) | sound; it makes a public GET write an object, bounded to changes of what is failing. It is a new stored object the spec's "New entities and identifiers" lacks: name it to the owner |
| Decisions 1, 6, 8, 12, 13, 14 | sound, with findings 5, 10 and 13 |

### 15. Smaller gaps in the interfaces

- Section 2's evidence key holds a date and TBA's path, not a season; U2-S's "deletes evidence
  of a closed season" must derive one. Say how (the year in the event key, else the date's).
- 7.2: "in the seeing ship only, `failure_check.py --init` runs": say what makes a later
  ship not run it (the line is removed by U8), or let it run always, since it writes only if
  absent.
- 5.3: the location workflow's "first step `in_progress`" cannot precede `actions/checkout`,
  which brings the script. Say "first step after checkout".
- 7.1 `sentry-test`: the one-off job's settings are not listed; U1's `--test` entry and
  U6a's recipe must agree. Give the job `--list job`'s settings plus `RELEASE_COMMIT`.
- `sentry.env` also holds `R2_PRIVATE_BUCKET`, and `SENTRY_DSN` names the server's address on
  the service and the pages' address in the export. Both follow the spec; a clearer file name
  (`rig.env` is taken; `ship.env`) costs one line now.

## The six checks asked for

1. **Verification section.** Present and complete by requirement. Gaps are finding 10; the
   one command that cannot run as assigned is finding 1.
2. **Parallel units.** Shared files: findings 4 and 13. Cross-unit shapes not fixed: findings
   3, 5 and 15. File existence and command lines were checked: B1 and F1 run as written
   (no frontend test depends on the working directory); 6246 is free (the page suite uses
   6247 and 6248); the test export's settings are in `frontend/tests/pages/run.mjs`, U5-S's.
3. **Each ship alone.** The seeing ship changes for a visitor only the footer and one late
   script; for an API user, `/info` loses seven keys, as the spec says. Nothing in it needs
   an object that does not exist at that point: the DSNs, the private bucket and its key
   check precede it, and the uptime monitor follows it. Going back works from each ship,
   given finding 11. What stops a ship: findings 1, 2, 3, 6, 8.
4. **Containment and timers.** No named test reaches outside or waits on a production timer;
   every wait named is a setting or a clock. Fakes missing or unseen: finding 9; the untested
   hang: finding 10.
5. **Decisions and spec problems.** Finding 14.
6. **What would stop a ship or break production as the plan stands.** Findings 1, 2 and 3
   (a test gate or a check fails), 5.3 (an unwrapped route raises from U3's code), 8 and 11.

## Per-lens dispositions

**Lens 1, identity and entities.** One finding, folded into 14: `failures/_alerted.json`
with keys `{source}:{reason}` is a new stored object and key grammar that the spec's "New
entities and identifiers" lacks; it is documented in interfaces 2 and 5.1, and must be named
to the owner at hand-off. Checked otherwise: the release is named by the full commit
everywhere; no run id, branch or PR number becomes a key; sources come from one file;
subjects are bounded by `SUBJECT_PATTERNS`; the evidence key's grammar is written down
(with finding 15's gap on its season).

**Lens 2, single source of knowledge.** Two small findings: the roll's three setting names
exist in the recipe and in `SET_BY_ROLL` (finding 14's table), and round 2's folder list is
written in the spec, the plan and the guard (finding 7 is its symptom). Checked and passed:
sources and schedules have one home (`sources.json`), read by the server, `make schedule`
and the pause targets; required settings have one list, read by the start command, the
settings check and the job; the guards' scope is pinned by a test against the document.

**Lens 3, state and caching.** No finding beyond 5.1, 5.2 and 11. Checked: every record
write is conditional on the ETag with a stated retry and a stated failure; two writers are
tested; `_alerted.json` uses the same rule; the record is said to be the correctness state
and lateness is derived from it; no "remember to run" step is added except the two
`make sentry-setup` runs and the archive copy, which are steps of the plan with expected
answers.

**Lens 4, config, secrets and environment.** Finding 2 (`PROD`). Checked and passed: every
new setting has a named home and a typed read; a missing one fails closed, naming itself;
no secret is written to a file (`sentry.env` holds DSNs and names, no token); tokens are
tested by name only. Naming notes in finding 15.

**Lens 5, layering and placement.** No finding. Checked: failure recording sits in its own
package and other units reach it through three calls; pages reach Sentry through one module
behind a guard; the failure check joins the already public `/v3/data` routes, as the spec
states; no second vendor layer is added; `sentry_setup.py` attempts and reports what Sentry
refuses instead of demanding a configuration.

**Lens 6, succession.** Findings 12 (the mirror tools' documents) and 3 (the reader of the
archive left behind). Checked and passed: the old `/info` flags, `copy_gcs_to_r2.py` and its
test, the way back's pieces and `site-route-show` each have a named unit and ship; deleted
infrastructure waits a release.

**Lens 7, vocabulary and naming.** No finding that blocks. Checked: the plan and the
interfaces use the requirements' terms; the unit names are distinct; the one collision the
plan found (`test_sentry_setup.py`) is resolved by decision 11. Notes: `SENTRY_DSN` for two
addresses and `sentry.env` for a file with a bucket name (finding 15).

**Lens 8, security invariants.** No new finding; two things to add to tests. Checked: no
event is built by serialising a request or environment; the public answers carry only
source, kind, subject and times, tested with a planted host and key; the rig's reports are
tested for the TBA key and the Cloudflare token. To add: U1's planted-secret test should put
the key in a stack frame's local variable too, since `sentry-sdk` sends frame variables by
default and 5.1's replacement is promised "in every string"; and finding 10's test of
`private-bucket-check`. The frontend's TBA key literal stays in the site's scripts
(finding 14); it is upstream's public key. Invariants touched, for the owner: pages gain a
request to a third party (already in the spec), and finding 14's two existing ones.

**Lens 9, proportionality.** Nothing to cut that the spec did not ask for. Costs the plan
adds, to be named to the owner as costs: one stored object (`_alerted.json`), one make
target used once (`private-bucket-check`), the per-merge pin reconciliation (finding 13
makes it cheaper), and two `make sentry-setup` runs. Of this review's own fixes, findings
12, 13 and 15 are worth doing only as one-line edits; none justifies a new mechanism, and
finding 11's fix is a comparison of two listings, not a new state.

## Verdict

Building can start once findings 1 to 7 are folded into the plan and the interfaces; they
are text edits and two additions to step 0. Findings 8 to 11 are folded in before the seeing
ship rolls, 9's calibration best at step 0. Finding 14's choice goes to the owner at step 0.
