# No fallbacks: what is still open

This page is the list of what is still open after the build of the
[no-fallbacks design](../../specs/2026-12-11-no-fallbacks-design.md) and the owner's feedback
of Tue 12-15. What was done in answer to that feedback, deploy by deploy and request by
request, is in [the feedback report](feedback-report.md); the steps taken, with their commands
and result lines, are in the [build record](build-record.md). All times are Pacific.

## What is live

Eight deploys went out on Tue 12-15. Production runs the follow-up.

| Deploy | Pull request | Release | Started | How its ship ended |
|---|---|---|---|---|
| First (seeing) | 99 | `ae5987b6cd3a` | Tue 12-15 02:20 PT | `ship: ok` |
| Second (failing) | 100 | `cd1e48e790af` | Tue 12-15 03:56 PT | `ship: ok` |
| Icon-sheet fix | 101 | `d7201830387f` | Tue 12-15 04:28 PT | `ship: ok` |
| Feedback release 1 | 103 | `d456985222f8` | Tue 12-15 10:25 PT | `ship: ok` |
| Remaining features 1 (the other session) | 98 | `016b96240799` | Tue 12-15 12:46 PT | `ship: failed (failure-check)`: the R2 write collision below |
| Feedback release 2 | 104 | `cbbd5dff48c3` | Tue 12-15 17:50 PT | `ship: failed (check-prepared)`: one read timed out; the check passed alone at 18:25 PT |
| Remaining features 2 (the other session) | 105 | `6a003686b990` | Tue 12-15 18:34 PT | `ship: failed (check-prepared)`: one expected miss, cleared by its republish |
| The follow-up | 106 | `390d328c5146` | Tue 12-15 19:22 PT | `ship: failed (ship-check)`: the home page read before the new build was served |

