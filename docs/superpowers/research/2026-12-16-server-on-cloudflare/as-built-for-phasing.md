# The mirror's server as built, read for a phased move

Read from the code of the branch `spec/server-on-cloudflare` on Wed 2026-12-16, late evening
(Pacific). Part of [the research behind the server-on-Cloudflare design](README.md); it adds
to [the server as built](server-as-built.md). `B/` is `backend/`, `RIG/` is
`docs/superpowers/rig/`, `D/` is `RIG/deploy/`. Terms are the design's; the nightly listing is
the blob collection of the code (source `job-blob-collection`). *Inference* marks statements
inferred from the code, not stated in it.

## Short answer

1. **The five-minute tick asks TBA only four kinds of conditional GET** (`If-None-Match` with the
   ETag in the current season's snapshot): `events/{year}` once, then per event that is not
   Completed and within start-1d..end+3d its `/matches`, `/rankings` (not while Upcoming) and
   `/alliances` (only after the last qualification match, or with no qualification matches). Any
   moved ETag starts a partial run. It also probes, unconditionally, offseason events the quality
   filters dropped (their `/teams/simple` and `/matches`). It probes every tick while an event is
   within its dates, else hourly.
2. **No probe reads the team list of an event the season keeps.** A roster change or a team moving
   between events is not seen until that event's matches change (the schedule is posted) or a full
   run happens. Neither the TBA sweep (past seasons only) nor the team refresh (team fields only)
   reads rosters. The worst case has no bound as built.
3. Schedule, scores, rankings and alliances: 5 min plus the run while an event is within its dates;
   hourly otherwise. Event dates and details move the `events/{year}` ETag: 5 min while events
   play, about 1 h otherwise. Corrections to a Completed event are never probed. They arrive only
   inside some other partial run (in the active window, or by the daily tier once 24 h have passed),
   or in a full run.
4. **The nightly listing** lists Google's `v2/` and R2's team part files. It deletes what the index
   has not named for 8 h 2 min (`BLOB_GRACE`), counted from the first run that saw the file
   unnamed, and deletes each Google deletion's R2 copy with it. It never lists R2's own `v2/` and
   never touches `hist/`, `icons/`, fixed files or live copies. The 7-day carry period covers site
   build files, not prepared files. No R2 lifecycle rule exists in the repository. Recorded: 143,368
   objects listed on Tue 12-08, 4 deleted; 76,702 deleted by hand Tue 12-15 in 65 min.
5. **Publish order:** prepared files and Parquet upload, then one conditional `manifest.json`
   write, then the R2 team parts, `manifest.bin` and live copies, then the home, record and Events
   order files. The snapshot comes last and marks the publish complete. The pipeline tables are
   compared by whole-table content hash, never row by row. Partial runs compare objects in memory
   only to choose which event and team files to render. A step that sends changed rows fits beside
   `_fold_parquet`/`_publish`, where the old manifest and the new bytes are both in hand. But a run
   that fails after the manifest write is re-run against the new manifest and finds no change. So
   such a step needs its own record of what it last sent.
6. **Both API addresses** reach Cloud Run through the inline Worker `statbotics-proxy`, one per
   Cloudflare account. It rewrites the host and nothing else: no headers, no caching. Only the
   primary one's exceptions reach Sentry. It is uploaded by `deploy.sh dns-pp|proxy|dns-legacy`,
   never by `make ship`. The pipeline's own calls (`/v3/data/*`) also go through it, because
   `BACKEND_URL` is the public address. A Worker that copies requests must not copy those. The
   two page exceptions call the same API address (`…/v3/site`).
7. Checks that read the server: `/info` `RELEASE_COMMIT` (the ship check), `/v3/data/failures`
   (the failure check; the Sentry uptime monitor calls it at the **run.app** address), and the
   smoke and verify reads of `/v3/…`. `make runs` and `make api-latency` read only Sentry.
8. Five Cloud Scheduler jobs, all in UTC. In Pacific Standard Time: the tick every 5 min, the
   nightly listing 20:30, sweep 21:30, team refresh 22:30, icons 23:30, each one hour later under
   daylight time.

## 1. What the pipeline watches at TBA, and what starts a run

**The probe.** The gate is `GET /v3/site/update_curr_year` (B/src/data/router.py:455-494, `_gate`
497-515). The gate decides by `probe_due` (router.py:381-394). It probes when the process is
fresh, when 3,450 s have passed since the last probe (`IDLE_PROBE_INTERVAL_S`, router.py:363), or
when an event of a live season is within its dates: start <= date(now+14 h) and end >=
date(now-12 h) (router.py:375-378). A failed tick or run makes the probe due again
(router.py:415-422). The process remembers the windows and the last probe time
(router.py:365-368), so a new Cloud Run instance always probes. The current season:
`_curr_year_gate` reads the snapshot and calls `check_year_partial` with the snapshot's ETags
(`objs[5]`) (router.py:518-546). The trailing season: `trailing_gate_action` does the same while
its window is open (router.py:241-271).

`check_year_partial` (B/src/data/tba.py:171-264) asks, in order, returning at the first change:

| Request | Conditional header | Which events | Change means |
|---|---|---|---|
| `events/{year}` | `If-None-Match` = snapshot ETag (tba.py:186-189; B/src/tba/main.py:163-174) | the season | partial run |
| `event/{key}/matches` | `If-None-Match` | not Completed, start-1d <= now <= end+3d (tba.py:191-209; `EVENT_END_GRACE_DAYS` 3, tba.py:37) | partial run |
| `event/{key}/rankings` | `If-None-Match` | as above, and status not Upcoming (tba.py:214-219) | partial run |
| `event/{key}/alliances` | `If-None-Match` | as above, and `current_match >= qual_matches > 0` or no qualification matches (tba.py:221-234) | partial run |
| `event/{key}/teams/simple`, `event/{key}/matches` | **none**, fetched fresh | type-99 events on TBA that the filters dropped, inside start-1d..end+3d (tba.py:236-262; read_tba.py:248-261) | partial run if one now passes (>= 6 teams) |

An answer TBA does not give readably counts as no change (tba.py:177-184). When the snapshot is
absent or refused, the gate starts a **full run** (`reset_curr_year`; router.py:529-534). A full
run also starts from `chain_pending` (a trailing or past season's `team_years` changed;
router.py:317-340), from the trailing bootstrap (router.py:256-264), and from
`make reprocess-curr-year` (D/Makefile:300-302). The run itself is an HTTP self-call to
`BACKEND_URL` (router.py:194-210).

**What a partial run then re-reads** (B/src/data/tba.py:267-620). It reads the events list
conditionally, serving the pickle on a 304 so the filters re-run (tba.py:357-369), and rebuilds
every Event's details from it (tba.py:373-404). For events in the active window or Ongoing, it
reads rankings and alliances, then `/matches`. **If matches are unchanged it keeps the stored team
events and skips the event** (tba.py:527-534). The roster (`/teams/simple`) is read only when the
event is Upcoming and its matches changed, or in a full run (tba.py:547-563). An Ongoing event's
teams come from its matches (tba.py:572-577). Events outside the active window are re-read only by
the daily tier, once 24 h have passed since the path was last validated, inside a partial run
(tba.py:415-431; `DAILY_REVALIDATION_HOURS` 24, tba.py:38).

| Change at TBA | Detected by | How often | Worst lateness as built (TBA to publish, before the 60 s edge copy) |
|---|---|---|---|
| (a) an event's teams change, or a team moves between events | not probed. Seen when that event's `/matches` changes (schedule posted) or in a full run. Neither daily job reads rosters (`refresh_teams` reads `teams/{page}`, B/src/data/main.py:558-566; the sweep reads past seasons only, B/src/data/sweep.py:52-63) | none of its own | no bound until the schedule is posted or a full run |
| (b) schedule posted or changed | `/matches` ETag | every tick while the event is within its dates; hourly in start-1d..end+3d otherwise; not at all before start-1d or once Completed | about 5 min + run (10 to 51 s partial) in play; about 60 min + run otherwise; a schedule posted before start-1d waits until then |
| (c) alliances selected or changed | `/alliances` ETag, only after the snapshot shows quals over (or none) | as (b) | 5 min + run in play. The first tick after the last qualification match runs a partial run, and the next tick probes alliances. A partial run started by anything else also reads them ([backend/CLAUDE.md](../../../../backend/CLAUDE.md):978) |
| (d) a match scored | `/matches` ETag | as (b) | about 5 min + run; the design states 3.5 min typical, 8 min worst, 12 min behind a full run ([the design](../../specs/2026-12-16-server-on-cloudflare-design.md), Summary) |
| (e) rankings change | `/rankings` ETag, not while Upcoming, not once Completed | as (b) | 5 min + run in play; a ranking correction after Completed is not probed |
| (f) event dates or details | `events/{year}` ETag | every probe: every tick in play, about hourly otherwise (3,450 s plus up to 5 min of tick spacing) | about 65 min + run when no event is in play |
| corrections to a Completed event (current season) | not probed. Re-read inside another partial run (active window: conditional every run; outside: daily tier) or a full run | depends on other changes | no bound |
| corrections to past seasons | the TBA sweep: one season a day, round-robin from 2002 skipping 2021 and the live seasons. A changed path reprocesses the season (sweep.py:1-13,52-69; [the TBA cache design](../../specs/2026-07-20-tba-cache-design.md):82-88) | daily, each season about monthly | about a month |

*Caveat from the code:* TBA's ETags are not content fingerprints. A roster went 0 to 30 teams with
no ETag change, so the quality-filter probes never send `If-None-Match` (read_tba.py:194-222;
[backend/CLAUDE.md](../../../../backend/CLAUDE.md):510-525). The gate's other probes do send it.

**The TBA cache** (B/src/tba/cache.py:1-16; [the TBA cache design](../../specs/2026-07-20-tba-cache-design.md):34-91)
keeps one `tba-cache/{year}.tar.gz` per season and a `tba-cache/global.tar.gz` (the
`teams/{page}` lists), in the Google bucket. Each holds the pickled answers, a `manifest.json` of
`{url: {etag, last_validated}}`, and in the global archive the sweep cursor (`__sweep__`). A run
hydrates it at its start (B/src/data/main.py:132) and persists only the archives that changed at
its end (main.py:261). The working copy is `TBA_CACHE_DIR=/tmp/tba-cache` (B/src/settings.py:45).
Tiers: active window conditional every run, Completed events daily, past seasons by the sweep, and
a manual force with `REFRESH_TBA` (design:70-91).

## 2. How superseded files are removed as built

`gc_versioned_blobs` (B/src/google/storage.py:851-945), route `/v3/data/gc_blobs`
(B/src/data/router.py:152-158), source `job-blob-collection`: the nightly listing.

- **What it lists:** every Google object under `v2/` (storage.py:888), including the Parquet tables
  under `v2/parquet/`, plus R2's team part files under `v2/manifest/teams/`
  (B/src/google/site_store.py:758-773).
- **Named:** the `manifest.json` `blobs` values, and the team parts that `build_r2_index` derives
  (storage.py:884-887). Live copies, `hist/` epochs and fixed files are not considered, because
  they are never candidates.
- **Rule:** due once `BLOB_GRACE` = 2 x (60 s edge + 14,400 s browser) = 8 h 2 min has passed since
  the first run that saw the file unnamed. The record `state/blob_collection` holds that time. A
  file written again starts over (storage.py:63-84,808-837). The record is written conditionally
  before any delete. Deletes name the listed generation (storage.py:840-848,912-930).
- **Stores:** it deletes from Google and then `mirror_delete`s the R2 copy of each deleted site
  object (storage.py:925). It deletes R2 team parts directly (storage.py:929). It never lists R2's
  `v2/`, so an R2 object whose Google copy is already gone is never removed (*inference* from
  storage.py:888-925). It also deletes TBA evidence of closed seasons in the private bucket
  (storage.py:864-869; site_store.py:796).
- **Never deleted by it:** `hist/`, `icons/`, fixed-name files (storage.py:858-860), live copies.
  Live copies are deleted by `sync_live_copies` when they leave the live set (site_store.py:609;
  [backend/CLAUDE.md](../../../../backend/CLAUDE.md):67-85). Icon sheet images go by `gc_sheets` in
  the icon job, 48 h grace (B/src/google/icons.py:134,252; backend/CLAUDE.md:720).
- **Older builds:** the 7-day carry period applies to site build files in the archive
  `site-builds/` (`KEEP_S`; D/site_static.py:1-35; [DEPLOY.md](../../rig/deploy/DEPLOY.md):1088-1107).
  For prepared files the rule is "change only by adding" for that period
  ([the root CLAUDE.md](../../../../CLAUDE.md):193-216; DEPLOY.md:1109-1120): no address, field or
  file is removed while a retained build reads it. The nightly listing keeps no versioned file for
  7 days. A tab re-reads the index at most about 2 min old, and the grace is 8 h
  (storage.py:65-72).
- **Recorded figures** ([the API latency report](../2026-12-15-api-latency/api-latency.md)). 33 runs
  in the 30 days to Tue 12-15: median 150 s, 90th percentile 808 s, max 3,600 s, 8 not answered 200
  (:80). 143,368 objects listed on Tue 12-08, 4 deleted. From Wed 12-09 to Mon 12-14 it never
  finished, stalling the API 11 to 17 min nightly. The hand run of Tue 12-15 02:43 PT deleted
  76,702 in 65 min (:131).
- **R2 clean-up as of Wed 12-16:** no lifecycle rule for `statbotics-site` anywhere in the
  repository (search for "lifecycle" in `RIG/` and `B/src` finds none). `D/r2_api.py` is the rig's
  object client: get, put, delete, list, bucket create, no lifecycle (r2_api.py:1-15,111-176).
  `D/unversioned_delete.py` deletes Google's old unversioned top-level copies by the index's list,
  Google only (unversioned_delete.py:1-20). `D/artifact-cleanup-policy.json` is the Artifact
  Registry image policy, not R2 (D/Makefile:580-600). `D/site_static.py` prunes the build archive
  `r2://statbotics-private/site-builds` and its copy `gs://statbotics-staging-site/site-builds`
  (D/ship.env).

**Address patterns** (`v2/{path}.{sha256[:12]}`, B/src/google/publish.py:22-24,40-49; R2 adds
`.bin`, site_store.py:4-10,58,86; the declared list B/tests/data/prepared_files.json):

| Pattern (R2 key) | Fixed or by content | Cache-Control | Written | Clean-up rule it allows |
|---|---|---|---|---|
| `manifest.bin` | fixed | max-age=60 (site_store.py:59,63) | every publish | never delete |
| `v2/manifest/teams/{start}.{hash}.bin` (11 team parts) | content | immutable (site_store.py:417) | when changed | delete 8 h after unnamed |
| `v2/{path}.{hash}.bin`: `teams/all`, `events/all`, `team_to_events`, 4 Upcoming files, `events/{y}`, `team_years/{y}`(+`.limit=100…`, `.part={start}`), `event/{key}`, `noteworthy_matches/{y}`, `team/{n}`, `team/{n}/{y}` (live seasons) | content | immutable (storage.py:58) | superseded at each publish that changes them | delete 8 h after unnamed |
| `v2/parquet/{y}/{table}.parquet.{hash}` (Google only) | content | immutable (parquet.py:93-97) | superseded per changed table | the pipeline tables, not prepared files |
| `hist/{e}/{path}.bin` (past seasons: `events/{y}`, `team_years/{y}…`, `event/{key}`, `noteworthy_matches/{y}`, `team/{n}/{y}`) | fixed per year epoch | immutable (year_epoch.py:57-60) | once per epoch; a change writes all under e+1 and older epochs stay (backend/CLAUDE.md "Past-year pages") | written once, read for years. An epoch below the season's current one is unnamed (*inference*, no code deletes it) |
| `live/{path}.bin`, `live/_record.bin` | fixed | max-age=60 / private (site_store.py:447-450) | copied on change, deleted on settling | managed by the sync. These are the "about 16" addresses the design would purge |
| `home/listing.bin`, `home/live.bin` | fixed | max-age=60 (B/src/site/home.py:41) | every publish / probe | never delete |
| `records/{y}/{holders,matches,teams,teams_full,regions}.bin`, `records/all/{teams,teams_full}.bin` | fixed | max-age=60 (records_publish.py:56) | each publish of their season, skipped when unchanged | past seasons: written once, read for years |
| `team_to_events/{y}.bin`, `event_places/{y}.bin` (past and trailing) | fixed | max-age=60 (events_order_publish.py:52) | as records | past: read for years |
| `icons/{y}/{start}.bin` | fixed | max-age=86400 (icons.py:38) | on avatar change | never deleted |
| `icon_sheets/{y}/{start}.bin` (index); `icon_sheets/{y}/{start}.{hash}.webp` | fixed; content | max-age=86400; immutable | daily job | image: 48 h after its index changed (`gc_sheets`) |

## 3. The seam where a publish could also write changed rows to the row store

- **Writing the pipeline tables.** `build_parquet_uploads` serialises six tables per season
  (team_years, events, team_events, matches, teams, year), rows sorted by key
  (B/src/google/parquet.py:40-68). The current season (partial, B/src/data/main.py:180-209; full,
  `publish_curr_year`, main.py:300-358) folds them into the prepared-file plan (`_fold_parquet`,
  B/src/google/storage.py:319-331; write_objs storage.py:693-706). The trailing season does the same
  in `trailing_publish` (main.py:227-241). Past seasons use `write_parquet`, its own manifest write
  (parquet.py:71-114; main.py:243-257).
- **Order in one publish:** (1) upload every changed versioned object, Google and then R2
  (`upload_plan`, storage.py:303-316). (2) `update_manifest`: one write with `if_generation_match`,
  up to 5 retries (storage.py:216-269). (3) Inside it, `publish_index`: team parts, then
  `manifest.bin`, then the live copies (site_store.py:390-433). (4) The home files, record files and
  Events order files (main.py:197-206). (5) **The snapshot, last**, which is what marks the publish
  complete (main.py:181-192,208). (6) `tba_cache.persist`, then the health checks
  (main.py:259-266).
- **Existing comparisons:** tables by whole-file content hash against the previous manifest
  (`hash_for`, storage.py:326-330; parquet.py:90-92). A partial run compares old and new objects in
  memory (`orig_objs`, deepcopied at the start, main.py:133) per event with `nan_safe_eq`, only to
  choose which `event/{key}` and `team/{n}` files to render (storage.py:616-662). No row-level
  comparison of the tables exists. Searching `B/src` for row diffs finds none.
- **What a run knows:** its season (`process_year(year_num,…)`), the plan's `blob_updates`, meaning
  the logical paths `parquet/{y}/{table}.parquet` whose hash changed (storage.py:328-330), and the
  previous manifest (`prev`) naming the old versioned keys. The old objects stay in Google until
  8 h after the new index stops naming them (§2). A step at `_fold_parquet`/`_publish` could read
  old and new tables and produce the changed rows (*inference*). The fault: a run that fails after
  step 2 writes no snapshot. The next tick re-runs it (router.py:415-422;
  [backend/CLAUDE.md](../../../../backend/CLAUDE.md):51-62) against a manifest that already names the
  new tables, so the hash comparison finds nothing changed. A sender must keep its own "last sent"
  record, for example per table key, rather than trust the manifest delta (*inference*).
- **Failure as built:** every entry point runs in `failures.run(source)`. A store call that still
  fails after its retries is recorded `read-failed`/`write-failed` with its path and raised
  (backend/CLAUDE.md:51-62). An escaping exception is `run-failed` and goes to Sentry. The record
  lands in `failures/{source}.json` in R2's private bucket. The failure check reports `failed`
  within 1 h for runs, and `late` 20 min after a seen change (B/src/failures/sources.json;
  [DATA-REFRESH.md](../../rig/DATA-REFRESH.md):542-547). There is no retry inside a run beyond the
  store clients' (R2: 5 retries, 5 s connect, 20 s read; table reads 5, 10, 20 s,
  `PUBLISH_READ_RETRY_S`). The retry is the next tick. The no-fallbacks rule (the root CLAUDE.md
  "Fallbacks") forbids a catch that carries on. The guard flags any handler with no `raise`
  (B/tests/test_allowed_fallbacks.py:36-50), so a failed send must stop the run or be an entry
  decided in the design.
