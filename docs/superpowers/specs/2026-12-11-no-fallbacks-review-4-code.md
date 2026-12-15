# No fallbacks: code-grounded review of the spec at 1004e02

Review of [the no-fallbacks design](2026-12-11-no-fallbacks-design.md) ("main") and
[its details file](2026-12-11-no-fallbacks-design-details.md) ("details") at commit `1004e02`
on `spec/no-fallbacks`, against the code of that worktree, read Sat 2026-12-12 (Pacific).
Every finding below was checked against the code, the git history or production (GET and
HEAD only); what was not checked is said. Line numbers are those of the worktree.

Two things were run, both outside the repository:

- A HEAD of every icon file at Google's public bucket and at the data address
  (Sat 12-12): 275 files at each, 275 of 275 with the same MD5, 37,786,010 bytes, no file
  for 2021. F3.5's figures and F3.6's step 1 hold.
- F12.2's procedure for the three ships of Fri 12-11, in a throwaway clone
  (`git revert -m 1` of each merge, newest first, then `git diff <previous>`). Results are
  in finding 3.

## Defects, most serious first

### 1. Going back one release from the ship that switches the icon files damages the R2 copies once Google's copies are deleted

**Where.** Main F3.6 step 3 and change-over step 5 ("the deletion from Google's storage
after it"); details "What the previous release meets" (no row for the icon files).

**Evidence.** F3.4 holds the decommissioning for one release so that going back never
meets something deleted. F3.6 does not: the operator deletes
`gs://statbotics-staging-site/icons/` as soon as the switching ship's check-prepared and
one icon job have passed. The release before the switch reads the icon files from Google's
storage only:

- `backend/src/data/avatars.py:262-263`: `earlier = icons.read_icon_files(year - 1, bucket)`
  then `earlier = earlier or {}`. With Google's copies gone, every team without an avatar
  of its own in the season loses its earlier icon.
- `backend/src/google/icons.py:74-79`: the write is skipped only when Google's copy has the
  same MD5; with no copy there it writes R2 first, so the sparse file replaces the R2 copy
  that F3.5 calls "kept for good". `write_sheets` then rewrites the icon sheets the pages
  draw from, also sparse.
- `avatars.py:207-213`: for a season before 2018 with no 2018 files, it refetches 2018 in
  full.

The daily icon job runs this for the live seasons at 07:30 UTC, so one night after going
back, most teams' icons are gone from the pages (in the preseason few teams have a 2027
avatar). Repair needs a reprocess of the seasons from 2018 on, in order.

A second writer has the same effect before the deletion: `make mirror-copy`
(`backend/scripts/copy_gcs_to_r2.py:38`, `PREFIXES = ("v2/", "hist/", "home/", "icons/")`)
copies any Google object whose MD5 differs from R2's (`plan`, lines 93-102). After the
switch Google's icon files are stale, so a run of it replaces newer R2 icon files with
older ones. Neither file names this script, its test (`backend/tests/test_copy_gcs_to_r2.py`)
or the target; no unit owns them.

