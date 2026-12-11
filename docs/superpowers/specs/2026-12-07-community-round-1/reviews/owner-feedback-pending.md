# Owner feedback on the community round 1 spec: pending

Feedback on [the spec](../../2026-12-07-community-round-1-design.md), recorded as the owner
gives it. Nothing here is applied to the spec until the owner says to apply it.

Each entry gives the spec item it concerns, the owner's words, and what would change in the
spec. Where an entry holds my reading of the feedback and not the owner's words, it says so.

## Status

- **Pending feedback: none.** Item 10 is deferred. Items 16 and 17 are rewritten
  and await the owner's reading; choices 9, 10 and 17 are open. The spec's
  [Where your review stands](../../2026-12-07-community-round-1-design.md#where-your-review-stands)
  lists them.
- **Applied Thu 12-10 23:23 PT:** F-50. Item 16 hosts the site and the prepared files at Cloudflare
  with no Worker on a page's requests; item 10 is marked deferred throughout.
- **Applied Thu 12-10 23:05 PT:** F-49. Items 16 and 17 rewritten around the rule that pages read
  only static files; the implementation overview and the silent degradation note carry
  the decision.
- **Applied Thu 12-10 22:32 PT:** F-47 (choices 2, 4, 5, 7, 8).
- **Applied Thu 12-10 22:08 PT:** F-44 to F-46 (item 15 confirmed, ranks included).
  The finished-page pictures of the Playoff Matches tab again show the round headings with
  their notes, as approved in item 12. The spec's list of decisions is split into "Still
  to decide", "Decided" and the smaller points settled while applying.
- **Applied Thu 12-10 22:02 PT:** F-36 to F-43. Item 9's quick links are icons with
  no words and the FIRST logo (mockups redrawn, 41 pictures retaken; the logo is the mark
  without the word FIRST, which would be about 5 pixels tall at this size). Items 11, 12
  and 13 are marked approved; choices 11, 12, 13 and 14 are decided as recommended. Item 14
  (team colors) is dropped, with choice 15, the FRC Colors fetch and the credit line.
  Left as they were: the Playoff Matches finished-page pictures still show the short round
  headings (item 12's own pictures show the approved ones); the pictures of the bubble
  chart with icons off still show colored dots but are no longer used by the spec.
- **Applied Thu 12-10 21:46 PT:** F-32 to F-35 (item 7, the home page's event
  coordinates, item 8 approved), to the spec and the implementation overview. The weekly
  check is a scheduled GitHub workflow ("Yes, do GH workflow to keep this up to date").
  Found while applying: FIRST's event data covers the official regional and district
  events only (197 of the mirror's 340 events of 2026); offseason events are placed by
  TBA's city, and divisions take their championship's place.
- **Applied Thu 12-10 21:40 PT:** F-28 to F-31 (items 5 and 6, team icons), to the
  spec, the implementation overview and the icons notes' headings. F-31 is what was
  applied; F-29's and F-30's other options are the record of what was set aside. No
  mockup or picture changed: what a user sees is as approved.
- **Applied Thu 12-10 20:24 PT:** F-13 to F-27 (item 4, the home page), to the spec,
  the implementation overview, the home note's heading, and a new working mockup with its
  pictures. Where a later entry replaces an earlier one (F-14 by F-25, parts of F-15, F-18
  and F-20 by F-21 and F-24, F-26 by F-27), the later one is what was applied.
- **Applied Thu 12-10 17:24 PT:** F-1 to F-12 and C-1, to the spec, the help text,
  the builder's notes, the mockups and their pictures. GitHub issues were switched on for
  chondl/statbotics the same day.

## Applied feedback: choices 2, 4, 5, 7 and 8 (the record)

### F-47. Five choices decided

- **Owner's words:** "Mirror refreshes every five minutes, NorCal/SoCal before 2026 has
  nothing with one-line explanation, show the FIRST link at offseason whenever The Blue
  Alliance has a FIRST code, the staying statement should be '6238 intends to keep the
  site and this API running at these addresses in future seasons'; for choice 4 fix the
  first four, don't modify the original author's blog text but add a box at the top
  describing new changes for the new update rule and predicting ranking points."
- **Choice 5:** every five minutes while events are being played.
- **Choice 7:** nothing before 2026, with the one-line explanation. This is the one
  explanatory sentence the round adds to a page; the owner chose it after I pointed out
  that it departs from his rule.
- **Choice 8:** the FIRST link shows whenever TBA has a FIRST code.
- **Choice 2:** the statement reads "6238 intends to keep the site and this API running at
  these addresses in future seasons", with no date.
- **Choice 4:** fix the first four (Breakdown colors, the key line for RP columns, the
  official Ranking Score, the Simulation tab's EPA column). The blog's EPA post is not
  modified; a box at its top, marked as the mirror's addition, describes the current
  update rule and how ranking points are predicted now. This goes further than the
  recommended option, which fixed two.
- **Applied Thu 12-10 22:32 PT** to the spec: the choices are marked
  decided, moved to "Decided", and items 2 and 3 are updated.
- **Follows from choice 4 (mine):** the help text loses the sentences that explained the
  four faults; the box's text is written in the build and comes to the owner for approval;
  the Ranking Score and Simulation fixes are entered in the API page's list of changes if
  an API value changes.

### F-48. Choice 5: the five-minute pace is for this round; a continuous update is planned outside it

- **Owner's words:** "before the season starts I intend to rework the process for updating
  EPA and stats to be faster and run more frequently (essentially have it run continuously
  on a dedicated instance during the season). That is not in scope for this current spec."
- **Change, applied Thu 12-10:** choice 5, "Settled decisions" and "Problems found on the
  way" (number 8) now say that the five-minute refresh is this round's pace, that the
  rework is planned before the 2027 season and is outside this round, and that the home
  page needs no change when it arrives.

## Applied feedback on item 16 and item 10 (the record)

### F-50. The Cloudflare Worker in front of every request adds expense and latency

- **Owner's words:** "I'm going to defer item 10." and, on learning that every request
  passes through a Cloudflare Worker: "When did the Cloudflare Worker arrive? That adds
  expense and latency on every request!"
- **Facts (from the deploy code and [BILLING.md](../../../rig/BILLING.md)):** the Workers
  have fronted every hostname since the mirror's deploy code was first committed
  (Fri 2026-07-17); they exist only to rewrite the Host header for Cloud Run and the path
  for the bucket; a Worker runs, and is metered, on every request including cache hits;
  the free plan's 100,000 a day cap was passed on Sat 2026-09-19 and the account has been
  on the paid plan since Sun 2026-09-20.
- **What would change (my reading):** item 16 gains the removal of the Workers from the
  routes that serve pages and prepared files. Item 10 is marked deferred.
- **Owner's decision:** "Yes, let's move the static files to cloudflare and ensure we do
  not have workers running on requests." "I think you stil lneed the googler server for
  rebuilds and serving the API?" (yes) "This may need some design to get right"
- **Change, applied Thu 12-10 23:23 PT:** item 16 gains the site as plain files hosted by
  Cloudflare (tried: the export builds and six pages load from it), the prepared files in
  Cloudflare's storage, both Workers off the page and file routes, the site's server
  retired, and the event page's signal removed. What is believed and not yet seen on the
  account is listed under item 16's risks. Item 10, choices 9 and 10 and their mentions
  are marked deferred.

## Applied feedback on items 16 and 17 (the record)

### F-49. Items 16 and 17 do not answer why slow pages can ship; the target is static data from Cloudflare for essentially every page

- **Owner's words:** "I'm not really happy with the discussion around Item 16 and Item 17.
  AHead of all the other issues with statbotics, the number one complaint has been that it
  is slow. There are a lot of words in notes/silent-degradation.md, but nothing is
  answering the underlying questions of why does our architecture and SDLC allow us to
  ship code that results in pages being slow. Our target should be pages rendering from
  data cached at cloudflare for essentially all web pages. How do we get closer to that?"
- **Owner's words:** "There are two reasons: performance since serving static data from a
  CDN is incredibly fast and cost since if the site gets usage we can't afford to be
  running code on the server to handle HTTP requests"
- **Owner's words:** "We need to have core tenet of how we work that achieves the goal of
  consistent performance through static pages"
- **Owner's words:** "If we establish that a page is design to load static data then a
  fallback shouldn't even need to exist...."
- **Owner's words, on my answer:** "The public API is fine." "Agreed that we should serve
  the HTML from Cloudflare". "Also splitting manifest by change rate makes a lot of sense".
- **Owner's question, answered in the conversation:** how much of the site already has
  static files, how much scope removing the fallback adds, and whether there is an
  intermediate step. My answer: most reads are already designed static; the additions are
  small except the filtered Noteworthy and Upcoming Matches boards, which can stay as an
  explicit, tested list of exceptions until item 10 is settled. The owner chose the intermediate step (below).
- **What would change (my reading):** items 16 and 17 are rewritten around one rule: a
  page reads only static files that Cloudflare serves, and no page has a path to the
  server. The rule is written into the repository's instructions as a core tenet and is
  enforced by a test, so code that breaks it cannot merge.
- **Owner's decision:** "Let's go with your recommendation: remove the fallback with the
  exception of the filtered noteworthy and upcoming boards. Add guards to prevent
  fallbacks from coming back. I don't think we need to change how the work with an
  explicitly named server call, presumably they can continue to work unchanged. There just
  need to be a test enforced cap to ensure there are no more exceptions added"
- **Change, applied Thu 12-10 23:05 PT:** item 16 is now "Pages read only static files" (the rule,
  what changes, the two exceptions working unchanged, the guards, HTML from Cloudflare,
  the site index split). Item 17 is now "Knowing when the data is wrong", with three of
  its six changes; choice 17 has one alert, not two. Five smaller points I settled are
  listed in the spec (numbers 9 to 13) for the owner to confirm or overrule.

## Applied feedback on item 15 (the record)

### F-44. Item 15: where the offseason 0-0-0 records come from (question)

- **Owner's words:** "For Item 15 'Win-loss records at offseason events' - I'm not sure
  where this came from, I don't recall seeing the bad data when we were at Chezy Champs."
- **Where the item came from:** I found the zeros while researching on Mon 12-07, and the
  owner then wrote "we'll want to fix those offseason bugs on the event page where it is
  showing 0-0-0".
- **Checked again (Thu 12-10, the mirror's API):** every team at 2026 Chezy Champs has a
  qualification record of 0-0 and 0 ranking points (42 of 42 teams); the same at 2025
  Chezy Champs (41 of 41) and the 2026 FIRST Israel Off Season (38 of 38). The Rank column
  is filled, because rank is read from TBA.
- **Cause:** the step that counts wins and losses skips every match at an offseason event
  (`backend/src/data/wins.py`, lines 35 to 40). That line is in the original author's
  code, last changed in January 2025; the mirror did not introduce it. The original site
  did not show offseason events through its API at all (it answers with no teams for
  2024, 2025 and 2026 Chezy Champs), so the zeros became visible only on the mirror, which
  does show offseason event pages.
- **Why it may not have been noticed at Chezy Champs:** the code was the same in
  September 2026, so the event's Record column read 0-0-0 then too (believed; no picture
  from that weekend was kept). EPA, matches, predictions and Rank on the same page were
  right, and the owner's Chezy Champs reference documents use each team's season record,
  which is correct.
- **No change requested.** The item stands as written unless the owner wants it dropped.

### F-45. Item 15: confirmed

- **Owner's words:** "OK, let's fix the win-loss record for offseason events."
- **Decided:** item 15 stays in the round as written. Marked in the spec.
- **My reading:** this confirms the item in the design. Nothing is built in this session;
  the fix is built with the rest of the round after the spec is approved.
- **Still open:** choice 16, which belongs to item 15: whether the fix also covers the
  Rank column at offseason events, which can lag behind TBA's. Recommended: include it.

### F-46. Choice 16 (item 15): include ranks in the fix

- **Owner's words:** "Yes, include ranks in the fix."
- **Decided:** item 15 also finds why the mirror's ranks at offseason events differ from
  TBA's and makes them agree. Marked in the spec. Whether the cause is a refresh delay or
  a different computation is not known.

## Applied feedback on items 9 and 11 to 14 (the record)

### F-36. Item 9: quick links are icons with no words; the FIRST link uses the FIRST logo

- **Owner's words:** "For Item 9, use the FIRST logo and then don't use words next to the
  icons."
- **Change 1:** each quick link is its icon alone, with no word beside it: The Blue
  Alliance's logo, the FIRST logo, and the camera icon for the webcast (with its green dot
  while the event is being played). This applies beside an event's title, beside a team's
  name, and in the home page's event rows.
- **Change 2:** the FIRST link's icon is the FIRST logo, replacing the calendar drawing.
- **Mine, to keep the links usable without words:** each icon keeps its name for screen
  readers and as hover text ("The Blue Alliance", "FIRST", "Webcast"), which puts no word
  on the screen, and keeps a tap area of at least 40 pixels on a phone.
- **To note when applying:** the FIRST logo is FIRST's trademark. The site already shows
  The Blue Alliance's logo as a link to it; using FIRST's logo only as the link to FIRST's
  own page for the event or team is the same kind of use. FIRST's brand guidelines were
  not checked.
- **Also affects:** the "Quick links" term ("labeled" goes), the Summary row for item 9,
  item 4's row description, every picture that shows the quick links (most finished-page
  pictures), and item 9's phone layout, which gets narrower.

### F-37. Item 11: approved

- **Owner's words:** "Item 11 looks good."
- **Change:** none to the design. Mark item 11 (the Events page shows up to 50 events)
  approved in the spec. The owner went from item 9 to item 11; item 10 (record
  leaderboards) has not been reviewed.

### F-38. Item 12: approved

- **Owner's words:** "Item 12 looks good. I have not reviewed Item 10 yet."
- **Change:** none to the design. Mark item 12 (playoff matches named and grouped as TBA
  does) approved in the spec.
- **What the approval settles (my reading):** the round headings keep their notes, as item
  12's text and its own pictures show them ("Round 1 · Upper bracket · loser moves to the
  lower bracket", "Finals · best of three"). That closes open point 1 under "For the
  owner's review of items 4 to 17". The finished-page pictures of the Playoff Matches tab
  (`final-event-playoffs-*`) still show the short form from the earlier cut and are to be
  put back in step with item 12.
- **Not settled by "looks good" (my reading):** choices 11, 12 and 13, which belong to
  item 12 (phone match row everywhere; a mark beside the win prediction color; playoff
  names in the API). Each has a recommended option the pictures show; they stay listed as
  decisions needed until the owner says the recommendations stand.
- **Item 10** (record leaderboards) is not yet reviewed.

### F-39. Choice 12 (item 12): add the mark beside the win prediction color

- **Owner's words:** "Add the mark beside win prediction color."
- **Decided:** choice 12 as recommended: a check or cross beside the color in every win
  prediction cell and every home page event row, so the result of the site's pick does
  not rest on color alone.
- **Still open:** choice 11 (phone match row on every match table or only on the Playoff
  Matches tab) and choice 13 (playoff names in the API).

### F-40. Choices 11 and 13 (item 12): as recommended

- **Owner's words:** "Choice 13 - do your recommendation; Choice 11 - do your
  recommendation."
- **Decided, choice 11:** the phone match row is used on every match table on a phone.
- **Decided, choice 13:** the website shows the new playoff names; the API keeps today's
  values and gains the new names as added fields.
- Item 12 now has no open choice.

### F-41. Item 13: approved

- **Owner's words:** "Item 13 looks good."
- **Change:** none to the design. Mark item 13 (a rank column that follows the sort and
  filter) approved in the spec.
- **Not settled by "looks good" (my reading):** choice 14, which belongs to item 13: with
  the # column added, the event Insights table is a little wider than a 1,280-pixel
  window, and the recommended option shortens the RP column headings to match the Teams
  page.

### F-42. Choice 14 (item 13): shorten the RP column headings

- **Owner's words:** "Do #1."
- **Decided:** on the event Insights table the RP columns are headed as on the Teams page
  ("Energized RP", "Supercharged RP", "Traversal RP"). Whether that frees enough width for
  the table to fit a 1,280-pixel window is not measured; if not, the table scrolls
  sideways inside itself, as narrower windows do today.

### F-43. Item 14: dropped (team colors on the bubble chart)

- **Owner's words:** "For team colors, let's not do this since it is duplicative of icons
  which we are doing instead."
- **Decided:** item 14 is not part of the round. (The owner had earlier said he was
  "pretty happy to add team colors"; this replaces that.)
- **What a user sees instead:** with Show team icons cleared, both bubble charts draw
  today's light blue dots.
- **What goes with it:**
  - Choice 15 (using FRC Colors data) and the courtesy note to its author.
  - The daily FRC Colors fetch, a new outside dependency kept by one person, from "What
    this round adds to run".
  - The credit line "Team colors from FRC Colors" under the bubble charts.
  - The two colors in each icon file entry (item 5's implementation).
  - The term "Team colors"; item 14's row in the Summary; its mentions in items 5 and 6
    and in "Settled decisions".
- **Numbering (mine):** items 15, 16 and 17 keep their numbers, and item 14's section
  stays as a two-line note saying it was dropped and why, so that earlier references and
  the review records still point at the right things.
- **Pictures:** the bubble chart pictures with icons off (`icons-*-bubble-off-*`,
  `final-teams-bubble-*` where the credit line shows) are retaken with light blue dots and
  no credit line.
- **Not applied yet:** the quick-links helper is working in the same mockups; this is
  applied after it returns, on the owner's word.

## Applied feedback on items 7 and 8 (the record)

### F-32. Item 7: place every California team definitively, from FIRST

- **Owner's words:** "I'm not sure about 'A team with no usable address appears under
  California but under neither half, and its page shows no half card.' It seems like we
  should be able to figure out definitively where each team is located from FIRST directly
  if not from TBA."
- **Checked (Thu 12-10): yes, FIRST has it.** The data behind FIRST's own team and event
  search on firstinspires.org answers without a key and gives, for every team, its city,
  postal code and coordinates. For 2026 it lists 341 FRC teams in California; none lacks a
  postal code or coordinates. The three teams the spec places by hand are all there: 11024
  North Hollywood 91601, 9772 Winnetka 91306, 2035 Carmel 93923. TBA, which the spec uses
  today, lacks a postal code for 63 of 296 California teams.
- **Change:** the mirror reads each California team's postal code and coordinates from
  FIRST's search data and places the team by county from that. The hand-written entries
  for the three teams go. The edge case "a team with no usable address" goes from the
  page's design; if FIRST ever lists a team without a postal code, item 17's checks report
  it, and until it is fixed the team shows under California only.
- **The same source answers an open point of item 4:** it also gives each event's venue,
  postal code and coordinates (checked on two 2026 California events). The home page's
  "nearest" can use these in place of a built-in table of city coordinates, and the
  hand-written entry for the Ventura event goes too. Whether it covers every event the
  mirror lists, offseason events included, is not checked.
- **What it adds to run:** a new outside source. It is the service behind FIRST's website,
  not a documented interface, so FIRST may change it without notice. The mirror reads it
  rarely (addresses change seldom: once at the start of a season and weekly after), keeps
  the last good answer, and its answers are recorded for the test stand-in.
- **Not known:** how FIRST itself assigns a team whose postal code straddles the county
  line (the coordinates settle it for us); whether the search data lists teams for past
  seasons as they were then.

### F-33. Item 7: fix the NorCal and SoCal assignment for each year when the software is built (amends F-32)

- **Owner's words:** "It seems like we can just definitively determine the assignment of
  teams to NorCal / SoCal for each year while building the software."
- **Decided (my reading):** the mirror does not work out a team's half while it runs and
  does not fetch addresses on a schedule. For each season a table of California team to
  half, and California district event to half, is made once, by a script the builder
  runs, from FIRST's team and event data, and is checked into the code. The site reads the
  table.
- **What this removes:** the Census tables copied into the site, the lookup by postal code
  and city, the hand-written entries, and F-32's scheduled read of FIRST's search data.
  The script and FIRST's answers it used are kept with the code, so the table can be
  checked and remade.
- **What it adds to run:** remaking the table is a step of season preparation, once a
  year, for the new season's teams and events (2026 and 2027 are made in this round).
- **The one case left:** a team that registers after the table was made is in no half
  until the table is remade. It shows under California only; item 17's checks report it,
  and the fix is to rerun the script. Late registrations are few (believed).
- **Does not cover** item 4's event coordinates for "nearest", which are needed for every
  event of a season, not only California's. That can use the same approach (a table made
  from FIRST's event data at season preparation and remade when events are added) or a
  scheduled read; to settle with the owner.

### F-34. Items 4 and 7: location tables made at season preparation, kept current by a weekly check on the development side

- **Owner's words:** "Do this as season preparation and update mid-season on the code side.
  We should have some kind of process that runs regularly on the development side to check
  for updates, maybe something in Claude? I just need to have a way to get it run
  weekly..."
- **Decided:** both location tables are code, not run-time data: the California team and
  event halves (item 7) and every event's coordinates (item 4). A script makes them from
  FIRST's team and event data at season preparation. During the season they are updated
  by changing the code, not by the running mirror.
- **Decided:** something on the development side runs the script every week and brings a
  change to the owner's attention as a code change.
- **How the weekly run could work (the owner asked for a way; my proposal):**
  1. **A scheduled GitHub workflow** (recommended). Once a week GitHub runs the script in
     the repository. If the tables differ from what is checked in, it opens a pull request
     showing the difference (a new team in SoCal, a new event with its coordinates). If
     nothing changed it does nothing. No AI is involved, it costs nothing, and it runs
     whether or not anyone has a session open. The change reaches the site at the next
     ship, or sooner if someone ships it.
  2. **A scheduled Claude task in the cloud.** Once a week an agent runs the same script,
     opens the pull request, and can also judge an odd result (a team that moved across
     the line, an event with no coordinates) and write it up. It costs usage each week,
     and a cloud agent does not hold the credentials to ship, so the last step is the same
     as in option 1.
  Both can be had: the workflow does the mechanical check, and an agent is asked in only
  when the pull request looks wrong.
- **What must be true for either:** the script runs with no secrets (FIRST's search data
  needs no key), finishes in a minute or two, and writes the tables in a stable order so
  that an unchanged week produces no difference.
- **Notes for the build:** scheduled workflows are off by default on a fork and must be
  switched on once for chondl/statbotics; the workflow moves with the repository when it
  goes to the 6238 organization. An unplaced team or an event without coordinates is also
  reported by item 17's checks, so a missed week is still noticed.
- **Changes when applied:** items 4 and 7, "What this round adds to run" (the Census
  tables, hand-written entries and city coordinates table go; the season-preparation step
  and the weekly check come in), "New entities and identifiers", the implementation
  overview, and the season preparation checklists in the repository's instructions.

### F-35. Item 8: approved

- **Owner's words:** "Item 8 design looks good."
- **Change:** none to the design. Mark item 8 (EPA Change for each match) approved in the
  spec. This also confirms the two cuts made under the no-explanatory-text rule: the
  sentence under "EPA Change" on the match page, and the offseason line on the team page
  (the owner saw the pages without them).

## Applied feedback on items 5 and 6 (the record)

### F-28. Item 5: "Icons arrive as one picture per list" is unclear

- **Owner's words:** "What does 'Icons arrive as one picture per list' mean"
- **What it means:** the page does not download each team's icon as its own small file.
  All the icons a list needs are joined into a single image, a grid of 40-pixel squares,
  and the page shows each team's square from it. An event page downloads one such image
  holding its teams' icons; the Teams page downloads one holding every team of the season
  (about 2 MB, once per device per season, again only when an icon changes). One download
  in place of a hundred, and every icon is already there when the reader sorts or pages.
- **Change:** reword the sentence in item 5 and in choice 6 to say this plainly: "the icons
  for a list come in one image file holding all of them (one file per event; one per
  season for the Teams page)". Use one name for it throughout, "icon sheet", defined in
  Terms, in place of "picture" and "season picture".

### F-29. Item 5: icons inline in a data file, in place of icon sheet images (question, undecided)

- **Owner's words:** "I'm not sure about dynamically creating icon sheet images for each
  event. Might be a good idea, but maybe they should just be inline in a listings file
  with svg or html."
- **Two facts first:**
  1. The icon sheets are not made when a page asks. The mirror makes them when it reads
     avatars from TBA (at most daily) and serves them as static files.
  2. FRC avatars are 40 by 40 pixel PNG pictures, which TBA hands over as text (base64).
     They are not drawings, so SVG does not apply; inline means the picture's bytes
     written as text inside a data file.
- **Measured (Thu 12-10), TBA's avatars for the 2026 Northern California championship, 59
  teams with one:** 143 KB of PNG in all; the middle icon is 1.4 KB but the largest is
  27.6 KB. Passed through as TBA gives them, inline in one data file: 192 KB, 136 KB
  compressed, about 2.3 KB a team. At that rate a whole season for the Teams page is about
  6 MB, against about 2 MB for the icon sheet in the spec.
- **Options:**
  1. **Icon sheets, as in the spec.** Smallest (about 2 MB a season). The mirror joins
     icons into one image and keeps an index of where each team sits; the page shows a
     team's square by position. The bubble chart must cut each icon out of the sheet,
     which the chart libraries do not do by themselves.
  2. **Inline, as TBA gives them.** No image work on the mirror at all. About three times
     the size: 136 KB for a 60-team event, about 6 MB for the Teams page.
  3. **Inline, each icon made smaller first.** The mirror re-saves each icon in a compact
     form (about 1 KB each) and writes them as text into one **icons file** per event and
     one per season. About 60 KB for a 60-team event and about 3 MB a season (estimated,
     not measured). The mirror still handles images, but only one at a time, with no
     joining and no index. The page and the bubble chart use each icon directly.
- **Where the icons would live under 2 or 3:** in their own icons file, not in the home
  page's listing file. Icons are large and change rarely; the listing for a 44-event week
  would grow from 19 KB to between 1.5 and 4 MB with icons in it. The home page would read
  the icons file of each open card.
- **My recommendation:** option 3. It costs about half as much again in download as the
  sheet on the Teams page, once per device per season, and removes the index, the
  positioning and the special handling in the bubble chart (item 6).
- **Not known:** the real size under option 3; whether 3 MB on a first visit to the Teams
  page is acceptable on a phone (the table itself appears first; icons follow).
- **If decided, changes:** item 5, item 6, choice 6, "What this round adds to run", the
  icons notes and mockups' captions.

### F-30. Item 5: what option 3 of F-29 is, exactly (undecided)

- **Owner's words:** "What does option 3 entail exactly, would this be a separate file per
  event and per card? … I do agree that if the icons are potentially at high resolution
  coming from the source we should re-save them to a consistent resolution appropriate for
  how they are used."
- **On resolution (measured Thu 12-10):** all 59 avatars checked are already 40 by 40
  pixels; FIRST fixes that size. The heavy ones are heavy because of data attached to the
  picture, not its size: the 27.6 KB icon holds 495 bytes of picture and 27 KB of an
  embedded color profile. So the re-save is "decode, keep the 40 by 40 pixels, write
  them compactly with nothing attached", the same for every icon.
- **Measured sizes for those 59 icons, inline in one data file, compressed:**

  | How each icon is saved | File for the event | Per team | A season (about 2,750 icons) |
  |---|---|---|---|
  | As TBA gives it | 136 KB | 2.3 KB | about 6.3 MB |
  | Attached data stripped, picture untouched | 93 KB | 1.6 KB | about 4.3 MB |
  | Re-saved as WebP, exact pixels | 65 KB | 1.1 KB | about 3.0 MB |
  | Re-saved as WebP, slightly lossy (quality 80) | 45 KB | 0.8 KB | about 2.1 MB |

  The last row is about the size of the icon sheet in the spec (2 MB a season).
- **The files under option 3:**
  1. **One icons file per event**: a data file mapping each team at the event to its icon
     as text. 45 to 65 KB for a 60-team event. Rewritten only when one of that event's
     avatars changes. The event page reads it for its tables and its bubble chart. The
     home page reads the same file for each open card (so up to four, each cached by the
     browser). There is no file per card.
  2. **One icons file per season** for the Teams page: every team's icon for that season,
     2 to 3 MB, read the first time a device opens the Teams page in a season and again
     only when it changes.
  3. **Single icon files**, one per team and season, about 1 KB each, for the places that
     show one or two teams: a team page's title, search results, Compare. (These are in
     the spec already.)
- **One weakness to settle (mine):** the season file changes whenever any one team's
  avatar changes, and then the whole 2 to 3 MB downloads again. Early in a season avatars
  change daily. Splitting the season file into about ten parts by team number keeps a
  change to one part.
- **My recommendation stays option 3**, with WebP at quality 80 unless the owner sees a
  difference in the pictures; I would show the two side by side before it is fixed.

### F-31. Items 5 and 6: design agreed; one set of season icon files for every page

- **Owner's words:** "The UX design for item 5 and 6 I agree with, just need to work
  through the implementation in terms of files. Why is there a file per team and also one
  for the whole season with 2750 icons? Can't all pages use the master icon sheet? At 3MB
  I think you just redownload each chunk once per day if there are changes in a chunk.
  Also, I would use exact pixels."
- **Decided:** what a user sees in items 5 and 6 is approved as written.
- **Decided:** icons are saved with exact pixels (WebP, lossless, nothing attached): about
  1.1 KB a team, about 3 MB for a season.
- **Decided:** the season's icons are split into parts, and a part is downloaded again at
  most once a day, and only if it changed.
- **Answer to "can't all pages use the master":** yes. The per-team files and the
  per-event files existed so that a page showing one team or sixty would not fetch the
  whole season. They can go. What it costs: an event's teams are spread across the whole
  range of team numbers, so an event page touches nearly every part. The first page a
  device opens in a season that shows icons therefore downloads up to about 3 MB of icons,
  in the background, after the page's own data; the tables appear first and icons fill in.
  From then on no page asks for icons at all until a part changes, on any page: Teams,
  events, home page cards, team pages, search.
- **The design that follows (mine, for the owner to confirm):**
  1. One set of **icon files** per season: about ten parts by team number, each about
     300 KB, each a data file mapping team number to its icon as text. No per-event files,
     no per-team files, no icon sheets, no index of positions.
  2. The mirror rewrites a part only when an avatar in it changed, at its daily avatar
     fetch. The browser keeps each part for a day without asking, then asks with a
     conditional request and downloads the part only if it changed.
  3. A past season's parts never change once the season is closed.
  4. Every page that shows icons reads from the same parts, loading only after the page's
     own data, so icons never delay a table or a sort.
- **Withdrawn:** F-29's options 1 and 2, and F-30's per-event and single icon files.
- **Not known:** whether up to 3 MB in the background on a phone's first visit in a
  season, in a venue, is felt. If it is, the remedy is a small file of just an event's
  icons, which can be added later without changing the pages.
- **Changes when applied:** item 5 (why this design, edge cases, risks), item 6, choice 6
  (settled: it becomes this design), Terms ("icon files" replaces "picture" wording),
  "What this round adds to run", "New entities and identifiers", the implementation
  overview's prepared-files table, the icons implementer note.

## Applied feedback on item 4 (the record)

### F-13. Item 4: the preseason state is approved

- **Owner's words:** "The preseason state for item 4 looks good."
- **Change:** none.

### F-14. Item 4: top 10 by rank, one line per team; three recent and three upcoming stay

- **Owner's words:** "Instead of having top 5 by rank, it'd be nice if we could see the top
  10. I assume this is based on ranking points during quals but that would mean we'd need
  a little bit more of a compact layout with a single line per team. Showing three recent
  matches and three upcoming matches is probably right."
- **Answer to the assumption:** yes. The order is the event's official qualification
  ranking, which The Blue Alliance publishes and which FIRST sorts by ranking score (the
  average ranking points per match).
- **Change:** an event card's table is the Top 10 by rank, each team on one line (rank,
  icon, number, name cut with "…", record, EPA). Recent matches and Upcoming matches stay
  at three each. The same applies to the states that show a Top 5 by EPA (schedule not
  posted, next event): Top 10 by EPA.
- **Also affects:** the home page file's size (F-19), the mockups and pictures.

### F-15. Item 4: which events get cards when the reader follows none

- **Owner's words:** "The issue with only having 1-3 running events on the page is that
  every week there are over 20 events but the human's only going to probably care about
  2-4 of them. However we don't know which 2-4 the human cares about. … How does a reader
  follow events? If the reader doesn't ever follow an event, what are we going to show as
  the three or four events? Do we have any location information? I don't think we have
  GeoIP installed and I don't think we know what team number they are. I don't want to ask
  for location permissions from the browser but if we knew location we could show them the
  three or four closest events to where they physically are. Maybe there's a GEOIP thing
  we could do."
- **How following works in the spec as written:** every event card and event row has a
  Follow button. The choice is kept in the reader's browser; there are no accounts.
  Followed events show first as event cards under "Your events". A reader who follows
  nothing gets no cards in a busy week: only the event rows, alphabetical, with the
  Country, State and District filters remembered.
- **Location without a permission prompt:** the site is served through Cloudflare, which
  works out each visitor's approximate place from their IP address at no charge. Cloudflare
  can hand that to the page (country, region, city, latitude and longitude) without any
  code running on the mirror's server and without the browser asking the reader anything.
  The page would use it only in the browser, to sort events by distance; nothing is stored
  or sent anywhere. Believed, from Cloudflare's documentation as I recall it; which
  Cloudflare feature delivers it on the mirror's plan needs a check before the design
  rests on it.
- **What it needs from the mirror:** each event's latitude and longitude. The Blue Alliance
  publishes them for most events; the mirror does not store them today.
- **Limits:** a place worked out from an IP address is roughly right for home and venue
  internet and can be off by hundreds of miles on a phone network. So it is a starting
  guess, and Follow must override it.
- **Proposed design (mine, for the owner to confirm):** the page shows three or four event
  cards. Followed events fill them first. Remaining places go to the events nearest the
  reader's approximate location, under a plain heading such as "Near you". If the location
  is not available, remaining places go to the events matching the remembered filters, and
  failing that to none. Every other event is an event row.
- **A second signal the owner may want:** a reader's team number. One optional "Your team"
  box, kept in the browser like Follow, would pick exactly the events that team is at,
  which location cannot do for a team traveling to an event. Not requested; the owner said
  only that the site does not know the team number.

### F-16. Item 4: the event rows layout is approved; no "Show more" button

- **Owner's words:** "I do like the other events running now layout. It gets most of the
  correct information that you would want in a compact format. There should not be a 'Show
  more' button. The most events we can possibly have is about 50 and that just fits on a
  page with enough scrolling."
- **Change:** all event rows are shown; the twelve-row limit and the "Show all N" button
  are removed from item 4.

### F-17. Item 4: include events starting in the next three or four days

- **Owner's words:** "Midweek you may have an event running overseas but if you're in the
  U.S. you're probably going to want to see the events that are coming up next weekend. It
  might make sense to include in this all events that are either running or are going to
  start in the next 3 or 4 days."
- **Change:** in season the page lists every event that is being played and every event
  that starts within the window, in one list. An event that has not started shows its
  start day in place of its stage, and its card shows the Top 10 by EPA of its registered
  teams and "Schedule not posted yet" or its first matches.
- **To settle when applying (my suggestion):** the window is four days. From Tuesday on it
  reaches Saturday; on Monday it reaches Friday, when most events start.
- **Effect on the page's states:** "No events running" (one card for the next event)
  applies only when nothing is being played or starts within the window. "One to three
  running events" and "Four or more" merge into one layout: three or four cards (F-15),
  then rows.

### F-18. Item 4: the home page must not run code on the server for each open page

- **Owner's words:** "Why does an open homepage download 13 KB a minute with 38 events
  running? It seems like we are going to have to be careful about the rate at which this
  refreshes the server and how the server bit is implemented. Have you given that any
  thought about how to make this be inexpensive? Remember the design as it is so far for
  most high traffic screens has a static file that is basically being served for free by
  Cloudflare. It gets updated periodically. I don't want to be in a position where we're
  running code on the server every time a user's on page and we're running code once a
  minute."
- **What the spec has today, in two parts:**
  1. *The data.* The home page reads one prepared file, static, served by Cloudflare like
     the site's other prepared files. 13 KB is that file's compressed size with 38 events;
     the page re-reads it each minute. No server code runs for these reads.
  2. *The refresh request.* The spec also has an open home page ask the mirror's server
     for a refresh when it loads and with every one-minute re-read. The server does little
     with most of them (it allows one check every five minutes for the whole site), but
     every one is a request that reaches the server. This is the part the owner objects
     to, and the objection is right.
- **Change:**
  1. The home page never calls the server. It reads static files only.
  2. During events the mirror refreshes on its own schedule, not because a page asked.
     This matches the owner's plan for a server that recalculates continuously on event
     weekends, and it removes the spec's risk "open home pages become what keeps the
     refresh going".
  3. The page re-reads with a conditional request, so an unchanged file costs a few hundred
     bytes and not 13 KB. Cloudflare answers these from its cache.
  4. The file is split: one small file of event rows for the whole list, and one small
     file per event holding that event's card (three recent, three upcoming, top 10). A
     page reads the rows file and only the three or four cards it shows. The 38-event
     download stops growing with F-14's top 10 and F-17's upcoming events.
  5. The "Updated" line keeps its three states from the files' own stamps (last change,
     last check); it needs no call to the server.