- **Settings and secrets:** `B/src/settings.py:25-41` holds `REQUIRED_SERVICE`. The service refuses
  to start without them (`--check server`, B/Dockerfile:26-28). Secrets live in Secret Manager:
  `step_secrets` creates them from the operator's environment and grants the compute account access
  (D/deploy.sh:293-321). `step_backend` sets them with `--set-secrets` (deploy.sh:356-362).
  `make ship`'s roll only `--update-env-vars` `SET_BY_ROLL` and the tunables (D/Makefile:188-193;
  settings.py:41,69-76) and keeps the rest. So a new secret needs: a `put_secret` in
  `step_secrets`, a one-time `--update-secrets` on the service (no such step exists as of
  Wed 12-16), its name in `REQUIRED_SERVICE` (tests: `test_settings.py`), and `settings_check.py`
  passes once the service holds it (D/Makefile:174-175).

## 4. How the two API addresses reach the server

| Worker | Source | Does | Deployed by |
|---|---|---|---|
| `statbotics-proxy`, primary account, route `api-statbotics.popcornpenguins.com/*` | inline heredoc in D/deploy.sh:423-447 | map host to the run.app host, `fetch(url, request)`. 404 for other hosts. Adds no headers, sets no `cf` cache options, does no logging of its own. Its exceptions are exported to Sentry's server project by `D/proxy_logs.py` (invocation logs off) after each upload | `deploy.sh dns-pp` or `deploy.sh proxy`, with the primary account's deploy token (deploy.sh:453-473) |
| `statbotics-proxy`, legacy account, routes `statbotics.iterativerefinement.com/*` and `api-statbotics.iterativerefinement.com/*` | inline in deploy.sh:527-546 | 301s the legacy site host, proxies the legacy API host the same way. No Sentry export (proxy_logs.py handles only the primary account, proxy_logs.py:20-36) | `deploy.sh dns-legacy`, with the legacy account's deploy token (deploy.sh:516-555) |
| `statbotics-blob-proxy` (both accounts) | not in the repository as deployed. A model is in [the bucket proxy deliverable](../../deliverables/cloudflare-bucket-proxy.md):63-105 (GCS origin, `cacheEverything`) | serves no page. `deploy.sh blobs-retire` deletes it (decommissioning step 8, not before Fri 12-18 20:01 PT) | no step creates it (DEPLOY.md:720; deploy.sh:475-508) |

