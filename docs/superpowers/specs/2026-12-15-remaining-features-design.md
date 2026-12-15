# Remaining features: robot photo, Teams rows, Events order, Records, leftovers

Written Tue 2026-12-15 (Pacific). This is the whole design at the level needed to approve
it. The build works from one longer file, which you do not need to read:
[the details](2026-12-15-remaining-features-design-details.md).

## What this work does

Four changes to the mirror (the site at statbotics.popcornpenguins.com), and nine smaller
leftovers:

1. **Robot photo.** A team's season page no longer moves when the robot photo arrives.
2. **Teams rows.** The Teams page shows 50 teams at first, where it shows 10 as of
   Tue 12-15.
3. **Events order.** The Events page puts the events you follow and the events near you
   first, by the home page's rule.
4. **Records.** The record leaderboards designed in community round 1 (item 10) and
   deferred on Thu 12-10 are built: a Records page with 18 boards.

5. **Smaller leftovers.** Nine small faults that the December work's own reports name as
   left open.

Items 1 to 3 and 5 are small. Item 4 is larger than all the others together.

Terms used throughout. A **followed team** and a **followed event** are the ones a reader
marked with the Follow button; the browser keeps them, and followed events are kept for
the current season only. The **reader's place** is the city of the Cloudflare data center
that serves the reader, which the home page already uses. A **prepared file** is a data
file the pipeline writes to Cloudflare's storage for pages to read. A **board** is one
record leaderboard; boards sit in three **board groups**.

## What you need to do

