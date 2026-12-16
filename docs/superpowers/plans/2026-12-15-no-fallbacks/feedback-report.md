# The owner's feedback of Tue 12-15: what was done

On the morning of Tue 12-15 the owner gave feedback on the no-fallbacks work and asked: "get
everything that I've asked you to fix shipped and then create a report for me about what you
did." This page is that report. What is still open, with its detail, is on
[the open-items page](open-items-for-the-owner.md); the steps taken, with their result lines,
are in [the build record](build-record.md). All times are Pacific.

## What is live, and whether it is healthy

Everything the owner asked for during the day is live, except what the owner deferred (see
[Deferred by the owner](#deferred-by-the-owner)). Production is healthy: the failure check
answers ok, the prepared files are all present and the pages draw. In Sentry, the only issue
after feedback release 2 was that deploy's own report of its failed check (read Tue 12-15
18:32 PT, before the follow-up).

Three deploys carried the work:

| Deploy | Pull request, release | Started | What it changed | How its ship ended |
|---|---|---|---|---|
| Feedback release 1 | 103, `d456985222f8` | Tue 12-15 10:25 PT | Sentry reports, log lines, run lines, settled events, the sweep, the blob collection's grace, the archive list, season statistics, the nine kept page fallbacks | `ship: ok`, live after 1,240 s |
| Feedback release 2 | 104, `cbbd5dff48c3` | Tue 12-15 17:50 PT | Pages read the trailing season's windows, the page collector starts after the content, progress lines, the match order, the page-report changes, the API latency lines | `ship: failed (check-prepared)`, live after 227 s |
| The follow-up | 106, `390d328c5146` | Tue 12-15 19:22 PT | The 2-second bound on the browser's store, readable stall lines, the latency command's time span | `ship: failed (ship-check)`, live after 254 s |

- **Feedback release 2** was live and its ship check passed; then the prepared-files check
  (the ship's last step, which reads every file the pages need from the data address) stopped
  when one read timed out. A single run of the same check at Tue 12-15 18:25 PT passed (10,350
  files), and the checks after the deploy (smoke tests, the failure check, nine pages in a real
  browser, Sentry) found nothing wrong.
- **The follow-up** ended at the ship check, which read the home page seconds after the upload
  and was served the previous build. A minute later the home page showed the new release, the
  prepared-files check passed (10,477 files) and the failure check answered ok.

Another session shipped its "remaining features" work (the Records page among it) in between:
pull request 98 (release `016b96240799`, Tue 12-15 12:46 PT) and pull request 105 (release
`6a003686b990`, Tue 12-15 18:34 PT, reported shipped at 18:44 PT). The two sessions took turns
to deploy, each asking the other for the turn and announcing when it had shipped. Production
now runs the follow-up on top of pull request 105.

Tonight's blob collection (Tue 12-15 20:30 PT) is the first nightly run with the new grace and
the new stall lines. It was being watched when this was written; its result is not recorded
here yet.

## What the owner asked for, and what was done

In the order the owner asked. "Live" means shipped; "verified" means seen working in
production afterwards.

| Request | What was built | State |
|---|---|---|
| Clearer Sentry reports | Every report is titled in plain words and tagged by part, source, kind and subject; page reports keep their query string | Live and verified (the titles of every issue since read as intended) |
| Why no log lines arrived | Nothing was broken: lines arrive about a minute late, and the mirror sent none because nothing had gone wrong. Fixed: the rig's own line was discarded for want of a trace id; dropped lines are now counted; the delivery test sends and reads back a log line; recent lines can be listed | Live and verified (2 of 2 test lines arrived) |
| A settled event counts as completed; off-season data errors are notes | A settled event is Completed whatever its playoffs; a playoff team on no alliance at a settled off-season event is a note, not a failure | Live and verified: after 2026 was republished, its ten off-season events read Completed and the health checks passed |
| Query strings kept in Sentry | Sent with a request's path; keys, tokens, headers, cookies and network addresses are not | Live |
| The sweep's handling of The Blue Alliance's answers | A 404 for a path the mirror holds keeps the data and records a failure naming the path; a refusal (401 or 403) is a failure under its own name; no error answer removes data | Live |
| The blob collection's grace | The clean-up of replaced files counts its grace (8 h 2 min) from when the index stopped naming a file | Live; first nightly run is tonight's |
| The nine page fallbacks | Kept as designed degradations, each with its condition, where it stays visible and a test; no longer reported as fallbacks to fix | Live |
| A build archive must have its list | An archive without its list is an error; the ship checks it first | Live and verified (both archives compared, 7 builds) |
| The trailing season reads its own windows | The trailing season's files carry their windows, and pages judge each live season's files by them | Live and verified: a second load of the 2026 Teams list sent no request for the settled file and drew from the stored copy |
| The proxy Worker's exported fields allowed | User agent, `accept` headers, city and region are allowed; the design says so | Live (wording only) |
| Season statistics count season events and teams only; off-season events may be shown | Accuracy, percentiles, ranks and normalised EPA count season events and teams only; an off-season event may still appear (a team's row in the Teams list, its next event). 2026 and 2025 were republished so everything changed at once | Live and verified: no team's EPA changed; see [the figures](open-items-for-the-owner.md#season-statistics-after-the-republish) |
| Pipeline run lines | A start and a finish line for every run, ticks included, with its figures; the leading-indicator notes (a run slow, memory high, storage retrying, a collection backlog) send no mail | Live and verified (the run summary reads from the real Sentry) |
| One-minute progress lines | An open run sends a line every minute with its figures so far | Live; not yet seen in production, as no run has lasted a minute since |
| API latency measured | [The latency report](../../research/2026-12-15-api-latency/api-latency.md): median, 90th percentile, the effect of pipeline runs, sizing | Done |
| API latency in Sentry | A line per request of 1 s or more, a summary per route family every five minutes, a stall line naming where the server waits, and the leading-indicator note "API slow" | Live and verified (lines arrive; every stall-timed line matches a real stall) |
| The match order | See [the match order](#matches-rated-out-of-order) below | Live; seasons to republish wait for the owner |
| The three page-report changes | A status-line report names the address asked for and the index's age; a page that finds a named file missing reads the index once more past every cache and retries; an uncaught value is titled by its kind | Live and verified (a days-old index recovered in a real browser) |
| The disk guard and the worktree clean-up | A guard that clears agents' old caches when the disk passes 85%, run when an agent finishes (not every turn, as the owner asked); 32 merged worktrees removed | Done; this round's own worktrees are still to be removed |

The owner's framing for the leading-indicator notes: "I expect Claude to find and fix this when
I ask it to look to see whether the system is running smoothly." The root `CLAUDE.md` now says
how that look is done.

## What the work found in production

### Matches rated out of order

The 2025 republish failed a health check at the Rocket City Regional: 25 teams' EPA before the
playoffs included playoff matches. The cause was older than this work: matches were rated in
the order of the time The Blue Alliance scheduled them, and at ten in-season events that time
put qualification matches after playoff matches. The serious case was the 2006 New Hampshire
regional, whose 21 playoff matches are timed in 1900 and so were rated before every other 2006
match. No match of any season left its event's dates otherwise.

The rule now (owner, Tue 12-15): the order is computed from each event's schedule
(qualifications by match number, playoffs by round and set) and never stored; The Blue
Alliance's times decide only what the schedule leaves open, and a time that disagrees moves
only its own match. The published match time is unchanged: every 2025 match time is
byte-identical to production's. A new health check fails if a match leaves its event's frame
or an event leaves its schedule's order; it passes on every season from 2002 to 2026. Ratings
follow the rule only once a season is republished: see
[Which seasons to republish](#which-seasons-to-republish-for-the-match-order). The full rule is
on [the open-items page](open-items-for-the-owner.md#the-match-order-rule).

### The page collector loaded before the content

On a slow device the error collector's library was requested about 100 ms before the Teams
table appeared, against the rule that it waits for the content. It now starts two frames after
the content (or a status line) is drawn, or 10 s after the load. Verified in production with
the processor slowed four and six times: the library came after the content on every page.

### The API froze every night during the blob collection

[The latency report](../../research/2026-12-15-api-latency/api-latency.md) measured 30 days of
requests: the public API's median is 0.14 s and its 90th percentile 0.35 s, but with a pipeline
run open on the same instance the 90th percentile is 140 s. From Wed 12-09 to Mon 12-14 the API
answered nothing for 11 to 17 minutes every night from about 20:30 PT, while the blob
collection ran, until the server's worker timeout killed the worker. The cause is the
structure: one serving thread, shared with the pipeline. The owner chose to send the latency to
Sentry now and to defer the server changes (listed under
[Deferred by the owner](#deferred-by-the-owner)). The stall lines now in production are meant
to show where the server waits during tonight's collection.

### A crawler read pages through a days-old index

Three status-line reports came from match and event pages whose data exists. The reader was
most likely Bing's page renderer (all three from a Microsoft data-centre town; an inference),
reading through a copy of the index several days old whose files had since been cleaned up.
Real browsers are not exposed. The page-report changes above make such a page recover and say
so in its report.

### A page could wait forever on the browser's store

One of three second loads of the 2026 Teams list drew nothing. The cause, reproduced on demand:
when another tab holds the browser's store, a page waiting to read it never goes on. This is
older than this work. The follow-up bounds the wait at 2 s and then reads from the network; the
bound is a degradation the owner has not yet confirmed (see
[The 2-second store wait](#the-2-second-store-wait)).

### Other findings

- **The pipeline may have read an old copy of its own snapshot**, which would explain a double
  full rebuild of 2027 after pull request 98. The other session found it and fixed it in pull
  request 105: the pipeline now reads its own objects by version and writes them uncached.
- **A large publish collided with its own retry at R2** on Tue 12-15 12:59 PT (one file
  refused with "reduce your concurrent request rate"); the next run published. Not fixed.
- **Two republishes in a row tripped "tick late"** in the failure check for 15 minutes, because
  each pauses the scheduled jobs; one tick between them avoids it.
- **The 2025 republish used 76% of its memory** (6,250 of 8,192 MB). Nothing failed.
- **The match page loads a YouTube player**, which the tenet's wording does not allow (see
  [the decision](#the-match-pages-youtube-player)).
- **The stall line's stack arrived blank**, removed by Sentry's own scrubber; the follow-up
  sends each frame separately so it arrives.
- **About 4% of public API requests answer an error in milliseconds** (see
  [Known faults](#known-faults-not-fixed)).

## Decisions waiting for the owner

### Which seasons to republish for the match order

**What it is.** Feedback release 2 rates matches in the schedule's order, but a season's ratings
and Records boards change only when that season is republished. No published match time
changes under any option.

**Today.** Every season keeps its old ratings. The daily sweep republishes a season by itself
whenever The Blue Alliance changes anything in it, so a season can take the new order at a
moment nobody chose. Each republish pauses the scheduled jobs (2025's took 506 s); one tick
between two republishes keeps the failure check from answering "tick late".

**What a republish changes**, per season, with each season's change carried into the next
season's start ratings:

| Season | Events where a team's matches change order | Largest change in a team's end-of-season EPA | Teams changed by more than 0.5 |
|---|---|---|---|
| 2002–2005 | 0 | none | 0 |
| 2006 | 1 | 3.08 | 14 |
| 2007 | 0 (carried from 2006) | 0.59 | 2 |
| 2008 | 0 (carried) | 0.39 | 0 |
| 2009–2016, 2020, 2022, 2023 | 2015: 3, 2016: 2, 2022: 1, 2023: 1; others 0 | 0.10 or less | 0 |
| 2017 | 13 | 2.90 | 14 |
| 2018 | 2 | 1.92 | 13 |
| 2019 | 8 | 0.30 | 0 |
| 2024 | 2 | 0.39 | 0 |
| 2025 | 5 | 0.51 | 1 |
| 2026 | 1 | 0.24 | 0 |

2021 is not in the source table. Team pages list matches by clock time, which differs from the
rated order at about 40 events.

**Options.** Republish the nine seasons whose largest change is over 0.1 (2006, 2007, 2008,
2017, 2018, 2019, 2024, 2025, 2026); republish only the three with large changes (2006, 2017,
2018); republish every season, so the whole history follows one rule; or republish none and
let the sweep bring each season over when The Blue Alliance next changes it.

**Recommendation:** the nine seasons, oldest first, one tick between each.

### The 2-second store wait

**What it is.** A page reads the browser's store before the network. When another tab holds the
store, the read never answers. The follow-up was shipped with a bound because the alternative
was a page that can hang; the bound is a degradation, and degradations are the owner's to
decide.

**Today.** A page waits at most 2 s (the setting `STORE_WAIT_MS`), then reads from the network
as if the store were empty and sends one warning report. Its review found four costs: on the
current-season team page the waits add up (first request after 4 s, data after 6 s plus the
network); if the network then fails the visitor sees the status line, not the stored copy; the
idle prefetch downloads all its files; and the report can name a file the visitor never opened.
No measurement backs 2 s on a slow device, and the design document does not yet name the bound.

**Options.** Confirm the bound and write it into the design, with the four improvements (one
wait per page load, not one per read); choose a different bound; or remove it, and accept a page
that can stay on "Loading" for good.

**Recommendation:** confirm 2 s with the four improvements in a later small release.

### The match page's YouTube player

**What it is.** The tenet says a page sends nothing to an outside service but Sentry and The
Blue Alliance. The match page embeds a YouTube player, which loads youtube.com, doubleclick.net
and googleapis.com on every visit.

**Options.** Add the player to the tenet's exceptions (no change for a visitor); show the player
only when the visitor asks for it (one more click to watch, and the wording becomes true); or
leave the wording and the page disagreeing.

**Recommendation:** load the player only when the visitor asks for it.

### The pipeline's state files are publicly readable

**What it is.** The pipeline's state files in Google's storage, its snapshot among them, can be
downloaded by anyone who knows the address. The other session's fix stopped them being cached,
but not being public.

**Options.** Make the state folder private; or leave it public.

**Recommendation:** none was recorded during the day. Making it private is the safer choice if
nothing outside the pipeline reads it, which has not been checked.

### Four degradations still undecided

Each behaves as before this work and no visitor meets any of them today. They are set out with
their options in [the undecided degradations](undecided-degradations.md):

| Item | What a person loses when it fails |
|---|---|
| The previous season's icon files absent | a team's icon |
| A readable answer from The Blue Alliance outside any run | nothing |
| A set of location evidence without The Blue Alliance's team list | nothing today |
| A failing health check outside any run | nothing in production |

### Deferred by the owner

Decided as deferred to a later session, not open. Each is an option of
[the latency report](../../research/2026-12-15-api-latency/api-latency.md#the-options):

- the pipeline in its own Cloud Run service, so nothing a run does can stop the API;
- API reads off the serving thread, so a burst of requests is answered in parallel;
- tables loaded before an instance takes requests, so no request waits for a new instance.

## Known faults not fixed

Each in one line; [the open-items page](open-items-for-the-owner.md#faults-found-that-are-not-fixed)
has the detail.

- **The prepared-files check has no retry and no pacing**, so one slow read fails a deploy; it
  failed five times between 17:48 and 18:00 PT on Tue 12-15 and passed alone later.
- **The ship check can read the home page before the new build is served**, and fails a
  healthy deploy.
- **About 4% of public API requests answer an error in milliseconds**, on a few routes
  (2021's season figures, team seasons of 2019 to 2021, two 2017 and 2018 events' matches);
  older than this work.
- **The proxy Worker's line per API request crowds the recent-logs view**, pushing every other
  line out of its 100.
- **The store wait's four improvements** above are not built.
- **A large publish can collide with its own retry at R2**; the run fails and the next one
  publishes.
- **A job that outlasts its scheduler's limit records nothing wrong**; the run lines now show a
  start with no finish.
- **A republish whose health check fails** shows in Sentry and in the job's record, but not on
  `/info`.
- **The latency lines' handling of an idle, frozen instance** was fixed before shipping but not
  yet seen in production: traffic never paused long enough.
- Smaller faults (the Records boards' order of tied matches, a health check that crashes
  during a full update, slow deploys) are on the open-items page.

## What did not go well in the work

- **The disk filled** (196 GB, 100%) with per-agent caches and with worktrees left in place
  after their builds. Caches were deleted and 32 worktrees removed (84%), and the disk guard now
  runs whenever an agent finishes. Worktrees are to be removed as each build ends.
- **Feedback release 1 took 20 minutes to go live** (1,240 s) on a machine overloaded by
  agents' test runs from both sessions; the other session was asked to cap its concurrent test
  runs.
- **A 300 MB crash file was committed** by a server test, and removed before pushing. Tests now
  start servers with no crash file allowed, and the repository ignores such files.
- **A merge went ahead although the prepared-files check before it had failed**: the commands
  were chained so the merge did not depend on the check. A third run passed before the ship
  started; the ship then failed on the same check.
- **Two test runs reached The Blue Alliance** (two read-only requests) before a fake was in
  place. The test file now refuses network access.
- **Agents used the git stash**, which every worktree shares, so one agent could have taken
  another's set-aside work.
- **Figures told to the owner that proved wrong:**
  - teams ranked in 2026 after the season-statistics change: "at most 3,666" predicted, 3,714
    in fact; the 90th-percentile EPA "about 127.5" predicted, 126.33 in fact;
  - "541 events of 2002 to 2013 reorder": withdrawn; nothing in those seasons changes any
    team's order;
  - the first republish table (2006's largest change 3.43) was built on a rule that would have
    changed published match times; it was replaced by the table above, and that rule never
    shipped;
  - the match order was first said to change 21 events; its review counted 43;
  - one agent's report gave clock times such as "20:43 PT" that were UTC (12:43 PT); the build
    record is corrected.

## Sentry's allowance

As last read, Tue 12-15 18:32 PT: 21 errors of the month's 5,000 (13 from the server, 8 from
the pages), in the billing month that began Mon 12-14. The log volume used was not read.

What the new log lines are expected to cost, of the month's 5 GB: the run lines about 0.28%,
the progress lines under 0.04%, the API latency lines about 1.1% (about 1.8 MB a day); every
line at its ceiling at once about 11%. The largest stream is not the mirror's own: the proxy
Worker's export uses 8% to 17%, and would reach 40% to 85% if event-season traffic is five
times December's ([the logging page](logging-today.md)).

## Where things are

- [The open-items page](open-items-for-the-owner.md): what is open, the match order rule, what
  the latency lines measure
- [The undecided degradations](undecided-degradations.md)
- [The build record](build-record.md)
- Designs: [pipeline run lines](../../specs/2026-12-15-pipeline-run-lines-design.md),
  [API latency lines](../../specs/2026-12-15-api-latency-lines-design.md)
- [The latency report](../../research/2026-12-15-api-latency/api-latency.md)
- [What the mirror logs to Sentry](logging-today.md)
- Reviews: [feedback release 1](feedback-release-review.md),
  [feedback release 2](feedback-release-2-review.md),
  [the match order](match-order-review.md),
  [feedback release 2, re-review](feedback-release-2-rereview.md),
  [the follow-up](follow-up-review.md)
