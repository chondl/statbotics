# No fallbacks: details

Companion to [the no-fallbacks design](2026-12-11-no-fallbacks-design.md), which defines every
term used here. This file holds requirements as well as tables: the requirements the main
document cites by range are stated here in full, with the same numbers. Code facts are those
of `cph-staging` at `97927ba`.

## How failures are seen

### Sources and lateness

This table is the content of `backend/src/failures/sources.json`, and the only place sources
and thresholds are defined. `make schedule` creates or updates every scheduled job from it,
and the failure check reads it. Times are UTC, as Cloud Scheduler reads them.

| Source | Cloud Scheduler job | The work | Scheduled | Late when | A failure stays visible for |
|---|---|---|---|---|---|
| `tick` | `statbotics-update` | the gate tick; it also records "change seen" per season, repairs live copies that differ from the index, and renders the home files again from the last snapshot while the record holds a cycle's `write-failed` failure naming a home file | `*/5 * * * *`, route `/v3/site/update_curr_year`, deadline 1800 s | no tick finished for 15 min (three ticks) | 15 min |
| `cycle-current` | — | a current-season cycle, partial or full, with its health check results | when the tick records a change seen, or `chain_pending` is set | a change seen 20 min ago with no cycle finished since (two ticks, the longest full cycle of 6 min, and margin); or a run started 20 min ago and not finished | 1 h; an `event-failed` failure until that event renders |
| `cycle-trailing` | — | a trailing-season cycle while the window is open, with its health check results | when the tick's hourly trailing gate probe sees a change | as `cycle-current` | 1 h |
| `job-blob-collection` | `statbotics-gc` | the nightly blob collection | `30 4 * * *`, route `/v3/data/gc_blobs`, deadline 1800 s | no run finished for 26 h | 26 h |
| `job-tba-sweep` | `statbotics-tba-sweep` | the daily sweep | `30 5 * * *`, route `/v3/data/revalidate_tba`, deadline 1800 s | no run finished for 26 h | a failed season stays failing until that season next reprocesses successfully |
| `job-team-refresh` | `statbotics-refresh-teams` | the daily team refresh | `30 6 * * *`, route `/v3/data/refresh_teams`, deadline 1800 s | no run finished for 26 h | 26 h |
| `job-icon-update` | `statbotics-update-icons` | the daily icon update | `30 7 * * *`, route `/v3/data/update_icons`, deadline 1800 s | no run finished for 26 h | 26 h |
| `job-reprocess` | — | `make reprocess-year`, run by the operator; subject the season | not scheduled | never late | not counted: the operator's terminal shows the job's result; kept for `/info` |

`make schedule`, `make pause-cron` and `make resume-cron` take the job names from this table.
A source with no object yet is late by its rule counted from `failures/_started.json`'s time.

Every route a scheduled job calls is on the server's `run.app` address, not a Cloudflare
address, so a long run is not cut off at the edge.

### Kinds

A failure or note carries one kind from this list. The failure check's reasons (`late`,
`failed`, `not-finished`, `record-unreadable`) are a separate list,
computed by the check.

| Kind | Meaning | A failure or a note |
|---|---|---|
| `read-failed` | a read the run needs failed (after retries where choice A retries) | failure |
| `write-failed` | an upload or write failed | failure |
| `render-failed` | a file could not be rendered from data that was read | failure |
| `event-failed` | one event's file could not be rendered; the event is confined (F1.9) | failure |
| `snapshot-unreadable` | the snapshot's download failed | failure |
| `snapshot-absent`, `snapshot-refused` | no snapshot, or one this code refuses; the gate starts a full cycle, whose own lateness shows if it never finishes | note |
| `live-copy-behind` | a live copy differs from the index; counted once it is 15 min old | failure |
| `health-check-failed` | a health check fails; the subject is the season, the check's name is in the log | failure |
| `tba-rejected` | TBA answered 401 or 403 | failure |
| `tba-unreadable` | TBA answered something else the code cannot read (F2.3); clears with the next readable answer for that event, or 48 h after its end | failure |
| `tba-unavailable` | TBA answered 5xx, timed out or did not answer | note, dropped after 7 days |
| `tba-limited` | TBA answered 429 | note, dropped after 7 days |
| `evidence-refused` | an unreadable answer was not kept as evidence (not JSON, or over 1 MB) | note |

### Writing the record

- Each source has its own object, `failures/{source}.json`, in Google's storage bucket
  `statbotics-staging-site`. `failures/pause.json` is the pause window. `failures/_started.json`
  says when the record began; `failure_check.py --init`, run by the seeing ship's `make ship`,
  writes it if absent and nothing else creates it; an absent or unreadable one is
  `record-unreadable`.
- A run gathers its failures and notes in memory and writes its source's object once at its
  end, and once at its start if its runs are long (cycles and jobs). No object is written more
  than once a second, Google's documented limit for one object.
- Any source can have two writers at once: the server runs up to two instances, the pipeline
  lock holds within one process only, and during a roll the old revision may finish a run. Each
  write is conditional on the object's generation; a writer that loses re-reads the object and
  re-applies only its own change (its run's start or end, its failures and notes keyed by kind
  and subject), up to five times, at least a second apart. If it still loses, its run fails and
  its source turns late. Overlapping runs of one source read as the last start and the last
  finish.
- A run whose record write fails fails: its route answers 5xx, and the full error is in the
  log. If the run had already failed, its own error stays the reported cause.
- Each source's object also keeps, per kind, a running count of failures and notes and the time
  the count began, never dropped; choice A's decision reads it through `/info` and
  `make failure-check`.
- The failure check takes a `since` time: a failure first recorded before it, or a source
  already late before it, is reported as standing and does not make the answer 503. `make ship`
  passes its own start time; the scheduled watcher passes none.

### The snapshot's three states (F4.6, in the seeing ship)

"Full cycle" means the gate starts a full cycle of that season, as `make reprocess-curr-year`
does; today a refused current-season snapshot makes every tick skip until an operator runs it.
During the full cycle (4 to 6 minutes, with the trailing season's after it while its window is
open, both holding the pipeline lock) pages show the last published data.

| State | The gate, current season | A partial current-season cycle | The gate, trailing season | The team refresh |
|---|---|---|---|---|
| absent | notes `snapshot-absent`, starts a full cycle | does not run; the full cycle replaces it | full trailing cycle [D8] | fails, recorded; the next day's run repeats it |
| unreadable (the download failed) | the tick fails, recorded; the next tick tries again | fails, recorded | the tick fails, recorded | fails, recorded |
| refused (format, schema or model fingerprint) | notes `snapshot-refused`, starts a full cycle | does not run | full trailing cycle [D8] | fails, recorded |

## What the previous release meets

Going back one release (F12.2) ships the previous release's code over the state the new
release wrote. For each kind of state, what the previous release does with it, from the code.
A row that says "cannot" is a change that must ship in two releases (F12.3).

