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
