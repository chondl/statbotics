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
