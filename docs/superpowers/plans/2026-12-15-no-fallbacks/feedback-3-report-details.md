# Feedback round 3: details

The evidence behind [the report on feedback round 3](feedback-3-report.md), sectioned like it.
Read the report first; its terms are used here as it defines them. All times are Pacific.

## What was asked, what was done, and the evidence

**1. Deploy verification.** The release's ship started Wed 12-16 01:46:36 PT, was live at
01:50:45 PT (249 s) and ended `ship: ok` at 01:53:30 PT. The checks after the site was live
took 165 s: the ship check about 134 s (12 reads through its retrying reader, none retried, slowest 0.2 s; all 32 pages ok), the
prepared-files check 27 s (1,423 requests, 0 retried, slowest 0.9 s, 10,512 files), the failure
check ok at its first read. Before the release, the new ship check was run against production
at Wed 12-16 00:06 PT and passed in 288 s; with a wrong commit and a 10 s bound it failed,
naming the address, the bound and what it last saw. `make ship` prints no time per step, so
step times other than these two are inferred from the log's start and end and Cloud Run's log.

The bounds of each verifying step:

| Step | What could fail falsely | Now | Bound |
|---|---|---|---|
| `archive-check`, `failure-init` | one failed R2 call | retried on no answer, 429 or 5xx, three requests | 2 and 5 s apart |
| ship check, commit | `/info` or the home page read too early | one read every 5 s until each names the commit | 180 s each, 45 s a read |
| ship check, other reads | one slow read ended in an error trace | retried, three tries; a 404 is an answer | 2 and 5 s apart |
| ship check, pages | a page slower than a fixed 6 s | judged once drawn and quiet for 1 s | 6 s, or 20 s if not drawn |
| prepared-files check | one read timed out | four tries on a timeout, 429 or 5xx; at most 100 reads a second, 8 at once (16 before) | 2, 5 and 10 s apart, 30 s a read |
| failure check | a malformed answer ended in an error trace | now a named failure | 110 s, unchanged |