None is uploaded by `make ship` (D/Makefile:253-288).

**For phase 2, copy each request to a second origin and compare.** Change `put_proxy_script`, and
the legacy script if the legacy address is included. Start the second `fetch` from
`event.waitUntil` (the scripts use the service-worker form, `addEventListener("fetch")`). Clone the
request and read both bodies there. Report differences through an exception or `console` line,
which `proxy_logs.py` exports. The legacy account has no export (*inference*). **Exclude**
`/v3/data/*` and `/v3/site/update_curr_year`: the pipeline's own calls use `BACKEND_URL`, which is
the public proxied address (deploy.sh:354; router.py:194-210). A copy would run the pipeline twice.

**For phase 3, answer from the second origin.** Change the `MAP` value or add a path rule. Each
upload resets the observability setting, which `deploy.sh` re-applies (deploy.sh:444-446). A
copying Worker in the repository would also fall under the guards' scope (the design, "Differences
from the code as built").

**The page exceptions:** `frontend/src/api/serverExceptions.ts:8-15` fetches
`${BACKEND_URL}${suffix}`. The export sets
`BACKEND_URL=https://api-statbotics.popcornpenguins.com/v3/site` (D/Makefile:183-187), so the
exceptions call the API address.

## 5. What the ship checks and regular checks read from the server

