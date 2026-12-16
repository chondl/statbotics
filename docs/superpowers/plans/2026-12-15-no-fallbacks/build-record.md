# No fallbacks: build record

Each step done by hand for [the build plan](../2026-12-15-no-fallbacks-plan.md), its
command, the time (Pacific) and the line that shows its result. Each ship's output is its
ship log in the primary checkout's `docs/superpowers/rig/deploy/ship-logs/`.

## Before the seeing ship

### Step 7: the secrets are present

- Command: `[ -n "$NAME" ] && echo set` for `SENTRY_AUTH_TOKEN`,
  `POPCORNPENGUINS_CLOUDFLARE_API_TOKEN`, `POPCORNPENGUINS_CLOUDFLARE_ACCOUNT_ID`,
  `TBA_AUTH_KEY`; `gcloud config get-value account`.
- Time: Tue 12-15 01:18 PT.
- Result: each of the four printed `set`; `gcloud` is signed in.

### Step 8: Sentry set up

- Command: `make sentry-setup`, three runs.
- Tue 12-15 01:19 PT, the first run (with `default_rules: false` added to the project
  creation beforehand, so Sentry adds no alert of its own): both projects created,
  `scrubIPAddresses` set, spike protection and the three page filters found on, both DSNs
  written, cron monitor `location-tables` created, `uptime monitor: not created (the failure
  check answered 404)`, `alerts: created`, `sentry-setup: ok`. Nothing refused.
- The read-back (read-only calls, saved as `testdata/sentry/after-setup-*.json`) showed that
  Sentry gives every new project an `error` and an `issue_stream` detector of its own; the
  alert was linked only to the organisation's issue stream. `sentry_setup.py` now links it
  to each project's issue stream too; `FakeSentry` moved to SEEN what the read-back showed.
- Tue 12-15 01:22 PT, the second run: `alerts: changed (detectors)`, `sentry-setup: ok`.
- The third run: every item `found`, the uptime monitor `not created (the failure check
  answered 404)`, last line `sentry-setup: ok`.
- `make sentry-usage`: `all projects: 0 of 5,000`; `make sentry-recent`: `nothing in the last
  60 minutes`.
- Made in Sentry: projects `statbotics-server` (id 4512604901081088) and `statbotics-pages`
  (id 4512604901277696) with their Default keys and the detectors Sentry adds; cron monitor
  `location-tables` and its detector 11279500; workflow 6514966 "statbotics: mail on a new
  issue or a monitor".
- D: 162 tests OK.

### Step 9: the private bucket

