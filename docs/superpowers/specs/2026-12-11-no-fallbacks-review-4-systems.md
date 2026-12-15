# No fallbacks: outside-systems and failure-modes review (round 4)

Review of [the design](2026-12-11-no-fallbacks-design.md) and [its details](2026-12-11-no-fallbacks-design-details.md)
at commit 1004e02. Every fact below was read on Sat 12-12 between 09:00 and 09:45 PT,
read-only: the code at the worktree's head, `gcloud` list, describe and log reads in project
`statbotics-staging`, Cloudflare GETs with the two existing tokens, GitHub GETs, and HEADs at
the data address. No setting was changed.

## Defects, most serious first

### 1. Going back over a snapshot change stalls the current season with no recovery, and the record cannot see it

**Where.** Details, "What the previous release meets", row "The snapshot"; main, F12.3.

**What the row says.** The previous release refuses a snapshot of another schema or model
fingerprint, notes it, and runs a full current-season cycle (4 to 6 min).

**What the code does.** That is F4.6's behaviour, which ships in the failing ship. Every
earlier release (today's code at `84a6a06`, and the seeing ship, which leaves F4.6 out) does
this instead:

- `_curr_year_gate` in `backend/src/data/router.py` calls `read_snapshot`, gets `None` for a
  refused snapshot, sets `partial_skipped` and answers `{"status": "skipped", "reason":
  "snapshot-unreadable"}`. It starts no cycle.
- `_update_curr_year` in `backend/src/data/main.py` returns early for a partial cycle with
  no snapshot.
- Nothing escalates to a full cycle. Only an operator's `make reprocess-curr-year` recovers,
  as `backend/CLAUDE.md` "Season Prep" says (`PARTIAL_SKIPPED` until a full reset).

**What it means.** The fingerprint (`_models_fingerprint` in `backend/src/google/snapshot.py`)
hashes the field names of seven entity classes, so any release that adds or removes a field on
`Event`, `TeamYear`, `Match` and the others changes it. Going back from such a release freezes
the current season's data until someone notices and runs the reprocess. During an event
weekend that is every event page.

Two-release shipping cannot prevent this: no writer/reader split exists for a pickled
snapshot behind a fingerprint check. And in the seeing ship's release the stall is
invisible. The tick finishes as "skipped", so no change is ever seen, and `cycle-current` is
never late.

**Smallest fix.** Correct the row to say what the code does. Then choose one of these:

- move F4.6's "refused: note and start a full cycle" for the current season into the seeing
  ship, so every release from then on recovers by itself;
- or add one line to F12.2: going back over a release that changed an entity's fields is
  followed by `make reprocess-curr-year`.

The first removes an operator step for every later release. It also closes the seeing ship's
blind spot.

### 2. The icon files' deletion from Google's storage breaks the spec's own one-release rule, and two paths can overwrite the "kept for good" R2 copies

**Where.** Main, F3.5, F3.6 and Change-over item 5 ("the deletion from Google's storage after
it"), against F3.4.

**Going back after the deletion.** F3.4 delays the decommissioning by one release "so going
back one release never restores code ... that point[s] at a deleted service". The icon
deletion is not delayed. Suppose step (3) runs after the failing ship and the failing ship is
then reverted. The previous release reads the icon files from Google's storage:

- `avatars.update_icons` reads `icons.read_icon_files(year - 1)`. That now returns `None`, so
  `earlier = {}`, and every team without a current avatar loses its earlier-season icon. In
  2027 before kickoff, that is most teams.
- `icons.write_icon_files` compares against Google's MD5. It finds no object, so it writes all
  11 files of each live season, R2 first (`site_store.mirror_put`).

The daily icon job at 07:30 UTC then overwrites the R2 copies of 2026 and 2027 with degraded
files. Because each season takes the previous season's icon, the loss carries forward.
`sheets_for_seasons_without` lists `icons/` in Google's storage, finds nothing and does
nothing. The bucket's 7-day soft delete
(`retentionDurationSeconds: 604800`, read Sat 12-12) restores Google's objects, not the R2
copies already overwritten.

**`make mirror-copy` between the switch and the deletion.** `make mirror-copy` runs
`backend/scripts/copy_gcs_to_r2.py`, whose `PREFIXES` include `icons/`. It skips a file only
when R2's ETag equals Google's MD5. After the switch the daily job writes R2 only, so R2 holds
newer files than Google. A run of `make mirror-copy` would put Google's stale copies back over
them. The spec does not mention the script. It is a one-time tool described as "safe to
rerun".

**Smallest fix.** No new mechanism is needed:

- move F3.6 step (3) to the decommissioning list, after the one-address ship, under F3.4's
  rule;
- have U2's switch remove `icons/` from `copy_gcs_to_r2.py`'s `PREFIXES` and from the
  `mirror-copy` help text;
- add both to U2's files and to the sweep of documents. `backend/CLAUDE.md` "Publishing to R2"
  and "Team icons", and the docstring of `backend/src/google/icons.py`, all say the files are
  written to Google's storage and mirrored.

**Is R2 alone "persistent" in the owner's sense?**

R2 keeps one copy with no object versioning. R2 does offer bucket locks, which "prevent the
deletion and overwriting of objects" by prefix
([docs](https://developers.cloudflare.com/r2/buckets/bucket-locks/)). The bucket has none
(`/r2/buckets/statbotics-site/lock` answers `rules: []`). A lock on `icons/` would also block
the daily job's legitimate rewrites of the live seasons' files, so it does not fit.

The smallest thing is already there: the files can be rebuilt.

- `state/avatars/{year}` in Google's storage holds every converted avatar per TBA answer. It
  exists for 2018 to 2027 except 2021 (listed Sat 12-12). Seasons before 2018 are copies of
  2018's.
- `make update-icons` rebuilds the live seasons.
- `make reprocess-year YEAR=y` rebuilds a past season. `write_past_icons` refetches its
  avatars from TBA. That TBA keeps every season's avatars is believed, not seen.

F3.5 should say this in two lines: R2 is the files' one home; `state/avatars/` and TBA are
their source; the rebuild is those two commands.

**F3.6 step (1) holds today.** All 275 files in Google's storage have an R2 copy at the data
address with an ETag equal to Google's MD5 (275 of 275, Sat 12-12 09:40 PT; R2's ETag is the
MD5 for a single-part upload). The step still names no command. Give it `copy_gcs_to_r2.py
--dry-run`, whose expected answer is 0 objects to copy, or the HEAD comparison.

**The lifecycle confirmation would fail as written.** The bucket has one lifecycle rule:
Cloudflare's "Default Multipart Abort Rule", which aborts incomplete multipart uploads after 7
days and deletes no object (`GET /r2/buckets/statbotics-site/lifecycle`, Sat 12-12). The
confirmation should read: no rule with a delete or transition action. The expected answer is
that one rule only.

### 3. The ship as F4.4 defines it takes about 8 minutes, so F12.4 flags every ship, and the release list can miss the live release

**Where.** Main, "Measured time", F12.1, F12.4, F4.4; details, F12 rig part.

**The ship times hold only without the checks.**

- `make ship` took 3:21, 3:24 and 3:34. Seen: ship1 17:03:09 to 17:06:30, ship2 19:58:32 to
  20:01:56, ship3 23:10:58 to 23:14:32.
- `make ship-check` ran separately afterwards and took about 6 minutes: ship2 20:01 to 20:07,
  ship3 23:19:34 to 23:25:07.
- Of that, a fixed 90 s is `time.sleep(90)` at `ship_check.py:281`, which F4.7 removes. The
  rest is about 32 pages at `--wait 6.0` each, plus loads. About 4 minutes remain.
- F4.4 moves the ship check, check-prepared (widened by F4.8) and the failure check (up to 3
  tries of 30 s) inside `make ship`. That makes about 7.5 to 8.5 minutes from start to exit.

**So these lines are wrong as written:**

- "The ship alone meets the 5-minute target" holds only for the ship before F4.4.
- F12.4 ("prints how long it took; over 5 minutes is printed as a finding") would print a
  finding on every ship, which teaches everyone to ignore it.
- The release entry's `ship_seconds` measures that same longer interval.

"Live in about 4 min 30 s" is supported, if live means the upload has finished. That point is
reached at about 3:21 to 3:34 into the ship, and the revert, pull request, merge and pull add
about a minute. GitHub adds no wait: `cph-staging` is unprotected, has no required checks
(`protection.required_status_checks.checks: []`) and no rulesets (`/rulesets` answers `[]`),
so a merge takes seconds. That belief can be marked seen.

**The release entry is written after the checks.** The details file says the release entry
follows the three checks. When a check fails, the release is live (main, "A failed deploy")
but has no entry. F12.1's "newest entry is what is in production" is then false, which is
exactly when going back needs it.

Going back from the seeing ship to today's code writes no entry either: today's Makefile has
no `release.py`. That leaves the seeing ship's commit as the newest entry while earlier code
runs.

**Smallest fix.**

- F12.4 times start to live (upload done) and prints the checks' time on its own line.
- The target and the finding apply to live.
- The entry is written right after the upload, with the checks' result added only in the
  printed output.
- F12.1 names the one exception: after going back over the seeing ship, the list is behind
  until the next ship.

### 4. The site is exported and its upload tool fetched after the server rolls; what an outage does is not stated

**Where.** Main, "A failed deploy", "Beliefs" ("GitHub, Docker Hub, PyPI and npm answer when a
ship needs them"), and the claim that going back keeps "the two halves" together.

**The ship's order.** `ship: build deploy ship-site` in the Makefile runs in this order:

1. The image build (Docker Hub for `python:3.11-slim`, PyPI for the 74 pinned requirements).
2. The roll.
3. Only then `export-site` (`yarn export`, from whatever `node_modules` the checkout holds)
   and `npx --yes wrangler@4`, which fetches wrangler from npm unless it is already cached.

**What each outage does.**

- Docker Hub or PyPI down: the build fails and nothing changes.
- npm down, or an export that fails: the server has already rolled, and the site stays at
  the earlier build until a ship succeeds.
- GitHub down: the pull request cannot merge. `make ship` itself needs no GitHub, because
  `check-deploy-src` checks only the local branch and clean tree.

A going-back ship is the one most exposed. Its server goes back while the bad site stays,
which is the mismatch "Measured time" gives as the reason not to use Cloud Run's or
Cloudflare's own rollback.

**Smallest fix.**

- Move `export-site` and a `$(WRANGLER) --version` before `deploy` in the `ship` recipe, so
  every download and build happens before anything changes in production.
- Add the one line the owner asked for: Docker Hub, PyPI or npm down stops the ship before
  the roll; GitHub down delays the merge, and going back may then revert on a local branch,
  ship, and push the merge afterwards. Whether that last part is allowed is the owner's call.
  Say so in Choice D rather than here.

### 5. Decommissioning step 2 would fail once `deploy.sh` checks its answers; the commands lack the project

**Where.** Main, "Decommissioning the way back", steps 2 to 6; details, the way back table,
row `deploy.sh`.

**Step 2 fails with checked answers.** `deploy_cf_target` creates, and never updates, the
`AAAA` records and the Worker routes (`POST .../dns_records`, `POST .../workers/routes`). All
of them already exist. Read Sat 12-12:

- records `api-statbotics`, `blobs-statbotics`, `statbotics` and `preview-statbotics`, all
  `100::` and proxied;
- routes `statbotics.popcornpenguins.com/* -> statbotics-site`,
  `api-statbotics.popcornpenguins.com/* -> statbotics-proxy`,
  `blobs-statbotics.popcornpenguins.com/* -> statbotics-blob-proxy`.

Today the answers go to `/dev/null`. F3.1 makes "every remaining Cloudflare call check its
answer", so the rerun of `dns-pp` in step 2 fails at the first duplicate record. Cloudflare
answers `success: false` for a record or route that already exists. Getting past that needs an
"already exists is fine" branch, which is itself the kind of catch this design forbids.

**Smallest fix.** Step 2 needs only one checked `PUT` of `statbotics-proxy`'s script without
the site's address. Its expected answer is `GET .../workers/scripts/statbotics-proxy/content/v2`
showing a map with only `api-statbotics.popcornpenguins.com`. Today that read shows two
entries, the second naming the old service's `run.app` host. Leave `dns-pp` as a setup step.

**Every `gcloud` command in steps 3 to 6 and in the calibration lacks `--project`.** In this
container `gcloud run services list` without it answers "The [project] resource is not
properly specified". Add `--project statbotics-staging`, as the Makefile's `$(GC)` does.

**Steps 3 and 4 as commands with expected answers.** The confirmations all hold today:

- Step 3: `gcloud logging read 'resource.type="cloud_run_revision" AND
  resource.labels.service_name="statbotics-web-pp" AND httpRequest.requestUrl:* AND
  timestamp>="<7 days ago>"' --project statbotics-staging --limit 50`. The expected answer is
  nothing, or only user agents containing `bot`. Today: no request since Fri 12-11 13:29 UTC
  (05:29 PT). The last were a Googlebot smartphone agent and bingbot, plus browsers arriving
  through the proxy before the cutover, which a host filter cannot tell apart because the
  proxy rewrites the host.
- Step 4: domain mappings `Listed 0 items`. No scheduler job names the service (five jobs,
  all on `statbotics-api`). `describe` shows no `env` and no secret. Its IAM is only
  `allUsers: roles/run.invoker`.
- The legacy account's `statbotics-proxy` maps only `api-statbotics.iterativerefinement.com`
  to the API, and `statbotics.iterativerefinement.com/team/254` answers 301 to the primary.
  Nothing there points at the old service.
- Images: five `statbotics-web-pp` images, as stated.

**A half-done or out-of-order run is harmless.** The site's route points at `statbotics-site`,
so the proxy's map entry for the site is unreachable whether or not step 2 has run. Deleting
the service first leaves a map entry naming a dead host that nothing routes to. Say this in
one line, so the operator knows the order matters only for steps 5 and 6.

### 6. The sources table has no Cloud Scheduler job names, so `make schedule` either duplicates the five jobs or keeps their names in a second place

**Where.** Details, "Sources and lateness", F4.10, F4.1's rig part.

The table is "the only place sources are defined", and `make schedule` "creates or updates
every scheduled job from it". The real jobs are `statbotics-update`, `statbotics-gc`,
`statbotics-tba-sweep`, `statbotics-refresh-teams` and `statbotics-update-icons`. The sources
are named `tick`, `job-blob-collection` and so on. The Makefile holds the job names today
(`UPDATE_SCHED`, …, `ICONS_SCHED`), and `pause-cron` and `resume-cron` name them one by one.

An implementer either creates five new jobs named after the sources, which leaves the old
five running so every route is called twice, or maps the names in the Makefile, which is
knowledge in two places.

**Smallest fix.** Add a `job` column to the table. `make schedule`, `pause-cron` and
`resume-cron` read it.

**Seen state of the jobs (Sat 12-12):**

- `statbotics-gc` deadline 180 s;
- `statbotics-refresh-teams` 900 s on the legacy alias;
- `statbotics-tba-sweep` on the legacy alias;
- `statbotics-update-icons` on the older `run.app` form;
- `statbotics-update` and `statbotics-gc` on the newer form;
- no retries configured.

This matches the details file, except that refresh-teams' deadline is 900 s. The spec says
only "drifted".

### 7. Two mechanisms are more than the outcome needs (lens 9)

**`paused-too-long` is redundant, and a stale pause note makes it fail for good.**

When the note ends while the jobs are still paused, the tick is late 15 minutes later by its
own rule, because the tick is one of the five paused jobs. The separate reason adds nothing.
It also fails on the note rather than on the jobs' state. So any path that resumes the jobs
without deleting the note keeps the failure check at 503 with no end:

- `gcloud scheduler jobs resume` by hand;
- an older checkout's `resume-cron`, which is today's code after going back;
- a `make reprocess-year` killed before its cleanup.

**Smallest fix.** Delete the `paused-too-long` reason. An expired note is ignored, and
lateness does the rest.

**The start-up calibration is optional and changes production for no safety gain.** The
spec itself says "nothing depends on the belief for safety", because F5.3 already refuses the
roll. That Cloud Run never serves a revision whose container exits before listening is
Cloud Run's documented start-up behaviour. The contained test of F5.2 already shows that the
start command exits before gunicorn.

The calibration pins traffic. If its second undo command is missed, every later ship creates
a revision that serves nothing until someone notices. The spec notes this, and the ship
check would show it.

**Smallest fix.** Delete the section and decision item 7. Keep the belief marked as resting
on Cloud Run's documentation.

### 8. The uptime check and the failure record are missing from the state table

**Where.** Details, "What the previous release meets"; main, Choice B option 2.

The uptime check is outside configuration that a ship does not touch, and it is created after
the seeing ship.

**Going back over the seeing ship.** The route `/v3/data/failures` is absent from the
previous release, so the check gets a 404 and mails once. It stays failing until the seeing
ship is shipped again.

**Shipping forward again after a longer going-back.** Each source's last successful finish
dates from before the going-back. The watcher passes no `since`. So every daily job reads as
late until its next scheduled run, up to a day of false alarms. Only the ship's own call
treats them as standing.

**Smallest fix.** Add one row to the state table saying both. Recommend either disabling the alert policy for that period or accepting the mails. No
mechanism is needed.

### 9. Where "the last cycle's home write failed" is kept is unstated, which invites a module flag

**Where.** Details, sources table, row `tick` ("renders the home files again ... when the last
cycle's home write failed"); main, F1.5.

The tick runs on either of two instances, and after restarts. If the fact lives in process
memory, the repair is skipped on the other instance. That is pattern P2, which this design
removes (`HOME_FILES_ERROR` today). The same holds for "a live copy that differs ... is a
failure after 15 minutes": when it first differed must be kept somewhere.

**Smallest fix.** One sentence each: the tick reads the cycle source's `write-failed` failure
whose subject is a home file's path from the failure record, and the first time a live copy
was seen to differ is that failure's first-recorded time.

### 10. "Known to fail soon" is right on the date and the settings but wrong on one fact

**What holds.**

- `.github/workflows/location-tables.yml` has cron `17 14 * * 1`, which is Mon 12-14 06:17 PT.
  The workflow has never run (`/actions/runs` lists only a July Dependabot graph run).
- The repository has no Actions secrets or variables (`total_count: 0`).
- `can_approve_pull_request_reviews: false`, so `peter-evans/create-pull-request` cannot open
  the pull request.
- Mail to the user who last changed the cron line, and the 60-day inactivity stop for public
  repositories, are both as GitHub documents
  ([disabling and enabling a workflow](https://docs.github.com/en/actions/managing-workflow-runs-and-deployments/managing-workflow-runs/disabling-and-enabling-a-workflow)).

**What is wrong.** The run does not call TBA without its key. An absent secret reaches the
step as an empty variable, and `tba_events` in `make_location_tables.py` raises
`SystemExit("TBA_AUTH_KEY is not set in the environment")` before any TBA request. The run
fails at "Remake the live seasons' tables".

**The third setting may already hold.** The repository is a fork of `avgupta456/statbotics`.
GitHub disables scheduled workflows by default "when a public repository is forked", but the
API reports this workflow `state: active` and Actions `enabled: true`. This file was added
after the fork.

**Smallest fix.**

- Replace "will call The Blue Alliance without its key" with "will stop at its first step,
  `TBA_AUTH_KEY` not set".
- Make the third setting a check with an expected answer: `gh api
  repos/chondl/statbotics/actions/workflows/location-tables.yml --jq .state` prints `active`.
  It does today.

### 11. Choice E: the paths can be learned without a setting change; one claim is unsupported

**Where.** Main, Choice E, "What is known" and "What is not known".

The spec names a 7-day read of Google's data-access logs, which needs a logging setting
switched on, as the only way to learn the paths. `wrangler tail statbotics-blob-proxy`
streams each request's URL. It needs no setting change and only the Workers rights the
mirror's token already has. A few sessions during a ship or an event would answer which paths
outside readers ask for.

"Those calls did not come from the site" is also unsupported. Ship1's record says only that
the ship check's page loads made no request to the mirror's server. Visitors holding the HTML
from before ship1 for up to 4 hours were not separated.

**Smallest fix.** Name `wrangler tail` under "What is not known". Drop or qualify the claim.

### 12. Two words each name two things (lens 7)

- "Archive": the archive is `gs://statbotics-staging-site/site-builds/`, while "the TBA cache
  archives" in the state table are something else.
- "Note": a note is a kind of entry in the failure record that never counts, while "the pause
  note" is an object with an end time.

**Smallest fix.** Rename one of each pair, for example "the build archive" and "the pause
window".

### 13. An unstated outside behaviour: the data address refuses Python's default user agent

**Where.** Details, "Outside systems", row Cloudflare R2.

Seen Sat 12-12: HEADs from Python's `urllib` with its default user agent got 403 at
`data-statbotics.popcornpenguins.com`. The same HEADs with a browser-like user agent got 200.
The existing scripts already send their own (`check-prepared`, `ship-check`).

The new `release.py`, and every check F4.8 adds, will meet this too, and no fake shows it.

**Smallest fix.** Add it to the row as seen, and have `release.py` send a user agent.

## Per-lens dispositions

1. **Identity and entities.** Pass with a note. The release entry's name grammar, the sources,
   kinds and subjects are listed in "New entities and identifiers". The commit, which is an
   ephemeral id, names a release, which is what it is. No new id becomes a join key. Defect
   6: the scheduler job name is an existing identifier that the sources table should carry.
2. **Single source of knowledge.** Findings: defect 6, where job names would live in the
   Makefile and the sources table. The location workflow takes a copy of the server's TBA key
   as a GitHub secret, so the key has two homes and rotation touches both. That is acceptable
   as the existing credential, but name it as a cost under F11.1. Otherwise checked: the
   sources table is the only home of thresholds.
3. **State layer and caching.** Findings: defects 1, 2 and 8, where the state table misdescribes
   or omits what the previous release meets. The failure record is observability, kept
   strongly consistent by generation preconditions. That is right, and the spec says why.
   Defect 9: repair state of unstated home. Checked and fine: Workers static assets serve a
   new upload at once (ship3 record: `/teams` named the new build right after the ship), so
   no edge purge step exists. The 4-hour browser copy is stated.
4. **Config, secrets and environment.** Pass with notes. `RELEASE_COMMIT` is set by the roll's
   `--update-env-vars`, which keeps the other settings (the `deploy-api` recipe is an
   image-only `services update`). F5.5's "confirm the server's key differs" has no command:
   comparing a hash of `gcloud secrets versions access latest --secret tba-auth-key` with a
   hash of the key in `backend/src/tba/constants.py` prints neither key. Production refusing
   to start fails closed. Good.
5. **Layering and placement.** Pass. The watcher sits outside the server and calls its
   public route. No prerequisite is demanded of a system the owner does not control. Defect 4
   is placement in time: downloads after the roll.
6. **Succession.** Findings: defect 2 (`copy_gcs_to_r2.py`'s `icons/`, and three icon
   descriptions missing from the sweep) and defect 5 (step 2 reruns a setup step). Checked:
   the way back's pieces in Google Cloud and both Cloudflare accounts match the table, read
   live. The `preview-statbotics` record and custom domain belong to `statbotics-site` and
   rightly stay.
7. **Vocabulary and naming.** Findings: defect 12. Otherwise one name per thing.
8. **Security invariants.** Security-neutral, with notes. Nothing secret or personal appears
   in the two spec files: no account, address, project number or host id. The failure check
   carries only source, kind, subject and times. The `/v3/data` pipeline routes are public
   and unauthenticated today (no dependency or header check in `backend/src/data/router.py`;
   the scheduler jobs send no token; IAM `allUsers`). The spec says so. Anyone can start a
   job, but that only records a real run, so it cannot fake a healthy record. Choice C's
   statement of what GitHub would hold is right: the default compute account holds
   `roles/editor` on the project (read Sat 12-12).
9. **Proportionality.** Findings: defect 7, delete `paused-too-long` and the calibration. Defect
   3: the release list is worth keeping, because going back needs the previous commit, but it
   should be written at the upload. Choice B option 3 should not be built unless chosen.
   Defect 1's first option removes a standing operator step rather than adding one. Every
   other mechanism traces to an outcome the owner asked for.

## Outside systems: what is seen and what is believed

| System | Seen in this review (Sat 12-12) | Believed, and what follows if wrong |
|---|---|---|
| Cloud Run | old service: no env, no secret, IAM `allUsers` only, no request since Fri 12-11 05:29 PT; API: TCP start-up probe, period 240 s, failure threshold 1, max 2 instances, request timeout 3600 s, traffic `latestRevision: true` | a container that exits before listening is never ready (Cloud Run's documented start-up behaviour). If wrong, F5.3 still stops the roll |
| Cloud Scheduler | five jobs as listed in defect 6, no retries | — |
| Google's storage | 7-day soft delete, no lifecycle, no versioning, uniform access; 275 icon files, 37.8 MB; `state/avatars/` for 2018 to 2027 except 2021 | — |
| Cloudflare R2 | one lifecycle rule (multipart abort only), no bucket lock, custom domain `data-statbotics` active; icon ETags equal Google's MD5 for 275 of 275; Python's default user agent refused with 403 | — |
| Cloudflare Workers and DNS | routes and records as in defect 5; primary proxy map still names the old service; legacy proxy clean | a duplicate create answers `success: false`. If it answered success, defect 5's first part falls away, but the one-PUT step stays simpler |
| GitHub | fork, default branch `cph-staging`, unprotected, no rulesets, no required checks, no secrets, PR creation by Actions off, workflow `active` | the scheduled run fires in a fork once `active` |
| Docker Hub, PyPI, npm | the image builds from `python:3.11-slim` (floating) with 74 pinned requirements; wrangler is `npx --yes wrangler@4` (floating) | their outages behave as defect 4 says |
| Cloud Monitoring | — | uptime alerting stays uncharged after Sep 1 2027 (spec, believed). If wrong, the cost is small |
