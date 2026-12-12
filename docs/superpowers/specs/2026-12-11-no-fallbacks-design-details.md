# No fallbacks: details

Companion to [the no-fallbacks design](2026-12-11-no-fallbacks-design.md), which defines every
term used here. This file holds requirements as well as tables: the requirements the main
document cites by range are stated here in full, with the same numbers. Code facts are those
of `cph-staging` at `8f67bc0`.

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
| `read-failed` | a read the run needs failed (after retries where choice B retries) | failure |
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
  what choice B's decision reads, through `/info` and `make failure-check`.

### The snapshot's three states (F4.6)

"Full cycle" means the gate starts a full cycle of that season, as `make reprocess-curr-year`
does.

| State | The gate, current season | A partial current-season cycle | The gate, trailing season | The team refresh |
|---|---|---|---|---|
| absent | records `snapshot-absent`, starts a full cycle | does not run; the full cycle replaces it | full trailing cycle [D8] | fails, recorded; the next day's run repeats it |
| unreadable (the download failed) | the tick fails, recorded; the next tick tries again | fails, recorded | the tick fails, recorded | fails, recorded |
| refused (format, schema or model fingerprint) | records `snapshot-refused`, starts a full cycle | does not run | full trailing cycle [D8] | fails, recorded |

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
  browser already fails on any request to the server [M31].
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
- **F4.11** (choice C option 2) `make failure-alert ADDRESS=…` creates a Cloud Monitoring
  uptime check on the failure check, every five minutes from three regions, an email
  notification channel to the address given on the command line, and an alert policy that
  fires after two failed checks in a row. The address is never written to a file.
- **F4.12** (choice C option 3) `make failure-log-alert ADDRESS=…` creates a log-based metric
  on the failure check's 503 answers, the same channel, and an alert policy on the metric.

### F5. Settings

- **F5.1** `PROD` must be exactly `True` or `False`; unset or anything else refuses. When it is
  `True`, every setting production needs is read through `backend/src/settings.py`, which
  raises naming it: `GCS_BUCKET`, `TBA_AUTH_KEY`, the four `R2_*` settings, and `BACKEND_URL`
  on the server. Tunables (`DUCKDB_SYNC_TTL`, `TBA_CACHE_DIR`, `REFRESH_TBA`, and under choice
  B option 2 `PUBLISH_READ_RETRY_S`) are read through the same file, with their defaults
  listed there.
- **F5.2** The start command checks the settings with the standard library before gunicorn
  starts, so a revision missing one exits before it listens.
- **F5.3** `make ship` reads the live service's setting names (read-only) before it rolls, and
  refuses to roll when a required one is missing. The reprocess job's creation gives every
  required setting; a test compares it with the helper's list.
- **F5.4** The site's export refuses to build without `PROD`, `BACKEND_URL` and `BUCKET_URL`;
  `constants.tsx` has no production defaults.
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
- **F8.4** Each build's archive entry records the files it reads, from the declared list as it
  was built, and when its checks passed (under every option of choice A). `site_static.py
  stage` refuses a build whose backend no longer writes a file that a retained build still
  reads, or, under choice A option 2, the previous build. The data-URI icon files [C7] and
  `team_to_events` [C15] have one removal condition: U8 removes them in its retirement change
  (F3.7 or F3.8), which ships only when this check lets it through. Under option 1 both stay,
  because the way back reads them.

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

## Every audit item and what happens to it

"Fixed" means the cause is fixed and the fallback is gone; "removed" means a shim is deleted;
"kept" means a designed degradation stays on the allowed-fallbacks list. **A** and **B** mark
rows that depend on that choice.

### Masks a defect (32)