- Tue 12-15 01:23 PT, `make private-bucket`: `private-bucket: statbotics-private created`.
- Tue 12-15 01:23 PT, `make private-bucket-check` (the server's R2 key from Secret Manager,
  through the server's own client): `private-bucket-check: put, read and delete of
  failures/_probe.json in statbotics-private with the server key: ok`. The two targets are
  distinct credentials: `private-bucket` and the probe use the Cloudflare token the rig holds;
  `private-bucket-check` uses the S3 key the server holds.
- Tue 12-15 01:24 PT, `python3 docs/superpowers/rig/deploy/r2_api.py --probe
  statbotics-private`: `PUT … -> 200`, `GET … -> 200`, `GET …objects?prefix=calibration%2F ->
  200`, `DELETE … -> 200`.
- The write answers and the bucket's public settings saved under `testdata/r2/`
  (`object-put.json`, `object-delete.json`, `object-list-private*.json`, `private-bucket.json`,
  `private-domains-managed.json`: `"enabled": false`, `private-domains-custom.json`:
  `"domains": []`). The bucket is private: no r2.dev address, no custom domain.
- Fake corrected: `CloudflareModel` answers a PUT with the size as a string and the etag, a
  DELETE with `{key}`; the writes moved from BELIEVED to SEEN. D: 164 tests OK.

### Step 10: the archive copied (F12.5)

- Tue 12-15 01:25 PT, `make archive-copy`: `site_static: copied 194 file(s); builds.json
  written (4 build(s))`.
- Tue 12-15 01:26 PT, `make archive-compare`: `archive-compare: both archives hold the same 4
  build(s)`, exit 0.

### Step 11: the location tables remade (F11.1)

- Tue 12-15 01:26 PT, `python3 backend/scripts/make_location_tables.py --live` with
  `TBA_AUTH_KEY` set: `2026: 341 California teams, 340 of 362 events placed`; `2027: 350
  California teams, 216 of 228 events placed`.
- The 2027 table gained two teams placed by the city TBA gives: 12476 (Clovis) `norcal`, 7335
  (Sunnyvale) `norcal`. The 2026 table is unchanged; the evidence files were refreshed and
  gained `tba-teams.json` for each season.
- B: `1 failed, 756 passed`; the one failure is `test_counts_equal_their_pins` (counts
  `kept` 12, `baseline` 55 against the pins 6 and 68), which waits for the coordinator to set
  the pins.

### Step 12: the scheduled jobs (F4.10, F11.3)

- Before: the five jobs existed, `ENABLED`, but `statbotics-gc` had a 180 s deadline,
  `statbotics-refresh-teams` 900 s, and three jobs called other addresses
  (`api-statbotics.iterativerefinement.com` for the sweep and the team refresh, a second
  `run.app` form for the icons).
- The routes the five jobs call exist in production with the same paths: in
  `origin/cph-staging` (`backend/src/data/router.py`) and on the live server, where a POST to
  each of `/v3/site/update_curr_year`, `/v3/data/gc_blobs`, `/v3/data/revalidate_tba`,
  `/v3/data/refresh_teams`, `/v3/data/update_icons` answers 405 (the route exists, GET only)
  and an absent route answers 404. So `make schedule` points no job at a route that only the
  seeing ship brings.
- Tue 12-15 01:28 PT, `make schedule`: `scheduler: <job> updated (…)` for all five, `OK:
  scheduler`.
- Tue 12-15 01:29 PT, `make resume-cron`: the five jobs resumed, then `failure_check.py
  --unpause` failed: `R2Error: delete failures/pause.json: Cloudflare answered [{'code': 10007,
  'message': 'The specified key does not exist.'}]`. Cloudflare answers a DELETE of an absent
  key with 200, `success: false`, code 10007 (saved as `testdata/r2/object-delete-absent.json`);
  the fake had answered success. `R2Api.delete` now leaves an absent key absent and raises on
  any other refusal; `CloudflareModel` answers as Cloudflare does; D: 165 tests OK.
- Tue 12-15 01:30 PT, `make resume-cron` again: `Job has been resumed.` ×5, `pause window
  deleted`, exit 0.
- Read-back, `gcloud scheduler jobs list --location us-central1 --project statbotics-staging
  --format='table(name,state,schedule,attemptDeadline,httpTarget.uri)'`: all five `ENABLED`,
  `1800s`, `https://statbotics-api-risyqbtj6q-uc.a.run.app/<route>`, no retries.

### Step 13: read-only checks against production (F11.4)

- Tue 12-15 01:29 PT, `make check-prepared`: `8527 listed team(s), 8527 with team/{n}`, `0
  unsettled event(s) in 2027, 2026`, `check-prepared: ok (10070 files)`.
- Tue 12-15 01:32 PT, `make ship-check` (without `--commit`, which needs the new release):
  32 pages `ok`, `workers: rule checked on statbotics.popcornpenguins.com and
  data-statbotics.popcornpenguins.com`, `commit: not asked`, `SHIP CHECK PASSED`. It took
  about 5 minutes.
- Tue 12-15 01:31 PT, `make health-check-live`, first run: `OSError: Project was not passed and
  could not be determined from the environment` (the Google client finds no project in the
  application default credentials). The recipe now passes
  `GOOGLE_CLOUD_PROJECT=$(PROJECT_ID)`.
- Tue 12-15 01:31 PT, `make health-check-live` again: `health: 4 failing`, exit 1:
  - `ca_team_without_half year=2027 count=2 examples=12476,7335`: the production snapshot
    was made with the old table; step 11's table places both, and it reaches production with
    the seeing ship and the next cycle.
  - `live_event_past_end_not_completed year=2026 count=10`: offseason events still Ongoing
    long after their end: 2026catstd, 2026gasuw, 2026kylou, 2026pacra, 2026paphi1, 2026rsr,
    2026txdri1, 2026txman1, 2026wieau, 2026wvrox. Seven have qualification matches only and
    no playoff match in TBA; 2026kylou (1 playoff match), 2026rsr (2 playoff matches) and
    2026wvrox (5 matches) have matches TBA never filled in.
  - `playoff_team_without_alliance year=2026 count=7`: 9999 at 2026aroz, 10695 at 2026isios,
    9990, 9991, 9992 at 2026nydix, 10339 and 4186 at 2026sunshow: teams that played a
    playoff match but are on no alliance in TBA's list (`backup` is empty in every list).
  - `epa_pre_elim_mismatch year=2026 count=7`: 2405, 4003, 6005, 6090, 6548, 7166, 8608 at
    2026miwyo, whose playoff matches carry earlier times in TBA than its last qualification
    matches (finals about 1790294901, qualification 16 to 18 about 1790444400 to
    1790446200), so the check takes a qualification match played after the "first" playoff.
- None of the four is an event time zone or a district: the event correction table (time
  zones only) and the district list need no entry, and nothing was changed for them.

### Step 14: the icon files (F3.6 step 1)

- Tue 12-15 01:36 PT, `make icons-compare`: `275 of 275 match`.

## After the seeing ship

The seeing ship: PR 99 merged, `make ship` started 2026-12-15T10:20:56Z (Tue 12-15 02:20 PT;
this is `T`), release `ae5987b6cd3a`, ship log `20261215T102056Z-ae5987b6cd3a.log`: `ship:
live in 450 s`, `ship: finding: over 5 minutes to live`, `commit: ae5987b6cd3a on the server
and the pages`, `check-prepared: ok (10070 files)`, `failure-check: ok` (no `standing:` line),
last line `ship: ok`. Steps 16 to 25 are run from the primary checkout (`make -C
docs/superpowers/rig/deploy <target>`), except where a step says the build tree's script ran.

### DEPLOY.md §2, the items after the ship

- Tue 12-15 02:34 PT, `make site-route-show`: `statbotics.popcornpenguins.com/* ->
  statbotics-site`.
- Tue 12-15 02:34 PT, `curl https://api-statbotics.popcornpenguins.com/v3/data/failures`: 200,
  `{"ok":true,…,"release":"ae5987b6…","paused_until":null,"failing":[],"standing":[]}`.
  `/info`: 200, `RELEASE_COMMIT` `ae5987b6…`, `FAILURES` holds only `tick` (`last_finished`
  2026-12-15T10:30:12Z, no failure, no note), `TRAILING_STATUS` `ok` (finished
  2026-12-14T20:48:33Z, before the ship).
- Tue 12-15 02:35 PT, `make smoke`: `OK: 9/9 checks passed`.
- Tue 12-15 02:35 PT, `make verify-web`: the primary site, the primary API and the legacy API
  200; the legacy site 301 to the primary. `make verify-event EVENT=2026cancmp`: the event
  (`Completed`, 60 teams) and 136 matches.
- Schedulers: `gcloud scheduler jobs list …`: all five `ENABLED`, 1800 s; nothing paused.
- Tue 12-15 02:35 PT, a real browser (`playwright-cli`) on the live site: the home page, `/team/254`
  and `/event/2026cancmp` draw; each footer ends `Release ae5987b6cd3a`, the page's
  `statbotics-release` meta is the full commit. Requests go only to the site,
  `data-statbotics.popcornpenguins.com`, Cloudflare's own beacon (`static.cloudflareinsights.com`,
  `/cdn-cgi/rum`) and, on the team page, `www.thebluealliance.com` (the robot photo); none to
  `api-statbotics`. The page collector's chunks (those holding `ingest.sentry.io`) start after
  the last prepared file has arrived: home 463 ms after the icon sheets at 368–403 ms, team 292
  ms after 259 ms, event 456 ms after 434 ms. The event page's one console error is the
  expected 404 of `live/event/2026cancmp.bin` (a settled event has no live copy, as
  `check-prepared` says).

### Step 16: `make sentry-setup` again, the uptime monitor

