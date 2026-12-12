# No fallbacks: details

Companion to [the no-fallbacks design](2026-12-11-no-fallbacks-design.md), which defines every
term used here. This file holds requirements as well as tables: the requirements the main
document cites by range are stated here in full, with the same numbers. Code facts are those
of `cph-staging` at `84a6a06`.

## How failures are seen

### Sources and lateness

This table is the content of `backend/src/failures/sources.json`, and the only place sources
and thresholds are defined. `make schedule` creates or updates every scheduled job from it,
and the failure check reads it. Times are UTC, as Cloud Scheduler reads them.

| Source | The work | Scheduled | Late when | A failure stays visible for |
|---|---|---|---|---|
| `tick` | the gate tick; it also records "change seen" per season, repairs live copies that differ from the index, and renders the home files again from the last snapshot when the last cycle's home write failed | `*/5 * * * *`, route `/v3/site/update_curr_year`, deadline 1800 s | no tick finished for 15 min (three ticks) | 15 min |
| `cycle-current` | a current-season cycle, partial or full, with its health check results | when the tick records a change seen, or `chain_pending` is set | a change seen 20 min ago with no cycle finished since (two ticks, the longest full cycle of 6 min, and margin); or a run started 20 min ago and not finished | 1 h |
| `cycle-trailing` | a trailing-season cycle while the window is open, with its health check results | when the tick's hourly trailing gate probe sees a change | as `cycle-current` | 1 h |
| `job-blob-collection` | the nightly blob collection | `30 4 * * *`, route `/v3/data/gc_blobs`, deadline 1800 s | no run finished for 26 h | 26 h |
| `job-tba-sweep` | the daily sweep | `30 5 * * *`, route `/v3/data/revalidate_tba`, deadline 1800 s | no run finished for 26 h | a failed season stays failing until that season next reprocesses successfully |
| `job-team-refresh` | the daily team refresh | `30 6 * * *`, route `/v3/data/refresh_teams`, deadline 1800 s | no run finished for 26 h | 26 h |
| `job-icon-update` | the daily icon update | `30 7 * * *`, route `/v3/data/update_icons`, deadline 1800 s | no run finished for 26 h | 26 h |
| `job-reprocess` | `make reprocess-year`, run by the operator; subject the season | not scheduled | never late | not counted: the operator's terminal shows the job's result; kept for `/info` |

Every route a scheduled job calls is on the server's `run.app` address, not a Cloudflare
address, so a long run is not cut off at the edge.

### Kinds

A failure or note carries one kind from this list. The failure check's reasons (`late`,
`failed`, `not-finished`, `record-unreadable`, `paused-too-long`) are a separate list,
computed by the check.

| Kind | Meaning | A failure or a note |
|---|---|---|
| `read-failed` | a read the run needs failed (after retries where choice A retries) | failure |
| `write-failed` | an upload or write failed | failure |
| `render-failed` | a file could not be rendered from data that was read | failure |
| `event-failed` | one event's file could not be rendered; the event is confined (F1.9) | failure |
| `snapshot-absent`, `snapshot-unreadable`, `snapshot-refused` | the snapshot's three states (below) | failure |
| `live-copy-behind` | a live copy differs from the index; counted once it is 15 min old | failure |
| `health-check-failed` | a health check fails; the subject is the season, the check's name is in the log | failure |
| `tba-unreadable` | TBA answered something the code cannot read (F2.3); clears with the next readable answer for that event, or 48 h after its end | failure |
| `tba-unavailable` | TBA answered 5xx, timed out or did not answer | note, dropped after 7 days |

### Writing the record

- Each source has its own object, `failures/{source}.json`, in Google's storage bucket
  `statbotics-staging-site`; `failures/pause.json` is the pause note and
  `failures/_started.json` says when the record began.
- A run gathers its failures and notes in memory and writes its source's object once at its
  end, and once at its start if the source's runs are long (cycles and jobs). The tick writes
  once every five minutes. No object is written more than once a second, Google's documented
  limit for one object.
