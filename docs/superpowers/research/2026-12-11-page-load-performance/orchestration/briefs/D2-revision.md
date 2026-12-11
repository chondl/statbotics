# Brief: D2, the report's revision after the owner's decisions

Read [common.md](common.md) first, but note it is wrong about the vantage point (see 1).

- **Deliverable (REQUIRED):** the revised
  `page-load-performance.md` and `page-load-performance-details.md` in the project folder
  `/repos/popcornpenguins/statbotics/docs/superpowers/research/2026-12-11-page-load-performance/`,
  and a log `orchestration/results/D2-revision-log.md` listing each numbered item below
  and what was done.
- **Stop condition (REQUIRED):** every item below is in the text, every figure traces to
  a strand result or script output or is a shown sum labelled derived, the main report is
  no longer than 600 lines, and it meets
  `/home/agent/.claude/skills/reviewing-a-document/lenses.md` (read it first).
- **Budget (REQUIRED):** no cloud spend, no browser, no requests to the live site.
- **Where this fits:** the report was written, checked and read by the owner, who then
  made decisions and corrections in conversation. They are recorded in the ledger
  `orchestration/progress.md`: **read every log entry from "Fri 12-11 10:55 PT" to the
  end; those entries are your instructions**, and where an entry says "D" it means you.
  A later entry overrides an earlier one. A measurement made since is in
  `orchestration/results/H-teams-past-season.md` (its section 9 gives the row and
  sentences to carry).

Inputs besides the ledger: the two report files as they stand, the strand results in
`orchestration/results/` (A, B, C, G, H, R, the reviews and fix logs), the harness
outputs. You may run the harness's reporting scripts, writing only to your scratch folder.

## What changes

1. **Vantage point, everywhere.** A Docker container inside a Linux virtual machine on
   a laptop on Wi-Fi to a home cable connection in the San Francisco Bay Area; the browser is
   headless Chromium on Linux in that VM. Not a datacenter. Rework every statement that
   rested on the old description, as the ledger entries list (`direct` is a real home
   connection; the nearest Cloudflare location is San Jose, so cause 5.11 changes and the
   runs that touched San Jose are worth a figure, from `harness/d-locations.js` or a new
   script; spread includes Wi-Fi and a shared laptop CPU; the VM's network translation
   and software painting as limits; the slow phone is four times slower than this
   laptop). Strand H's runs were answered from Los Angeles and San Jose: use them.
2. **The owner's visit pattern** is the frame of the report: a semi-warm arrival, then
   many in-site navigations, and reloads made whether or not anything is new. Still the
   owner's statement, traffic not examined. A reload is the `repeat` case and should cost
   little when nothing changed.
3. **Section 2 becomes the decided design.** The owner has decided almost everything,
   so the section states the design as it is to be, not a list of options. Follow the
   owner's rule for design documents: the body states the design; rejected options and
   history stay out, a short reason may stay. Decided, with the ledger as the source for
   each: (1) render and load only the first view; (2) start the data reads from the
   HTML; (3) look in the store before asking the index (explain it in plain steps as the
   ledger describes, including that with the current season at 2027 every 2026 event and
   match page takes the slow order today); (4) icons as images in today's 11 files per
   season (one per thousand team numbers, about 270 icons each on average), decoded by
   the browser, never in script, the cut to be looked at again when real sizes exist;
   (5) the fresh-or-settled rule (fresh pages wait for current data and draw once;
   settled pages draw from the store, then check the file's version in the background
   and update the store without redrawing; an event is settled 48 hours after it
   concludes; the rankings, the home page and current-season team pages are fresh while
   any event is in progress; past-season pages are settled; no numbers change after a
   page appears); (6) the browser keeps the HTML 4 hours and a deploy keeps the previous
   build's script files served; (7) fixed addresses with a validator, one conditional
   request, for the first-view files of fresh pages, the R2 read cost accepted; (8) the
   current season's list split into 11 parts by thousand team numbers, at fixed
   addresses while events are on (not one file per team: say in one sentence why, the
   ranks in every team's record); (9) zone settings: 0-RTT turned on by the owner on
   Fri 12-11; Smart Tiered Cache seen on (whether it was on during the morning's
   measurements is not known: say so; the earlier text said "off" without evidence); the
   Web Analytics beacon kept by the owner's choice, with what it can and cannot show;
   Early Hints left off; HTTP/3 not offered at the data address (checked again
   Fri 12-11 about 14:50 PT: no `alt-svc`); Browser Cache TTL value not yet reported by
   the owner. Not done, by the owner's decision: the first view written into the HTML at
   publish time (one line, with its reason).
4. **Still open, for the owner:** the past-season Teams page: with decided change (1) it
   reaches the figures of H's option (a); a small first file for past seasons (H's
   option (b)) is the remaining choice; write it as the one owner's choice left, with
   everything needed to decide from the page (what it is, today's figures, both options'
   load times from H, cost, recommendation, what is not known). Also list plainly:
   whether to commit the raw records; the optional cross-check in the owner's own Chrome.
