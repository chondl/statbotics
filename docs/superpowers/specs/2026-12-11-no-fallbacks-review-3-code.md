# No fallbacks: code-grounded review of the revised design (review 3)

Written Sat 2026-12-12 08:57 PT. Reviewed:
[the design](2026-12-11-no-fallbacks-design.md) and
[its details file](2026-12-11-no-fallbacks-design-details.md) at commit `de78672`, against the
tree of `cph-staging` at `84a6a06`. Every finding below was checked in the code or documents
named; where a point rests on an outside system's behaviour and was not observed, it says
"believed". Earlier reviews in this folder were not read. Nothing but this file was changed.

Terms are the design's. "The spec" means the two files together; "main" and "details" name one
of them.

**Verdict: not ready for the owner.** Direction A's list of what goes is incomplete in ways
that break a make target, a daily job and a check (findings 1 to 4). Direction B's
compatibility check cannot be built as specified, and its one-way rule about the global epoch
contradicts the code (findings 5 to 9). The rest are smaller.

## Defects, most serious first

### 1. The data-URI icon files are read by the pipeline itself, so removing them breaks icons (direction A)

**Where.** Main F3.3; details "The way back: what goes and what stays", row "Data-URI icon
files `icons/{year}/{start}` [C7]" ("read by site builds older than the icon sheets"); U8's
row (owns `backend/src/google/icons.py`); Verification F3.3 "no data-URI icon file … is
written".

**Evidence.** The icon files are the pipeline's own stored input, not only a shim for earlier
builds:

- `backend/src/data/avatars.py:262`: `earlier = icons.read_icon_files(year - 1, bucket)`, the
  source of "a team without an avatar takes its latest earlier season's icon". That is D5,
  which the spec keeps and F10.2 tests.
- `backend/src/data/avatars.py:208-213`: every season before 2018 takes its icons from 2018's
  icon files, and creates them if absent.
- `backend/src/google/icons.py:195-211`: `sheets_for_seasons_without` finds seasons "that have
  icon files" and builds missing icon sheets from the icon files.
- `docs/superpowers/rig/deploy/check_prepared.py:160-164`: check-prepared decides which
  seasons must have icon sheets by a HEAD of `icons/{y}/{s}` at the data address. With no
  icon files it checks no sheet at all and passes (pattern P8).

**Smallest fix.** F3.3 removes only what an earlier site build reads: the R2 copy of the icon
files and the declared list's entry. Google's copy stays as pipeline state (and leaves the
"prepared file" vocabulary), or F3.3 names what replaces each of the four reads above.
check-prepared takes its list of seasons from the sheet indexes or the index, not from the
icon files.

### 2. `make smoke` reads the unversioned copies and two page routes that F3.1 removes (direction A)

**Where.** Main F3.1 ("only the old frontend reads files by their plain names", "only the old
frontend reads them"); details rows C6 and C10; change-over ("the checklist of `DEPLOY.md` §2").

**Evidence.** `docs/superpowers/rig/smoke/smoke.py` reads `teams/all`, `team_years/{year}`,
`events/{year}` and `event/{key}` by plain name from Google's storage (lines 134, 138, 149,
159, 178, 267, 273) and `GET /v3/site/team_years/{year}` and `/v3/site/event/{key}` (lines
123, 160, 179). `make smoke` (Makefile line 370) is an item of the mandatory checklist
(`DEPLOY.md` line 167), which the change-over says every ship works through. After the
failing ship the plain-name objects stop moving and the two routes answer 404, so 7 of its 9
checks fail or compare stale data. `docs/superpowers/rig/verify/trailing.py` (`make
verify-trailing`) reads through `manifest.json` first, then a plain name (line 96), then
`/v3/site/{path}` (line 110): its two second addresses die silently. Also
`verify/capture_baseline.py` and `verify/compare_verification.py` read
`/v3/site/team_years/…`. None of these files is named in the spec, owned by a unit, or inside
the fallback guards' scope ("the rig's scripts 10" are the four scripts in `rig/deploy/`:
2 + 1 + 4 + 3 handlers, counted).