| Item | Disposition | Requirement |
|---|---|---|
| M1 teams list read best-effort | Fixed: the branch is removed | F1.2 |
| M2 `events/all` read fails, file skipped | Fixed: side list, choice **B** | F1.1 |
| M3 team pages skipped, snapshot still written | Fixed: season data, choice **B**; published by a later cycle | F1.1, F1.3 |
| M4 Noteworthy or Upcoming read fails | Fixed: rendered from the cycle's objects | F1.8 |
| M5 `GCS_BUCKET` defaults to upstream's bucket | Fixed: required; `PROD` has no default | F5.1 |
| M6 `BACKEND_URL` defaults to upstream's API | Fixed: required on the server | F5.1 |
| M7 TBA key written in the source | Fixed: required; the key leaves the source and is replaced | F5.1, F5.5 |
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
| M20 last season's top teams or champions unreadable | Fixed: a home file is a follow-on file; the failure is recorded and the next tick renders it again | F1.1, F1.5 |
| M21 home files write failure only in `/info` | Fixed: as M20 | F1.1, F1.5 |
| M22 partial seed read keeps what it read | Fixed: fails the cycle | F1.7 |
| M23 prune skipped | Fixed: season data, choice **B** | F1.1 |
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
| D12 earlier build's script file served 7 days | Open tabs; the ship check fails when one is missing |
| D13 chained re-render call times out | `chain_pending` counts as a change seen, so a lost chain is late |
| D14 `make reprocess-curr-year` ignores the edge's 524 | The cycle continues and is recorded under `cycle-current` |

### Change-over shims (15)

| Item | Disposition | Requirement |
|---|---|---|
| C1 to C3 event files without `display_name`, `alliances`, `pre_elim` | Removed after every season is confirmed | F8.1 |
| C4 deleting `v6_` store entries | Removed at the one-address ship | F8.2 |
| C5 JSON snapshot reader | Removed after confirmation | F8.3 |
| C6 unversioned copies in Google's storage | Choice **A** | F3 |
| C7 data-URI icon files | Removed by U8 at choice **A**'s retirement, once `site_static.py` lets it; kept under option 1 | F3.7, F3.8, F8.4 |
| C8 Google's layout kept for the old frontend | Choice **A**: the promise ends; the layout stays as the pipeline's store | F3 |
| C9 read-triggered ping route | Choice **A** | F3 |
| C10 server page routes | Choice **A**: ten page routes and the router's root go; the two filtered routes and every renderer stay | F3 |
| C11 the way back | Choice **A** | F3 |
| C12 legacy domains and aliases | **Not fixed**: permanent, for API clients | — |
| C13 `/apikey` redirect | **Not fixed**: permanent, an old link | — |
| C14 Parquet before `ca_half` answers no rows | Removed after confirmation | F8.3 |
| C15 `team_to_events` for older builds | As C7 | F3.7, F3.8, F8.4 |

Tally. Under choice A options 2 and 3: fixed or removed, 30 masking items (all but M27 and
M32) and 13 shims (C1 to C11, C14, C15), 43 in all; fixed before this work, M32; kept, the 14
designed degradations; not fixed, M27, C12 and C13. Under option 1: C6 to C11 and C15 stay, so
36 are fixed or removed and ten are not fixed.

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
masking sites are M27's, kept as the one exception. These are estimates from that sample.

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

Source names are the keys of `sources.json`; kinds are the list above. `builds.json` gains
`checked_at` and `reads` per build under every option of choice A.

## Outside systems: what was seen and the fakes

