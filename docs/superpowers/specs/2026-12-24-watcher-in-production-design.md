# The watcher in production, and Google retired

Written Thu 2026-12-24 (Pacific), revised the same day after an adversarial review, and on
Fri 2026-12-25 for the owner's decisions (the writer switch before season-file ship 3; a
host restart's lateness accepted). How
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
  the switch record before the next starts: the switch checks from the switch record that
  the tick wrote the index last, and prints what it starts from (the trailing season the
  index still names, and whether this release writes the old fields embedded or left out);
  the server is rolled with the refusal on; the five Cloud Scheduler jobs are paused (no
  pause window, so nothing is hidden); the ship waits until no tick or job run is open, a
  run counting as open only until its start plus its source's open window (the service's
  request limit, 3,600 s); the adoption copies
  the index, the row store's records and the past seasons; the production API Worker's
  holder becomes `required`; the production starter is deployed with a resynchronisation
  queued on the request list and armed at once (its grant's first alarm set by the deploy,
  not left to the Worker's cron); the ship waits for the first watcher's first cycle.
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
| The season figures fill | Not needed: it ran before season-file ship 2 (its marker is present, and season-file ship 2's `pages-precondition` passed). 2026's file is written under its epoch by 2026's window close (the tick's or a past-season run's, below); later seasons' by the past-season run with `close`; a past season recomputed again gets it with every other file of its new epoch |
| `make reprocess-curr-year`, `update-curr-year` | A resynchronisation through the request list |
| Window close of the trailing season | A past-season run with `close`, which the grant queues at Dec 28 00:00 PT. 2026's is the tick's only if the writer switch comes after the tick has closed it ([2026's window close in either order](#2026s-window-close-in-either-order)) |
| Health checks, every cycle | The nightly pass and every past-season run |
| Blob collection, nightly | Nothing until G1: superseded files are kept. From G1, the removal, in May and December |
| The past seasons' copy | Made by the adoption, installed by the watcher from each past-season run's result |
| Failure check and `/info` | The server through the API Worker until W3, then the API Worker itself |

- **What the production watcher writes per score.** Which fields a release writes is decided
  in one place, the release's `SEASON_WIDE_FIELDS` (`settings.season_wide_left_out()`, read by
  every writer of the tick and the watcher alike), which no production process is given: a
  release before season-file ship 3 writes the old fields embedded, the release of ship 3
  leaves them out, and the rehearsal, which is given `left_out`, keeps writing as after ship
  3. So a watcher started before season-file ship 3 writes live seasons' files byte-equal to
  the tick's, and the pages' retained builds and the rule "prepared files change only by
  adding" hold exactly as under the tick. Its cost is the embedded set: for one
  qualification score of the recorded season 2,212 files and 2,267 writes, 60 purge
  addresses in 2 requests and 2,658 rows, against 45 files, 60 writes and 20 purge addresses
  left out, the rows the same (measured Fri 2026-12-25, `make season-file-volume
  SEASON_WIDE_FIELDS=embedded`). **Nothing is given up while no score is played**: no 2026
  event is in its window (production's index of Sun 2026-12-20 names only 2026orbb's, which
  ended Tue 2026-12-22 04:00 PT), and the first 2027 event is the preseason event 2027mnbt on
  Sat 2027-02-20, the first
  season event 2027isde1 on Sun 2027-02-28, then week 1 from Wed 2027-03-03 (TBA's event list
  of Thu 2026-12-10, `backend/tests/data/tba/events/2027.json`), weeks after season-file ship
  3's earliest date. A score played before ship 3 would cost 2,207 writes more (about $0.01)
  and, by the season-file design's estimate, about 25 s more on a loaded page's lateness
  (about 143 s against 118 s), inside the 5 minutes.
- **Season-file ship 3 under the watcher** is an ordinary ship, a hand-over of the write
  right to a watcher of the new release, whose first cycle renders every file and writes
  those whose bytes differ: every event file and team file of the live season, which lose the
  old fields, and the season figures file, whose event digests follow them, with their live
  copies and the index ([Season-file ship 3 under the watcher](#season-file-ship-3-under-the-watcher)).
- **Pages join only matching files** (the owner's decision of Thu 2026-12-24): a page draws
  an event from an event file and a season figures file of the same publish, reading again
  the one that is older until they match, and each such wait is one log line of the pages
  project, counted. It is built in the season-file work and ships before season-file ship 3.
  What it needs of this design: the watcher writes a score's event file and its season
  figures file in the same batch of its own files (`watcher.own_keys`), so a matching pair
  exists from one moment.
- **The dropped offseason event** `event/2026mnbt2` (the owner's decision of Thu
  2026-12-24: the file of an offseason event that left the season is dropped) leaves the
  index at 2026's window close, the tick's or a past-season run's, either of which removes
  every 2026 entry the season no longer renders. Its object is deleted by the blob
  collection, whose grace counts from the first nightly run that sees a file unnamed, while
  the tick's jobs still run (by Wed 2026-12-30 when the switch comes later); after the switch
  it is kept, unnamed, until G1's removal. Pages show its status line for an old link.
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
  records' (the tick's): when they differ the first cycle builds every row again and sends
  those whose bytes differ (none when the two codes make the same bytes).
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
- **On a night with a watcher running** (a watch day across 03:00 Pacific, as events abroad
  make it) the grant asks the watcher to freeze and reads back that it did: the ask is
  answered at once, the watcher freezes between two cycles, and the pass starts at the alarm
  that reads the freeze done, about one cycle after 03:00. No request waits for the freeze: a
  call held open for it waits for the cycle in progress and the pause after it, up to 31 s
  over the whole 2026 season against the grant's 10 s bound, though the freeze itself takes
  under a second (measured, the details' "The nightly pass on a night with a watcher
  running").
- **Restarts and deploys at any moment**: pages read static files and the API answers from
  the row store whether or not a watcher runs. A deploy hands over with no cycle left
  without a writer ([Lateness across a ship and a host restart](#lateness-across-a-ship-and-a-host-restart)).
  A host restart stops the watcher for its whole start, about 3 minutes measured, and the
  changes of those minutes reach clients up to about 6 minutes after TBA. That is over the
  5 minutes, accepted by the owner, and restarts are counted in weeks 1 and 2 of 2027 ([A
  host restart during play: accepted](#a-host-restart-during-play-accepted)).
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

## W2's gates after the observations

The observations ran on Sat 2026-12-26 on rehearsal-named resources (the details' "Outside
systems" table holds each mark). W2 is gated on the fixes they called for being shipped in a
W1: every ETag a conditional write is made over read at R2's S3 interface (the v4 read gives
JSON objects of 51 bytes or more a weak ETag, which the S3 interface refuses, so W2's first
move of the switch record would have failed); the starter purging live copies whose names
carry `=` (refused, they would stand as `purge-failed` under the watcher); the freeze asked
and then confirmed, so a nightly pass starts beside a running watcher; the starter armed at
deploy; a freeze never used across past-season work that came after its ask; and the way back
keeping every row store debt no watcher cycle proved paid. Three observations remain for the
next observation run, none gating W2, since W2 queues no past-season run, no watch window opens
at 03:00 Pacific in January, and a slow arm fails the switch visibly with the tick put back: a
past-season run over 2025 to its end with its peak memory at 6 GiB; a watcher, a nightly pass
and a past-season run at once; and the seconds from a starter's deploy to its answered arm on a
newly turned-on workers.dev address. The stand-in now serves a past season's recording and the
rehearsal can ask the run, so that run can show all three. A further gate, enforced by
`writer-switch-prepare`, which refuses the switch with its line while Google's row store ledger
owes anything: the adoption copies that ledger and no watcher pays a past season's debt, so
the switch begins only from a ledger the tick has paid (the daily sweep pays every entry).

**W2's gap without a writer**, from the tick's last write (the jobs paused, the drain ended)
to the watcher's first writes, on a day without play:

| Step | Seconds | Mark |
|---|---|---|
| The adoption: the job's creation and execution | 350 to 367 | seen, twice |
| The holder set and read back | about 5 | derived from the rehearsal's holder step |
| The `resync` request and the starter's deploy with its six secrets | 18 to 23 | seen, the handovers' deploys |
| The arm and the grant's first alarm | a few | believed |
| The container's start and rebuild until ready | 131 | seen, alarm to ready, twice |
| The first cycle until its rows and files are handed over | about 38 | seen |
| **The gap** | **about 545 to 570, 9 to 9.5 minutes** | derived |

The adoption is two thirds of it. Before the arm, the first alarm waited for the Worker's cron,
8.0 and 9.5 minutes after a deploy (seen), which made the gap 15 to 19 minutes and left the
first-cycle bound (`WRITER_SWITCH_FIRST_CYCLE_S`, 900 s from the starter's deploy) 160 to
250 s to spare; armed, the bound holds about 190 s of work and about 710 s to spare
(derived). A change at TBA in the gap reaches the site at the first cycle.

**The first cycle's rows.** The first cycle sends only rows whose bytes differ from the adopted
records', none on a day without play (derived): the observations' resend of every row (47,780
rows in 52.6 s) came from the rehearsal's setup emptying the watcher's records, and their two
row codes from the two seasons they were computed for. Were every row sent, about 53 s at the
rate seen; nothing judged under the watcher counts a row debt, so no alert follows either way,
and the API answers the same bytes throughout (the details' "The first start over
production's full state").

**What can mail the owner.** Two things mail: Sentry's uptime monitor on the failure check
(after two failed calls in a row, 5 minutes apart, and again on recovery), and a Sentry error,
which a newly failing source, an exception that ends a run (`run-failed`) and a route error
each send once.

- *During a switch* the failure check judges `writer-switch` alone, late only once the
  record's step outlives its bound: a switch whose steps keep their bounds answers 200
  throughout, and the roll's new revision loses at most one call, which does not mail. An
  adoption that raises sends `run-failed`. A step that fails or outlives its bound puts the
  tick back; the uptime monitor mails only if the record's bound passes first (a ship's
  process that died mid-step).
- *Once the record is `watcher`* the judged group starts from that moment (no lateness at
  birth). A newly failing source of the group mails: `starter` (`purge-failed`, a request list
  refused, a request dropped, a result refused), `watcher` (`watcher-differs` from the first
  night's pass, `watcher-lease-lost`, late only inside a watch window), `watcher-nightly`
  (late 26 h after its last pass, or failed), `past-season-run` (`past-run-ended`, as for
  2026's window close when the switch comes before Mon 2026-12-28). Notes (`instance-ended`,
  `freeze-refused`, `ready-refused`, TBA's notes) do not mail.
- *During a put-back or the way back* the failure check judges `writer-switch` alone until the
  record settles at `tick`, as above; the return job and the full cycle each send `run-failed`
  if they raise. Once at `tick`, the tick's sources are judged from that moment, and the full
  cycle and the first ticks publish against the watcher's returned records and a ledger
  holding only what no watcher cycle proved paid, each kept debt counted from the return
  (owing nothing when the switch began, which `writer-switch-prepare` requires), so no
  `row-store-owed` follows from the switch's ledger. A failure that already
  stood in a tick source's record before the switch, still within its visibility, stands again
  (one uptime mail if it makes the check 503; its Sentry error was sent when it was first
  recorded).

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
index only, leaving the index pages read as the watcher wrote it; each past season whose
tables it returns is owed in the row store's ledger, written before that index write (an
install writes a season's tables before it sends their rows, and the watcher keeps no ledger,
so a way back taken mid-install leaves those rows owed, paid by the daily sweep from the
returned tables, `row-store-owed` after 26 h), and writes that season's fixed-name files (its
record files and Events order files) from the returned tables with the tick's builders, which
an install writes only after its index write; sets the holder to `none`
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
| Window close of 2026 | Mon 2026-12-28 00:00 PT: the first tick after it, or, when the writer switch came before, the past-season run the grant queues | the writer of the moment, by itself | 2026 retired under its epoch; its season figures file written; `event/2026mnbt2` unnamed (its object deleted by the blob collection while the tick's jobs run, by Wed 2026-12-30, else kept until G1) |
| The matching-files change | shipped Fri 2026-12-25 20:13 PT, release `6e0356c3cf41` | the season-file work's tests | Pages join only matching files |
| Season-file ship 3 | earliest Fri 2027-01-01 20:14 PT, before or after W2 | 7 days from season-file ship 2's `shipped` line with no ship of pages reading the old fields since; 7 days from the matching-files change's `shipped` line | The old fields leave live seasons' files; `SEASON_WIDE_FIELDS` removed. Under the watcher, a hand-over whose first cycle rewrites the live season's event and team files |
| **W2: the writer switch** | a day without play, after all of its gates | the routing switch in force 24 h through one daily sweep; the four observations, and the fixes they called for shipped in a W1 ([W2's gates after the observations](#w2s-gates-after-the-observations)); units 1 to 5 shipped in W1 | `DATA_WRITER=watcher`: the switch record moves through the switch, the server refuses writes, the scheduler jobs pause, the adoption runs, the holder becomes `required`, the production starter runs and its watcher writes production |
| **W3** | after W2, when unit 6 merges | W2 | The failure check and `/info` answered by the API Worker; the server's routes for them removed. The first production handover of the write right, unless an earlier ship after W2 was |
| TBA calibration | before week 0 of 2027 | — | The watcher's ask pattern against TBA for ten minutes, read from its lines: TBA's rate moves from believed to seen |
| **G1** | after the rehearsal and week 2 of 2027's events | the point of no return's first two conditions | `make ship` stops building and rolling the server and deploying the rehearsal's Google parts; billing figures from Cloudflare; the removal and the nightly pass's write right for it begin. Google is left idle and intact: the way back is to revert G1 and ship |
| **G2** | 7 days after G1, on the owner's yes | every condition of the point of no return | The Google project deleted, Google's code and documents removed |

**W2 waits neither for season-file ship 3 nor for 2026's window close** (the owner's
decision of Fri 2026-12-25: there are no events or matches, so the old fields in the files
do not matter). A watcher started before season-file ship 3 writes the old fields
embedded, as the tick does; season-file ship 3 is then a hand-over (below). A switch before
Mon 2026-12-28 00:00 PT leaves 2026's window close to a past-season run (below).

**The order to retire Google**: the jobs move at W2; the failure check and `/info` at W3;
the rehearsal runs on its Google parts and passes; weeks 1 and 2 of 2027 run on the
watcher; G1 stops deploying to Google; seven idle days; **ask the owner before deleting
the project**; G2.

### Season-file ship 3 under the watcher

The ship is the season-file design's ship 3 unchanged: the same 7-day rules from season-file
ship 2's and the matching ship's `shipped` lines, and `check-prepared` naming each live
season's season figures file as naming the index's digest of every event file, none waiting
for `event_digests`. Under the watcher its `starter-deploy` hands the write right to a
watcher of the new release, which leaves the old fields out. That watcher rebuilds, reads
the index and records the old one wrote, and renders every file at its first cycle (a new
process holds no earlier objects), writing those whose bytes differ: every event file and
team file of the live season, the season figures file, whose `event_digests` name the new
event files' digests in the same index write, the live copies of those that have one, and
the index. As at every ship of a new release it builds every row again under the new code
version (about 40,000 for 2027) and sends those whose bytes differ: none, since ship 3
changes no row. The result equals the tick's own full cycle after ship 3, every
row and every file byte for byte (`test_watcher_ship_3.py`, the hand-over from an embedded
watcher to a left-out one on the recorded slice: 5 event files, 128 team files, the season
figures file and 3 live copies, no failure and no note). On production's index of Sun
2026-12-20, after 2026's window close, that is the 224 event files of 2027 and the 8,597 team
files, about 8,820 files and as many Class A writes (about $0.04), with purges of the index,
the season figures file's live copy and the home files; at 128 puts at a time, about 70
rounds of upload (10 to 40 s at the measured put times) added to the first cycle's render.
No score is pending in January, so no `watcher-behind` can fire and no lateness is met;
`handover-check` waits for the calendar to name the new watcher ready, which comes before
that first cycle, so its 600 s bound is not met either. The tick's ship 3 writes the same
files only as each is rendered again (its render gate compares what a file carries), the
team files at its next full cycle; the watcher writes them at once.

### 2026's window close in either order

**Which seasons are past has one source: the index.** The adoption copies into the past
copy every season before the current one but the one the index it adopts names as trailing
(`seed_copy.past_seasons`), never by the clock; the watcher computes every season its past
copy lacks (`past.live_years`); the return job reads the watcher's own index the same way. So
a season whose window close has not run is never taken as past, whenever the adoption runs.
The grant queues a trailing season's window close at Dec 28 00:00 PT when it already ran
before that moment; a grant whose first cycle comes after it takes the close as done, and
its first ready watcher corrects that: its `GET /ready` names the seasons it computes, and
one that still computes the trailing season has it unretired, so the grant owes the close
and queues it (`closeOwedByWatcher`). Once the close's result is installed, the past copy
holds the season and no later watcher names it: the season is closed once, in every order of
the clock, the adoption and the watcher's start.

- **Switch before Mon 2026-12-28 00:00 PT.** The adoption copies Google's index with
  `trailing_year` 2026 and its 2026 entries, and leaves 2026 out of the past copy; the watcher
  computes 2026 as a live season; at 00:00 PT the grant queues `past_run --year 2026
  --close`, whose result is handed over at once (a window close goes whatever the day) and
  installed: the index write that names 2026's new epoch and drops its entries, its Events
  order files settled after it. No nightly pass starts until then. The result equals the
  tick's window close of the same answers
  (`test_watcher_past_run.py::test_close_equals_tick_window_close`, under the release's
  embedded fields; the past render keeps every field in both modes). `event/2026mnbt2`'s
  object is kept, unnamed, until G1.
- **Switch after the tick's close.** The adoption copies an index with `trailing_year` null,
  the past copy holds 2026, the first watcher computes 2027 alone and the grant queues
  nothing. The blob collection has deleted `event/2026mnbt2` if a nightly run came between.
- **A switch that straddles 00:00 PT** (the scheduler paused before the tick ran its close,
  so the adoption and the starter may come after the instant over an index still naming
  2026): the adoption leaves 2026 out of the past copy as in the first case, the first ready
  watcher still computes 2026, and the grant, whose first cycle took the close as done, owes
  it and queues it (`test_watcher_window_close.py`: an adoption after the instant over the
  unretired index, the watcher's `GET /ready` naming 2026 as the contract's `window_close`
  says, the close installed, a next watcher naming only 2027; `watcher-starter/test/past.test.ts`
  gives the grant the same contract answers, and it queues the close on the first and none
  on the second).
- **The way back after a watcher's close.** The return job retires 2026 in Google's index as
  the watcher did (no trailing year, no 2026 entry but its tables) beside its tables and
  epoch, so the resumed tick finds no close to run (`test_watcher_window_close.py`, the same
  test).

The ship log's `writer-switch: starting trailing_year=<2026|none> season_wide_fields=<embedded|left_out>`
says which case a switch began in.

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

## A host restart during play: accepted

**Decided by the owner on Fri 2026-12-25**: a restart during play makes the data slower for
one cycle, and that is accepted ("accept that a restart makes thing slower for one cycle when
it happens during a comp").

**What it is.** Cloudflare restarts the host under a container at irregular times and
documents no rate; none was seen in about 5 hours of watcher containers (Thu 12-24 23:26 to
Fri 12-25 02:04 PT and 02:43 to 05:02 PT). The watcher then ends. The grant starts a new
one, which rebuilds before it writes: 192 s without a writer, as measured above. Changes
posted in that gap reach the API up to 361 s after TBA and a page inside a visit up to
436 s, over the 5 minutes, once per restart. Nothing is lost: the new watcher reads the
records and writes every difference.

**What a visitor sees.** After a restart, the scores of those minutes arrive about 3 minutes
later than usual (2.5 to 3.5 measured: 361 s to the API against 151 s median and 211 s
slowest in steady running; a page loaded 376 s against 211 s; inside a visit 436 s against
271 s). It costs nothing.

**Restarts are counted in weeks 1 and 2 of 2027.** Each restart is a watcher container that
ended uncleanly: the grant's note `instance-ended` (subject `watcher`), one line
`{"source": "starter", "note": "instance-ended", …}` in the production starter's Workers logs
(its `observability` is on), standing in the source `starter`'s record `failures/starter.json`
until the next watcher is ready; and a watcher process whose run has a start line and no
finish line among the watcher's run lines at Sentry (`make sentry-recent-logs`), followed by
a gap in its cycle lines. The count is read from those after each week, the Workers logs
within their retention. **Not known**: the restart rate, and the start time on the faster
kind of host (54 to 63 s measured earlier on fast hosts, which would bring a restart's
lateness near the 5 minutes).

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

**Decided by the owner on Sat 2026-12-26: (a)**, as built. It is the safe default the
requirements ask for: the tick is put back, there are never two writers on the evidence there
is, and there is never a writerless state behind a healthy check. **Not known:** whether a deleted grant always stops
answering renewals at once. One deletion was seen, in which the lingering watcher wrote
nothing. If that ever fails, the row store refuses the older holder, and the index and
records are written only over their ETag.

## The same bytes on every machine

What the tick and the watcher publish is a pure function of their inputs, byte for byte, on
every machine that runs them: Google's hosts, each kind of Cloudflare container host and an
aarch64 development machine. The nightly pass compares the watcher's files with its own
computation exactly, with no tolerance, wherever each runs.

**Why it needs code.** The season figures file carries the normalised-EPA table as full
doubles: 101 quantiles of the season teams' EPAs and the normalised EPA at each, from a fit of
an exponentially modified normal distribution, its distribution function at each quantile and
the inversion of a fixed one. The host's maths library, numpy's processor-dependent loops and
each platform's compiled scipy and CPython round some results differently in the last bit, and
the inversion turns one bit of the distribution function into several bits of the table (one
bit in one quantile's probability moves 23 of the 101 values). On Sat 2026-12-26 a nightly pass
and a watcher of the rehearsal, placed on unlike hosts, disagreed in 11 values: a false
`watcher-differs`.

**How.** Every exponential, logarithm, power and normal-distribution function on the way to a
published value is computed by `src/models/epa/fixed_math.py`, which uses only IEEE-754 basic
operations (`+ - * /`, square root) and exact ones (`frexp`, `ldexp`, rounding to an integer,
selection), each one operation, with sums of many terms correctly rounded (`math.fsum`). Each
of those operations has one correct result, so each function gives the same bits on every
machine whatever its processor features, maths library or thread count. The table's fit keeps
scipy's starting point (a mean, a variance and a square root) and runs scipy's Nelder-Mead
search step for step in our own code over Python floats (`unitless.nelder_mead`), with one rule
scipy leaves open stated: vertices of equal value keep their order (numpy's `argsort` promises
none and has a separate AVX-512 path). Over an objective in fixed maths its parameters are a
function of the EPAs alone. The distribution functions are fixed maths; the inversion is a
bisection to adjacent doubles. The rating code's sigmoids, the win probability's `10 ** x`
(correctly rounded) and Most improved's normal inverse use the same module. Means, standard
deviations and percentiles were already exact. A test fails on any power, matrix product,
transcendental or interpolating call of `math`, `cmath`, numpy, scipy or `statistics` in
`backend/src` (by any alias), and pins the bits of each function and of eleven planted tables,
five of them seasons whose fit is barely determined or whose search meets tied values.

**What is promised, and what is not.** Promised: the same table, and so the same files and
rows, on every host of ours. Not promised: identity with the library's fit (scipy's, as the
release before computed it and as upstream computes it). The library's objective rounds by the
host; a last-bit difference can turn one of the search's comparisons, and on a population whose
shape the data barely determine (a nearly normal one, as a season's start EPAs are) the search
then ends at other parameters, the whole table moves by up to about 1e-2, and a shown `norm_epa`
can differ from the library's in its last shown digit, by one (shown values are whole numbers;
the page suite's 2024 fixture: 97 of 101 table values moved by up to 0.0139, 1 shown value of
334 by one). The library's own result
depends on the host in the same way, so it is not a fixed reference either (below).

**Shown on real hosts** (`make host-check`, Sat 2026-12-26, with our search): the same digests
(each function over a grid of 10,001 arguments, eleven planted and tied tables, the tables of
production's 23 past seasons) on an aarch64 Linux machine, an x86 Google host (the rehearsal's
fill job; AMD EPYC 7B13 at this run, an Intel Xeon with AVX-512 at the run before) and three
Cloudflare container starts on two kinds of processor (AMD EPYC 7713 without AVX-512, twice;
AMD EPYC 9684X with it; an EPYC 9965 at the run before). The library's own tables, computed in
the same runs: equal between the EPYC 7713 and 7B13 hosts, different between the EPYC 7713 and
the 9684X in all 23 past seasons and all eleven planted ones, and different again on the
aarch64 machine.

**What it moved, measured** (read-only, Sat 2026-12-26): the fixed maths against the library
on the aarch64 machine, over production's 23 past seasons as copied and 2026 and 2027 as
production's tables are now: the fit's parameters equal in all 25 seasons; quantiles 0 to 99
within 4 units in the last place; the top quantile, the season's highest EPA, where the
inversion is least well conditioned, within 78 units (3.5e-11, 2017); of 180,623 shown
normalised EPAs (team years and team events), none differs from the library's here, and none
from the value production stored. On the recorded slice every file but the season figures
file, and every row, is byte-equal before and after. Our search gives scipy's `fmin`
parameters on all 25 seasons, the planted ones and the 2024 and 2027 fixtures. The table
takes 0.10 to 0.22 s on that machine (scipy's: 0.05 s), once for each computation of a season
whose EPAs changed; `10 ** x` takes 18 µs, once a match.

**What a ship of it does.** Each live season's season figures file is rewritten at its
season's next publish (its live copy with it, a purge of that copy under the watcher); no event,
team or other file and no row changes bytes (rows whose input digests moved are rebuilt and,
their bytes the same, not sent). Past seasons' season figures files stay as the fill wrote them
until a season is recomputed; a recomputed season then differs from its stored file in these
bits, so its year epoch advances, as for any change (no page is affected). `make
fill-season-figures` writes only absent files; a file already there passes when it shows what
today's would (the same `year` and EPA quantiles, and a table that gives every stored
`norm_epa`), which the stored files do. Nothing mails the owner.

## Choice: the fit, the same on every host or the library's

**What it is.** The normalised EPA of every team year and team event (`norm_epa`, shown on the
team, event and team-list pages and in the API, rounded to a whole number) is read from the
season's table, whose first step fits an exponentially modified normal distribution to the
season teams' EPAs by a Nelder-Mead search.

**What the code does** (above): the search runs over an objective in fixed maths, so every
host of ours computes the same table; on the seasons there are, it is also the library's fit
(25 of 25 seasons, no shown value of 180,623 different). Where a population's fit is barely
determined the search can end elsewhere than the library's on some host: one shown value of
334 in the 2024 fixture. The library itself differs between our hosts: its table differed
between our two Cloudflare processor kinds (EPYC 7713, EPYC 9684X) in all 23 past seasons and
all eleven planted ones (Sat 2026-12-26, `make host-check`), in last bits.

| | (a) Fixed maths throughout, as built | (b) The library's fit, the inversion and distribution functions fixed |
|---|---|---|
| The same bytes on the tick, the watcher and the nightly pass | always | only where the library's fit lands alike on both hosts; its table's bits differ between our two Cloudflare processor kinds on every season measured, so a fixed inversion would still meet differing fit parameters wherever the search's comparisons turn |
| The fit equal to upstream's | where the search lands alike (every season so far) | where upstream's host and ours round alike |
| What a client sees | a shown `norm_epa` equal to upstream's on every season so far; on a barely determined season, possibly one off in its last shown digit for a few teams | the same for upstream's host kind; on another host kind the same last-digit risk |
| What the owner sees | nothing | a false `watcher-differs` whenever the pass and the watcher land on unlike hosts and the fit lands apart |

**Decided by the owner on Sat 2026-12-26: (a)**, as built, a normalised EPA occasionally
differing from upstream's last shown digit accepted: after the writer switch the computing host is a Cloudflare
container of one of two processor kinds, so the library's agreement with upstream is the luck of
a host either way, while only (a) makes the tick, the watcher and the nightly pass agree.
**Not known:** how often a real season's fit is barely determined enough for the search to land
apart (none of 25 so far); whether the library's last-bit differences between our processor
kinds ever reach its fit's parameters on a real season (the host check compares tables, not
parameters, for the library).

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
| No host restart rate is known | The lateness of a restart is accepted; each restart is a grant line and a `watcher` gap, counted in weeks 1 and 2 of 2027 |
| A score played before season-file ship 3 | None is scheduled (the first 2027 matches are on Sat 2027-02-20); one would cost the embedded set, 2,267 writes against 60, and about 25 s of lateness, inside the 5 minutes |

## Contradictions between documents, and the corrections

| Contradiction | Corrected document and what it then says |
|---|---|
| Who runs the daily jobs after the watcher | [The server design](2026-12-16-server-on-cloudflare-design.md) "The pipeline container and the watcher" and "What leaves Google", and the watcher design's constraint 5 (design and details): this design's table above |
| The server design's TypeScript watcher, purge-only token and image built by a GitHub workflow | The server design: the watcher is the watcher design's; the purge uses the deploy token; the image is built by `watcher_image.py` inside `make ship` |
| "The cutover" in three senses | Two names: the routing switch (DEPLOY.md §3's heading) and the writer switch (the watcher design's terms, CLAUDE.md) |
| Three yearly costs | The watcher design's cost and the overview's: the architecture page's §4 figures |
| 61 or 64 writes a score | 60, measured Fri 2026-12-25 (`make season-file-volume`); 64 was the design's count |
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
- **M7, the season-file ships not placed**: placed in the timeline (the order the owner set
  on Fri 2026-12-25 is in "Differences from the code as built"). Half rejected: the evidence
  that the season figures fill is still to come is out of date. The fill ran and wrote its
  marker before season-file ship 2, whose `pages-precondition` requires every season's file,
  so no past-season run will find a file missing.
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

Changed by the owner's decisions of Fri 2026-12-25 (W2 before season-file ship 3; a host
restart's lateness accepted):

- The writer switch no longer waits for season-file ship 3 or for 2026's window close:
  `writer_switch.preconditions` reads the switch record alone (it refused before the trailing
  season's window close in Google's index and while `--list watcher` named
  `SEASON_WIDE_FIELDS`), and the step prints `writer-switch: starting trailing_year=…
  season_wide_fields=…` (a line added to `watcher_production_contract.json`'s
  `ship_log_lines`). `watcher_deploy.deploy_starter` deploys a release that lists the setting
  (it refused one); the container is still given no value. The gates table's W2 row and the
  plan's "Before W2" lose both.
- `GET /ready` answers `{"ready": true, "live_years": [...]}` (it answered `{"ready": true}`;
  `watcher_grant_contract.json`'s `grant_to_container`), and the grant reads it: a ready
  answer without `live_years` is not taken as ready, and a first ready watcher that still
  computes the trailing season after its close instant makes the grant queue the close
  (`past.ts` `closeOwedByWatcher`). Before, a grant whose first cycle came after the instant
  took the close as the tick's whatever the index held.
- `make season-file-volume SEASON_WIDE_FIELDS=embedded` measures the embedded set with its
  purges and rows (`--value embedded`).
- From the review of that pull request: which seasons are past has one source, the index
  (`seed_copy.past_seasons(index)`; the adoption passes the index it adopts, the return job
  the watcher's own, and `Past.read` takes the summaries of the seasons its copy holds), where
  it was the clock (`trailing.is_live_year`), which made an adoption after the close instant
  over an unretired index take 2026 as past and owe no close. The return job retires in
  Google's index a trailing season the watcher retired. A ready answer without `live_years`
  is the note `ready-refused` (it was a log line each cycle). The contract gains
  `window_close`, the two `GET /ready` answers both sides are held to.
- "What the production watcher writes per score" said no production watcher ever writes the
  embedded set; one started before season-file ship 3 does, byte-equal to the tick.
- The host restart's choice section is the decided text; options (b), a standby watcher on
  watch days ($178 to $251 a year more, $735 at the high end), and (c), a faster restart
  (about 30 s sooner, still over 5 minutes), are not built.

Changed before W2, after the observations of Sat 2026-12-26 (the gates above):

- The rig reads the ETag a conditional write is made over at R2's S3 interface
  (`r2_api.get_tagged`, a signed GET; it read Cloudflare's v4 GET, whose ETag for a JSON object
  of 51 bytes or more is weak and refused as `If-Match`); `watcher_deploy.py` and
  `handover_check.py` take `--s3`. Every other read-then-write pair already took its ETag from
  the interface it writes through: the server's and the watcher's records, the live copy
  record and the frozen sets through boto3 at the S3 interface, the grant's request list through
  the Workers binding (`onlyIf`).
- The starter's purge rule takes `=` in a live copy's name (`watcher-starter/src/purge.ts`),
  and the contract's `purge_paths`, built by the writers' own path builders, holds both sides to
  every shape of key a purge can name.
- The rehearsal's parts carry the pipeline's `WATCHER_RUNS` only from `start` to `watcher stop`
  (`matchday_command.py`), and the stand-in serves past seasons' recordings beside the run's
  (`STAND_IN_PAST_RECORDINGS`, `make matchday-record-past`); a past-season run over the
  stand-in leaves out its icons, as the nightly pass does there; `make matchday-past-request`.
- The freeze is asked and then read back (`POST /freeze {"night"}`, `GET /freeze`; the grant's
  `frozenFor`, `FREEZE_CONFIRM_MS`); `POST /freeze` waited for the freeze, and the grant's
  10 s call gave up first at the whole season's size.
- Every starter deploy arms the grant (`POST /arm`, `watcher_deploy.arm_starter`,
  `matchday_watcher.arm`; the production starter's workers.dev address on, `WORKERS_DEV`); the
  first alarm waited for the cron.
- The return job no longer copies the ledger `owed.json` back: with no watcher cycle finished
  since the adoption it leaves Google's as the tick left it, else it drops the entries that
  cycle proved paid (the live seasons' and the teams') and keeps a past season's, its debt
  counted from the return (`return_ledger`); `writer-switch-prepare` refuses while Google's
  ledger owes anything (`ledger_owes_nothing`).
- The freeze ask dies with what invalidates it: the watcher drops it when it takes a
  past-season result, and the grant drops it and starts no pass during a handover, while a
  window close is pending or while a handed result is not reported installed.
- The arm: a true bound on wall time; the bearer token names the starter; under a settled
  watcher an unanswered arm over a cycling grant does not fail the ship.
- `make freeze-measure` measures the freeze over the whole 2026 season.

Changed after the second observation run of Sat 2026-12-26:

- The return job owes each past season whose tables it returns (`owed_by_tables`, in the ledger
  before the index write); a way back taken while a past-season result was part installed left
  the rows the install had not sent owed nowhere, and the tick, which publishes a past season
  only at its reprocess, would not have sent them.
- The contained comparison's tick fits its own normalised-EPA table (`Slice.tick_publish`
  empties `agg._TABLES` first); it was handed the table the watcher's computation had fitted for
  the same EPAs. A long run (`tests/test_watcher_long_run.py`, 40 cycles in the suite, `make
  watcher-long-run` for 400) compares every file and row with the tick's publish under both
  values of `SEASON_WIDE_FIELDS`.
- [The same bytes on every machine](#the-same-bytes-on-every-machine): the normalised-EPA
  table's objective, distribution functions and inversion, the rating code's sigmoids, the win
  probability's power and Most improved's normal inverse are computed by `fixed_math`; they were
  scipy's, numpy's, the maths library's and CPython's C `NormalDist`, whose last bits depend on
  the host. Every table's last bits move once (above); the shared vectors and the page suite's
  recorded season figures file are written again (`scripts/make_norm_epa_vectors.py`, whose
  seed step had stopped running since `seed_copy` took the index). `make host-check` and its
  rehearsal-only parts are new: the measurement Worker's `mode=hostcheck` and `GET /hostcheck`,
  `measure_watcher.py hostcheck` and `hostcheck-google`; the measuring Worker's address is
  taken as answering after five answers in a row (a secret set just before reaches its copies
  one by one).
- After the review of pull request 209: the fit's search is our own (`nelder_mead`, scipy's
  step for step, ties kept in order) where it was `optimize.fmin`; `10 ** x` is correctly
  rounded; the inversion raises on a probability that is not a number and answers the ends as
  -inf and +inf before its search; the guard sees every power, alias and scipy call; the fill
  passes a stored file that shows what today's would; a return run again keeps each debt's
  age; the record claims identity on every host of ours, not with the library's fit.
- The return job writes each returned season's fixed-name files (its record files and Events
  order files) from its returned tables with the tick's builders, keeping the seasons owed in
  `state/return_fixed_owed.json` from before the index write until they are written, and
  returns the watcher's record summaries after them; an install writes those files after its
  index write, and a way back taken before it left the old ones, rewritten only at the season's
  next recompute.