**2. Sentry.** See [The Sentry issues](#the-sentry-issues). The after-release checks: `make
sentry-open` at 02:02 PT listed SERVER-D and SERVER-7; both were resolved with a comment
starting "Claude:" (SERVER-7 in release `f7f6a16b6ab5`, created in the server project for the
purpose); `make sentry-open` at 02:06 PT printed `sentry-open: nothing open`. A `make
sentry-test` at 02:03 PT added events to the archived test issues SERVER-1 and SERVER-2 and
opened nothing. 15.7 KB of log lines (7 lines) were discarded by a client on Wed 12-16 UTC;
which one is not established.

**3. Clean-up.** The rule's text is under "Clean up as soon as a thing's use ends" in the
shared instruction file (dotfiles commit `d95d1b4`, Wed 12-16 01:56 PT). Removed by the
coordinator: the unit worktrees and local branches after the review (Wed 12-16 about 00:40
PT); at about 02:00 PT the release worktree and the previous round's open-items worktree, the
round's remote branches, this session's caches and 11 package caches of Dec 11-12. Left, as
another session's or build's: other sessions' scratch folders, the worktree `cr2-polish`, and
old local branches. This report's own worktree stays until its pull request is settled. The
default package cache of `uv` is corrupt (a missing file of one package); every agent used the
one shared cache instead.

**5. The store race.** Read times of the browser's store, measured in the page suite's
browser with the processor slowed, 54 reads per row (cold and warm together):

| Slowdown | File | Over 20 ms | Over 50 ms | Over 100 ms | Over 150 ms |
|---|---|---|---|---|---|
| none | small (6 KB) | 0 | 0 | 0 | 0 |
| none | large (3.4 MB season list) | 15 | 5 | 0 | 0 |
| 4x | small | 0 | 0 | 0 | 0 |
| 4x | large | 54 | 7 | 0 | 0 |
| 6x | small | 0 | 0 | 0 | 0 |
| 6x | large | 54 | 47 | 3 | 2 |

A store that does not answer now costs 100 ms instead of 2 s. A read whose network also fails
still waits up to 2 s (`STORE_SILENT_MS`) for the store before the status line, since a stored
copy would answer it. Head starts never add up on one page. In production, with a second tab
holding the store for 25 s: `/event/2026cancmp` started its requests at 160 ms and had data at
205 ms; `/team/254/2027` had data at 349 ms; `/teams?year=2026` at 210 ms. One `store-silent`
log line arrived (02:00:14 PT, outcome `data`) and no issue. The measurements are of a desktop
browser; a phone's storage may be slower.

**7. The bucket.** `statbotics-staging-site` grants anyone read access to every object.
The only caller without credentials is the Worker serving the blob addresses. Its requests by
UTC day: 12-09 1,130; 12-10 1,780; 12-11 1,046; 12-12 106; 12-13 13; 12-14 2; 12-15 78; 12-16 23
by 00:00 PT. `make ship` runs no step that touches a bucket's access (traced at the join and
tested); `deploy.sh blobs-retire` makes the bucket private after both blob addresses are
deleted.

**8. The API errors.** See [The API errors](#the-api-errors).

**9. The proxy Worker.** Before the change it had sent 24,397 lines (37.1 MB) since Tue 12-15
07:31 PT, of 26,021 lines in all. The setting was applied Tue 12-15 23:58 PT. Whether
exceptions still export with request lines off was tested on a temporary Worker, routed for
two minutes (Tue 12-15 23:51 to 23:56 PT) and then deleted: each exception sent one line,
about 800 bytes, with no address or header. The same test showed that uploading the script
resets the export, so `deploy.sh` now re-applies it after each upload. From the release to
02:10 PT: server 81 lines, pages 1 line, proxy Worker 0.

**10. Idle instances.** 108 instance-intervals of 11 instances, Tue 12-15 17:45 to Wed 12-16
02:10 PT: every instance had a request in every interval of its life. What would show the
handling: a request after a minute or more of no traffic, with no wait and no stall line.

## The failed ships of Tue 12-15

| Release | Deploy | Judged |
|---|---|---|
| `016b96240799` | Remaining features 1 | real: `write-failed event/2026ncpem` at 12:59 PT |
| `cbbd5dff48c3` | Feedback release 2 | false: one read timed out |
| `6a003686b990` | Remaining features 2 | real: a file read by its windows before any publish wrote them |
| `390d328c5146` | The follow-up | false: home page read before the new build |
| `52c59dec961e` | The other session's deploy, 22:02 PT | false: `/info` timed out on the new instance |

Why the ship check took 134 s at this release: each of 32 pages costs three runs of the
browser tool (`goto` 0.3 to 0.6 s, the settle 1.8 to 2.5 s of which about 1 s is the quiet
wait, the result 0.7 to 1.0 s); a bare run costs 0.75 s. Running several calls in one process
would remove most of the 70 s; noted, not proposed.

## The Sentry issues

Read Wed 12-16 about 00:00 PT; release `1bd565738341` was live.

| Issue | What it was | What was done |
|---|---|---|
| SERVER-1 | Test report from the server | archived for good |
| SERVER-2 | Test report from the deploy rig | archived for good |
| SERVER-3 | A deliberately failed run of the location workflow | archived, then resolved after the review |
| PAGES-1 | A test error sent by hand | resolved |
| PAGES-2 | A deliberate check of a blocked file | resolved |
| SERVER-C | Ship check failures, Tue 12-15 19:30 and 22:02 PT | resolved: false alarms, checks fixed |
| SERVER-B | Prepared-files check failures, Tue 12-15 17:58 and 18:44 PT | resolved: one false, one an expected miss fixed by republish |
| SERVER-9 | The ship's failure check failing on SERVER-7 | resolved |
| SERVER-8 | The failure check's alarm for SERVER-7 | resolved |
| SERVER-6 | A tick late behind two republish jobs | resolved |
| SERVER-4 | The failure record unreadable once, Tue 12-15 09:24 PT | resolved; cause unknown |
| SERVER-5 | 2025 health check failed: The Blue Alliance's times put qualifiers after playoffs | resolved in `cbbd5dff48c3`, which orders qualifiers by number |
| PAGES-3 | A read the browser abandoned as the visitor left (believed) | resolved in `d456985222f8` |
| PAGES-4, -5, -6 | A crawler in a data-centre town reading through a days-old index | resolved in `cbbd5dff48c3` |
| PAGES-8 | An index 4 days old read from the network; the same pattern inferred | resolved |
| PAGES-7 | "Error: undefined", no stack, one page in Detroit; likely an extension, unproven | resolved |
| SERVER-7 | R2 refused a write of `v2/event/2026ncpem…` | resolved in `f7f6a16b6ab5` |
| SERVER-D | 2006 republish stopped: The Blue Alliance did not answer for a 2027 team list | resolved after the nine seasons |

Sentry's own crawler and legacy-browser filters are on but cannot act on the pages' reports,
which carry no request headers; so the page collector itself does not start for a user agent
naming a bot, crawler, spider or slurp. The user agent is never sent. Everything stays inside
the free plan.

## The republish

| Season | Run (PT) | Duration | Teams | EPA changed | Rank changes | Starting EPA change | Health |
|---|---|---|---|---|---|---|---|
| 2006 | Tue 12-15 23:47–23:51 | 107 s, stopped | 1,125 | 452 | 736 | 0.00 | note `match_order` |
| 2007 | Tue 12-15 23:56–Wed 00:01 | 151 s | 1,270 | 814 | 637 | 2.27 | clean |
| 2008 | Wed 12-16 00:06–00:11 | 218 s | 1,498 | 523 | 565 | 0.89 | clean |
| 2017 | Wed 12-16 00:17–00:25 | 357 s | 3,331 | 614 | 1,045 | 0.00 | note; memory high |
| 2018 | Wed 12-16 00:32–00:42 | 473 s | 3,617 | 968 | 1,253 | 1.98 | note |
| 2019 | Wed 12-16 00:48–00:59 | 579 s | 3,760 | 362 | 1,163 | 0.18 | note; The Blue Alliance unavailable twice |
| 2024 | Wed 12-16 01:02–01:12 | 448 s | 3,477 | 393 | 717 | 0.04 | note; memory high |
| 2025 | Wed 12-16 01:18–01:27 | 478 s | 3,803 | 584 | 950 | 0.19 | note; memory high |
| 2026 | Wed 12-16 01:32–01:42 | 471 s | 3,835 | 565 | 481 | 0.79 | note |

"EPA changed" counts teams whose EPA moved by more than 0.005. Each season had the same teams
and ranked teams before and after. Memory high means 75% or more of 8 GB; nothing failed. The
final checks at Wed 12-16 01:43 PT: prepared-files check ok (10,512 files), failure check ok,
the live health check ok.

## The API errors

The week of Tue 12-08 23:48 to Tue 12-15 23:48 PT, 168,373 requests, read from Cloud Run's
request log:

| Route | 5xx | Mostly |
|---|---|---|
| `/v3/match/{match}` | 1,037 | Scouty asking for matches of off-season events before 2025 |
| `/v3/team_year/{team}/{year}` | 362 | season 2021, or a team that did not play that season |
| `/v3/year/{year}` | 135 | `/v3/year/2021` |
| `/v3/data/failures` | 42 | the failure check's 503 while a source failed (designed) |
| `/v3/team_years?metric=…` | 10 | a metric that is no column |
| `/v3/data/gc_blobs` | 7 | the blob collection at Cloud Run's limit |
| retired `/v3/site/*` routes | 5 | requests around their retirement |
| others | 7 | absent events, one failed update, one 502 at the one-hour limit |

The review confirmed the 404s are true: 2021 is skipped by design and off-season events
before 2025 are not ingested. After the release (Wed 12-16 01:54 PT) every test request
answered 404, 400 or 422 with its reason in 0.11 to 0.33 s; in the hour to 02:06 PT the public
API's 4xx share was 0.6% and its 5xx share 0.3%, all from the old server before 01:35 PT. Left
as they are: a plural query for a season with no tables answers 200 with an empty list, and
the Upcoming route's default order `predicted_time` orders nothing.

## Decisions the agents took

The owner may overrule any of these.

- **The head start is 100 ms**, not 20 ms, from the measurements above. One constant
  (`STORE_HEAD_START_MS`) changes it.
- **No note on a high 5xx share.** Every server error is now a Sentry issue, so such a note
  would repeat Sentry. 5xx answers Cloud Run makes itself never reach the server and stay in
  its request log.
- **The proxy Worker's exception lines carry no request address.** Logging the method and
  address before rethrowing would add it; that is a change to the production Worker, not
  made.
- **No counter of frozen time in the latency lines.** It would show the idle case whenever it
  happens; not built.
- **Sentry's second mail workflow** ("Send a notification when pull requests are ready",
  Sentry's own) was left alone; changing it is a Sentry setting nobody asked for.

## Where the sources disagree

- **What R2 answered.** One agent read SERVER-7 as a 503 after the client's five tries; the
  review showed by a local test that it was a 429, which the client does not retry and the fix
  does. The open-items page as shipped still called it not established.
- **Where "about 10,000 requests" came from**: the sum of seven runs, or the count of files
  judged (see [the report's slips](feedback-3-report.md#slips)).