| System | Fake in the tests | Seen in a calibration run | Believed | Recorded in real use |
|---|---|---|---|---|
| Cloudflare R2 | `FakeMirror` in `site_store.py`, with `before_put` hooks | `If-Match` and `If-None-Match` answer 412 and write nothing; a 404 is cached 3 minutes per edge location and sent to browsers `max-age=14400` (both Fri 12-11, [the page-load ship record](../plans/2026-12-11-page-load-performance/ship1-record.md)) | the shape of a timeout or 5xx error as boto3 raises it; deletes take effect at once | write and live-copy failures, by kind |
| Google's storage | `backend/tests/fake_gcs.py`: generations, `if_generation_match`, `NotFound`, hooks; gains a throttling fault (429 on a second write to one object within a second) | objects publicly readable, uniform access, 7-day soft delete (Fri 12-11) | generation preconditions as documented for google-cloud-storage 3.1.0 (no conflict seen); one write per second per object, as documented; how often reads fail briefly | read and write failures, by kind |
| TBA | `backend/tests/fake_tba.py`, replaying recordings, with its own seen-or-believed table | `null` alliances, partial lists, all at once (2026isios, Tue 12-08) | other odd shapes, and how often | unreadable answers as evidence objects; replayable ones become recordings |
| Cloud Run | none; tests call routes through FastAPI's test client, run the start command's settings step with the standard library, and replace the gate's call to the server with a stand-in that can fail or hang | the start-up probe passes about 1 s after start, before the app is imported; a synchronous route holds the instance until gunicorn kills the worker after about 700 s ([API start-up check](../plans/2026-12-11-page-load-performance/api-startup-check.md)) | a revision whose container exits before listening is never ready, until the start-up calibration | revision logs |
| Cloud Scheduler | none; tests assert each route's status code | five jobs, no retries; the blob collection's deadline 180 s; two jobs aimed at the legacy Cloudflare alias; one at an older `run.app` name; all five paused at one moment on Fri 12-11 (systems review) | — | not watched; the record's run times stand in |
| Cloud Monitoring | none | — | uptime checks free to a million calls per project a month; alerting on them uncharged after Sep 1 2027, other alerting $0.35 a month per metric reference (pricing page) | the uptime check's history |
| Cloudflare hosting | the page suite's local servers (ports 6247, 6248); `test_ship_check.py` and `test_site_static.py` with fake commands | carried build files answer after the next ship; lifetimes as `_headers` sets them; browsers told `max-age=14400` | an upload built from the archive is served like any upload, until the re-ship calibration; Cloudflare's rollback restores only one version's files (its documentation) | the ship check's output |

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
| F3.1 | `test_declared_list.py` "every file and field a retained build reads is written by the rehearsal" | backend |
| F3.2, F3.3 (option 1) | `test_ship_target.py` "`way-back-image` builds from the pinned commit; `ship` opens the way back's pages" | rig |
| F3.4 to F3.6 (option 2) | `test_site_static.py` "re-ship uploads the previous checked build's pages with every retained build's script files"; "a build whose checks failed is never previous"; "the re-ship is recorded as shipped"; `test_ship_check.py` "the previous build is served locally and its pages open" | rig |
| F3.7, F3.8 (options 2, 3) | `test_info_and_api_page.py` "the site router serves only the two filtered routes" [C10]; "the ping route answers 404" [C9]; `test_rollover_rehearsal.py` "no unversioned copy is written" [C6], "no data-URI icon file and no `team_to_events` is written" [C7, C15]; `test_documents.py` "no document keeps Google's layout for the old frontend" [C8]; `test_ship_target.py` "no `site-route-back` target and no forwarding of the site's address" [C11]; the old service's deletion is an operator step, checked by `make site-route-show` | backend, rig |
| Re-ship calibration (option 2) | an operator step, not a test: its pass condition is in the main document; recorded in the build record | — |
| F4.1 | `test_failures.py` "a killed run reads as not finished"; "a change seen with no finished cycle is late"; "an unreadable record is failing"; "a record write that fails fails the run"; "a lost race re-applies the run's own change, then fails"; "no object is written twice within a second"; "a failure stays visible for its window after a success"; "a source with no record is not late until its threshold has passed since the record began"; "a pause note holds lateness until its end, then fails"; "counts per source and kind survive the end of a failure's window"; `test_ship_target.py` "`pause-cron` pauses the five jobs and writes the note, `resume-cron` resumes them and deletes it, `failure-check` tries three times and prints the counts" | backend, rig |
| F4.2 | `test_failures.py` "a trailing cycle's health check results leave the current season's in place" | backend |
| F4.3 | `test_failures.py` "a failing fake whose error holds a Cloudflare R2 host and the TBA key writes neither to the record or the answer" | backend |
| F4.4 | `test_ship_target.py` "`ship` runs the three checks after the upload, marks the build checked only when all pass, and fails when one fails" (reads the Makefile; never `make -n`, which runs recipes here) | rig |
| F4.5 | `test_refresh_cadence.py` "a tick whose gate probe or sync failed answers 5xx"; "a TBA outage is a note"; `test_tba_sweep.py` "a failed reprocess answers 5xx and keeps the season failing"; `test_gc.py` "a failed blob collection answers 5xx"; `test_team_lifecycle.py` "a failed team refresh answers 5xx"; `test_team_icons.py` "a failed icon update answers 5xx" | backend |
| F4.11 (choice C option 2) | `test_ship_target.py` "`failure-alert` creates the uptime check every five minutes from three regions, the channel to the address given, and a policy after two failures; the address appears in no file" (fake `gcloud`) | rig |
| F4.12 (choice C option 3) | `test_ship_target.py` "`failure-log-alert` creates the log metric on 503 answers, the channel and the policy" (fake `gcloud`) | rig |
| F4.6 | `test_snapshot_format.py` "each of the three states gives its outcome at each caller" | backend |
| F4.7, F4.8 | `test_check_prepared.py` "unreadable dates are a miss"; "no default epoch"; "each file the declared list names for the pages is checked"; "presence comes from the index, with no request per entity"; `test_ship_check.py` "the Worker rule reads the configuration" | rig |
| F4.9 | `test_failure_route.py` "the failure check answers while a cycle is held"; `test_gc.py` "the collection finishes and the server answers meanwhile" | backend |
| F4.10, F11.3 | `test_ship_target.py` "`schedule` creates or updates all five jobs from the sources table, on the `run.app` address, deadline 1800 s" | rig |
| F5.1, F5.2 | `test_settings.py` "`PROD` unset or not exactly True or False refuses"; "each required setting, missing in production, raises naming it"; `test_startup.py` "the start command exits before gunicorn starts" | backend |
| F5.3 | `test_ship_target.py` "the roll is refused when the live service lacks a required name"; "the reprocess job is given every required setting" | rig |
| F5.4 | `guards.test.mjs` "the export refuses to build without its three settings; `constants.tsx` has no production default" | frontend |
| F5.5, F5.6 | `test_settings.py` "no TBA key in the source"; `test_site_store.py` "production has no mirror-off mode"; `test_ship_target.py` "no target reads `R2_MIRROR`" | backend, rig |
| F6.1 | `fetchers.test.mjs` "search, Compare and charts get missing, never `[]`"; `requests.test.mjs` "a missing `teams/all` shows the status line in search" | frontend, pages |
| F6.2 | `resolve.test.mjs` "an index without `hist_epoch` is missing"; `test_manifest_integrity.py` "every index carries `hist_epoch`" | frontend, backend |
| F6.3 | `test_rollover_rehearsal.py` "every season-wide file carries its windows"; `store.test.mjs` "a season-wide file without windows is missing"; "an event without valid dates is read fresh" | backend, frontend |
| F6.4 | `test_invariants.py` (row above); `test_offseason_ingest.py` "an event correction table entry replaces TBA's time zone" | backend || F7.1 | `store.test.mjs` "a season part's live copy that answers 404 shows the status line and reads no index"; "an event read as unsettled that misses still reads through the index" | frontend |
| F8.1, F8.3 | `check_shims.py` and its test: read-only reads of every season, run by the coordinator before each deletion; then the fallback guards | rig |
| F8.2 | `store.test.mjs` "no code reads or deletes `v6_` entries" | frontend |
| F8.4 | `test_site_static.py` "stage refuses while a retained build, or the previous build, reads a file no longer written" | rig |
| F9.1, G4, G5 | `test_documents.py` "no document promises a fallback to the site API"; "the firm rule, the lens and the fallback guards' scope are in their files" | backend |
| F10.1 | `store.test.mjs` "a stored copy served after a failed read carries its time"; `requests.test.mjs` "the page shows the not-updated line in the visitor's time zone" | frontend, pages |
| F10.2 | `test_team_icons.py` "a refused avatar keeps the latest earlier icon and is logged" | backend |
| F11.1 | `test_locations.py` "a team FIRST cannot place is placed by TBA's postal code"; "a team neither places fails the builder, naming it"; the existing "tables equal their remake from evidence"; under decision 7, "a hand placement places its team" or "a team on the list of teams with no half is skipped by the builder and the health check" | backend |
| F11.2, F11.4 | F4.9's tests; the read-only run of the three checks is the coordinator's, recorded in the build record | backend |
| G1, G3 | `test_allowed_fallbacks.py`, `fallbacks.test.mjs` "no unlisted fallback"; "no stale entry"; "each kept entry's test and deciding section exist"; "counts equal their pins", with samples of each shape | backend, frontend |
| G2 | `test_declared_list.py` "every `for_each` file exists for every listed entity of the rehearsal" | backend |