- **For the owner to decide when applying:** how often the mirror refreshes on its own
  while events are being played. Today: once an hour, plus a check when an event page
  asks, at most one every five minutes. This is a cost and freshness trade-off and goes in
  the spec as a choice with figures. The existing event page's request for a refresh is a
  separate question; this feedback is about the home page.

### F-20. Item 4: decisions on F-15, F-17 and F-18 (replaces parts of them)

- **Owner's words:** "Why not just fetch the data for all events? … maybe ~200 bytes per
  card … 40 cards that should only be something like 8kb for all the events? That way you
  could instantly show any event card in the client and you would only need to generate
  one file for every active event. The server refreshes the static file, clients fetch
  periodically with etag to not fetch anything that hasn't changed. That avoids multiple
  http requests just to show one page. I'm OK with a follow button so long as it is
  locally. I think getting the events lat long from TBA and then filling in followed
  events and then nearest events. I think a client side your team box would be good, not
  sure how to make it discoverable how to set it. Four days for the window."
- **Decided: one file for the whole home page.** It holds every listed event's row and
  card. The server rewrites it when something changes; the page re-reads it with a
  conditional request and downloads nothing when it is unchanged. This replaces point 4
  of F-18 (the split into a rows file and per-event card files), which is withdrawn: any
  card opens at once, and the page makes one request.
