# The watcher in production, and Google retired

Written Thu 2026-12-24 (Pacific). How production moves from the five-minute tick to the
match-day watcher, what takes over each job that runs on Google's server today, and the
steps that end with Google's project deleted. The working behind each section, with each
fact marked **measured**, **seen**, **derived** (read from the code) or **believed**, is in
[the details](2026-12-24-watcher-in-production-design-details.md), sectioned like this
document. The build follows [the plan](../plans/2026-12-24-watcher-in-production-plan.md).

The owner decided on Thu 2026-12-24 to make this move in the offseason, before the
whole-day real rehearsal, so that production runs on one architecture (the watcher and the
row store) and Google can then be retired. Every choice below is made with its reason.
The owner is asked once more only before the Google project is deleted.

## The requirements

1. **API latency**: 99th percentile 2 s for ordinary requests, 5 s for pages of 1,000
   rows.
2. **Pages read static files only** ([the tenet](../../../CLAUDE.md#tenet-pages-read-only-static-files)).
3. **Data at most 5 minutes behind The Blue Alliance** (TBA), in the API and the pages;
   upcoming events' team lists and schedules prompt.
4. **About $50 a month or less**, averaged over a year.
5. **On Cloudflare**, with Google retired.
6. The repository's rules: `make ship` is the only deploy and every deploy is identical;
   no fallbacks; prepared files change only by adding; shipping is fully automated and a
   ship never fails by design; no step only the owner can do.

## Terms

- **The tick**: the five-minute pipeline on **the server**, production's Cloud Run service
  at Google. **The watcher**, **the starter**, **the grant** (the starter's Durable Object
  that gives **the write right**), **the nightly pass**, **the row store** and **the API
  Worker** are as in [the watcher's design](2026-12-23-match-day-watcher-design.md#terms).
- **The routing switch**: the API addresses answered by the API Worker from the row store
  (`API_ADDRESSES_SERVED_BY=statbotics-api-worker`, DEPLOY.md §3).
- **The writer switch**: production's data written by the watcher instead of the tick. It
  is one setting, `DATA_WRITER` in `ship.env`, `tick` or `watcher`; every ship brings
  production to the state it names.
- **The adoption**: a one-off job, run by the ship at the writer switch, that copies
  production's state from Google's storage into R2's private bucket, so that the watcher's
  first start writes only what really differs.
- **A past-season run**: a one-off container the grant starts to recompute one past season
  from TBA (or, with `close`, to retire the trailing season at its window's end).
- **The request list**: `watcher/requests.json` in the private bucket, where a make target
  asks for a past-season run or a resynchronisation.
- **The removal**: the deletion of superseded prepared files, twice a year.
- **The way back**: the steps that return production to the tick while Google exists.
  **The retirement**: Google's project deleted, after which there is no way back.

## The design

```mermaid
flowchart TB
  T["TBA"] --> W["Watcher<br/>watch days"]
  T --> S["Starter and grant<br/>other days"]
  S -->|"write right, start, stop"| W
  S -->|"starts"| N["Nightly pass"]
  S -->|"starts"| P["Past-season runs"]
  W --> R[("Row store")]
  W --> B[("R2 site bucket")]
  N --> K[("R2 private bucket")]
  P --> K
  W --> K
  R --> A["API Worker<br/>API, failure check, info"]
  B --> E["Cloudflare edge"]
```

- **One writer at every moment.** Only the holder of the write right writes rows, the
  index of prepared files, live copies or fixed-name files. Three guards stop any other
  writer: the row store refuses a send without a current holder number
  (`ROW_STORE_HOLDER=required`); the index and the watcher's manifest object are written
  only over the ETag their writer last read; and under `DATA_WRITER=watcher` every writing
  entry point of the server (the tick's gate, the current-season cycles, the daily jobs'
  routes, the reprocess and fill jobs) answers 409 `watcher-writes` and writes nothing.
- **How the writer switch runs**, inside `make ship`, in this order: the server is rolled
  with the refusal on and the tick's sources no longer judged; the five Cloud Scheduler jobs
  are paused (no pause window, so nothing is hidden); the ship waits until no tick or job
  run is open; the adoption copies the index, the row store's records and the past
  seasons; the production API Worker's holder becomes `required`; the production starter is
  deployed; the ship waits for the first watcher's first cycle. It runs on a day without
  play, after the tick's window close of the 2026 season (Mon 2026-12-28 00:00 PT).
- **Every ship after the switch hands the write right over** by the four-step deploy the
  grant already runs: the new release's watcher rebuilds beside the old, the old finishes
  its writes and stops, the new one gets a higher holder number and writes the difference.
  The ship waits until the calendar names the new release's watcher ready, or no watcher
  runs.
- **Where Google's jobs go** (none is left at Google after the switch):

| At Google today | After the writer switch |
|---|---|
| The tick, every 5 minutes | The watcher on watch days, the starter on other days |
| Team refresh, daily | The watcher: team pages asked at its start and by the nightly pass, teams published every cycle |
| Icon update, daily | The nightly pass, state in the private bucket |
| TBA sweep, daily: one past season rechecked, reprocessed if changed | The nightly pass rechecks one past season a night; a change queues a past-season run |
| `make reprocess-year`, the fills | A past-season run through the request list; the watcher sends its rows |
| `make reprocess-curr-year`, `update-curr-year` | A resynchronisation through the request list |
| Window close of the trailing season | 2026's by the tick on Mon 2026-12-28, before the switch; from 2027's on, a past-season run with `close` |
| Health checks, every cycle | The nightly pass and every past-season run |
| Blob collection, nightly | The removal, in May and December, by the nightly pass under the write right on a night no watcher runs |
| The past seasons' copy | Made by the adoption, renewed by every past-season run |
| Failure check and `/info` | The server through the API Worker until ship 3, then the API Worker itself |

- **The dropped offseason event** `event/2026mnbt2` leaves the index at the tick's window
  close of 2026 (Mon 2026-12-28), which removes every 2026 entry the season no longer
  renders; the object itself is deleted by the blob collection or later by the removal.
- **Live copies follow the clock.** Every watcher cycle syncs them, as the tick's gate does,
  so an event entering its window gets its live copy without waiting for a score.
- **Failures and no false alert.** The tick's and the daily jobs' sources are judged only
  under `DATA_WRITER=tick`; the watcher's, the nightly pass's, the starter's and the
  past-season runs' only under `watcher`. Each source's lateness counts from the moment it
  began to be judged, which the switch records, so a stopped tick never reads as late and a
  new source is not late at birth. The uptime monitor's address does not change.
- **First start over production's full state.** The adoption copies the index (Google's
  `manifest.json`) into the watcher's manifest object, the row store's last-sent records and
  ledger, the past seasons' copy and every past season's tables. The watcher's first cycle
  then writes only files and rows whose content differs, expected near none, and the ship
  prints how many.
- **Restarts and deploys at any moment** go unnoticed by visitors and API clients: pages
  read static files and the API answers from the row store whether or not a watcher runs; a
  deploy adds at most the old watcher's last writes; a host restart delays changes about
  140 s ([the watcher's Choice 3](2026-12-23-match-day-watcher-design.md#choice-3-a-second-watcher-on-standby)).
- **Records kept for understanding a problem from records alone**: the ship log's lines for
  each step of the switch; the adoption's line for each object copied; the grant's lines
  for every start, stop, handover and request; the watcher's run and cycle lines and its
  journals of each change seen and written; each night's frozen TBA answers, kept dated;
  each past-season run's lines; all kept, none thinned in advance.

## What the writer switch requires of the routing switch

The routing switch ships first, by its own checks (DEPLOY.md §3, "The cutover"), and is in
force for at least 24 hours with `make cutover-report` meeting 2 s and 5 s, and the row
store holding every season with no `row-store-owed` or `row-store-differs` standing.
Without it the API would answer from Google's tables, which only the tick writes. The
owner's decision of Thu 2026-12-24 puts both switches before the whole-day real rehearsal.

## The way back, and the point of no return

**The way back**, while Google exists: set `DATA_WRITER=tick` and ship. The ship removes
the starter and waits until no watcher runs; runs **the return job**, which copies into
Google what the watcher wrote that the tick reads (the row store's records, the past
seasons' tables and epochs from past-season runs) and puts back into R2 any object Google's
index names that the removal deleted; sets the holder to `none`; rolls the server with the
refusal off; resumes the five scheduler jobs; and runs a full current-season cycle.

**The point of no return is the retirement.** Before it, all of these must hold:

- the whole-day real rehearsal has passed its rules, the API's latency while writing among
  them (about the end of February 2027);
- weeks 1 and 2 of 2027's events have run in production on the watcher, with no
  `watcher-behind`, `watcher-differs` or `watcher-lease-lost` standing and every change
  within 5 minutes by the watcher's journals;
- Google has been idle and intact for 7 days after the ship that stops deploying to it;
- the secrets the starter and the API Worker hold have their home at Cloudflare;
- the owner has said yes.

Nothing in the writer switch waits for the rehearsal. The retirement does.

## The ships

| Ship | When | What goes live |
|---|---|---|
| **1** (one or more) | as the build merges, `DATA_WRITER=tick` | Pages keep the index and each file 30 s instead of 60 s; the production watcher image is built and pushed by every ship; the server's refusal, the per-source judging and the new jobs' code, all inactive under `tick`. Nothing writes differently |
| **2: the writer switch** | a day without play once the 2026 window close has run (Mon 2026-12-28) and the production image has started at 2 vCPU and 6 GiB in a container on the rehearsal's resources | `DATA_WRITER=watcher`: the server refuses writes, the scheduler jobs pause, the adoption runs, the holder becomes `required`, the production starter runs and its watcher writes production |
| **3** | after ship 2, before kickoff (Sat 2027-01-09) | The failure check and `/info` answered by the API Worker; the server's routes for them removed. The first production handover of the write right |
| **G1** | after the rehearsal and week 2 of 2027's events | `make ship` stops building and rolling the server and deploying the rehearsal's Google parts; billing figures from Cloudflare. Google is left idle and intact: the way back is to revert G1 and ship |
| **G2** | 7 days after G1, on the owner's yes | The Google project deleted, Google's code and documents removed |

**The order to retire Google**: the jobs move at ship 2; the failure check and `/info` at
ship 3; the rehearsal runs on its Google parts and passes; weeks 1 and 2 of 2027 run on the
watcher; ship G1 stops deploying to Google; seven idle days; **ask the owner before deleting
the project**; ship G2.

## Cost

At 2 vCPU and 6 GiB (the owner's choice for now), on 2026's calendar, from
[the architecture page](https://github.com/chondl/statbotics/blob/docs/soc-progress-6/docs/superpowers/plans/2026-12-24-match-day-architecture.md#4-likely-cost)
plus what this design adds (past-season runs, the nightly recheck of past seasons, dated
frozen answers: $0 to $4):

| | Low | Middle | High |
|---|---|---|---|
| The year | $321 | $383 | $481 |
| A month | $27 | $32 | $40 |

If Cloudflare bills two processors only at its listed 8 GiB size, $73 more: the high end
$554, $46 a month. Under $50 a month at every point. Google's own bill continues until G2.

## Risks

| Risk | What is done |
|---|---|
| The watcher's first production start finds a state the rehearsal never had | The adoption copies production's state; the first cycle's writes are printed; the nightly pass compares everything that night |
| 2 vCPU with 6 GiB has never been started | Ship 2 waits until it has started on the rehearsal's resources |
| A stray Google writer breaks the watcher's index | Every writing entry point refuses under `watcher`, and the scheduler jobs are paused |
| Real match-day load arrives with the watcher in production before the rehearsal | Google and the way back stay until the rehearsal and two real weeks have passed |
| No host restart rate is known | Each restart is a grant line and a `watcher` gap; Choice 3 is revisited on the first weeks' evidence |

## Contradictions between documents, and the corrections

| Contradiction | Corrected document and what it then says |
|---|---|
| Who runs the daily jobs after the watcher | [The server design](2026-12-16-server-on-cloudflare-design.md) "The pipeline container and the watcher" and "What leaves Google", and the watcher design's constraint 5 (design and details): this design's table above |
| The server design's TypeScript watcher, purge-only token and image built by a GitHub workflow | The server design: the watcher is the watcher design's; the purge uses the deploy token; the image is built by `watcher_image.py` inside `make ship` |
| "The cutover" in three senses | Two names: the routing switch (DEPLOY.md §3's heading) and the writer switch (the watcher design's terms, CLAUDE.md) |
| Three yearly costs | The watcher design's cost and the overview's: the architecture page's §4 figures |
| 61 or 64 writes a score | 61, measured; 64 was the design's count |
| The past copy written by every reprocess | The watcher design's details and `seed_copy.py`: made by the adoption, renewed by every past-season run |
| "Nothing at Google" beside jobs left at Google | The watcher design's constraint 5: after the writer switch nothing at Google writes |

## Adversarial review (folded in)

A review grounded in the code and a review of external systems and failure modes; each
lens's disposition is in [the details](2026-12-24-watcher-in-production-design-details.md#adversarial-review-folded-in).
The material findings, each now in the design:

1. **A new source would be late at birth.** The failure check counts a source with no
   record from the record's global start, months ago, so `watcher-nightly` would fail the
   uptime monitor at the switch. Lateness now counts per source from when it began to be
   judged.
2. **Live copies did not follow the clock.** The watcher synced live copies only when it
   wrote the index; on a quiet day an event entering its window got none. Every cycle now
   syncs them.
3. **The way back could name deleted files.** After the removal, Google's index names R2
   objects that are gone. The return job puts them back from Google's copies, which nothing
   deletes after the switch.
4. **Any Google reprocess writes `manifest.bin`.** A past-season reprocess at Google would
   break the watcher's index ETag and stop it. Past seasons are recomputed only by
   past-season runs, which name nothing in the index themselves.
5. **The server's and the watcher's images may build rows under different code versions.**
   Rows would then be sent again once at the first start. The adoption prints both images'
   row-code versions; a difference costs one whole send, not a failure.
6. **The watcher's manifest object is keyed by the current season**, so season prep would
   start it from an empty index. It becomes one key, `watcher/manifest.json`.
7. **A past-season result applied on a match day** would add a whole render to one cycle.
   The grant hands it over at night or on a day without play.
8. **The removal could race a writer**, since R2 deletes are not conditional on a version
   as Google's are. It runs only while the nightly pass holds the write right.
9. **A drain or a first start that does not finish** stops ship 2 within a bound (30 and
   15 minutes), before the holder changes in the first case, with the site serving its last
   data and the way back one ship away in the second.

## Differences from the code as built

- `ship.env` gains `DATA_WRITER`; the Makefile derives `WATCHER_RUNS` (in the roll's and the
  jobs' settings) and the production API Worker's `ROW_STORE_HOLDER` from it, in place of
  the fixed `none`; `make ship` gains the steps `writer-switch`, `watcher-image`,
  `starter-deploy` and `handover-check`, and a production watcher deploy accepting
  production names only.
- `backend/src/settings.py` gains the refusal; the gate, `reset_curr_year`,
  `update_curr_year`, `refresh_teams`, `revalidate_tba`, `gc_blobs`, `update_icons`,
  `pay_owed` and the reprocess and fill entry points call it.
- `backend/src/failures/sources.json`: `where` on the tick's, the cycles' and the daily
  jobs' sources; a source `past-season-run`; per-source starts in `failures/_started.json`.
- `backend/src/watcher/`: `adopt.py`, `past_run.py`, `return_to_tick.py`; the watcher syncs
  live copies every cycle and applies a past-season result; the nightly pass gains the past
  recheck, icons, health checks, dated frozen answers and the removal.
- `watcher-starter/`: production names, past-season runs, the request list, results handed
  to the watcher, the nightly pass holding the write right for the removal.
- `api-worker/`: answers the failure check and `/info` from the private bucket (ship 3).
- `frontend/src/api/core/`: 30 s copies.
- Documents: the corrections above; DEPLOY.md and DATA-REFRESH.md for the new steps.