1. **Approve this design.** Approval decides the two open choices under
   [Choices for you](#choices-for-you) and the three degradations under
   [Degradations you are deciding to keep](#degradations-you-are-deciding-to-keep).

Nothing else. No new account, secret or paid service is involved. The agent that runs the
build does the deploys, the one rebuild of past seasons that Records needs, and the checks.

## When it is built

**The build starts after the no-fallbacks work has made its third deploy.** That work owns
every file under `frontend/` and most of the pipeline's files through its three deploys, so
building this beside it would put two sessions in the same files. Until then this work
changes only its own documents, on its own branch (`spec/remaining-features`) in its own
worktree. The build is then done under the rules no-fallbacks adds: the fallback rule, the
allowed-fallbacks list and the review question.

The five items do not depend on one another and can go out in separate deploys.

## 1. Robot photo

**As built.** The photo's address comes from The Blue Alliance after the page is drawn.
Until it arrives the text takes the full width. When it arrives, a 300 by 250 box appears
at the right on a wide screen and the text and the rank boxes shift left; on a phone the
box appears under the rank boxes and pushes the match list down 250 pixels.

**The design.**

- **On a wide screen** (1024 pixels or wider, where the photo sits beside the text as of
  Tue 12-15) the 300 by 250 box is always part of the layout, from the first draw. The
  photo is drawn into it when it arrives, scaled to fit, never cropped. Nothing moves.
- **On a narrower screen** the photo is not near the top at all. It is shown at the end of
  the Overview tab, after the last event's matches. Nothing sits below it but the footer,
  so its arrival moves nothing a reader is looking at.
- **A team with no photo** keeps the box on a wide screen, empty and white, with no border
  and no placeholder picture. On a narrower screen nothing is shown.

**What it costs.** On a wide screen every team's text column is 332 pixels narrower than
the full width, whether or not the team has a photo. The share of teams with a photo is
not known.

## 2. Teams rows

The Teams page's tables show 50 rows a page at first. The Rows / Page menu keeps its four
sizes (10, 25, 50, 100) and a reader's choice holds for the visit, as it does now. The
event page's team tables already start at 50.

The page's first download does not change: the default view reads the season's top-100
file, which holds two pages of 50. The page is about five times as tall on first draw, on
a phone as well.

## 3. Events order

**As built.** The Events page has a Summary tab of event cards in three event groups:
Ongoing (events playing matches first, then the strongest field), Upcoming (soonest first)
and Completed (most recent first). Each event group shows up to 50 cards. Followed teams,
followed events and the reader's place play no part.

**The design.** Within each event group, after the filters are applied:

| Event group | Order |
|---|---|
| Ongoing | 1. events a followed team is registered at; 2. followed events; 3. every other event, nearest to the reader's place first |
| Upcoming, Completed | 1. events a followed team is registered at; 2. followed events; 3. the 8 nearest other events, nearest first; 4. every other event in date order, as built |

- Inside steps 1 and 2 the events keep the event group's order as built.
- An event whose coordinates are not known is never one of the nearest; in Ongoing it
  comes after the events that have coordinates.
- A card placed by step 1 or 2 carries the word "Following"; a card placed by distance
  carries "Near you". Without the words the order would look arbitrary where the dates
  start again.
- A reader with no follows and no known place sees exactly the order as built.
- The Table tab keeps its own column sorting and is not changed.
- Followed teams work in every season. Followed events exist for the current season only.
- "Near you" works for 2026 and later. The mirror holds event coordinates from 2026 on, so
  an earlier season orders by follows and then as built.

**Nothing moves after the first draw.** The page works out the order once, when the events
file and the reader's place are both known, as the home page does.

**Speed.** You asked that speed stay the same or get better. The design holds to this:

- A reader who follows no team downloads the same files as now. The events file grows by
  two numbers an event (its coordinates).
- A reader who follows a team downloads one more prepared file, the season's list of teams
  at each event: about 30 KB for 2026 by estimate, read at the same moment as the events
  file, not after it.
- The reader's place takes two small requests to the site's own address, started with the
  events file. On the home page they finish before the data file does; this has not been
  measured on the Events page.
- The build measures the Events page with the page-load harness before and after, for a
  reader with and without follows. A time to content slower than before, beyond the
  spread between runs, is a defect the build fixes before it ships.

## 4. Records

The full rules of every board are in
[the Records design note](2026-12-07-community-round-1/notes/records.md), written and
checked against real 2026 results on Tue 12-08. This section is what you approve; the
note is what the build follows.

**As built.** Six record boards, all about single matches, are stacked in the Noteworthy
tab of the Matches page. The 2026 tab downloads 166 KB.

**The design.** A **Records** page, linked in the header between Matches and Misc and in
the phone menu, with 18 boards:

| Board group | Boards |
|---|---|
| Match records | Highest scores, Highest combined scores, Highest losing scores, Highest auto scores, Highest teleop scores, Highest endgame scores (the six that exist), Biggest upsets, Biggest blowouts, Closest playoff finishes |
| Team records | Best records, Win rate against expectation, Win streaks, Most matches played, EPA leaders |
| Event and region records | Most unpredictable events, Best team of each region, Strongest countries, Districts against regionals |

- **Opening Records shows the All records view:** one card per board, naming the board and
  its record holder with the value in a green box. Tapping a card opens the board.

  | Desktop | Phone |
  |---|---|
  | ![](2026-12-07-community-round-1/images/final-records-entry-desktop.png) | <img src="2026-12-07-community-round-1/images/final-records-entry-phone.png" width="300"> |

- **Moving between boards.** On a computer four tabs sit under the title (All records and
  the three board groups) with a row of board buttons under a board group's tab. On a
  phone one drop-down list replaces them.
- **A board** shows 10 rows and a Show More button that grows it to 30, with a line such
  as "Showing 10 of 30." Its rules are in its help panel, not on the page.

  | Desktop | Phone |
  |---|---|
  | ![](2026-12-07-community-round-1/images/final-records-upsets-desktop.png) | <img src="2026-12-07-community-round-1/images/final-records-upsets-phone.png" width="300"> |

  *Biggest upsets, 2026. On a phone each record is one block, and nothing scrolls sideways.*

- **Every board has its own address** that keeps the year, week and region, such as
  `statbotics.popcornpenguins.com/records/biggest-upsets?year=2026&week=3`, so a shared
  link opens what the sender saw.
- **Filters.** Week, Country, State, District and Comp Level, as on the Noteworthy tab; a
  filter that does not apply to the open board is hidden. On match and event boards a
  region is where the event was held; on team boards it is the team's home. Offseason
  matches count only when Week is set to Offseason.
- **Left out of three boards.** A match with a disqualified team is left out of Biggest
  upsets, Biggest blowouts and Closest playoff finishes: a disqualified alliance scores
  nothing, and its loss says nothing about the prediction.

**What a reader meets at the edges.**

| Situation | What the page shows |
|---|---|
| A season with no matches played | "No matches played yet in 2027" on cards and boards |
| A team board whose 12-match minimum no team has reached | A line saying so |
| A narrow filter with fewer than 10 rows | The rows there are, and no Show More |
| A win streak still going | The word "running" on its row |
| A season before 2016 | Score boards use full scores; the auto, teleop and endgame boards are not offered |
| A board's file cannot be read | The status line the site already uses: "Could not load this page's data" |

**Where the data comes from.** Every board in its default view, the All records view, and
team and event boards narrowed by region read prepared files only. Four kinds of prepared
file are involved: the Noteworthy file, which gains the three new match boards and loses
the fields no board shows; a team records file per season; a first-rows file per season
for the All records view, believed under 3 KB; and, if you choose All time, one team
records file across all seasons.

**A match board with a week, region or Comp Level chosen asks the mirror's server,** as
the filtered Noteworthy tab does. This is the same one of the two exceptions to the
static-files rule, under its new name; the list of exceptions stays at two.

**Past seasons.** Each season from 2002 to 2026 gets its files in one rebuild of past
seasons, which the build agent runs. Until a season has them its boards would show the
status line, so the rebuild is finished and checked before the Records link is deployed.

### Choices for you

#### Choice 1: What happens to the Noteworthy tab

**What it is.** The six Noteworthy boards become the first six Match records either way.
The choice is whether the tab also stays on the Matches page.

**As built.** The Matches page has an Upcoming tab, for the current season only, and the
Noteworthy tab. For a past season Noteworthy is its only tab. On a phone each Noteworthy
table is wider than the screen and scrolls sideways.

**Options.**

- **Move** (recommended). The Noteworthy tab leaves the Matches page. An old link to it
  opens the Highest scores board with the same year and filters. The Matches page for a
  past season, which would have no tab left, opens Match records for that year. A reader
  finds every record in one place with one look.
- **Keep both.** Nothing existing moves. The same six boards then live in two places with
  two looks, and the Noteworthy tab keeps scrolling sideways on a phone.

**Recommendation.** Move.

**Not known.** How many outside links point at the Noteworthy tab. Under Move they still
work.

#### Choice 2: All time on three boards

**What it is.** An All time entry at the top of the year list on Best records, Win streaks
and Most matches played, ranking whole team histories since 2002; a win streak may run
from one season into the next. The other 15 boards rank numbers that differ from game to
game and never offer it.

**As built.** No board covers more than one season.

**Options.**

- **Include All time** (recommended). A reader who opens it downloads one file, about
  150 KB by estimate. The pipeline recomputes the current season's part of it when results
  change; past seasons' parts never change.
- **Leave it out.** Every board is season by season, and the year list has no All time
  entry.

**Recommendation.** Include it. Lifetime boards are what people praised on another site,
and the mirror holds the data.

**Not known.** The file's size and the time to compute it are estimates; neither has been
measured.

## 5. Smaller leftovers from the December work

The build reports and designs of community round 1, display fixes, page-load performance
and intent reads name these as left open. Each was found in a document, and two were
confirmed in the code; the build's first step for each is to confirm it is still open and
to find its cause, under the fallback rule, before changing anything.

| # | What a visitor sees as of Tue 12-15 | After |
|---|---|---|
| 5.1 | On the Teams page's Breakdown tab for 2026, the Total Fuel, Teleop Fuel and Total Tower columns have no color | Colored by percentile, like the other columns |
| 5.2 | An event of the previous season that is being played after the rollover (the FIRST Israel Off Season in December) is missing from the Events page and the Matches page unless the reader picks 2026 | It is in the Ongoing event group, and its matches are on the Upcoming tab, while it is being played |
| 5.3 | Ten finished 2026 offseason events read "Ongoing" and show a live icon; two 2026 events read "Upcoming" nine months after their dates | An event whose dates have passed never reads "Ongoing" or "Upcoming" |
| 5.4 | Eleven 2026 offseason events have no coordinates because their city is misspelled or not found, so they are never "nearest" on the home page | Each has coordinates, from a corrected city |
| 5.5 | The home page's card for a week with nothing listed says how many events that week has only before the season's first event | The line is there all season |
| 5.6 | In match tables from 2025 on, a four-digit score overlaps the edge of its cell by about 4 pixels at widths near 800 pixels, and a playoff row with three five-digit team numbers touches its neighbour | Neither overlaps or touches at any width |
| 5.7 | A team with no matches shows the tab row until its data arrives; then the row goes and the contents jump up | Nothing moves when the data arrives |
| 5.8 | The page of a listed team with no season yet (89 teams, most of them 2027 rookies) says "Team not found" | The page shows the team's number, name and home, and the line "Team 11234 has not played a match yet." |
| 5.9 | On the home page a week's line of event types ("13 district, 9 regional, 1 district championship") can wrap to two lines | It stays on one line |

Two of these carry more than their line suggests:

- **5.2 must not slow the Events page.** A reader downloads nothing more than now in any
  week when no event of the previous season is being played.
- **5.3 will come back** for 2027's offseason events unless its cause is fixed, so the fix
  is in what the pipeline writes, and a data check names any event that breaks the rule.

**Left out, and why.**

- *Help text that is live but that you have not approved* (the home page's two panels, the
  box at the top of the EPA blog post, five changed panels). Nothing to build; it waits
  for your reading.
- *The simulation before an event uses end-of-event ranking-point strengths.* A change to
  the model, not a small fix.
- *The robot photo is fetched from The Blue Alliance by the browser, with a key in the
  site's code.* It stays so under item 1.
- *NorCal and SoCal go blank on team rows for about a minute during a full rebuild of the
  current season*, and the *deploy tooling's loose ends*. Both are in files the
  no-fallbacks work is changing; they are raised with that work.
- *The spacing of the home page's in-season list.* It cannot be seen with real data before
  Sun 2027-02-28.
- *Two limits of intent reads* (no head start for a team link without a season; Safari and
  Firefox ignore the reader's data-saving setting). No visitor sees either as a fault.

## Degradations you are deciding to keep

Under the fallback rule a degradation, keeping on in a reduced way when something is
missing, is your decision. This design has three:

- **The reader's place cannot be found** (the lookup is blocked or fails). The Events page
  orders by follows and dates only, with no "Near you" cards. The home page already keeps
  the same degradation.
- **The Blue Alliance does not answer the photo request, or the team has no photo.** The
  box stays empty on a wide screen and nothing is shown on a narrower one. A robot photo
  is decoration, and the page cannot tell an ad blocker from a team without a photo.
- **The browser blocks storage.** Follows last for the visit only, so the Events page has
  nothing to put first on the next visit. The site already keeps this one.

A missing prepared file is not a degradation: the page shows the status line and the ship
check fails.

## Risks and unknowns

- **A filtered match board can be slow during an event weekend.** The mirror's server
  shares one process with the refresh; on Mon 12-07 and Tue 12-08 it answered in about
  half a second when idle and in 30 to 75 seconds in the middle of a refresh. Week-by-week
  views of match boards are a common use, so readers will meet this.
- **Predictions are recomputed, not stored at match time.** Biggest upsets and Win rate
  against expectation use the chance the mirror computes now for each match. It is
  believed equal to what the site showed live, except where a later correction to an
  earlier result changed a team's rating.
- **Disqualification lists come from The Blue Alliance.** They were seen filled for three
  2026 matches; that every event fills them is believed. If one does not, a match with a
  disqualified alliance scoring nothing could lead Biggest upsets.
- **An event without coordinates is never "Near you".** The one event listed on the home
  page on Tue 12-15, in Tel Aviv, has none. The build counts how many of a season's events
  lack them and reports the figure; a large share would make step 3 of the order unfair to
  those events.
- **The 30 KB, 3 KB and 150 KB file sizes are estimates.** The build measures each.

## Differences from the code as built

| Area | As built | Under this design |
|---|---|---|
| Team season page | The photo box exists only once a photo has arrived | The box is always in the wide layout; on a narrower screen the photo is after the matches |
| Teams page | Tables start at 10 rows | Tables start at 50 rows |
| Events page, Summary tab | Order by state of play, strength and date | Follows and distance first, per the table in section 3; cards carry "Following" or "Near you" |
| Events file | No coordinates | Each event's coordinates |
| Prepared files | No list of teams at each event of a season; no record files | The four new kinds in [the details](2026-12-15-remaining-features-design-details.md#new-entities-and-identifiers) |
| Noteworthy file | Six boards, full match records | Nine boards, only the fields a board shows |
| Header and phone menu | No Records link | Records, between Matches and Misc |
| Matches page | Upcoming and Noteworthy tabs | Under Choice 1's Move: Upcoming only |
| Root `CLAUDE.md`, the static-files rule | Names "the filtered Noteworthy tab" as an exception | Under Move: names "a filtered match board on the Records page" |
