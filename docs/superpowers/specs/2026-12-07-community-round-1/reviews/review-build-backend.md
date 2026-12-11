# Review: community round 1 backend build, before ship 1

Reviewed Fri 12-11 00:56 PT. Branch `build/community-round-1` at `1e7b1f3`, diff
`origin/cph-staging...HEAD` over `backend`, `docs/superpowers/rig`, `.github`, `CLAUDE.md`.
Read-only: nothing was run against production, Google Cloud, Cloudflare or The Blue
Alliance. Binding constraints: amendments A1 and A2 of the
[interface contract](../../../plans/2026-12-11-community-round-1-interfaces.md).

Terms used below, each with one meaning:

- **Google's index**: `manifest.json` in Google's storage.
- **R2 mirror**: the Cloudflare R2 bucket holding copies of site-read objects.
- **R2 index**: `manifest.bin` plus the team part files, in the R2 mirror.
- **fixed-name file**: a `home/…` or `icons/…` object (no content hash in its name).
- **gate**: `GET /v3/site/update_curr_year`. **tick**: one scheduler call of the gate.
- **cycle**: one pipeline run that publishes. **reprocess job**: the Cloud Run job of
  `make reprocess-year`.

## Result

| Severity | Count | Marks |
|---|---|---|
| High | 1 | must fix before the R2 variables reach the service |
| Medium | 4 | can follow (two need an operator step tonight, named in the finding) |
| Low | 4 | can follow |

No defect was found on the path the present frontend depends on (Google's storage,
`manifest.json`, `/v3/site/*`). Every finding but the last three concerns the R2 mirror or
the icon files, which nothing reads until ship 2. Section "Checked and found sound" lists
what was hunted and held.

## Findings

### 1. High: the S3 client that writes the R2 mirror has never talked to R2, and a failed write stops every cycle

**Mark: must fix before the R2 variables reach the service.** It does not block shipping
the backend with the R2 mirror off.

- Where: `backend/src/google/site_store.py:113-163` (`R2Mirror`, boto3 1.38.46 with default
  settings), `backend/src/google/storage.py:83-90` (`_upload_site`),
  `docs/superpowers/rig/deploy/Makefile:291-294` (documented order: `./deploy.sh secrets`,
  `make mirror-env`, `make mirror-copy`).
- What happens in production: with the four `R2_*` variables set, every `v2/…` and `hist/…`
  upload calls `mirror_put`, and a failure raises `MirrorWriteError` before Google's index
  is written (A2, by design). If `put_object` from boto3 fails against R2 for any standing
  reason (wrong key pair, a key without write right on `statbotics-site`, boto3's default
  request checksums since 1.36, which older R2 guidance says to turn off), every current-year
  cycle, trailing cycle and reprocess job fails at its first upload. Google's index stops
  moving, so the present frontend stops refreshing, unsupervised. The only signal is
  `MirrorWriteError` in the logs.
- How verified: the calibration run wrote to R2 through Cloudflare's REST interface with
  the account token
  (`evidence/cloudflare-calibration/put.py` beside the
  [calibration evidence](../evidence/cloudflare-calibration.md)), never through the S3
  interface or boto3. The tests use `FakeMirror` only. `site_store.py:27-38` itself lists
  the S3 behaviours as "believed". The failure coupling was confirmed by reading
  `_upload_site` and `_publish` (objects, then `update_manifest`). Whether boto3 1.38.46
  works against R2 as configured is **not known**; it was not tried.
- Smallest fix: change the order. Run `make mirror-copy` first, while the service's R2
  mirror is still off: it uses the same library, the same key pair and the same
  `put_object` call (`backend/scripts/copy_gcs_to_r2.py:66-95`) and cannot affect a cycle.
  Only when it reports objects copied and the R2 index written, run `make mirror-env`, then
  confirm `/info` `R2_MIRROR` is `r2` and that the next cycle logs `Write Storage`. Run
  `make mirror-copy` again after the reprocess (finding 2). If the copy fails on checksums,
  add `request_checksum_calculation="when_required"` and
  `response_checksum_validation="when_required"` to the `Config` in both clients.

### 2. Medium: a fixed-name file written to Google's storage whose R2 write failed is never written to R2 again

**Mark: can follow in code; tonight, run `make mirror-copy` after the last reprocess job.**

- Where: `backend/src/google/site_store.py:288-310` (`put_fixed`),
  `backend/src/google/icons.py:59-75` (`write_icon_files`).