- Every source has one writer at a time except `cycle-current`, which the server and a
  reprocess job's chained cycle can both run, and `job-reprocess`, whose jobs for two seasons
  can overlap. For every source the same rule makes this safe: each write is conditional on
  the object's generation, and a writer that loses re-reads the object and re-applies only its
  own change (its run's start or end, its failures and notes keyed by kind and subject), up to
  five times, at least a second apart. If it still loses, its run fails and its source turns
  late.
- A run whose record write fails fails: its route answers 5xx, and the full error is in the
  log. If the run had already failed, its own error stays the reported cause.
- Each source's object also keeps, per kind, a running count of failures and notes and the
  time the count began. Counts are never dropped when a failure's window passes; they are
  what choice A's decision reads, through `/info` and `make failure-check`.

### The snapshot's three states (F4.6)

"Full cycle" means the gate starts a full cycle of that season, as `make reprocess-curr-year`
does.

| State | The gate, current season | A partial current-season cycle | The gate, trailing season | The team refresh |
|---|---|---|---|---|
| absent | records `snapshot-absent`, starts a full cycle | does not run; the full cycle replaces it | full trailing cycle [D8] | fails, recorded; the next day's run repeats it |
| unreadable (the download failed) | the tick fails, recorded; the next tick tries again | fails, recorded | the tick fails, recorded | fails, recorded |
| refused (format, schema or model fingerprint, as after a rollback to older code) | records `snapshot-refused`, starts a full cycle | does not run | full trailing cycle [D8] | fails, recorded |

## The way back: what goes and what stays

The old frontend service and everything that exists only to feed it go (F3.1, F3.3, F3.4).

| Piece | Goes or stays | Why |
|---|---|---|
| Cloud Run service `statbotics-web-pp` | goes (operator, F3.4) | it is the way back |
| Its images in Artifact Registry (repository `statbotics`, image `statbotics-web-pp`) | goes (operator) | nothing else runs them |
| `frontend/Dockerfile` (a `next start` image) | goes (U8) | builds only the old frontend, and no longer builds with the static export |
| Makefile `site-route-back`, `site-route`, `build-web`, `deploy-web`, `WEB_SERVICE`, `IMAGE_WEB` | goes (U8) | only the way back, and the cutover back from it, use them |
| `deploy.sh` `step_frontend`, `build_web_image`, the `frontend` step, the web service lookup in `deploy_cf_target` | goes (U8) | they build, deploy or look up the old service; `deploy.sh dns-pp` would fail once it is deleted |
| The site address's entry in `statbotics-proxy`'s map | goes (U8 in `deploy.sh`; the operator redeploys the Worker, F3.4) | it forwards the site's address to the old service when the route points at the proxy |
| The way back's sections and sentences in `DEPLOY.md` §2, §7 and §10, the root and frontend `CLAUDE.md`, and `DATA-REFRESH.md` | goes (U8 for the rig's files, U7 for `CLAUDE.md`) | they describe a service that no longer exists |
| Unversioned copies of current-season files in Google's storage [C6] | goes (U8) | only the old frontend reads files by their plain names |
| The rule that Google's layout stays readable by the old frontend [C8] | goes (U7, in `backend/CLAUDE.md`) | the layout stays as the pipeline's own store, with no promise to an outside reader |
| The read-triggered ping route `/v3/site/ping/event/{key}` [C9] | goes (U8) | only the old frontend's live event pages call it |
| Ten server page routes and the site router's root `/` [C10] | goes (U8) | only the old frontend reads them |
| Data-URI icon files `icons/{year}/{start}` [C7] and `team_to_events` [C15] | go (U8) at the first ship at which no retained build reads them (F8.4) | read by site builds older than the icon sheets and season parts, whose script files are carried 7 days |
| The two filtered server routes, Noteworthy and Upcoming with a filter | stay | the tenet's two exceptions; pages call them |
| The renderers in `backend/src/site/` | stay | the pipeline writes prepared files with them |
| The full `manifest.json` in Google's storage | stays | the pipeline's own index, from which the index in Cloudflare R2 is built |
| `make site-route-show` and `site_route.py show` | stay | they show which Worker serves the site's address |
| The reverse-proxy Worker `statbotics-proxy` | stays | it serves the API's address |
| `statbotics-blob-proxy` at `blobs-statbotics.popcornpenguins.com`, and the legacy aliases | stay [C12] | kept for API clients by design; it still serves every versioned object |
| Cloud Scheduler jobs, secrets, domain mappings | nothing to remove | the rig creates none for the old service; the operator confirms none exists (F3.4) |

## Requirements stated here

### F2. TBA's answers

- **F2.4** A district TBA names that the code does not know fails a health check naming it
  [M17].
- **F2.5** Every unreadable TBA answer is kept as an evidence object,
  `evidence/tba/{date in UTC}/{path}.{time in UTC}.json` in the same bucket: the answer's
  status, body, and its `content-type`, `etag`, `date` and `cache-control` headers, never the
  request's headers. The nightly blob collection deletes evidence once its season has closed
  (the end of its trailing window). A case that can be replayed becomes a recording in
  `fake_tba.py`.

### F4. Failures recorded where something looks

- **F4.6** `read_snapshot` returns one of three states, and each caller acts as the table
  above says [M24]. The message names no database.
- **F4.7** The checks fail on what they cannot judge. check-prepared counts an event with
  unreadable dates as a miss [M30] and has no default epoch [M25]. The ship check's Worker rule
  reads Cloudflare's configuration, not invocation counts: no Worker route on the site's or the
  data address's host names other than the site's own, and no script on the site's Worker; its
  browser already fails on any request to the server [M31]. Its fixed 90 s wait for the counts
  goes with them.
- **F4.8** check-prepared also covers `teams/all`, `events/all`, a settled event's file,
  `team/{n}/{year}`, Noteworthy, Upcoming and the home files. Presence for every listed entity
  is read from the index and the 11 team part files it already reads, with no request per
  entity, plus a sample of 20 files read whole: about 30 requests more (believed).
- **F4.9** Every pipeline route runs off the server's event loop, so the server answers, the
  failure check included, while any pipeline runs, and the nightly blob collection finishes
  [M13].
- **F4.10** `make schedule` creates or updates all five scheduled jobs from the sources table,
  each on the server's `run.app` address with a deadline of 1800 s.
- **F4.1's rig part**: `make failure-check` calls the failure check with three tries and
  prints its answer, counts included. `make pause-cron` pauses the five Cloud Scheduler jobs
  and writes the pause note (`HOURS=n` to change its six hours); `make resume-cron` resumes
  the five jobs and deletes the note; `make reprocess-year` does both around its job.
- **F4.11** (choice B option 2) `make failure-alert ADDRESS=…` creates a Cloud Monitoring
  uptime check on the failure check, every five minutes from three regions, an email
  notification channel to the address given on the command line, and an alert policy that
  fires after two failed checks in a row. The address is never written to a file.
- **F4.12** (choice B option 3) `make failure-log-alert ADDRESS=…` creates a log-based metric
  on the failure check's 503 answers, the same channel, and an alert policy on the metric.