- **Size (my estimate, to be measured when applying):** larger than 8 KB, small enough
  not to matter. The earlier design measured about 13 KB compressed for 38 events with a
  top 5, about 340 bytes an event. Numbers compress well; team names and event names do
  not, and a top 10 adds five more names per card. Expect 20 to 25 KB for 40 events with
  top 10, plus a little for events that have not started. On a busy Saturday some event
  changes nearly every minute, so the conditional request rarely saves the download then:
  about 1 to 1.5 MB an hour for a page left open at the busiest, and close to nothing
  midweek. All of it is served by Cloudflare; none reaches the mirror's server.
- **Decided: Follow stays, kept in the browser only.**
- **Decided: cards are filled by followed events first, then the nearest events**, with
  each event's latitude and longitude taken from The Blue Alliance.
- **Decided: a "your team" setting kept in the browser.** How a reader finds it is open.
  **My proposal:** make it the same idiom as following an event. A team page gets the
  Follow button that event cards have; on the home page, the heading line above the cards
  carries a small box, "Team #", at its right end. Following a team puts every listed
  event that team is registered at among the cards, ahead of the nearest events. A reader
  can follow more than one team. There is then one idea to learn, Follow, and it is
  visible on every card and team page; no sentence on the page is needed.
- **Card order (my proposal):** events of followed teams, then followed events, then the
  nearest events until four cards show. Followed items are never cut off at four.