**Smallest fix.** In F3.6, step 3 waits for the release after the switching ship, in the
words F3.4 already uses; add one row to the state table ("the icon files: the previous
release reads Google's copies, which stay until the release after the switch"). Delete
`make mirror-copy`, `make mirror-env`, `deploy.sh backend-r2` and `copy_gcs_to_r2.py` with
its test under F5.6: they exist for the change from mirror off to mirror on, which F5.6
ends (see finding 8).

### 2. Two rows of the state table misstate what the code does

**Where.** Details "What the previous release meets", rows "`manifest.json`" and "The
snapshot". F12.3 rests the safety of going back on this table, "from the code".

**Evidence.**

- **`manifest.json`.** The row says `Manifest.from_json` "takes known keys only; its next
  write drops those keys. A new key that must survive ships after the code that carries it
  forward". The code does the opposite: `backend/src/google/publish.py:68-70` keeps
  `extra`, "Unknown top-level keys, carried through untouched so an older writer never
  strips a newer writer's fields"; `to_json` (line 79) starts from `dict(self.extra)` and
  `from_json` (line 116) fills it. A new key survives the previous release's writes. What
  the previous release does drop is the key from `manifest.bin`: `build_r2_index`
  (`backend/src/google/team_parts.py:89-94`) writes a fixed set of keys.
- **The snapshot.** The row says the previous release "refuses one of another schema or
  model fingerprint, notes it, and runs a full current-season cycle". Today's code does
  not: `_curr_year_gate` (`backend/src/data/router.py:348-359`) answers
  `{"status": "skipped", "reason": "snapshot-unreadable"}` and sets `partial_skipped`, on
  every tick, until an operator runs `make reprocess-curr-year` (`backend/CLAUDE.md`,
  "Season Prep": "hourly partial cycles skip … until a full reset"). Only the trailing
  season rebuilds by itself (`trailing_gate_action`, lines 171-173). The full cycle the row
  describes is F4.6, which ships in the failing ship. So the row is wrong whenever the
  previous release is today's code or the seeing ship's: after going back from a release
  that changed a model field, the current season stops updating with nothing running.

**Smallest fix.** Correct both rows. For the snapshot: "until F4.6 is the previous
release, the current season waits for `make reprocess-curr-year`", and add that command to
F12.2 for a release that changed a model field.

### 3. Going back one release: the procedure works, with three gaps

**Where.** Main F12.1, F12.2, change-over "A failed deploy"; details F12 "the rig's part"
and the answer to "Code 8".

**The walk-through.** First-parent history of `cph-staging`: #86 `89a744c`, #87 `741f806`
(documents only), #88 `f719ccb` (ship 1, Fri 12-11 17:03), #89 `70bca17` (ship 2, Fri 12-11
19:58), #90 `8f67bc0` (ship 3, Fri 12-11 23:10). Every commit is a two-parent merge, so
`git revert -m 1` applies. In the clone:

| Release | Reverted | `git diff <previous>` | Documents the reverts delete |
|---|---|---|---|
| ship 1, `f719ccb` | `f719ccb`, `741f806` | empty against `89a744c` | 125 files, 22,063 lines |
| ship 2, `70bca17` | `70bca17` | empty against `f719ccb` | 16 files |
| ship 3, `8f67bc0` | `8f67bc0` | empty against `70bca17` | 17 files, 2,923 lines |

So the procedure works against this repository, and `check-deploy-src` accepts the result
(branch `cph-staging`, nothing uncommitted under `backend/` or `frontend/`). The gaps:

- **(a) Where the previous release's commit is read is not stated, and two cases have no
  answer.** F12.2 never says "the release list's entry before the newest". On the first
  release after this work the list has one entry; the answer to "Code 8" ("the revert
  names the merges") assumes the operator knows which merges, and the ship records do not
  say which commit was in production before ship 1 (`89a744c` is an inference). And the
  entry is written "once at the end", after the three checks (details F12; "Code 10"),
  while `release.py` "exits non-zero when a check fails": it is not said whether a ship
  whose check fails writes its entry. If it does not, the newest entry is not what is in
  production (against F12.1) exactly when going back is most likely, and "the entry before
  the newest" is one release too far. A failed upload ("the old site with the new server")
  has the same shape.
- **(b) The whole-tree check forces reverting documents.** A release made of several
  merges includes documents-only merges (#87 before ship 1; #92 `84a6a06` after ship 3).
  For `git diff <commit>` to print nothing they must be reverted too, which removes them
  from the branch (22,063 lines for ship 1). Reverting only `f719ccb` leaves
  `git diff 89a744c -- backend frontend docs/superpowers/rig` empty (run in the clone).
- **(c) The fix that follows must revert the revert.** After `git revert -m 1 M`, merging
  the same branch again brings back none of M's commits. "Anything more involved is fixed
  and shipped as a new release" does not say so, and an agent that fixes on the old branch
  and merges ships only its new commits.

**Smallest fix.** Three sentences in F12.2. (a) "The previous release's commit is the
release list's newest entry whose commit is not the one being left; the seeing ship's pull
request names the commit in production before it." and say that a ship writes its entry
when the upload ends, before the checks. (b) "Revert the merges that touch `backend/`,
`frontend/` or `docs/superpowers/rig/`; the check is `git diff <commit>` over those three
paths." (c) "The fix starts by reverting the revert."

### 4. F12.4 and "Measured time" measure a ship that F4.4 changes

**Where.** Main F12.4, "Measured time", F4.4; details release entry (`ship_seconds`).

**Evidence.** The three measured times (3 min 21 s to 3 min 34 s) are of today's
`ship: build deploy ship-site` (`Makefile:195`), which runs no check. F4.4 puts the ship
check, check-prepared and the failure check inside `make ship`. The ship check took 5 min
33 s at ship 3 (Fri 12-11 23:19:34 to 23:25:07, `ship3-record.md` line 91) and about 6
minutes at ship 2: it opens 32 pages with a fixed 6 s wait each (`ship_check.py:223,254`)
and then sleeps 90 s (`ship_check.py:281`). F4.7 removes the 90 s; about 4 minutes remain.
`make ship` will therefore take about 8 minutes, F12.4's finding will print at every ship,
and "the ship alone meets the 5-minute target" will be false of the command the owner
runs. The 4 min 30 s for going back is the time to live, not to the end of the command.

**Smallest fix.** F12.4 and the entry's time measure from the start to live (the upload's
end), said in those words; "Measured time" adds one line giving the checks' time after
live. No mechanism is added.

### 5. F1.9 adds a fallback that the owner is not asked about, and the event it confines stays stale

**Where.** Main F1.9, choice A's first paragraph, the opening list.

**Evidence.** F1.9 is a catch around one event's render that carries on: by G4's own rule
a degradation "is the owner's decision, written in the design document". It is stated as
settled in choice A's preamble ("so one bad event never freezes a weekend") and is not in
"What you are asked to decide and approve"; it is choice A's option 3 applied to event
files, decided in the body.

It also has no way back. An event is rendered only when it changed since the snapshot or
is absent from the index (`backend/src/google/storage.py:432-441`,
`event_changed or logical not in prev_blobs`). After a confined failure the cycle succeeds
and writes its snapshot (F1.4), so the next cycle sees the event unchanged and does not
render it; the old file stays until TBA changes that event again, while the failure leaves
the failure record after `cycle-current`'s one hour. F1.3 gives team pages a later cycle;
event files have no such requirement.

**Smallest fix.** Add event files as a third row of choice A's table (option 3 as the
recommendation), so the owner decides it there; add to F1.9 "the event is rendered again
by the next cycle, and its failure stays until it is", with a rehearsal test.

### 6. F8.4 cannot be built where it is put, and is more than C15 needs

**Where.** Main F3.3; details F8.4, verification row F3.3, U6.

**Evidence.** `site_static.py stage` sees only the frontend's export directory and
`builds.json` (`site_static.py:122-141`). `team_to_events` is written by the backend
(`storage.py:452-456`); nothing in the export says whether the server about to roll writes
it. `builds.json` entries hold `build_id`, `staged_at`, `shipped_at` and `files`; a build
"older than `DEIkw-IAEQy8sVABxMlKz`" can be told only by a date written into the script.
The guard would stay in the rig for good for a removal that happens once, and builds older
than `DEIkw-IAEQy8sVABxMlKz` (shipped Fri 12-11 20:01) leave `builds.json` 7 days after
the next shipped build (`retained`, lines 56-71).

**Smallest fix.** Delete F8.4, its test and its place in U6. F3.3 becomes a read like
F8.1's: the coordinator reads `builds.json` before U8's removal merges and records it in
the build record.

### 7. F12.3's contained test does not check the rule, and adds a dependency on git state

**Where.** Main F12.3; details verification row F12.3, U7.

**Evidence.** The test compares the declared list with "the one at the commit the branch
started from". (i) The rule is about releases; the test is about one branch. Real releases
hold several merges: one pull request moves a file's `pages` to `older_builds` (as
`team_to_events` and `icons/{year}/{start}` are today,
`backend/tests/data/prepared_files.json:12-13,26-27`), the next deletes the entry, each
passes, and both ship in one release. (ii) On `cph-staging` itself the starting commit is
the head, so the test checks nothing where the test gate runs before a ship. (iii) It needs
the history and a current `origin/cph-staging` inside the test run; the suite reads no git
state today. What already holds the rule: an entry that stays in the declared list is
checked by the rehearsal for every kind of season, and removing an entry is a visible line
in a diff, which G5's lens covers.