- What happens in production: both write Google's storage first, then `mirror_put`. Both
  skip a file when Google's storage already holds the same bytes. So after one failed R2
  write, the retry sees Google's copy as current and skips; the R2 mirror keeps the old
  file, or none, until the content next changes. For `home/live` that is the next cycle.
  For `home/listing` it can be weeks. For a past season's icon files it is for ever: they
  are written once, at the reprocess, and `write_past_icons` swallows the error
  (`backend/src/data/avatars.py:320-339`), so the reprocess job reports success.
  The same gap opens, for every object kind, whenever a writer runs with the R2 mirror off
  while the service has it on (finding 4).
- How verified: run locally against a fake bucket and `FakeMirror` with one failing put
  (`before_put` hook): `put_fixed` raised, the retry returned `False`, Google's copy held
  the new bytes and the R2 mirror held nothing; `write_icon_files` on retry wrote 10 of 11
  parts, leaving `icons/2020/0` in Google's storage only.
- Smallest fix: in both functions call `mirror_put` before the upload to Google's storage,
  so a failed R2 write leaves Google's copy old and the retry writes both. Interim repair:
  `make mirror-copy` compares every `home/…` and `icons/…` object by MD5 and recopies.

### 3. Medium: nothing schedules the avatar fetch, so the live seasons never get icon files

**Mark: can follow (the present frontend reads no icon file); needed before ship 2.**

- Where: `docs/superpowers/rig/deploy/deploy.sh:322-366` (`step_scheduler` creates
  `statbotics-update`, `statbotics-tba-sweep`, `statbotics-refresh-teams` only),
  `backend/src/data/router.py:101-103` (`/v3/data/update_icons`),
  `backend/src/data/main.py:494-509`, `backend/src/data/avatars.py:287-316`.
- What happens in production: `icons/2027/*` and `icons/2026/*` are written only by
  `update_live_icons`. `reprocess_year(2026)` returns at the trailing-year branch (line 494)
  before `write_past_icons`, and line 508 excludes the current season. No scheduler job
  calls `/v3/data/update_icons`, so after tonight's reprocess the seasons 2002 to 2025 have
  icon files and the two live seasons have none.
  [DATA-REFRESH.md](../../../rig/DATA-REFRESH.md) section 1 says Cloud Scheduler runs it
  daily.
  A second effect once it does run: `live_years()` lists 2027 before 2026, so on the first
  run 2027 falls back to `icons/2026/*` before they exist, and 2027 teams get no icon until
  the second run.
- How verified: `grep update_icons` over `deploy.sh` and the Makefile returns nothing;
  read `reprocess_year` and `live_years`.
- Smallest fix: add a `statbotics-update-icons` job to `step_scheduler` (and to
  `pause-cron` / `resume-cron`), and make `live_years()` return the trailing year first.
  Interim: one `curl "$API_URL/v3/data/update_icons?full=true"` after the reprocess, twice.

### 4. Medium: the R2 index can stay behind Google's index, or name objects the R2 mirror lacks, when there is more than one writer

**Mark: can follow; tonight, read each reprocess job's "R2 mirror:" line, and finish with
`make mirror-copy`.**