### F5. Settings

- **F5.1** `PROD` must be exactly `True` or `False`; unset or anything else refuses. When it is
  `True`, every setting production needs is read through `backend/src/settings.py`, which
  raises naming it: `GCS_BUCKET`, `TBA_AUTH_KEY`, the four `R2_*` settings, `BACKEND_URL` on
  the server, and `RELEASE_COMMIT` (F12.2). Tunables (`DUCKDB_SYNC_TTL`, `TBA_CACHE_DIR`,
  `REFRESH_TBA`, and under choice A option 2 `PUBLISH_READ_RETRY_S`) are read through the same
  file, with their defaults listed there.
- **F5.2** The start command checks the settings with the standard library before gunicorn
  starts, so a revision missing one exits before it listens.
- **F5.3** `make ship` reads the live service's setting names (read-only) before it rolls, and
  refuses to roll when a required one is missing. The reprocess job's creation gives every
  required setting; a test compares it with the helper's list.
- **F5.4** The site's export refuses to build without `PROD`, `BACKEND_URL`, `BUCKET_URL` and
  the release's commit; `constants.tsx` has no production defaults.
- **F5.5** As stated in the main document: the key leaves the source and is treated as
  public; the server's key is confirmed to be another, and replaced only if it is not.
- **F5.6** Production has no mode with the R2 mirror off, and the parts built for it go:
  `mirror_mode()`'s `"off"` and the `if backend is None` returns in `site_store.py`,
  `require_service_mirror_mode` and `SERVICE_R2_MIRROR`, the Makefile's `job-mirror-check` and
  its branch in `reprocess-year`, `r2_ready` in `deploy.sh`, `/info` `R2_MIRROR`.

### F8. Shims

- **F8.1** A read of every event file of every season confirms each carries `display_name`,
  `alliances` and `pre_elim`; any season that does not is reprocessed; then the readers for
  files without them go [C1 to C3].
- **F8.2** The deletion of old `v6_` store entries goes at the one-address ship [C4].
- **F8.3** A read confirms the live seasons' snapshots are in the current format, and every
  season's tables carry `ca_half` (any that do not are reprocessed); then the JSON snapshot
  reader [C5] and the no-rows answer for old tables [C14] go.
- **F8.4** `site_static.py stage` refuses a build whose backend no longer writes a file that a
  retained build still reads. It learns what a retained build reads from the declared list at
  that build's commit, which the release records give (F12.1). The data-URI icon files [C7]
  and `team_to_events` [C15] are removed by U8 at the first ship this check lets through.

### F9. Documents

- **F9.1** No document or comment promises a fallback the code lacks: the comment above
  `HIST_EPOCH` in `backend/src/constants.py`, and `backend/CLAUDE.md` on a global epoch bump
  and under "GCS / Deployment".

### F11. Before the seeing ship

- **F11.2** The nightly blob collection's fix (F4.9) is in the seeing ship.
- **F11.3** The scheduled jobs are corrected (F4.10) and running before it.
- **F11.4** The coordinator runs the three checks read-only against production as the ship
  will. Every condition they report is fixed by this work before the ship; only one whose fix
  needs the owner is added to the main document's "Not fixed by this work and why".

### F12. Releases

- **F12.1** Every ship writes a release record, once when the release is live and once when it
  is checked (or when a check failed), to `releases/{UTC time}-{short commit}.json` in the
  archive, never overwritten. It holds: the commit and its tree; the branch head it was taken
  from; the server's image digest and revision; the site's build id and Worker version; the
  start and end of each step (image build, roll, export, upload, each check); the time to live
  and to checked; each check's result; whether it is a rollback, and to which commit; whether
  it is one-way (F12.8). `make releases` lists them, newest first, with their times.
- **F12.2** The image is built with the commit as `RELEASE_COMMIT`, which `/info` shows; the
  export writes `/release.json` with the commit and the site's build id, puts the commit in a
  `meta` tag of every page, and shows its short form in the footer, linked to the commit on
  GitHub. After the upload, the ship reads `/info` and `/release.json` and fails its checks if
  either reports another commit.
- **F12.3** `make ship` refuses unless the checkout is clean, on `cph-staging`, and its head is
  the head of `origin/cph-staging`. It prints how many commits the release moves production
  forward, read from the previous release record.
- **F12.4** The ship prints each step's time and the times to live and to checked, and records
  them. A time to live over 5 minutes adds a line "slower than the 5-minute target" to the
  output and a flag to the record; the ship does not fail.
- **F12.5** `make rollback RELEASE=<commit>` checks that a release record names that commit,
  creates a branch from the head of `cph-staging` with one commit whose tree equals that
  release's tree, pushes it, opens a pull request, merges it and pulls the primary checkout.
  The operator then runs `make ship`, whose record names it a rollback. The contained suite is
  not run again for it, because its tree is identical to one that passed the suite when it was
  released; the record says so.
- **F12.6** The compatibility rule (main document). Each entry of the declared list gains the
  fields its readers use: for a file of JSON, its top-level keys and the keys of its rows. The
  rehearsal checks every writer writes them.
- **F12.7** A contained test compares the declared list with the declared list at the commit
  the branch started from (`git merge-base` with `origin/cph-staging`), and `make ship`,
  before it builds, compares it with the declared list at the commit production reports
  (`/info`). Each fails on a field or file that one side reads and the other side no longer
  writes, naming them.