**Smallest fix.** Delete the test. Keep the rule's sentence and say that a declared file
leaves the list no sooner than one release after its last reader moved to `older_builds`.

### 8. The retirement and F5.6 leave pieces without an owner or a requirement

**Where.** Details "The way back: what goes and what stays", F5.6, "Units of work"; main
change-over step 2.

**Evidence**, each found by searching the repository:

- **The root `CLAUDE.md`.** Lines 25-26 and 38 describe the way back and the ping. The
  table says "goes (U8)", but the root `CLAUDE.md` is U7's file and is not in U8's row,
  which names only `backend/CLAUDE.md` and `frontend/CLAUDE.md`.
- **`verify/trailing.py`.** It moves "to the index and the public API" but no test is
  named for it (F3.1's row names only `test_smoke.py`). It also holds a fallback of its
  own: "a bucket miss (non-200) falls back to the site API" (lines 13, 110); the
  requirement should say the miss fails.
- **`test_smoke.py`.** The command "rig" is `make test-deploy`, which discovers only
  `docs/superpowers/rig/deploy` (`Makefile:538`); `smoke.py` is in `rig/smoke/`. The test's
  folder, or the change to `TEST_DEPLOY` (U6's file), is not stated.
- **The mirror's change-over tools.** `make mirror-env`, `make mirror-copy`,
  `deploy.sh backend-r2` (`step_backend_r2`, which calls `r2_ready`) and
  `backend/scripts/copy_gcs_to_r2.py` with its test are not in F5.6's list, though
  `r2_ready` is; `DEPLOY.md` lines 351, 418-419 and `DATA-REFRESH.md` lines 349, 474-479
  describe them.
- **The `/info` flags.** "Differences" lists `SEED_INCOMPLETE`, `PUBLISH_SKIPPED`,
  `PARTIAL_SKIPPED`, `HOME_FILES_ERROR`, `LIVE_COPIES_ERROR` and `INVARIANTS` as how
  failures are held today, but no requirement says they leave `/info` and the code
  (`backend/main.py:119-132`, `backend/src/data/main.py:53-65`); only `R2_MIRROR` has an
  owner. `backend/CLAUDE.md` and `DATA-REFRESH.md` tell operators to read them.
- **Smoke and verify, which ship.** Change-over step 2 puts "F3's smoke and verify
  changes" in the seeing ship; F3.1 and U8's row put them in the failing ship, and U8 only
  starts after U2 and U6.
- **The cleanup policy.** Editing `artifact-cleanup-policy.json` changes nothing live until
  `make cleanup-policy` runs; that step is not among the operator steps.

**Smallest fix.** One line each in the table and U8's row; state that the old `/info`
flags go in the failing ship with the record that replaces them (U1 owns `main.py`).

### 9. How the failure check judges a source with no record yet is not stated

**Where.** Main "Writing and reading the record"; details "Writing the record", F11.4.

**Evidence.** "Nothing reads as healthy by being absent" and an absent `_started.json` is
`record-unreadable`. A daily job writes its first object up to a day after the seeing
ship. Nothing says whether `failures/job-icon-update.json` being absent in that day is
`record-unreadable` or is judged from `_started.json`'s time. Under the first reading the
seeing ship's own failure check is red by construction; under the second the implementer
must invent the rule. Nor is it said what writes `_started.json` ("the seeing ship"): if
the server writes it when absent, an absent one can never be seen. And F11.4's "three
checks read-only against production" before the seeing ship can only be two: the failure
check's route does not exist until that ship (`backend/src/data/router.py` has no such
route).

**Smallest fix.** One sentence: "a source with no object is late by its own rule counted
from `_started.json`'s time; `release.py` writes `_started.json` in the seeing ship if
absent and nothing else creates it". F11.4 says "the ship check and check-prepared".

### 10. The work's stated starting commit is behind `cph-staging`

**Where.** Main opening ("The work starts from `cph-staging` at `84a6a06`"); details
opening and the guards' counts.

**Evidence.** `origin/cph-staging` is at `db6ad55` (#93 `build/intent-prefetch`, merged
Sat 12-12 08:55). It is not in this worktree. It adds 1,597 lines under `frontend/`,
among them new read paths (`frontend/src/api/core/intent.ts`, `pageReads.ts`,
`intentReads.ts`) and changes to `store.ts`, the file F7.1 and F8.2 change. The guards'
counts (55 frontend catches, 5 defaults in `frontend/src/api/**`) and F7.1's description of
`store.ts` were not taken from it.

**Smallest fix.** Merge `cph-staging`, re-read F6, F7.1 and the frontend counts against
#93, and correct the commit.

### 11. Smaller statements and gaps

- **The sources table lacks the Cloud Scheduler job names.** "The only place sources … are
  defined", and `make schedule` creates jobs from it, but the job names
  (`statbotics-update`, `statbotics-gc`, …) are five Makefile variables (`Makefile:78-82`)
  and literals in `deploy.sh`. Add a column, or the names live in two places.
- **Main, Terms: "The release list is the durable list of releases (F12.2)".** It is
  defined in F12.1.
- **F5.1, `RELEASE_COMMIT` "required at start".** The reprocess job is made from the same
  image with its own settings (`Makefile:303-308`) and no roll sets `RELEASE_COMMIT` on it.
  Say "on the server", as for `BACKEND_URL`.
- **F12.1, the commit is read once.** The stamp on the server (the roll), the stamp in the
  export and the entry each need the commit; three reads of `git rev-parse` in three
  recipes can differ if the checkout moves during a ship. State that `make ship` reads it
  once.
- **F3.5, "check-prepared fails unless every season has its 11 files".** It matches what
  the code writes (`icons.py:52-59` writes all 11 parts, empty ones too;
  `check_prepared.py:33,147` already leaves out 2021). A new season's files are first
  written by the daily icon job (`avatars.py:308-335`), so the ship that rolls the season
  over fails check-prepared inside `make ship` until that job has run. Say which: the rule
  covers seasons up to the newest that has any icon file, or the rollover runs
  `make update-icons` and ships again.
- **Main, "The ship judges the release, not the day": "the state a revert rolls back from
  never turns the ship red".** True of the failure check only. check-prepared and the ship
  check have no `since`; files a bad release wrote stay until a cycle rewrites them, and
  the ship that goes back fails on them.
- **F2.1, "the decision … stays as it was".** An offseason event met for the first time
  during an outage has no earlier decision. Name the outcome (left out, with the note), or
  the implementer picks a default.
- **`backend/CLAUDE.md`, "TBA API": "Auth key is in `src/tba/constants.py` via env var
  `TBA_KEY`".** The code reads `TBA_AUTH_KEY` (`backend/src/tba/main.py:19`). F5.5 moves the
  key; add this sentence to F9.1's list.

## What the rollback design holds that the owner's aim does not need

The aim: ship again with different code, one release back, a release records its commit,
under 5 minutes. Against that:

- **The release list as its own objects** (`site-builds/releases/{time}-{commit}.json`,
  `release.py`'s write, its test). `builds.json` is already a durable list of shipped
  builds with their times, written once per ship after a successful upload
  (`site_static.py:144-161`). One field, `commit`, on that entry records each release's
  commit and gives the previous release's. Its limit: an entry leaves 7 days after the next
  shipped build, so the previous commit is there for 7 days, which covers going back one
  release. Either fold the commit into `builds.json`, or keep the list and say why two.
- **`ship_seconds` in the entry.** The ship prints its time (F12.4); nothing reads the
  stored figure.
- **"A page whose footer names an older commit … is a stale page."** No requirement, check
  or reader uses the definition.
- **F12.3's contained test** (finding 7) **and F8.4** (finding 6).
- **State-table rows for state this work does not change** (TBA cache archives,
  `builds.json`, Parquet). Harmless; they could go.

Needed and no more than needed: the commit stamp in the footer and `/info` with the ship
check's one line; F12.2 by revert and ship; the one rule; choice D.

## Dispositions by the eight checks

1. **Rollback.** Findings 1 to 4 and 7. Buildable: the stamp works with the Makefile's
   real commands (`services update --image` takes `--update-env-vars`,
   `Makefile:186`; the export inlines environment values through
   `frontend/next.config.js:10-14`). The footer, `/info` and the list can disagree after a
   failed upload, a failed check (finding 3a) and a missed calibration undo; the ship
   check's line catches the first and third. State table: rows for prepared files, the
   R2 index, Parquet (`union_by_name`, `backend/src/db_duckdb/main.py:105-110`), the
   live-copy record (`site_store.py:443-451`), `builds.json`, the browser store and the
   scheduler jobs agree with the code; two rows do not (finding 2); one row is missing
   (finding 1).
2. **Retiring the way back.** Finding 8. Verified: ten page routes and the root
   (`backend/src/site/{event,match,team,team_year,router}.py`), the two filtered routes
   stay in `match.py`, the gate's route is in `backend/src/data/router.py` and is not
   touched; the renderers are imported by `storage.py:31-37` and stay; `deploy.sh`'s
   `deploy_cf_target` posts the site's route to the proxy and looks up the old service
   (lines 391, 420-424), as the table says. The decommissioning order is safe.
3. **The icon files.** Finding 1; the rollover note in finding 11. Verified: writers and
   readers (`icons.py`, `avatars.py`), R2 written first (`icons.py:77-79`), byte-identical
   copies (275 of 275, Sat 12-12), nothing deletes `icons/` (the blob collection lists
   `v2/` and `v2/manifest/teams/` only, `storage.py:600`, `site_store.py:662`; no code
   deletes under `hist/` or `icons/`).
4. **Statements about the code.** Wrong: the two rows of finding 2; the Terms reference;
   the starting commit (finding 10). Checked and right, among others: `_best_effort` and
   the skip branches; the snapshot before the home files (`data/main.py:302-305`);
   `read_snapshot`'s one answer and its message; `deploy.sh` creating four of five jobs;
   the six files with environment reads; the 90 s wait; `check_prepared.py`'s default
   epoch; Upcoming reading the current season only. Not checked: the audit's line
   references for M14 to M17, M22 and M23, and every Google Cloud and Cloudflare state the
   spec reports.
5. **The 61 items and the requirements.** All 61 are mapped; the tally adds up. Findings
   5 and 9, and F2.1 in finding 11, name requirements an implementer could meet with a
   fallback. F3.4, F3.6, F8.1, F8.3 and F12.2 have operator steps for tests, which is
   stated. No named test waits on a production timer.
6. **The guards.** Buildable. `backend/main.py` has the 2 handlers counted. What still
   passes them is listed by the spec itself (plain branches, `.get(key, default)`, shell
   `|| true`); nothing to add but finding 10's recount.
7. **Units.** Findings 6 and 8. `backend/src/site/match.py` and
   `backend/src/data/router.py` are in two units' rows (U2, then U8), which the text
   covers by order. Nothing of a deleted mechanism is left in either file except the Terms
   reference.
8. **What is put to the owner.** Finding 5 (F1.9 is missing from the list). Choices A to
   E are each decidable from the page; choice D's cost changes with finding 4 (its times
   are to live).

## Dispositions by lens

1. **Identity and entities.** Checked: the details file has "New entities and
   identifiers". Finding: Cloud Scheduler job names are identifiers held outside the
   sources table (finding 11).
2. **Single source of knowledge.** Findings: the release list beside `builds.json`; job
   names in the Makefile, `deploy.sh` and (by intent) the sources table.
3. **State and caching.** The failure record's concurrency is stated (conditional writes,
   five tries). Findings 1, 2 and 9. One remembered manual step: `make cleanup-policy`
   (finding 8).
4. **Config, secrets, environment.** Checked: `RELEASE_COMMIT` and the settings helper are
   named with their typed read, and a missing setting refuses. Finding: `RELEASE_COMMIT` on
   the job (finding 11). No new secret.
5. **Layering.** Finding 6 (F8.4 puts knowledge of the backend's publish in
   `site_static.py`); finding 7 (git state in a unit test).
6. **Succession.** Finding 8; finding 1's `copy_gcs_to_r2.py`.
7. **Vocabulary.** Checked: the two files use one name per thing, with the one wrong
   reference in Terms.
8. **Security invariants.** Checked from the code side: no new outbound channel is built
   from a serialized object; the record's fields are named. The public evidence objects
   and the public failure check are the other reviewer's.
9. **Proportionality.** The section "What the rollback design holds that the owner's aim
   does not need". Each of its items is real work for an implementer and none stops a
   failure the aim names.
