# Ledger: page load performance assessment

Started Fri 2026-12-11 07:56 PT. Owner's request: assess page load performance of the live
static site (home, teams, team, event, match in depth; every other page too), observed
figures per page and scenario, network and script and rendering both counted, causes of
missing the target of 250 ms from navigation to content drawn. No fixes. Use sub-agents
and other models as appropriate.

Terms and standing rules: [briefs/common.md](briefs/common.md).

## Plan

| Strand | Delivers | Model | Depends on |
|---|---|---|---|
| A, browser measurements | [results/A-measurements.md](results/A-measurements.md), `harness/` | Opus | none |
| B, code paths | [results/B-code-paths.md](results/B-code-paths.md) | Opus | none |
| C, delivery | [results/C-delivery.md](results/C-delivery.md) | Opus | none |
| D, the report | `../page-load-performance.md` | Opus | A, B, C |
| E, figures check | figures in the report against harness output | Sonnet | D |
| F, claims review | defects in the report's claims and reasoning | Fable | D |

A, B and C run at the same time. Only A drives a browser, so its timings are not
disturbed by another browser; B and C are light on CPU.

## Set outline

One document: `../page-load-performance.md`. It owns the verdict, the observed figures per
scenario, the causes with their evidence, and the list of what is not known. The strand
results stay as working files it links to for detail.

## Rulings

- Ruling: network profiles fixed as `direct`, `broadband` (40 ms, 50 Mbit/s) and `phone`
  (150 ms, 9 Mbit/s, CPU 4x), since the container's own connection is datacenter-grade.
- Ruling: project files live in the statbotics repository (its notes are in-tree).

## Log

- Fri 12-11 08:05 PT: A, B, C dispatched.
- Fri 12-11 08:15 PT: owner asked that the report take its context from the design and
  build documents of the last days (community round 1, item 16). Reader R dispatched
  (Sonnet): [results/R-design-decisions-brief.md](results/R-design-decisions-brief.md).
  D must read it; forward to A, B or C anything in it that changes what they check.
- Fri 12-11 08:18 PT: B returned DONE_WITH_CONCERNS (its 8 Mermaid diagrams not
  rendered; D or the final check renders them). Headlines: reads start only after all
  scripts run; every read waits on the always-revalidated index; team page has 7 request
  stages; chart code is about half of the script bytes on teams and event; header reads
  `teams/all` and `events/all` on every page; "not found" timer at 1.5 s.
- Fri 12-11 08:22 PT: R returned DONE_WITH_CONCERNS (some design items and reviews not
  read in full, listed in its brief). Headlines: no document states a load-time target or
  a load time of the new site; a pre-rebuild baseline exists (Thu 12-10 about 22:46 PT:
  ttfb 92 to 142 ms, load 121 to 394 ms, 20 pages); documents conflict on whether the
  site's address is a custom domain or a Worker route. Forwarded the conflict to C.
- Fri 12-11 08:30 PT: owner's framing for the report: the architecture should support
  fast responses at minimal cost to serve; the report must separate what the
  architecture bounds from gaps and omissions in how it was built, and say for each
  cause which of the two it is.
- Fri 12-11 08:27 PT: C returned DONE_WITH_CONCERNS (about 850 requests, more than
  briefed; cache rules unreadable, token 403; no HTTP/3 in curl). Headlines: delivery
  alone, cold, 425 ms (home) to 575 ms (team) at the median before any script runs; warm
  cache HIT waits 68 ms median against a 32 ms round trip, same for site files and R2
  files (so Workers static assets adds nothing over R2 plus cache); MISS 243 ms; index
  REVALIDATED in 17 of 24 requests spaced 70 s, 151 ms; site address is a Worker route,
  no invocation logged; everything a page requests is served by Cloudflare.
- Fri 12-11 08:29 PT, coordinator's own check (curl, one warm HTTP/2 connection, 5 to 6
  requests each, no proxy in the environment): a busy Cloudflare-hosted file
  (cdnjs jquery) 34 to 44 ms; this site's `/teams` 59 to 66 ms (one at 106 ms);
  google.com/generate_204 17 to 19 ms. So about 20 to 25 ms per request is specific to
  this zone's files over a hot file on the same CDN from the same place. D to state it
  with this small sample count; cause not established.