| State | What the previous release does with the newer state |
|---|---|
| Prepared files in Cloudflare R2 and Google's storage | Reads them; JSON readers ignore keys they do not know. A removed or renamed key, or a changed meaning, it cannot read |
| `manifest.json` (the pipeline's index) | Reads it and carries keys it does not know through its writes untouched (`Manifest.extra`) |
| The index in Cloudflare R2 (`manifest.bin`) | Rebuilt from `manifest.json` at its next write, with the fixed set of keys the previous release knows; a new key there ships after its reader |
| The snapshot | From the seeing ship on, refuses one of another schema or model fingerprint and runs a full current-season cycle (4 to 6 min) and a full trailing cycle (464 s on Fri 12-11) while the trailing window is open; pages show the last published data for about 12 to 14 minutes. Going back to code before the seeing ship over such a change stalls the current season until `make reprocess-curr-year`; that is why F4.6 ships first |
| Parquet tables | Reads them by column name with `union_by_name`, so added columns are harmless; a removed column it cannot read |
| The failure record | Reads sources and kinds it knows and ignores others; a changed object shape it cannot read (`record-unreadable`). Going back over the seeing ship removes the failure check's route, so choice B's uptime check fails and mails until the seeing ship is shipped again; shipping forward after a longer stay back, daily sources read as late until their next run |
| The icon files | The release before the failing ship reads Google's copies, which stay until the release after it (F3.6) |
| The live-copy record (`live/_record.bin`) | Reads its `copies`; a changed shape it cannot read |
| The TBA cache archives | Reads them; one it cannot read it ignores and runs cold, about 2 minutes of fetching (D6) |
| `builds.json` and the build archive | Its `site_static.py` reads the same fields and keeps the new `commit` and `live_at` it does not know |
| The browser store | Earlier builds read only their own `v7_` entries; a new key prefix leaves old entries alone |
| Edge and browser caches | Browsers keep the new release's HTML up to 4 hours and run its scripts, which stay served as a retained build; those scripts read data the previous release writes, so the rule applies to them too |
| Cloud Scheduler jobs, service settings, secrets, Cloudflare routes and Workers other than the site, the uptime check | Untouched by a ship. A job or setting the previous release cannot use is changed only one release after the code that stops needing it |
| Deleted infrastructure | Cannot be brought back; the decommissioning waits a release (F3.4) |

## The way back: what goes and what stays

| Piece | Goes or stays | Why |
|---|---|---|
| Cloud Run service `statbotics-web-pp` and its five images in Artifact Registry | go (operator, after the one-address ship) | it is the way back; nothing else runs them |
| `frontend/Dockerfile`, the `start` script in `frontend/package.json` | go (U8) | they build or run only the old frontend |
| Makefile `site-route-back`, `site-route`, `build-web`, `deploy-web`, `WEB_SERVICE`, `IMAGE_WEB`, and its comments about a frontend image | go (U8) | only the way back uses them |
| `site_route.py point` | goes (U8) | only `site-route` and `site-route-back` call it; `show` stays |
| `deploy.sh`: `step_frontend`, `build_web_image` and its call in `step_images`, `step_frontend` in `all`, `WEB_SERVICE`, `IMAGE_WEB`, `WEB_MEMORY`, `WEB_CPU`, the web service lookup, and the site's address in `deploy_cf_target`'s records, routes and proxy map | go (U8) | they build, deploy, look up or route to the old service; `deploy_cf_target` also posts the site's route to the proxy, which would break the site once the map lacks it. Every remaining Cloudflare call checks its answer |
| The proxy Worker's live map entry for the site's address | goes (operator, `deploy.sh proxy`, added by U8) | one checked upload of the proxy script, nothing else; `dns-pp` stays a setup step, since it creates records and routes that already exist |
| `artifact-cleanup-policy.json`'s rule for `statbotics-web` | goes (U8; live after the operator's `make cleanup-policy`) | no such image remains |
| The way back in `DEPLOY.md` (opening, §1, §2, §7, §9, §10), `DATA-REFRESH.md`, `STAGING.md`, `BILLING.md`, and the root (the way back and the ping, lines 25-26 and 38), backend (line 9, "Router Structure", the icon descriptions) and frontend `CLAUDE.md`, and `icons.py`'s docstring | goes (U8) | they describe a service that no longer exists, or Google's copies of the icon files |
| `make mirror-env`, `make mirror-copy`, `deploy.sh backend-r2`, `backend/scripts/copy_gcs_to_r2.py` and its test | go (U6, under F5.6) | tools for turning the R2 mirror on, which F5.6 ends; `mirror-copy` would also copy Google's stale icon files over newer R2 ones |
| Unversioned copies of current-season files in Google's storage [C6] | goes under choice E option 2 (U8); stays under option 1 | read by the old frontend, by `make smoke` and `verify/trailing.py` (both moved to the index), and possibly by outside readers through the blob addresses |
| The rule that Google's layout stays readable by the old frontend [C8] | goes (U8, in `backend/CLAUDE.md`) | the layout stays as the pipeline's store, with no promise to the old frontend |
| The ping route [C9] | goes (U8) | only the old frontend calls it; `test_ping.py` keeps its tests of the gate and loses those of the route |
| Ten page routes and the site router's root [C10] | go (U8) | read by the old frontend and by `make smoke`, `verify/trailing.py`, `verify/capture_baseline.py` and `verify/compare_verification.py`; the first two move to the index and the public API (and `trailing.py`'s fallback to the site API goes: a miss fails), the last two are deleted |
| Icon files `icons/{year}/{start}` in Google's storage [C7] | go (operator, decommissioning step 7, one release after the switch) | their one home becomes the R2 copies; the release before the switch reads these |
| Their copies in Cloudflare R2, `icons/{year}/{start}.bin` | stay, kept for good, written and read only there | the pipeline reads them for a team's earlier icon (`avatars.py`), for seasons before 2018, and to build icon sheets (`icons.py`); check-prepared checks every season's 11; earlier site builds read them |
| `team_to_events` [C15] | goes (U8) at the first ship at which `builds.json` retains no build older than `DEIkw-IAEQy8sVABxMlKz` | read only by site builds before it |
| The two filtered server routes | stay | the tenet's two exceptions |
| The renderers in `backend/src/site/` | stay | the pipeline writes prepared files with them |
| The full `manifest.json` | stays | the pipeline's own index |
| `statbotics-proxy`, `statbotics-blob-proxy`, the blob addresses, the legacy aliases [C12] | stay | the API's address, and outside readers |
| Domain mappings, scheduled jobs, secrets for the old service | none exist (read Sat 12-12); the operator confirms before deleting | |

## Requirements stated here

### F2. TBA's answers

- **F2.4** A district TBA names that the code does not know fails a health check naming it
  [M17].
- **F2.5** An unreadable TBA answer is kept as an evidence object,
  `evidence/tba/{date in UTC}/{path}.{sha256 of body, first 12}.json`, one per distinct body per
  path per day: the answer's status, body, and its `content-type`, `etag`, `date` and
  `cache-control` headers, never the request's headers. A body that is not JSON or is over 1 MB
  is not kept, and a note says so. The nightly blob collection deletes evidence once its season
  has closed. The TBA cache archives, which keep every answer's body and etag per season, remain
  the record of what TBA said in normal use.

### F4. Failures recorded where something looks

- **F4.6** `read_snapshot` returns one of three states, and each caller acts as the table above
  says [M24]. The message names no database.
