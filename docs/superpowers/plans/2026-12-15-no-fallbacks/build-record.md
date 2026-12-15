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
