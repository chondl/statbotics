# Review: remaining features design

Reviewed Tue 2026-12-15 (Pacific) against the four lenses, as the owner reading only the
main document. **Main** is
[the design](2026-12-15-remaining-features-design.md); **details** is
[its details file](2026-12-15-remaining-features-design-details.md). 22 findings: Lens 1
ten, Lens 2 eight, Lens 3 three, Lens 4 one. Links and the six images resolve.

## Lens 1: the set agrees with itself

- main:210 — "This is the same one of the two exceptions to the static-files rule, under
  its new name; the list of exceptions stays at two." — Choice 3's recommended option
  (main:289) makes the photo request "a named exception to the static-files rule", so the
  list does not stay at two; "under its new name" also holds only under Choice 1's Move;
  and the no-fallbacks design already adds an exception whose wording is "A page may send
  error reports to Sentry. It sends nothing else to any outside service", which the photo
  request contradicts. — Replace with: "This is the same one of the two pages that ask the
  mirror's server (under Choice 1's Move, under its new name); the list of pages that ask
  the mirror's server stays at two." And at main:289 replace "The request becomes a named
  exception to the static-files rule, with the sentence under" with "The request becomes a
  named exception to the static-files rule, of another kind than the two that ask the
  mirror's server: it asks an outside service. The no-fallbacks rule that a page sends
  nothing but error reports to an outside service is amended to allow it, with the
  sentence under".
- main:127 — "A reader who follows no team downloads the same files as now." — details
  R3.5 (details:132) excepts "the two place requests on the first page of a visit", which
  the Events page does not make as built (details:52: 220 bytes and 3,191 bytes). —
  Replace with: "A reader who follows no team downloads the same files as now, plus the
  two small requests that find the reader's place (220 bytes and 3.2 KB, measured) when
  the Events page is the first page of a visit. The first draw does not wait for them."
- main:51 — "The five items do not depend on one another and can go out in separate
  deploys." — main:335 says "5.4 matters to item 3. Until it is fixed, a reader in Israel
  would see distant events marked 'Near you'". — Replace with: "The five items can go out
  in separate deploys, with one order to keep: leftover 5.4 (event coordinates) goes out
  before or with item 3."
- main:310 — "Four were confirmed in the code or the live data on Tue 12-15" — the
  details table (details:224-232) marks six as seen (5.1, 5.2, 5.3, 5.4, 5.5, 5.8) and
  three as believed open (5.6, 5.7, 5.9). — Replace with: "Six were confirmed in the code
  or the live data on Tue 12-15 (5.1 to 5.5 and 5.8); the build confirms the other three
  before changing anything".
- main:323 — "(89 teams, most of them 2027 rookies)" — details:231 says "The count of 89
  was not rechecked". — Replace with: "(89 teams by the page-load report's count, not
  rechecked; most of them 2027 rookies)".
- main:201 — "read small prepared files, new with this work, one per board group for
  each season" — details:264-268 lists four files a season (record holders, match boards,
  team boards, event and region boards) and one across seasons. — Replace with: "read
  small prepared files, new with this work and called the record files below: four for
  each season (one for the All records view and one per board group), and under Choice 2
  one more for All time".
- main:239 — "opens Match records for that year" — details R4.8 (details:198) sends
  `/matches` for a past year to `/records/highest-scores`, a board, not the board group.
  — Replace with: "opens the Highest scores board for that year".
- main:395 — "before filling the other 23" — "2002 to 2026" (main:216) is 25 years, which
  leaves 24, and details:306 says "24 times over". — Replace with: "before filling the
  others" (or, if 2021 is not a season, say so at main:216: "2002 to 2026 (24 seasons;
  2021 has none)").
- main:205 — "it is deleted once those pages have aged out" — stated without condition,
  while Keep both (main:242) says "the Noteworthy file is kept for good"; "aged out" has
  no figure, and details:41 gives 7 days. — Replace with: "under Choice 1's Move it is
  deleted once those pages have aged out, 7 days after the deploy that removes the tab".
- main:379 — "joins the static-files rule in the project's instruction file" — main:427
  says "the three `CLAUDE.md` files". — Replace with: "joins the static-files rule in the
  project's three instruction files".

## Lens 2: nothing is assumed beyond the declared prerequisites