- **Decided: the window is four days** (F-17).

### F-21. Item 4: two files, split by how often the data changes (amends F-20)

- **Owner's words:** "Seems like we should not need to download team names and event names
  repeatedly, perhaps a single file for all events for the week that gets loaded once that
  contains all team names for each event? That would then change rarely. We would still
  fetch it regularly, but it would have a matching etag and not download. The principle is
  separate small data that changes frequently from large data that changes infrequently."
- **Decided: the home page reads two static files.**
  1. *The listing file* changes rarely: every listed event's name, place, dates, type,
     latitude and longitude, webcast, and its registered teams with their names. Loaded
     once; re-read on the same schedule with a conditional request, which downloads nothing
     unless a team list or an event detail changed.
  2. *The live file* changes often: for each listed event its stage, the three recent and
     three upcoming matches, and the top 10, all by team number, with scores, predictions,
     ranks, records and EPA. No names.
- **Effect:** the file that is downloaded again and again holds only numbers, which is
  where the owner's estimate of about 8 KB for 40 events applies. Sizes of both files are
  measured when applying (F-19).
- **The principle, for the whole round:** keep small data that changes often apart from
  large data that changes rarely. The implementation overview's section on prepared files
  states it, and the round's other new files (team icons, record boards) are checked
  against it when applying.
