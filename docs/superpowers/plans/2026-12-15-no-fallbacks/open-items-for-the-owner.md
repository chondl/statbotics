# No fallbacks: what is live, and what waits for the owner

This page is the hand-over from the build of the
[no-fallbacks design](../../specs/2026-12-11-no-fallbacks-design.md) and of the two feedback
releases that followed it. The steps taken, with their commands and result lines, are in the
[build record](build-record.md).

## What is live

Four deploys went out on Tue 12-15, each ending `ship: ok`.

| Deploy | Pull request | Release | Started (PT) | What it changed |
|---|---|---|---|---|
| First (seeing) | 99 | `ae5987b6cd3a` | 02:20 | Errors go to Sentry, the failure record and failure check start, the footer shows the release |
| Second (failing) | 100 | `cd1e48e790af` | 03:56 | An update stops on a storage failure and retries at the next five-minute run; pages show the status line; icon files in R2 only; old routes removed |
| Icon-sheet fix | 101 | `d7201830387f` | 04:28 | A replaced icon sheet is kept for as long as a cached index can name it |
| First feedback release | 103 | `d456985222f8` | 10:25 | The owner's feedback of that morning: the list in [Fixed in the first feedback release](#fixed-in-the-first-feedback-release) |

The first feedback release took 1,240 seconds to go live, with the machine busy with other
builds. After it, 2026 and 2025 were republished (Tue 12-15 11:07 and 11:18 PT). The season's
figures now count season events and season teams only, as the owner decided on Tue 12-15; no
team's EPA changed:

| Figure | 2026 before | 2026 after | 2025 before | 2025 after |
|---|---|---|---|---|
| Prediction accuracy, matches | 79.14%, 24,319 | 79.80%, 18,164 | 77.78%, 23,768 | 78.39%, 17,846 |
| Teams ranked | 3,729 | 3,714 | 3,707 | 3,687 |
| 90th-percentile EPA | 126.21 | 126.33 | 58.31 | 58.43 |