- Owner noted (08:29 PT): cloudflare-calibration.md and build-report.md say everything
  is served exclusively from Cloudflare. C's measurements agree.
- Fri 12-11 08:48 PT: A reports 742 of about 1,640 records, focus scenarios done on
  `direct` and `broadband`; expects the campaign to end about 09:45 PT and its result
  about 10:15 PT.
- Fri 12-11 08:52 PT: owner said to start the report with what exists and fold the rest
  in. D dispatched (Opus), brief [briefs/D-report.md](briefs/D-report.md); it lists what
  awaits A in [results/D-to-fold-in.md](results/D-to-fold-in.md). When A returns: resume
  D with A's final result to fold in, then E (figures, Sonnet) and F (claims, Fable),
  render the diagrams, reviewing-a-document, branch and pull request.
- Fri 12-11 09:04 PT: D returned DONE_WITH_CONCERNS: report drafted from 786 records
  (snapshot in results/D-snapshot-of-A-figures.md), pending cells in D-to-fold-in.md,
  diagrams not rendered. New from D: 86 of 252 runs per load mode partly answered from
  Boston or Portland edges (08:31 to 08:43 PT), 1.27 times the median on cold; the Web
  Analytics beacon is in the HTML the browser gets but not in curl's (conflict stated);
  latency emulation believed to be a per-request minimum, so `broadband` adds little.
  For F to test hard: the emulation caveat (it weakens every `broadband` and `phone`
  figure) and the cause ordering.
- Fri 12-11 09:20 PT: owner does not want to rely on latency emulation that is not
  understood. Ruling: A's campaign runs to its end (phone done, the rest is mostly
  `direct` and traces); no further emulated-latency runs after it. G dispatched (Opus),
  brief [briefs/G-latency.md](briefs/G-latency.md): part 1 what the emulation did, from
  existing records; part 2 a real-latency method, prepared not run. After A ends:
  dispatch G part 3 (short real-latency runs of the focus scenarios), then D folds in A
  and G, relabelling or replacing the emulated figures.
- Fri 12-11 09:31 PT: G returned DONE (parts 1 and 2). Emulated latency is a floor on
  each request's first byte (`send_end + latency`), never applied to DNS, TCP or TLS;
  throughput limit did apply. Derived: a real 150 ms link adds about 680 to 840 ms cold
  beyond the `phone` figure; a real 40 ms link 60 to 90 ms beyond `broadband`. `tc`
  unavailable; a byte-delaying SOCKS5 proxy is written (`harness/latency/`), loopback
  self-test only. Part 3 ready in `harness/latency/part3.sh` (control, real-50,
  real-100; 5 scenarios, cold and repeat, 7 runs), refuses to start while `run.js` runs.
  Next: when A ends, dispatch part 3.
- Fri 12-11 09:42 PT: owner skimmed the draft. Direction: enough content, do not grow
  it; add a recommendation for the best reachable performance, cold and warm; the usual
  visitor is "semi-warm" (has visited before, reads data refreshed during events). D
  resumed with this: new term **semi-warm load**, a Recommendation section after the
  verdict (floors per load mode, changes with gain and risk, tenet check, owner's choices
  with backing, no estimates or priorities), G's findings folded in, length held.
  Ruling: the remaining fold-ins (A's last cells, G part 3) fill existing cells only.
- Fri 12-11 09:45 PT: owner's cost requirement: no per-request spend at Cloudflare; cost
  to serve a request is, to a first approximation, bandwidth only (static file serving
  cost is acceptable). Sent to D: state today's per-request costs (edge hit against a
  read that reaches R2), each change's effect on cost, nothing recommended that adds a
  per-request metered cost. F must check this requirement too.
- Fri 12-11 09:50 PT: owner's third requirement: a phone's CPU is limited; no change
  trades network time for more main-thread work; prefer less script and style. Sent to D
  (main-thread component in every floor for desktop and slow phone, each change's effect
  on it, prefer less shipped and run). F checks it. The three requirements every
  recommendation is checked against: the static-files tenet, bandwidth-only cost per
  request, small main-thread work on a slow phone.
