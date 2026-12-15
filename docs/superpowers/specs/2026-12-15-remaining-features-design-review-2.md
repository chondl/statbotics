# Review 2: remaining-features design

Reviewed: `2026-12-15-remaining-features-design.md` (the design) and
`2026-12-15-remaining-features-design-details.md` (the details), read as the owner, who
reads only the design. Eight findings.

## Lens 1: the set agrees with itself

- design:383-385 — "The page orders by follows and dates only, with no "Near you" cards."
  — The Ongoing event group's order as built is not by date (line 103: "events playing
  matches first, then the strongest field"), and the table at line 112 gives Ongoing's
  step 3 only as "nearest to the reader's place first", so what Ongoing shows a reader
  with follows and no known place is stated wrongly here and nowhere else. — Replace the
  sentence with: "The page puts follows first and leaves every other event in the order
  as built, with no "Near you" cards." And add a bullet after line 117: "When the
  reader's place is not known, the events after steps 1 and 2 keep the event group's
  order as built."

- design:123 — "Every one of its events is completed" — Leftover 5.2 (line 342) says an
  event of the previous season can be playing between the rollover and that season's
  close, and puts it in the Ongoing event group, so this reason is false for that window
  and the design does not say how such an event is ordered. — Replace with: "Once a
  season has closed, every one of its events is completed". Add to the 5.2 bullet at line
  353: "Such an event is placed in the Ongoing event group by the same order as the
  current season's events."

- design:229-231 — "During a refresh on an event weekend the same answer took 30 to 75
  seconds on Mon 12-07 and Tue 12-08" — Monday and Tuesday are not an event weekend, so
  the reader cannot tell whether the figure was measured on a weekend or carried over to
  one (line 426-428 has the same mix). — Replace with: "In the middle of a refresh,
  measured on Mon 12-07 and Tue 12-08, the same answer took 30 to 75 seconds. Refreshes
  are most frequent on an event weekend, so that is when a reader is most likely to meet
  it, and the board shows "Loading…" for that long". At line 426 retitle the risk: "A
  filtered match board is slow whenever a refresh is running, most often on an event
  weekend."

- design:85 — "every team's text column is 332 pixels narrower" — Every other mention of
  the box says 300 pixels wide (lines 68, 75), so 332 reads as a second, conflicting
  figure. — Replace with: "every team's text column is 332 pixels narrower (the
  300-pixel box and its 32-pixel margin)".

- details:179-181 — "`noteworthy_matches/{year}` is written as built until the release
  after the one that removes its last reader has been live for 7 days" — The design
  (lines 222-224) says the file is deleted "7 days after the deploy that removes the
  tab"; the details read as one release later, and the build follows the details. —
  Replace with: "`noteworthy_matches/{year}` is written as built until the deploy that
  removes its last reader has been live for 7 days".

## Lens 2: nothing assumed beyond the declared prerequisites

- design:219-224 — "under Choice 2 one more for All time" and "under Choice 1's Move it
  is deleted" (also lines 228, 240) — "Choice 2" and "Move" are labels defined only at
  lines 248-287, after the section that is said to be "what you approve". — At line 219
  write: "and, if you include the All time view on three boards (Choice 2 below), one
  more for All time". At line 222 write: "if you choose to move the Noteworthy tab's
  boards to the Records page and take the tab away (Choice 1 below, the option named
  Move), it is deleted once those pages have aged out, 7 days after the deploy that
  removes the tab." Later uses of "Choice 1's Move" then stand.

## Lens 3: the facts that matter, in prose

- design:220-221 and 437 — "The match boards' file holds only what a row shows: about
  15 KB for 2026 by estimate" and "The 15 KB and 150 KB file sizes are estimates." —
  Four record files are read per season, and the owner asked that speed stay the same or
  improve, but a size is given for one of the four; the file for the All records view
  (the page's first download) and the team and region files, which must serve boards
  narrowed by region, have none. — Replace line 437 with: "**The 15 KB and 150 KB file
  sizes are estimates, and the other three record files of a season (the All records
  view's, the team boards' and the event and region boards') have no estimate.** The
  build measures each and reports it before step 3 of the rollout."

- design:226-229 — "This is the same one of the static-files rule's two exceptions that
  ask the mirror's server (under Choice 1's Move, under its new name); that list stays
  at two." — The sentence covers only Move; under Keep both the filtered Noteworthy tab
  and the filtered match boards both ask the server, and neither this section nor
  Choice 1's Keep both option (lines 263-265) says whether the list of exceptions then
  stays at two, which is a cost of that option the owner needs to weigh. — Replace with:
  "It uses the same request as the filtered Noteworthy tab, so the static-files rule's
  list of exceptions that ask the mirror's server stays at two under either option of
  Choice 1: under Move the exception is renamed for the Records page; under Keep both
  the one exception serves both the Noteworthy tab and the Records page." Add to the
  Keep both option at line 265: "and one exception to the static-files rule serves two
  pages". (If the build cannot hold the list at two under Keep both, say so there
  instead.)

## Lens 4: each thing explained once

Lens 4: pass. The set is one main document and its details file, so the design is its
own front door and needs no document map. Checked for mechanisms restated across the
two files: the details file states requirements and points back to the design's tables
(the order table, the three rollout steps, the four degradations) and does not restate
them.

## Checked and found consistent

Counts of boards (9 + 5 + 4 = 18, 15 without All time), leftovers (nine, six confirmed),
degradations (four, and the details' "second" and "third"), record files (four a
season), seasons to fill (24, one then 23), events without coordinates (twelve), the
place-lookup and file sizes (220 bytes, about 3 KB, 19.6 KB, 166 KB), and every weekday
against its date.