- Tue 12-15 02:36 PT, `make sentry-setup`: every item `found`, `uptime monitor: refused (405:
  Method "POST" not allowed.)`, `sentry-setup: refused: uptime monitor`. Sentry creates a
  detector only under its project: `POST organizations/{org}/projects/{project}/detectors/`
  (Sentry's documented "Create a Monitor for a Project"); the organisation's `detectors/` takes
  no POST. The creation had been BELIEVED.
- Corrected in the build tree, commit `290f33a`: `sentry_setup.py` posts to the project's
  `detectors/`; `FakeSentry` answers the organisation's POST with 405 as Sentry does and
  creates under the project; the answer saved as `testdata/sentry/after-setup-uptime-detector.json`;
  D: 170 tests OK.
- Tue 12-15 02:37 PT, the build tree's `sentry_setup.py setup --failure-check-url
  https://statbotics-api-risyqbtj6q-uc.a.run.app/v3/data/failures`: `uptime monitor: created`,
  `alerts: changed (detectors)`, `sentry-setup: ok`.
- Read back (`GET organizations/{org}/detectors/`): detector 11280040 "statbotics failure
  check", `uptime_domain_failure`, project `statbotics-server`, URL as above, `GET`, every 300
  s, timeout 30000 ms, `downtimeThreshold` 2, `recoveryThreshold` 1, enabled, linked to
  workflow 6514966.
- First result (`GET organizations/{org}/uptime-stats/?uptimeDetectorId=11280040`): the
  10:35 UTC bucket `success: 1, failure: 0, missed_window: 0`.

### Step 17: `make proxy-logs-export`

- Tue 12-15 02:38 PT: `destination statbotics-sentry-logs: refused (403: Authentication
  error)`, `proxy-logs: failed: …`, exit 1.
- Which permission: a read-only `GET accounts/{account}/workers/observability/destinations`
  answers 403 code 10000; `GET …/workers/scripts/statbotics-proxy/script-settings` answers 200
  (`observability: null`). The token lacks **Workers Observability** (account, Edit); it holds
  Workers Scripts (the ship's `wrangler deploy` works). For the owner: add Account > Workers
  Observability > Edit to `POPCORNPENGUINS_CLOUDFLARE_API_TOKEN`, then `make
  proxy-logs-export`.

### Step 18: test errors

- Tue 12-15 02:38 PT, `make sentry-test`: the one-off job `statbotics-sentry-test` ran and was
  deleted; the rig's send printed nothing (accepted).
- Tue 12-15 02:40 PT, a page: `playwright-cli open https://statbotics.popcornpenguins.com/`,
  `eval "setTimeout(() => { throw new Error('page test error') })"`: one `POST
  …ingest.us.sentry.io/api/4512604901277696/envelope/ => 200`.
- The proxy Worker (decision 10): not done. Its log export is off (step 17), so there is no
  exported invocation to read back; no exception can be caused without changing the Worker.
- `make sentry-recent MIN=30`, each once: `statbotics-server ae5987b6cd3a server test error
  (1)`, `statbotics-server ae5987b6cd3a rig test error (1)`, `statbotics-pages ae5987b6cd3a
  Error: page test error (1)`, all seen Tue 12-15 02:40 PT.

### Step 19: the location workflow

- Tue 12-15 02:40 PT, `gh workflow run location-tables.yml --repo chondl/statbotics --ref
  cph-staging`: run 49521098006 succeeded; no table changed (no pull request).
- Cron monitor `location-tables`: one check-in, `ok`, 2026-12-15T10:41:00Z, duration 49 s; the
  monitor `active`, environment `production` `ok`, next check-in 2026-12-21T14:17:00Z.
- Tue 12-15 02:42 PT, the failing workflow: branch `test/workflow-failure-report` made from
  `ae5987b` through GitHub's interface, its copy of the workflow with the first step after
  checkout replaced by `exit 1` (commit `e65ce51`); run 49521400657 failed at that step, `Report
  a failed run to Sentry` ran. `make sentry-recent`: `statbotics-server e65ce51e07a7 workflow
  failed: Location tables (1)`. The branch deleted (only that branch).

## Gate to the failing ship

`T` = 2026-12-15T10:20:56Z. Each check is `failure_check.py --url
https://api-statbotics.popcornpenguins.com --ran-since 2026-12-15T10:20:56Z --sources <source>`.

### Step 21: the four daily jobs

- Tue 12-15 02:43 PT, `make run-job SOURCE=job-blob-collection`. Cloud Scheduler's attempt
  ended Tue 12-15 03:13 PT `URL_REJECTED-REJECTED_DEADLINE_EXCEEDED` (1800 s; job status
  `code=2`); the request `GET /v3/data/gc_blobs` was logged 504 after 3600.0 s (Cloud Run's
  timeout). The run went on in the instance and finished Tue 12-15 03:48 PT: `GC v2/: scanned
  89875, kept 13173, deleted 76702, freed 2014650514 bytes; R2 team parts scanned 464, deleted
  451`. Check: `job-blob-collection: last finished 2026-12-15T11:48:30Z`, `ran-since: ok`. The
  backlog is from the runs cut at the old 180 s deadline (step 12 found 180 s; the 04:30 UTC
  run had `code=4`). No failure and no note recorded, nothing in Sentry; the scheduler's
  failed attempt is visible only in Cloud Scheduler. Not retried.
- Tue 12-15 03:44 PT, `job-tba-sweep`: `last finished 2026-12-15T11:45:20Z`, `ran-since: ok`
  (season 2007).
- Tue 12-15 03:45 PT, `job-team-refresh`: `last finished 2026-12-15T11:46:21Z`, `ran-since: ok`.
- Tue 12-15 03:46 PT, `job-icon-update` (it started while the blob collection was still in its
  instance: the blob collection does not hold the pipeline lock): `ICONS 2026 … written=0
  failed=0`, `ICONS 2027 … written=0 failed=0`; `last finished 2026-12-15T11:48:44Z`,
  `ran-since: ok`.

### Step 22: the current season

- Tue 12-15 03:49 PT, `--sources cycle-current`: `cycle-current: never finished`, exit 1.
- Tue 12-15 03:49 PT, `make reprocess-curr-year`: `HTTP 524` at the edge (goes on in the
  server); then `cycle-current: last finished 2026-12-15T11:53:41Z`, `ran-since: ok`.

### Step 23: every source

- Tue 12-15 03:54 PT, `--sources tick,cycle-current,job-blob-collection,job-tba-sweep,
  job-team-refresh,job-icon-update`: `ran-since: ok`, exit 0.

### Step 24: the archives

- Tue 12-15 03:51 PT, `make archive-compare`: `archive-compare: both archives hold the same 5
  build(s)`, exit 0.

### Step 25: the reading for the hold rule

- Tue 12-15 03:54 PT, `make failure-check`: `failure-check: ok` (no failing or standing line).
- `/info` `FAILURES`: `tick`, `cycle-current`, `job-blob-collection`, `job-tba-sweep`,
  `job-team-refresh`, `job-icon-update`, each with `failures: []` and `notes: []`. No
  `cycle-trailing` and no `job-reprocess` entry: no trailing cycle and no reprocess job has run
  since `T` (`TRAILING_STATUS` finished 2026-12-14T20:48:33Z), so the expected
  `health-check-failed` for 2026 has not yet appeared.
- `make sentry-recent MIN=100`: the four test issues of steps 18 and 19 only (`server test
  error`, `rig test error`, `workflow failed: Location tables` in `statbotics-server`; `Error:
  page test error` in `statbotics-pages`), each count 1.
- No standing `read-failed`, `write-failed`, `live-copy-behind` or `snapshot-unreadable` on
  any source; no Sentry error from `statbotics-server` about a store call, a table read or the
  EPA seed.
- `make sentry-usage`: `statbotics-server: 3 of 5,000`, `statbotics-pages: 1 of 5,000`, `all
  projects: 4 of 5,000`.
- Uptime monitor 11280040 since its creation: 15 successes, 0 failures.

## After the failing ship

The failing ship: PR 100 merged, `make ship` started 2026-12-15T11:56:09Z (Tue 12-15 03:56 PT;
this is `T2`), release `cd1e48e790af`, ship log `20261215T115609Z-cd1e48e790af.log`: `ship:
live in 231 s`, `commit: cd1e48e790af on the server and the pages`, `check-prepared: ok (10072
files)`, `failure-check: ok`, `ship: ok`. Commands below run as `make -C
docs/superpowers/rig/deploy <target>` from the deploy checkout.

### DEPLOY.md §2, the items after the ship

- Tue 12-15 04:05 PT, `make site-route-show`: `statbotics.popcornpenguins.com/* ->
  statbotics-site`.
- Tue 12-15 04:05 PT, `make smoke`: `OK: 10/10 checks passed` (index cycle
  2026-12-15T12:00:30Z, a cycle after `T2`).
- Tue 12-15 04:05 PT, `make verify-web`: site, API and legacy API 200; legacy site `301 ->
  https://statbotics.popcornpenguins.com/teams?x=1`.
- Tue 12-15 04:05 PT, `make verify-trailing` (2026, 2026mmr; its tool changed in this ship):
  file and API agree (Completed, 32 teams, 40 matches), `OK`.
- Tue 12-15 04:06 PT, the code-live check (curl of the live API): the eleven removed paths of
  `test_site_routes.py` (`/v3/site/` and the ten page routes) and `/v3/site/ping/event/…`
  (2027casf, 2026cancmp) answer 404; `/v3/site/upcoming_matches?country=USA&elim=qual&limit=5`
  and `/v3/site/noteworthy_matches/2027?district=fim` answer 200; `/v3/team/254`,
  `/v3/event/2026cancmp`, `/v3/team_year/254/2026`, `/v3/matches?event=2026cancmp&limit=5`
  answer 200; `api-statbotics.iterativerefinement.com/v3/team/254` 200; `/info`
  `RELEASE_COMMIT` `cd1e48e790af740a163de1a529a835a5980c79b1`; `/v3/data/failures` 200
  `{"ok":true,…,"failing":[],"standing":[]}`.

### Step 28

- Tue 12-15 04:06 PT, `make cleanup-policy`: `Updated repository [statbotics]. Dry run is
  disabled.`, exit 0.
- Tue 12-15 04:06 PT, `make run-job SOURCE=job-icon-update` (12:06:13Z); `failure_check.py
  --ran-since 2026-12-15T11:56:09Z --sources job-icon-update` repeated every 30 s: at 04:08 PT
  `job-icon-update: last finished 2026-12-15T12:08:28Z`, `ran-since: ok`, exit 0, first try of
  the job. Log: `ICONS 2026 … written=0 sheets=0 failed=0`, `ICONS 2027 … written=1 sheets=1
  failed=0`, `ICON SHEETS built for [], deleted 1 unnamed`. No failure recorded, no Sentry
  error.
- The ship log holds `check-prepared: ok (10072 files)`.

### The browser check (playwright-cli)

- Tue 12-15 04:07 PT: `/`, `/teams`, `/events`, `/team/254`, `/team/254/2026`,
  `/event/2026cancmp`, `/match/2026cancmp_qm10`, `/event/2019casj`, `/compare` with 254 and
  1678 chosen in the picker, the search box (`Cheesy` finds `254 | The Cheesy Poofs`; `Silicon
  Valley` lists 24 events, Enter opens `/event/2026casnv`) and the API page `/docs/api`. Each
  draws its data, none shows "Could not load this page's data" or "Could not update this
  page's data", each footer ends `Release cd1e48e790af`, no request goes to
  `api-statbotics.popcornpenguins.com`.
- Console errors: only `Failed to load resource: 404` for the live copy of a settled
  trailing-season event (`live/event/2026cancmp.bin`, `live/event/2026casnv.bin`), the probe's
  designed miss before the index read (check-prepared asserts the same 404). `/api` is not a
  page of the site (404); the API page is `/docs/api`.
- Tue 12-15 04:08 PT, the status line on purpose: `hist/3/event/2018casj.bin` answered 404 by
  browser routing for one load of `/event/2018casj`; the page shows "Could not load this
  page's data"; the report was sent (Sentry answered 200). `make sentry-recent MIN=15` at
  04:09 PT: `Tue 12-15 04:08 PT statbotics-pages cd1e48e790af send (1)`; its event: message
  `status line: event/2018casj`, tags `path: event/2018casj`, `status: 404`, release
  `cd1e48e…`. The issue's title is `send` (the synthetic frame's function), not the message.

### The watch

- Ticks after `T2` finished 12:00, 12:05 and 12:10 UTC (`tick` last finished advanced
  12:05:04Z to 12:10:08Z at 04:10 PT). At 04:10 PT `make failure-check`: `failure-check: ok`;
  `/info` `FAILURES`: every source `failures: []`, `notes: []`; `make sentry-recent MIN=16`:
  only the report above.
- Tue 12-15 04:10 PT, `make reprocess-curr-year`: `{"status":"success"}`, `HTTP 200`;
  `cycle-current: last finished 2026-12-15T12:12:37Z`, `ran-since: ok`; the index's cycle moved
  from 2026-12-15T12:00:30Z to 2026-12-15T12:12:35Z.
- Tue 12-15 04:13 PT, `make check-prepared`, twice: `MISS
  https://data-statbotics.popcornpenguins.com/icon_sheets/2027/7000.860ca6b648c9.webp: answers
  404, want 200`, `check-prepared: 1 misses`, exit 2. Cause, read-only: the 04:08 icon job
  wrote a new sheet `icon_sheets/2027/7000.dcf7e881a6d8.webp` (200) and the new index at the
  fixed address `icon_sheets/2027/7000.bin`, then `gc_sheets` deleted the old sheet (created
  Sat 12-12, past the 48 h grace measured from its creation). Cloudflare's edge still serves
  the old index (`max-age=86400`, `age: 50749`, `cf-cache-status: HIT`, naming
  `7000.860ca6b648c9`); a past-the-cache read of the index names `7000.dcf7e881a6d8`. A plain
  GET of the old sheet still answers 200 from the edge's cache (`HIT`, `age: 259229`); HEAD and
  a past-the-cache GET answer 404. `gc_sheets` is unchanged by this ship (since `6f6e14a`,
  Sat 12-12); the icon job reading and writing R2 is not the cause.
- Tue 12-15 04:14 PT: `make failure-check`: `failure-check: ok`; `/info` `FAILURES`: every
  source no failure (`cycle-current` 12:12:37Z); no trailing cycle since `T2`
  (`TRAILING_STATUS` finished 2026-12-14T20:48:33Z).
- `make sentry-usage`: `statbotics-server: 3 of 5,000`, `statbotics-pages: 2 of 5,000`, `all
  projects: 5 of 5,000`. Uptime monitor 11280040 since `T2`: 3 successes, 0 failures. Cron
  monitor `location-tables`: active, `ok`, last check-in 2026-12-15T11:30:48Z.

### Gate to the one-address ship

- `grep -l '^check-prepared: ok'` of both ship logs names both
  (`20261215T102056Z-ae5987b6cd3a.log`, `20261215T115609Z-cd1e48e790af.log`); `tail -1` of each
  reads `ship: ok`. The gate as worded is met; the check-prepared miss above stands open.

### The deleted icon sheet put back (Tue 12-15)

- Tue 12-15 04:16 PT, read-only: R2 lists under `icon_sheets/2027/7000` only the index
  (12:08:25Z) and `7000.dcf7e881a6d8.webp` (12:08:24Z); Google's bucket the same two, with
  no older generation. `gsutil stat` of the index: creation time Tue 12:08:25Z (the overwrite
  is a new generation). Every other object under `icon_sheets/` was written Sat 12-12
  01:29–03:40Z; each of the 275 indexes, as Cloudflare serves it and past the cache, names a
  sheet R2 holds, except Cloudflare's copy of `2027/7000` (`HIT`, `age: 51002`, naming
  `7000.860ca6b648c9`). No other sheet was ever deleted.