## Units of work

The coordinator's first step fixes the interfaces above in code, writes `sources.json`, and
replaces the four environment reads in `constants.py`, `storage.py`, `site_store.py` and
`tba/main.py` with calls to `settings.py`, so that each file below has one owner. U7 then lands
alone; every other unit starts from it and reclassifies the baseline entries in its own files.

| Unit | Scope | Owns | Waits on |
|---|---|---|---|
| U7 Guards and rules | G1 to G5 round 1 (but G5's line in `DEPLOY.md`); F3.1's declared-list entries; F9.1 in `backend/CLAUDE.md`; the `CLAUDE.md` edits for choice A | `allowed_fallbacks.json`, `test_allowed_fallbacks.py`, `fallbacks.test.mjs`, `test_documents.py`, `prepared_files.json`, `test_declared_list.py`, the root, backend and frontend `CLAUDE.md` | the first step |
| U1 Failure record | F4.1 to F4.3 (counts included), F2.4, the health checks of F6.3 and F6.4, the throttling fault | `backend/src/failures/**`, `backend/main.py`, `backend/src/data/invariants.py`, `backend/tests/fake_gcs.py` | U7 |
| U4 Settings | F5.1, F5.2, F9.1's comment in `constants.py` | `backend/src/settings.py`, `backend/src/constants.py`, `backend/Dockerfile` | U7 |
| U3 TBA and location data | F2.1 to F2.3, F2.5, F5.5's code, F6.4's time zones in the event correction table, F11.1's builder and, under decision 7, its hand placements or its list of teams with no half | `backend/src/tba/**` (the event correction table included), `backend/tests/fake_tba.py`, `backend/scripts/make_location_tables.py`, `backend/src/data/locations/` | U7 |
| U6 Rig and ship | F4.1's rig part, F4.4, F4.7, F4.8, F4.10, F5.3, F5.6's rig parts, F8.1 and F8.3's reads, F8.4's check, F11.3, G5's line in `DEPLOY.md` §2; choice A option 1: F3.2, F3.3; option 2: F3.4 to F3.6; option 3: nothing for the return path; choice C option 2: F4.11; option 3: F4.12; option 1: nothing more | the deploy `Makefile`, `deploy.sh`, `ship_check.py`, `check_prepared.py`, `site_static.py`, `site_route.py`, `check_shims.py`, `DEPLOY.md`, `DATA-REFRESH.md`, the rig's tests | U7; choices A and C |
| U2 Publish path, in two merges | first merge (seeing ship): F4.5, F4.9, every run wrapped in `failures.run`, the tick's repair of home files; second merge (failing ship): F1 under choice B's option per file group, F3.1's rehearsal check, F4.6, F5.6's backend parts, F6.2's and F6.3's writers, F8.1 and F8.3's deletions, F10.2, G2's rehearsal cases | `storage.py`, `publish.py`, `snapshot.py`, `site_store.py`, `trailing_publish.py`, `backend/src/site/home.py`, `backend/src/site/noteworthy.py`, `backend/src/data/main.py`, `router.py`, `sweep.py`, `avatars.py`, `backend/src/db_duckdb/main.py`, `backend/src/utils/`, `test_rollover_rehearsal.py` | U7; choice B for the second merge |
| U5 Pages | F5.4, F6.1, F6.2's page part, F6.3's page part, F7.1, F8.1's reader removal, F8.2, F10.1 | `frontend/**` except `frontend/CLAUDE.md`, `fallbacks.test.mjs` and `frontend/Dockerfile` | U7 |
| U8 Retirement | choice A option 2: F3.7; option 3: F3.8; both include removing C7 and C15 once F8.4's check lets them; option 1: does not run | after U2 and U6 have merged: the unversioned copies and `team_to_events` in `publish.py` and `storage.py`, `backend/src/google/icons.py`, the ping route in `router.py`, the page routes of `backend/src/site/`, `frontend/Dockerfile`, the way back's targets, the site address's forwarding in `deploy.sh` | U2 and U6; under option 2, the re-ship calibration |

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
  `check_prepared.py`.
- Rig: `make ship` runs three checks, marks a build checked and prints the return path;
  the Worker counts become a configuration rule; `make pause-cron` and `make resume-cron` also
  write and delete the pause note; `site_static.py` records each build's checks and reads; the
  location table builder gains a second source.
- Documents: those of F9.1, and the root `CLAUDE.md` sentence "`make ship-check` runs after
  it".

## How the reviews of a draft were answered

Four reviews read drafts of this design: [code-grounded](2026-12-11-no-fallbacks-review-code.md),
[outside systems and failure modes](2026-12-11-no-fallbacks-review-systems.md),
[a fresh reader's](2026-12-11-no-fallbacks-design-review.md) and
[a second reader's](2026-12-11-no-fallbacks-design-review-2.md).

| Finding | Where the design answers it |
|---|---|
| Code 1, systems 1 and 4: lost failures, killed cycles, unwritable or unreadable record, write rate | Main, "How failures are seen"; "Writing the record" above |
| Code 2: the seeing ship goes red | F11; main, "Not fixed by this work and why" |
| Code 3, 11; systems 9: `PROD`'s default, the live service's settings, the "off" mode, the exit before listening | F5; main, "The start-up calibration" |
| Code 4: the failure check during a cycle | F4.9 |
| Code 5, reader's units findings: shared files, missing owners, open interfaces | "Units of work"; "Interfaces between units" |
| Code 6: a list too large to keep, able to grow | G1; "The fallback guards: counts, shapes and rounds" |
| Code 7, systems 2 and 8: choice A's options, the previous build, returning visitors, today's data | Main, choice A; F3.1, F8.4 |
| Code 8, systems 3: choice B's missing option, figures, unsticking, one bad event | F1.8, F1.9; main, choice B |
| Code 9: the Worker rule | F4.7 |
| Code 10: the snapshot's states | F4.6 and its table |
| Code 12: wrong statements about the code | Starting commit; C10's count; the counts table; F1.3; F4.8; F7.1; the scheduler row |
| Code 13: two things named "health" | The failure check and `failures.run` |
| Code 14, systems 10: raw text and headers in public | Main, "Nothing secret or raw leaves the server"; F2.5 |
| Code 15, systems 7 and 13: sweep, date end conditions, entry lifetimes, evidence retention, frontend settings | "Kinds", "Sources and lateness"; F8.2, F8.4; F2.5; F5.4 |
| Systems 5, 6, 11, 12: the scheduler as it is, choice C's signal and cost, the fakes, per-entity checks | F4.10; main, choice C; "Outside systems"; F4.8 |
| Reader: undefined terms, names used twice, decisions not gathered, wrong calibration test, history in the body | Main, "Terms", "What you are asked to decide and approve", "The start-up calibration"; this section moved here |
| Second reader: decision 7, the re-ship calibration, the pause targets, choice B's count, choice C's work, one meaning per name, units and tests for every removal, terms before use | Main, F11.1's decision 7, "The re-ship calibration", "Pausing for a rebuild", choice B's "When to decide", choice C, "Terms" (the return path, the archive, the pipeline lock, the event correction table, the weekly location workflow); here, "Units of work" and "Verification" |

Proposals not taken, with the reason:

- Code 2's "only failures opened after the ship began fail it": every standing condition is
  fixed instead (F11), so no "acknowledged" state is needed.
- Systems 3's operator setting to leave one event out: F1.9 already confines an event's
  failure.
- Systems 5's lateness read from the scheduler's jobs: the server has no credential for Cloud
  Scheduler; one shared table serves both.
- Code 15's sweep that keeps its cursor: the cursor moves on as today, and the failed season
  stays failing until it reprocesses.
- Systems 13's bucket lifecycle rule: the nightly collection deletes closed seasons' evidence
  without a bucket-setting change.