5. **Load times under the decided design.** Recompute the section 2.2 table for the
   design as decided, per focus page kind, for: a fresh page and a settled page on a
   semi-warm arrival (HTML kept, so no document request; data connection open and new),
   a reload, in-site, cold. Show each sum in the details file with its measured inputs.
   The coordinator gave the owner these in conversation; treat them as claims to check,
   not as results: fresh page on arrival, index then data, about 210 to 250 ms with the
   data connection open; with a fixed address about 145 to 185 ms; a new data connection
   adds about 110 to 120 ms; settled page about 160 to 200 ms before the HTML was kept;
   in-site to a live page about 70 to 160 ms. Where your sums differ, yours stand and the
   revision log says so. Explain in a few lines why event to match in-site is 69 ms (no
   document, no scripts, the event file in memory) against a fresh page's arrival.
   State plainly which cases reach 250 ms under the decided design and which do not
   (a new connection, a slow phone, cold). Fill the past-season Teams row from H.
6. **The lifetimes as they stack** (the store's 60 seconds on the edge's 60 seconds for a
   live season): state as a fact with its figures; the owner may adjust caching later;
   recommend nothing; note that shortening them makes an unneeded reload slower and
   raises bucket reads.
7. **Usage clustered by edge location** is the owner's assumption: state it where bucket
   reads and cache hits are discussed, with what follows from it, and that venue
   audiences are mostly phones on a crowded network.
8. **Icons, the facts:** already after content drawn, `max-age=86400` with ETag and
   Last-Modified, memory for the visit; 1.7 MB for the first ten Teams rows; 4.3 MB when
   the hidden chart pulls all 11 (removed by change 1); decompressed in script on every
   visit today. The after-a-day "not modified" answer was read from headers and code, not
   exercised.
9. **The live build changed during the day.** Strand H found the live Teams figures at
   about 1,350 / 700 / 610 ms (cold / repeat / repeat-expired) against strand A's 1,264 /
   535 / 550 measured that morning. Say when each was measured, that a deploy happened
   between, and that the report's tables are the morning's build; do not mix them.
10. **Team files:** the report's statement that a per-team file would be written only
    for teams whose season changed is wrong: a team's record holds its ranks
    (`backend/src/db/models/team_year.py`), so most change every refresh. Remove it.
11. **Length and shape.** The owner wants less to read. With the choices decided, section
    2.4's seven option lists collapse into the decided design; target 600 lines or fewer
    for the main report, detail to the details file (sectioned like the main report,
    linked, never a prerequisite). Keep the verdict, the decided design with its load
    times, the one open choice, the observed tables, the causes in a few lines each, the
    rebuild's decisions, what is not known, a short method. Terms: one name per thing;
    add **fresh page** and **settled page** as defined by the owner's rule; keep
    "semi-warm load"; the icon files are cut by team number, never "a thousand teams".
    No time estimates, no priorities, no implementation plan, no code.
12. Diagrams: five Mermaid diagrams rendered correctly before; if you change or add one
    keep to plain `flowchart TB` with short quoted labels and say which.

End with one status line (`DONE`, `DONE_WITH_CONCERNS`, `NEEDS_CONTEXT`, `BLOCKED`) and at
most 14 more lines, including both files' line counts and every place your recomputed
figures differ from those the coordinator gave the owner.