| Check | Calls | Expects |
|---|---|---|
| `settings-check` (ship) | `gcloud run services describe` (D/Makefile:174-175) | the service holds every non-roll required setting |
| `archive-check` (ship) | `site-builds/builds.json` in R2 private and in GCS (D/ship.env `SITE_ARCHIVE*`) | both lists read |
| `roll` (ship) | `gcloud run services update --image … --update-env-vars` (Makefile:192-193) | success |
| `ship-check` (ship, `--commit`) | `https://{API_DOMAIN}/info` (D/ship_check.py:20-27,205-216); pages in a browser; the Worker routes through Cloudflare's interface (`--workers`, :28-31) | `RELEASE_COMMIT` equals the release within 180 s. **No page request to the API host** (:703). No Worker on site or data host except the site's |
| `check-prepared` (ship) | data address only (D/check_prepared.py:1-30) | every declared file, live copies, a settled event's live 404 |
| `failure-check` (ship and `make failure-check`) | `GET {API_URL}/v3/data/failures?since=` (D/failure_check.py:9-15; Makefile:285,680-681) | 200, or 503 listing only `standing` items. `--ran-since` reads `/info` `FAILURES` |
| Sentry uptime monitor | **run.app** `/v3/data/failures`, every 300 s, down after 2 (D/Makefile:738-741; sentry_setup.py:101-103,343-356) | 200 or 503 at creation. Mails after two failures |
| `make sentry-open` | `{API_URL}/v3/data/failures` plus Sentry (Makefile:749-750) | resolves alerts the check no longer names |
| `make info` | `{API_URL}/info` (Makefile:543-544; B/main.py:158-177) | JSON: RELEASE_COMMIT, TRAILING_*, HIST_EPOCHS, HIST_EPOCH_NEXT_MIN, MANIFEST_CONFLICTS, FAILURES, PROD |
| `make runs`, `make api-latency`, `sentry-recent-logs` | Sentry's API only (Makefile:755-759) | the run lines and API latency lines exist with the current attributes |
| `make smoke` (RIG/smoke/smoke.py:16-30) | `/`, `/info`, `/v3/team/254`, `/v3/team_years?year=Y`, `/v3/team_events?event=K`. With `--run-update`, `/v3/data/update_curr_year`. Plus the data address | 200s, sane EPA fields, files equal to API rows |
| `make verify-web` (Makefile:506-513) | `/v3/year/{CURR_YEAR}` on both API addresses; legacy site | 200; legacy site 301 |
| `make verify-event`, `verify-trailing` (Makefile:515-535; RIG/verify/trailing.py:174-186) | `/v3/event/{e}`, `/v3/matches?event=` | agree with the event's prepared file |
| `make update-curr-year`, `reprocess-curr-year`, `tba-sweep`, `refresh-teams`, `update-icons` (Makefile:299-318) | `{API_URL}/v3/site/update_curr_year?force=1`, `/v3/data/…` | the pipeline's own routes |

