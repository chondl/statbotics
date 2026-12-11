# Brief: D, the report

Read [common.md](common.md) first. Its terms are the report's terms.

- **Deliverable (REQUIRED):**
  `/repos/popcornpenguins/statbotics/docs/superpowers/research/2026-12-11-page-load-performance/page-load-performance.md`,
  the one document the owner reads. A working note of what is still to fold in goes to
  `orchestration/results/D-to-fold-in.md`.
- **Stop condition (REQUIRED):** the report is complete for everything measured so far,
  every figure in it traces to a strand result or to script output, every place that
  awaits strand A's remaining runs is listed in `D-to-fold-in.md` with the table or
  sentence it will change, and the report meets the lenses in
  `/home/agent/.claude/skills/reviewing-a-document/lenses.md` (the writer's definition of
  done; read it before writing).
- **Budget (REQUIRED):** no cloud spend. No requests to the live site: this strand writes
  from the results. No browser and nothing CPU-heavy: strand A's measurement campaign is
  still running on this machine and its timings must not be disturbed.
- **Where this fits:** strands B (code), C (delivery) and R (the rebuild's design
  documents) are finished; strand A (browser measurements) has finished `direct` and
  `broadband` for the 14 focus scenarios and is still running `phone`, the other page
  kinds, in-site navigation and trace runs (expected to end about Fri 12-11 09:45 PT). The
  owner asked for the report to start now and the rest to be folded in.

## Inputs

In `orchestration/results/`: `B-code-paths.md`, `C-delivery.md`,
`R-design-decisions-brief.md`, and `A-measurements.md` (an interim file while the
campaign runs; it will be rewritten). The ledger `orchestration/progress.md` (the log
holds the owner's framing and one check made by the coordinator). Strand A's raw records
are in `harness/data/*.json` and its summarising script is `harness/report.js` (see
`harness/README.md`). To get figures for what is already measured, run that script
read-only if it can write its output somewhere other than `A-measurements.md` (your
scratch folder); never overwrite strand A's files, never touch `campaign.sh` or its
process, and take only complete cells (a cell still being run has fewer records than its
plan: say so or leave it out).

## What the owner asked for, and has said since

1. Observed performance for each page and each major scenario, counting network and
   script and rendering. Focus on home, teams, team, event, match; cover every other page.
2. Why pages do not reach 250 ms from navigation to content drawn, consistently. If there
   are reasons it cannot be reached, those reasons. No fixes.
3. The owner named the Teams page as slow.
4. The owner's belief: an architecture of a small number of static files at a CDN should
   support 250 ms at minimal cost to serve, and the gaps are omissions in how it was
   built. **For every cause, say which it is:** bounded by the architecture as decided
   (static shell, client-side reads, an index in front of the data), or a gap in how the
   site was built within that architecture, or a property of Cloudflare's delivery, or a
   limit of physics (round trips) for a given visitor.
5. The owner understood that the site was to be plain static storage plus CDN cache with
   no Worker. Address this directly and briefly: what the rebuild's documents decided,
   what is live (data in R2 behind the CDN cache; the site's own files on Cloudflare's
   Workers static assets with no script, on a Worker route), and what strand C measured
   (the two answer equally fast; nothing but Cloudflare is in a page's path).
6. The context is the rebuild of Mon 2026-12-07 to Fri 2026-12-11 (community round 1,
   item 16). The report explains what is observed against what those documents decided,
   expected and verified, and notes that no load-time target or measurement of the new
   site was recorded there, and the pre-rebuild baseline that was.

## The report's shape

A reader who was not part of the work must be able to follow it from the page alone.

1. **Verdict** (short): does any page reach 250 ms, under which load modes and network
   profiles, and the few causes that account for most of the miss, in order of how much
   time each costs. Whether 250 ms is reachable in principle for a cold load, a repeat
   load and an in-site navigation, and what bounds each (state the arithmetic of round
   trips plainly: at a 40 ms round trip, how many sequential steps fit in 250 ms).
2. **Observed performance**: the tables. One row per scenario; columns by load mode and
   network profile; median and 90th percentile of time to content drawn, with shell drawn
   beside it where it helps; run counts. Focus page kinds first, then the rest. A short
   paragraph per focus page kind saying what the figures show, including the spread
   ("consistently" is the owner's word). Where strand A's figures are not in yet, the
   cell says "pending" and the fold-in note lists it.
3. **Where the time goes, per focus page kind**: the request chain (a `mermaid`
   `flowchart TB` taken from strand B, checked against strand A's measured chain), the
   phase split measured by strand A (document, scripts, index and data files, inflate and
   parse, render), and the largest phase named. Teams in the most depth.
4. **Causes**: each cause once, with: what it is, the evidence (measured figure with
   sample count, or code reference `path:line`, or both), how much time it costs and in
   which load modes, which page kinds it affects, and its kind from item 4 above. Order
   them by time cost, largest first. Where strands disagree or a figure is thin, say so.
   Include the coordinator's check from the ledger (this zone's files against a busy file
   on the same CDN) with its small sample count and "cause not established".
5. **Against the rebuild's decisions**: item 5 and item 6 above, with links to the
   documents (relative Markdown links from the report's folder).
6. **What can and cannot reach 250 ms**: for cold, repeat and in-site, per focus page
   kind, the floor as the site is built and the floor the architecture allows, from
   strands B and C, as reasoning labelled as such. One line per cause may name what would
   remove it, to make the cause clear. No design, no plan, no order of work, no time
   estimates, no priorities.
7. **Not known**: what was not measured or could not be (HTTP/3, a visitor's real
   connection, in-season state of the home page, cache rules the token cannot read, and
   whatever the strands list), and the limits of the vantage point (one machine in a
   datacenter about 30 ms from Cloudflare's Los Angeles edge).
8. **Method** (short) with links to the three strand results and the harness for detail.

Diagrams: you cannot render Mermaid here; keep to plain `flowchart TB` with short quoted
labels, at most one diagram per focus page kind. They are rendered and checked after you.

Do not repeat the strand results at length: the report carries the figures and the
argument, and links to the strand results for the rest. Do not invent a figure to fill a
gap. If two strand results conflict, state both and what would settle it.