- **F12.8** A release is one-way when it changes the global epoch, or when its pull request
  says so with a reason (a declared change that cannot be split in two). The release record
  carries the mark; `make rollback` refuses to roll back past a one-way release and prints it.
- **F12.9** Under choice C option 1: the rule "every merge into `cph-staging` is shipped at once
  by whoever merged it" goes in the root `CLAUDE.md`. Under option 2: a GitHub Actions workflow
  runs the suite and `make ship` on each push to `cph-staging`, with workload identity
  federation for Google Cloud and the Cloudflare token as a repository secret.
- **F12.10** The page-load work's ship records stay as they are; the first release record is
  the seeing ship's.

## Every audit item and what happens to it

"Fixed" means the cause is fixed and the fallback is gone; "removed" means a shim is deleted;
"kept" means a designed degradation stays on the allowed-fallbacks list. **A** marks rows whose
outcome depends on choice A.

### Masks a defect (32)

| Item | Disposition | Requirement |
|---|---|---|
| M1 teams list read best-effort | Fixed: the branch is removed | F1.2 |
| M2 `events/all` read fails, file skipped | Fixed: side list, choice **A** | F1.1 |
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
| M14 offseason quality filter drops an event on any exception | Fixed: outage keeps the previous inclusion; "no such thing" is not viable; an unreadable match is not counted and is a failure | F2.1 to F2.3, F2.5 |
| M15 viability probe exception reads as "not viable" | Fixed: outage leaves it unjudged; unreadable is a failure | F2.1, F2.3 |
| M16 unreadable ranking row dropped silently | Fixed: a failure; an outage keeps the stored ranks | F2.1, F2.3 |
| M17 unknown district becomes none | Fixed: a health check names it | F2.4 |
| M18 DuckDB keeps old tables when its index cannot be read | Fixed: the read fails | F1.7 |
| M19 no Parquet file matches: no rows | Fixed: an error for a season with tables | F1.7 |
| M20 last season's top teams or champions unreadable | Fixed: a home file is a follow-on file; recorded, and the next tick renders it again | F1.1, F1.5 |
| M21 home files write failure only in `/info` | Fixed: as M20 | F1.1, F1.5 |
| M22 partial seed read keeps what it read | Fixed: fails the cycle | F1.7 |
| M23 prune skipped | Fixed: season data, choice **A** | F1.1 |
| M24 snapshot download error reads as "no snapshot" | Fixed: three states | F4.6 |
| M25 index without `hist_epoch` uses epoch 1 | Fixed: status line; a miss in check-prepared | F6.2, F4.7 |
| M26 missing windows read as fresh | Fixed: missing data; bad dates fail a health check | F6.3 |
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
| D12 earlier build's script file served 7 days | Pages loaded from it keep working, during a rollback too; the ship check fails when one is missing |
| D13 chained re-render call times out | `chain_pending` counts as a change seen, so a lost chain is late |
| D14 `make reprocess-curr-year` ignores the edge's 524 | The cycle continues and is recorded under `cycle-current` |

### Change-over shims (15)

| Item | Disposition | Requirement |
|---|---|---|
| C1 to C3 event files without `display_name`, `alliances`, `pre_elim` | Removed after every season is confirmed | F8.1 |
| C4 deleting `v6_` store entries | Removed at the one-address ship | F8.2 |
| C5 JSON snapshot reader | Removed after confirmation | F8.3 |
| C6 unversioned copies in Google's storage | Removed with the way back | F3.1 |
| C7 data-URI icon files | Removed at the first ship no retained build reads them | F3.3, F8.4 |
| C8 Google's layout kept for the old frontend | Removed: the promise ends; the layout stays as the pipeline's store | F3.1 |
| C9 read-triggered ping route | Removed with the way back | F3.1 |
| C10 server page routes | Removed: ten page routes and the router's root; the two filtered routes and every renderer stay | F3.1, F3.2 |
| C11 the way back | Retired and decommissioned | F3.1, F3.4 |
| C12 legacy domains and aliases | **Not fixed**: permanent, for API clients | F3.2 |
| C13 `/apikey` redirect | **Not fixed**: permanent, an old link | — |
| C14 Parquet before `ca_half` answers no rows | Removed after confirmation | F8.3 |
| C15 `team_to_events` for older builds | As C7 | F3.3, F8.4 |

Tally: fixed or removed, 30 masking items (all but M27 and M32) and 13 shims (C1 to C11,
C14, C15), 43 in all; fixed before this work, M32; kept, the 14 designed degradations; not
fixed, M27, C12 and C13. 43 + 1 + 14 + 3 = 61.

## The fallback guards: counts, shapes and rounds

Counts at `8f67bc0`:

| What a fallback guard flags | Count | In scope |
|---|---|---|
| Python handlers with no `raise`: `backend/src` 58, `backend/main.py` 2, the rig's scripts 10 | 70 | yes |
| The same in `backend/scripts` | 2 | no: one-off operator scripts |
| `catch` blocks (44) and `.catch(` handlers (11) in `frontend/src` | 55 | yes |
| `?? []`, `\|\| []`, `?? {}`, `\|\| {}` and ternaries to an empty value in `frontend/src/api/**` | 5 | yes |
| The same in the rest of `frontend/src` | 46 | no: components get data only through `frontend/src/api/**`, which ends in data or `missing`, so a default there is display |
| Environment reads with a default, outside `backend/src/settings.py` and `frontend/next.config.js` | about 10 | yes |

