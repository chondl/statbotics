# The watcher in production, and Google retired

Written Thu 2026-12-24 (Pacific), revised the same day after an adversarial review. How
production moves from the five-minute tick to the match-day watcher, what takes over each
job that runs on Google's server today, and the steps that end with Google's project
deleted. The working behind each section, with each fact marked **measured**, **seen**,
**derived** (read from the code) or **believed**, is in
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
- **The switch record**: `watcher/writer_state.json` in the private bucket, the one record
  of which writer production has and how far a writer switch or a way back has gone. Only
  the ship's two switch steps, `writer-switch-prepare` (directly before the roll) and
  `writer-switch` (directly after it), write it; every step that depends on the state reads
  it.
- **The put-back**: what `writer-switch` does when a writer switch cannot complete: it
  makes the tick the writer again inside the same step.
- **The stand-down**: what the grant does on a `stand-down` request, which only the put-back,
  the way back and the rehearsal's removal ask just before the starter is removed. It stops
  every instance it runs, gives no right and starts nothing, and its calendar then says
  `stood_down`. (The word "retire" is kept for the retirement below and for a season's window
  close.)
- **The adoption**: a one-off job, run by the ship at the writer switch, that copies
  production's state from Google's storage into R2's private bucket, so that the watcher's
  first start writes only what really differs.
- **A past-season run**: a one-off container the grant starts to recompute one past season
  from TBA (or, with `close`, to retire the trailing season at its window's end).
- **The request list**: `watcher/requests.json` in the private bucket, where a make target
  asks for a past-season run or a resynchronisation.
- **The removal**: the deletion of superseded prepared files, twice a year, from G1 on.
- **The way back**: the steps that return production to the tick while Google exists.
  **The retirement**: Google's project deleted, after which there is no way back.
- **W1, W2, W3, G1, G2**: this design's ships (below). **Season-file ship 1, 2, 3** are
  [the season-file design](2026-12-23-season-file-design.md)'s (DEPLOY.md §1, "The
  season-file ships"); the two series are never shortened to "ship 2".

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
  index of prepared files, live copies or fixed-name files of live seasons. Three guards
  stop any other writer: the row store refuses a send without a current holder number
  (`ROW_STORE_HOLDER=required`); the index and the watcher's manifest object are written
  only over the ETag their writer last read; and under `DATA_WRITER=watcher` every writing
  entry point of the server (found by walking calls to the store writers, not by a hand
  list) answers 409 `watcher-writes` and writes nothing. A watcher that outlives its
  removal writes nothing but its own record. Deleting a starter does not stop its
  containers: one went on cycling 15 minutes after, seen. With no answered renewal it starts
  no write once half the lease is gone. A watcher whose right the grant gave to another starts
  no write after its next renewal, within 10 s. So the way back and the put-back never wait on
  a deletion. A grant that cycles stands down first: it stops every instance and confirms in
  its calendar, and only then is the starter removed (the way back, below). Where no grant can
  answer, or none confirms within 300 s, the return waits the watcher's lease after the
  starter is gone.
- **The state of the switch is recorded, never inferred.** The switch record holds the
  writer (`tick`, `watcher`, `switching` or `returning`), the last step completed, the
  writer that last wrote the index, the holder and whether a starter is deployed, each set
  and undone by its own step. The holder's value, the adoption's permission, the
  sources the failure check judges and what the next ship does all follow from it, not from
  the starter's presence or the live revision.
- **How the writer switch runs**, inside `make ship`, in this order, each step recorded in
  the switch record before the next starts: the switch checks its preconditions from the
  stores themselves (2026's window close in the index, the release past season-file ship
  3); the server is rolled with the refusal on; the five Cloud Scheduler jobs are paused (no
  pause window, so nothing is hidden); the ship waits until no tick or job run is open, a
  run counting as open only until its start plus its source's open window (the service's
  request limit, 3,600 s); the adoption copies
  the index, the row store's records and the past seasons; the production API Worker's
  holder becomes `required`; the production starter is deployed with a resynchronisation
  queued on the request list; the ship waits for the first watcher's first cycle.
- **A writer switch that cannot complete puts the tick back in the same step.** Any step
  that fails, or a bound that passes, makes `writer-switch` run the way back's steps from
  the step the record names: the starter removed, the return job if a watcher may have
  written, the holder `none`, the server rolled with the refusal off, a full current-season
  cycle if a watcher may have written, the five jobs resumed. A record that holds the holder
  `required` and names no starter has the starter removed, the return job and the full
  cycle run, before the holder goes back to `none`: the step `holder` records the index as
  last written by a watcher, since the starter's deploy may have begun after it, in a
  process that died, and the record names only completed steps. The ship then ends `ship:
  failed (writer-switch)`, with the tick writing production. The next `make ship` reads the
  record and starts again from the beginning, with no repair by hand. If the ship's own
  process dies mid-step, the record stays `switching`, the failure check answers 503 once
  the step's bound passes, and the next ship puts the tick back first.