- Fri 12-11 09:42 PT (clock read): D returned DONE_WITH_CONCERNS: report revised, 730
  lines (unchanged), Recommendation section in, 1,454 records folded, G's findings in.
  Pending in D-to-fold-in.md: compare action, traces (main-thread split), real-latency
  runs, edge-location and protocol counts to re-run. A's campaign is on its last phase
  (phone traces). Next: A's final result; G part 3; D's last fold-in (cells only); E, F,
  diagram render, reviewing-a-document. Entries above marked 09:42 to 09:50 were written
  between 09:30 and 09:40 by the clock.
- Fri 12-11 09:58 PT: A returned DONE: 1,628 records, 08:19 to 09:55 PT, every cell
  filled, [results/A-measurements.md](results/A-measurements.md) final. G resumed for
  part 3 (real-latency runs, sole browser). After G: D's last fold-in (A's final result,
  traces, compare, G part 3; cells only), then E and F together, diagram render,
  reviewing-a-document, branch and pull request.
- Fri 12-11 10:18 PT: G part 3 returned DONE_WITH_CONCERNS: 09:59 to 10:15 PT, 70
  records each for proxy-0, real-50, real-100 and a direct-now control. First validation
  gate failed and was redesigned before figures were kept (F to scrutinise). At a real
  100 ms added: cold 1,236 to 2,149 ms, repeat 297 to 513 ms; derivation confirmed at
  100 ms (99%), within spread at 50 ms. Proxy costs 0 to 300 ms on cold (HTTP/3 off,
  believed). Two other browsers were open on the machine. D resumed for
  the final fold-in.
- Fri 12-11 10:24 PT: D's final fold-in returned DONE_WITH_CONCERNS: 730 lines, nothing
  pending. Dispatched together: E (figures, Sonnet, results/E-figures-check.md), F
  (claims, Fable, results/F-claims-review.md), document review by lenses (Fable,
  ../page-load-performance-review.md). Diagram render check by the coordinator: 5 of 5
  Mermaid blocks drew an svg, no syntax error, scrollWidth equals clientWidth (1280).
  Next: one fix pass by D from the three reviews, one re-check, then open for the owner,
  branch and pull request.
- Fri 12-11 10:36 PT: all three reviews in. Lens review: 33 findings. E: 13 figure
  items, tables all match. F: 13 defects, five serious: edge locations misstated (823 of
  1,628 records off Los Angeles, mostly Dallas); semi-warm floor assumes a reused
  connection; "cold cannot reach 250 ms with any design" not shown; changes 1 and 2
  claimed within all three requirements though one raises bucket reads and one adds
  render on `phone`. F found sound: code claims, content-drawn timing, emulation as a
  floor, the redesigned validation gate, cost statements, section 6.
- Rulings for the fix pass (sent to D): state edge location per table with Los
  Angeles-only medians where 5 or more runs; floors given with an open and with a new
  connection; the cold claim withdrawn and replaced by what is shown; trade-offs in
  changes 1 and 2 moved to the owner's choices, undecided; a details file takes the
  supporting detail and the main report ends shorter than 730 lines. Then one re-check
  round (lenses, fresh Fable; claims, F resumed). Round 1 of at most 2.
- Fri 12-11 10:50 PT: D's fix pass returned: main 661 lines, details file 232 lines,
  fix log written, no finding rejected. Coordinator rendered both: 5 diagrams, no
  sideways scroll, relative links resolve. Re-check round (round 2 of 2): F says sound
  to hand over, 13 of 13 fixed, N1 to N3 small figures remain. Second lens review
  ([../page-load-performance-review-2.md](../page-load-performance-review-2.md)): not
  ready, five blocking: busy time larger than the load in the main-thread table; savings
  written as load times in 2.4.2; "only way the typical visitor reaches 250 ms"
  contradicts the new-connection figure; changes numbered 3 to 5; "typical" has no
  evidence. Ruling: "typical visitor is semi-warm" is the owner's stated direction, to be
  labelled so. D resumed for the last fixes; no third review; the coordinator spot-checks
  the five and anything unfixed goes to the owner as open.