## 6. The scheduled jobs as built

All are defined in B/src/failures/sources.json and created by `deploy.sh scheduler`:
`--time-zone=Etc/UTC`, GET to the run.app address, deadline 1800 s, no retries
(D/deploy.sh:393-417; DEPLOY.md:719). Pacific times are PST, as in December; add 1 h under
daylight time. Durations are from the 30 days to Tue 12-15 (api-latency.md:76-84).

| Job | Schedule (PT) | Route | Does | Usual duration | Under the design (*inference*) |
|---|---|---|---|---|---|
| `statbotics-update` (tick) | every 5 min | `/v3/site/update_curr_year` | syncs live copies, probes TBA, starts runs (§1) | median 0.51 s, 90th percentile 8.5 s | replaced by the watcher's calendar |
| `statbotics-gc` | 20:30 | `/v3/data/gc_blobs` | the nightly listing (§2) | median 150 s, 90th percentile 808 s | must be taken over (an R2 listing) or replaced |
| `statbotics-tba-sweep` | 21:30 | `/v3/data/revalidate_tba` | one past season's conditional GETs; reprocess if changed | median 20 s, 90th percentile 398 s | take over: the only path for past-season corrections |
| `statbotics-refresh-teams` | 22:30 | `/v3/data/refresh_teams` | team fields from `teams/{page}`, republishes changed team files (main.py:542-566) | median 30 s, 90th percentile 38 s | take over |
| `statbotics-update-icons` | 23:30 | `/v3/data/update_icons` | avatars, icon files, sheets, `gc_sheets` | median 124 s, 90th percentile 199 s | take over |