About 140 sites are in scope. From reading all 70 Python handlers and about 25 frontend ones,
the expected split is about 35 innocent, 28 masking and 7 designed degradations in Python, and
about 37 innocent, 3 masking and 15 designed degradations in the frontend; the frontend's three
masking sites are M27's, kept as the one exception. These are estimates from that sample. The
sites removed with the way back leave the count.

Shapes the fallback guards allow, each with a sample test: a named not-found exception turned
into an absent value; an HTTP error turned into its status in a rig check script; a bounded
retry that raises after its last try. Shapes no text rule can see: a plain branch
(`if team_obj is None: continue`), `.get(key, default)`, a raise on one branch only, a
`return` in `finally`, `contextlib.suppress`, `.then(ok, () => [])`, `Promise.allSettled`, a
catching wrapper whose callers use its `None`, `|| true` or `2>/dev/null` in a Makefile or
script, and anything assembled at run time. The completeness checks (G2) and the review lens
(G5) cover those. The fallback guards' globs and allowed shapes are pinned by
`test_documents.py`.

The list is a JSON object: `kept` (entries with `file`, `function`, `snippet`, `kind`,
`condition`, `visible`, `test`, `decided_in`) and, until round 3, `baseline` (`file`,
`function`, `snippet`, `kind`). Each fallback guard checks its counts for equality against
constants in its own test file, and fails on an entry whose anchor is gone or whose test or
deciding section does not exist.

| Round | Ships with | End state |
|---|---|---|
| 1 | the seeing ship | Both fallback guards run and pass; every site is a kept entry or a baseline entry awaiting classification; counts pinned |
| 2 | the failing ship | No baseline entry left in `backend/src/google`, `backend/src/data`, `backend/src/site`, `backend/src/db_duckdb`, `backend/main.py` or `frontend/src/api` |
| 3 | the one-address ship | No baseline entry left anywhere; the list is the deliberate set |

G2's awkward cases in the rehearsal: an inactive team, a second robot (604B), a team in the
last range (10500), an offseason event, an event with no matches, a season with no events
(2021). A file entry of the declared list says `"for_each": "listed_team"` or
`"listed_event"`.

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
def verdict(now: datetime) -> Verdict          # reads every source; never raises
class RecordUnwritable(Exception): ...         # raised at a run's end when its write fails