- Fri 12-11 11:00 PT: D's last fixes returned DONE: main 661 lines, details 278; every
  finding of round 2 fixed (fix log). Coordinator read the verdict and recommendation,
  confirmed the five blocking findings fixed, re-rendered both files (5 diagrams, no
  sideways scroll, links resolve) and opened the report for the owner. Status schedule
  cancelled. Review rounds: 2 of 2 used; no third.
- Open for the owner: the seven choices in section 2.4; the event page's design figures
  rest on an unmeasured assumption; past-season Teams not derived without 2.4.7 (b);
  whether most visits are semi-warm and whether a returning visitor's connection is
  still open are not known.
- Not committed: the project folder is untracked in the primary checkout (153 MB, of
  which 128 MB raw records in harness/data and 25 MB in harness/latency). The repository
  is public and the records were not checked for the machine's network address. Owner to
  say whether to commit documents and scripts only, or the records too.
- Fri 12-11 10:55 PT: owner read the report. (1) States the visit pattern: a semi-warm
  arrival, then many in-site navigations and user-triggered reloads to see new data.
  (2) Objects to "not derived" on the past-season Teams row. Ruling: close the gap by
  measurement. H dispatched (Opus): throwaway scratch builds of the frontend (control,
  visible tab only, table over its visible page, small first file), served locally
  against the live data, timed with A's method on `direct` and CPU 4x; result
  [results/H-teams-past-season.md](results/H-teams-past-season.md). After H: D fills
  the row and restates the report around the owner's visit pattern (semi-warm arrival,
  in-site, reload), and states in 2.4.1 that a reload within the store's 60 s lifetime
  shows the stored copy (from B, code only). Then a claims check of the new figures.
- Fri 12-11 11:00 PT: owner: visitors reload even when there is nothing new to show, so
  a reload is a load-speed case first (it should cost little when nothing changed), not
  a freshness defect. The stacking of lifetimes (the store's 60 s on top of the index's
  60 s at the edge) may be adjusted later: D states the stacking as a fact with its
  figures in 2.4.1 and under "not known" that the owner may change it, and recommends
  nothing about it.