The 2025 republish was published but its run failed one health check, at the Rocket City
Regional (`2025alhu`): see [Matches ordered by their scheduled time](#matches-ordered-by-their-scheduled-time).

The second feedback release (branch `release/feedback-2`) is the next deploy; the section
[Fixed in the second feedback release](#fixed-in-the-second-feedback-release) lists what it
changes.

## Fixed in the first feedback release

- **Health checks on off-season events:** a settled event is Completed whatever its playoffs, a
  playoff team on no alliance at a settled off-season event is a note, and untimed matches are
  placed after earlier rounds (requirements F14); 2026's ten events cleared when 2026 was
  republished.
- **The nine page fallbacks around the browser's storage and the prefetch:** kept as designed
  degradations (requirements F15), each with a test.
- **A build archive without its list:** an error; `make archive-init` writes the first list,
  and the ship checks it first (`archive-check`).
- **The trailing season's files read as settled:** the live seasons' team-year and
  Noteworthy files now carry their windows (pages read them in the second feedback release).
- **The blob collection's grace:** counts from when the index stopped naming a file (8 h 2 min),
  recorded in `state/blob_collection`.
- **The daily sweep's answers from The Blue Alliance:** read by the shared reader; a 401 or
  403 is the failure `tba-rejected`, a 404 for a held path keeps the data and is the failure
  `tba-gone` naming it, which any run clears when the path answers again.
- **Sentry reports titled `send`:** every report is titled in plain words, with the tags
  `part`, `source`, `kind` and `subject`; page reports and route errors keep the query string;
  a figure that cannot be read is left out of a run line, not sent as a guess.
- **Sentry log lines seemed not to arrive:** they did, a minute late; drops are now counted,
  `make sentry-test` sends and reads back a log line, and `make sentry-recent-logs` prints them.
- **A run's work was invisible:** every pipeline run sends a start and a finish line with its
  figures (`make runs`). The leading-indicator notes send no mail, by the owner's decision;
  the root `CLAUDE.md`'s paragraph "Checking that the mirror runs well" says how they are read.
- **The proxy Worker's logs:** exported to Sentry since Tue 12-15 07:31 PT, one line per API
  request until Tue 12-15 23:58 PT: 24,042 lines and 36.5 MB (0.73% of the month's 5 GB in
  16 hours, about 32% a month at that rate), 94% of all log lines. Since then only the
  Worker's exceptions are exported (F13.8), with no request header, address or place.

## Fixed in the second feedback release

- **The trailing season's files read as settled:** pages judge every season's season files
  by the windows the file carries, and the ship's check fails on a live season's file
  without them. The check passed against production on Tue 12-15 (10,351 files).
- **The error collector could load before the Teams table was drawn.** It started at idle
  moments after the page's first reads, and the Teams page starts its read one draw after
  the router is ready: with the machine's CPU overloaded on purpose, Sentry's library was
  asked for about 100 ms before the table appeared, in every one of five runs. The
  collector now starts two animation frames after the part of the page that shows its
  content (its data, its status line or a known "not found") is in the document, or 10 s
  after the load event on a page whose content never draws. A page test holds the Teams
  table's file and fails on the old start on a quiet machine too.
- **A long run was silent until it ended:** an open run sends a progress line every minute
  with its figures so far, so a run stopped at its limit leaves what it had done.
- **Off-season events never affect a season's statistics** (requirements F16), and the root
  `CLAUDE.md` says how to check that the mirror runs well.
- **Matches rated in the season's order:** the EPA replay, the health checks and the Records
  boards follow the season's order, computed from each event's schedule and the times that
  agree with it, never The Blue Alliance's typed times alone. The order is computed where it is
  needed and never stored: every match's published `time` stays exactly what production
  publishes today. The rule, its one serious case and the seasons to republish are in
  [Matches ordered by their scheduled time](#matches-ordered-by-their-scheduled-time).
- **Status-line reports name what was asked:** a page's status-line report carries the address
  it asked for, the index's cycle and age, and where the index came from; a page that finds a
  file its index names missing reads the index once more past every cache and tries again; an
  uncaught value is titled by its kind (error or rejection). The reason is in
  [Status lines from a days-old index](#status-lines-from-a-days-old-index).
- **API latency in Sentry:** a slow-request line for every request of 1 s or more, a summary
  line per route family every five minutes with a histogram, a loop-stall line with the
  serving thread's stack, and the note `api-slow`; `make api-latency` prints the table. The
  five settings are set by the ship from `ship.env`
  ([the API latency lines design](../../specs/2026-12-15-api-latency-lines-design.md)).
  Expected cost, from 30 days of Cloud Run's request log: about 1.8 MB a day, 1.1% of the
  month's 5 GB of logs. What the lines can and cannot measure is in
  [What the API latency lines measure](#what-the-api-latency-lines-measure).
- **Progress lines have a daily ceiling of their own** (1,500, the setting
  `RUN_PROGRESS_LINES_PER_DAY`), so a run stuck all day can no longer silence the start and
  finish lines (3,000); together at most 4,500 run lines a day, about 5 MB.
- **The reprocess job's finish line said `matches 0`:** it carried the events and matches of
  the current season it re-renders at its end (224 events of 2027, no match yet). It now
  carries its own season's.
- **A Sentry that does not answer could hold a run longer than its bound:** the run lines and
  the API latency lines wait for Sentry from four threads, and each wait queued behind the
  others; each now waits 2 s at most in all.

## Found in production after the first feedback release

### Matches ordered by their scheduled time

The 2025 republish failed the health check `epa_pre_elim_mismatch` for 25 teams at the Rocket
City Regional (`2025alhu`). The cause is older than the feedback releases: matches were put
in order by the time The Blue Alliance scheduled them, and at ten in-season events that time
puts some qualification matches after playoff matches, so a team's EPA before the playoffs
included playoff matches. The ten events: `2025alhu`, `2024micmp2`, `2019isde3`, `2018isde3`,
`2018rismi`, `2017mishe`, `2016waamv`, `2015ctwat`, `2015pahat`, `2006nh`. 2026 has none.

**The one serious case is `2006nh`.** Its 21 playoff matches are timed 1 January 1900 at The
Blue Alliance, so under the code in production they are rated before every match of 2006,
and the EPA of the teams that played there entered their playoffs from their 2005 ratings. No
other match of any season leaves its event's dates, and no team's matches at an event are
split by another event; at the other events whole rounds were misplaced within the event.

**The rule** (owner, Tue 12-15; second feedback release). The season's order is computed where
it is needed and never stored: a match's `time` stays The Blue Alliance's scheduled time, or the
stand-in production gives a match with none, and that is what the API and the files publish.
Within an event the schedule decides what it knows: qualification matches by match number,
rounds in turn, a set's matches by match number, and in the 8-alliance double elimination
bracket the sets in set order. The Blue Alliance's times decide the rest (the order of a
round's sets in other formats). The matches whose times form the longest run that agrees with
that order, inside the event's frame (its dates widened by three days, inside its season's
year), keep their place; every other match is placed just after the kept match before it, so
one wrong time moves only itself and no match leaves its event's frame. A question of sequence
uses the season's order (the EPA replay, the health checks, a team's runs of wins on the
Records boards and their ties); a question of clock time uses `time` (the API, the pages'
match lists, upcoming matches). The health check `match_order` fails for a match outside its
frame, an event out of its schedule's order, or a team's matches at an event rated after its
matches at an event that comes after it (a division before Einstein); each event some of whose
times the order did not keep is the note `health-check-noted`, with the log line
`MATCH ORDER <event> times_not_kept=<n>`.

**What republishing changes.** No published `time` changes: a test checks every recorded
answer of The Blue Alliance against the times production's ingest gives, and a rehearsal checks
every published match row. What a republish can change is what the order feeds: ratings and
predictions where a team's matches move, and the Records boards. The season's order differs
from production's order by time at 43 events that The Blue Alliance times (the ten above among
them) and at 541 events of 2002 to 2013, whose best-of-three rounds production orders set by
set (by its stand-in times) and the season's order takes match by match. In 2002 to 2013 the
reorder stays within one playoff round, whose sets are played by different alliances, so no
team's matches change order and no rating is expected to move except at `2006nh` (argued, not
measured); with no file's bytes changed, those seasons keep their year epoch. The corrected
table, per season, of events reordered and ratings that move under this rule is to follow from
the rule's author. 2026 is still the trailing season (until Mon 12-28); its partial and full cycles compute the
same order.

The decision is
[Which seasons to republish for the match order](#2-which-seasons-to-republish-for-the-match-order).

### Two republishes in a row tripped "tick late"

Each `make reprocess-year` pauses the scheduled jobs while it runs. The 2025 republish began
at 11:18 PT, before a tick had run after the 2026 republish resumed them, so the tick's last
finish stayed at 11:05 PT and the failure check answered 503 `tick late` at 11:20 PT (one
Sentry issue, `Job late: tick has not finished for 15 min`, and one failed call of the uptime
monitor). It cleared with the 11:35 PT tick. Waiting for one tick to finish between two
republishes avoids it.

### The 2025 republish used 76% of its memory

The 2025 job peaked at 6,250 MB of its 8,192 MB (the 2026 job at 5,584 MB, 68%) and recorded
the note `memory-high`. Nothing failed. A season with more matches, or a job holding more at
once, would approach the limit.

### The match page loads a YouTube video

The match page embeds the match's video from YouTube (`video.tsx`), which loads youtube.com,
doubleclick.net and googleapis.com in the visitor's browser. The tenet's wording says a page
reaches only Sentry and The Blue Alliance: see
[The match page's YouTube video and the tenet's wording](#3-the-match-pages-youtube-video-and-the-tenets-wording).

### Status lines from a days-old index

Sentry received status-line reports from match and event pages of settled 2026 events whose
data exists (`/match/2026cthar_sf1m1` Tue 12-15 12:41 PT, `/match/2026laman_sf9m1` Tue 12-15
14:13 PT, `/event/2026mimid1` the same morning). All three came from Boydton, Virginia, a
Microsoft data-centre town, so the reader is most likely Bing's page renderer (an inference).
It read the event's file through a copy of the index several days old, whose named files the
blob collection had since deleted; an index from Fri 12-11 reproduces the status line. Real
browsers are not exposed: a page asks for the index with `no-cache`, and a replaced file is
kept 8 hours. A separate report, `Error: undefined` on `/team/8280/2027` (Tue 12-15 14:50 PT),
has no established cause; the page works, and a browser extension or an in-app browser is the
likeliest source.

The owner chose all three changes, and the second feedback release carries them: the
status-line report says the address asked for and the index's cycle, age and source; a page
that finds a named file missing reads the index once more at an address no cache holds and
tries again; and the head's error catcher keeps an uncaught value's kind (error or rejection),
so a bare value is titled by kind and the collector names what arrived.

### The pipeline's state objects are publicly readable

The objects under `state/` in Google's storage bucket, the pipeline's snapshot among them, can
be downloaded by anyone who knows the address, and they are written with
`Cache-Control: public, max-age=3600`. That cache also exposes the pipeline to a stale read:
reading `state/snapshot.2027` without naming a generation, it can be handed an earlier copy.
That is the likeliest cause of the double rebuild of 2027 below (not proven: caching was shown
on the read path, a stale copy was never caught). The other session's next deploy reads each
of the pipeline's own objects by generation and writes them `no-store`.

The owner decided on Wed 2026-12-16 to make the whole bucket private. Its setup
(`deploy.sh bucket`) now enforces public access prevention and removes any `allUsers` or
`allAuthenticatedUsers` binding. No code of the mirror reads the bucket without credentials:
the server and its jobs read it as the project's service account, the rig through the
operator's `gcloud`. The one reader without credentials is the pair of blob addresses
(`blobs-statbotics.popcornpenguins.com` and `blobs-statbotics.iterativerefinement.com`,
Worker `statbotics-blob-proxy`), which still answer from the bucket until the
decommissioning deletes them (2 to 106 requests a day from Sat 12-12 to Tue 12-15, by UTC day, Cloudflare's count); making
the bucket private turns their answers into refusals.

## What the API latency lines measure

The lines are meant to give the median and 90th percentile from Sentry alone and to name the
slow requests. What they can say:

- **The server's own time for each request,** from when its HTTP protocol first saw the
  request's bytes to the answer's last byte. The wait behind other requests in the event loop
  (a burst of 24 pages) and a new instance's table load on its first request are inside it.
- **A stall's wait, as an upper bound.** While the event loop is held, requests wait unread in
  the kernel and the process cannot see for how long. A request read right after a stall (or
  within 0.1 s of its end) carries the whole stall as its wait (`waited_s`), inside its
  duration, and its line says `took up to …`. Its true wait lies between nothing and that
  figure, so in an interval with a stall the percentiles are at or above what the client saw
  from those requests. The interval's summary line states how long the loop stalled and how
  many requests were read after it, so a reader sees which figures hold upper bounds.
- **The requests in flight,** counted from the protocol's read, so a request queued behind
  others names them.

What they cannot say:

- **Time before a request reaches the process**: Cloud Run's front end, the network, an
  instance not yet listening. Cloud Run's request log remains the measure of what the client
  saw.
- **Requests never answered**, such as the queue of a worker killed by gunicorn's timeout; the
  stall start line, flushed when it is sent, still says the thread was held and where.
- **The exact wait of each request read after a stall**: only its bound.

The `api-slow` note keeps its threshold (a five-minute 90th percentile over 5 s with at least
10 requests): with stalls counted, the server's figure covers the three causes behind the 172
slow intervals of the 30 days measured, and the upper bound can only make the note stand more
often in a stalled interval. Comparing a few weeks of notes with Cloud Run's count of slow
intervals would show whether to move it.

## Decisions that wait for the owner

### 1. Four fallbacks neither the audit nor the design decided

Each is in [undecided-degradations.md](undecided-degradations.md) with what the code does
today, what a visitor sees when it fails, and the options: the previous season's icon files
absent, a readable TBA answer outside any run, an evidence set without the TBA team list, and
a failing health check outside any run. All four behave as they did before this work, and no
visitor meets any of them today.

### 2. Which seasons to republish for the match order

**What it is.** Under the rule, the season's order differs from production's order by time at
43 events that The Blue Alliance times, the ten events whose qualification and playoff matches
were mixed among them (in eight seasons: 2025, 2024, 2019, 2018, 2017, 2016, 2015 and 2006), and
at 541 events of 2002 to 2013 whose best-of-three rounds production orders set by set (see
[Matches ordered by their scheduled time](#matches-ordered-by-their-scheduled-time)). No
published `time` changes under any option. After the second feedback release, a season's
ratings and Records boards follow the rule only once that season is republished
(`make reprocess-year YEAR=…`). The per-season table of what moves is to follow from the
rule's author; the options below stand until it does.

**What the code does today.** Production still orders by scheduled time. The 2025 republish
of Tue 12-15 recorded the failed health check; 2025's failure is in the reprocess job's
record, which `/info` does not show, and was one Sentry issue. A test built from
`2025alhu`'s matches as The Blue Alliance gives them shows its playoffs predicted from the EPA
after qualifications with the fix. Besides a republish by hand, the daily
sweep republishes a season by itself when The Blue Alliance changes anything in it, so a
season can take the new order at a moment nobody chose.

**The options.**

- **The eight seasons of the ten events.** Every misordered qualification and playoff block is
  fixed. Each republish is one job (2025's took 506 seconds) that pauses the scheduled jobs; one
  tick between jobs keeps the failure check from answering `tick late`. A visitor sees changed
  EPA at the ten events and in the later matches of that season for the teams that played
  there, and changed ranks where those moved. A later season's start ratings do not change
  unless that later season is republished too.
- **Every season with a reordered event.** The whole history follows one rule. In 2002 to 2013
  the reorder, outside `2006nh`, stays within playoff rounds and is expected to move no rating
  and no file's bytes, so those seasons are expected to keep their year epoch (argued, not
  measured).
- **2025 only.** Clears the season whose check failed. The others keep the old order until
  the sweep or a later decision republishes them.
- **None now.** Each season takes the new order when the sweep next republishes it, which it
  does by itself when The Blue Alliance changes anything in that season.

**Recommendation:** the eight seasons of the ten events, one at a time with a tick between;
2002 to 2013 when the sweep next touches each, or together later if one rule everywhere is
wanted sooner.

**Not known.** How far EPA moves at each event (not measured); whether reordering within a
playoff round in 2002 to 2013 moves any figure besides the times (argued not to, not measured).

### 3. The match page's YouTube video and the tenet's wording

**What it is.** The tenet in the root `CLAUDE.md` says a page sends nothing to any outside
service but Sentry and The Blue Alliance, and a frontend test keeps each of those to one
file. The match page's video is an embedded YouTube player (`frontend/src/pagesContent/match/[match_id]/video.tsx`),
which the test does not see: it loads youtube.com, doubleclick.net and googleapis.com when the
match page is opened.

**The options.**

- **Add the video to the tenet's exceptions.** The wording names the YouTube player of the
  match page, and the frontend test keeps `video.tsx` the only file naming YouTube. A visitor
  sees no change.
- **Show a link to the video instead of the player, or load the player only when the visitor
  asks for it.** The wording stays as it is and becomes true. A visitor clicks once more to
  watch.
- **Leave both.** The wording and the page disagree.

**Recommendation:** load the player only when the visitor asks for it; the wording then
holds, and nothing reaches YouTube for a visitor who does not watch.

**Not known.** How many visitors watch a match's video on the mirror.

## Deferred by the owner to a later session

The owner kept these out of the feedback releases on Tue 12-15; each is an option of
[the API latency report](../../research/2026-12-15-api-latency/api-latency.md#the-options).

- **The pipeline in its own Cloud Run service**, so that nothing a run does can stop the API.
- **API reads off the serving thread**, so a burst of requests is answered in parallel.
- **Tables loaded before an instance takes requests**, so no request waits for a new instance
  or for a publish's copy.

## Faults found that are not fixed

- **A job that outlasts Cloud Scheduler's limit still records nothing wrong in the failure
  record.** The nightly blob collection took 65 minutes when run by hand; Cloud Scheduler marked
  the attempt failed at 30 minutes. The run lines now show it: a start line with no finish
  line, and a finish line's time against the limit.
- **A tick took 579 to 1,045 seconds** on the evenings of Fri 12-11 to Sun 12-14, around
  20:30 PT, beside a blob collection whose requests ended 503 after 834 to 1,013 seconds. The
  API latency report found the API stopped for 11 to 17 minutes on those evenings, until
  gunicorn's worker timeout ended the worker; the loop-stall lines of the second feedback
  release will name where the serving thread waits.
- **A health check that itself crashes during a full current-season update stops that update
  and does not clear by itself.** Unchanged by this work.
- **The first deploy took 450 seconds to go live,** over the ship's own five-minute mark. The
  next two took 231 and 237 seconds; the first feedback release 1,240 seconds, on a busy
  machine.
- **A large publish can collide with its own retry.** On Tue 12-15 12:59 PT a full update of
  2026 stopped with `write-failed event/2026ncpem`: R2 refused a write with "Reduce your
  concurrent request rate for the same object". Only one instance was running and the upload
  plan holds each file once. The R2 client retries a write up to five times after a 20-second
  read timeout (`backend/src/google/site_store.py`), so the likeliest cause is a retry arriving
  while R2 was still finishing the first attempt; this is not reproduced. The update was
  retried whole at the next run and published. Any publish of thousands of files is exposed,
  and the exposure is older than this work. Options: treat that refusal as retryable after a
  pause, or make the write safe to repeat.
- **After the deploy of Tue 12-15 the server rebuilt 2027 in full twice.** The tick refused a
  snapshot with the old fingerprint four minutes after the first full rebuild had written one
  with the new fingerprint. The likeliest cause is the stale read in
  [The pipeline's state objects are publicly readable](#the-pipelines-state-objects-are-publicly-readable);
  the other session's next deploy fixes the read.

## Things to know

- **A restored icon sheet must be removed by hand.** The icon-sheet fault deleted
  `icon_sheets/2027/7000.860ca6b648c9.webp`; it was put back in R2 with its exact bytes at
  Tue 12-15 04:19 PT. It exists in R2 only, so no clean-up will remove it. It can be deleted
  any time after Wed 12-16 14:07 PT.
- **Two test runs during the build reached The Blue Alliance.** One unit's tests sent two
  read-only requests for a district's team list before its fake was in place. Nothing was
  written. The test file now refuses network access.
- **The Sentry organisation's name is in checked-in settings and test data,** as the setting
  that says where reports go. It is derived from the account holder's name.
- **Sentry's billing month starts on the 14th,** so the 5,000 errors reset mid-month.
- **The build's worktrees and branches are left in place** under `.worktrees/nf-*`, all merged.