The failure check holds each daily job `late` after 26 h (sources.json `late.minutes` 1560).
Moving a job means keeping its source name and its schedule entry, or editing sources.json and its
tests.

## 7. Tests and guards a phased build must keep passing

- **Backend:** `make test-backend` runs `uv run … --with pytest --with httpx==0.24.1 python -m
  pytest tests/ -q` in `backend/` (D/Makefile:782-793). Recorded: 1,243 passed in 17 s
  ([the release 3 review](../../plans/2026-12-15-no-fallbacks/feedback-release-3-review.md):14).
- **Frontend:** `node --test tests/*.mjs && yarn tsc --noEmit && yarn lint` (Makefile:783).
  Recorded: unit tests 509 passed in 2 s (same review :14). The page suite `yarn test:pages` took
  123 s on Ship 4 ([the ship 4 record](../../plans/2026-12-11-page-load-performance/ship4-record.md):79)
  and 308 s on a loaded machine ([project history](project-history.md), section 6).
- **Deploy rig:** `unittest discover` over `D/`, `RIG/smoke`, `RIG/verify` (Makefile:784-786).
  Recorded: 269 + 5 + 3 passed in 13 s (review :14). Among them: `test_ship_target.py`,
  `test_bucket_step.py`, `test_retirement.py`, `test_workflows.py`, `test_rig_documents.py`
  (DEPLOY.md: lens pointer, no removed target, no service-mirror setting, month's Sentry use;
  test_rig_documents.py:28-51).
