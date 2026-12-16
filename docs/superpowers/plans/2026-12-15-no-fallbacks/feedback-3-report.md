# Feedback round 3: what was done

> **Note, Wed 12-16.** The owner has decided this report's four choices, and the report below
> is kept as written. The head start now goes by the kind of file (20, 100 and 150 ms), not
> 100 ms for every file. The schedule templates stay on GitHub, and the tenet names the read.
> The seasons 2009 to 2016, 2020, 2022 and 2023 are not republished. Sentry's filters for
> missing chunks and hydration errors are off, and old builds' files stay served for 7 days
> after each build's successor ships. The
> [open-items page](open-items-for-the-owner.md#decided-in-feedback-round-4) sets out each
> decision.

Feedback round 3 is the owner's feedback of Tue 12-15 at about 23:45 PT, ten items. Nine were
done, and every code change among them was reviewed and shipped in one release: pull request
111, release `f7f6a16b6ab5`, merged Wed 12-16 01:46 PT and live at Wed 12-16 01:50 PT. Its
ship ended `ship: ok`, and every check after it passed. One, item 7, was deliberately not
done: the pipeline's bucket stays publicly readable, because the owner said to wait (Wed 12-16
00:10 PT). Item 10's check was run, but the case it looks for never occurred. Four choices wait for the owner, each set out below under
[Choices for the owner](#choices-for-the-owner).

This report owns what was done in round 3 and its four choices. What stays open across rounds
is owned by [the open-items page](open-items-for-the-owner.md), whose opening says how the
documents divide the work. The full Sentry, republish and API tables, the bounds of each check
and the agents' other decisions are in [the details file](feedback-3-report-details.md),
sectioned like this page. Deploys of Tue 12-15 carry the names of
[the feedback report](feedback-report.md), the record of the morning feedback round of
Tue 12-15. All times are Pacific.

**Names used throughout.** The **ship check** (`ship-check`) loads a sample of pages after a
deploy and confirms they show the new release. The **prepared-files check** (`check-prepared`)
reads every file the pages need from the data address, where pages read their files. The
**failure check** (`failure-check`) asks the server whether any pipeline run has failed. A
**health check** tests a season's data after the pipeline computes it. **R2** is Cloudflare's
file store, which holds the prepared files. **Cloud Run** is Google's service that runs the
mirror's server. **Sentry** is the error service; an **issue** is its grouping of error
reports. A **republish** computes a season again and publishes its files anew. **EPA** is the
team rating the site publishes. The **tenet** is the owner's rule that a page reads only static
files served by Cloudflare and reaches no outside service but the few it names. A page's
**status line** is the message it shows when it cannot load its data. The **browser's store**
is the copy of files a visitor's browser keeps from earlier visits. The **page suite** is the
project's tests that load pages in a real browser. The **API latency lines** are the server's
log lines in Sentry on slow requests and on each five-minute interval
([what they measure](open-items-for-the-owner.md#what-the-api-latency-lines-measure)).

## What was asked, what was done, and the evidence

In the owner's order. "In production" is what was seen on the live mirror after the release,
Wed 12-16 01:54 to 02:10 PT.

| # | Asked | Done | Evidence in production |
|---|---|---|---|
| 1 | Make deploy verification accurate | The checks inside `make ship` wait, bounded, for what a healthy release takes time to show, and retry a slow or refused read; a missing file, a wrong commit or a new failure still fails them ([below](#the-failed-ships-of-tue-12-15)) | In the release's ship of Wed 12-16 01:46 PT the ship check passed in 134 s (commit on the server after 1 s, on the pages after 0 s), and the prepared-files check passed with 0 retries (1,423 requests in 27 s, 10,512 files) |
| 2 | Review every Sentry issue, fix it, resolve it; a process against noisy alerts | All 20 issues reviewed, each fixed or resolved with a comment; the issue list now means "something is wrong now" ([below](#the-sentry-issues)) | Nothing open at Wed 12-16 02:06 PT; a test report afterwards opened nothing and sent no mail |
| 3 | Clean up promptly; the 85% disk guard is only a backstop | The rule is in the shared instruction file every session reads, committed to the dotfiles Wed 12-16 01:56 PT. Round 3's worktrees, branches and caches were removed as each merge was verified | Removed: round 3's six worktrees and the morning round's last one, their local and remote branches, the coordinator's caches and 11 stale package caches of Fri 12-11 and Sat 12-12. Left: another build's worktree and other sessions' files |
| 4 | Republish the nine seasons 2006, 2007, 2008, 2017, 2018, 2019, 2024, 2025, 2026 | Republished oldest first, Tue 12-15 23:47 PT to Wed 12-16 01:42 PT ([below](#the-republish)) | Every season's largest change equals the predicted table; no health check failed; the prepared-files check and the failure check passed afterwards |
| 5 | Race the browser's store against the network, with a head start of about 20 ms, adjusted as necessary but kept fast | The **store race**: a page reads the browser's store and, if it has not answered within a **head start**, starts the network read too; the first usable answer is drawn. Built and live with a head start of 100 ms, by the owner's instruction to adjust the 20 ms ([the head start](#the-store-races-head-start)) | With the store held busy, data was in hand 205 to 349 ms after opening the page; no extra request on a return visit |
| 6 | Name the YouTube player in the tenet's exceptions | The tenet now names the match page's YouTube player, and a test keeps the player to that one place | Two match pages showed the player |
| 7 | Make the bucket's state files private | Held, by the owner's word. The whole bucket (not only `state/`) is public, and the old **blob addresses** (two former download addresses, still read by a few callers) serve files from it. The bucket becomes private as the last step of the **blob retirement**, the step of the old services' decommissioning that deletes those addresses, no earlier than Fri 12-18 20:01 PT; `make ship` never changes it | Bucket unchanged, as intended |
| 8 | Fix the API's errors: 4xx for a bad request, no Sentry issue for a client's mistake | A request for something the mirror does not hold answers 404, a bad parameter 400 or 422; a real fault is a Sentry issue ([below](#the-api-errors)) | Every test request answered as designed; the new release has answered no 5xx |
| 9 | Make the proxy Worker export only errors | The proxy Worker (the Cloudflare program in front of the API) now exports only its exceptions to Sentry; uploading its script re-applies the setting | No line from it since Tue 12-15 23:57 PT. Before, it sent 94% of all log lines, about 32% of the month's 5 GB at that rate |
| 10 | Check how the API latency lines handle an instance left idle (Cloud Run gives it no processor, which the lines must not count as a stall) | Read the lines of 11 server instances from Tue 12-15 17:45 PT to Wed 12-16 02:10 PT | No evidence yet: no instance went without a request for a whole five-minute interval, so the idle case never occurred |

## The failed ships of Tue 12-15

Five ships failed on Tue 12-15. Three failures were false: the release was healthy and the
check read too early or once too often. Two were real. "The other session" is the session that
built the Records page and other features beside this work.

| Deploy | Step that failed | False or real | What the check does now |
|---|---|---|---|
| Remaining features 1 (the other session's Records page), Tue 12-15 12:46 PT | failure check | **Real.** R2 refused a write, and the update of the trailing season (2026, the previous season, still updated) stopped and published nothing until the next run | Still fails on it. The pipeline now writes again after 1.5 s when R2 refuses, three writes in all, and counts each retry |
| Feedback release 2 (the morning round's second release), Tue 12-15 17:50 PT | prepared-files check | False: one read timed out | Retries a slow or refused read (four tries) and paces its reads; a 404 is still a miss at once |
| Remaining features 2 (the other session's further pages), Tue 12-15 18:34 PT | prepared-files check | **Real.** The pages went live before any publish had written what they needed, so visitors saw the status line until the republish | Still fails. Its message names the republish command, and such a change now ships in two releases: the writer first, then the pages |
| The follow-up (the morning round's last release), Tue 12-15 19:22 PT | ship check | False: it read the home page before the new build was served | Waits up to 180 s for the home page to name the new commit |
| The other session's deploy, Tue 12-15 22:02 PT | ship check | False: the server's `/info` timed out on a new instance's stall | Waits up to 180 s for `/info`, 45 s a read; no check ends in an error trace |

The ship check before this release took 288 s, measured by the agent that rebuilt it, against
the release then live, at Wed 12-16 00:06 PT: it waited a fixed 6 s on each of 32 pages. It
now judges a page once the page has drawn and been quiet for 1 s, and in this release's ship of
Wed 12-16 01:46 PT it took 134 s.

## The Sentry issues

Twenty issues were open during the **Sentry review**, an agent's review of every open issue on
Wed 12-16 from about 00:00 PT; one of them (SERVER-D) arrived while it ran.
[The details file](feedback-3-report-details.md#the-sentry-issues) has one row per issue.

| Issues | What they were | What was done |
|---|---|---|
| SERVER-1, SERVER-2, SERVER-3, PAGES-1, PAGES-2 | Test reports sent on purpose | SERVER-1 and SERVER-2, whose grouping no real report shares, are archived for good; the other three resolved. SERVER-3 was archived at first, then resolved, because a real failure of the weekly location workflow (a GitHub job that remakes the location tables) would have joined it silently |
| SERVER-B, SERVER-C | Failures of the prepared-files check (SERVER-B) and of the ship check (SERVER-C), Tue 12-15 | Resolved; the false ones are fixed by the new waits ([above](#the-failed-ships-of-tue-12-15)) |
| SERVER-7, SERVER-8, SERVER-9 | R2 refused a write; the failure check's alarm and the ship's failure for it | SERVER-8 and SERVER-9 resolved; SERVER-7 resolved in this release, which retries the write |
| SERVER-4, SERVER-6 | The failure record unreadable once; a job late behind two republishes | Resolved; the cause of SERVER-4 is unknown and a recurrence reopens it |
| SERVER-5 | A 2025 health check failed on match order | Resolved in the release that fixed the order |
| PAGES-3 | A read the browser abandoned as the visitor left | Resolved in the release that stopped reporting those |
| PAGES-4, PAGES-5, PAGES-6, PAGES-8 | A crawler reading through a days-old index | Resolved; crawlers no longer send reports |
| PAGES-7 | "Error: undefined" with no stack, which no site code makes | Resolved as likely not the site's; such an error now names its file and line |
| SERVER-D | The 2006 republish stopped when The Blue Alliance did not answer | Resolved once all nine seasons had been republished |

**The process now.** An open issue means something is wrong now; `make sentry-open` lists the
issues and is part of every check of the mirror, and each is fixed or resolved with a comment
saying why, or left open with a name of who is responsible for it. Test reports, ship steps
that pass, cleared alarms and the pages' two notes (a browser store that did not answer, a
page read through an old index; log lines, never issues) leave the list by themselves, and
one mail goes out per episode of something wrong. The process is owned by
[the issue hygiene design](../../specs/2026-12-16-sentry-issue-hygiene-design.md).

Sentry use this billing month: 27 of 5,000 errors and 38.9 MB of 5 GB of log lines (0.78%),
mostly the proxy Worker's lines before they stopped.

## The republish

The nine seasons were republished under the match order rule (matches rated in the
schedule's order; [the rule](open-items-for-the-owner.md#the-match-order-rule)), oldest first,
between Tue 12-15 23:47 PT and Wed 12-16 01:42 PT. "Largest change" is the largest change in
one team's EPA; "over 0.5" counts teams whose EPA moved by more than 0.5. Both equal the
predicted table of [the feedback report](feedback-report.md#which-seasons-to-republish-for-the-match-order)
in every season. Accuracy is the share of matches whose winner the ratings predicted.

| Season | Largest change | Over 0.5 | Accuracy before → after |
|---|---|---|---|
| 2006 | 3.08 | 14 | 0.6850 → 0.6850 |
| 2007 | 0.59 | 2 | 0.6352 → 0.6366 |
| 2008 | 0.39 | 0 | 0.6996 → 0.6991 |
| 2017 | 2.90 | 14 | 0.6693 → 0.6691 |
| 2018 | 1.92 | 13 | 0.7437 → 0.7438 |
| 2019 | 0.30 | 0 | 0.7322 → 0.7321 |
| 2024 | 0.39 | 0 | 0.7630 → 0.7629 |
| 2025 | 0.51 | 1 | 0.7839 → 0.7839 |
| 2026 | 0.24 | 0 | 0.7981 → 0.7980 |

The 2006 job published 2006, then stopped in its second part, the re-render of the current
season (2027), because The Blue Alliance did not answer within 30 s. The scheduled update at
Tue 12-15 23:55 PT re-rendered 2027 in full, so 2027 lost nothing. No other job failed.

## The API errors

The public API answered 1,550 server errors (5xx) to its 164,864 requests in the week to
Tue 12-15 (0.94%); with the server's other routes, 1,605. The share of about 4% that prompted
the item was an evening window of Tue 12-15. The cause was one piece of upstream code that
wrapped every route: it caught every exception and answered 500 with an empty body. So a
request for something absent became a 500, and a real fault never reached Sentry. The mirror
skips the 2021 season by design (`backend/src/data/main.py:379`), and requests for it were one
such absent thing. One outside client (Scouty) made most of the errors, mainly asking for
matches of off-season events before 2025, which the mirror does not hold.

The wrapper is gone. Of the 1,605, 1,554 (96.8%) now answer 404, 400 or 422 with a reason.
The 51 left (3.2%) are real or designed: 42 from the failure check answering 503 while a
source was failing, 7 from the blob collection (the nightly clean-up of replaced files) at
Cloud Run's limit, one failed trailing-season update and one request cut off at Cloud Run's
one-hour limit. No correct request had ever answered 500. The **code review** (the review of
the whole release before it shipped) found that a few out-of-range numbers (an offset past 64
bits, a negative limit) would still cause a 500 and a Sentry issue; every numeric parameter is
now bounded and answers 422. After the release the new server answered no 5xx. Two answers
are left as they are: a plural query for 2021 answers 200 with an empty list, and the
Upcoming route's default order sorts nothing.

## Choices for the owner

The choices already open before this round, the four undecided degradations, and the three
server changes the owner deferred are on
[the open-items page](open-items-for-the-owner.md#choices-that-wait-for-the-owner) and are not
repeated here. The agents' written results for each item leave no other choice to the owner.
A few smaller decisions the agents took themselves, which the owner may overrule, are listed in
[the details file](feedback-3-report-details.md#decisions-the-agents-took).

### The store race's head start

**What it is.** The head start is how long a page waits for the browser's store before it
also asks the network. The owner's example was 20 ms, with the instruction "Adjust the 20ms
timing as necessary, but keep it fast". The agent that built the race measured and chose
100 ms; the coordinator accepted it under that instruction and told the owner in the
conversation at about Wed 12-16 00:05 PT. The owner has not objected. It is built and live at
100 ms.

**What the live code does, with the figures.** Measured in the page suite's browser with its
processor throttled (run 4 or 6 times slower, standing in for a slow device), 54 reads each. Small stored files answer in under
15 ms at every throttle. The largest stored file, a season's team list (3.4 MB stored, 640 KB
over the wire), took over 20 ms in 15 of 54 reads unthrottled and in every read at 4x and 6x;
over 50 ms in 5, 7 and 47 of 54; over 100 ms only in 3 of 54 at 6x. When the store answers
after the head start, the network read has already begun, so the page downloads the file a
second time and inflates and parses it in the page.

**Options and what a visitor sees.**

- **20 ms.** A store that never answers costs a visitor 20 ms. On a slow device nearly every
  visit to a page with a season's team list downloads it a second time (640 KB) and parses it.
- **50 ms.** A stuck store costs 50 ms. The duplicate download happens in about one read in
  eleven unthrottled and on most reads at 6x.
- **100 ms (live).** A stuck store costs 100 ms, where the old store wait cost 2 s. The
  duplicate download happens in about one read in eighteen at 6x and not otherwise.

**Recommendation.** Keep 100 ms. It is fast for a stuck store and spares slow devices the
duplicate download. The value is one constant (`STORE_HEAD_START_MS`).

**Not known.** How a real phone's storage compares with a throttled desktop browser; the
`store-silent` count in Sentry is the measure from the field.

### The Simulation tab reads schedules from GitHub

**What it is.** An event page's Simulation tab fetches a match schedule template from GitHub
(`raw.githubusercontent.com`, the Cheesy Arena field software's schedules, one file per count
of teams and matches). The code dates from upstream in April 2024; this work did not add it.
The tenet says a page "sends nothing else to any outside service" beyond Sentry, The Blue
Alliance and YouTube's player, so as worded it is untrue, as it was for the YouTube player.

**What the live code does.** The fetch works. The frontend's fetch guard has allowed it by
name since Fri 12-11, and the page suite allows it too. Nothing records how often it is used.

**Options.**

- **Name it as a fourth outside service in the tenet.** A wording change and a guard rule like
  the YouTube one. A visitor sees no change. The page still depends on GitHub answering.
- **Publish the schedules as prepared files** in R2, read from the data address like every
  other file. The tenet then holds as worded and the page no longer depends on GitHub. It is
  pipeline and page work, and the files must be listed and checked like the others. A
  visitor sees no change if it is done right.

**Recommendation.** Name it in the tenet now. It costs nothing, it matches what was done for
the YouTube player, and the files are fixed templates rather than live data. Moving them
into R2 can follow if the owner wants no page to depend on GitHub.

**Not known.** What a visitor of the Simulation tab sees when GitHub does not answer; how many
visitors use the tab; how often the templates change upstream.

### Whether to republish 2009 to 2016, 2020, 2022 and 2023

**What it is.** A season's starting EPA comes from the end values of the season before. The
republish changed the 2008 end values by at most 0.39 and the 2019 end values by at most 0.30.
The eleven seasons after them that were not republished (2009 to 2016, 2020, 2022 and 2023)
still start from the 2008 and 2019 values as they stood before. Starting EPA is published in
the API's team-season figures.

**What is measured.** The earlier analysis behind the predicted table, not this round, put the
effect on these seasons' end-of-season EPA within 0.10; that was known when the owner chose the
nine seasons. Their starting EPA was not measured this round. A season's starting EPA can
change by more than the previous season's largest end change: among the republished seasons,
2008's starting EPA changed by up to 0.89 where 2007's end values changed by up to 0.59, and
2026's by up to 0.79 where 2025's changed by up to 0.51. So 0.39 and 0.30 do not bound how far
the starting EPA of 2009 and 2020 is off.

**Options.**

- **Leave them.** Each season is corrected when the daily sweep (the job that re-reads seasons
  from The Blue Alliance) next republishes it, which happens only when The Blue Alliance
  changes something in that season.
- **Republish the eleven seasons, oldest first.** Eleven jobs; this round's finished jobs took
  151 to 579 s each, and while one runs the scheduled updates pause and the API answers slowly.
  A visitor sees EPA change by up to 0.10 at the end of each season, with the ranks and
  predictions that follow from it, and changed Records boards.

**Recommendation.** Leave them. The end-of-season change is within the 0.10 the owner accepted
when choosing the nine seasons.

**Not known.** How much these seasons' starting EPA differs from a republished value; 0.39
and 0.30 are not a bound on it.

### Sentry's filters for missing chunks and hydration errors

**What it is.** The pages project at Sentry has two of Sentry's own filters switched on:
`chunk-load-error` (a piece of the site's script that a page could not load) and
`react-hydration-errors` (the page drawn in the browser disagreeing with the page as built).
Sentry drops such reports before they become issues. They were on before this work, and the
project's setup script neither sets nor checks them, so nothing written down says they should
be on.

**What the live setup does.** Nothing in the mirror changes them; reports of these two kinds
are dropped. After every ship, each tab still open on the old build can meet a missing chunk.
The ship check loads 32 pages of each new build, so a page of the new build that cannot draw
fails the ship whatever the filters do.

**Options.**

- **Keep them on, and have the setup script set and check them**, with a line in the issue
  hygiene design saying why. Nothing changes for a visitor or in mail. A chunk fault that the
  ship check's pages do not meet stays invisible in Sentry.
- **Switch them off.** Such errors become issues and mail, probably after every ship from
  old tabs, and use part of the 5,000 errors a month. A real fault becomes visible, among the
  expected ones.

**Recommendation.** Keep them on and write them into the setup script and the design. The
expected reports from old tabs after each ship would make the issue list noisy again, which
is what this round removed.

**Not known.** How many such reports the filters drop, and whether any of them came from a
real fault rather than an old tab.

## Known and not fixed

The open-items page owns the list,
[Faults found that are not fixed](open-items-for-the-owner.md#faults-found-that-are-not-fixed).
From round 3 it holds: each new server instance still stalls on its first requests after a
deploy (17 to 18 s after this release, clients waiting up to 28 s), removed only by a server
change the owner deferred; why R2 refused a lone write is unknown, though the write is now
retried and traceable; the pipeline's other R2 writes (the live copies and deletions) do not
retry such a refusal; two API answers are left as they are (a plural query for 2021 answers
200 with an empty list, and the Upcoming route's default order sorts nothing); the path from a real server error to Sentry is shown by tests only; the
idle-instance handling is unproven; the ship check takes about 134 s; and five untracked files
that this work did not create sit in the deploy checkout.

## Slips

- An agent changed a test file with `sed -i`, against the shell rules; the test run checked
  the result. Another agent did the same to its own scratch script.
- The 2007 republish job was launched at Tue 12-15 23:56 PT while the update of Tue 12-15
  23:55 PT was still open. Its run began only after that update finished, and from 2008 on
  the script waited for open runs.
- The Sentry review archived SERVER-3 for good, which would have hidden a real failure of the
  weekly location workflow; the code review caught it and it was resolved.
- An agent explained R2's refusal as the client's own retry of a slow first write. A later
  agent showed that the client made one attempt only, so the explanation was wrong.