Why each failed ship was nevertheless healthy is in
[the feedback report](feedback-report.md#what-is-live-and-whether-it-is-healthy).

### Season statistics after the republish

Since feedback release 1 a season's figures count season events and season teams only. 2026
and 2025 were republished on Tue 12-15 (11:07 and 11:18 PT); no team's EPA changed:

| Figure | 2026 before | 2026 after | 2025 before | 2025 after |
|---|---|---|---|---|
| Prediction accuracy, matches | 79.14%, 24,319 | 79.80%, 18,164 | 77.78%, 23,768 | 78.39%, 17,846 |
| Teams ranked | 3,729 | 3,714 | 3,707 | 3,687 |
| 90th-percentile EPA | 126.21 | 126.33 | 58.31 | 58.43 |

## Decisions that wait for the owner

Each is set out, with what happens today, the options and a recommendation, in the feedback
report:

1. [Which seasons to republish for the match order](feedback-report.md#which-seasons-to-republish-for-the-match-order)
   (the rule is [below](#the-match-order-rule)).
2. [The 2-second store wait](feedback-report.md#the-2-second-store-wait): shipped in the
   follow-up because the alternative was a page that can hang, not yet confirmed.
3. [The match page's YouTube player](feedback-report.md#the-match-pages-youtube-player) against
   the tenet's wording.
4. [The pipeline's state files are publicly readable](feedback-report.md#the-pipelines-state-files-are-publicly-readable).
5. [Four degradations still undecided](undecided-degradations.md).

## Deferred by the owner to a later session

Decided as deferred on Tue 12-15; each is an option of
[the API latency report](../../research/2026-12-15-api-latency/api-latency.md#the-options).

- **The pipeline in its own Cloud Run service**, so that nothing a run does can stop the API.
- **API reads off the serving thread**, so a burst of requests is answered in parallel.
- **Tables loaded before an instance takes requests**, so no request waits for a new instance
  or for a publish's copy.

## Faults found that are not fixed

- **The prepared-files check has no retry and no pacing.** One read of the data address that
  times out (30 s) stops the whole check. Between 17:48 and 18:00 PT on Tue 12-15 single reads
  took 4 to 30 s during the check while the same files read one at a time took under 1 s; the
  check failed five times in that span (it passed at 17:05 and 17:53 PT), one of them in
  feedback release 2's ship. Cloudflare
  slowing repeated bursts (seven runs of about ten thousand requests in 15 minutes) is a guess,
  not verified.
- **The ship check can read the home page before the new build is served.** It read the
  previous release's marker seconds after the follow-up's upload and failed a healthy deploy.
  It needs to wait, for a bounded time, for the new release.
- **About 4% of public API requests answer 500 in a few milliseconds** (Tue 12-15 evening):
  `/v3/year/2021`, `/v3/team_year/{n}/{2019..2021}`, and match routes of `2017crc` and
  `2018iri`. The revisions before feedback release 2 answered the same routes 500 all day, so
  it is older than this work.
- **The proxy Worker's lines crowd the recent-logs view.** Its export sends one line per
  proxied API request, enough to push every other line out of the 100 that
  `make sentry-recent-logs` shows.
- **Four improvements to the store wait** from [its review](follow-up-review.md): one wait per
  page load rather than one per read; a report that says how the read ended and who asked; the
  idle prefetch not downloading every file when the store is silent; the bound written into
  the design document.
- **The Records boards order tied matches among completed matches only**, which can differ from
  the season's order during an event (minor; left by its review).
- **A large publish can collide with its own retry.** On Tue 12-15 12:59 PT a full update of
  2026 stopped with `write-failed event/2026ncpem`: R2 refused a write with "Reduce your
  concurrent request rate for the same object". Only one instance was running and the upload
  plan holds each file once. The R2 client retries a write up to five times after a 20-second
  read timeout, so the likeliest cause is a retry arriving while R2 was still finishing the
  first attempt; not reproduced. The next run published. Options: treat that refusal as
  retryable after a pause, or make the write safe to repeat.
- **A job that outlasts Cloud Scheduler's limit still records nothing wrong in the failure
  record.** The run lines show it: a start line with no finish line.
- **A republish whose health check fails** is one Sentry issue and the job's own record, which
  `/info` does not show (2025's on Tue 12-15).
- **A health check that itself crashes during a full current-season update stops that update
  and does not clear by itself.** Unchanged by this work.
- **The API latency lines on an idle instance are not yet seen in production.** Cloud Run gives
  an idle instance no CPU; the lines were corrected before shipping not to count that as a
  stall, but traffic never left the instance idle long enough (the longest gap was 20.5 s) to
  show it.
- **Deploys can be slow to go live:** feedback release 1 took 1,240 s on a busy machine; this
  session's other deploys of Tue 12-15 took 227 to 450 s.

## The match order rule

Since feedback release 2 (owner, Tue 12-15) the season's order is computed where it is needed
and never stored: a match's `time` stays The Blue Alliance's scheduled time, or the stand-in
production gives a match with none, and that is what the API and the files publish. Within an
event the schedule decides what it knows: qualification matches by match number, rounds in
turn, a set's matches by match number, and in the 8-alliance double elimination bracket the
sets in set order. The Blue Alliance's times decide the rest. The matches whose times form the
longest run that agrees with that order, inside the event's frame (its dates widened by three
days, inside its season's year), keep their place; every other match is placed just after the
kept match before it, so one wrong time moves only itself and no match leaves its event's
frame.

A question of sequence uses the season's order (the EPA replay, the health checks, a team's
runs of wins on the Records boards); a question of clock time uses `time` (the API, the pages'
match lists, upcoming matches). The health check `match_order` fails for a match outside its
frame, an event out of its schedule's order, or a team's matches at an event rated after its
matches at an event that comes after it (a division before Einstein); each event some of whose
times the order did not keep is the note `health-check-noted`, with the log line
`MATCH ORDER <event> times_not_kept=<n>`. It passes on every season from 2002 to 2026 as
stored.

## What the API latency lines measure

The lines are meant to give the median and 90th percentile from Sentry alone and to name the
slow requests. What they can say:

- **The server's own time for each request,** from when its HTTP protocol first saw the
  request's bytes to the answer's last byte. The wait behind other requests in the event loop
  (a burst of 24 pages) and a new instance's table load on its first request are inside it.
- **A stall's wait, as an upper bound.** While the event loop is held, requests wait unread in
  the kernel and the process cannot see for how long. A request read right after a stall
  carries the whole stall as its wait, inside its duration, and its line says `took up to …`.
  The interval's summary line states how long the loop stalled and how many requests were read
  after it, so a reader sees which figures hold upper bounds.
- **The requests in flight,** counted from the protocol's read, so a request queued behind
  others names them.
- **Where the serving thread waits during a stall**: the stall line carries its stack, one
  frame per attribute so that Sentry's scrubber cannot blank it whole.

What they cannot say:

- **Time before a request reaches the process**: Cloud Run's front end, the network, an
  instance not yet listening. Cloud Run's request log remains the measure of what the client
  saw.
- **Requests never answered**, such as the queue of a worker killed by gunicorn's timeout; the
  stall start line, flushed when it is sent, still says the thread was held and where.
- **The exact wait of each request read after a stall**: only its bound.

The `api-slow` note stands when a five-minute 90th percentile is over 5 s with at least 10
requests. Comparing a few weeks of notes with Cloud Run's count of slow intervals would show
whether to move it.

## Things to know

- **A restored icon sheet must be removed by hand.** `icon_sheets/2027/7000.860ca6b648c9.webp`
  was put back in R2 with its exact bytes at Tue 12-15 04:19 PT. It exists in R2 only, so no
  clean-up will remove it. It can be deleted any time after Wed 12-16 14:07 PT.
- **The Sentry organisation's name is in checked-in settings and test data,** as the setting
  that says where reports go. It is derived from the account holder's name.
- **Sentry's billing month starts on the 14th,** so the 5,000 errors reset mid-month.
- **This round's worktrees and branches are still in place** under `.worktrees/nf-*`, all
  merged; they are to be removed.
