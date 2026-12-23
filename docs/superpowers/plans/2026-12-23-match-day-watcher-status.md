# Match days: requirements, what is built, and the evidence

State as of Wed 2026-12-23 10:30 PT. This page is for a conversation before the first real
run of the new match-day process. It restates the requirements, says what of the proposed
architecture is done, and separates what has been shown from what is only expected. The
design itself is in
[the match-day watcher](https://github.com/chondl/statbotics/blob/cph-staging/docs/superpowers/specs/2026-12-23-match-day-watcher-design.md);
the wider move to Cloudflare is in [the overview](2026-12-17-server-on-cloudflare-overview.md).

## In short

- **The new process is built and shipped, switched off.** Production runs exactly as
  before.
- **It is shown to be correct**: on the recorded match day it produces the same data as
  the process in production, at every point compared so far.
- **It is not yet shown to be fast enough.** That needs a run on the real service, which
  has not happened. The design's figures say the 5-minute requirement is met in weeks 2 to
  8 of a season and is thin or missed in week 1; part of those figures is measured and
  part is expected.
- **Cost is expected at about $54 a month**, over the $50 figure, from prices and counts,
  not from a bill.
- **The real run is ready to start and is not started.**

## The requirements, as understood

Each requirement is followed by the reading the design took where the words left room.
The readings are the part to correct.

| # | Requirement | Reading taken |
|---|---|---|
| 1 | **API latency.** 99 of 100 ordinary requests answered within 2 s, and within 5 s for pages of 1,000 rows. A heavy client may be made to wait but must not slow others. Abuse is eventually refused. Answers stay exactly compatible with upstream Statbotics. | Measured at Cloudflare, over all clients together, on a busy match day while data is being written. |
| 2 | **Pages read static files only.** A page never waits on a server computing something. | Unchanged from the project's standing rule. |
| 3 | **Data at most 5 minutes behind The Blue Alliance (TBA)**, in the API and in the pages. | Counted from the moment TBA's own API would give the change, to the moment a client or a visitor can see it. It is a worst case, not an average. It covers scores, schedules and team lists. For pages it covers a page freshly loaded and a page reached by clicking inside a visit already open. TBA's own delay before it serves a new score (61 s seen) is counted inside the 5 minutes. |
| 4 | **Cost about $50 a month averaged over a year**, ideally less. | The whole Cloudflare bill for the mirror, the $5 plan included, with busy and quiet months averaged. |
| 5 | **On Cloudflare, Google dropped.** | Match days and the API move first. Three small daily jobs (the recheck of past seasons, team details, icons) stay at Google until a later step. |
| 6 | **Team lists and match schedules appear promptly** once posted, well before an event plays, far more often than once a day. | Within 5 minutes for events in the next 7 days; about 9 minutes for events 8 to 60 days out; about 34 minutes beyond that. |

Two things the design does not promise, which should be explicit: after a restart of the
machine by Cloudflare, changes arrive about 140 s later than usual; and a correction to an
event that finished more than 3.5 days ago appears the next night.

## The proposed architecture

Production as built runs the whole pipeline once every five minutes. On a busy day one run
takes longer than five minutes, so data falls behind: in the first real rehearsal on Tue
2026-12-22 scores reached the API a median of 5 min 45 s late and at worst 27 min 45 s.

The proposal replaces that with **the watcher**: one process that stays running, asks TBA
every 30 s, keeps the season in memory, recomputes it with the same rating code, and
writes only what changed, the new score's own data first. A small **starter** on
Cloudflare turns the watcher on for days with events, checks TBA itself on other days, and
makes sure only one watcher writes. A **nightly pass** recomputes everything and compares
it with what was published. The API, its limits and the pages stay as built.

## Is the work done?

| Piece | State |
|---|---|
| The watcher | Built, reviewed, shipped switched off (Wed 2026-12-23 07:30 PT) |
| The starter | Built and reviewed. Deployed once to the rehearsal's own names, answered, removed |
| The nightly pass | Built |
| Past seasons held compactly, and uploads in their own process (two additions the first measurements showed were needed) | Built. Not yet measured on the real service |
| The rehearsal's rules for the watcher, including posted team lists and schedules | Built |
| Proof of correctness on the recorded day | Done for the 11 hourly points reached; the evening hours are still running |
| A real run in a Cloudflare container | **Not done.** Ready to start |
| Pages keeping their copies 30 s instead of 60 s | Not built. Ships with the cutover; the 5-minute figures for pages assume it |
| The watcher and starter deployed for production, and the cutover | Not done. The cutover is the owner's decision |
| Cost reductions (season-wide figures in their own files; ranks computed when the API reads) | Designed, not built |

So: the building is complete for everything the real run needs. The proving is half done.
Correctness has evidence. Speed and cost on the real service do not.

## The evidence, requirement by requirement

**Shown** means measured or compared directly. **Expected** means worked out from measured
parts or from prices. **Unknown** means nothing yet.

| # | Requirement | Shown | Expected | Unknown until a real run |
|---|---|---|---|---|
| 1 | API latency | The API as built passed its latency rule in the first real rehearsal and in an earlier replay of the same day (99th percentile 739 ms) | Holds while the watcher writes | The watcher writes about fourteen times as often as that replay did. Whether the API stays fast under that is not shown |
| 2 | Static pages | True by construction: pages read the same kind of files | | |
| 3 | 5 minutes behind | In real containers, before the two additions: computing 28 to 54 s, uploads 19 to 65 s, rows 16 to 25 s. Those add up to 339 s for a page inside an open visit: **over** | With the two additions, weeks 2 to 8: API 164 s, page loaded 143 s, page inside a visit 203 s. Week 1: API 294 s (6 s of margin), pages 160 and 220 s | Whether the two additions deliver that on the real service. Whether Cloudflare's edge shows new files as fast as assumed |
| 3 | 5 minutes, heavy week 1 | Row counts measured: 33,850 rows if TBA already holds later weeks' schedules | API about 495 s: **missed**. Pages about 232 and 292 s | How far ahead TBA really posts schedules |
| 4 | Cost | Prices are Cloudflare's published ones. Counts of changed files and rows per score are measured | $39 to $68 a month, $54 at the middle: **over $50**. With the cost reductions, $26 to $55 | The real number of writes over a day; a smaller container after the compact past seasons |
| 5 | On Cloudflare | The watcher has run in a real Cloudflare container for about 5 minutes of measurement, with the starter | | A whole day there |
| 6 | Prompt team lists and schedules | Tested inside the project's own tests with a made-up posting scenario for 36 events | 232 s to the API on a day without events (thin) | Not run on the real service |
| | Correct data | The recorded day through the real watcher equals production's process at all 11 hourly points reached, every file and row; three week-1 points equal. Two independent reviews found 8 serious defects; all fixed with tests | | The evening hours, still running |

The honest summary for requirement 3: the first measurements showed the watcher as first
built would miss 5 minutes, two additions were made to close that, and nobody has yet
measured the result. This is the main thing the real run is for.

## Known weak points

- **Week 1 of a season.** Every rating moves with every score, so far more is rewritten.
  The ordinary case is expected to fit with 6 s to spare; the heavy case is expected to
  miss. A remedy is not designed.
- **Cost is over the figure at the middle.** Most of it is rewriting about 2,200 files per
  score because season-wide figures are copied into every team and event file. The cost
  reductions remove most of that and are not built.
- **The test suite takes about 13 minutes**, against a target of a few. Not fixed.
- **The rehearsal's setup deleted leftover files one at a time** and ran out its hour on
  the first attempt (about 240,000 files left by an earlier run). The leftovers are being
  removed; a proper fix is to stop needing the deletion.

## The real run, ready and not started

- **What it is.** The recorded Saturday (Sat 2026-03-21, 1,572 matches) replayed against a
  stand-in for TBA, with the watcher in a Cloudflare container writing to the rehearsal's
  own API and storage. Production is not touched.
- **Pace and length.** The four busiest hours of that day (11:00 to 15:00 PT) run at real
  pace, since they decide the 5-minute question. Every other hour runs at three times
  real speed. With setup and the comparison at the end the run takes about 10 hours by
  the clock. The tooling has no shorter plan for a real run.
- **Inside the real-pace hours.** The watcher is stopped from 11:00 to 12:00 while team
  lists and schedules are posted; a clump of scores arrives from 12:00 to 13:00; the
  stand-in for TBA answers slowly from 13:00 to 14:00; the watcher is restarted on
  purpose at 14:30.
- **What it answers.** How late each score reached the API and the pages, worst case
  included; whether the API stayed fast; whether posted team lists and schedules appeared
  in time; whether a watcher started by the starter on a quiet stretch caught up; whether
  the data at the end equals production's process.
- **What it does not answer.** Week 1. A night with its nightly pass. A whole season's
  cost. How often Cloudflare restarts machines.
- **One limit on what it measures.** The run reports lateness in four parts (the change
  appearing to the watcher seeing it, to the row being in the API, to the files being
  published, to a read at Cloudflare's edge). It does not split computing, rendering and
  uploading from each other; that needs a code change.
- **Expected volume**, from the local run of the same day: a typical cycle writes about
  2,050 files (4,083 at most) and no rows (8,922 at most). Over the run that is about 1.6
  million file writes and about 0.9 million rows.
- **Cost of one run: about $14 to $17**, estimated from those counts and published
  prices. The first real run of the old process cost about $5.

  | Part | Estimate |
  |---|---|
  | File writes to Cloudflare's storage, 1.6 million | about $7.40 |
  | Row writes | $2 to $4 |
  | The watcher's container, about 8 hours | about $1.60 |
  | The rehearsal's machines at Google (stand-in for TBA, the run's conductor, setup) | about $3.30 |
  | The comparison at the end | about $0.15 |

- **Stop rule.** After the first full write, the run is stopped if a cycle writes more
  than 27,000 rows or 12,000 files, about three times the local run's largest.
- **At the end**, however the run ends, it removes the starter and its container and
  scales its machines to zero.
- **While it runs** nothing can be shipped to production: a ship would reset a setting of
  the rehearsal's API and the watcher's writes would be refused.
- **State of readiness** (Wed 2026-12-23 09:48 PT): every check passes, the leftover files
  are removed, nothing of the rehearsal is running or billing, production is healthy. One
  command starts it.

The file writes are worth a look before starting: a typical cycle rewrites about 2,050
files even when few scores arrived, because season-wide figures sit inside every team and
event file. That is the same effect that puts the yearly cost over $50, seen in one day.

## To decide in the conversation

1. Are the readings in the requirements table right, above all what "5 minutes behind"
   counts and from when?
2. Is a miss in the heavy week-1 case acceptable for now, or does it need a remedy before
   a cutover?
3. Is $54 a month at the middle acceptable until the cost reductions are built, or should
   they come first?
4. Whether to start the real run as planned, a shorter one first, or change it.