- **F4.7** The checks fail on what they cannot judge. check-prepared counts an event with
  unreadable dates as a miss [M30] and has no default epoch [M25]. The ship check's Worker rule
  reads Cloudflare's configuration, not invocation counts: no Worker route on the site's or the
  data address's host names other than the site's own, and no script on the site's Worker; its
  browser already fails on any request to the server [M31]. Its fixed 90 s wait goes.
- **F4.8** check-prepared also covers `teams/all`, `events/all`, a settled event's file,
  `team/{n}/{year}`, Noteworthy, Upcoming and the home files. Presence for every listed entity
  is read from the index and the team part files, with no request per entity, plus a sample of
  20 files read whole (about 30 requests more, believed).
- **F4.9** Every pipeline route runs off the server's event loop, so the server answers while
  any pipeline runs, and the nightly blob collection finishes [M13].
- **F4.10** `make schedule` creates or updates all five scheduled jobs from the sources table,
  each on the server's `run.app` address with a deadline of 1800 s.
- **F4.1's rig part**: `make failure-check` runs `failure_check.py` (standard library), which
  calls the failure check with three tries and prints its answer, counts included. `make
  pause-cron` pauses the five jobs and writes the pause window (six hours, or `HOURS=n`); `make
  resume-cron` resumes them and deletes it. `make reprocess-year` writes a one-hour window and,
  on every exit including failure, resumes the jobs and deletes it.
- **F4.11** (choice B option 2) `make failure-alert ADDRESS=…` creates a Cloud Monitoring uptime
  check on `GET /v3/data/failures` at the server's `run.app` address, every five minutes from the
  USA region (three checkers), timeout 60 s, an email channel to the address given on the
  command line, and an alert after two failed checks in a row. The address is never written to
  a file.
- **F4.12** (choice B option 3) `make failure-log-alert ADDRESS=…` creates a log-based metric on
  the failure check's 503 answers, the same channel, and an alert on the metric.

### F5. Settings

- **F5.1** `PROD` must be exactly `True` or `False`; unset or anything else refuses. When it is
  `True`, every setting the service must hold is read through `backend/src/settings.py`, which
  raises naming it: `GCS_BUCKET`, `TBA_AUTH_KEY`, the four `R2_*` settings, and `BACKEND_URL` on
  the server. `RELEASE_COMMIT` is set on the server by the roll itself, so the server requires
  it at start but the live service is not checked for it before the roll; the reprocess job
  does not need it. Tunables (`DUCKDB_SYNC_TTL`, `TBA_CACHE_DIR`,
  `REFRESH_TBA`, and under choice A option 2 `PUBLISH_READ_RETRY_S`) are read through the same
  file, with their defaults listed there.
- **F5.2** The start command checks the settings with the standard library before gunicorn
  starts, so a revision missing one exits before it listens.
- **F5.3** `make ship` reads the live service's setting names (read-only) before it rolls, and
  refuses to roll when one the service must hold is missing. The reprocess job's creation gives
  every required setting; a test compares it with the helper's list.
- **F5.4** The site's export refuses to build without `PROD`, `BACKEND_URL`, `BUCKET_URL` and
  `RELEASE_COMMIT`; `constants.tsx` has no production defaults.
- **F5.5** As stated in the main document.
- **F5.6** Production has no mode with the R2 mirror off, and the parts built for it go:
  `mirror_mode()`'s `"off"` and the `if backend is None` returns in `site_store.py`,
  `require_service_mirror_mode` and `SERVICE_R2_MIRROR`, the Makefile's `job-mirror-check` and
  its branch in `reprocess-year`, `r2_ready` and `backend-r2` in `deploy.sh`, `make mirror-env`,
  `make mirror-copy`, `backend/scripts/copy_gcs_to_r2.py` and its test, `/info` `R2_MIRROR`.
  The service's `SERVICE_R2_MIRROR` setting, if any, is removed only one release later.
- **F5.7** The old `/info` flags (`SEED_INCOMPLETE`, `PUBLISH_SKIPPED`, `PARTIAL_SKIPPED`,
  `HOME_FILES_ERROR`, `LIVE_COPIES_ERROR`, `INVARIANTS`) and the module globals behind them go in
  the seeing ship, with the record that replaces them; `backend/CLAUDE.md` and
  `DATA-REFRESH.md` point to the failure check instead.

### F8. Shims

- **F8.1** A read of every event file of every season confirms each carries `display_name`,
  `alliances` and `pre_elim`; any season that does not is reprocessed; then the readers for
  files without them go [C1 to C3].
- **F8.2** The deletion of old `v6_` store entries goes at the one-address ship [C4].
- **F8.3** A read confirms the live seasons' snapshots are in the current format, and every
  season's tables carry `ca_half` (any that do not are reprocessed); then the JSON snapshot
  reader [C5] and the no-rows answer for old tables [C14] go.

### F9. Documents

- **F9.1** No document or comment promises a fallback the code lacks: the comment above
  `HIST_EPOCH` in `backend/src/constants.py`, and `backend/CLAUDE.md` on a global epoch bump,
  under "GCS / Deployment", and under "TBA API" (it names `TBA_KEY`; the code reads
  `TBA_AUTH_KEY`).

### F11. Before the seeing ship