- main:44 — "after the no-fallbacks work has made its third deploy ... the fallback rule,
  the allowed-fallbacks list and the review question" — "the no-fallbacks work", "the
  allowed-fallbacks list" and "the review question" are never defined, and "the fallback
  rule" is used here and at main:312 before its half-definition at main:356. — Add to the
  Terms paragraph (main:24): "The **no-fallbacks work** is the separate project, designed
  on Fri 12-11, that removes code which hides a failure and adds three things every later
  build works under: the **fallback rule** (when something expected is absent, find out
  why and fix what writes it; keeping on in a reduced way, a **degradation**, is the
  owner's decision), the **allowed-fallbacks list** (every degradation the code keeps,
  its size held by a test) and the **review question** (does each change fix a cause or
  hide a symptom)."
- main:210 — "the static-files rule" — used here before its definition at main:281. —
  Add to the Terms paragraph: "The **static-files rule** says a page reads only files
  that Cloudflare serves; its named exceptions are the two filtered tabs that ask the
  mirror's server." Then shorten main:281 to "This request is not among the static-files
  rule's named exceptions."
- main:40 — "the filling of past seasons' record files" — "record file" is used here and
  at main:215, 221, 374 and 391 and never defined. — Replace with: "the filling of past
  seasons' record files (the prepared files the Records page reads, section 4)", and
  apply the Lens 1 fix at main:201.
- main:375 — "the ship check fails" — never defined. — Replace with: "the ship check,
  the check that runs at the end of every deploy, fails".
- main:116 — "and not the home page's limit of four" — four of what is not said. —
  Replace with: "and not the home page's limit of four events shown open".
- main:310 — "and intent reads" (also main:351) — a project name never explained. —
  Replace with: "and intent reads (starting a page's download when the visitor is about
  to follow a link)".
- main:194 — "A team board whose 12-match minimum no team has reached" — no earlier line
  says team boards have a minimum. — Add to the Filters bullet group (after main:187):
  "- **Minimum.** A team is on a team board only after 12 matches in the season."
- main:175 — "keeps the year, week and region" — "region" is used for the filters (also
  main:202, 208) before main:179 half-defines it. — Replace main:178 "Week, Country,
  State, District and Comp Level, as on the Noteworthy tab" with "Week, region (Country,
  State or District) and Comp Level, as on the Noteworthy tab".

## Lens 3: the facts that matter, in prose

- main:211 — "Measured Tue 12-15 with the server idle, a filtered answer took about 2
  seconds." — the fact that overturns it sits 190 lines later at main:397 ("30 to 75
  seconds in the middle of a refresh ... readers will meet this"), so the Records section
  reads as a 2-second cost. — Append: "During a refresh on an event weekend the same
  answer took 30 to 75 seconds on Mon 12-07 and Tue 12-08, and the board shows
  'Loading…' for that long; see [Risks and unknowns](#risks-and-unknowns)."
- main:34 — "Approval decides the three open choices" — it is not said what approval
  decides them to be. — Replace with: "Approval takes the recommended option of each of
  the three open choices under [Choices for you](#choices-for-you) unless you name
  another, keeps the four degradations under ..." (rest of the sentence unchanged, with
  "and approves the one sentence").
- main:400 — "Week-by-week views of match boards are a common use, so readers will meet
  this." — a conclusion with no fact behind it. — Replace with: "How often readers filter
  a match board by week is not measured; a reader who does so during a refresh meets
  this."

## Lens 4: each thing explained once

- main:1 — the set has no document map. — With one main document and one details file
  none is needed beyond main:3-6, which already says what the details file is for; no
  change proposed. Checked: the details file restates no table of the main document
  (it refers to "the design's table", "the design's three steps", "the design's
  sentence"). Within the main document the missing reader's place is told three times
  (main:119, 359, 409) in one or two sentences each, under the three-sentence limit.

## Checked and found consistent

Nine leftovers (5.1 to 5.9); 18 boards (9 + 5 + 4) and "the other 15"; four
degradations, matching the details' "second" and "third"; three choices; 19.6 KB against
19,611 bytes; ten "Ongoing" and two "Upcoming" events; twelve events without coordinates
(6 + 3 + 2 + 1); 10 rows growing to 30; 166 KB, 15 KB and 150 KB each labelled measured
or estimated; every clock time carries its weekday and date.
