# Match days: three alternatives looked at

Written Wed 2026-12-23 12:10 PT. Three separate questions about the new match-day
process, each investigated on its own: the files pages read, the store the API answers
from, and running the container at Railway. Nothing was built or deployed. Background is
in [requirements, what is built, and the evidence](2026-12-23-match-day-watcher-status.md).

Each figure is **measured** (with the project's own code on recorded data), **documented**
(from a vendor's published pages, read Wed 2026-12-23) or **estimated**. The three
investigations have not had an independent review.

## In short

| Question | Answer |
|---|---|
| Can the page files be restructured so one score does not rewrite thousands? | **Yes.** Three season-wide values copied into every team and event file cause almost all of it. Moved into one small season file, a score rewrites 28 files, not 2,200. One page-speed case must be timed before it is promised. |
| Can the API's store be restructured, or the API answered from the container? | **The writes were over-costed in the design; they are nearly free.** A schema change is possible and exact, and buys time, not money. Answering from a container does not work. |
| Is Railway better for the container? | **About the same cost at the designed size.** Cheaper only for a large machine the process does not fill. |

Taken together, the first and second answers move the expected yearly cost from $39 to
$68 a month to roughly $21 to $44 (estimated), and take the longest step out of the
5-minute chain.

## 1. The files pages read

**What causes the rewriting (measured).** The season was rendered just before and just
after single scores and every file compared field by field. Of the 2,200 files one score
rewrites, 1,831 are other teams' files that change only through their rank, percentile and
normalised EPA, and 342 are other events' files that change through the season summary
embedded in each.

**The alternative.** One new file per season, about 1.8 KB, holding the season's
percentiles and a small table from which a page works out normalised EPA. Team and event
files stop carrying those values. Ranks stay where pages already read them.

| | As built | Restructured |
|---|---|---|
| Files rewritten by one score (measured) | 2,200 | 28 |
| Files in a busy 30 s cycle (measured) | 1,861 | 78 |
| Files for 22 scores in 5 minutes (measured) | 3,768 | 229 |
| File writes a year (estimated) | about 27.8 million, $110 | about 1.1 million, inside the free allowance |
| Upload time in a busy cycle | 19 to 65 s (measured) | 1 to 4 s (estimated) |

**Is it exact?** Yes (measured): the arithmetic a page would run reproduces every
normalised EPA in the files, 15,709 of 15,709 values.

**What a visitor's browser does differently.**

- Event and match pages make one more request, of about 1.8 KB, sent at the same moment
  as the event file. Later pages in the same visit already hold it.
- The team page's summary view and the multi-season comparison chart read a file of 57 to
  96 KB when the browser does not already hold it: about a tenth of a second on a slow
  connection, entered cold. A separate 8 KB file would avoid that.
- Every other page reads exactly what it reads now.

**What is not known.** Whether a cold event page is slower when the new small file is not
in Cloudflare's cache but the event file is. The estimate is tens to about 150
milliseconds in that case. The project's page-load measurement has to time it before the
"no slower in the browser" bar can be called met.

**What it does not fix.** Week 1 of a season still rewrites about 370 files a cycle,
because every event file truly changes then. The API's rows are unaffected.

**How it would be done.** Four steps that only ever add, as the project's rule for these
files requires: write the new file alongside the old values; move the pages to it; wait 7
days; stop writing the old values.

**Other layouts looked at and set aside.** One table of every team's figures (49 to 91 KB
on every page: fails the latency bar); ranks computed in the browser (no gain: pages that
show ranks already have them); fewer, larger files (almost every group still rewritten,
and pages several times heavier).

## 2. The store the API answers from

**The cost of writes was overstated in the design.** The design counted 4.2 rows billed
for each row changed, a figure measured on Thu 2026-12-17. A change on Sat 2026-12-19
made an ordinary write cost 1 row, and the project's tests assert it. At 1 row, row
writes are $0 to $5 a year, not $111 to $188. This has not been re-measured on the real
service; one short replay against the rehearsal's own store would confirm it.

**Restructuring the schema.** Ranks, percentiles and normalised EPA can be worked out when
an answer is built, from a small per-season table, and stay exact: all 15,305 team-year
and team-event values of 2025 matched (measured). Ties need one new stored column so the
order matches.

| | As built | Restructured |
|---|---|---|
| Rows written in a busy cycle | 5,772 | about 1,600 |
| A score reaching the API, weeks 2 to 8 | as designed | about 18 s sooner (estimated) |
| Cost saved | | about nothing, once the correction above is made |
| Added work per answer | | milliseconds locally (measured); not measured on Cloudflare |

**Week 1 cannot be fixed this way.** A week-1 score moves every team's rating through the
rating calculation itself; no small set of season-wide numbers reproduces that. The thin
margin in week 1 comes from the time to build the rows, about 1.7 ms each, not from
writing them.

**Answering the API from the container does not work.**

- A Cloudflare container can only be reached through its own Durable Object (documented),
  so "without a Durable Object" is not available.
- The container runs on about 196 days a year; the API must answer every day. An
  always-on API container is about $27 a month, and two, needed to stay up through
  restarts and deploys, about $55 (documented prices).
- The same Python server in production has a 99th percentile of 19 s (measured), against
  a requirement of 2 s. The API Worker's is 0.47 s.

**Recommendation of the investigation.** Keep the store. Correct the design's cost.
Treat the schema change as an optional later feature for its 18 s.

## 3. The container at Railway

**How the two bill.** Railway charges for the memory and processor the process uses.
Cloudflare charges for the size of machine asked for. Railway's memory costs about 1.65
times Cloudflare's and its processor about 0.39 times (documented). The watcher's bill is
almost all memory.

| The container, a year | Cloudflare | Railway |
|---|---|---|
| Designed size, days with events | $178 to $251 | $165 to $232 |
| Designed size, always on | $363 to $521 | $331 to $463 |
| 8 processors and 16 GB, days with events | $641 | as the designed size if not filled; $933 if filled |

**Where Railway is better.** A large machine that the process fills only in bursts: the
headroom is there and only what is used is billed. Railway is the cheaper of the two
whenever the memory in use is under about 65% of the size Cloudflare would bill.

**What else changes.** A second vendor and a second home for secrets. The one deploy
command gains a Railway step. The starter is still needed for the right to write and for
clearing cached files. "Everything on Cloudflare" is relaxed.

**Whose account.** The Railway project that PenguinSlicer runs in belongs to another
person, on whose bill a watcher there would land. The owner's own workspace, $5 a month
credited against use, would be the place for it.

**What is not known.** How steady Railway's processors are, how far it is by network from
Cloudflare's storage, and the watcher's average memory over a day. One four-hour run
there, about $1, would answer all three.

## What this means for the plan

- **Cost.** With the write correction ($111 to $188 less) and the file restructuring
  ($110 less), the year is roughly $250 to $520, or $21 to $44 a month (estimated; the
  design said $39 to $68). The correction alone, with nothing built, gives about $30 to
  $53.
- **The 5 minutes.** Uploading files is the longest step the watcher has. If it falls
  from 19 to 65 s to a few seconds, a page inside an open visit has far more room than
  the 97 s of margin in the design. Week 1's thin margin in the API is untouched by any
  of the three.
- **The real run.** As prepared it would cost $14 to $17, about half of it file writes
  that the restructuring would remove, and it would measure an upload step that would
  then no longer exist in that form.

## To decide

1. **Restructure the page files before the real run, or run first?** Running first
   measures the watcher as built, at about $15, with the upload step as it is.
   Restructuring first needs the four steps above, the 7-day wait before the old values
   stop being written (the saving arrives only at the last step), and the page-speed
   timing; the real run then measures the design that would go live.
2. **Confirm the 1-row write figure** with a short replay on the rehearsal's own store, a
   small run on the real service.
3. **The schema change for the API**: take it up later for its 18 s, or leave it.
4. **Railway**: leave it, or spend about $1 on the four-hour run to find out what a
   bigger machine there would give.