**Smallest fix.** Add `smoke.py` and `verify/trailing.py` to U8 (or U6): smoke reads through
the index and the public API; `trailing.py` loses its two second addresses. Say what happens
to the two `verify/` comparison scripts (delete or keep as historical). Correct the two "only
the old frontend" sentences.

### 3. `deploy.sh dns-pp` still points the site's address at the proxy Worker after the map entry is removed (direction A)

**Where.** Main F3.1 and F3.4; details row "`deploy.sh` `step_frontend`, `build_web_image`,
the `frontend` step, the web service lookup in `deploy_cf_target`" and row "The site address's
entry in `statbotics-proxy`'s map".

**Evidence.** `deploy_cf_target` (`deploy.sh:383-427`) does three things with the site's
address, and the spec lists one: the map entry (line 404). It also POSTs the Worker route
`statbotics.popcornpenguins.com/*` to `statbotics-proxy` (lines 420-424), with the answer
sent to `/dev/null`. Today that POST is refused only because a route with that pattern
already exists (believed, Cloudflare's rule); on a zone where it is absent, the route is
created, and the proxy, now without the entry, answers "Not found" for the whole site. F3.4
tells the operator to run exactly this step. Not listed either: `step_images` calling
`build_web_image` (line 230), `all` calling `step_frontend` (line 550), the variables
`WEB_SERVICE`, `IMAGE_WEB`, `WEB_MEMORY`, `WEB_CPU` in `deploy.sh` (the spec lists the
Makefile's only), the header and usage comments, and the `point` half of `site_route.py`,
which only `site-route` and `site-route-back` call.

Order: F3.4 deletes the service first and redeploys the proxy after. In between the proxy
holds an entry for a host that no longer exists. Harmless while the route points at
`statbotics-site`, but the safe order costs nothing.

**Smallest fix.** U8 removes the site's address from the route loop of `deploy_cf_target`
(the proxied record stays: `statbotics-site`'s route needs it) and removes `site_route.py
point`. F3.4 redeploys the proxy first, then deletes the service and images.

### 4. Direction A's list of documents, tests and policy is incomplete

**Where.** Details row "The way back's sections and sentences in `DEPLOY.md` §2, §7 and §10,
the root and frontend `CLAUDE.md`, and `DATA-REFRESH.md`"; U8's and U7's rows; Verification
F3.1.

**Evidence** (search of the whole tree for `web-pp`, `site-route`, `way back`, `ping/event`,
`legacy_uploads`):

- Documents not listed: `docs/superpowers/rig/STAGING.md` lines 34, 46-47;
  `docs/superpowers/rig/BILLING.md` lines 418, 439, 546; `DEPLOY.md` outside the three
  sections named: line 28 (opening), 73-81 (§1), 361, 417 (§9); `backend/CLAUDE.md` line 9
  and the "Router Structure" row for `src/site/`; `frontend/package.json`'s `start` script.
- `docs/superpowers/rig/deploy/artifact-cleanup-policy.json` keeps 5 versions of packages
  prefixed `statbotics-web`; the Makefile comments at lines 24, 148-149 and 445 describe a
  frontend image.
- Tests of what is removed, owned by no unit: `backend/tests/test_ping.py` (9 requests to
  the ping route, and two tests of the gate that must survive); `test_team_lifecycle.py:624,
  649`, `test_team_blob_gate.py:284, 301` and `test_manifest_integrity.py:288` (all assert on
  `legacy_uploads`).
- Ordering: U7 lands first and ships with the seeing ship, and it removes the way back from
  the three `CLAUDE.md` and owns `test_documents.py` with "no document … describes the way
  back". But the way back is retired in the failing ship and deleted after it. For one whole
  ship the rules do not mention a service and a make target that still exist, and that test
  cannot pass until U8 has edited `DEPLOY.md`.

**Smallest fix.** Extend the row to the files above; give U8 the four test files and the
cleanup policy; move the `CLAUDE.md` removal and the "describes the way back" test from U7 to
U8.

### 5. The compatibility check cannot tell a field a writer writes from one a reader uses (direction B)

**Where.** Main F12.6, F12.7; details F12.6 ("each entry … gains the fields its readers use"),
F12.7, Interfaces ("`fields`, a list of the keys its readers use").

**Evidence.** `backend/tests/data/prepared_files.json` today holds, per entry, `path`,
`resolve` and `pages`. The spec adds one list, the fields readers use. The rule to check is
"a reader starts to rely on a field only one release after a writer starts to write it". Take
release N+1 adding field `f` to an entry's `fields`. The check must ask whether release N
writes `f`, and N's list cannot say: N's list holds only what N's readers used, and a field
written but not yet read is in no list. So adding a reader of a field the previous release
never wrote, and adding a reader of a field it did write, produce the same pair of lists. The
check as specified either passes both or fails both.

What the check does not cover even when fixed, each read by a release after a rollback:

- Parquet tables (`parquet/{year}/…`), read by the API and by the publish reads through
  DuckDB. `backend/CLAUDE.md` records one such break already: a season whose Parquet predates
  `ca_half` answers no rows.
- The new failure record objects (`failures/{source}.json`): an older server that cannot read
  a newer record answers `record-unreadable`, and the rollback's own ship then fails its
  failure check.
- `live/_record.bin`, `state/avatars/*`, the TBA cache archives, `builds.json`, the team part
  files' own layout, nested keys below a row, and any change of a value's meaning.
- The frontend's side: nothing derives the declared fields from the readers in
  `frontend/src/api/`. "The rehearsal checks every writer writes them" checks writers only, so
  a reader that uses an undeclared field passes.

**Smallest fix.** Two lists per entry, `written` and `read`; the rehearsal checks `written`
against real publishes and the frontend fetcher tests check that readers touch only `read`;
the check is `read(new) ⊆ written(old)` and `read(old) ⊆ written(new)`. Add a sentence naming
what stays outside the check (the list above), with the snapshot's existing "refused, full
cycle" as the model for each.

### 6. A change of the global epoch is not one-way in the code (direction B)

**Where.** Main F12.8 and "What a rollback does not roll back" ("only a change of the global
epoch itself is one-way"); details F12.8.

**Evidence.** `backend/src/google/storage.py:192`: `manifest.hist_epoch = max(prev_epoch,
HIST_EPOCH)`. The stored epoch never goes down. `backend/src/google/year_epoch.py:91` uses
`max(effective_hist_epoch(manifest, year), HIST_EPOCH)` when a past season is published.
The frontend reads the epoch from the index, not from a constant. So redeploying code whose
`HIST_EPOCH` is lower changes no address: the index keeps the higher epoch and the older code
publishes under it. A rollback across a bump behaves like any other rollback. What a bump
changes is the renderer's output for every season, which is the compatibility rule's subject,
not the epoch's. As written, `make rollback` refuses exactly when a renderer change across
all seasons has gone wrong.

What the code does make hard to cross, and the spec leaves to a sentence in a pull request:
a change of `CURR_YEAR` (the season rollover). `backend/CLAUDE.md` "Season Prep" describes
state that moves at the rollover and is not code: the bootstrap trailing cycle, the index's
`trailing_year`, and window close removing a season's entries. Not verified by a run.

**Smallest fix.** Drop the automatic one-way mark for the global epoch, or state the real
hazard and its evidence. Decide whether a `CURR_YEAR` change is marked automatically (the rig
already reads `CURR_YEAR` from `constants.py`, Makefile line 368).

### 7. `make rollback` can merge a commit that `make ship` then refuses, and nothing checks the tree it ships (direction B)

**Where.** Main F12.5, F12.7; details F12.5, F12.7.

**Evidence, three gaps in the sequence "restore commit, pull request, merge, pull, `make ship`":**

- F12.6 promises compatibility with the release before only. F12.5 accepts any commit that
  has a release record. A rollback of two releases is merged into `cph-staging` first, and
  only then does `make ship` run F12.7's comparison with production and refuse. The branch
  head is then a tree that cannot ship. F8.4's check sits later still, in `site_static.py
  stage`, which runs after `build` and `deploy` (`ship: build deploy ship-site`, Makefile
  line 195): a refusal there leaves the older server live with the newer site.
- The suite is skipped "because the restored tree equals" the release's tree. That holds for
  the restore commit. `gh pr merge --merge` (the repository's rule) makes a merge commit
  whose tree equals it only if nothing else merged in between. Nothing in F12.3 or F12.5
  compares the tree of the commit being shipped with the release's tree, and nothing says how
  `make ship` knows this ship is a rollback ("the ship records the release as a rollback").
- Nothing records that the suite passed for a release: `make ship` does not run `make test`
  (it is a checklist item), and F12.1's "result of each check" is the three checks after the
  upload. The argument for skipping rests on the checklist having been followed.

Also not stated: the restore covers the whole tree, so it reverts the rig (the `Makefile`,
`release.py` and `site_static.py` that run the ship are the rolled-back ones), the location
tables, `sources.json`, and every document; files added since are deleted by the restore
commit. And the rest of `DEPLOY.md` §2 (the separate `yarn export`, the review item, `make
smoke`) is not said to be skipped, so "live in about 4 min 30 s" counts only the suite.

**Smallest fix.** `make rollback` runs F12.7's comparison (and F8.4's) against production
before it opens the pull request, and refuses there. `make ship` decides "this is a rollback"
by one derived fact: the tree of its head equals the tree in an earlier release record; that
fact is also what permits skipping the suite. F12.1 records the suite's result or the
sentence about the suite is dropped. One sentence says the restore is of the whole tree.

### 8. The seeing ship has nothing to roll back to

**Where.** Details F12.10 ("the first release record is the seeing ship's"), F12.5 ("checks
that a release record names that commit"); main "Order of work" item 6 ("The seeing ship
going red").

**Evidence.** Production today has no release record, and F12.5 refuses a commit without
one. The seeing ship is the largest of the three (F2, F4, F5, F9, F11, F12, the guards) and
the spec lists it as a risk, yet if it goes wrong `make rollback` refuses the only earlier
state. The same gap reaches F8.4: the builds retained today (`builds.json` holds `build_id`,
`staged_at`, `shipped_at`, `files`; no commit) have no record, so `site_static.py stage`
cannot learn what they read. The spec does not say whether it then refuses or skips; a skip
is a check that passes on what it cannot judge.

**Smallest fix.** Before the seeing ship, write one release record for the commit in
production (its tree, image digest, revision and build id are all readable today). F8.4 says
a retained build with no record refuses the removal, not the ship.

### 9. `/release.json` is kept by browsers for 4 hours, like the page it is meant to check

**Where.** Main F12.2 ("A person who suspects a page is stale compares its footer with
`/release.json`").

**Evidence.** `frontend/public/_headers`: `/*` gets `Cache-Control: public, max-age=14400`;
only `/_next/static/*` differs. `/release.json` falls under `/*`. A browser that holds 4-hour
old HTML holds a 4-hour old `/release.json` just as long, so the comparison shows agreement.
The ship's own read (a fresh request) is unaffected.

**Smallest fix.** A `_headers` rule gives `/release.json` `no-cache`, with a line in the ship
check that asserts it, as it does the other two lifetimes.

### 10. "One object per release, never overwritten" and "written when live and again when checked" contradict

**Where.** Main and details F12.1.

**Evidence.** One name, `releases/{UTC time}-{short commit}.json`, written twice. Either the
second write overwrites, or the two writes carry two times and a release has two objects.
`make releases`, `make rollback` and F12.3's "previous release record" all need to know which.

**Smallest fix.** Say it: two objects per release (`…-live.json`, `…-checked.json`), or one
object whose second write is conditional on the first's generation.

### 11. `RELEASE_COMMIT` is in the image, but F5.3 looks for required settings on the service

**Where.** Details F5.1 (lists `RELEASE_COMMIT` among settings read through `required`),
F5.3 ("reads the live service's setting names … refuses to roll when a required one is
missing"), F12.2, U4 ("the image's `RELEASE_COMMIT` build argument").

**Evidence.** Two points. `--list server` prints `RELEASE_COMMIT`; the service's own settings
never hold it, so F5.3 as written refuses every ship, or needs an exception nobody specified.
And `build-api` is `gcloud builds submit --tag …` (Makefile line 163), which takes no build
argument; passing one needs a build config file, as the retired `build-web` used (lines
172-174). U4 owns the `Dockerfile` and U6 the Makefile, and the interface between them (the
argument's name and how it is passed) is not in "Interfaces between units". A changed build
command also changes the 1 min 37 s to 1 min 51 s the timing rests on.

Related, in main "How long a ship takes": "an image build whose cached layers cannot be used
(a change to the server's Python requirements)". Nothing in the repository configures a
layer cache for Cloud Build (plain `--tag`, no `--cache-from`, no kaniko setting), so every
build already installs the requirements; the three measured times include that. Believed,
from the absence of configuration.

**Smallest fix.** Split the helper's list: settings the service must hold, and values the
image holds. Fix the build argument's name and passing in the interfaces section.

### 12. F1.9 decides for events what choice A puts to the owner

**Where.** Main Terms ("season data … `event/{key}` …"), F1.1 ("the outcome follows its file
group under choice A"), F1.9 ("An event whose own file cannot be rendered keeps its last copy
… every other event publishes"), choice A's recommendation ("season data, which must agree
with each other").

**Evidence.** `event/{key}` is season data. Under choice A's option 1 or 2 a season-data file
that cannot be rendered fails the cycle; F1.9 says the same file's failure never does. F1.9
is option 3 for one file of the group, fixed in the body, and it publishes season data that
do not agree with each other, which is the recommendation's own argument against option 3.

**Smallest fix.** Either move event files out of "season data" into a group of their own with
a stated reason (one bad event must not freeze a weekend), or put F1.9 inside choice A.

### 13. Tests that "read the Makefile" cannot show the outcomes they are named for

**Where.** Details Verification, rows F4.4, F5.3, F12.1, F12.3, F12.7, F4.1's rig part,
F4.10 to F4.12, all in `test_ship_target.py`.

**Evidence.** The row for F4.4 says the test "reads the Makefile; never `make -n`, which runs
recipes here"; the rows for F4.11 and F4.12 say "fake `gcloud`", which means running a
recipe. Outcomes such as "fails when one check fails" or "refuses a checkout whose head is
not `origin/cph-staging`'s" depend on how a recipe's lines chain, and the Makefile's own
comment (lines 426-430) records that `.ONESHELL` is ignored by GNU Make 3.81 on macOS, so the
same text behaves differently on the two machines that run it. A test of the text passes on
both. `ship` today is three prerequisites and no recipe (line 195), so the new sequence
(record when live, three checks, record when checked) has to be written somewhere.

**Smallest fix.** The ship's sequence lives in `release.py` (already planned, standard
library), which the `ship` recipe calls in one line; the tests run it with fake `gcloud`,
`wrangler`, `git` and `gh` on the path and assert exit codes and records.

### 14. Units: files with no owner, files with two, and names that match several files

**Where.** Details "Units of work".

**Evidence.**

- "replaces the four environment reads in `constants.py`, `storage.py`, `site_store.py` and
  `tba/main.py`": the reads are in six files. Also `backend/src/tba/cache.py:87`
  (`REFRESH_TBA`) and `backend/src/db_duckdb/main.py:17` (`DUCKDB_SYNC_TTL`), both of which
  F5.1 moves into `settings.py`.
- `router.py` (U2, and U8's "the ping route in `router.py`") matches
  `backend/src/data/router.py` and `backend/src/site/router.py`; U8 edits both (the ping
  route in the first, the root `/` in the second). `publish.py`, `storage.py`, `snapshot.py`,
  `sweep.py`, `avatars.py` are given without paths.
- No owner: `backend/src/data/tba.py` (where the cycle uses the quality filter's and the
  rankings' results, F2.1), `backend/src/site/match.py` (the Upcoming renderer, F1.8),
  `backend/src/google/year_epoch.py`, `docs/superpowers/rig/smoke/` and `rig/verify/`, and
  every existing test file except `test_rollover_rehearsal.py`, though Verification puts new
  tests in about 25 of them.
- Two owners at once: `backend/main.py` is U1's, but F5.6's removal of `/info` `R2_MIRROR`
  is U2's "backend parts".
- `backend/scripts` is out of the guards' scope as "one-off operator scripts", but
  `make_location_tables.py` is run weekly by `location-tables.yml` and is edited by U3 for
  F11.1.

**Smallest fix.** Full paths in the table; add the unowned files to a unit; say each test
file belongs to the unit that owns the code it tests.

### 15. Smaller statements about the code that are wrong or loose

- Main Terms: "`builds.json` lists every site build". It lists retained builds only:
  `site_static.py:156-157` writes back `retained(builds, now)`.
- Main choice C: "`make ship` refuses any checkout that is not a clean `cph-staging`".
  `check-deploy-src` (Makefile lines 120-132) checks the branch's name and uncommitted
  changes under `backend` and `frontend` only: not the rig, not whether the head is
  `origin`'s. F12.3 fixes this; the sentence about today overstates it.
- Main "Retiring the way back": "cannot be rebuilt". It cannot be rebuilt from this branch's
  head; a commit before the static export still builds it. "Final" is the owner's direction
  and stands; the reason should be the accurate one.
- Details "Counts at `8f67bc0`" under a heading that says code facts are those of `84a6a06`
  (`8f67bc0` is an ancestor; the counts were not re-taken).
- Main choice C option 2: the workflow "runs the suite and `make ship`", so a rollback under
  it runs the suite (93 to 103 s) and passes 5 minutes; the option's costs do not say so.
  Option 1's rule makes every documents-only merge a full ship; that cost is not stated
  either.
- Main F6.3 ships the writer ("every season-wide file carries its windows") and the reader
  ("one that lacks them is missing data") in the same ship, the failing ship, against F12.6's
  own rule. It also does not say whether past seasons' files count; if they do, every past
  season needs a reprocess before the reader ships (2 h 28 min on Fri 12-11, ship 1 record),
  and the change-over lists none. Which files carry `unsettled` under `hist/` was not
  verified.

## What was checked and holds

- Ship times: 17:03:09 to 17:06:30, 19:58:32 to 20:01:56, 23:10:58 to 23:14:32 give 3 min
  21 s, 3 min 24 s, 3 min 34 s; Cloud Build 1 min 50 s, 1 min 51 s, 1 min 37 s; remainders
  1 min 31 s to 1 min 57 s; `make test` 93 s and 103 s (ships 2 and 3); the ship check
  23:19:34 to 23:25:07; the fixed 90 s is `ship_check.py:281`.
- Ten page routes plus the router's root, with the two filtered routes kept: 12 routes in
  `backend/src/site/{event,match,team,team_year}.py` and `/` in `site/router.py`. No page of
  the current frontend calls the ping route or a page route (`BACKEND_URL` is used only in
  `serverExceptions.ts` and the API reference page's frame).
- `team_to_events` has no reader in the backend, the current frontend or the rig (only the
  page suite's fixtures write it).
- `deploy.sh dns-pp` does look the old service up (line 391, under `set -e`), and
  `step_scheduler` creates four of the five jobs.
- The blob collection deletes only under `v2/` (`storage.py:600`), so `failures/`,
  `evidence/` and `site-builds/releases/` are safe from it; `site_static.py` lists only
  `files/`.
- Teams 12476 and 7335 are in neither location table. `backend.yaml` runs on `master` only;
  `location-tables.yml` runs Mondays.
- The 61 items: every M, D and C row has a disposition; 30 + 13 = 43; 43 + 1 + 14 + 3 = 61.
- No leftover of a whole-site archive, of re-shipping a previous build, or of a choice about
  the way back was found; "archive" now means only the script files' store. No requirement is
  phrased "under option N" for a removed choice.

## Per-lens dispositions

1. **Identity and entities: finding.** The design adds a release (identified by its commit),
   release record names `releases/{UTC time}-{short commit}.json`, source names, kinds,
   `failures/{source}.json`, and the evidence path grammar
   `evidence/tba/{date}/{path}.{time}.json`. There is no "New entities & identifiers" section,
   which the lens requires for the owner. The identifiers themselves are sound: a release's
   durable identifier is a commit that F12.3 keeps in the repository for good. Finding 10
   (one name, two writes) belongs here too.
2. **Single source of knowledge: findings.** The declared fields are authored by hand beside
   the frontend readers with a guard on the writers' side only (finding 5). The fallback
   guards' counts sit in test files beside the JSON list: deliberate, and stated. `sources.json`
   as the one place for sources and schedules passes: it replaces `deploy.sh`'s copy.
3. **State and caching: findings.** The failure record's category is stated (conditional
   writes, per-source objects): pass. The release record's write rule is contradictory
   (finding 10). No remembered manual step is added except "ship after every merge" under
   choice C option 1, which is put to the owner.
4. **Config, secrets, environment: findings.** `RELEASE_COMMIT`'s home conflicts with F5.3
   (finding 11); the export's fourth setting has no name. Fail-closed is the design's point
   and passes. No secret lands in a file: the alert's address is a command-line argument, and
   the TBA key leaves the source.
5. **Layering and placement: finding.** The ship's logic placed in Makefile recipes cannot be
   tested for outcomes (finding 13). `release.py` standard-library only, and `settings.py` as
   the one typed read, pass. No route crosses the authentication line: the failure check is
   public by design and its content is bounded (F4.3).
6. **Succession: findings.** This lens is direction A, and the sweep is incomplete: findings
   1 to 4 (icon files still read, smoke and verify scripts, the route loop and
   `site_route.py point`, documents, tests, the cleanup policy). The state story for the
   removed service and images is stated (deleted by the operator): pass on that part.
7. **Vocabulary: minor findings.** "Prepared file" covers the icon files, which are also
   pipeline state (finding 1). `router.py` and other bare file names are ambiguous (finding
   14). The defined terms (ship, release, rollback, live, checked, archive, retained build)
   are used consistently in both files: pass.
8. **Security invariants: pass, security-neutral with two strengthenings.** No raw error
   reaches a public object (F4.3, with a test); evidence objects exclude request headers; the
   key leaves the source. Release records sit in a publicly readable bucket and hold commit,
   digest, revision and times, none secret. `make rollback` merges its own pull request, which
   the repository's rules already allow an agent to do.
9. **Proportionality: findings.** The automatic one-way refusal for the global epoch defends
   against nothing the code allows (finding 6): recommend dropping it. `make rollback`'s
   requirement of a release record is cheap and useful once one record is seeded (finding 8).
   Operator steps and states this design adds, to be named to the owner as costs: a ship after
   every merge (choice C option 1); the start-up calibration; five decommissioning steps;
   `make schedule` and `make resume-cron` once; the pause note; one-way marks written in pull
   requests; and, with finding 5's fix, two field lists to maintain per prepared file.