- 04:18 PT: a plain GET of `icon_sheets/2027/7000.860ca6b648c9.webp` answered 200 from
  Cloudflare's cache (`HIT`, `age: 259538`, `etag: "5d4c36e5966d37730df2d80be8334aa9"`,
  314,140 bytes). The bytes: SHA-256 `860ca6b648c94402…` (first 12 hex = the name's), MD5 =
  the ETag, a lossless WebP (`VP8L`) that decodes to 1280 x 240 RGBA, the size the cached
  index's 180 slots in 32 columns of 40 px give. Kept in the session scratchpad
  (`build/sheetfix/7000.860ca6b648c9.webp`).
- 04:19:11 PT (12:19:11Z): the one write. The object put back in the R2 bucket
  `statbotics-site` at `icon_sheets/2027/7000.860ca6b648c9.webp` through Cloudflare's object
  interface (the token `r2_api.py` uses), `Content-Type: image/webp`, `Cache-Control: public,
  max-age=31536000, immutable` (as `site_store.put_image`); R2's listing shows that metadata,
  size 314140, the same ETag. Not written to Google's bucket, so `gc_sheets` (which lists
  Google's) never sees it: it stays in R2 until removed by hand, safe to remove once every
  copy of the old index has expired (Cloudflare's at Tue 12-15 14:07 PT, a browser's a
  day later, Wed 12-16 14:07 PT).
- 04:19 PT: a past-the-cache GET answers 200 (`MISS`), SHA-256 `860ca6b648c9…`; HEAD 200.
  04:19:47 PT `make check-prepared`: exit 0, `check-prepared: ok (10072 files)`. Nothing
  purged, nothing deleted.
- The cause, fixed on `fix/icon-sheet-grace`: `gc_sheets` counted the 48 h grace from the
  image's creation, so an image three days old was deleted on the run that replaced its
  index. It now waits until the index that replaced it (its creation time in Google's
  storage) and the image are both `SHEET_GRACE` old, twice the index's `max-age`.

## Feedback release 1 (Tue 12-15)

PR 103 merged; `make ship` ended `ship: ok`, release `d456985222f8`, started
2026-12-15T18:25:52Z (Tue 12-15 10:25 PT), live in 1,240 s (a finding: over five minutes),
ship log `20261215T182552Z-d456985222f8.log`, `check-prepared: ok (10348 files)`,
`failure-check: ok`. The steps after it, from the deploy checkout
(`make -C docs/superpowers/rig/deploy <target>`):

### 1. Before the republishes (read-only)

- Tue 12-15 11:03 PT, the production API (`/v3/year/{y}`, `/v3/team_year/{n}/{y}`,
  `/v3/event/{k}`, `/v3/events?year=2026`): 2026 win-prob accuracy 0.7914 over 24,319
  matches, total-points p90 126.21; 2025 0.7778 over 23,768, p90 58.31; 2026 ranks over
  3,729 teams, 2025 over 3,707. `2026kylou` and `2026rsr` Ongoing (Elims Ongoing),
  `2026wvrox` Ongoing (Qual 120), `2026miwyo` and `2026aroz` Completed. Ten 2026 events
  Ongoing with an end date in the past: catstd, gasuw, kylou, pacra, paphi1, rsr, txdri1,
  txman1, wieau, wvrox (all offseason). Full figures in the table under step 4.
- Tue 12-15 11:05 PT, `make health-check-live` (with a fresh `UV_CACHE_DIR`; the shared uv
  cache failed to install `cachecontrol`): `HEALTH FAIL invariant
  live_event_past_end_not_completed year=2026 count=10`, `HEALTH NOTE invariant
  playoff_team_without_alliance year=2026 events=2026aroz,2026isios,2026nydix,2026sunshow`,
  `HEALTH FAIL invariant epa_pre_elim_mismatch year=2026 count=7 examples=2405_2026miwyo,…`,
  `health: 2 failing` (the third known failure is now a note under the release's checks).

### 2. DEPLOY.md §2 post-ship items

- 11:06 PT `make site-route-show`: `statbotics.popcornpenguins.com/* -> statbotics-site`.
- 11:06 PT `make smoke`: `OK: 10/10 checks passed`.
- 11:07 PT `make verify-web`: primary site, primary API and legacy API 200; legacy site 301
  to the primary.
- 11:07 PT `/info`: `RELEASE_COMMIT` `d456985222f8ecb97ffcfb37d58722defa8edc90`; `last_run`
  for `tick` `{'at': '2026-12-15T19:05:06Z', 'duration_s': 0.3, 'outcome': 'ok'}`, `null` for
  the other sources (none ran since the ship); `FAILURES` holds six sources (no
  `cycle-trailing`, no `job-reprocess` record yet), no failure, no note.
- 11:07 PT `/v3/data/failures`: HTTP 200 `{"ok":true,…,"failing":[],"standing":[]}`;
  `make failure-check`: `failure-check: ok`.

### 3. The republishes

- Tue 12-15 11:07 PT, `make reprocess-year YEAR=2026` (the trailing season: a full trailing
  cycle in the job): pause window written until 20:07:23Z, the five jobs paused; execution
  `statbotics-reprocess-2026-9r6gn` `has successfully completed`; the five resumed, `pause
  window deleted`, exit 0 at 11:17 PT. `failure_check.py --ran-since 2026-12-15T19:07:21Z
  --sources job-reprocess`: `job-reprocess: last finished 2026-12-15T19:16:32Z`, `ran-since:
  ok` (`cycle-trailing` itself has no record: the trailing cycle ran joined to the job's run).
  `/info`: `TRAILING_STATUS` `full: True`, 19:08:21Z to 19:13:57Z, `state: ok`;
  `job-reprocess` `last_run` `{'at': '2026-12-15T19:16:32Z', 'duration_s': 492.9, 'outcome':
  'ok'}`, notes `health-check-noted 2026aroz`, `health-check-noted 2026nydix`, no failure.
- 11:18 PT `make check-prepared`: `0 unsettled event(s) in 2027, 2026`, `check-prepared: ok
  (10348 files)`, exit 0. `make failure-check`: `failure-check: ok`.
- Tue 12-15 11:18 PT, `make reprocess-year YEAR=2025`: pause window until 20:18:39Z, the five
  jobs paused; execution `statbotics-reprocess-2025-xx75q` `has successfully completed`; the
  five resumed, `pause window deleted`, exit 0 at 11:30 PT. `HIST_EPOCHS` 2025 moved 5 to 6.
  `--ran-since 2026-12-15T19:18:36Z --sources job-reprocess`: `last finished
  2026-12-15T19:30:11Z`, `ran-since: ok`. **The run's outcome is `failed`**:
  - the job's log: `HEALTH FAIL invariant epa_pre_elim_mismatch year=2025 count=25
    examples=10011_2025alhu,1038_2025alhu,144_2025alhu,2220_2025alhu,2338_2025alhu`
    (19:24:41Z; 2025alhu is the Rocket City Regional, an in-season event), then the chained
    2027 re-render (`2027 Write Storage 0:02:30`, `2027 Write Snapshot`) and
    `REPROCESS_2025_COMPLETE (parquet + site blobs + chained curr-year re-render)`;
  - Sentry: issue `Health check failed: season 2025 (job-reprocess)` (11:24 PT, count 1);
    finish line `job-reprocess failed after 506 s: health checks failed for 2025 (notes:
    memory-high)`, `failure_kinds health-check-failed:1`, `rss_peak_mb 6250` of
    `mem_limit_mb 8192` (`mem_share 0.763`), and the log line `Memory high: the process used
    75% of its memory limit or more (job-reprocess)`;
  - the failure record: `/info` `job-reprocess` `last_run` `{'at': '2026-12-15T19:30:11Z',
    'duration_s': 506.1, 'outcome': 'failed'}`, `failures: []` (the source's failures are
    never counted, `visible: {"counted": false}`, so `/info` does not show them), notes
    `health-check-noted` 2026aroz and 2026nydix, `memory-high` (subject none);
    `last_ok_by_season` holds 2026 only.
  - Not retried: a rerun rebuilds the same data and meets the same check. The republishes
    stop here; `make reprocess-curr-year` was not run. The 2025 job's chained current-season
    re-render did run in full.
- 11:31 PT `/v3/data/failures`: HTTP 503, `tick` `late` (at 19:20:06Z): the second pause began
  at 11:18, before a tick ran after the first resume, so the tick's last finish stayed at
  19:05:06Z; Sentry issue `Job late: tick has not finished for 15 min`. 11:32 PT `make
  check-prepared`: `check-prepared: ok (10351 files)`. 11:35 PT, after the 11:35 tick, `make
  failure-check`: `failure-check: ok`.

### 4. The fixes in production

- **Settled events.** 11:36 PT, the API: `2026kylou`, `2026rsr`, `2026wvrox`, `2026miwyo`,
  `2026aroz` all `Completed`; no 2026 event is Ongoing with an end date in the past (ten
  before). 11:38 PT `make health-check-live`: `HEALTH NOTE invariant
  playoff_team_without_alliance year=2026 events=2026aroz,2026nydix`, `health: ok` (no
  `epa_pre_elim_mismatch` for 2026miwyo). `/info` shows no `health-check-failed`; the one
  recorded is 2025's in `job-reprocess` (step 3), which `/info` does not show.
- **Season statistics.** 11:36 PT, the same reads as step 1:

  | Figure | 2026 before | 2026 after | 2025 before | 2025 after |
  |---|---|---|---|---|
  | Win-prob accuracy, matches | 0.7914, 24,319 | 0.7980, 18,164 | 0.7778, 23,768 | 0.7839, 17,846 |
  | Score RMSE, predictions | 77.08, 48,638 | 67.27, 36,328 | 28.39, 47,536 | 24.39, 35,692 |
  | Total points p25 / p75 / p90 / p99 | 22.43 / 71.16 / 126.21 / 230.66 | 22.41 / 71.30 / 126.33 / 230.66 | 16.33 / 40.05 / 58.31 / 84.65 | 16.28 / 40.06 / 58.43 / 84.74 |
  | Teams ranked | 3,729 | 3,714 | 3,707 | 3,687 |
  | 254 rank, `norm` | 2, 1950 | 2, 1949 | 17, 1840 | 17, 1840 |
  | 1678 rank, `norm` | 13, 1872 | 13, 1872 | 5, 1921 | 5, 1921 |
  | 1323 rank, `norm` | 3, 1921 | 3, 1921 | 3, 1960 | 3, 1960 |
  | 2056 rank, `norm` | 6, 1908 | 6, 1908 | 1, 2010 | 1, 2011 |
  | 4414 rank, `norm` | 1, 1997 | 1, 1996 | 15, 1849 | 15, 1849 |

  No team's EPA (`total_points`, `unitless`) changed; no rank of the five changed;
  `score_mean`/`score_sd` unchanged. Teams ranked is 3,714 for 2026, not "at most 3,666"
  as the open items expected. `/v3/year/2027` answers 200; `/teams` (2027) draws.
- **Windows.** 11:39 PT, read through `manifest.bin` and the team part files as pages do:
  `team_years/2026`, its top-100 file, `noteworthy_matches/2026`, `noteworthy_matches/2027`,
  `team_years/2027` (and the 2027 top-100 live copy) carry `unsettled` (two windows each);
  `team/254/2026`, `team/1678/2026`, `team/4414/2026` carry seven windows each. The stricter
  `check_prepared.py` of `release/feedback-2` (`nf-release2`, `--data-url
  https://data-statbotics.popcornpenguins.com --curr 2027`), read-only: exit 0,
  `check-prepared: ok (10351 files)`, no miss. Release 2's gate is met.
- **Run lines.** 11:39 PT `make sentry-test`: both test errors sent; `sentry-logs-arrived: 2
  of 2 log lines marked st-20261215193954 arrived`; the job deleted. 11:35 PT `make runs`
  answered from the real Sentry (`tick 5 5 0 0 11 s`, `job-reprocess 2 1 1 0 506 s`, others
  0, `skipped as busy: none`). Finish lines since the ship: ticks (`tick finished in 11 s: 2
  probes, nothing changed`, `tick finished in 0 s: idle, nothing probed`) and the two
  republishes (quoted in step 3, and `job-reprocess finished in 493 s: season 2026: 8,609
  files written (notes: health-check-noted)`); no `cycle-current` or `cycle-trailing` line
  (none ran apart; the jobs' cycles are joined). No finish line has `unread`
  (`mem_limit_mb` 8192 read on the service and in the jobs). Leading indicator: `memory-high`
  on the 2025 job, `rss_peak_mb 6250`, `mem_share 0.763` (the 2026 job 5,584 MB, 0.682).
  Finish lines report `matches 0` on both reprocess runs (224 events), which looks uncounted.
- **Sentry issues** since the ship (`make sentry-recent MIN=85`, 11:51 PT), all
  `statbotics-server`, release `d456985222f8`: `Health check failed: season 2025
  (job-reprocess)` (1), `Job late: tick has not finished for 15 min` (1), the two test
  reports (1 each). Titles read as the report rule intends. None from the pages project.
- **Browser** (`playwright-cli`, 11:44 to 11:48 PT): home, `/teams`, `/teams?year=2026`,
  `/events`, `/team/254`, `/team/254/2026`, `/event/2026kylou` (no "Ongoing", no status line),
  `/event/2026miwyo`, `/match/2026cancmp_qm10`, `/matches?year=2026`: each drew, no "Could not
  load this page's data", footer `Release d456985222f8`, no request to the mirror's server.
  Console: one 404 each on `/event/2026kylou`, `/event/2026miwyo`, `/match/2026cancmp_qm10`
  for `live/event/<key>.bin`, the designed probe of a live year's event with no hint (it goes
  on through the index). The match page also loads the YouTube embed (youtube.com,
  doubleclick, googleapis).

### 5. Sentry use and the monitors

- 11:51 PT `make sentry-usage`: `statbotics-server: 8 of 5,000`, `statbotics-pages: 4 of
  5,000`, `all projects: 12 of 5,000`.
- Uptime monitor 11280040 since the ship (`uptime-stats`): one failed call at 11:32 PT (the
  tick-late 503), no incident (two in a row needed). Cron monitor `location-tables`: active,
  `ok`, last check-in 2026-12-15T11:30:48Z. 11:51 PT `make failure-check`: `failure-check: ok`.

## Feedback release 2, assembled (Tue 12-15)

Branch `release/feedback-2`, from its gate at `e0fac98`, merged in order: `origin/cph-staging`
(`d456985`, clean), `fix/match-order-boundary` (`b9df94f8`, clean), `release/feedback-3`
(`d63cbff5`; conflicts in `failures/__init__.py`, where the run's `finally` now stops the
progress thread and then closes the run in `open_runs`, and in `settings.py` and
`test_settings.py`, where `RUN_PROGRESS_S` and the five API latency settings both stay),
`docs/no-fallbacks-open-items` (the API latency design page kept as built, its report link
made relative).

- **Seams.** The SDK's flush holds its worker's lock for all of its wait, so the four
  flushing threads (a run's, its progress thread, the API lines' sender and watchdog) queued
  behind each other against a hung Sentry: `flush_run_lines` now runs one flush at a time and
  counts the wait toward the caller's `RUN_FLUSH_S` (test: a hung flush and a second caller
  that returns while the first is still inside). `sentry.DROPS` is counted under a lock. The
  reprocess job's `matches 0` (and its events, 224) were the chained 2027 re-render's gauges:
  a gauge of one season is now ignored in a run of another (`gauge(..., season=)`).
  `api-slow` and `make api-latency` joined the root paragraph and its test. DEPLOY.md's roll
  step named only three settings; it names the eight of `--list roll`. `K_REVISION` documented.
- **The server starts.** `tests/test_startup.py` runs the Dockerfile's `CMD` with the real
  gunicorn and `src.serving.Worker` in production mode (stand-in settings, a fake Sentry on
  127.0.0.1, names outside the machine refused): the app boots in 1 to 3 s, serves `/` and a
  404, the slow-request lines arrive `timed_from read`, summary lines at shutdown, SIGTERM
  exits 0 with "Application shutdown complete"; a client gone mid-request changes nothing;
  a request in flight at SIGTERM gets its answer; a worker class that is absent, or whose
  module raises on import, exits non-zero at once naming it. The worker timeout is not in
  the suite (gunicorn's clock includes the app's import, so a short timeout kills a worker
  still importing on a loaded machine); compared by hand at `-t 6`, Tue 12-15 12:43 PT, load
  6.1: with `src.serving.Worker` and with the stock `UvicornWorker` alike, a request holding
  the event loop ends `RemoteDisconnected` at the timeout, one `WORKER TIMEOUT` and SIGABRT,
  a new worker boots and answers 200, SIGTERM exits 0. The same disconnect and SIGTERM tests
  pass with the stock worker. SIGABRT's default action wrote a 300 MB `core` into `backend/`
  in the first runs; the test now starts servers with no core file allowed.
- **Latency research.** The first requests of new instances were listed one per request
  (time, path); they are now an aggregate. `pull.py` no longer pulls the visitor's address.
- **Suite times.** Backend alone, Tue 12-15 12:37 PT, load 2.6: 1,014 tests in 19.4 s; the
  slowest ten are the real-server tests (2.7, 1.9, 1.4 s) and existing ones under 1 s; no
  test of the API latency lines is among them. Gate, 12:46 to 12:56 PT, load 7.2 to 9.2:
  backend 128 s (1,013 tests), frontend 30 s, deploy 24 s, pages 308 s (63 tests), 490 s in
  all. Pins: backend kept 24, baseline 16, unfixed 0; frontend kept 35, baseline 5,
  unfixed 3.

## Feedback release 2 (Tue 12-15)

PR 104 merged; release `cbbd5dff48c3` (cph-staging `cbbd5dff`), `make ship` started
2026-12-16T01:50:13Z (Tue 12-15 17:50 PT), live in 227 s, revision
`statbotics-api-00067-k46`; the ship check passed and `failure-check: ok`, but the ship
ended `ship: failed (check-prepared)`: the prepared-files check got "no answer from the data
address (The read operation timed out)" (ship log `20261216T015013Z-cbbd5dff48c3.log`).
The steps after it, from the deploy checkout (`make -C docs/superpowers/rig/deploy
<target>`); no ship, merge, reprocess or code change.

### 1. DEPLOY.md §2 post-ship items

- Tue 12-15 18:04 PT `make site-route-show`: `statbotics.popcornpenguins.com/* ->
  statbotics-site`.
- 18:04 PT `make smoke`: `OK: 10/10 checks passed` (index cycle
  `2026-12-15T21:11:05Z`).
- 18:04 PT `make verify-web`: primary site, primary API and legacy API 200; legacy site 301
  to the primary.
- 18:04 PT `make info`: `RELEASE_COMMIT` `cbbd5dff48c3f41eefa06789050029db872f47b8`;
  `tick` `last_run` `{'at': '2026-12-16T02:00:02Z', 'duration_s': 0.4, 'outcome': 'ok'}`
  (a tick after the ship); the other sources' `last_run` from before the ship (no cycle or
  job ran since). Notes standing: `snapshot-refused` 2026 and 2027 (tick, from 12:55 PT),
  `health-check-noted` 2026aroz and 2026nydix (cycle-trailing, job-reprocess),
  `memory-high` (job-reprocess, 11:30 PT), and `api-slow` (source `api`, first
  2026-12-16T01:55:01Z = 17:55 PT: the new instance's 19 s start, below). No failure.
- 18:05 PT `make failure-check`: `failure-check: ok`; `/v3/data/failures` HTTP 200.
- 18:05 PT the service (`gcloud run services describe statbotics-api`): `API_SLOW_S` 1.0,
  `API_SUMMARY_S` 300, `API_STALL_S` 5, `API_LINES_PER_DAY` 5000, `API_STALLS_PER_DAY` 100,
  as `ship.env` gives them; `RUN_PROGRESS_LINES_PER_DAY` is not set on the service and not
  in `ship.env`, so the code's default 1,500 applies (as designed: it is not a roll
  setting). Secrets present by name only.
- 18:05 PT the revision's start lines: `Using worker: src.serving.Worker`, `Booting worker
  with pid: 3` (01:53:24Z).

### 2. Latency lines

- 18:05 to 18:27 PT, 36 ordinary API requests sent by hand (`/v3/team/254`,
  `/v3/events?year=2026`, `/v3/team_years?year=2026&limit=50`, `/v3/team_year/254/2026`,
  `/v3/event/2026kylou`, `/v3/matches?event=2026kylou`): 18 at 15 s, eight minutes of
  silence, 6 at 1 s, seven minutes of silence, 12 at 10 s; all 200 in 0.3 to 0.6 s.
- 18:32 PT `make api-latency HOURS=1 DAYS=` (the empty `DAYS=` is needed: the Makefile's
  `DAYS ?= 30`, meant for `make bill`, is passed to `api-latency` too, so `make
  api-latency HOURS=1` reports the last 720 h): public API 2,061 requests, median 0.12 s,
  90% 0.28 s, 99% 14.8 s, max 20.1 s, 5xx 3.8%, 139 read after a stall; summary lines per
  family arrive every five minutes from instance `00589257eb88` (no line with instance
  `unread`). One line: `API latency: team_year, 58 requests in 5 min, median 0.15 s, 90%
  0.26 s, max 0.44 s (no run open; the loop stalled 4.2 s, 3 requests read after a stall:
  their times are upper bounds)`. A slow line: `Slow API answer: GET /v3/team_years took up
  to 2.9 s, 1.1 s of it unread behind a stall (1 in flight)`.
- Stalls: Tue 12-15 17:53 PT 19 s, no run, 17 in flight (the new instance's first requests;
  its stack attribute arrives as `[Filtered]`); 18:10 PT 11 s, no run, stack
  `src/db_duckdb/main.py:180 _query` / `:448 get_matches` (a burst of
  `/v3/matches?year=2026&limit=1000&offset=…`). Both are real: Cloud Run's request log
  shows 15.2 s and 5.8 s answers at 01:53:47Z and 01:53:57Z, and 11.9 s answers at
  02:11:11Z. The 17:55 PT `api-slow` note (90% 14 to 16 s in the 17:50 interval) is the
  first of these.
- False waits after idle: none seen. Every `timed_from: stall` line (65 in 45 minutes)
  lines up with a stall the watchdog saw and with Cloud Run's own latencies. The idle case
  itself was not exercised: other clients kept the API busy throughout (Cloud Run's request
  log since 01:53:33Z, 2,112 requests, longest gap between two requests 20.5 s), so the
  instance never sat idle long enough to freeze, and the silences in the hand-sent traffic
  did not make it idle.
- 5xx: about 4% of public requests answer 500 in a few ms (`/v3/year/2021`,
  `/v3/team_year/{n}/{2019..2021}`, `/v3/match/2017crc_…`, `/v3/match/2018iri_…`); the
  previous revisions `…-00064`, `…-00065`, `…-00066` answered the same routes 500 through
  the day (749 match, 87 team_year, 52 year on `…-00066` alone), so not caused by this
  release.

### 3. Run lines and progress lines

- 18:05 PT `make runs HOURS=1`: `tick 11 runs, 11 ok, slowest 9 s, last finish Tue 12-15
  18:00 PT`; no other source ran, nothing skipped as busy. Finish lines since the ship:
  `tick finished in 9 s: 2 probes, nothing changed` (17:55 PT), then `tick finished in 0 s:
  idle, nothing probed` every five minutes. No run over a minute since the ship, so no
  progress line (none was started for the check).

### 4. Pages in a real browser (playwright-cli)

- 18:06 to 18:15 PT, unthrottled, one browser: home, `/teams`, `/teams?year=2026`,
  `/events`, `/team/254`, `/team/254/2026`, `/event/2026kylou`, `/match/2026laman_sf9m1`,
  `/event/2019casj`: each drew, footer `Release cbbd5dff48c3` on all, no status line (the
  home page shows its stored-copy line `Updated …`), no request to the mirror's server on
  any of them. Only data-address 404s in the console: `live/event/2026kylou.bin` and
  `live/event/2026laman.bin` (no live file for those events; no status line).
- 18:16 PT the collector with the CPU throttled, each load in a fresh browser context,
  times in ms from navigation (first table row or status line / collector start / Sentry
  chunk `694.…js` requested), start reason from `data-collector-start`:
  4x: `/teams` 1199 / 1258 / 1260 `drawn`; `/event/2026kylou` 751 / 785 / 788 `drawn`;
  home 548 / 588 / 591 `drawn`. 6x: `/teams` 1053 / 1120 / 1126 `drawn`;
  `/event/2026kylou` 1056 / 1115 / 1120 `drawn`; home 679 / 738 / 743 `drawn`.
  The library was requested after the content each time; the home page starts on `drawn`.
- 18:17 to 18:18 PT the trailing season, `/teams?year=2026` loaded twice in a fresh
  context, three times over: the second load sends no request for
  `team_years/2026.limit=100.metric=epa` (its hint `statbotics.current.v1:…` holds the
  largest number: settled) and draws from the stored copy (`drawn`, the table shown); it
  still reads `manifest.bin` and the full season file `team_years/2026.<hash>` (66 ms).
  In one of the three pairs the second load drew nothing: no request at all, no table,
  the collector started on `bound`; not seen again in the next two pairs.
- 18:19 PT stale-index recovery: `manifest.bin` (no query) answered in the browser only
  with the old index of the page-load investigation (cycle `2026-12-11T13:25:25Z`),
  compressed; `/match/2026laman_sf9m1` read `v2/event/2026laman.c8367b82fdd3.bin` (404),
  then `manifest.bin?fresh=…`, then `v2/event/2026laman.f64833db9e14.bin`, and drew
  (`drawn`, no status line). The report, held in the browser and never sent: level
  `warning`, `Page read through a stale index: event/2026laman recovered`, second line
  `First step: find what served an index older than its files (index_age, index_from);
  the visitor saw the data.`, tags `kind` `stale-index-recovered`, `subject`
  `event/2026laman`, `page` `/match/2026laman_sf9m1`, `index_from` `network`,
  `index_cycle` `2026-12-11T13:25:25.748406+00:00`, `index_age` `4 d 12 h`, `address`
  `v2/event/2026laman.c8367b82fdd3.bin`, `fresh_address`
  `v2/event/2026laman.f64833db9e14.bin`, `fresh_cycle` `2026-12-15T21:11:05.718834+00:00`,
  fingerprint `["stale-index-recovered"]`, release `cbbd5dff…`.

### 5. Match order

- 18:06 PT `make health-check-live` (with a fresh `UV_CACHE_DIR`: the shared uv cache
  failed to install `anyio`), seasons 2027 and 2026: `HEALTH NOTE invariant
  playoff_team_without_alliance year=2026 events=2026aroz,2026nydix`, `MATCH ORDER 2026nydix
  times_not_kept=2`, `HEALTH NOTE invariant match_order year=2026 events=2026nydix`,
  `health: ok`. No failure recorded since the ship.

### 6. Sentry

- 18:32 PT `make sentry-recent MIN=45`: one issue since the ship, `Deploy failed at
  check-prepared (release cbbd5dff48c3)`, statbotics-server, count 1 (17:58 PT). Nothing
  else, from pages or server.
- 18:32 PT `make sentry-usage`: statbotics-server 13, statbotics-pages 8, 21 of 5,000 in
  the month from Mon 12-14.
- 18:32 PT uptime monitor `statbotics failure check`: active, every check since the ship
  `success` 200 (17:54 to 18:29 PT, 1.3 to 2.2 s). Cron monitor `location-tables`: active,
  `ok`, last check-in 2026-12-15T11:30:48Z (Tue 12-15 03:30 PT), next Mon 12-21 06:17 PT.
- The run lines' log stream also carries one line per proxied API request, `GET
  https://api-statbotics.popcornpenguins.com/v3/…` (no `source`, no `part`; most likely the proxy Worker's log export, not confirmed),
  enough to push every other line out of `make sentry-recent-logs`'s 100.

### 7. check-prepared

- Tue 12-15 18:25:08 PT `make check-prepared`, run once (25 minutes after the
  coordinator's last run): exit 0 in 43 s, `check-prepared: ok (10350 files)`; also
  `settled event 2027isde1: live address answers 404 then 404, second answer
  cf-cache-status HIT`. The data address answered the whole burst this time.
