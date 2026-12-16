# No fallbacks: what is still open, and two rules to keep at hand

This page lists what is still open after the build of the
[no-fallbacks design](../../specs/2026-12-11-no-fallbacks-design.md) and the owner's two
feedback rounds since: the morning feedback round of Tue 12-15 and feedback round 3 (the
owner's feedback of Tue 12-15 at about 23:45 PT). It also keeps two rules that a reader of the
open items needs: the match order rule and what the API latency lines measure. All times are
Pacific.

How the documents divide the work:

- [The feedback report](feedback-report.md) is the record of the morning feedback round,
  deploy by deploy.
- [The report on feedback round 3](feedback-3-report.md) owns what was done in round 3, with
  its evidence, and the four choices that round leaves for the owner. Read it before this page
  for anything about round 3.
- This page owns what stays open (the choices waiting, the faults not fixed) and the two rules.
- The steps taken, with their commands and result lines, are in the
  [build record](build-record.md).

Production runs release `f7f6a16b6ab5` (live Wed 12-16 01:50 PT), the release of feedback
round 3.

## Settled in feedback round 3

The owner asked for these on Tue 12-15 at about 23:45 PT, or decided them then; they are no
longer open. Each is set out in the report on round 3.

- **The match order rule** is settled as shipped in feedback release 2 (the rule is
  [below](#the-match-order-rule)).
- **The nine seasons 2006, 2007, 2008, 2017, 2018, 2019, 2024, 2025 and 2026 are
  republished** under the match order rule; every season's largest change equals the
  predicted figure ([the republish](feedback-3-report.md#the-republish)).
- **The store race replaces the store wait** (`STORE_WAIT_MS`, 2 s), with a head start of
  100 ms (`STORE_HEAD_START_MS`), built and live under the owner's instruction to adjust the
  20 ms example as necessary; the owner can ask for another value
  ([the head start](feedback-3-report.md#the-store-races-head-start)). The rule and the figures
  are in
  [the requirements, F15](../../specs/2026-12-11-no-fallbacks-design-requirements.md#f15-the-browsers-own-storage-and-the-prefetch).
- **The match page's YouTube player is an exception of the tenet**, with no change for a
  visitor; the [root CLAUDE.md](../../../../CLAUDE.md#tenet-pages-read-only-static-files)
  states it and a frontend guard keeps the player to the match page's video.
- **The proxy Worker exports only its exceptions** to Sentry, since Tue 12-15 23:58 PT
  ([the requirements, F13](../../specs/2026-12-11-no-fallbacks-design-requirements.md#f13-errors-go-to-sentry)).
- **API client errors are the client's**: 404, 400 or 422 with a reason, and no Sentry issue
  ([the API errors](feedback-3-report.md#the-api-errors)).
- **The checks inside `make ship` no longer fail a healthy release**
  ([the failed ships](feedback-3-report.md#the-failed-ships-of-tue-12-15); bounds and evidence
  in [DEPLOY.md, "The checks inside make ship"](../../rig/deploy/DEPLOY.md#the-checks-inside-make-ship)).
- **Sentry's issue list means something wrong now**
  ([the issue hygiene design](../../specs/2026-12-16-sentry-issue-hygiene-design.md), which
  owns the process).

## Choices that wait for the owner

- [Four degradations still undecided](undecided-degradations.md); each behaves as before this
  work.
- Four choices from round 3: the store race's head start, the Simulation tab's schedules from
  GitHub, the seasons not republished, and Sentry's filters for missing chunks and hydration
  errors ([Choices for the owner](feedback-3-report.md#choices-for-the-owner)).

Three server changes are not open but deferred by the owner to a later session:
[Deferred by the owner](feedback-report.md#deferred-by-the-owner). One of them, loading the
tables before an instance takes requests, is what removes the stall of each deploy's new
instance (below).

## Faults found that are not fixed

- **The pipeline's bucket stays publicly readable until the old blob addresses are retired.**
  By the owner's decision of Wed 12-16 00:10 PT, `statbotics-staging-site` (every object,
  `state/` included) stays readable by anyone until decommissioning step 8 retires the two
  `blobs-statbotics` addresses, which still answer from it (2 to 106 requests a day over the
  UTC days Sat 12-12 to Tue 12-15). That step, `deploy.sh blobs-retire`, then makes the bucket
  private: public access prevention enforced and the `allUsers` binding removed. The
  decommissioning comes no earlier than Fri 12-18 20:01 PT. No code of the mirror reads the
  bucket without credentials; `make ship` does not change its access.
- **Each deploy's new server instance stalls on its first requests**: 16 to 20 seconds after
  the four deploys of Tue 12-15, and 17 to 18 seconds on the two instances after release
  `f7f6a16b6ab5` (Wed 12-16 01:50 and 01:54 PT), when outside clients waited up to 28 seconds.
  The serving thread sits in a network read with no pipeline run open, and requests queue
  behind it. The ship check now waits it out instead of failing; visitors' API requests in
  those seconds still wait. Loading the tables before an instance takes requests (deferred)
  removes it.
- **Why R2 refused a lone write is unknown.** On Tue 12-15 12:59 PT a full update of 2026
  stopped with `write-failed event/2026ncpem` ("Reduce your concurrent request rate for the
  same object"), a 429, with no other write of that key found. `R2Mirror.put` now writes again
  after 1.5 s on that 429, three writes in all, counts each retry in `r2_retries`, and logs
  Cloudflare's request id; SERVER-7 is resolved in release `f7f6a16b6ab5`. The pipeline's
  other R2 writes (`copy_object` for the live copies, `delete_objects`) do not retry a
  same-key refusal.
- **The path from a real server error to Sentry is shown by tests only**: no real server
  error has occurred since release `f7f6a16b6ab5` went live.
- **Two API answers are left as they are**: a plural query for a season with no tables
  (`/v3/team_years?year=2021`) answers 200 with an empty list, and the Upcoming route's
  default metric `predicted_time` orders nothing.
- **The store race is measured in a desktop browser with its processor throttled.** A real
  phone's storage may be slower; the store-silent count in Sentry is the field measure.
- **The API latency lines on an idle instance are not yet seen in production.** Cloud Run
  gives an idle instance no processor; the lines do not count that as a stall, but from Tue
  12-15 17:45 PT to Wed 12-16 02:10 PT no instance went without a request for a whole
  five-minute interval. A quiet night would show it: a request after a minute or more of no
  traffic with `waited_s` 0 and no stall line. Summary lines carrying the watchdog's frozen
  time per interval (`frozen_s`, beside `stalled_s`) would show it whenever it happens; not
  built.
- **The ship check takes about 134 s**, about 70 s of it the browser tool starting a process
  three times a page.
- **The proxy Worker's exception lines carry no request address.** Logging the method and
  address before rethrowing would add them; it is a change to the production Worker, not
  made. The legacy zone's Worker, in the other account, exports nothing.
- **The Records boards order tied matches among completed matches only**, which can differ from
  the season's order during an event (minor; left by its review).
- **A job that outlasts Cloud Scheduler's limit still records nothing wrong in the failure
  record.** The run lines show it: a start line with no finish line.
- **A republish whose health check fails** is one Sentry issue and the job's own record, which
  `/info` does not show (2025's on Tue 12-15).
- **A health check that itself crashes during a full current-season update stops that update
  and does not clear by itself.**
- **The Simulation tab reads match schedules from GitHub**
  (`raw.githubusercontent.com`, `frontend/src/pagesContent/event/[event_id]/worker.ts`), a
  request to an outside service the tenet's wording does not name; the page suite already
  allows it. The owner's choice:
  [the Simulation tab](feedback-3-report.md#the-simulation-tab-reads-schedules-from-github).
- **Deploys can be slow to go live:** feedback release 1 took 1,240 s on a busy machine; other
  deploys of Tue 12-15 took 227 to 450 s.
- **Five untracked files sit in the deploy checkout** (`5`, `build_offseason_table.py`,
  `chezy-champs-2023-reference.md`, `chezy-champs-2024-reference.md`,
  `chezy-champs-2025-reference.md`). The work of round 3 did not create them and left them
  alone.

## The match order rule

Since feedback release 2 (owner, Tue 12-15; settled in feedback round 3) the season's order is computed
where it is needed and never stored: a match's `time` stays The Blue Alliance's scheduled time,
or the stand-in production gives a match with none, and that is what the API and the files
publish. Within an event the schedule decides what it knows: qualification matches by match
number, rounds in turn, a set's matches by match number, and in the 8-alliance double
elimination bracket the sets in set order. The Blue Alliance's times decide the rest. The
matches whose times form the longest run that agrees with that order, inside the event's frame
(its dates widened by three days, inside its season's year), keep their place; every other
match is placed just after the kept match before it, so one wrong time moves only itself and no
match leaves its event's frame.

A question of sequence uses the season's order (the EPA replay, the health checks, a team's
runs of wins on the Records boards); a question of clock time uses `time` (the API, the pages'
match lists, upcoming matches). The health check `match_order` fails for a match outside its
frame, an event out of its schedule's order, or a team's matches at an event rated after its
matches at an event that comes after it (a division before Einstein); each event some of whose
times the order did not keep is the note `health-check-noted`, with the log line
`MATCH ORDER <event> times_not_kept=<n>`. It passes on every season from 2002 to 2026 as
stored. Under the rule some team's match order changes at 39 events; a team's page lists its
matches by clock time, so at those events a visitor sees an order other than the rated one.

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
- **Each route family's 4xx and 5xx shares**: client errors, which send nothing to Sentry, and
  server errors, each of which is also a Sentry issue.

What they cannot say:

- **Time before a request reaches the process**: Cloud Run's front end, the network, an
  instance not yet listening. Cloud Run's request log remains the measure of what the client
  saw, and of the 5xx answers Cloud Run makes itself (502 at the request limit, 503 when no
  instance answers).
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
- **A release whose pages need something new of a prepared file ships in two releases**: the
  writer first, then its republish, then the pages. The ship uploads the pages before the
  `check-prepared` step, with no publish between them
  ([DEPLOY.md §1](../../rig/deploy/DEPLOY.md#the-checks-inside-make-ship)).
