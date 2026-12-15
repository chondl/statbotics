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
- **The proxy Worker's logs:** exported to Sentry since Tue 12-15 07:31 PT; the fields they
  carry (user agent, `accept` headers, city and region) are allowed, and F13.3 says so.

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
- **Matches ordered by their scheduled time:** within an event every match of a later round
  is placed after the latest match of an earlier round. The ten events and the seasons to
  republish are in [Matches ordered by their scheduled time](#matches-ordered-by-their-scheduled-time).
- **API latency in Sentry:** a slow-request line for every request of 1 s or more, a summary
  line per route family every five minutes with a histogram, a loop-stall line with the
  serving thread's stack, and the note `api-slow`; `make api-latency` prints the table. The
  five settings are set by the ship from `ship.env`
  ([the API latency lines design](../../specs/2026-12-15-api-latency-lines-design.md)).
  Expected cost, from 30 days of Cloud Run's request log: about 1.8 MB a day, 1.1% of the
  month's 5 GB of logs.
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
`2018rismi`, `2017mishe`, `2016waamv`, `2015ctwat`, `2015pahat`, `2006nh`. 2026 has none. The
scan covered the boundary between qualification and playoff matches only, not the order
between playoff rounds.

The second feedback release fixes the order. The published data of the seasons holding the
ten events stays as computed until each season is republished: the decision is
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

## Decisions that wait for the owner

### 1. Four fallbacks neither the audit nor the design decided

Each is in [undecided-degradations.md](undecided-degradations.md) with what the code does
today, what a visitor sees when it fails, and the options: the previous season's icon files
absent, a readable TBA answer outside any run, an evidence set without the TBA team list, and
a failing health check outside any run. All four behave as they did before this work, and no
visitor meets any of them today.

### 2. Which seasons to republish for the match order

**What it is.** The ten events above are in eight seasons: 2025, 2024, 2019, 2018, 2017, 2016,
2015 and 2006. After the second feedback release, a season's published EPA follows the new
order only once that season is republished (`make reprocess-year YEAR=…`).

**What the code does today.** Production still orders by scheduled time. The 2025 republish
of Tue 12-15 recorded the failed health check; 2025's failure is in the reprocess job's
record, which `/info` does not show, and was one Sentry issue. A test built from
`2025alhu`'s matches as The Blue Alliance gives them shows its playoffs predicted from the EPA
after qualifications with the fix. Besides a republish by hand, the daily
sweep republishes a season by itself when The Blue Alliance changes anything in it, so a
season can take the new order at a moment nobody chose.

**The options.**

- **All eight seasons.** Every season is computed by one rule. Each republish is one job
  (2025's took 506 seconds) that pauses the scheduled jobs; one tick between jobs keeps the
  failure check from answering `tick late`. A visitor sees changed EPA at the ten events and
  in the later matches of that season for the teams that played there, and changed ranks
  where those moved. A later season's start ratings do not change unless that later season is
  republished too.
- **2025 only.** Clears the season whose check failed. The other seven keep the old order until
  the sweep or a later decision republishes them.
- **None now.** Each season takes the new order when the sweep next republishes it.

**Recommendation:** all eight seasons, one at a time with a tick between, so the history is
computed by one rule at a moment chosen for it.

**Not known.** How far EPA moves at each event (not measured); whether any event has playoff
rounds out of order among themselves (not scanned).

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