- **Fallback guards:** B/tests/test_allowed_fallbacks.py, `SCOPE` at :36. Its scope:
  `backend/src/**/*.py`, `backend/main.py`, `RIG/deploy/*.py`, `RIG/smoke/**/*.py`,
  `RIG/verify/**/*.py`, two `backend/scripts` files (the root CLAUDE.md "Fallbacks").
  `PINNED = {"kept": 26, "baseline": 14, "unfixed": 0}` (:50). The root CLAUDE.md says no baseline
  entry is left, so the two disagree. frontend/tests/fallbacks.test.mjs `SCOPE` (:35-39).
  `test_documents.py` checks that the root CLAUDE.md lists exactly the union of the two scopes.
- **Documents tests,** B/tests/test_documents.py:
  (1) The root CLAUDE.md "Fallbacks" holds verbatim the firm rule, the review lens and the brief
  line. The tenet's outside-services paragraph holds verbatim. Both guards' globs appear as code
  spans, with `backend/src/settings.py`, `frontend/next.config.js` and both guard files
  (:21-63,94-108).
  (2) No document outside specs, plans and research promises a "fallback to the site API" or
  "API-served" (:111-121).
  (3) DEPLOY.md, DATA-REFRESH.md and backend/CLAUDE.md name only existing `make` targets and none
  of six removed ones (:134-159).
  (4) Eight operating documents (root, backend and frontend CLAUDE.md, DEPLOY.md, DATA-REFRESH.md,
  STAGING.md, BILLING.md, RIG.md) contain no "way back" wording. `statbotics-web-pp` appears only
  under "## 11. The decommissioning" (:175-207).
  (5) The root CLAUDE.md "### Checking that the mirror runs well" names the notes `run-slow`,
  `memory-high`, `store-retrying`, `collection-backlog`, `api-slow`, `health-check-noted`,
  `health-check-failed`, `match_order`, `MATCH ORDER <event> times_not_kept=<n>`, `store-silent`,
  `stale-index-recovered`, and the commands `make failure-check`, `make info`, `make sentry-open`,
  `make runs`, `make sentry-recent-logs` and `make api-latency`, plus "resolve" and "empty"
  (:223-261).
  (6) No document names `TBA_KEY` (:264-266).