- **F11.2** The nightly blob collection's fix (F4.9) is in the seeing ship.
- **F11.3** The scheduled jobs are corrected (F4.10) and running before it.
- **F11.4** The coordinator runs the ship check and check-prepared read-only against production
  as the ship will (the failure check's route does not exist yet). Every condition they report is fixed by this work before the ship; only one whose fix
  needs the owner is added to the main document's "Not fixed by this work and why".

### F12. Releases, the rig's part

- `make ship` reads the commit once (`git rev-parse HEAD`) and runs, in order: the image build,
  the export (with the commit), `$(WRANGLER) --version` (which fetches the upload tool), then the
  roll (`gcloud run services update … --image … --update-env-vars RELEASE_COMMIT=<commit>`, which
  keeps every other setting) and the upload; it prints the time from its start to the upload's
  end. Its second part runs the ship check, check-prepared and `failure_check.py --since <start>`.
- `site_static.py shipped`, which already runs when the upload ends, writes `commit` and
  `live_at` into the build's `builds.json` entry.
- The ship check gains one line: `/info` and a page name the commit just shipped. Every rig
  script that reads the data address sends its own user agent: the address refuses Python's
  default one (seen Sat 12-12).

## Every audit item and what happens to it

"Fixed" means the cause is fixed and the fallback is gone; "removed" means a shim is deleted;
"kept" means a designed degradation stays on the allowed-fallbacks list. **A** and **E** mark
rows that depend on that choice.

### Masks a defect (32)

| Item | Disposition | Requirement |
|---|---|---|
| M1 teams list read best-effort | Fixed: the branch is removed | F1.2 |
| M2 `events/all` read fails, file skipped | Fixed: choice **A** | F1.1 |
| M3 team pages skipped, snapshot still written | Fixed: season data, choice **A**; published by a later cycle | F1.1, F1.3 |
| M4 Noteworthy or Upcoming read fails | Fixed: rendered from the cycle's objects | F1.8 |
| M5 `GCS_BUCKET` defaults to upstream's bucket | Fixed: required; `PROD` has no default | F5.1 |
| M6 `BACKEND_URL` defaults to upstream's API | Fixed: required on the server | F5.1 |
| M7 TBA key written in the source | Fixed: required; the key leaves the source, treated as public | F5.1, F5.5 |
| M8 R2 settings missing turn the mirror off | Fixed: required; the "off" mode's parts go | F5.1, F5.6 |
| M9 live-copy sync failure only in `/info` | Fixed: a failure after 15 min | F1.5 |
| M10 season part or top-100 live copy read through the index | Fixed: one address | F7.1 |
| M11 trailing or chain gate probe failure answers 200 | Fixed: the tick fails and records | F4.5 |
| M12 sweep reprocess failure answers 200 | Fixed: answers an error; the season stays failing until it reprocesses | F4.5 |
| M13 nightly blob collection killed every night | Fixed: off the event loop, finishes | F4.9 |
| M14 offseason quality filter drops an event on any exception | Fixed: outage or 429 keeps the previous inclusion; 401 and 403 fail; "no such thing" is not viable; an unreadable match is not counted and is a failure | F2.1 to F2.3, F2.5 |
| M15 viability probe exception reads as "not viable" | Fixed: outage leaves it unjudged; unreadable is a failure | F2.1, F2.3 |
| M16 unreadable ranking row dropped silently | Fixed: a failure; an outage keeps the stored ranks | F2.1, F2.3 |
| M17 unknown district becomes none | Fixed: a health check names it | F2.4 |
| M18 DuckDB keeps old tables when its index cannot be read | Fixed: the read fails | F1.7 |
| M19 no Parquet file matches: no rows | Fixed: an error for a season with tables | F1.7 |
| M20 last season's top teams or champions unreadable | Fixed: a follow-on file; recorded, and the next tick renders it again | F1.1, F1.5 |
| M21 home files write failure only in `/info` | Fixed: as M20 | F1.1, F1.5 |
| M22 partial seed read keeps what it read | Fixed: fails the cycle | F1.7 |
| M23 prune skipped | Fixed: season data, choice **A** | F1.1 |
| M24 snapshot download error reads as "no snapshot" | Fixed: three states | F4.6 |
| M25 index without `hist_epoch` uses epoch 1 | Fixed: status line; a miss in check-prepared | F6.2, F4.7 |
| M26 missing windows read as fresh | Fixed: missing data for the live seasons' files; bad dates fail a health check | F6.3 |
| M27 invalid time zone uses the UTC date | **Not fixed**: the zone comes from TBA; a health check names the event, and an entry in the event correction table replaces the zone | F6.4 |
| M28 missing list becomes `[]` | Fixed: status line | F6.1 |
| M29 past season's icon update failure only logged | Fixed: recorded; a follow-on file | F1.1 |
| M30 check-prepared skips unreadable dates | Fixed: a miss | F4.7 |
| M31 Worker counts printed for a person | Fixed: a configuration rule | F4.7 |
| M32 listed teams without `team/{n}` | Fixed before this work | — |

### Designed degradations (14, all kept)

| Item | Reason kept, or requirement |
|---|---|
| D1 stored copy of any age served offline | Kept, made visible (F10.1) |
| D2 an event's live address answers 404: read through the index | A settled event has no live copy (plan D18) |
| D3 icon sheet unreadable: placeholder tiles | A team without an icon is normal; check-prepared checks every sheet |
| D4 failed read kept 30 s | The status line shows meanwhile |
| D5 refused avatar uses the latest earlier icon | Kept, tested (F10.2) |
| D6 TBA cache archive unreadable: run cold | A cache is an optimisation; tested |
| D7 unreadable alliance answer keeps the stored list | TBA's partial lists during selection, seen; tested |
| D8 trailing snapshot absent or refused: full trailing cycle | An unreadable one now fails the tick (F4.6) |
| D9 server fails on a filtered tab: `missing` | The status line shows |
| D10 no visitor place on the home page | A nicety of one page |
| D11 localStorage blocked: defaults | Private browsing; only follows and settings |
| D12 earlier build's script file served 7 days | Pages loaded from it keep working; the ship check fails when one is missing |
| D13 chained re-render call times out | `chain_pending` counts as a change seen, so a lost chain is late |
| D14 `make reprocess-curr-year` ignores the edge's 524 | The cycle continues and is recorded under `cycle-current` |

### Change-over shims (15)

| Item | Disposition | Requirement |
|---|---|---|
| C1 to C3 event files without `display_name`, `alliances`, `pre_elim` | Removed after every season is confirmed | F8.1 |
| C4 deleting `v6_` store entries | Removed at the one-address ship | F8.2 |
| C5 JSON snapshot reader | Removed after confirmation | F8.3 |
| C6 unversioned copies in Google's storage | Removed under choice **E** option 2; kept under option 1 | F3.1 |
| C7 data-URI icon files | No longer a shim: the pipeline's own icon store, moved to R2 for good; Google's copies removed | F3.5, F3.6 |
| C8 Google's layout kept for the old frontend | Removed: the promise ends | F3.1 |
| C9 read-triggered ping route | Removed | F3.1 |
| C10 server page routes | Removed: ten page routes and the router's root | F3.1, F3.2 |
| C11 the way back | Retired and decommissioned | F3.1, F3.4 |
| C12 legacy domains and aliases | **Not fixed**: permanent, for API clients | F3.2 |
| C13 `/apikey` redirect | **Not fixed**: permanent, an old link | — |
| C14 Parquet before `ca_half` answers no rows | Removed after confirmation | F8.3 |
| C15 `team_to_events` for older builds | Removed when no retained build reads it | F3.3 |

Tally: fixed or removed, 30 masking items and 13 shims, 43 in all (42 under choice E option 1);
fixed before this work, M32; kept, the 14 designed degradations; not fixed, M27, C12 and C13
(and C6 under option 1). 43 + 1 + 14 + 3 = 61.

## New entities and identifiers

| Entity | Where | Grammar | Owner |
|---|---|---|---|
| A release's commit in `builds.json` | the build's existing entry gains `commit` (40 hex characters) and `live_at` (UTC time), written when the upload ends | | U6 (`site_static.py`) |
| Release commit on a page and the server | `meta name="statbotics-release"`, the footer, `/info` `RELEASE_COMMIT` | full commit; the footer shows 12 characters | U5, U1 |
| Failure record | `failures/{source}.json`, `failures/pause.json`, `failures/_started.json` in the same bucket | `source` from `sources.json`; kinds from the kinds table; subjects match a prepared file's path, an event key (`\d{4}[a-z0-9]+`) or a season year | U1 |
| Sources table | `backend/src/failures/sources.json` | as the sources table | U1 |
| Evidence object | `evidence/tba/{date}/{path}.{body hash}.json` in the same bucket | F2.5 | U3 |
| Allowed-fallbacks list | `backend/tests/data/allowed_fallbacks.json`, its counts pinned in the two fallback guards | `kept` and, until round 3, `baseline` entries (below) | U7 |
| Declared list's `for_each` | `backend/tests/data/prepared_files.json` | `"listed_team"` or `"listed_event"` | U7 |
| Settings helper | `backend/src/settings.py` | below | U4 |
| Make targets | `failure-check`, and `failure-alert` or `failure-log-alert` (choice B) | | U6 |

## The fallback guards: counts, shapes and rounds

Python counts at `8f67bc0` by syntax tree (the backend and the rig are unchanged by `97927ba`);
frontend counts at `97927ba` by text, which adds 1,734 lines under `frontend/` (the new read
paths in `frontend/src/api/core/intent.ts` and `pageReads.ts`, whose one handler,
`.catch(fault)`, is counted):

| What a fallback guard flags | Count | In scope |
|---|---|---|
| Python handlers with no `raise`: `backend/src` 58, `backend/main.py` 2, `rig/deploy/*.py` 10 | 70 | yes |
| The same in `rig/smoke/` and `rig/verify/` | not counted | yes |
| The same in `backend/scripts` | 2 | `make_location_tables.py` yes (run weekly); the rest no, one-off operator scripts |
| `catch` blocks (37 by text; 44 by syntax tree at `8f67bc0`) and `.catch(` handlers (12) in `frontend/src` | about 50 to 56 | yes |
| `?? []`, `\|\| []`, `?? {}`, `\|\| {}` and ternaries to an empty value in `frontend/src/api/**` | 6 | yes |
| The same in the rest of `frontend/src` | 46 | no: components get data only through `frontend/src/api/**`, which ends in data or `missing`, so a default there is display |
| Environment reads with a default, outside `backend/src/settings.py` and `frontend/next.config.js` | about 10 | yes |

About 140 sites are in scope. From reading all 70 Python handlers and about 25 frontend ones,
the expected split is about 35 innocent, 28 masking and 7 designed degradations in Python, and
about 37 innocent, 3 masking (M27's, kept as the one exception) and 15 designed degradations
in the frontend: estimates from that sample.

Shapes allowed, each with a sample test: a named not-found exception turned into an absent
value; an HTTP error turned into its status in a rig check script; a bounded retry that raises
after its last try. Shapes no text rule can see: a plain branch (`if team_obj is None:
continue`), `.get(key, default)`, a raise on one branch only, a `return` in `finally`,
`contextlib.suppress`, `.then(ok, () => [])`, `Promise.allSettled`, a catching wrapper whose
callers use its `None`, `|| true` or `2>/dev/null` in a Makefile or script, and anything
assembled at run time; G2 and G5 cover those. The guards' globs and shapes are pinned by
`test_documents.py`.

The list's entries: `kept` (`file`, `function`, `snippet`, `kind`, `condition`, `visible`,
`test`, `decided_in`) and, until round 3, `baseline` (`file`, `function`, `snippet`, `kind`).

| Round | Ships with | End state |
|---|---|---|
| 1 | the seeing ship | Both fallback guards pass; every site is kept or baseline; counts pinned |
| 2 | the failing ship | No baseline entry left in `backend/src/google`, `backend/src/data`, `backend/src/site`, `backend/src/db_duckdb`, `backend/main.py` or `frontend/src/api` |
| 3 | the one-address ship | No baseline entry left anywhere |

G2's awkward cases in the rehearsal: an inactive team, a second robot (604B), a team in the
last range (10500), an offseason event, an event with no matches, a season with no events
(2021).

## Interfaces between units

Fixed by the coordinator's first step, in code with bodies raising "not built".

```python
# backend/src/failures/__init__.py
SOURCES: dict[str, Source]                     # loaded from sources.json
def run(source: str, *, long: bool = False) -> ContextManager[Run]
class Run:
    def fail(self, kind: str, subject: str | None = None) -> None   # counts
    def note(self, kind: str, subject: str | None = None) -> None   # never counts
def change_seen(season: int) -> None           # the tick, written to its own object
def verdict(now: datetime, since: datetime | None = None) -> Verdict   # never raises
class RecordUnwritable(Exception): ...         # raised at a run's end when its write fails

# backend/src/settings.py (standard library only)
def mode() -> Literal["production", "local"]   # from PROD, exactly True or False
def required(name: str) -> str                 # raises MissingSetting(name) in production
def tunable(name: str) -> str                  # its default is listed in this file
# python3 -m src.settings --check server|job   exits 1, naming what is missing
# python3 -m src.settings --list service|job   prints the names the service or job must hold
```

`GET /v3/data/failures?since=<ISO time>` answers as `verdict`. `failure_check.py --since T`
exits non-zero when the answer fails for this release; `failure_check.py --init` writes
`_started.json` if absent.

## Outside systems: what was seen and the fakes

| System | Fake in the tests | Seen | Believed | Recorded in real use |
|---|---|---|---|---|
| Cloudflare R2 | `FakeMirror` in `site_store.py`, with `before_put` hooks | `If-Match` and `If-None-Match` answer 412 and write nothing; a 404 is cached 3 minutes per edge location and sent to browsers `max-age=14400` (both Fri 12-11, [the page-load ship record](../plans/2026-12-11-page-load-performance/ship1-record.md)); one lifecycle rule, Cloudflare's default multipart abort, no bucket lock, no versioning; the data address refuses Python's default user agent with 403 (Sat 12-12) | the shape of a timeout or 5xx error; deletes take effect at once | write and live-copy failures, by kind |
| Google's storage | `backend/tests/fake_gcs.py`: generations, `if_generation_match`, `NotFound`, hooks; gains a throttling fault | objects publicly readable, uniform access, 7-day soft delete (Fri 12-11) | generation preconditions as documented; one write per second per object, as documented | read and write failures; release entries |
| TBA | `backend/tests/fake_tba.py`, with its own seen-or-believed table | `null` alliances, partial lists, all at once (2026isios, Tue 12-08) | other odd shapes; 401, 403 and 429 as TBA documents them | the TBA cache archives (every answer); evidence objects for unreadable answers |
| Cloud Run | none; tests call routes through FastAPI's test client, run the settings step with the standard library, and replace the gate's call with a stand-in that can fail or hang | the start-up probe passes about 1 s after start, before the app is imported (13 to 51 s); a synchronous route holds the instance until gunicorn kills the worker after about 700 s ([API start-up check](../plans/2026-12-11-page-load-performance/api-startup-check.md)); TCP start-up probe, at most 2 instances (Sat 12-12) | a revision whose container exits before listening never serves (Cloud Run's documentation); if wrong, F5.3 still stops the roll | revision logs |
| Cloud Build, Docker Hub, PyPI, npm | none | every build pulls the base image and installs every package (ship 3's build log) | a rebuild of an earlier commit gives the same server and site while its base image and packages are unchanged (F12.3's pull-request note covers the rest) | each release's ship time |
| Cloud Scheduler | none; tests assert each route's status code | five jobs, no retries; the blob collection's deadline 180 s; two jobs aimed at the legacy Cloudflare alias; one at an older address; all five paused at one moment on Fri 12-11 | — | not watched; the record's run times stand in |
| Cloud Monitoring | none | — | an uptime check from the USA region uses three checkers; uptime alerting stays uncharged after Sep 1 2027 | the uptime check's history |
| Cloudflare hosting | the page suite's local servers; `test_ship_check.py`, `test_site_static.py` with fake commands | carried build files answer after the next ship; browsers told `max-age=14400`; the proxy Worker's live map still names the old service (Sat 12-12) | 20,000 files per version on the free plan; the export has 168 | the ship check's output |
| GitHub | none | no Actions secrets; Actions may not create pull requests; `cph-staging` unprotected, with no required checks or rulesets, so a merge takes seconds; the location workflow `active` (Sat 12-12) | a failed scheduled run mails whoever last changed its schedule; scheduled workflows stop after 60 days without activity | — |

## Verification

Commands: "backend" is `make test-backend`, "frontend" `make test-frontend`, "rig"
`make test-deploy`, "pages" `make test-pages`. Test names are those the build gives the new
tests.

| Requirement | Test | Command |
|---|---|---|
| F1.1, F1.6 | `test_rollover_rehearsal.py` "each publish step's failure follows its file group's rule and is recorded" | backend |
| F1.2 | `test_publish_failures.py` "a publish without the teams list is an error" | backend |
| F1.3 | `test_team_blob_gate.py` "a team page skipped by a failed read is rendered by the next cycle" | backend |
| F1.4 | `test_rollover_rehearsal.py` "a failed cycle writes no snapshot, and the next tick sees the change again"; "the snapshot is the last write" | backend |
| F1.5 | `test_live_copies.py` "a differing live copy is repaired at the tick and is a failure after 15 minutes"; `test_home_files.py` "after a failed home write the next tick renders the home files from the last snapshot" | backend |
| F1.7 | `test_publish_failures.py` "a partial seed read fails the cycle"; `test_duckdb_sync.py` "a failed index read fails the read"; "a season with tables and no file is an error" | backend |
| F1.8 | `test_noteworthy_render.py` "the current season's Noteworthy and Upcoming files come from the cycle's objects" | backend |
| F1.9 | `test_rollover_rehearsal.py` "one event that cannot render keeps its old file; every other event publishes" | backend |
| F2.1, F2.2 | `test_offseason_ingest.py` "an outage or a 429 keeps the previous inclusion and is a note"; "a 404 or an empty list is not viable"; `test_tba_sweep.py` "an outage leaves the viability probe without a result"; `test_tba_fetch.py` "an outage keeps the stored rankings" | backend |
| F2.3 | `test_tba_fetch.py` "a 401 or 403 is `tba-rejected`"; "an unidentifiable ranking row is a failure"; `test_offseason_ingest.py` "an unparseable match is not counted and is a failure"; "the failure clears with a readable answer or 48 hours after the event" | backend |
| F2.4, F6.3, F6.4 | `test_invariants.py` "an unknown district, an event without valid dates and an invalid time zone each fail" | backend |
| F2.5 | `test_tba_evidence.py` "one object per distinct body per path per day, with four headers, never the request's"; "a body not JSON or over 1 MB is refused with a note"; "the blob collection deletes evidence of a closed season" | backend |
| F3.1 | `test_info_and_api_page.py` "the site router serves only the two filtered routes"; `test_ping.py` "the ping route answers 404; the gate's tests still pass"; `test_rollover_rehearsal.py` "no unversioned copy is written" (choice E option 2); `test_documents.py` "no document describes the way back or keeps Google's layout for it"; `test_ship_target.py` "no target or `deploy.sh` step names the old service, and every Cloudflare call checks its answer"; `rig/smoke/test_smoke.py` "smoke reads through the index and the public API"; `rig/verify/test_trailing.py` "a miss at the data address fails, with no second address" (`make test-deploy` discovers the whole of `docs/superpowers/rig/`) | backend, rig |
| F3.2 | `test_info_and_api_page.py` "the two filtered routes answer" | backend |
| F3.3 | the coordinator's read of `builds.json` before the removal merges, recorded in the build record | — |
| F5.6, F5.7 | `test_ship_target.py` "no mirror target or step remains"; `test_info_and_api_page.py` "`/info` has none of the old flags" | rig, backend |
| F3.5 | `test_team_icons.py` "icon files are read and written in R2 only; an earlier season's are read for a team without an avatar"; `test_icon_sheets.py` "sheets are built from the R2 icon files"; `test_gc.py` "the blob collection deletes nothing under `icons/`"; `test_check_prepared.py` "a season without its 11 icon files is a miss" | backend, rig |
| F3.6 | the move's three checks, run by the coordinator and the operator, recorded in the build record | — |
| F3.4 | operator steps, each checked by its expected answer; recorded in the build record | — |
| F4.1 | `test_failures.py` "a killed run reads as not finished"; "a change seen with no finished cycle is late"; "an unreadable record, or an absent `_started.json`, is failing"; "a record write that fails fails the run"; "a lost race re-applies the run's own change, then fails"; "two instances writing one source keep both changes"; "a failure stays visible for its window after a success"; "a failure or lateness before `since` is standing"; "a pause window holds lateness until its end; an expired one is ignored"; "counts survive the end of a failure's window"; `test_ship_target.py` "`pause-cron` and `resume-cron` pause and resume the jobs and write and delete the window; `reprocess-year` resumes them on failure" | backend, rig |
| F4.2 | `test_failures.py` "a trailing cycle's health check results leave the current season's in place" | backend |
| F4.3 | `test_failures.py` "a failing fake whose error holds a Cloudflare R2 host and the TBA key writes neither to the record or the answer" | backend |
| F4.4 | `test_failure_check.py` "a failure for this release exits non-zero; a standing one is printed and does not"; "`--init` writes `_started.json` only if absent"; "it sends its own user agent" | rig |
| F4.5 | `test_refresh_cadence.py` "a tick whose gate probe or sync failed answers 5xx"; `test_tba_sweep.py` "a failed reprocess answers 5xx and keeps the season failing"; `test_gc.py` "a failed blob collection answers 5xx"; `test_team_lifecycle.py` "a failed team refresh answers 5xx"; `test_team_icons.py` "a failed icon update answers 5xx" | backend |
| F4.6 | `test_snapshot_format.py` "each of the three states gives its outcome at each caller" | backend |
| F4.7, F4.8 | `test_check_prepared.py` "unreadable dates are a miss"; "no default epoch"; "each file the declared list names for the pages is checked"; "presence comes from the index"; `test_ship_check.py` "the Worker rule reads the configuration, with no wait" | rig |
| F4.9 | `test_failure_route.py` "the failure check answers while a cycle is held"; `test_gc.py` "the collection finishes and the server answers meanwhile" | backend |
| F4.10, F11.3 | `test_ship_target.py` "`schedule` creates or updates all five jobs from the sources table" (fake `gcloud`) | rig |
| F4.11 | `test_ship_target.py` "`failure-alert` creates the uptime check from the USA region every five minutes with a 60 s timeout, the channel to the address given, and an alert after two failures; the address appears in no file" | rig |
| F4.12 | `test_ship_target.py` "`failure-log-alert` creates the metric, the channel and the alert" | rig |
| F5.1, F5.2 | `test_settings.py` "`PROD` unset or not exactly True or False refuses"; "each required setting, missing in production, raises naming it"; `test_startup.py` "the start command exits before gunicorn starts" | backend |
| F5.3 | `test_ship_target.py` "the roll is refused when the live service lacks a setting it must hold"; "the reprocess job is given every required setting" | rig |
| F5.4 | `guards.test.mjs` "the export refuses to build without its four settings; `constants.tsx` has no production default" | frontend |
| F5.5, F5.6 | `test_settings.py` "no TBA key in the source"; `test_site_store.py` "production has no mirror-off mode"; `test_ship_target.py` "no target reads `R2_MIRROR`" | backend, rig |
| F6.1 | `fetchers.test.mjs` "search, Compare and charts get missing, never `[]`"; `requests.test.mjs` "a missing `teams/all` shows the status line in search" | frontend, pages |
| F6.2 | `resolve.test.mjs` "an index without `hist_epoch` is missing"; `test_manifest_integrity.py` "every index carries `hist_epoch`" | frontend, backend |
| F6.3 | `test_rollover_rehearsal.py` "the live seasons' season-wide files carry their windows"; `store.test.mjs` "such a file without windows is missing"; "an event without valid dates is read fresh" | backend, frontend |
| F6.4 | `test_offseason_ingest.py` "an event correction table entry replaces TBA's time zone" | backend |
| F7.1 | `store.test.mjs` "a season part's live copy that answers 404 shows the status line and reads no index"; "an event read as unsettled that misses still reads through the index" | frontend |
| F8.1, F8.3 | read-only reads of every season by the coordinator before each deletion, recorded in the build record; then the fallback guards | — |
| F8.2 | `store.test.mjs` "no code reads or deletes `v6_` entries" | frontend |
| F9.1, G4, G5 | `test_documents.py` "no document promises a fallback to the site API"; "the firm rule, the lens and the guards' scope are in their files" | backend |
| F10.1 | `store.test.mjs` "a stored copy served after a failed read carries its time"; `requests.test.mjs` "the page shows the not-updated line in the visitor's time zone" | frontend, pages |
| F10.2 | `test_team_icons.py` "a refused avatar keeps the latest earlier icon and is logged" | backend |
| F11.1 | `test_locations.py` "a team FIRST cannot place is placed by TBA's postal code"; "a team neither places fails the builder, naming it"; the existing "tables equal their remake from evidence"; under decision 10, "a hand placement places its team" or "a listed team with no half is skipped" | backend |
| F11.2, F11.4 | F4.9's tests; the read-only run of the checks is the coordinator's, recorded in the build record | backend |
| F12.1 | `test_site_static.py` "`shipped` writes the commit and the live time into the build's entry"; `test_ship_check.py` "a server or page naming another commit fails the check"; `guards.test.mjs` "every page's footer carries the commit"; `test_info_and_api_page.py` "`/info` shows `RELEASE_COMMIT`" | rig, frontend, backend |
| F12.2 | the operator's steps; the check is `git diff <commit> -- backend frontend docs/superpowers/rig` printing nothing | — |
| F12.3 | the state table and the review lens; no test | — |
| F12.4 | `test_ship_target.py` "`ship` builds the image and the export and fetches the upload tool before the roll" (fake commands); the printed time and finding are read from a run | rig |
| G1, G3 | `test_allowed_fallbacks.py`, `fallbacks.test.mjs` "no unlisted fallback"; "no stale entry"; "each kept entry's test and deciding section exist"; "counts equal their pins" | backend, frontend |
| G2 | `test_declared_list.py` "every `for_each` file exists for every listed entity of the rehearsal" | backend |

## Units of work

The coordinator's first step fixes the interfaces in code, writes `sources.json`, and replaces
the environment reads in six files (`backend/src/constants.py`, `backend/src/google/storage.py`,
`backend/src/google/site_store.py`, `backend/src/tba/main.py`, `backend/src/tba/cache.py`,
`backend/src/db_duckdb/main.py`) with calls to `settings.py`, so each file below has one owner.
U7 then lands alone; every other unit starts from it. Each test file belongs to the unit that
owns the code it tests. U8 runs after U2 and U6 have merged, and owns then the files in its row.

| Unit | Scope | Owns | Waits on |
|---|---|---|---|
| U7 Guards and rules | G1 to G5 round 1 (but G5's line in `DEPLOY.md`); `for_each`; F9.1 in `backend/CLAUDE.md`; choice C's rule (U8 later takes the root `CLAUDE.md`'s lines on the way back) | `backend/tests/data/allowed_fallbacks.json`, `backend/tests/test_allowed_fallbacks.py`, `frontend/tests/fallbacks.test.mjs`, `backend/tests/test_documents.py`, `backend/tests/data/prepared_files.json`, `backend/tests/test_declared_list.py`, the root `CLAUDE.md` | the first step; choice C |
| U1 Failure record | F4.1 to F4.3, F2.4, the health checks of F6.3 and F6.4, the throttling fault, `RELEASE_COMMIT`, and the removal of `R2_MIRROR` and the old flags (F5.7) from `/info` | `backend/src/failures/**`, `backend/main.py`, `backend/src/data/invariants.py`, `backend/tests/fake_gcs.py` | U7 |
| U4 Settings | F5.1, F5.2, F9.1's comment | `backend/src/settings.py`, `backend/src/constants.py`, `backend/Dockerfile` | U7 |
| U3 TBA and location data | F2.1 to F2.3, F2.5, F5.5's code, F6.4's correction table, F11.1's builder and decision 10's list | `backend/src/tba/**`, `backend/src/data/tba.py`, `backend/tests/fake_tba.py`, `backend/scripts/make_location_tables.py`, `backend/src/data/locations/**` | U7 |
| U6 Rig and ship | F4.1's rig part, F4.4, F4.7, F4.8, F4.10, F5.3, F5.6's rig parts (the mirror tools included), F11.3, F12.1's rig part, F12.4, G5's line in `DEPLOY.md` §2, `TEST_DEPLOY` over the whole rig; choice B: F4.11 or F4.12; choice C option 2's workflow | `docs/superpowers/rig/deploy/{Makefile,deploy.sh,ship_check.py,check_prepared.py,site_static.py,failure_check.py}` and their tests, `backend/scripts/copy_gcs_to_r2.py` and its test (deleted), `DEPLOY.md` except the way back's parts until U8 | U7; choices B and C |
| U2 Publish path, in two merges | first merge (seeing ship): F4.5, F4.6, F4.9, every run wrapped in `failures.run`, the tick's repair of home files, F5.7's module globals, F6.3's writers; second merge (failing ship): F1 under choice A (F1.9's retry included), F5.6's backend parts, F6.2's writer, F8.1 and F8.3's deletions, F10.2, G2's rehearsal cases, F3.5's switch of the icon files to R2 | `backend/src/google/{storage,publish,snapshot,site_store,trailing_publish,year_epoch,icons}.py`, `backend/src/site/{home,noteworthy,match}.py`, `backend/src/data/{main,router,sweep,avatars}.py`, `backend/src/db_duckdb/main.py`, `backend/src/utils/**`, `backend/tests/test_rollover_rehearsal.py` | U7; choice A for the second merge |
| U5 Pages | F5.4, F6.1, F6.2's and F6.3's page parts, F7.1, F8.1's reader removal, F8.2, F10.1, F12.1's footer | `frontend/**` except `frontend/CLAUDE.md`, `frontend/tests/fallbacks.test.mjs`, `frontend/Dockerfile` and the `start` script | U7 |
| U8 Retirement | F3.1 in the failing ship, smoke and verify included, with `deploy.sh proxy`; the root `CLAUDE.md`'s lines on the way back; later, F3.3 | then: the unversioned copies and `team_to_events` in `backend/src/google/publish.py` and `storage.py`, the ping route in `backend/src/data/router.py`, the page routes of `backend/src/site/{event,match,team,team_year}.py` and the root in `backend/src/site/router.py`, `frontend/Dockerfile` and `start`, the old frontend's parts of the Makefile, `deploy.sh`, `site_route.py` and `artifact-cleanup-policy.json`, `docs/superpowers/rig/smoke/smoke.py`, `docs/superpowers/rig/verify/**`, `backend/tests/test_ping.py` and the `legacy_uploads` assertions in three test files, the way back in `DEPLOY.md`, `DATA-REFRESH.md`, `STAGING.md`, `BILLING.md`, `backend/CLAUDE.md` and `frontend/CLAUDE.md` | U2 and U6 |

## Differences from the code as built

- Publishing: `_best_effort` and the skip branches in `storage.py`; the home files written
  after the snapshot (they become follow-on files, before it); `publish_home_best_effort`;
  `write_past_icons`' silent return; the seed read's partial keep; the prune's skip; Noteworthy
  and Upcoming read from the tables.
- Seeing: a killed cycle, a lost call from the gate or a stalled instance records nothing today,
  and caught failures live in module flags of one process (`SEED_INCOMPLETE`, `PUBLISH_SKIPPED`,
  `PARTIAL_SKIPPED`, `HOME_FILES_ERROR`, `LIVE_COPIES_ERROR`, `R2_MIRROR`,
  `invariants.last_results`). Pipeline routes declared `async def` become plain functions;
  scheduled calls answer errors. The scheduled jobs have drifted (the blob collection's deadline
  is 180 s, two jobs go through the legacy Cloudflare alias, one to an older address, and
  `deploy.sh` creates four of the five). `make reprocess-year` leaves the jobs paused when its
  job fails.
- Reading: `read_snapshot` returns three states; DuckDB's sync stops answering from old tables;
  the TBA reader tells outages, 429, 401 and 403, "no such thing" and unreadable answers apart;
  the event correction table gains time zones.
- Settings: `PROD`'s default, the production defaults, the key in the source, the R2 "off" mode's
  parts and the frontend's setting defaults go.
- Pages: `store.ts` stops reading season parts and the top-100 file through the index; four data
  functions return `missing`, not `[]`; the epoch default leaves the frontend and
  `check_prepared.py`; the footer shows the release's commit.
- Releases: nothing records which commit is in production today. `make ship` builds both halves
  before it rolls, stamps the commit, writes it into `builds.json` and prints its time to live.
- The retirement: the pieces of "The way back: what goes and what stays". The icon files are
  read from and written to Google's storage and mirrored to R2 today; after the move, R2 only.
- Rig: `make ship`'s second part runs three checks and judges the failure check by its start
  time; the Worker counts and their 90 s wait become a configuration rule; `make pause-cron` and
  `make resume-cron` read the job names from the sources table and also write and delete the
  pause window; the mirror tools go; the location table builder gains a second source.
- Documents: those of F9.1, the way back's, and the root `CLAUDE.md` sentence
  "`make ship-check` runs after it".

## How the reviews were answered

Reviews of drafts are kept beside this file:
[code-grounded](2026-12-11-no-fallbacks-review-code.md),
[outside systems](2026-12-11-no-fallbacks-review-systems.md),
[a fresh reader's](2026-12-11-no-fallbacks-design-review.md),
[a second reader's](2026-12-11-no-fallbacks-design-review-2.md),
[review 3, code](2026-12-11-no-fallbacks-review-3-code.md),
[review 3, outside systems](2026-12-11-no-fallbacks-review-3-systems.md),
[review 4, code](2026-12-11-no-fallbacks-review-4-code.md) and
[review 4, outside systems](2026-12-11-no-fallbacks-review-4-systems.md). The answers to the
earlier ones are in the design as it stands; the last two, finding by finding:

| Finding | Where the design answers it |
|---|---|
| Code 1, systems 2: going back from the icon switch after deletion damages the R2 copies; `make mirror-copy` overwrites them | F3.6: the deletion waits a release and sits with the decommissioning; the mirror tools go (F5.6); the state table's icon row |
| Code 2, systems 1: the `manifest.json` and snapshot rows are wrong; going back over a snapshot change stalls the season | The two rows corrected; F4.6 (a refused or absent snapshot starts a full cycle) ships in the seeing ship |
| Code 3: where the previous commit is read; documents-only merges; the fix after a revert | F12.2 |
| Code 4, systems 3: the measured time is not of a ship that runs the checks; the entry written after the checks | F12.4 times start to live; the checks are the command's second part; the commit goes into `builds.json` when the upload ends |
| Code 5: F1.9 carries on and the event stays stale | F1.9 renders the event at every later cycle until it succeeds, its failure open until then |
| Code 6: F8.4 cannot be built and is more than needed | Deleted; F3.3 is a read of `builds.json` by the coordinator |
| Code 7: the contained declared-list test does not check the rule | Deleted; the rule stands with its table |
| Code 8: pieces without an owner | The way back table; F5.6, F5.7; U6, U8; `make test-deploy` over the whole rig |
| Code 9, systems 9: a source with no record; the home-file repair state | "Sources and lateness"; F1.5 reads the record |
| Code 10: the starting commit | `97927ba`; the counts re-taken for the frontend |
| Code 11, systems 6: job names; `RELEASE_COMMIT` on the job; one commit read; the rollover and icons; checks after going back; first-met event in an outage; `TBA_KEY` | The sources table's job column; F5.1; F12.1; F3.5; main "How failures are seen"; F2.1; F9.1 |
| Code, "what the rollback holds that the aim does not need" | The release list, `ship_seconds`, the stale-page definition, F12.3's test and F8.4 are gone |
| Systems 4: the site built after the roll; outages | The ship builds both halves first; main "Measured time" says what each outage does |
| Systems 5: decommissioning step 2 and the commands | `deploy.sh proxy`, one checked upload; `--project` on every command; expected answers as read |
| Systems 7: `paused-too-long` and the start-up calibration | Both deleted; the Cloud Run belief stated with what follows if wrong |
| Systems 8: the uptime check and the failure record in the state table | Their row |
| Systems 10: the location workflow's first failure | Main, "Known to fail soon"; F11.1 |
| Systems 11: learning the plain-name readers | Choice E, "Before deciding"; the unsupported claim removed |
| Systems 12: "archive" and "note" each named two things | "Build archive"; "pause window" |
| Systems 13: the data address refuses Python's default user agent | F12's rig part; the outside-systems table |

Proposals not taken:

- Systems 1's operator step after going back (`make reprocess-curr-year`): F4.6 moved to the
  seeing ship instead, so every later release recovers by itself.
- Systems 2's bucket lock on `icons/`: it would block the daily icon job's rewrites; the files
  can be rebuilt instead.
- Systems 4's going back on a local branch while GitHub is down: the branch moves only through
  pull requests; an outage of GitHub delays going back.
