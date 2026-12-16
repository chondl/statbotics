# No fallbacks: what is still open, and two rules to keep at hand

This page lists what is still open after the build of the
[no-fallbacks design](../../specs/2026-12-11-no-fallbacks-design.md), the owner's feedback of
Tue 12-15 and the owner's decisions of Wed 12-16 (feedback round 3), and keeps two rules that a
reader of the open items needs: the match order rule and what the API latency lines measure.
What was done in the feedback round of Tue 12-15, deploy by deploy, is in
[the feedback report](feedback-report.md), the record of that round; the steps taken, with
their commands and result lines, are in the [build record](build-record.md). All times are
Pacific.

Production runs release `1bd565738341` (Tue 12-15 22:42 PT). The release of feedback round 3
is the next deploy; it carries what the section
[Settled in feedback round 3](#settled-in-feedback-round-3) lists.

## Settled in feedback round 3

The owner decided these on Wed 12-16; they are no longer open.

- **The match order rule** is settled as shipped in feedback release 2 (the rule is
  [below](#the-match-order-rule)).
- **The nine seasons 2006, 2007, 2008, 2017, 2018, 2019, 2024, 2025 and 2026 are republished**
  under the match order rule. They were republished oldest first between Tue 12-15 23:47 PT
  and Wed 12-16 01:42 PT. In every season the largest change in a team's EPA and the count
  of teams moving by more than 0.5 equal the predicted figures (largest changes: 2006 3.08,
  2007 0.59, 2008 0.39, 2017 2.90, 2018 1.92, 2019 0.30, 2024 0.39, 2025 0.51, 2026 0.24).
  No season failed a health check, and no season's accuracy moved by more than 0.0014.
  The seasons 2009 to 2016 and 2020 to 2023 were not republished: their starting EPA still
  comes from the 2008 and 2019 figures as they stood before, which changed by at most 0.39
  and 0.30; the earlier analysis puts the effect on their final EPA within 0.10.
- **The store race replaces the store wait** (`STORE_WAIT_MS`, 2 s). A page reads the browser's store and,
  if the store has not answered within a head start of 100 ms (`STORE_HEAD_START_MS`), starts
  the network read too; the first usable answer is drawn. The 100 ms was chosen from
  measurements in the page suite's browser: at 20 ms nearly every large stored file on a
  throttled device would also be downloaded. A store silent for 2 s (`STORE_SILENT_MS`) is
  still reported. Requirements F15.3 has the rule and the figures.
- **The match page's YouTube player is an exception of the tenet**, with no change for a
  visitor; the [root CLAUDE.md](../../../../CLAUDE.md#tenet-pages-read-only-static-files) states it and a frontend guard keeps the player to the match
  page's video.
- **The proxy Worker exports only its exceptions** to Sentry, live since Tue 12-15 23:58 PT
  (`make proxy-logs-export`). Until then it sent one line per API request: 24,397 lines and
  37.1 MB from Tue 12-15 07:31 PT, about 94% of all log lines and, at that rate, about 32% of
  the month's 5 GB. An exception line carries no request header, address or place (F13.8).
- **API client errors are the client's.** A request for something the mirror does not hold
  answers 404, a `metric` that is no column 400, a bad parameter 422; none is a Sentry issue.
  Of the 1,605 answers 5xx in the week to Tue 12-15, 1,554 become 4xx; the 51 left are the
  failure check's 503s while a source failed, the blob collection's 503s and 504s at Cloud
  Run's limit, one failed trailing cycle and one 502 at Cloud Run's request limit. A real
  exception in a request is now a Sentry issue per route pattern and cause.
- **The checks inside `make ship` no longer fail a healthy release.** The ship check waits,
  bounded (180 s each), for `/info` and then the home page to name the new commit, and judges
  each page once it has drawn; `check-prepared` retries a slow or refused read and
  paces its reads (1,429 requests in 39 s on Wed 12-16); no check ends in an error trace.
  DEPLOY.md §1, "The checks inside make ship", has the bounds and their evidence.
- **Sentry's issue list means something wrong now.** Every issue open on Wed 12-16 was
  reviewed and fixed or resolved with a comment; `make sentry-open` lists what is left. A ship
  step that passes resolves its own `Deploy failed at <step>` issue, test reports are archived
  for good, status lines are grouped by kind of file, and crawlers send no reports
  ([the issue hygiene design](../../specs/2026-12-16-sentry-issue-hygiene-design.md)). The
  pages' two notes, a silent browser store and a read through a stale index, are log lines,
  not issues: they send no mail and are read with the server's notes. An issue a test made
  with the fingerprint of a real failure is resolved, not archived for good, so a real failure
  still mails (the location workflow's test issue was, Wed 12-16).

## Decisions that wait for the owner

- [Four degradations still undecided](undecided-degradations.md); each behaves as before this
  work.

Three server changes are not open but deferred by the owner to a later session:
[Deferred by the owner](feedback-report.md#deferred-by-the-owner). One of them, loading the
tables before an instance takes requests, is what removes the stall of each deploy's new
instance (below).

## Faults found that are not fixed

- **The pipeline's bucket stays publicly readable until the old blob addresses are retired.**
  By the owner's decision of Wed 12-16 00:10 PT, `statbotics-staging-site` (every object,
  `state/` included) stays readable by anyone until decommissioning step 8 retires the two
  `blobs-statbotics` addresses, which still answer from it (2 to 106 requests a day from Sat
  12-12 to Tue 12-15). That step, `deploy.sh blobs-retire`, then makes the bucket private:
  public access prevention enforced and the `allUsers` binding removed. The decommissioning
  comes no earlier than Fri 12-18 20:01 PT. No code of the mirror reads the bucket without
  credentials; `make ship` does not change its access.
- **Each deploy's new server instance stalls for 16 to 20 seconds on its first requests.** The
  latency lines showed it after four deploys on Tue 12-15: the serving thread sits in a network
  read with no pipeline run open, and requests queue behind it. The ship check now waits it out
  instead of failing; visitors' API requests in those seconds still wait. Loading the tables
  before an instance takes requests (deferred) removes it.
- **SERVER-7, a write R2 refused at the same key, is open until the fix is seen in
  production.** On Tue 12-15 12:59 PT a full update of 2026 stopped with `write-failed
  event/2026ncpem` ("Reduce your concurrent request rate for the same object"). R2 takes one
  write a second to a key. `R2Mirror.put` now writes again after 1.5 s when R2 answers 429, three
  writes in all. The two accounts of the answer differ: Sentry's event reads as a 503 after the
  client's own retries, the fix's reading is a 429 the client does not retry; which one R2 sent
  is not established, and if it was a 503 the fix does not cover it. The pipeline's other R2
  writes (`copy_object` for the live copies, `delete_objects`) do not retry a same-key refusal,
  and a failed call's `r2_retries` on the run line under-counts its retries.
- **SERVER-D, the 2006 reprocess of Tue 12-15 23:51 PT, stopped** because The Blue Alliance did
  not answer for a 2027 team list in the chained current-season re-render. It is resolved once
  a 2006 reprocess finishes `ok` (the republish above).
- **The API's new client errors are not yet seen in production**: after the deploy, a few of
  the week's 500s (`/v3/year/2021`, `/v3/match/2018iri_qm14`) should answer 404 with a detail,
  and `make api-latency` should show the 4xx share. A plural query for a season with no tables
  (`/v3/team_years?year=2021`) answers 200 with an empty list, and the Upcoming route's default
  metric `predicted_time` orders nothing; both are left as they are.
- **The store race is measured in a desktop browser with its processor throttled.** A real
  phone's storage may be slower; the store-silent count in Sentry is the field measure. The
  head start is one constant (`STORE_HEAD_START_MS` in `frontend/src/api/core/store.ts`) if
  20 ms is wanted regardless of the duplicate downloads.
- **The API latency lines on an idle instance are not yet seen in production.** Cloud Run
  gives an idle instance no processor; the lines do not count that as a stall, but from Tue
  12-15 17:50 to 23:40 PT no instance sat idle for a whole five-minute interval and then took
  requests. A quiet night would show it: a request after a minute or more of no traffic with
  `waited_s` 0 and no stall line. Summary lines carrying the watchdog's frozen time per
  interval (`frozen_s`, beside `stalled_s`) would show it whenever it happens; not built.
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
  allows it.
- **Deploys can be slow to go live:** feedback release 1 took 1,240 s on a busy machine; other
  deploys of Tue 12-15 took 227 to 450 s.

## The match order rule

Since feedback release 2 (owner, Tue 12-15; settled Wed 12-16) the season's order is computed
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
  `check-prepared` step, with no publish between them (DEPLOY.md §1).