- **The failure check never answers healthy while no writer runs.** Each value of the
  switch record has its judged writer: under `tick` the tick's sources, under `watcher` the
  starter's and the watcher's, under `switching` and `returning` the source
  `writer-switch`, late when the record's step has not moved within the step's bound.
- **Every ship after the switch hands the write right over** by the four-step deploy the
  grant already runs: the new release's watcher rebuilds beside the old, the old finishes
  its writes and stops, the new one gets a higher holder number and writes the difference.
  The ship waits until the calendar names the new release's watcher ready, or no watcher
  runs, its bound counted from when the grant begins this release's handover.
- **Where Google's jobs go** (none is left at Google after the switch):

| At Google today | After the writer switch |
|---|---|
| The tick, every 5 minutes | The watcher on watch days, the starter on other days |
| Team refresh, daily | The watcher: team pages asked at its start and by the nightly pass, teams published every cycle |
| Icon update, daily | The nightly pass, state in the private bucket |
| TBA sweep, daily: one past season rechecked, reprocessed if changed | The nightly pass rechecks one past season a night; a change queues a past-season run |
| `make reprocess-year`, the record, Events order and row store fills | A past-season run through the request list; the watcher sends its rows |
| The season figures fill | Not needed: it ran before season-file ship 2 (its marker is present, and season-file ship 2's `pages-precondition` passed). 2026's file is written under its epoch by window close on Mon 2026-12-28; later seasons' by the past-season run with `close`; a past season recomputed again gets it with every other file of its new epoch |
| `make reprocess-curr-year`, `update-curr-year` | A resynchronisation through the request list |
| Window close of the trailing season | 2026's by the tick on Mon 2026-12-28, before the switch; from 2027's on, a past-season run with `close` |
| Health checks, every cycle | The nightly pass and every past-season run |
| Blob collection, nightly | Nothing until G1: superseded files are kept. From G1, the removal, in May and December |
| The past seasons' copy | Made by the adoption, installed by the watcher from each past-season run's result |
| Failure check and `/info` | The server through the API Worker until W3, then the API Worker itself |

- **What the production watcher writes per score.** It starts only after season-file ship
  3 (below), so it writes the forced set the rehearsal proves: 45 files and 61 writes for one
  qualification score (measured, `make season-file-volume`). Before season-file ship 3 a
  watcher would write the old fields embedded, about 2,200 files and 2,264 writes a score;
  no production watcher ever does.
- **Pages join only matching files** (the owner's decision of Thu 2026-12-24): a page draws
  an event from an event file and a season figures file of the same publish, reading again
  the one that is older until they match, and each such wait is one log line of the pages
  project, counted. It is built in the season-file work and ships before season-file ship 3.
  What it needs of this design: the watcher writes a score's event file and its season
  figures file in the same batch of its own files (`watcher.own_keys`), so a matching pair
  exists from one moment.
- **The dropped offseason event** `event/2026mnbt2` (the owner's decision of Thu
  2026-12-24: the file of an offseason event that left the season is dropped) leaves the
  index at the tick's window close of 2026 (Mon 2026-12-28), which removes every 2026 entry
  the season no longer renders; the blob collection, whose grace counts from the first
  nightly run that sees a file unnamed, deletes its object at the next nightly run, by Wed
  2026-12-30, before W2. Pages show its status line for an old link.
- **Live copies follow the clock.** Every watcher cycle syncs them, as the tick's gate does,
  so an event entering its window gets its live copy without waiting for a score.
- **Failures and no false alert.** Which group of sources is judged follows the switch
  record. Each source's lateness counts from the later of its last finish and the moment it
  last began to be judged, which every move of the record sets for the group it starts
  judging; the starter's calendar age counts the same way. So a stopped tick never reads as
  late, a source that returns after weeks is not late at once, and a new source is not late
  at birth. A judged source with no such moment is itself a failing item, so every ship
  writes the missing judging starts (`failure-init`) before it rolls the server. Under the
  Fallbacks rule, what stays broken or is lost until someone acts is a failure, not a note:
  a request list the starter refuses whole (`requests-refused`: no request is taken until it
  is mended), a request dropped because it asked a past-season run of a live season
  (`request-refused`), a past-season result the watcher refuses (`past-refused`, offered
  again each cycle) and a past-season run that ends without its result (`past-run-ended`,
  a run still going after an hour stopped as one; a window close dropped so makes the
  season's next run a window close).
  Calls tried again by themselves (an ask of TBA, a `/changed` or `/resync` the watcher
  refused, an instance that ended) stay notes. The uptime monitor's address does not change.
- **First start over production's full state.** The adoption copies the index (Google's
  `manifest.json`) into the watcher's manifest object, the row store's last-sent records and
  ledger, the past seasons' copy and every past season's tables, and only when the switch
  record says the tick wrote the index last. The watcher's first cycle then writes only
  files and rows whose content differs, expected near none, and the ship prints how many,
  with the row code the watcher builds with (its cycle line's `row_code`) beside the adopted
  records' (the tick's): when they differ the first cycle sends every row once.
- **Past-season runs write only their own keys.** A run writes its season's files under the
  season's epoch as the tick's rule decides (`unchanged`, `gap_filled` under the current
  epoch when nothing is there yet, or `advanced` to the next), its season's fixed-name files
  and its icon files and sheets (from a full fetch of its avatars, as the reprocess job
  does), and everything else under its own keys in the private bucket. The watcher installs
  the result (the past copy, the index header, the tables) when it applies it, holding the
  right, after the nightly pass's check has ended. So the nightly check and the running
  watcher always read the same past copy. A window close's result is the exception in
  timing, not in rule: it is handed over as soon as no pass runs, whatever the day, and no
  nightly pass starts while a window close is queued, running or not yet installed whole.
  **A result is never lost once a run has handed it over**: the grant keeps it until the
  watcher it was handed to reports its install finished (the season's rows sent, the index
  write that names the epoch and drops the season's entries made, the settled files
  written), and hands it to every next watcher until then (a watcher that stopped, was
  replaced at a deploy or restarted), whose install writes only what differs; a watcher
  stops by itself only once each result it was handed is installed and reported; an
  install's unwritten rows and index write are handed over again at every cycle until
  written; a result the watcher cannot install (an object it reads absent) is refused and
  stays a failure (`past-refused`). While a result of a season is kept, no run of that
  season starts, so a second run never writes files under an epoch pages already read.
- **The trailing season stays live until the past copy holds it.** After Dec 28 00:00 PT the
  watcher and the nightly pass keep computing the trailing season until its window close's
  result is installed (`past.live_years`), and the index keeps naming its files and its
  `trailing_year` until that install's index write: a watcher started in between (Dec 28 is
  a day without play, so the close's watcher is always a new one) holds what a running one
  holds and drops none of the season's rows or files.
- **On a night with no watcher running** the nightly pass compares the frozen set the last
  watcher wrote when it stopped, after its last writes; a watcher that ended uncleanly
  froze nothing, so the grant has the next watcher resynchronise, and it freezes at its own
  stop. The pass runs its health checks, icons, dated copies and recheck every night.
- **Restarts and deploys at any moment**: pages read static files and the API answers from
  the row store whether or not a watcher runs. A deploy hands over with no cycle left
  without a writer ([Lateness across a ship and a host restart](#lateness-across-a-ship-and-a-host-restart)).
  A host restart stops the watcher for its whole start, about 3 minutes measured, and the
  changes of those minutes reach clients up to about 6 minutes after TBA. That is over the
  5 minutes ([Choice: a host restart during play](#choice-a-host-restart-during-play)).
- **The nightly pass over a recorded match day** (the rehearsal's stand-in) leaves out the
  icons and the past season's recheck: they ask team media and past seasons' paths, and no
  match day's recording holds those. Every other path it asks still fails when the
  recording lacks it. In production the pass runs every step.
- **The container is 2 processors and 6 GiB** (the owner's decision of Thu 2026-12-24),
  until better data.
- **Records kept for understanding a problem from records alone**: the ship log's lines for
  each step of the switch and of a put-back; every version of the switch record; the
  adoption's line for each object copied; the grant's lines for every start, stop, handover
  and request; the watcher's run and cycle lines and its journals of each change seen and
  written; each night's frozen TBA answers, kept dated; each past-season run's lines; all
  kept, none thinned in advance.

## What the writer switch requires of the routing switch

The routing switch (planned for the evening of Thu 2026-12-24) must have been in force for
at least 24 hours before W2, through one daily sweep, with `make cutover-report` meeting
2 s and 5 s and the row store holding every season with no `row-store-owed` or
`row-store-differs` standing. It must be in place for three things the writer switch
removes the alternative to: the API answered from the row store (after W2 nothing writes
Google's tables, so the server's answers would go stale); the failure check and `/info`
passed through to the server until W3; and the 30 s send budget the watcher's sends are
sized for. The owner's decision of Thu 2026-12-24 puts both switches before the whole-day
real rehearsal.

## The observations made before W2

The rehearsal proves the watcher's behaviour, not every limit production meets. Before
W2, on rehearsal-named resources (the rehearsal's starter, containers and buckets), each
read from its own records and written into the details' table of outside systems as seen:

1. The production image at 2 processors and 6 GiB starts and reaches a ready watcher.
2. A container's run time: the nightly pass over production-sized live seasons, and a
   past-season run over the largest past season (2025), each to its end with no limit met;
   the past-season run's peak memory at 6 GiB (Google's reprocess job has 8 GiB).
3. Memory with containers at once: two watchers at 6 GiB through a handover, and a
   watcher, a nightly pass and a past-season run at once, started together without a
   refusal from the account.
4. The adoption's duration, from one run under `tick` (it writes only the private bucket's
   keys nothing in production reads before W2, and a second run writes only what changed),
   so W2's gap without a writer is known.

## The way back, and the point of no return

**The way back**, while Google exists: set `DATA_WRITER=tick` and ship. The ship asks the
grant to stand down (a `stand-down` request on the request list, which only the ship and the
rehearsal's removal may add). The grant then gives the right to no one, asks its watcher to
stop and stops any nightly pass or past-season run. The watcher finishes its writes and exits;
one not ended 180 s after its stop is destroyed. The ship waits until the grant's calendar
says `stood_down` (no instance running, no right held), then removes the starter. A starter
whose grant cannot answer (no script, or a grant that writes no calendar, as one deployed
without its secrets) is removed at once; one whose stand-down is not confirmed within 300 s is
removed all the same and the ship fails at the end ([Choice: a stand-down that is not
confirmed](#choice-a-stand-down-that-is-not-confirmed)). In both, the return waits the
watcher's lease (60 s) after the starter is gone. A way back left past its bound by one ship
is taken up by the next with a bound of its own. Then the ship runs
**the return job**, which copies into
Google what the watcher wrote that the tick reads (the row store's records, the past
seasons' record summaries, tables and epochs from past-season runs) and writes Google's
index only, leaving the index pages read as the watcher wrote it; sets the holder to `none`
only then; rolls the server with the refusal off; runs a full current-season cycle, whose
index replaces the watcher's, after which the switch record says the tick wrote last; and
only then resumes the five scheduler jobs, so no tick publishes from Google's state of the
switch. Until the
starter is removed the holder stays `required`, so the running watcher's sends are never
refused. No step of the way back raises a false alert: the tick's sources are judged from
the moment the record moves to `tick`.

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

## The ships, in time

| Ship | When | Gated by | What goes live |
|---|---|---|---|
| Season-file ship 2 | live Thu 2026-12-24 15:27 PT, release `bbcd0dc2` | (done) | Pages read the season figures files |
| The routing switch | planned for the evening of Thu 2026-12-24 | its own checks (DEPLOY.md §3) | The API answered from the row store |
| **W1** (one or more) | as the build merges | `make test`; `DATA_WRITER=tick` | The production watcher image built and pushed by every ship and its container settings checked; the server's refusal, the switch record and its judging, the new jobs' code, all inactive under `tick`. Nothing writes differently |
| Window close of 2026 | the first tick after Mon 2026-12-28 00:00 PT | the tick, by itself | 2026 retired under its epoch; its season figures file written; `event/2026mnbt2` unnamed, then deleted by the blob collection by Wed 2026-12-30 |
| The matching-files change | shipped Fri 2026-12-25 20:13 PT, release `6e0356c3cf41` | the season-file work's tests | Pages join only matching files |
| Season-file ship 3 | earliest Fri 2027-01-01 20:14 PT | 7 days from season-file ship 2's `shipped` line with no ship of pages reading the old fields since; 7 days from the matching-files change's `shipped` line | The old fields leave live seasons' files; `SEASON_WIDE_FIELDS` removed |
| **W2: the writer switch** | a day without play, after all of its gates | season-file ship 3 shipped; 2026's window close in the index; the routing switch in force 24 h; the four observations; units 1 to 5 shipped in W1 | `DATA_WRITER=watcher`: the switch record moves through the switch, the server refuses writes, the scheduler jobs pause, the adoption runs, the holder becomes `required`, the production starter runs and its watcher writes production |
| **W3** | after W2, when unit 6 merges | W2 | The failure check and `/info` answered by the API Worker; the server's routes for them removed. The first production handover of the write right, unless an earlier ship after W2 was |
| TBA calibration | before week 0 of 2027 | — | The watcher's ask pattern against TBA for ten minutes, read from its lines: TBA's rate moves from believed to seen |
| **G1** | after the rehearsal and week 2 of 2027's events | the point of no return's first two conditions | `make ship` stops building and rolling the server and deploying the rehearsal's Google parts; billing figures from Cloudflare; the removal and the nightly pass's write right for it begin. Google is left idle and intact: the way back is to revert G1 and ship |
| **G2** | 7 days after G1, on the owner's yes | every condition of the point of no return | The Google project deleted, Google's code and documents removed |

**W2 waits for season-file ship 3.** Waiting costs about four days of the tick in the
offseason (window close is Mon 2026-12-28, season-file ship 3 Fri 2027-01-01 at the
earliest), when no score is played and the write volume either way is near nothing, and
it costs a few dollars of Google's bill. It buys one fewer moving part: the production
watcher only ever writes the set the rehearsal proved, the starter's `SEASON_WIDE_FIELDS`
handling never meets production, and season-file ship 3 is an ordinary tick ship rather
than a watcher handover. `writer-switch` refuses to begin while the release still has the
setting, so the order holds whatever merges first.

**The order to retire Google**: the jobs move at W2; the failure check and `/info` at W3;
the rehearsal runs on its Google parts and passes; weeks 1 and 2 of 2027 run on the
watcher; G1 stops deploying to Google; seven idle days; **ask the owner before deleting
the project**; G2.

## Lateness across a ship and a host restart

**A host restart, measured.** In the short measurement the deliberate restart (the busy
Saturday, Fri 2026-12-25 04:52 PT) destroyed the running watcher, as a host restart does. Its
first write came 192 s after the restart was asked. The changes of that gap reached the API up
to 361 s after TBA posted them, a loaded page 376 s and a page inside an open visit 436 s, all
measured. Where the 192 s went, from the watchers' cycle lines (12:52 to 12:56 UTC):

| Part | Seconds | Mark |
|---|---|---|
| The grant sees the end, starts a container, the process starts | about 70 | derived: from the restart to the rebuild's start (the first cycle's start, 12:55:01 UTC, less the rebuild) |
| The rebuild | 83.5 | measured |
| The first cycle until its rows are handed over (asking 6.7, computing 25.2, finding changed rows 6.4) | about 38 | measured |
| To the first write | 192 | measured |

TBA's own cache (61 s) comes in front, and the send and the API Worker's cache after.

**A ship, as built now.** A ship hands the write right over. The new release's watcher starts
and rebuilds beside the old one, which keeps writing, so the container's start and the
rebuild add no lateness. The grant then asks the old watcher to stop. The old watcher hands
over the cycle in progress when `/stop` arrives, finishes its writes, freezes and exits; the
grant frees the right when its container ends. The new watcher takes the right during its
cycle in progress, reads the records again and hands that cycle's work over. No cycle is
left without a writer (`test_watcher_deploy_gap.py`, counted in cycles of the test's
clock). What a ship adds is believed, not measured: the old watcher's last drain and freeze,
and a new watcher's first writing cycle, which renders every file again after reading the
records (10.8 s against 3.3 s: the restarted watcher's first cycle line, `render_s` 10.83 at
Fri 2026-12-25 04:55 PT, read from Sentry's cycle lines, against the busy Saturday's median
`render_s` in the findings). That comes
to about 10 to 20 s on a change's lateness, inside the 5 minutes at the slowest steady figure
measured (211 s to the API). The measurement saw no hand-over, since its restarts stop the
old instance first. A rehearsal run that redeploys the starter with a new release mid-run
would measure one.

## Choice: a host restart during play

**What it is.** Cloudflare restarts the host under a container at irregular times and
documents no rate; none was seen in about 5 hours of watcher containers (Thu 12-24 23:26 to
Fri 12-25 02:04 PT and 02:43 to 05:02 PT). The watcher then
ends. The grant starts a new one, which rebuilds before it writes.

**Today.** As measured above: 192 s without a writer. Changes posted in that gap reach the
API up to 361 s after TBA and a page inside a visit up to 436 s, over the 5 minutes, once per
restart. Nothing is lost: the new watcher reads the records and writes every difference.

| | (a) Accept, as built | (b) A standby watcher on watch days | (c) A faster restart |
|---|---|---|---|
| A change in a restart's gap | up to about 6 minutes to the API, 7 inside a visit | seconds later | about 30 s sooner than (a), believed: the grant starts the new instance as soon as the old one's end is reported, not at its next alarm; still over 5 minutes |
| Cost a year | $0 | $178 to $251 more ([the watcher's Choice 3](2026-12-23-match-day-watcher-design.md#choice-3-a-second-watcher-on-standby)): the high end $735, $61 a month, over $50 | $0 |
| What a visitor sees | after a restart, scores of those minutes late by about 3 minutes more than usual (2.5 to 3.5 measured: 361 s to the API against 151 s median and 211 s slowest in steady running; a page loaded 376 s against 211 s; inside a visit 436 s against 271 s) | nothing | as (a), about 30 s less |

**Recommendation: (a)**, and count restarts in weeks 1 and 2 of 2027 (each is an
`instance-ended` line of the grant and a gap in the source `watcher`). Option (b) breaks the
$50-a-month requirement at the high end. Option (c) does not reach the 5 minutes on the
measured figures, so it is not built. Not known: the restart rate, and the start time on the
faster kind of host (54 to 63 s measured earlier on fast hosts, which would bring (a) near
the 5 minutes).

## Choice: a stand-down that is not confirmed

**What it is.** On the way back and on a put-back, the ship asks the grant to stand down and
waits for its calendar to say `stood_down` before it removes the starter. The grant destroys a
watcher that has not ended 180 s after its stop, so a grant that cycles normally confirms
within its next alarms. What is left is a grant that cycles but never confirms. Its calendar is
fresh, but it never says `stood_down`. The causes are not known; none has been seen. One
example would be a calendar write that keeps failing while the alarm runs.

**Today, as built.** After 300 s without the confirmation the ship deletes the starter all the
same. It waits until neither the script nor the application is listed, then waits the watcher's
lease (60 s). It then returns the tick (the return job, the holder `none`, the roll, the full
cycle, the jobs) and ends `ship: failed (writer-switch)` with the record a settled tick. The
step's bound is 600 s.

| | (a) Remove without the confirmation, as built | (b) Stop and wait for a person |
|---|---|---|
| Who writes after the ship | the tick | nobody: the grant gives no right after the stand-down, and the tick stays off |
| Two writers | no, provided a deleted grant answers no renewal; seen once, when the lingering watcher wrote no row and no file | no |
| The failure check | the tick's group, healthy once the full cycle has run | 503 (`returning` past its bound) until someone acts |
| What the owner does | reads why the ship failed | deletes the starter by hand, then ships |
| What a visitor sees | data current again within the tick's cycle | data frozen until someone acts |

**Recommendation: (a)**, as built. It is the safe default the requirements ask for: the tick
is put back, there are never two writers on the evidence there is, and there is never a
writerless state behind a healthy check. **Not known:** whether a deleted grant always stops
answering renewals at once. One deletion was seen, in which the lingering watcher wrote
nothing. If that ever fails, the row store refuses the older holder, and the index and
records are written only over their ETag.

## Cost

At 2 processors and 6 GiB, on 2026's calendar, from
[the architecture page](https://github.com/chondl/statbotics/blob/docs/soc-progress-6/docs/superpowers/plans/2026-12-24-match-day-architecture.md#4-likely-cost)
plus what this design adds (past-season runs, the nightly recheck of past seasons, dated
frozen answers: $0 to $4; superseded files kept from W2 to G1: at most about $2.22 a month,
$0 to $6 in all):

| | Low | Middle | High |
|---|---|---|---|
| The year | $321 | $385 | $484 |
| A month | $27 | $32 | $40 |

If Cloudflare bills two processors only at its listed 8 GiB size, $73 more: the high end
$557, $46 a month. Under $50 a month at every point. Google's own bill continues until G2.

A deleted starter's container keeps running, and billing, for 10.5 to 15 minutes. Seen: a
6 GiB instance billed each minute after both of the measurement's removals. At 2 processors
and 6 GiB that is about $0.01 of memory and at most $0.04 of processor time a removal, under
$0.05, derived from the list prices. Production removes its starter only on a put-back or a
way back. It removes it after the grant has stood down, when the watcher has already exited,
so a lingering container bills only when no grant could answer or none confirmed: under $0.05
each time. The rehearsal's removal (`watcher-remove`) stands its starter down the same way
first, so a rehearsal run bills none either.

## Risks

| Risk | What is done |
|---|---|
| The watcher's first production start finds a state the rehearsal never had | The adoption copies production's state; the first cycle's writes are printed; the nightly pass compares everything that night |
| A writer switch fails part way | The put-back makes the tick the writer again in the same step; the next ship starts again from the record |
| A limit no rehearsal met (run time, memory at once) | The four observations before W2 |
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
| The past copy written by every reprocess | The watcher design's details and `seed_copy.py`: made by the adoption, installed by the watcher from each past-season run's result |
| "Nothing at Google" beside jobs left at Google | The watcher design's constraint 5: after the writer switch nothing at Google writes |
| "Ship 2" in two series | This design's ships are W1 to W3 and G1, G2; the season-file ships keep their full name |

## Adversarial review (folded in)

Three reviews: two of the first draft (one grounded in the code, one on external systems
and failure modes) and one independent review of the second draft (verdict "build after
changes": one High, seven Medium, nine Low). Each lens's disposition and the reasoning are
in [the details](2026-12-24-watcher-in-production-design-details.md#adversarial-review-folded-in).

**From the first two reviews**, each now in the design:

1. A new source would be late at birth: lateness counts from when a source began to be
   judged.
2. Live copies did not follow the clock: every cycle syncs them.
3. Any Google reprocess writes `manifest.bin`: past seasons are recomputed only by
   past-season runs, which name nothing in the index themselves.
4. The two images may build rows under different code versions: the adoption prints both;
   a difference costs one whole send.
5. The watcher's manifest object was keyed by the current season: it becomes one key,
   `watcher/manifest.json`.
6. A past-season result applied on a match day would add a whole render to one cycle: the
   grant hands it over at night or on a day without play.

**From the independent review**, each checked against the code it cites:

- **H1, a drain that can never pass and a failed switch with no writer** (confirmed:
  `last_finished` is set only on a normal end, `failures/__init__.py` `_apply_end`; the
  verdict judges `starter` only with a calendar and `watcher` only on a watch day with a
  finish). A run is open only until its start plus its source's open window; any failure of
  the switch puts the tick back in the same step; the switch record's `switching` value is
  judged, so the check is 503 while no writer runs; the drain's test asserts the put-back's
  end state.
- **M1, a precondition that is never true** (confirmed: `trailing.trailing_year()` is
  `CURR_YEAR - 1`): `writer-switch` reads the index's own `trailing_year` and its 2026
  entries.
- **M2, false alerts on the way back** (confirmed: `no-finish` counts from the last finish
  when there is one): lateness from the later of the last finish and the judging start,
  which each move of the record sets; the calendar's age the same.
- **M3, the holder `none` while the watcher writes** (confirmed: `deploy-api-worker` runs
  before `roll`, and `checkHolder` refuses a holder under `none`): the holder follows the
  switch record and becomes `none` only after the starter's removal.
- **M4, an index adopted on an inferred state**: the switch record, and the adoption refuses
  unless it says the tick wrote last.
- **M5, a false `watcher-differs` after a past-season run** (confirmed: `nightly.check`
  reads `Past.read(store)` at its start): runs write under their own keys; the watcher
  installs the result.
- **M6, the removal's definition**: taken in the reviewer's simpler form. No removal before
  G1, which also removes the return job's restore branch and the earlier finding that the
  way back could name deleted files. Cost: at most about $2.22 a month of superseded files,
  $0 to $6 in all. The removal's rules (the families it may touch, a dated index copy at
  least 7 days old, no past-season run while it runs) are G1's design input.
- **M7, the season-file ships not placed**: placed in the timeline; W2 waits for
  season-file ship 3. Half rejected: the evidence that the season figures fill is still to
  come is out of date. The fill ran and wrote its marker before season-file ship 2, whose
  `pages-precondition` requires every season's file, so no past-season run will find a file
  missing.
- **L1** the refusal's list lacked three routes: they are added, and the test finds entry
  points by walking calls. **L2** `/info` between W2 and W3 reads Google's epochs: DEPLOY.md
  says so, and W3 follows W2. **L3** a judged source with no start is a failing item.
  **L4** the handover's bound counts from when this release's handover begins. **L5** the
  first watcher is asked for by a resynchronisation on the request list. **L6** a
  past-season run that ends without a result is a `past-season-run` failure and runs once
  more. **L7** every W1 checks the production container's settings with `--check watcher`.
  **L8** a calibration run against TBA before week 0. **L9** the adoption is run and timed
  once under `tick` before W2.
- **Unit 7** (pages' 30 s copies) is not needed for the switch: the 5-minute requirement
  holds at 60 s. It leaves this design for [the backlog](../backlog.md).
- **Rejected**: nothing else. The review's note that W3 need not precede kickoff is taken:
  W3 has no date.

**From the build (the joining step of units 1 to 5, Thu 2026-12-24)**, each settled in the
code with a test:

- **A false `watcher-differs` between a trailing window's close and the install of its
  window-close result**: the watcher keeps the retiring season as last computed (its team
  years in the teams) until the install, while the nightly pass, computing only the live
  seasons over a past copy that lacks it, reads every team as different. Holding the season
  in the pass from its frozen answers was tried and rejected: recomputed after the close it
  is not the season the watcher holds. Settled in timing: the close's result is handed over
  at once whatever the day, and no pass starts until it is installed.
- **A past-season run wrote no icons**, so under the watcher no command could rebuild a past
  season's lost icon file: the run writes them, as the reprocess job does.
- **The epoch decision's third value**: the run follows the tick's rule, `gap_filled`
  included, which is what makes a window close by a run equal the tick's; the contract's
  line names all three.
- **A starter deploy that fails part way**: the put-back read a flag of its own process, so
  a ship that died during the deploy left a starter the next ship did not remove. The removal
  now follows from the record alone (holder `required`, no starter named).
- **The watcher's row code at the first cycle** was read from the teams table's record,
  which holds the watcher's code only once every row was sent again: the watcher's cycle line
  carries it.
- **An install's forced index write retried only by a cycle that rendered**: it is handed
  over again at every cycle until written.
- **The starter's new notes**: a refused request list, a dropped request and a refused result
  are failures (the Fallbacks rule: what stays broken until someone acts is visible where
  failures are); an instance that ended stays a note beside `past-run-ended`.
- **The adoption and the return job would be refused** under `WATCHER_RUNS=starter`, at the
  very steps that run them: they are left unrefused by the contract, and the walk of entry
  points finds the writer switch's jobs too.
- **`failure-init` ran after the roll**, so the first server judging by the switch record
  would have found every tick source without its judging start (`no-start`, a false alert):
  it runs before the roll.
- **Cloudflare's v4 object interface ignores conditional writes** (calibrated Thu
  2026-12-24: a stale `If-Match` and `If-None-Match: *` over an existing object answered 200
  and wrote), so the switch record, the rig's additions to the request list and the judging
  starts were not conditional at Cloudflare. The rig's `r2_api.put_conditional` writes them
  through R2's S3 interface, signed with the S3 key it derives in memory from the deploy
  token (the pair production's server already holds; no new credential), which refuses a
  condition that does not hold with 412 and writes nothing (calibrated Thu 2026-12-24 on the
  private bucket; answers in the rig's `testdata/r2/s3-conditional-*.json`). Reads stay on
  the v4 interface, whose ETag is the one the S3 interface compares.

**From the second review of the build (the part that runs from W2; verdict "not ready for
W2")**, each reproduced by a contained test that failed first (a watcher started fresh, a
night with no watcher; the details name them), each now in the design:

- **H1** a past-season result was held only in one watcher's memory once the grant had let it
  go: the grant keeps it until the watcher reports its install finished and hands it to every
  next watcher; a watcher does not stop by itself with an install owed; a result it cannot
  install is refused.
- **H2** the nightly pass failed on every night with no watcher (nothing frozen): a watcher
  freezes at its stop, after its last writes; an unclean end brings a resynchronisation.
- **H3** a watcher started after Dec 28 and before the close's install dropped the retiring
  season: the trailing season stays live until the past copy holds it.
- **M1, M2** the return job replaced the pages' index with Google's of W2 and left the record
  summaries old: it writes Google's index only and returns the summaries; the full cycle runs
  before the scheduler jobs resume.
- **M3** a season once run was queued again at every recheck: a run stores its season's own
  paths only. **M4** two runs of a season could write under one epoch pages read: no run of a
  season while a result of it is kept.
- **L1 to L6**: the icons' full-fetch record read again on a lost write; the recheck's cursor
  kept on a season not queued; `/freeze` after the writes drain and never during an install;
  a run stopped after an hour; a dropped window close owed to the season's next run; a
  request equal to one queued dropped.
- **Found while fixing**: a watcher forgot every season's records at each season's load, so
  with two live seasons, and at every past season's rows, its next record write was refused
  as another writer's; a load now forgets only its own season's.

## Differences from the code as built

- `ship.env` gains `DATA_WRITER`; the Makefile derives `WATCHER_RUNS` (in the roll's and the
  jobs' settings) from it, and the production API Worker's `ROW_STORE_HOLDER` from the switch
  record, in place of the fixed `none`; `make ship` gains the steps `writer-switch`,
  `watcher-image`, `starter-deploy` and `handover-check`, and a production watcher deploy
  accepting production names only.
- `backend/src/settings.py` gains the refusal; every writing entry point calls it, the
  routes `reset_all_years`, `update_trailing_year` and `close_trailing_year` among them.
- `backend/src/failures/`: judging by the switch record; lateness from the later of the last
  finish and the judging start; a judged source without a start fails; a source
  `writer-switch` and a source `past-season-run`; per-source starts in
  `failures/_started.json`.
- `backend/src/watcher/`: `adopt.py`, `past_run.py`, `return_to_tick.py`; the watcher syncs
  live copies every cycle and installs a past-season result; the nightly pass gains the past
  recheck, icons, health checks, dated frozen answers and dated index copies.
- `watcher-starter/`: production names, past-season runs, the request list, results handed
  to the watcher.
- `api-worker/`: answers the failure check and `/info` from the private bucket (W3).
- At G1: the removal and the nightly pass's write right for it.
- Documents: the corrections above; DEPLOY.md and DATA-REFRESH.md for the new steps.

Built by units 1 to 5 and joined on Thu 2026-12-24; the second review's fixes then changed:

- The way back's steps: `full-cycle` before `resumed` (the switch record's contract, both
  `writer_state.py`, DEPLOY.md §1, the plan's interface 13).
- The grant's contract with the watcher: `GET /past`, the installs' report, and `POST /past`
  answered 409 for a result that cannot be installed (`watcher_grant_contract.json`,
  `past_runs.report`).
- `storage.update_manifest` takes `index=False`, used by the return job alone; under
  `DATA_WRITER=tick` every write publishes the R2 index as before.

Changed before W2, after the short measurement (Fri 2026-12-25) and the review of its pull
request:

- The way back's step 1: the stand-down before the starter's removal (a `stand-down` request,
  asked only by `writer-switch` and `watcher-remove`, in `watcher_requests_contract.json`,
  `requests_list.py`, `requests.ts`, the nightly pass's `sweep.py`; `--request` refuses it; the
  grant's `standDown`, which destroys a watcher not ended 180 s after its stop, and its
  calendar's `stood_down`, `watcher_grant_contract.json`). `writer_switch.py`
  `_remove_starter` waits for the calendar when a grant cycles. It removes the starter at once
  when none can answer, and after 300 s without confirmation, failing the ship at the end. In
  both of those cases it waits the watcher's lease after the starter is gone. The step's bound
  is 600 s (`WRITER_SWITCH_STARTER_GONE_S`, was 300).
- A way back left past its bound is resumed by the next ship with a bound of its own
  (`writer_state.resume`).
- The watcher's cycle: a `/stop` during a cycle takes effect after it, and a cycle that began
  without the right takes it before its hand-over if it came free (`watcher.cycle`).
- The nightly pass over a recorded match day leaves out the icons and the recheck
  (`nightly.recorded_match_day`).
- The rehearsal's removal of its starter stands it down first (`matchday_watcher.py`
  `stand_down`, before `remove`). A starter whose grant cycles and does not stand down within
  300 s is not removed. One whose grant cannot answer is removed at once.
- The rehearsal's starting data empties the row store's seasons without tables and its teams
  after the setup and before the morning (`matchday.row_store_empty`, run as the fill job):
  the setup empties the row store's records but not the row store, so the morning's checks
  answered `row-store-differs` against the previous run's rows (the measurement's four 500s).
- Still to correct in other documents: the match-day watcher's details and backend
  CLAUDE.md, "The match-day watcher", to say that a watcher freezes at its stop, that the
  trailing season stays live until the past copy holds it, and that a watcher started for a
  change stops only once each past-season result it was handed is installed and reported.