- **Replaces** F-20's "one file for the whole home page" and its size estimate.

### F-22. Item 4: measured sizes of the two files (answers F-19)

- **Owner's questions:** "Can you make a better estimate for the size of the live file?"
  and "how big would the listing file be for all events for a weekend?"
- **How measured (Thu 12-10):** both files were built from the mirror's real 2026 data as
  they would have stood on Sat 2026-03-21, the busiest day of the season: 38 events being
  played and 6 more starting within four days, 44 listed. The script is
  `/tmp/claude-1000/s/692560288724/scratchpad/live_size.py` (to be moved into the spec's
  evidence folder when applying).
- **Live file** (per event: stage, three recent matches with teams, win chance and scores,
  three upcoming with teams, win chance and time, top 10 with record and EPA; by team
  number): 22 KB raw; **8.4 to 8.7 KB with gzip, 7.2 to 7.4 KB with Brotli.** About 200
  bytes an event compressed, as the owner estimated. My earlier 20 to 25 KB was wrong. The
  shipped file adds a few fields left out of the measurement (predicted scores, ranking
  score, alliance chips), so expect about 9 to 11 KB with gzip.
- **Listing file** (per event: name, place, dates, type, week, coordinates, webcast, and
  its teams' numbers and names; 1,623 team entries): 48 KB raw; **19 KB with gzip, 16 KB
  with Brotli.** Downloaded once, then only when a team list or event detail changes.
- **How often the live file changes:** on that Saturday its contents differed from the
  minute before in 566 of the 720 minutes from 05:00 to 17:00 PT. So during a busy day
  nearly every re-read downloads the file, if the server rewrites it that often. A page
  left open downloads about 0.4 MB an hour when the server rewrites the file every minute,
  and about 0.1 MB an hour when it rewrites every five minutes.
- **Change:** these figures replace the home page figures in item 4, choice 5 and "What
  this round adds to run".

### F-23. Item 4: following a team, and following more than one

- **Owner's words:** "Yes, I think a follow button on team pages might make sense. Although
  what happens if the user follows multiple teams?"
- **Decided:** a team page has a Follow button, kept in the browser like following an
  event.
- **Proposal for several followed teams (mine, for the owner to confirm):**
  1. Each followed team's listed event counts as a followed event. Two followed teams at
     the same event give one card.
  2. The page shows at most four event cards. Followed events fill them first, events
     being played before events not yet started; places left over go to the nearest
     events.
  3. If more than four events are followed, the rest stay in the list as event rows,
     pinned to the top of the rows; a tap opens the card, as for any row.
  4. In a card, a followed team's line is marked, and if the team is outside the top 10
     its own line is added under the table with its rank, so the reader sees their team
     without opening the event page.
  5. The "Team #" box on the home page shows the followed teams as small removable chips,
     so a reader can see and undo what they follow in one place.

### F-24. Item 4: every event a collapsible row, some open by default (proposal, mockup requested)

- **Owner's words:** "Since we now have all the data locally, how about we just have the
  design be collapsible card / row for each event, with some number of cards expanded by
  default based on the logic above? Could that work? Could you show it to me? We could
  also remember collapsed/open state when the user navigates to/from the page."
- **Answer:** it can work. With the live file holding every listed event, any row can open
  into its card without a request. It also removes the page's separate layouts ("one to
  three events", "four or more", "Your events"): there is one list, and the only question
  is which rows start open.
- **What the mockup shows:** one list of every event being played or starting within four
  days; each a row that opens into a card (three recent, three upcoming, top 10 on one
  line per team); up to four open at first (followed teams' events, followed events,
  nearest); Follow on each row; a "Team #" box with removable chips; open and closed state
  and follows remembered in the browser; no "Show more"; no explanatory text.
- **Status:** mockup built Thu 12-10 from real data for Sat 2026-03-21 10:30 AM PT (44
  events): `mockups/final/home-collapsible.html`, pictures `images/home-collapsible-*.png`
  (desktop and phone, default state; desktop with every row closed; phone after toggling).
  Not in the spec until the owner decides.
- **Found while building, which changes F-20:** The Blue Alliance has no latitude or
  longitude for any of the 44 events (nor a postal code or address for the 2026 events
  checked; 2019casj also has no coordinates). It gives city, state or province, and
  country. So "nearest" cannot use coordinates from The Blue Alliance. The mockup uses the
  center of each event's city. The design needs a source for that: a table of city
  coordinates built into the site (for example GeoNames, a free public list), looked up
  when an event is first read, about 230 events a season. City-level precision is enough
  for "nearest", since the reader's own location from the IP address is no finer.
- **Measured in the mockup:** a closed row is 56 px tall on a computer and 152 px on a
  phone; an open card is about 475 px on a computer and 950 to 1,150 px on a phone. With
  four cards open the page is 4,600 px tall on a computer and 10,750 px on a phone; with
  all rows closed, 2,934 px on a computer.
- **Points for the owner from the mockup (mine):**
  1. On a phone four open cards put the list of other events about four screens down.
     Opening fewer by default on a phone (one or two) may read better.
  2. The heading says "Events running now (38)" while the list also holds the 6 events
     that start within four days; the heading needs a name that covers both.
  3. Following a team changes which rows are open only at the next visit, so rows do not
     jump while the reader is looking at them.
  4. Team 6238 was at no event that week, so the followed-team rule opens nothing in the
     pictures; the four open cards are one followed event and the three nearest.
- **If adopted, replaces** the card and row layouts of item 4, F-15's and F-23's card
  rules (kept as the rule for which rows start open), and the "Country, State and
  District filters" above the rows.
- **Decided: the filters go.** "Agreed, filtering probably can go. With only 40 events max
  per week filtering isn't that much better than just making it fast to scan the list."
  The home page has no Country, State or District filters and remembers none; the fallback
  in F-15 ("events matching the remembered filters") is withdrawn. The list must be quick
  to scan by eye.

### F-25. Item 4: the collapsible design is adopted, with a shorter card

- **Owner's words:** "I like this, only changes I would make is to move the Webcast link
  and remove the 'Open event page' link to make the card shorter and then also only show
  top 8 teams to also make card shorter."
- **Decided:** the collapsible list of F-24 is the design of the home page in season.
- **Change 1:** the card has no foot line. "Open event page" is removed; the event's name
  in the row is already the link to its page.
- **Change 2:** the Webcast link moves out of the foot. **Where to (my reading, the owner
  did not say):** into the row itself, beside the event's name, as the small Webcast quick
  link of item 9 with its green dot while the event is being played. It is then visible
  on closed rows too.
- **Change 3:** the table is the **Top 8** by rank, not the top 10 (and Top 8 by EPA for
  an event with no ranking yet). This replaces F-14's top 10. Eight is also the number of
  alliance captains at most events.
- **Also affects:** the live file is a little smaller than measured in F-22; the mockup
  and pictures; a followed team outside the top 8 still gets its own line under the table.

### F-26. Item 4: the row's latest result shows the teams; "Rank 1" is dropped

- **Owner's words:** "The Latest result doesn't really make sense. I think you need to show
  the team numbers that won. Maybe drop 'Rank 1' since that doesn't change much and just
  have a bit more space to show the latest result."
- **Change 1:** the event row has no "Rank 1" column. The ranking is in the open card.
- **Change 2:** the row's latest result uses the freed width to show who played: the match
  name, the red alliance's three team numbers and score, the blue alliance's score and
  three team numbers, with the winning alliance and its score in bold.
- **How it is drawn (my proposal):** one line on a computer, "Quals 51  2926 3218 1595
  **208** – 122 6443 4513 3876", red numbers on the light red ground and blue on the light
  blue ground the match tables use, winner bold, and the small check or cross for the
  site's prediction kept at the end. On a phone the same content takes two short lines,
  red over blue, as the phone match row does.
- **Also affects:** the mockup and pictures; the row's columns become Event, Progress,
  Latest result, Next.
- **Owner's question:** "Will all that info fit in the one line?"
- **Answer (estimated from the mockup's widths, not yet drawn):** only just at 1280 px,
  and not below it. On one line the result needs about 470 px: match name 60, six team
  numbers of up to five digits about 46 each, two scores about 34 each, the prediction
  mark about 56. With the other columns (event name and place about 340, progress 170,
  next 230, chevron and Follow 64) the row comes to about 1,275 px against 1,248 px of
  page width. A playoff name ("Playoff Match 11") adds about 45 px more, and a laptop
  window or tablet near 1,024 px has no chance.
- **Revised proposal (mine), replacing "one line on a computer":** stack the result red
  over blue inside the row at every width. The row is already two text lines tall (event
  name over place, 56 px), so a two-line result adds no height. Stacked, it needs about
  290 px: the match name at left, then red's three numbers and score over blue's three
  numbers and score, winner bold, the prediction mark at the right. That fits at 1,024 px
  as well, and it is the same drawing as the phone match row, so a reader learns one
  shape.

### F-27. Item 4: the row's latest result is one line showing the winning alliance (settles F-26)

- **Owner's words:** "I like it, but just not sure how it looks." Then: "Don't stack the
  result." "Maybe just show the winning alliance?" "The additional info is available in
  the expanded view."
- **Decided:** the row's latest result is one line: the match name, the winning alliance's
  three team numbers on that alliance's color, the score with the winner's first and in
  bold ("**208**–122"), and the check or cross for the site's prediction. The losing
  alliance's teams are not in the row; the open card has them. The stacked drawing
  proposed in F-26 is withdrawn.
- **Checked in the mockup (Thu 12-10):** it fits on one line at 1,280 px and at 1,024 px,
  and on a phone it fits the row's "Last" line; the phone page does not scroll sideways.
- **The mockup now shows F-25, F-26 and F-27 together:** no Rank 1 column, the one-line
  result, Top 8, the Webcast link beside the place under the event's name with its green
  dot, no foot line. Its heading reads "Events this week (44)", my stand-in for a heading
  that covers events being played and events about to start; the owner has not chosen the
  wording. With four cards open the page is 4,242 px tall at 1,280 px (4,602 before).
  Pictures `home-collapsible-desktop.png` and `home-collapsible-phone.png` are retaken;
  the all-closed and toggled pictures still show the earlier version.

### F-19. Item 4: figures to restate

- With F-14, F-17 and F-18 the spec's figures for the home page (13 KB a minute, under
  1 KB with one event) are replaced by measured sizes of the rows file and one card file,
  and by the cost of an unchanged re-read.

## For the owner's review of items 4 to 17

F-1 and F-4 set a rule for the whole round: no explanatory sentences on the page. Applying
it changed pages the owner has not reviewed yet. This section lists what was removed, so
each cut can be confirmed or reversed when its item is reviewed. The pictures in the spec
show the pages after the cuts.

### Text removed from pages

| Item | Page | Removed |
|---|---|---|
| 4 | Home, intro band | A rewritten EPA sentence ("…rates each team by the points it adds to its alliance's score. It drives every prediction on this page."). The band now carries the live site's own sentence, word for word |
| 4 | Home, preseason, under Top 10 projected teams | "Nobody has played a 2027 match yet. These are projections carried over from each team's past seasons, on the Normalized EPA scale where 1500 is an average team. Ratings in 2027 points start after the first week 1 matches." |
| 4 | Home, preseason, champions | "They won the Einstein finals 2-1 against 868, 2910 and 2046." (the champions' names stay) |
| 4 | Home, preseason, under last season's top 5 | "Top 5 by final 2026 EPA, in 2026 points." |
| 4 | Home, no events running | "No 2027 matches have been played, so EPA is shown as Normalized EPA, where 1500 is an average team." and "Matches, predictions and rankings appear here when the event starts." |
| 4 | Home, event card footer | "Quals 41 was played but its score is not posted yet." ("Last result: Quals 44." stays) |
| 4 | Home, busy week | "Last qualification match. Then alliance selection. Playoffs start about 12:30 PM." and "Quals 14 ended at 10:27 AM." ("Break until about 11:30 AM" stays) |
| 8 | Match page, under "EPA Change" | "How far this match moved each team's EPA. Playoff matches count one third as much as qualification matches." |
| 8 | Team page, offseason event | "Offseason: this event has its own EPA. Its EPA changes do not move the season EPA." |
| 10 | Records, under the tabs | "Record holders of the 2026 season. Open a record to see its top 10 and narrow it by week, region or the offseason." |
| 10 | Records, every board card | The one-line description of what the board measures (18 of them, for example "Highest alliance score without foul points from the other alliance. Each match counted once.") |
| 10 | Records, each board page | The one or two sentences under the board's name saying what it ranks and its rules, and the sentence after "Showing 10 of 30." |
| 12 | Playoff Matches tab, before the schedule | "Round 1 is set by the bracket: Alliance 1 plays Alliance 8, 4 plays 5, 2 plays 7, 3 plays 6. Times appear when the schedule is posted; later rounds appear as the bracket fills in." ("The playoff schedule is not posted yet." stays) |

All of this explanation moves to the help panels. The help text for the home page and the
record boards is not written yet; the spec's item 3 now lists what it must take in.

### Open points raised by applying the feedback

1. **Round headings on the Playoff Matches tab (item 12).** The spec gives each round
   heading a note: "Round 1 · Upper bracket · loser moves to the lower bracket", "Round 2 ·
   Lower bracket · loser is eliminated", "Finals · best of three". Whether the note counts
   as explanatory text is the owner's call. The two sets of pictures now differ, which
   shows both: the finished-page pictures (`final-event-playoffs-*`) have the short form
   "Round 1 · Upper bracket"; the item 12 pictures (`matches-playoff-tab-*`) keep the note.
   The spec's text still describes the note.
2. **NorCal and SoCal before 2026 (item 7, choice 7).** The recommended option adds a line
   under the empty table: "California became a district in 2026. For 2025 and earlier,
   choose California in the State filter." That is an explanatory sentence on the page. It
   is left as it was, for the owner to decide with choice 7.
3. **Records on a phone (item 10).** The Records page replaces its tabs with a drop-down
   board list on a phone. F-7 chose the scrolling tab row over a drop-down for tabbed
   pages. The Records design is left as it was; the owner may want the two to match.
4. **Home page: two sets of pictures differ slightly.** The spec uses the finished-page
   pictures (`final-home-*`), which keep "Last result: Quals 44." under an event card. The
   earlier home pictures (`home-*`, one of which the spec uses for the expanded row) drop
   that line and word the break note a little differently.
5. **Spelling in the builder's notes and the review records.** The spec, the help text and
   everything a visitor reads use US spelling. The design notes, implementer notes and the
   reviews of Tue 12-08 keep the British spelling they were written in.
6. **Two icons mockups are 6 pixels wider than a phone** (`icons/event-insights.html`,
   `icons/teams-table-page5.html`), from tooltip parts copied from the live site. It does
   not show in the pictures. The build must not copy it.

7. **Home page (item 4), settled by me when applying, for the owner to overrule:**
   - The heading is "Events this week (N)".
   - Four rows start open on a phone as on a computer; the list of other events then
     starts about four screens down.
   - When more than four events are followed, the first four start open and the rest are
     rows pinned to the top (the mockup does not draw this).
   - The two stamps of the Updated line are in the live file, not a file of their own.
   - "Nothing listed" keeps the first design's next-event card, with a Top 8; its picture
     still shows a Top 5.
   - The old in-season mockup states and their pictures (`final-home-one-*`,
     `final-home-busy-*`, `home-busy-expanded-phone`, `home-one-*`, `home-busy-*`) are no
     longer used by the spec and are left in the folder.
8. **Home page: the check that the design rests on.** Which Cloudflare feature hands the
   visitor's approximate place to the page on the mirror's plan is believed, not checked.
   The spec says what happens without it (no "nearest"; follows only).
9. **Choice 5 is new.** It was "where the home page data comes from" and is now "how often
   the mirror refreshes while events are being played", recommended every five minutes.

## Applied feedback (the record)

### F-1. All items: less explanatory text on screen

- **Owner's words:** "Generally speaking I'm looking for less explanatory text. If I look at
  your changes versus Statbotics as it is now, your changes are putting a lot more text on
  the screen and I don't want that. I think it deviates from the essence of what Statbotics
  looks like."
- **Change (my reading):** go through every mockup and every piece of on-screen wording in
  the spec, and cut text that explains or narrates. Keep what a visitor needs in order to
  act or to read the data. The measure is the site as it is now: a changed page should not
  carry noticeably more prose than the page it replaces. This applies to notices, empty
  states, captions, subtitles and lead-in sentences.
- **Scope, settled by the owner:** the text inside the help panels stays as written. F-1
  covers only text shown on the page itself. ("Text inside help panels I don't mean to
  change but just text on the page.")

### F-2. Item 1: shorten the "Alliance selection is next" notice

- **Owner's words:** "you don't need to say 'the last was Quals 120' and also drop 'with each
  alliances...'. This is just words for the sake of having words."
- **Change:** in the notice shown on the Alliances tab before alliances are posted, remove
  "the last was Quals 120" and remove "with each alliance's EPA and its predicted chance to
  win the event".
- **Resulting text (my reading):** "**Alliance selection is next.** Qualification matches
  are over. The eight alliances appear here a few minutes after The Blue Alliance posts
  them. Reload the page to check." Following F-1, this could be cut further; the owner
  asked only for the two removals.
- **Also affects:** the mockup and its picture for this state, and any other state notice
  in item 1 written in the same pattern.

### F-3. Item 1: the Israeli offseason recording may not represent an official event

- **Owner's words:** "It seems possible that the Israeli offseason event had different
  behavior than a real district event. This will be something that we need to test once we
  have real events during the season that are run through the main FIRST FMS."
- **Change:** in item 1 and in "What is not known", state that the recorded behaviour of
  The Blue Alliance during alliance selection comes from one offseason event, and that an
  official event run through the FIRST field management system may behave differently
  (for example, alliances may arrive pick by pick). Mark the behaviour as believed, not
  seen, for official events.
- **Change:** add a calibration run to the round: record The Blue Alliance's alliances,
  matches and rankings answers through alliance selection at the first official events of
  the 2027 season, compare with the offseason recording, and correct the fake and item 1's
  design if they differ.
- **Effect on C-1, confirmed by the owner:** the design of item 1 holds under both
  behaviours: alliances arriving one pick at a time, and alliances arriving all at once.
  C-1's rewording says that, and does not replace one unproven claim with another. (The
  owner's words were "yes I don't want you to work however the alliances arrive, a pick at
  a time or all at once"; I read "don't" as a slip for "do", since it follows "yes".)

### F-4. Item 1: drop the "Win Event" explanation line above the alliances table

- **Owner's words:** "Drop this text. This is similar to the match page and the team pages
  and it doesn't say anything about the win predictions."
- **The text:** "Win Event: each alliance's chance to win the playoffs, from the same EPA
  predictions as every match, played through the whole bracket. EPA is each team's rating
  after qualifications."
- **Change:** remove the line from the Alliances tab. The table stands without a lead-in,
  as the match page and the team pages show win predictions without one.
- **Also affects:** the mockup and its picture for this state. The explanation can stay in
  the help panel for the tab (F-1 leaves help panel text alone).
- **Pattern, confirmed by the owner:** no explanatory sentences are added anywhere in the
  round. ("Don't add any explanatory sentences since the existing screens that were created
  by the original authors at Statbotics don't have that.") The same cut applies to like
  lines in every other item.

### F-5. Item 1: drop the Einstein notice

- **Owner's words:** "drop this text"
- **The text:** "**Einstein is played by the eight division winners.** Three divisions have
  finished. Each division's alliance appears here when its finals end. The bracket and
  predictions appear when all eight are known."
- **Change:** remove the whole notice from the Einstein (championship finals) state of the
  Alliances tab. The tab shows the division alliances known so far and nothing else.
- **Also affects:** the mockup and its picture for this state.
- **Open point (my reading):** with the notice gone, the spec still has to say what the
  tab shows before any division has finished. I will propose the plainest answer when
  applying (the table with no rows yet, or the tab hidden until the first alliance is
  known) and put it to the owner as a choice in the spec.

### F-6. Item 1: dashes for some teams' EPA in the Einstein alliances table (question)

- **Owner's words:** "Why do some teams not show EPA? For example pick 2 EPA in Archimedes
  or pick 3 EPA in Curie?"
- **Answer:** each Einstein alliance has four teams and three play in a match. The mirror
  keeps an EPA for a team at an event only if the team played a match there. Team 3006
  (Archimedes) and team 1714 (Curie) played no Einstein match, so the mirror has no
  Einstein record for them: it holds 24 team records at 2026cmptx for 32 alliance members
  (checked against the mirror's API on Thu 12-10). The table as designed shows a dash for
  those eight teams, and Total EPA sums the three that played.
- **Owner's objection:** "I don't think that makes sense because different matches might
  have different teams on the alliance."
- **Corrected answer:** the owner is right that an alliance may field a different three in
  each match, so "the fourth robot does not play" is not a rule. What the data shows for
  2026: 24 team records over eight alliances, and each alliance needs at least three, so
  every alliance fielded the same three teams in all its Einstein matches. A dash means
  "this team was never fielded at this event", not "this is the fourth robot". In a year
  when an alliance rotates, all four cells fill.
- **Second correction:** I said Total EPA sums the three that played. The site as built
  computes captain + pick 1 + the higher of pick 2 and pick 3, counting a team with no
  record as 0 (`alliances.tsx`). The two agree for 2026 and differ when all four played.
- **Change to the spec:** item 1 and the implementation note
  ([matches-implementation.md](../notes/matches-implementation.md)) both say "at Einstein
  the fourth did not play"; reword to the corrected answer, and state the Total EPA rule
  as the site computes it.
- **Owner's decision:** "That detail should be in the help panel for the screen."
- **Change:** add to the Alliances tab's help panel in
  [help-content.md](../notes/help-content.md), in the panel's own plain style: a dash in an
  EPA column means the team was not fielded in any match at this event; and Total EPA is
  the captain, pick 1, and the higher of pick 2 and pick 3. Nothing is added to the page
  itself (F-1, F-4).
- **Still open, no change requested:** whether a team never fielded at the event shows a
  dash (as designed and as the site does now, where it shows 0) or its EPA from its
  division. The owner has not asked for this.

### F-7. All tabbed pages: the tab row is too wide for a phone (question)

- **Owner's words:** "the tabs are much wider than can be shown on a phone. Does it make
  sense for us to adopt a hamburger menu or other UI idiom to switch between tabs when the
  screen is too narrow on a phone? I wouldn't really want to do it on desktop because
  hamburger menus aren't very common on desktop apps so I'm not quite sure what the best
  approach is here."
- **What the site does today:** every tab is a fixed 128 px wide, in one row that scrolls
  sideways with its scrollbar hidden (`pagesContent/shared/tabs.tsx`). A 390 px phone shows
  three tabs and gives no sign that more exist. An event page has up to eight.
- **Options:**
  1. **A scrolling tab row that shows it scrolls.** Tabs take the width of their words, so
     four or five fit; the row fades out at the edge where more tabs are cut off; the
     selected tab scrolls into view. Desktop is unchanged. Same idiom on both screen sizes.
  2. **A drop-down on phones.** Below a set width the row becomes one control naming the
     current tab; a tap lists all tabs. Every tab is one list away, but the other tabs are
     hidden until tapped and a switch takes two taps. Desktop keeps the row.
  3. **A hamburger menu.** Not recommended: the hamburger already means site navigation in
     the top bar, and a second one for page tabs would be read as the same thing.
- **My recommendation:** option 1. It is the smallest change, keeps the page looking like
  Statbotics, and is what phone users already know from other apps' tab rows.
- **Owner's decision:** option 1. "Let's go with the recommendation for now. I might do
  something different in the future if we look into making Statbotics work better on the
  phone."
- **Change when applying:** add the scrolling tab row to the spec as a settled part of the
  round, applying to every tabbed page, with one phone mockup. It is not a choice. Record
  in "Settled decisions" that a fuller phone design may replace it later.

### F-8. Item 2: the API page says nothing specific about caching or update frequency

- **Owner's words:** "This looks mostly good but don't be specific about how the data is
  fetched in terms of caching and how frequently you update it."
- **Change:** on the API page, remove the figures and mechanics in the "How long can I
  cache?" answer: "checked against TBA once an hour", "at most every five minutes during
  events", "the previous season keeps refreshing until Mon 12-28", and the four rules built
  on those figures. Remove any other statement of how or how often the mirror fetches.
- **What remains (my reading):** general conduct that does not commit the mirror to a
  schedule: use the event-wide requests, keep a copy of what you fetched, accept compressed
  answers, name your app. Whether the "How long can I cache?" question stays at all with a
  general answer ("older seasons do not change; keep what you fetched") or goes entirely is
  for the owner; I would drop the question and fold the one general sentence into "How do
  I behave?".

### F-9. Item 2: apps written before June 2026 should not need the EPA mean-and-spread change

- **Owner's words:** "Can we change [the migration text] so that apps written before June
  26 don't need to make the change about the EPA mean and spread. I have some people that
  have already made the change but on the whole it seems like that's an unnecessary
  change."
- **What I found (Thu 12-10):** the change is not the mirror's. The original author made it
  in the original code on Thu 2026-06-11 (commit 169330e, "2026 offseason updates"), and
  the original API, which still answers, returns the same shape as the mirror:
  `epa.total_points` is a number. Before that commit it was `{mean, sd}` and there was an
  `epa.conf` field holding a 95% range. The same commit removed the spread from the model:
  the mirror no longer computes `sd` or the range for teams.
- **So the request needs a change to the API, not only to the page's wording.** One field
  cannot be both a number and a `{mean, sd}` object. Options:
  1. **Leave the API as it is.** The mirror matches the original API as it answers today.
     Apps written before June 2026 make the change; apps written since, and the people who
     already changed, need nothing. The page states the difference.
  2. **A second address that answers in the old shape.** Every app must change its address
     to reach the mirror anyway, so an old app would pick the old-shape address and change
     nothing else. `mean` is the current number. `sd` and `conf` are no longer computed, so
     they would be absent or empty unless the spread calculation is restored, which is a
     change to the rating code. The mirror then keeps two shapes for as long as it runs.
  3. **Change the main address back to the old shape.** Breaks the people who already
     changed and any app written against the original API since June 2026.
- **My recommendation:** option 1, on the ground that the mirror should answer as the
  original does and should not grow a second API to keep. Option 2 is workable if the owner
  knows of old apps worth sparing; it then needs a decision on `sd` and `conf`.
- **Not known:** how many apps written before June 2026 are still in use, and whether any
  of them reads `sd` or `conf` and not only `mean`.
- **Owner's decision:** option 1. "I think leave the API as it is. I'm guessing most people
  haven't adopted the change but I think just be clear about it."
- **Change when applying:** the API stays as it is; no choice is added to the spec. On the
  API page, make the migration answer plain and prominent, since most old apps are expected
  to hit it: say that the original API changed in June 2026, that `epa.total_points` is now
  a number where it was `{mean, sd}`, that `epa.conf` is gone, and show the one-line fix
  (read `total_points` where the app read `total_points.mean`). State that the mirror
  answers exactly as the original API does today.

### F-10. Choice 1 (item 2): GitHub issues, and they are the preferred contact

- **Owner's words:** "Yes open GitHub issues and make that the preferred way to reach out."
- **Decision:** choice 1 is settled as recommended: switch on GitHub issues for
  chondl/statbotics and link them from the site.
- **Change:** move choice 1 from "Decisions needed from you" to "Settled decisions". On the
  API page, and anywhere else the round names a contact, GitHub issues is the first and
  preferred way to reach the mirror's maintainers.
- **Action outside the spec:** issues are switched off on chondl/statbotics today (checked
  Thu 12-10). Switching them on is a repository setting. I read the owner's "yes" as the
  go-ahead for it, but hold it with the rest of this feedback until told to apply; the
  link on the site ships with the round, so nothing points at issues before then.
- **Not settled by this feedback:** whether a second contact is listed after issues, and
  which. As written the spec lists none; I will leave it at issues only.

### F-11. Outside this round: the repository will move to the 6238 organization, and the branches will be restructured

- **Owner's words:** "We are going to probably want to move the mirror from
  chondl/statbotics to the 6238 organization at github, but not as part of this set of
  changes. We'll also probably want to restructure the branches so it's a much more typical
  main branch with PRs coming off of it (since the odds of us applying these changes
  upstream a piece at a time are basically zero, since we've made so many changes)."
- **Change to the spec:** none to the round's scope. Add one line to "Settled decisions"
  saying both are planned and are not part of this round.
- **Effect on this round (my reading):** the round writes the repository's address in a
  few places: the GitHub issues link (F-10), the API page's source link, and the "changes"
  list. GitHub redirects links to a moved repository, so they keep working, but the site
  should hold the repository address in one place so the move is a one-line change. The
  round should also add nothing that depends on the branch names `cph-staging` or
  `cph-master` beyond what the deploy already uses.

### F-12. Item 3 (help): icon only, no transition, US spelling

- **Owner's words:** "Let's drop the word 'help' here. Let's just have the blue icon with
  the question mark. It's a pretty well-known idiom and I don't think we need the word
  'help.' The help panel doesn't need to slide in. It can just appear and disappear. We
  don't need a transition. Use USA spelling for 'Colors'. I've skimmed the help-content.md
  file and overall the voice seems pretty solid."
- **Change 1:** the help control is the blue question-mark icon alone, with no word beside
  it, on desktop and phone. (My addition: the icon keeps "Help" as its name for screen
  readers and as its hover text, which puts no word on the screen.)
- **Change 2:** the help panel appears and disappears at once. Remove the slide-in and any
  other transition from the design and the mockups.
- **Change 3:** US spelling in everything a visitor reads: "Colors", not "Colours". Check
  the help panels in [help-content.md](../notes/help-content.md), every label in the
  mockups, and the wording quoted in the spec for other British spellings ("colour",
  "favourite", "centre", "normalise" and the like) and change them all. (My reading: this
  covers the site's text. The spec's own prose is written for the owner; I will move it to
  US spelling too unless told otherwise, so one spelling runs through the set.)
- **No change:** the voice of the help panels is approved as it stands.
- **Also affects:** every picture that shows the help control or an open panel.

## Corrections of my own (applied with the above)

### C-1. Item 1: "pick by pick" wording contradicts the recorded evidence

- **Where:** the Summary row for item 1 and the state table row in item 1.
- **What is wrong:** both say alliances fill in "pick by pick". The recording at the FIRST
  Israel Off Season (Tue 12-08) showed The Blue Alliance holding one captain for 55 minutes
  and then all eight complete alliances at once. The body paragraph of item 1 already says
  this.
- **Change:** reword both lines to say the tabs show whatever alliances The Blue Alliance
  has published, without claiming pick-by-pick updates.