- Where: `backend/src/google/storage.py:192-206` (`update_manifest` writes Google's index
  with a generation match, then `site_store.publish_index` with none),
  `backend/src/data/pipeline_lock.py` (a lock inside one process),
  `docs/superpowers/rig/deploy/Makefile:260-268` (reprocess job gets the R2 settings only
  when `POPCORNPENGUINS_CLOUDFLARE_ACCOUNT_ID` is in the operator's shell),
  `docs/superpowers/rig/deploy/deploy.sh:95` (`MAX_INSTANCES` default 2).
- What happens in production. A2 says no conditional write is needed because the pipeline
  lock makes one writer. The lock is per process, and there are other processes: every
  reprocess job, and a second service instance. Three cases:
  1. Two writers commit Google's index in order A, B and write `manifest.bin` in order B,
     A. The R2 index then describes A and stays behind until the next write of Google's
     index, which in December can be many hours away.
  2. A reprocess job started from a shell without the account id runs with the R2 mirror
     off. It writes a new `hist/{e+1}/…` set and the chained current-year blobs to Google's
     storage only. The service's next `publish_index` then names those objects in the R2
     index; the R2 mirror lacks them until `make mirror-copy` is run. The job only prints
     `R2 mirror: OFF`.
  3. `publish_index` raises after Google's index is committed (R2 down for one call). The
     cycle fails after the commit; the next cycle finds every digest unchanged, writes
     Google's index again and repairs the R2 index. This case heals; it is listed because
     the docstring at `storage.py:203` ("so it never names an object R2 lacks") does not
     cover the first two.
- How verified: by reading. `publish_index` has no precondition; `try_hold` is a
  `threading.Lock`; the Makefile branch and its echo are at lines 260-268. Not reproduced
  against real services.
- Smallest fix: `make reprocess-year` fails, instead of echoing, when the service has
  `R2_ACCOUNT_ID` and the job would not. `publish_index` re-reads the generation of
  Google's index after its put and repeats when it moved. Interim: `make mirror-copy`
  rebuilds the R2 index from Google's index and copies whatever is missing.

### 5. Medium: with two service instances, a tick during a cycle starts a second cycle, twelve times as often as before

**Mark: can follow.**

- Where: `backend/src/data/router.py:296-312` (the gate skips only when this process holds
  the lock; a new process has `_event_windows` empty, so `probe_due` is true),
  `docs/superpowers/rig/deploy/deploy.sh:95,271` (`--max-instances` 2),
  `deploy.sh:327` (`*/5 * * * *`).
- What happens in production: while instance A runs a cycle (CPU busy for minutes), a tick
  routed to instance B finds its own lock free, probes The Blue Alliance against the
  snapshot A has not yet rewritten, sees the same new data and starts the same cycle. Both
  publish; Google's index is protected by its generation match, the snapshot and the R2
  index are last writer wins (finding 4, case 1). The exposure existed with the hourly tick
  and the ping; the five-minute tick makes a tick inside every cycle longer than five
  minutes certain. It cannot hammer The Blue Alliance beyond one probe per tick per
  instance, and it cannot stop refreshing.
- How verified: by reading the gate, the lock and the deploy defaults. Whether the live
  service is in fact at two instances was not checked (no Google Cloud access in this
  review).
- Smallest fix: `--max-instances=1` on the backend service (the Dockerfile already states
  "single gunicorn worker, structurally single-writer").

### 6. Low: the team part cache can leave the R2 index naming a deleted part

**Mark: can follow.**

- Where: `backend/src/google/site_store.py:246-249` (`written_parts` skips a part this
  process already wrote), `:253-274` (`gc_team_parts` removes deleted parts from the cache
  of the process that ran the garbage collection only).
- What happens in production: a part written by one process, unreferenced for more than 48
  hours and deleted by garbage collection in another process (second instance), is skipped
  by the first process if the same part content returns. The R2 index then names a part
  the R2 mirror lacks, and every team page in that range of 1,000 fails until the part
  changes. Needs two long-lived processes and an exact revert, so it is rare.
- How verified: by reading.
- Smallest fix: drop the cache (11 small puts per write of Google's index), or with
  finding 5's single instance it cannot occur between service processes.

### 7. Low: the frontend's path test fails on this branch

**Mark: can follow.**

- Where: `backend/tests/data/year_from_path_vectors.json` (new vectors `icons/2026/4000`,
  `icons/2018/0`), `frontend/src/api/yearFromPath.ts` (present frontend, no `icons`
  pattern).
- What happens: no production effect. `node --test frontend/tests/yearFromPath.test.mjs`
  fails until the new frontend's grammar merges, so a check of the merged branch that runs
  the frontend tests is red.
- How verified: ran it: 2 tests, 1 pass, 1 fail, `AssertionError: icons/2026/4000`.
- Smallest fix: none needed if the frontend units merge before the frontend tests gate
  anything; otherwise add the `icons` pattern to `yearFromPath.ts`.

### 8. Low: a NorCal or SoCal filter on Noteworthy raises for a season not yet reprocessed

**Mark: can follow.**

- Where: `backend/src/db_duckdb/main.py:514-527` (`_joined_matches` has no guard for a
  Parquet file without `ca_half`; `_query` at `:159-164` has one).
- What happens in production: between the deploy and a season's reprocess,
  `/v3/site/noteworthy_matches/{year}?district=norcal` raises `BinderException`. The
  present frontend never sends `norcal` or `socal`, so no user of it sees this.
- How verified: ran DuckDB over one Parquet set written without the new columns (2025) and
  one with them (2026): every other read tried passed (event, events, team years, matches,
  team events, cross-year reads, `district=norcal` on the guarded routes, the event file
  additions); only this one failed.
- Smallest fix: the same `except duckdb.BinderException` in `_joined_matches`, or nothing
  once every season is reprocessed.

### 9. Low: `Event.ca_half` is declared twice

**Mark: can follow.**

- Where: `backend/src/db/models/event.py:56` and `:81` (both units added it).
- What happens: nothing wrong. Verified by listing the model's columns and attrs fields:
  one `ca_half`, no duplicate.
- Smallest fix: delete one of the two lines. Do it together with a reprocess of the
  current season: removing a line can move the column's position, and the snapshot
  fingerprint is the ordered field list.

## Not verified, worth a guard

One item is a risk seen in the code that this review could not confirm or rule out, because
it depends on The Blue Alliance's real answers for 2010 to 2026 and no request was sent.

- `read_tba.get_event_alliances` (`backend/src/tba/read_tba.py:570-583`) used to wrap all
  parsing in `try/except Exception: pass`. `parse_alliances` (`:531-567`) now runs outside
  any guard and catches only `ValueError` and `TypeError` around `parse_team`. An alliance
  entry that is not an object, or a `picks` entry that is `null`, raises `AttributeError`
  and fails that season's whole cycle or reprocess job, where the old code skipped the
  event's alliances. The recorded answers in the tests (2015, 2019, 2022, 2026) parse.
  Guard: catch `Exception` around `parse_alliances` in `get_event_alliances` and return
  `True` ("keep what you have") with a log line. If a reprocess job fails tonight with a
  traceback through `parse_alliances`, this is the cause.

## Checked and found sound

1. **Crashes and corruption with real shapes.**
   - A snapshot written by the old code is refused, not half-loaded: the new model fields
     change `_models_fingerprint`, `read_snapshot` returns `None`, the gate answers
     `snapshot-unreadable`, the partial cycle refuses. The trailing year's unreadable
     snapshot makes the gate schedule one full trailing cycle, whose chain re-renders the
     current season and writes its snapshot, so the first ticks after the deploy recover
     without an operator.
   - Old and new Parquet read together (finding 8's run): `union_by_name` cross-year reads,
     single-year reads of old files, and `from_row` filling absent columns with `None`.
   - `playoffs.py`: events with no matches, no alliances (before 2010), no playoff type,
     2015 naming, two-robot alliances; Win Event runs only for live years with a complete
     list, and the model's ratings are a `defaultdict`, so an unknown pick cannot raise.
   - `noteworthy.py`, `home.py`, `wins.py`, `agg.py` (`epa_pre_elim`, half ranks): no
     `None` comparison found; `Match.time` is never `None`. Home files, invariants and
     past-season icons cannot fail a cycle (each is wrapped).
   - The publishing path reads `constants.CURR_YEAR` at call time; no stale import-time copy
     on that path.
2. **Amendment A1.** `Manifest` and `manifest.json` are unchanged (schema 1, full `blobs`);
   object names under `v2/…` and `hist/…` are unchanged; new objects are additions
   (`home/…`, `icons/…`, `noteworthy_matches/{year}` for past and trailing years). Event,
   match, team, team-year and team-event dictionaries only gain keys. `match_name` and
   `status_str` keep today's values (choice 13); `elim_alliance` fills in as choice 13
   records. Values that change by decision: `epa_pre_elim` (last qualification match's post
   value) and offseason team-event records (item 15). The present frontend now reads the
   trailing year's unfiltered Noteworthy from a blob instead of the server; the rule is the
   same.
3. **R2 mirror.** Order holds: objects, Google's index, team parts, `manifest.bin` last.
   With no `R2_*` variables in production every call is a no-op and `/info` says `off`.
   Garbage collection deletes an R2 copy only together with its Google object, by the same
   reference set and 48-hour grace. Exceptions: findings 1, 2, 4, 6.
4. **Schedule and gate.** With no event within its dates the gate probes once an hour
   (`IDLE_PROBE_INTERVAL_S` 3450 s against a 300 s tick), a fresh process probes at once,
   and window close on Mon 12-28 is still reached through the hourly probe. The new
   alliance probe cannot loop: its window is inside the partial cycle's active window, so
   the cycle it triggers stores the ETag the next probe sends. Exception: finding 5.
5. **Removed things.** The present `/apikey` page calls `https://api.statbotics.io`, not
   the mirror, and the mirror's route answered 403 to any origin but statbotics.io, so the
   page's behaviour on the mirror does not change. No smoke test, Makefile target or rig
   document calls `/generate_key`.
6. **Secrets.** No credential is logged or written. Secret Manager values are piped, the
   job and service take secret references, error messages carry key names and exception
   text only. The Makefile's `mirror-env` and `mirror-copy` recipes echo the Cloudflare
   account id (an identifier, not a credential).
7. **Tests.** No existing test was weakened. `test_offseason_records` and
   `test_trailing_cycle` changed expectations to the decided behaviour; the hist digests
   were re-captured for the new fields, with the reason stated; conftest additions make
   tests stricter (no Google client, no request to The Blue Alliance).