- **The Dockerfile start line:** B/tests/test_startup.py reads the `CMD` (:57-60) and runs it with
  a stand-in and then the real gunicorn. It asserts `-k src.serving.Worker` (:314), the settings
  check before gunicorn (:92-137), and SIGTERM behaviour (:311-366). The line is
  `python3 -m src.settings --check server && exec gunicorn -w 1 -t 1200 -k src.serving.Worker --bind :$PORT main:app`
  (B/Dockerfile:26-28).
- **Others named as changing with a new host** ([the server as built](server-as-built.md),
  section 8): `test_settings.py`, `test_api_lines.py`, the 26 `fake_gcs` users,
  `test_state_reads.py`, `test_manifest_integrity.py`, `test_tba_cache.py`,
  `test_snapshot_format.py`, `test_trailing_cycle.py`, `test_refresh_cadence.py`,
  `test_trailing_gate.py`. Also the declared list's checks `test_rollover_rehearsal.py` and
  `test_declared_list.py` (the root CLAUDE.md, tenet).

## Zone settings read Wed 2026-12-16

Read that day through Cloudflare's API with the deploy token:

- The zone `popcornpenguins.com` is on the **Free** plan.
- Bot fight mode: **off**. Security level: **medium**. Browser cache TTL: **14,400 s**.
- Managed rulesets present: request sanitising, the managed firewall, and layer-7 attack
  protection.
- Requests to the prepared files' address (`data-statbotics.popcornpenguins.com`) since Wed 12-16
  00:00 UTC (Tue 12-15 16:00 PT), by cache status: miss 17,041; revalidated 4,469; expired 3,017.
  The answer was cut at five groups, so hits were not read.
- The deploy token read all of these. It was refused a cache purge and the cache rules: phase 5
  needs the permissions to purge the zone's cache and to edit its cache rules.