- Fri 12-11 11:05 PT: owner corrects the vantage point: the container runs on a laptop
  on Wi-Fi to a home cable connection in the San Francisco Bay Area. It is not a datacenter. Every
  document says "a machine in a datacenter": wrong, an assumption of the coordinator's
  written into common.md. D must correct it everywhere (report, details) and re-examine
  what rested on it: `direct` IS a home broadband connection (so no "within the usual
  range of a home connection" inference is needed); the nearest Cloudflare location to
  the machine is San Jose, so even Los Angeles is not the nearest edge location and cause
  5.11 changes; Wi-Fi and a laptop's CPU (shared with other work, possibly throttled)
  are sources of spread in both network and main-thread figures; the "CPU 4x" slow
  phone is four times slower than a laptop, not than a server.
- Fri 12-11 11:08 PT: owner: the exact setup is a Docker container inside a Linux
  virtual machine on the laptop above. For D's "vantage point" and "not known":
  the browser is headless Chromium on Linux in a VM, so (a) requests pass through the
  VM's network translation on the way to Wi-Fi, whose added delay per request was not
  measured (the coordinator's warm-connection check gave 17 to 19 ms to google.com and
  34 to 44 ms to a busy Cloudflare file, so it is small); (b) painting is believed
  software-rendered with no GPU, so paint and raster time may be longer than in Chrome
  on the laptop itself, script time about native; (c) the VM shares the laptop's CPU with
  the laptop's other work. A cross-check from Chrome running directly on the laptop was not done.
- Fri 12-11 11:20 PT: owner on the recommended changes. ACCEPTED: change 1 (render and
  load only the first view) and change 2 (start the data reads from the HTML); D marks
  both "accepted by the owner, Fri 12-11". Change 3 (store before index): owner asked
  for context; D rewrites its explanation in plain steps (what the store is, the order
  today in `storage.tsx` `ttlForYear` → `isLiveYear` → index, the order proposed, that
  with CURR_YEAR 2027 every 2026 event and match page takes the slow order today, that
  it serves reloads). Icons: owner wants them off the load path, kept about a day
  locally, ETag after. Facts (B, C): already after content drawn, `max-age=86400`,
  ETag and Last-Modified, memory for the visit; open: file size and cut (5 files, 1.7
  MB, for ten rows; 11 files, 4.3 MB, via the hidden chart), inflate and parse on each
  visit on `phone` (not measured), the after-a-day 304 not exercised in a browser. D
  states this as its own short item; a check of the 304 to be made.
- Fri 12-11 11:30 PT: owner ACCEPTED change 3 (look in the store before asking the
  index). All three recommended changes are now accepted. Owner's further direction: the
  store's lifetime should follow how settled the data is, not the season: this weekend's
  events change fast, an event a couple of days or a week past does not change, so its
  stored copy can be used much longer, in season too. D adds this to choice 2.4.1 (or
  beside it) as the owner's direction, with: today's rule (60 s for a live season, 1 h
  otherwise, by season, `storage.tsx` `ttlForYear`); what decides "settled" (the
  event's dates, known from the events list); what can still change a settled event's
  files (a reprocess, a late correction upstream) and what a visitor with a long-lived
  copy then sees; that a check of the file's version against the index after drawing
  (2.4.1 (b)) bounds that staleness at the cost of one index request; effect on bucket
  reads (fewer) and on `phone` work (less). Lifetimes are the owner's to set: give the
  options and what each shows a visitor, pick no value.
- Fri 12-11 14:06 PT: icons. Owner is inclined to remove them unless materially faster;
  concerned that one image per team drives up request count and header overhead, and
  that a season-wide sprite sheet costs a phone. Owner's ruling: do NOT spend runs on an
  icon measurement. D adds icons as an owner's choice from what is already known, every
  unmeasured figure labelled so: remove; keep with change 1 (hidden chart no longer
  pulls 11 files); per-view icon file; per-view sprite image (one request, no script,
  small decode: the coordinator's suggested option, believed); season sprite sheet
  (about 24 MB decoded, derived, all-or-nothing); one image per team (many requests).
  Facts: after content drawn today; `max-age=86400`, ETag; 270 to 413 KiB per
  thousand-team range; 1.7 MB for ten rows; inflate and parse in script each visit.
  H is alive and mid-campaign (129 records at 14:05 PT; started its runs about 13:50).
- Fri 12-11 14:40 PT: icons DECIDED by the owner, replacing the 14:06 entry's list of
  options: the season's icon files keep today's cut (one file per thousand team
  NUMBERS, 11 per season, about 270 icons each on average: not "a thousand teams") and
  become images that the browser decodes; never decompressed in script. No per-view
  sheets, no finer slicing now: the cut is looked at again once real image sizes exist.
  Removal stays the fallback. D writes this as accepted change 4, not as a choice, with
  sizes and phone behaviour marked not measured. Owner's four accepted changes: first
  view only; data reads from the HTML; store before index; icons as images. No code is
  changed in this project; the changes start as their own feature.
- Fri 12-11 14:50 PT: choice 2.4.1 DECIDED by the owner, by whether the page holds fresh
  data, not by the copy's age: a page with data of an ongoing event (the event, its
  matches, a team competing there, and the season-wide and home views while events are
  on) waits for fresh data and never draws a stored copy and then redraws; a page with
  only settled data (an event weeks past, a team not competing this weekend) draws from
  the stored copy. No numbers change after a page appears. D rewrites 2.4.1 as this
  decision, merged with "lifetimes by how settled the data is" (11:30 entry), stating:
  how a page tells which it is before any request (event dates, the team's event list
  in its stored copy); the resulting load times per case from 2.2 (settled: the
  draw-from-store figures; fresh: the wait figures, about 320 to 380 ms with an open
  connection and 490 to 550 ms new, derived; a reload inside the store's 60 s is from
  the store); that fresh pages therefore do not reach 250 ms on a semi-warm load unless
  inside that lifetime; open point put to the owner: on a settled page, whether a
  changed version found in the background updates the store silently for the next load
  (the coordinator's suggestion) or is not checked at all.
- Fri 12-11 15:00 PT: coordinator put three questions on the fresh-or-settled rule with a
  suggested answer to each; the owner replied that this is consistent with what was
  discussed before and gave no other values. Ruling: the three suggested answers go
  into the design as defaults, each marked "default, the owner may change it": (1) the
  season-wide views (Teams rankings, home) are fresh while any event is in progress and
  settled otherwise; (2) an event is settled two days after its last day (the owner
  said earlier that a couple of days past an event its numbers should not be changing);
  (3) a settled page draws from the store, then checks the file's version in the
  background and updates the store for the next load without redrawing.
- Fri 12-11 15:05 PT: owner CONFIRMED (1) Teams rankings and home are fresh while any
  event is in progress, and (2) an event is settled 48 hours after it concludes. These
  are decisions, not defaults. On (3) the owner's understanding is the mechanism already
  discussed: draw from the stored copy at once, check the file in the background. The
  one detail left as the coordinator's default: when that check finds a changed file on
  a settled page, the store is updated for the next load and the page on screen is not
  redrawn.
- Fri 12-11 14:29 PT (clock read; the entries above marked 14:40 to 15:05 were written
  between 14:10 and 14:25). Owner's decisions since:
  - 2.4.4 DECIDED: the browser keeps the HTML for 4 hours, and a deploy keeps the
    previous build's script files served. Facts given to the owner: the HTML changes
    only on a deploy (every build renames its script files; no `generateBuildId` in
    next.config.js); 15 merges to cph-staging in 90 days on 7 distinct days; whether a
    deploy today removes old files was not tested (believed yes).
  - 2.4.3 DECIDED: fixed addresses with a validator (one conditional request in place
    of index then data file) for the first-view file of pages that are fresh by the
    owner's rule (an event in progress, the current rankings, home, which has them
    already); settled data stays on versioned addresses behind the index. The owner
    accepts the R2 read cost (about one re-check a minute per live file per edge
    location while read; no price recorded in the project's documents).
  - Derived figures given: fresh page, returning visitor, HTML kept, data connection
    open: index then data about 210 to 250 ms; fixed address about 145 to 185 ms; a new
    data connection adds about 110 to 120 ms to either. D must recompute these from
    the report's inputs and show the sums; they are the coordinator's arithmetic.
  - Why in-site event to match is 69 ms (no document, no scripts, event file in memory)
    against a fresh page's arrival (document, scripts, index, data file, render): D
    carries this explanation in 2.2 in a few lines.
  Decided so far: changes 1 to 4; fresh-or-settled rule (48 h, season-wide views fresh
  while any event is on, settled pages draw from the store and check in the
  background without redrawing); HTML 4 h with old files kept; fixed addresses for
  fresh first views. Still the owner's: one file per team (2.4.2), zone settings
  (2.4.5), first view in the HTML (2.4.6), past-season Teams (2.4.7, awaiting H).
- Fri 12-11 14:45 PT: 2.4.2 DECIDED: not one file per team (a team's record holds its
  ranks, `backend/src/db/models/team_year.py:74-94,143-176`, so most of about 3,800
  files would change every refresh; the season list is already rewritten whole each
  refresh). Instead the current season's list is split into 11 parts by thousand team
  numbers, the cut the icon and team part files use: 11 writes a refresh for the same
  bytes, a team page reads about 36 KB (derived by even division) in place of about
  400 KB. Its time gain is not derived; it removes the large download, not a request
  stage. D recomputes the team page's figures without the old (b).
- Owner CORRECTS the fresh-or-settled rule for team pages: a current-season team page
  is not settled merely because the team is not competing, since its ranks move as
  other teams play. Rule now: current-season team pages, like the rankings and home,
  are fresh while any event is in progress, and settled otherwise; past-season team
  pages are settled. The coordinator had said the opposite at 14:40; D must not repeat
  it. Consequence to state: by the fixed-address decision, the 11 parts are first-view
  files of fresh pages while events are on (coordinator's reading, flagged to owner).
- Fri 12-11 14:36 PT (clock read; the entry above marked 14:45 was written at about
  14:33): owner CONFIRMED the 11 parts sit at fixed addresses as first-view files of
  fresh pages while events are on. H at 680 records, on its traced runs.
- Fri 12-11 14:40 PT: owner's assumption about usage: heavy use will be clustered by
  edge location, especially at ongoing events. D states it as the owner's assumption
  (traffic not examined) where bucket reads and edge cache hits are discussed: under
  it a live file is re-checked from few edge locations, most readers get cache hits,
  and bucket reads stay low; and the readers at a venue are mostly phones on a crowded
  network, the case the `phone` and real-latency figures describe.
- Fri 12-11 14:52 PT: owner decisions: 2.4.6 (first view in the HTML at publish time)
  NOT to be done. 2.4.7 waits for H. Zone settings, from the owner's screenshots: 0-RTT
  turned on by the owner today; Smart Tiered Cache shown ON (owner asked whether it was
  already on before today: not yet answered); Regional Tiered Cache, Cache Reserve,
  Argo off (paid, left off); Web Analytics beacon KEPT by the owner. Coordinator's
  check about 14:50 PT: site address offers `alt-svc: h3`, data address does not.
  Browser Cache TTL value asked of the owner, not yet given.
- Fri 12-11 14:55 PT: H returned DONE: 540 load runs and 300 traced, 13:58 to 14:45 PT.
  Hidden tabs are 67 to 70% of the render phase on `direct`; past-season Teams derived
  under (a) change 1 only: cold 710 to 740, semi-warm and repeat 230 to 275 open and
  360 to 400 new, in-site about 320 ms; under (b) small first file: 530 to 585, 160 to
  210, 290 to 335, 135 to 155 ms. Runs answered from LAX (246) and SJC (204). The live
  build changed since A's morning runs (Teams now about 1,350 / 700 / 610 ms). D2
  dispatched (fresh Opus writer, brief [briefs/D2-revision.md](briefs/D2-revision.md));
  then a claims check of the new figures (F resumed), a render check, and the owner.
- Fri 12-11 15:00 PT: from the owner's dashboard screenshots: Smart Tiered Cache was OFF
  until the owner turned it on about 14:55 PT; Browser Cache TTL 4 hours; HTTP/3 on for
  the zone; Early Hints, Rocket Loader, Speed Brain, Cloudflare Fonts off; Always Use
  HTTPS disabled. Coordinator's checks about 15:00 PT: index and `home/live` reach the
  browser as `max-age=14400`; plain http answers 200 over HTTP/1.1 without a redirect.
  Sent to D2. Put to the owner: Always Use HTTPS.
- Fri 12-11 15:05 PT: owner turned on Always Use HTTPS (plain http now answers 301 to
  https, checked). D2 returned DONE_WITH_CONCERNS: main 600 lines, details 493; section
  2 states eight decided changes; the one open choice is 3.1 (small first file for
  past-season Teams). D2's sums differ from the coordinator's figures given to the
  owner: fresh page semi-warm, open connection 120 to 190 ms; in-site to a fresh page
  with one request 155 to 220 ms (not 70 to 160); settled event or match 170 to 220 ms;
  current-season team page stays 200 to 430 ms semi-warm and 900 to 1,000 ms cold.
  Coordinator rendered both files: 3 and 2 diagrams, no errors, no sideways scroll,
  links resolve, no "datacenter" left in the main report. F resumed to check the
  revision's claims. No fresh lens review of the revision yet (rounds used: 2 of 2 on
  the earlier text; the revision is new text: one lens review to follow F).
- Fri 12-11 15:12 PT: F's check of the revision: decisions match the ledger, sums
  reproduce, but not sound yet: R1 semi-warm figures hold only within the HTML's 4
  hours (after it settled 290 to 345 ms, fresh 430 to 500 ms); R2 fresh-page sums omit
  the edge re-check after 60 s (about 90 ms); R3 three builds in the records, not one,
  and the afternoon's slower Teams figures are not shown to be the build; R4 to R9
  smaller. D2 resumed to fix all, plus the https redirect now on.
- Fri 12-11 15:18 PT: owner is happy with the complexity of the decided changes. Owner
  DECIDED change 9: the current-season team page's chain shortened (part asked for
  directly at its fixed address; `team/{n}` requested alongside, not in front; the
  team's event keys carried in its row so `team_to_events` is not read): two data
  stages. Sent to D2 with the coordinator's unchecked figures to verify (about 200 to
  250 ms returning, open connection; about 200 to 250 ms less cold). Then: lens review
  of the revised text by a fresh reader, fixes if blocking, open for the owner.
- Fri 12-11 15:40 PT: D2's fix pass returned (R1 to R9 fixed, change 9 in, main 600
  lines, details 577). Its team-page sums: fresh semi-warm 200 to 250 open, 310 to 370
  new, after 4 h 510 to 570, reload 275 to 320, in-site 235 to 290, cold 510 to 570;
  settled 90 to 130, after 4 h 290 to 330, reload 160 to 200, cold 600 to 680. These
  corrected figures the coordinator had given the owner (reload, in-site). Owner asked
  about paths within a visit (event to team to event to another team): answered from
  the code (shared event file in memory; a part holds its whole number range).
- Lens review 3 of the revision: not ready; B1 the store's 60 s against "fresh pages
  wait"; B2 the 0 to 48 hour window undefined; B3 the 4-hour browser cache as a second
  open choice. Rulings sent to D2: B1 a copy inside its lifetime counts as current, no
  request; B2 default, marked so and put to the owner: an event is unsettled from its
  start until 48 hours after it concludes, season-wide views fresh while any event is
  unsettled; B3 fixed-address files are always read with a conditional request (part of
  change 7). Plus a table of the owner's in-visit paths and the two undecided in-site
  options. No further review: coordinator checks and opens.
- Fri 12-11 15:52 PT: owner: no changes to render time and no profiling in this session;
  the session's changes are about network interactions. After the changes ship the
  owner will record in desktop Chrome. Owner's view, not assessed: React is probably
  more than this application needs; pages could render HTML directly from the data.
  Sent to D2 as three lines under "not decided".
- Fri 12-11 16:00 PT: D2's last pass returned: review 3 fixed, common-paths table in,
  render scope noted; main 600 lines, details 653. Coordinator read sections 1 to 3,
  rendered both files (2 and 3 diagrams, no errors, no sideways scroll), links resolve.
  Owner DECIDED: commit documents and scripts only, not the raw records; the rankings,
  home and current-season team pages stay fresh until 48 hours after an event concludes
  (coordinator edited Terms and 3.2 of the report to say decided). Files to commit
  hold no network address; six name the owner's town and provider (asked before push).
- Fri 12-11 16:12 PT: owner DECIDED 3.1 option (b): a top-100 first file for each past
  season on the Teams page (change 10). Owner: make the vantage point's wording neutral
  for the public repository and review every file to be committed for anything overly
  personal. D2 resumed for the two report files (change 10, neutral wording). Privacy
  sweep dispatched (Opus) over every other file, result results/P-privacy-sweep.md with
  the exclusion list. Then: coordinator checks, branch, commit of documents and scripts
  only, pull request, merge (the repository's own rule), pull.
- Note: log entries before 08:27 PT carry clock times that were guessed up to 8 minutes
  ahead; the order is right.
- Owner's understanding to address in the report: the site's files were meant to be plain
  static storage plus CDN cache. Built: data in R2 plus CDN cache; the site's own files on
  Cloudflare's "Workers static assets" (no script), chosen in the calibration run because
  the token could not manage Pages. Its latency was never calibrated.
- Fri 12-11 15:34 PT (clock read): D2 returned: change 10 (top-100 first file for each
  past season on the Teams page) written into both report files, section 3 is now "Not
  decided", vantage point worded neutrally; main 560 lines, details 659. Earlier entries
  labelled 15:52 PT and 16:10 PT were written ahead of the real clock.
- Fri 12-11 15:40 PT: privacy sweep returned (results/P-privacy-sweep.md): 126 files, 17
  findings edited in place. Coordinator searched every file to be committed again, fixed
  one phrase in the details file, rendered both report files (2 and 3 diagrams, no
  errors, no sideways scroll, links resolve), and added a .gitignore for the raw records
  (every data directory and the delay proxy's connection logs).
  Ruling: documents and scripts are committed, raw records are not (owner's decision).
