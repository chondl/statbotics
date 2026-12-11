# D2: revision log after the owner's decisions

Revised [page-load-performance.md](../../page-load-performance.md) (661 to 600 lines) and
[page-load-performance-details.md](../../page-load-performance-details.md) (278 to 493
lines), from the ledger entries of Fri 12-11 10:55 PT to the end, strand H's result and the
coordinator's message with the dashboard facts (Fri 12-11 about 14:55 to 15:00 PT). The
earlier versions are kept in the scratch folder only. One new read-only script:
[harness/d2-edge-waits.js](../../harness/d2-edge-waits.js), output
[harness/d2-edge-waits.txt](../../harness/d2-edge-waits.txt). No browser, no request to
the live site.

| # | item | done |
|---|---|---|
| 1 | Vantage point | Terms define it (a Docker container inside a Linux virtual machine on a laptop, on Wi-Fi to a home cable connection in the San Francisco Bay Area); `direct` is a real home connection; the slow phone is four times slower than this laptop; San Jose named as nearest. 6.11 rewritten: no `direct` run touched San Jose in the morning; H's afternoon runs did, about half. New figure from `d2-edge-waits`: on an open connection a data request waited 53 to 54 ms from SJC against 77 to 81 ms from LAX (site 72 against 85), same runs. Spread from Wi-Fi and a shared CPU (section 4), software painting (section 4 and 8), the VM's network translation (6.4, 8), no Chrome cross-check (3.2, 8). Details section 8 holds the setup. |
| 2 | Visit pattern | Opens the verdict as the owner's statement, traffic not examined; "reload" defined in Terms as the `repeat` case that should cost little when nothing changed; load times table has semi-warm, reload and in-site columns. |
| 3 | Section 2 as the decided design | Rewritten as 2.1 "What is decided", eight numbered changes stating the design; no option lists, no rejected options beyond the one-sentence reason for not one file per team. Change 3 explained in plain steps with the 2027 consequence for 2026 event and match pages. Change 4 with today's cut and "per thousand team numbers". Change 5 with 48 h, season-wide and current-season team pages fresh while any event is on, the no-redraw default. Changes 6 to 8 as decided. Zone settings in 2.3 from the coordinator's later message (which overrides the brief: Smart Tiered Cache OFF during all measurements, turned on about 14:55 PT; Browser Cache TTL 4 h with its consequence stated as a fact, the choice left open in 3.2; Early Hints and the others off; HTTP/3 not at the data address; beacon kept with what it can and cannot show). "Not done": the first view in the HTML, one line with its reason. |
| 4 | Open for the owner | 3.1 is the one choice: past-season Teams, (a) change 1 alone against (b) a top-100 file, with what, today's figures, both options' load times from H, cost, what a visitor sees, recommendation (b), not known. 3.2 lists plainly: how fixed-address files are read under the 4 h TTL, the http-not-redirected observation (coordinator's item g), committing the raw records, the Chrome cross-check. |
| 5 | Load times under the decided design | 2.2 table recomputed per focus page kind, fresh and settled, for semi-warm open / new, reload, in-site, cold; every sum shown in details 2.2 with its inputs. Event to match 69 ms explained. Which cases reach 250 ms stated in three lists. Past-season rows from H, adjusted for the kept HTML (H's semi-warm figures less the document's 72 ms). Differences from the coordinator's figures: below. |
| 6 | Lifetimes as they stack | Stated in 2.1 as a fact (store 60 s on the edge's 60 s, up to about two minutes, derived), that shortening makes an unneeded reload slower and raises bucket reads; nothing recommended; "may change" under section 8. |
| 7 | Usage clustered by edge location | 2.4, as the owner's assumption with its consequences and the venue phones. |
| 8 | Icons, the facts | In change 4: after content drawn, `max-age=86400` with ETag and Last-Modified, memory for the visit, 1.7 MB for ten rows, 4.3 MB via the hidden chart (removed by change 1), decompressed in script, the "not modified" answer read from headers and code, not exercised. |
| 9 | Live build changed | Section 4 paragraph and details "The afternoon build": A's 1,264 / 535 / 550 (morning build, 08:19 to 09:55 PT) against H's 1,350 / 698 / 607 (build of about 12:06 PT, 13:58 to 14:45 PT); tables are the morning's build. 3.1 gives both, labelled. |
| 10 | Team files | The "only teams whose season changed are written" statement removed with old 2.4.2; change 8 gives the reason (ranks in every team's record). |
| 11 | Length and shape | Main report 600 lines. Moved to details: the main-thread table, the other page kinds table, the real round-trip table and limits, 8 of 14 phase-table rows, the home and match diagrams, the rebuild section's sources. Terms added: fresh page, settled page, reload, fixed address. Option numbers (2.4.x) gone; decided items are "change N" everywhere. No time estimates, priorities, plan or code. |
| 12 | Diagrams | No diagram's text changed. Three stay in the main report (teams, team, event); home and match moved unchanged to details section 5. Not re-rendered here (no browser in the budget): the coordinator should re-render both files. |

## Recomputed figures against those the coordinator gave the owner

- Fresh page, semi-warm load, fixed address, open connection: **120 to 190 ms**
  (home 120 to 145, event and match 130 to 170, current-season teams 160 to 190) against
  "about 145 to 185". The low end is lower because the kept HTML lets the head script ask
  at once, while the page's code needs about 70 to 110 ms.
- Index then data, open connection: 187 to 250 ms against "about 210 to 250"; no longer the
  decided path for fresh first views, so not in the table.
- New data connection: adds 110 to 120 ms, as given (fresh pages 230 to 310 ms).
- Settled page before the HTML was kept: 160 to 200 ms for the team page as given; 170 to
  220 ms for event and match once their render is counted. With the HTML kept: 90 to
  150 ms.
- In-site to a live page: **155 to 220 ms** with one conditional request, against "about
  70 to 160": the given range left out the route change (35 to 40 ms) and the render;
  about 70 ms holds only when the data is already in memory (event to match).
- The ledger's 14:50 figures for a fresh page waiting (320 to 380 open, 490 to 550 new)
  are superseded by changes 2, 6 and 7.
- Not in the coordinator's figures: the current-season team page stays slow under the
  decided design (200 to 430 ms semi-warm open, 900 to 1,000 cold), since change 8 removes
  a download, not a stage.

## Concerns

- The diagrams were not re-rendered and the documents not reviewed by a fresh reader.
- Several design figures rest on assumptions labelled in the text: the event page's
  visible tab renders like the match page; a reload revalidates the document (browser
  behaviour, believed); the store read on an in-site move to a settled page is not
  measured; the transfer range of 10 to 30 ms is carried from the first derivation.
- H's San Jose waits include CPU-slowed runs, which may inflate them slightly.

## Fix pass after the claims check (F, "Check of the revision")

Main report 600 lines, details 577 lines after this pass. No diagram changed.

| # | defect | done |
|---|---|---|
| R1 | semi-warm figures hold only within 4 h | 2.2 table has a column "semi-warm, after 4 h" (settled 290 to 345, fresh 430 to 500, fresh team 510 to 570, past-season Teams 355 to 405 / 290 to 335); verdict states both; "Which cases" no longer says every settled semi-warm load reaches 250 ms, and lists the after-4-h loads and settled reloads on a closed connection (290 to 350) under "do not". Sums in details 2.2 "After 4 hours" and "Reload on a closed connection". |
| R2 | edge re-check left out of fresh sums | Paragraph under the 2.2 table: fresh rows assume a current edge copy; the first reader after expiry waits about 90 ms more (151 against 62 ms), with each case's figure; under the owner's clustered-usage assumption the current copy is usual during an event. Verdict and "Which cases" carry it. Sums in details 2.2 "R". |
| R3 | builds | Intro and section 4 "Three builds": the main campaign's (08:19 to 09:55 PT; the observed tables, sections 5 and 6), the real-latency runs' (09:59 to 10:15 PT; comparisons within that build), strand H's (13:58 to 14:27 PT). The attribution to the build is withdrawn: render phase barely moved (498, 390, 432 against 451, 362, 377 ms); cause not known. Details "Three builds" with the build names, counted by F. 3.1 no longer says "build". |
| R4 | past-season file rewrites each season | Verified in `backend/CLAUDE.md` ("Past-year pages", outcome `advanced`: a missing page writes all pages under `e + 1`). 3.1 "What it costs" and the recommendation state it with the link; details section 3 quotes the rule; the number of files per season is not counted. |
| R5 | index then data | Details: 70..110 + 93..113 + 28..69 = about 190 to 290 (not 187 to 250); the log's line above is superseded. |
| R6 | setup double-counted TLS | `harness/d2-edge-waits.js` now takes `connect` alone (it contains TLS); output re-run; details give LAX 99 (A), 101 to 105 (H), SJC 64 (H), noting the report's C (110 to 120) is a different measure, not reconciled. Waits unchanged. |
| R7 | verdict in-site range | The verdict's exception names the team page in-site figure. |
| R8 | team high end | Superseded by change 9's recomputation; the details state the left-out main-thread work and store writes between stages (a few tens of ms) and the per-stage edge re-check. |
| R9 | failed validation gate | One sentence back in the main report's "Real added round trips". |
| `broadband` defined only in details | One clause in Terms. |
| HTTPS | Always Use HTTPS on at about 15:02 PT, http now 301 to https: a line under 2.3, removed from 3.2; details 2.3 records both checks. "Not known": the effect of 0-RTT, Smart Tiered Cache and the https redirect. |

### The owner's decisions of about 15:15 PT

- Complexity accepted: one clause in the introduction of section 2.
- Change 9 added to 2.1 (part read directly with `team/{n}` alongside; a missing row is
  the "no entry" answer; event keys in each row, so `team_to_events` is not read; two data
  request stages; bucket reads and writes unchanged). Change 8's "removes no request stage"
  sentence removed; cause 6.2 kept as observed, with "Changes 8 and 9 shorten it to two
  data request stages".
- Recomputed team rows (details 2.2): fresh semi-warm within 4 h 200 to 250 open, 310 to
  370 new; after 4 h 510 to 570; reload 275 to 320; in-site 235 to 290; cold 510 to 570.
  Settled: cold 600 to 680, in-site 235 to 290 on a first visit; the rest unchanged. A team
  with no event entered: first stage only, about 110 to 135.
- Against the coordinator's arithmetic: "roughly 200 to 250 ms returning, connection
  open" agrees (202 to 248). "About 200 to 250 ms less on a cold load" does not: 510 to
  570 is about 390 to 430 ms below the 900 to 1,000 without change 9 (about 600 below
  today's measured 1,160 to 1,185).
- Assumption stated: `team/{n}` is requested in the first stage, as change 9 says. If it
  still needed the index and the team part file, the semi-warm figures do not change (the
  part file is in the HTTP cache) and cold becomes about 600 to 650 (details).
- "Not known": why 2027 has no per-team season file when 2026 has one.

## Last pass: review 3 and the owner's additions

Main report 600 lines, details 653. The event diagram moved unchanged to details section 5
to make room (its text is not changed); teams and team stay in the main report.

| finding | done |
|---|---|
| B1 store lifetime | Change 5 says it once: a copy inside its lifetime (60 s for fresh data) is current and used with no request; after it, a fresh page waits. The 2.2 table's reload and in-site columns give "expired / inside the minute" for every fresh row; the lifetimes paragraph now speaks of change 5's 60 s. Sums in details 2.2 "Fresh page inside its data's minute". |
| B2 48 hours | Terms define **unsettled event** (start to 48 h after it concludes, default the owner may change) and fresh page from it; change 5 refers to Terms. 3.2 puts the season-wide-views reading to the owner with load times and late corrections under both readings, undecided. |
| B3 fixed-address reads | In change 7 with its reason (always conditional, `cache: "no-cache"`, so the 4-hour TTL never applies); removed from the open list; 2.3's bullet says so; one line in 3.2 that the zone TTL stays at 4 hours. The verdict points to 3.1 as the choice. |
| round-trip wording | "a 100 ms round trip (68 ms added)", "a 50 ms round trip (18 ms added)". |
| "part" for two things | Change 8's files are **season parts** (Terms); "team part file" in full in 6.2. |
| render naming | "main-thread time after the data" defined in the verdict, used in 3.1, section 4, 6.3. |
| browser's 15 ms | Marked believed: queuing behind other requests (6.4). |
| 85 ms | Change 1: the code fetch only, render on opening not known; derivation in details "Other derivations". |
| "a few do at the median" | "most do at the median, almost none in every run". |
| HTML header | Change 6: today `max-age=0, must-revalidate`; change 6 gives the HTML its own 4 h; the zone TTL is separate. |
| strand H | Defined in Terms. |
| epoch | Defined in 3.1 in one clause; "data file" used. |
| "(403)" | "could not be read: the token was refused". |
| `team/{n}` condition | Change 9: at an address the page can build itself, otherwise cold about 600 to 650. |
| rewrite size | 3.1 "Not known" lists files and seasons not counted; (b) as costed keeps the rule, changing it not weighed. |
| in-site moves mostly Dallas | Said beside the figures in section 4 and in the verdict. |
| home in season | Section 8 names `/cdn-cgi/trace` and `colos.json`; their order in season not examined. |
| team page and the re-check | Up to about 180 ms more for the two-stage team page. |
| verdict exception, 240 to 290 | Team page's reload added to the verdict; "Which cases" moves event and match on a new connection to "at the edge" and keeps teams and team under "do not". |
| 220 ms wording | "would bring a cold load to about 220 ms". |
| unsourced figures | 30 to 75 s (rebuild design line 89, R brief), few hundred bytes (believed, details), about 270 icons (owner, ledger 14:40) in details. |

Owner's additions:

- Common paths table in 2.2 with sums in details: event → its team 145 to 175; back to the
  event 65 to 75; back to the team inside the minute 50 to 65; event → a different team
  145 to 175; after the minute 145 to 200 (team page 235 to 290 if it waits for its season
  part before re-checking). The general team in-site figure is stated as a first visit.
  Against the coordinator's estimates: one round 145 to 200 (given 150 to 210); none 50 to
  75 (given 70 to 150; the store read where needed not measured). The coordinator's "none"
  for a different team with its season part in memory does not hold under change 9 as
  stated: `team/{n}` is that team's own file and still one request.
- The two team-page in-site options listed under 3.2, no recommendation.
- Render out of scope (15:50 PT): two lines in section 8 (drawing time not examined by
  component, software painting, the owner's later recording in Chrome) and the owner's
  view on React, not assessed; the suspects in details section 8 as observations.
- Removed to fit: the long-task term (6.12 says "tasks of 50 ms or more"), some wording in
  2.3, 2.4, 6.x, 7, 8 and 9; no figure dropped except the visible-tab share on event pages
  under "not known", now covered by the render line.

## The owner's decisions of about 16:10 PT

Main report 560 lines, details 659.

- **Change 10 decided** (a top-100 first file for each past season): written as change 10
  in 2.1 with its reason and cost (about 18 KB for 2026, one more request cold, a one-time
  rewrite of each past season under a new epoch by the publishing rule, size not counted).
  The load-time table keeps one past-season row (with change 10); the figures without it
  moved to the details table, relabelled "without change 10 (change 1 alone)". Section
  3.1 removed; section 3 is now "Not decided" (the two team in-site options, the zone TTL
  line, committing the raw records, the optional cross-check). Verdict, "which cases",
  the slow-phone paragraph, 6.9 and the count ("ten") updated; what stays unknown about
  change 10 is under section 8.
- **48 hours decided:** the Terms wording reads correctly; the decided season-wide
  bullet left section 3 and became one sentence in change 5; no "default" or open point
  remains for it in either file (the remaining "default the owner accepted" in change 5 is
  the no-redraw detail). The details' sources line now says decided.
- **Neutral vantage point:** both files now say a Docker container inside a Linux virtual
  machine on a laptop, on Wi-Fi to a home cable connection in the San Francisco Bay Area,
  nearest Cloudflare location San Jose. The town, the provider, the virtual machine's
  product name and the laptop's make are gone; the make became "the laptop". A search of
  both files for names, addresses, providers, machine and account names, and IP addresses
  found nothing else. The same neutral wording replaced the vantage line in this log's
  first table.