# backend/src/settings.py (standard library only)
def mode() -> Literal["production", "local"]   # from PROD, exactly True or False
def required(name: str) -> str                 # raises MissingSetting(name) in production
def tunable(name: str) -> str                  # its default is listed in this file
# python3 -m src.settings --check server|job   exits 1, naming what is missing
# python3 -m src.settings --list server|job    prints the required names
```

Source names are the keys of `sources.json`; kinds are the list above. The release record is
a JSON object with the fields F12.1 lists, written by the rig (`release.py`, standard library
and the `gcloud storage` command, as `site_static.py` is); `/info` adds `RELEASE_COMMIT`, and
`/release.json` holds `{"commit", "build_id"}`. The declared list's entries gain `fields`, a
list of the keys its readers use (F12.6).

## Outside systems: what was seen and the fakes

| System | Fake in the tests | Seen in a calibration run | Believed | Recorded in real use |
|---|---|---|---|---|
| Cloudflare R2 | `FakeMirror` in `site_store.py`, with `before_put` hooks | `If-Match` and `If-None-Match` answer 412 and write nothing; a 404 is cached 3 minutes per edge location and sent to browsers `max-age=14400` (both Fri 12-11, [the page-load ship record](../plans/2026-12-11-page-load-performance/ship1-record.md)) | the shape of a timeout or 5xx error as boto3 raises it; deletes take effect at once | write and live-copy failures, by kind |
| Google's storage | `backend/tests/fake_gcs.py`: generations, `if_generation_match`, `NotFound`, hooks; gains a throttling fault (429 on a second write to one object within a second) | objects publicly readable, uniform access, 7-day soft delete (Fri 12-11) | generation preconditions as documented for google-cloud-storage 3.1.0 (no conflict seen); one write per second per object, as documented; how often reads fail briefly | read and write failures, by kind; release records |
| TBA | `backend/tests/fake_tba.py`, replaying recordings, with its own seen-or-believed table | `null` alliances, partial lists, all at once (2026isios, Tue 12-08) | other odd shapes, and how often | unreadable answers as evidence objects; replayable ones become recordings |
| Cloud Run | none; tests call routes through FastAPI's test client, run the start command's settings step with the standard library, and replace the gate's call to the server with a stand-in that can fail or hang | the start-up probe passes about 1 s after start, before the app is imported; a synchronous route holds the instance until gunicorn kills the worker after about 700 s ([API start-up check](../plans/2026-12-11-page-load-performance/api-startup-check.md)); a ship's roll ends within its 3 min 21 s to 3 min 34 s (three ship records) | a revision whose container exits before listening is never ready, until the start-up calibration | revision logs; each release's revision |
| Cloud Build | none; `test_ship_target.py` reads the Makefile | the image build took 1 min 50 s, 1 min 51 s and 1 min 37 s (three ship records) | a change to the Python requirements makes it slower; not measured | each release's step times |
| Cloud Scheduler | none; tests assert each route's status code | five jobs, no retries; the blob collection's deadline 180 s; two jobs aimed at the legacy Cloudflare alias; one at an older `run.app` name; all five paused at one moment on Fri 12-11 (systems review) | — | not watched; the record's run times stand in |
| Cloud Monitoring | none | — | uptime checks free to a million calls per project a month; alerting on them uncharged after Sep 1 2027, other alerting $0.35 a month per metric reference (pricing page) | the uptime check's history |
| Cloudflare hosting | the page suite's local servers (ports 6247, 6248); `test_ship_check.py` and `test_site_static.py` with fake commands | carried build files answer after the next ship; lifetimes as `_headers` sets them; browsers told `max-age=14400` | — | the ship check's output |
| GitHub | none; `make rollback` is tested with a fake `gh` and a local repository | — | a pull request created and merged by `gh` takes under a minute; GitHub mails the repository's owner when a scheduled workflow fails | the rollback's pull request |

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
| F2.1, F2.2 | `test_offseason_ingest.py` "an outage keeps the previous inclusion and is a note"; "a 404 or an empty list is not viable"; `test_tba_sweep.py` "an outage leaves the viability probe without a result"; `test_tba_fetch.py` "an outage keeps the stored rankings" | backend |
| F2.3 | `test_offseason_ingest.py` "an unparseable match is not counted and is a failure"; `test_tba_fetch.py` "an unidentifiable ranking row is a failure"; "the failure clears with a readable answer or 48 hours after the event" | backend |
| F2.4, F6.3, F6.4 | `test_invariants.py` "an unknown district, an event without valid dates and an invalid time zone each fail" | backend |
| F2.5 | `test_tba_evidence.py` "an unreadable answer is kept with its status, body and four headers, never the request's"; "the blob collection deletes evidence of a closed season" | backend |
| F3.1 | `test_info_and_api_page.py` "the site router serves only the two filtered routes" [C10]; "the ping route answers 404" [C9]; `test_rollover_rehearsal.py` "no unversioned copy is written" [C6]; `test_documents.py` "no document keeps Google's layout for the old frontend, or describes the way back" [C8, C11]; `test_ship_target.py` "no `site-route-back`, `site-route`, `build-web` or `deploy-web` target, and no lookup of the old service in `deploy.sh`" [C11] | backend, rig |
| F3.2 | `test_info_and_api_page.py` "the two filtered routes answer"; the rehearsal's existing checks that every prepared file is rendered | backend |
| F3.3 | `test_rollover_rehearsal.py` "no data-URI icon file and no `team_to_events` is written" (in the change that removes them, which F8.4 lets through) | backend |
| F3.4 | operator steps, checked by `make site-route-show` and a read of the services list; recorded in the build record | — |
| F4.1 | `test_failures.py` "a killed run reads as not finished"; "a change seen with no finished cycle is late"; "an unreadable record is failing"; "a record write that fails fails the run"; "a lost race re-applies the run's own change, then fails"; "no object is written twice within a second"; "a failure stays visible for its window after a success"; "a source with no record is not late until its threshold has passed since the record began"; "a pause note holds lateness until its end, then fails"; "counts per source and kind survive the end of a failure's window"; `test_ship_target.py` "`pause-cron` pauses the five jobs and writes the note, `resume-cron` resumes them and deletes it, `failure-check` tries three times and prints the counts" | backend, rig |
| F4.2 | `test_failures.py` "a trailing cycle's health check results leave the current season's in place" | backend |
| F4.3 | `test_failures.py` "a failing fake whose error holds a Cloudflare R2 host and the TBA key writes neither to the record or the answer" | backend |
| F4.4 | `test_ship_target.py` "`ship` runs the three checks after the upload, records the release checked only when all pass, and fails when one fails" (reads the Makefile; never `make -n`, which runs recipes here) | rig |
| F4.5 | `test_refresh_cadence.py` "a tick whose gate probe or sync failed answers 5xx"; "a TBA outage is a note"; `test_tba_sweep.py` "a failed reprocess answers 5xx and keeps the season failing"; `test_gc.py` "a failed blob collection answers 5xx"; `test_team_lifecycle.py` "a failed team refresh answers 5xx"; `test_team_icons.py` "a failed icon update answers 5xx" | backend |
| F4.6 | `test_snapshot_format.py` "each of the three states gives its outcome at each caller" | backend |
| F4.7, F4.8 | `test_check_prepared.py` "unreadable dates are a miss"; "no default epoch"; "each file the declared list names for the pages is checked"; "presence comes from the index, with no request per entity"; `test_ship_check.py` "the Worker rule reads the configuration, with no wait" | rig |
| F4.9 | `test_failure_route.py` "the failure check answers while a cycle is held"; `test_gc.py` "the collection finishes and the server answers meanwhile" | backend |
| F4.10, F11.3 | `test_ship_target.py` "`schedule` creates or updates all five jobs from the sources table, on the `run.app` address, deadline 1800 s" | rig |
| F4.11 (choice B option 2) | `test_ship_target.py` "`failure-alert` creates the uptime check every five minutes from three regions, the channel to the address given, and a policy after two failures; the address appears in no file" (fake `gcloud`) | rig |
| F4.12 (choice B option 3) | `test_ship_target.py` "`failure-log-alert` creates the log metric on 503 answers, the channel and the policy" (fake `gcloud`) | rig |
| F5.1, F5.2 | `test_settings.py` "`PROD` unset or not exactly True or False refuses"; "each required setting, missing in production, raises naming it"; `test_startup.py` "the start command exits before gunicorn starts" | backend |
| F5.3 | `test_ship_target.py` "the roll is refused when the live service lacks a required name"; "the reprocess job is given every required setting" | rig |
| F5.4 | `guards.test.mjs` "the export refuses to build without its four settings; `constants.tsx` has no production default" | frontend |
| F5.5, F5.6 | `test_settings.py` "no TBA key in the source"; `test_site_store.py` "production has no mirror-off mode"; `test_ship_target.py` "no target reads `R2_MIRROR`" | backend, rig |
| F6.1 | `fetchers.test.mjs` "search, Compare and charts get missing, never `[]`"; `requests.test.mjs` "a missing `teams/all` shows the status line in search" | frontend, pages |
| F6.2 | `resolve.test.mjs` "an index without `hist_epoch` is missing"; `test_manifest_integrity.py` "every index carries `hist_epoch`" | frontend, backend |
| F6.3 | `test_rollover_rehearsal.py` "every season-wide file carries its windows"; `store.test.mjs` "a season-wide file without windows is missing"; "an event without valid dates is read fresh" | backend, frontend |
| F6.4 | `test_invariants.py` (row above); `test_offseason_ingest.py` "an event correction table entry replaces TBA's time zone" | backend |
| F7.1 | `store.test.mjs` "a season part's live copy that answers 404 shows the status line and reads no index"; "an event read as unsettled that misses still reads through the index" | frontend |
| F8.1, F8.3 | `check_shims.py` and its test: read-only reads of every season, run by the coordinator before each deletion; then the fallback guards | rig |
| F8.2 | `store.test.mjs` "no code reads or deletes `v6_` entries" | frontend |
| F8.4 | `test_site_static.py` "stage refuses while a retained build reads a file no longer written, learning its reads from the declared list at its commit" | rig |
| F9.1, G4, G5 | `test_documents.py` "no document promises a fallback to the site API"; "the firm rule, the lens and the fallback guards' scope are in their files" | backend |
| F10.1 | `store.test.mjs` "a stored copy served after a failed read carries its time"; `requests.test.mjs` "the page shows the not-updated line in the visitor's time zone" | frontend, pages |
| F10.2 | `test_team_icons.py` "a refused avatar keeps the latest earlier icon and is logged" | backend |
| F11.1 | `test_locations.py` "a team FIRST cannot place is placed by TBA's postal code"; "a team neither places fails the builder, naming it"; the existing "tables equal their remake from evidence"; under decision 8, "a hand placement places its team" or "a team on the list of teams with no half is skipped by the builder and the health check" | backend |
| F11.2, F11.4 | F4.9's tests; the read-only run of the three checks is the coordinator's, recorded in the build record | backend |
| F12.1, F12.4 | `test_release.py` "a release record holds every field and is never overwritten"; "a time to live over 5 minutes is flagged and the ship still succeeds"; `test_ship_target.py` "`ship` writes the record when live and when checked" | rig |
| F12.2 | `test_info_and_api_page.py` "`/info` shows `RELEASE_COMMIT`"; `guards.test.mjs` "the export writes `/release.json` and the footer's commit"; `test_ship_check.py` "a server or site reporting another commit fails the check" | backend, frontend, rig |
| F12.3 | `test_ship_target.py` "`ship` refuses a checkout whose head is not `origin/cph-staging`'s" | rig |
| F12.5, F12.8 | `test_release.py` "`rollback` makes one commit whose tree equals the release's tree, opens and merges its pull request (fake `gh`, local repository)"; "it refuses a commit with no release record"; "it refuses to cross a one-way release" | rig |
| F12.6, F12.7 | `test_declared_list.py` "every writer writes the fields its readers use"; "today's declared list is compatible both ways with the one at the branch's starting commit"; `test_ship_target.py` "`ship` compares with production's commit before it builds and refuses on a difference" | backend, rig |
| F12.9 (choice C option 2) | `test_ship_target.py` "the workflow runs the suite and `make ship` on a push to `cph-staging`, with no key file" | rig |
| G1, G3 | `test_allowed_fallbacks.py`, `fallbacks.test.mjs` "no unlisted fallback"; "no stale entry"; "each kept entry's test and deciding section exist"; "counts equal their pins", with samples of each shape | backend, frontend |
| G2 | `test_declared_list.py` "every `for_each` file exists for every listed entity of the rehearsal" | backend |

## Units of work

The coordinator's first step fixes the interfaces above in code, writes `sources.json`, and
replaces the four environment reads in `constants.py`, `storage.py`, `site_store.py` and
`tba/main.py` with calls to `settings.py`, so that each file below has one owner. U7 then lands
alone; every other unit starts from it and reclassifies the baseline entries in its own files.
U8 runs after U2 and U6 have merged, and owns then the files named in its row.

| Unit | Scope | Owns | Waits on |
|---|---|---|---|
| U7 Guards and rules | G1 to G5 round 1 (but G5's line in `DEPLOY.md`); the declared list's `fields` and F12.6's and F12.7's contained test; F9.1 in `backend/CLAUDE.md`; the way back's removal from the three `CLAUDE.md`; choice C's rule if option 1 | `allowed_fallbacks.json`, `test_allowed_fallbacks.py`, `fallbacks.test.mjs`, `test_documents.py`, `prepared_files.json`, `test_declared_list.py`, the root, backend and frontend `CLAUDE.md` | the first step; choice C for its rule |
| U1 Failure record | F4.1 to F4.3 (counts included), F2.4, the health checks of F6.3 and F6.4, the throttling fault, `RELEASE_COMMIT` in `/info` | `backend/src/failures/**`, `backend/main.py`, `backend/src/data/invariants.py`, `backend/tests/fake_gcs.py` | U7 |
| U4 Settings | F5.1, F5.2, the image's `RELEASE_COMMIT` build argument, F9.1's comment in `constants.py` | `backend/src/settings.py`, `backend/src/constants.py`, `backend/Dockerfile` | U7 |
| U3 TBA and location data | F2.1 to F2.3, F2.5, F5.5's code, F6.4's time zones in the event correction table, F11.1's builder and, under decision 8, its hand placements or its list of teams with no half | `backend/src/tba/**`, `backend/tests/fake_tba.py`, `backend/scripts/make_location_tables.py`, `backend/src/data/locations/` | U7 |
| U6 Rig and ship | F4.1's rig part, F4.4, F4.7, F4.8, F4.10, F5.3, F5.6's rig parts, F8.1 and F8.3's reads, F8.4's check, F11.3, F12.1 to F12.5, F12.7's check in `make ship`, F12.8, G5's line in `DEPLOY.md` §2; choice B option 2: F4.11, option 3: F4.12; choice C option 2: F12.9's workflow | the deploy `Makefile`, `deploy.sh`, `ship_check.py`, `check_prepared.py`, `site_static.py`, `site_route.py`, the new `release.py` and `check_shims.py`, `DEPLOY.md`, `DATA-REFRESH.md`, `.github/workflows/` under choice C option 2, the rig's tests | U7; choices B and C |
| U2 Publish path, in two merges | first merge (seeing ship): F4.5, F4.9, every run wrapped in `failures.run`, the tick's repair of home files; second merge (failing ship): F1 under choice A's option per file group, F4.6, F5.6's backend parts, F6.2's and F6.3's writers, F8.1 and F8.3's deletions, F10.2, G2's rehearsal cases, the rehearsal's `fields` checks | `storage.py`, `publish.py`, `snapshot.py`, `site_store.py`, `trailing_publish.py`, `backend/src/site/home.py`, `backend/src/site/noteworthy.py`, `backend/src/data/main.py`, `router.py`, `sweep.py`, `avatars.py`, `backend/src/db_duckdb/main.py`, `backend/src/utils/`, `test_rollover_rehearsal.py` | U7; choice A for the second merge |
| U5 Pages | F5.4, F6.1, F6.2's page part, F6.3's page part, F7.1, F8.1's reader removal, F8.2, F10.1, F12.2's footer, `meta` tag and `/release.json` | `frontend/**` except `frontend/CLAUDE.md`, `fallbacks.test.mjs` and `frontend/Dockerfile` | U7 |
| U8 Retirement | F3.1 in the failing ship; later, F3.3's removal of C7 and C15 at the first ship F8.4 lets through | then: the unversioned copies and `team_to_events` in `publish.py` and `storage.py`, `backend/src/google/icons.py`, the ping route in `router.py`, the page routes of `backend/src/site/`, `frontend/Dockerfile`, the old frontend's targets and variables in the Makefile, the old frontend's steps and the proxy map's site entry in `deploy.sh`, the way back's sections of `DEPLOY.md` and `DATA-REFRESH.md` | U2 and U6 |

## Differences from the code as built

The worklist of what changes elsewhere:

- Publishing: `_best_effort` and the skip branches in `storage.py`; the home files written
  after the snapshot (they become follow-on files, before it); `publish_home_best_effort`;
  `write_past_icons`' silent return; the seed read's partial keep; the prune's skip;
  Noteworthy and Upcoming read from the tables.
- Seeing: a killed cycle, a lost call from the gate or a stalled instance records nothing
  today, and caught failures live in module flags of one process (`SEED_INCOMPLETE`,
  `PUBLISH_SKIPPED`, `PARTIAL_SKIPPED`, `HOME_FILES_ERROR`, `LIVE_COPIES_ERROR`, `R2_MIRROR`,
  `invariants.last_results`), which give way to the record and its counts. Pipeline routes
  declared `async def` become plain functions; scheduled calls answer errors. The scheduled
  jobs have drifted (the blob collection's deadline is 180 s, two jobs go through the legacy
  Cloudflare alias, one to an older address, and `deploy.sh` creates four of the five).
- Reading: `read_snapshot` returns three states; DuckDB's sync stops answering from old
  tables; the TBA reader tells outages, "no such thing" and unreadable answers apart; the
  event correction table gains time zones.
- Settings: `PROD`'s default, the production defaults, the key in the source, the R2 "off"
  mode's parts and the frontend's setting defaults go.
- Pages: `store.ts` stops reading season parts and the top-100 file through the index; four
  data functions return `missing`, not `[]`; the epoch default leaves the frontend and
  `check_prepared.py`; the footer shows the release's commit.
- Releases: nothing records which commit is in production today: the site's build id is
  Next's and the server's revision name is Cloud Run's, and no target reads the commit.
  `make ship` gains the release record, the commit in the image and the export, the per-step
  times, the check that its head is `origin/cph-staging`'s, and the compatibility check;
  `make rollback` and `make releases` are new.
- The retirement: the pieces of "The way back: what goes and what stays".
- Rig: `make ship` runs three checks and records the release checked; the Worker counts and
  their 90 s wait become a configuration rule; `make pause-cron` and `make resume-cron` also
  write and delete the pause note; `site_static.py` learns retained builds' reads from their
  commits; the location table builder gains a second source.
- Documents: those of F9.1, the way back's sections, and the root `CLAUDE.md` sentence
  "`make ship-check` runs after it".

Reviews of drafts of this design are kept beside it:
[code-grounded](2026-12-11-no-fallbacks-review-code.md),
[outside systems and failure modes](2026-12-11-no-fallbacks-review-systems.md),
[a fresh reader's](2026-12-11-no-fallbacks-design-review.md) and
[a second reader's](2026-12-11-no-fallbacks-design-review-2.md).
