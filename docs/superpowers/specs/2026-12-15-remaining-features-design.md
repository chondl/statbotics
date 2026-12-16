# Remaining features: robot photo, Teams rows, Events order, Records, leftovers

Written Tue 2026-12-15 (Pacific). This is the whole design at the level needed to approve
it. The build works from one longer file, which you do not need to read:
[the details](2026-12-15-remaining-features-design-details.md).

## What this work does

Six changes to the mirror (the site at statbotics.popcornpenguins.com):

1. **Robot photo.** A team's season page no longer moves when the robot photo arrives.
2. **Teams rows.** The Teams page shows 50 teams at first, where it shows 10 as of
   Tue 12-15.
3. **Events order.** The Events page puts the events you follow and the events near you
   first.
4. **Records.** The record leaderboards designed in community round 1 (item 10) and
   deferred on Thu 12-10 are built: a Records page with 19 boards: the 18 of
   that design and one new one, Most improved teams.
5. **Smaller leftovers.** Eight small faults that the December work's own reports name as
   left open.

6. **Head starts.** The pages reached from the header open faster on a visitor's second
   page view, because their small files are downloaded while the visitor reads the first.

Items 1, 2, 3, 5 and 6 are small. Item 4 is larger than all the others together.

Terms used throughout. A **followed team** and a **followed event** are the ones a reader
marked with the Follow button; the browser keeps them, and followed events are kept for
the current season only. The **reader's place** is the city of the Cloudflare data center
that serves the reader, which the home page already uses. A **prepared file** is a data
file the pipeline writes to Cloudflare's storage for pages to read. A **board** is one
record leaderboard; boards sit in three **board groups**. The **record files** are the
small prepared files, new with this work, that the Records page reads (section 4). An
**event group** is one of the Events page's three lists: Ongoing, Upcoming, Completed.

The **static-files rule** says a page reads only files that Cloudflare serves; it names two
exceptions that ask the mirror's server, the filtered Noteworthy and Upcoming Matches tabs.
The **no-fallbacks work** is the separate project, designed on Fri 12-11, that removes code
which hides a failure and adds three things every later build works under: the **fallback
rule** (when something expected is absent, find out why and fix what writes it; keeping on
in a reduced way, a **degradation**, is your decision), the **allowed-fallbacks list**
(every degradation the code keeps, its size held by a test) and the **review question**
(does each change fix a cause or hide a symptom). It also names the two requests a page may make to an outside
service: error reports to Sentry, and a team's robot photo from The Blue Alliance.

## What you need to do

1. **Approve this design.** Approval keeps the four degradations under
   [Degradations you are deciding to keep](#degradations-you-are-deciding-to-keep), and
   confirms one change to the no-fallbacks design: the list of each team's events is kept
   ([When it is built](#when-it-is-built)).

Nothing else. No new account, secret or paid service is involved. The agent that runs the
build does the deploys, the filling of past seasons' record files and Events order files,
and the checks.

## When it is built

**The build does not wait for the no-fallbacks work to finish.** That work's third deploy is
not scheduled and nothing of it is built. What the two efforts must avoid is editing the
same files at the same moment and deploying at the same moment. The session doing the
no-fallbacks work agreed the following on Tue 12-15:

- **Files.** It is making two more small releases, which change the site's core reading
  code and the three instruction files. This work leaves the files it named alone until
  it says each release has merged. Items 1 and 2, most of the leftovers, and the Records
  pipeline and pages (new files) do not touch them and can start at once; the Events
  order, the removal of the Noteworthy tab and the head starts do, and follow those two
  releases.
- **Deploys.** Nothing stops two sessions deploying at once, so they take turns by
  message: one announces a merge, waits for the other's "clear", and reports when its
  deploy has finished.
- **The list of each team's events.** The no-fallbacks design deletes this file because no
  page read it. The Events order reads it, so it is kept, and the no-fallbacks work has
  put its deletion on hold. **This changes the no-fallbacks design you approved**
  (its requirement F3.3); approving this design confirms the change.

The build works under the fallback rule, the allowed-fallbacks list and the review
question, and under what the no-fallbacks releases have added since for any new page or
file; those are listed in the details.

The six items can go out in separate deploys, with one order to keep: leftover 5.3
(event coordinates) goes out before or with item 3.

## 1. Robot photo

**As built.** The photo's address comes from The Blue Alliance after the page is drawn.
Until it arrives the text takes the full width. When it arrives, a 300 by 250 box appears
at the right on a wide screen and the text and the rank boxes shift left; on a phone the
box appears under the rank boxes and pushes the offseason lines and the match list down
250 pixels.

**The design.**

- **On a wide screen** (1024 pixels or wider) the 300 by 250 box is always part of the
  layout, beside the text, from the first draw. The photo is drawn into it when it
  arrives, scaled to fit, never cropped. Nothing moves.
- **On a narrower screen** the photo is not near the top at all. It is shown at the end of
  the Overview tab, after the last event's matches, once those matches are drawn. Nothing
  sits below it but the footer, so its arrival moves nothing a reader is looking at.
- **A team with no photo** keeps the box on a wide screen, empty and white, with no border
  and no placeholder picture. On a narrower screen nothing is shown. The same holds when
  the photo's address is known but the picture itself will not load.

**What it costs.** On a wide screen every team's text column is 332 pixels narrower than
the full width (the 300-pixel box and its 32-pixel margin), whether or not the team has a photo. The share of teams with a photo is
not known.

**Where the photo's address comes from does not change.** The browser asks The Blue
Alliance for it, as built, which the static-files rule allows by name. The pipeline, the
team files and the match page's Team Photos are not touched.

## 2. Teams rows

The Teams page's two paged tables (Insights and Breakdown) show 50 rows a page at first.
The Rows / Page menu keeps its four sizes (10, 25, 50, 100), and a reader's choice holds
while the page stays open, as it does now. The event page's team tables already start at
50.

The page's first download does not change: the default view reads the season's top-100
file, which holds two pages of 50. The page is about five times as tall on first draw, on
a phone as well.

## 3. Events order

**As built.** The Events page has a Summary tab of event cards in three event groups:
Ongoing (events playing matches first, then the strongest field), Upcoming (soonest first)
and Completed (most recent first). Each event group shows up to 50 cards. Followed teams,
followed events and the reader's place play no part.

**The design.** For every season, within each event group, after the filters are
applied:

| Event group | Order |
|---|---|
| Ongoing, Upcoming, Completed | 1. events a followed team is registered at; 2. followed events; 3. the nearest 8 other events within 500 miles of the reader's place, nearest first; 4. every other event in the base order |

Each event group has a **base order**, the order the page uses as built: Ongoing events
playing matches first, then the strongest field; Upcoming events soonest first; Completed
events most recent first.

- Inside step 1, and inside step 2, events are in the base order. A reader who follows
  teams registered at four Upcoming events sees those four first, soonest first.
- Step 3 takes at most 8 events, and only events within 500 miles. An event farther away
  is never moved up, even when fewer than 8 are in range: a week's filter that leaves two
  events in range shows two; a whole season with twenty in range shows the nearest 8, and
  the other twelve stay in the base order. An event exactly 500 miles away is in range.
  The two figures, 8 and 500 miles, are each one named setting.
- When the reader's place is not known, or no event is within 500 miles, there is no step
  3: the events after steps 1 and 2 are in the base order.
- An event whose coordinates are not known is never one of the nearest.
- A card placed by step 1 or 2 carries the word "Following"; a card placed by step 3
  carries "Near you". Without the words the order would look arbitrary where the dates
  start again.
- A reader with no follows and no known place sees exactly the base order.
- The Table tab keeps its own column sorting and is not changed.

**Which file each step reads.** The steps are the same for every season; the files differ.

| Step | Current season | Any other season (2002 to the previous season) |
|---|---|---|
| 1. Events a followed team is registered at | `team_to_events`, through the index | `team_to_events/{year}`, at its own fixed address |
| 2. Followed events | the reader's follows | none: followed events are of the current season only |
| 3. Nearest to the reader's place | `lat` and `lng` on each event of `events/{year}` | `event_places/{year}`, at its own fixed address, from 2012 |

- A season from 2012 gets "Near you" from the coordinates the mirror estimates for its
  events: FIRST's point for the event where FIRST lists one, otherwise the centre of the
  event's city as FIRST's teams and events registered there place it (in the event's own
  state or province). FIRST's point is refused when it lies more than 100 km from that
  city, and a point known wrong is replaced by a correction kept with its reason. An
  event none of these places has no coordinates and is never one of the nearest.
- A season before 2012 has no "Near you": the mirror holds no coordinates for its events.
  Its order is step 1, then the base order.
- On a closed season every event is completed, so "Near you" there means the 8 nearest
  events of that season, then the rest most recent first.
- Every season's "Following" step counts a followed team's offseason events: they are its
  events too.
- A file of a closed season never changes. The previous season's two files, while its
  events can still be played (until Dec 28), carry the windows of every event of that
  season and take the same freshness as its events file.

**How the other seasons' files roll out.** As the record files do, by the build agent:
a deploy whose pipeline writes the two files at every publish of their season; the fill
of every past season's files from the tables the mirror already stores, which recomputes
nothing and rewrites no other file of a past season; then the deploy whose Events page
reads them and whose ship check requires them for every season.

The page uses the home page's two tests (is a followed team registered at this event; how
far is this event from the reader's place) and not the home page's limit of four events
shown open.

**Nothing moves after the first draw, and the page never waits for the reader's place.**
The page works out the order once per season shown, when the events file and, for a reader
who follows a team, the season's list of each team's events are ready. If the reader's
place is not known at that moment, that visit has no "Near you" cards. On another season
from 2012, a reader whose place is known also needs that season's places file: the page
asks for it with the events file when the place is known then, or at that moment if the
place became known since, and orders when it answers. A places file that cannot be read
is the page's status line, as a missing events file is. The browser keeps the place
it found until the tab is closed, so only the first page of a visit looks it up; as built
the place is looked up on every home page load and never kept.

**Speed.** You asked that speed stay the same or get better.

- A reader who follows no team downloads the same files as now, plus, on the first page of
  a visit, the two small requests to the site's own address that find the reader's place
  (220 bytes and about 3 KB, measured), new to the Events page; the first draw does not
  wait for them. The current season's events file grows by two numbers an event.
- A reader who follows a team downloads one more prepared file, the season's list of each
  team's events: 19.6 KB for 2027, measured; about 32 KB for 2026, built from 2026's
  stored tables. The current season's file exists already; it is requested at the same
  moment as the events file.
- On another season from 2012, a reader whose place is known also downloads that season's
  places file, at the same moment as the events file: about 3.5 KB for 2026 (329 of its
  341 events placed), less for earlier seasons. A season before 2012 has no places file,
  and a reader who follows no team and whose place is not known requests nothing beyond
  the events file on any season.
- The first draw waits for nothing it does not wait for now, apart from the list of each
  team's events for a reader who follows a team, on another season from 2012 the places
  file for a reader whose place is known, and, in November and December only, the index
  (leftover 5.2).
- The build measures the Events page with the page-load harness before and after, on a
  first and a repeat visit, with and without follows. A time to content slower than
  before, beyond the spread between runs, is a defect the build fixes before it ships.

## 4. Records

The full rules of every board are in
[the Records design note](2026-12-07-community-round-1/notes/records.md), written and
checked against real 2026 results on Tue 12-08. This section is what you approve; the
note is what the build follows, with the corrections in the details.

**As built.** Six record boards, all about single matches, are stacked in the Noteworthy
tab of the Matches page. The 2026 tab downloads 166 KB.

**The design.** A **Records** page, linked in the header between Matches and Misc and in
the phone menu, with 19 boards:

| Board group | Boards |
|---|---|
| Match records | Highest scores, Highest combined scores, Highest losing scores, Highest auto scores, Highest teleop scores, Highest endgame scores (the six that exist), Biggest upsets, Biggest blowouts, Closest playoff finishes |
| Team records | Best records, Win rate against expectation, Win streaks, Most matches played, EPA leaders, Most improved teams |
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
- **A match board's Video icon** opens the match's video on YouTube in a new tab; a match
  with no video shows no icon. The Match column's link opens the match's own page.
- **Win streaks names each end's event with its match.** The First Match and Last Match
  cells show the event's name with the match's name under it, as a match board's Match
  column does, and link to the match. The Events column is the count alone ("4 events").

  | Desktop | Phone |
  |---|---|
  | ![](2026-12-07-community-round-1/images/final-records-upsets-desktop.png) | <img src="2026-12-07-community-round-1/images/final-records-upsets-phone.png" width="300"> |

  *Biggest upsets, 2026. On a phone each record is one block, and nothing scrolls sideways.*

- **Every board has its own address** that keeps the year, week and region, such as
  `statbotics.popcornpenguins.com/records/biggest-upsets?year=2026&week=3`, so a shared
  link opens what the sender saw.
- **Filters.** Week, region (Country, State or District) and Comp Level, as on the
  Noteworthy tab; a filter that does not apply to the open board is hidden. On match and
  event boards a region is where the event was held; on team boards it is the team's home.
- **Offseason events never affect a record unless the reader asks for them.** Every board,
  the All records view and All time count official events only. A reader sees offseason
  records only by setting Week to Offseason, and then sees offseason events alone, as on
  the Noteworthy tab as built. Boards built on EPA have no Offseason choice, because
  offseason events do not change a team's season EPA.
- **Left out of the boards.** A match with a disqualified team is left out of Biggest
  upsets, Biggest blowouts and Closest playoff finishes: a disqualified alliance scores
  nothing, and its loss says nothing about the prediction. The placeholder teams 9970 to
  9999 stand in for unnamed teams, almost always at offseason events, so they matter
  mainly to a reader who has set Week to Offseason: there, team 9999 was entered at 37
  events in 2026 and would lead Most matches played. They are left out of every team
  board, and their matches out of the same three match boards. The 2026 data also shows
  16 entries of placeholder teams at district events, which the same rule covers; what
  those entries are has not been looked into.
- **Minimum.** A team is on a team board only after 12 matches in the season.
- **Most improved teams** ranks teams by how far they have climbed against all other
  teams since the season began. It changes through the season as results arrive, and when
  the season ends it is that season's final ranking. A row shows the team, its percentile
  at the start and now ("6th to 89th"), its EPA at the start and now, and its improvement
  score. How the score is worked out is under
  [How Most improved teams is measured](#how-most-improved-teams-is-measured).
- **All time.** Best records, Win streaks and Most matches played have an All time entry
  at the top of the year list, ranking whole team histories since 2002; a win streak may
  run from one season into the next, and Best records asks for 100 matches there. Lifetime
  boards are what people praised on another site, and the mirror holds the data. The
  other 16 boards rank numbers that differ from game to game and never offer it. A reader
  who opens All time downloads one file, about 150 KB by estimate; the pipeline rebuilds
  it from the seasons' team records whenever any season's results change, a corrected old
  result included.

**What a reader meets at the edges.**

| Situation | What the page shows |
|---|---|
| A season with no matches played | "No matches played yet in 2027" on cards and boards |
| A team board whose 12-match minimum no team has reached | "No team has played 12 matches yet in 2027" |
| Most improved teams in a played season where no team is ranked (2002: no team has an earlier season to start from) | "No team is ranked in 2002 yet: Most improved teams needs 12 matches and an earlier season to start from." |
| A narrow filter with fewer than 10 rows | The rows there are, and no Show More |
| A win streak still going | The word "running" on its row |
| A season before 2016, or one whose game has no score breakdown yet (2027 until after kickoff) | Score boards use full scores; the auto, teleop and endgame boards are not offered |
| A filtered match board waiting for the mirror's server | "Loading…", as the filtered Noteworthy tab shows now |
| A board's file cannot be read | The status line the site already uses: "Could not load this page's data" |

**Where the data comes from.** Every board in its default view, the All records view, and
team, event and region boards narrowed by region read the record files: one for the All
records view and one per board group for each season, and one for All time. The team boards
have two files each: a small one holding the first 30 teams of every ranking, which a
board reads when no region is chosen (32 KB for 2026, 7 KB for All time), and a full one
holding every team, read only when a region is chosen (402 KB for 2026, 467 KB for All
time). The match boards' file holds only what a row shows: about 15 KB for
2026 by estimate, against the Noteworthy file's 166 KB. The Noteworthy file itself is not
changed, so a page a reader loaded before the deploy keeps working; it is deleted 7 days after
the deploy that removes the Noteworthy tab, when those pages have aged out.

**A match board with a week, region or Comp Level chosen asks the mirror's server,** as
the filtered Noteworthy tab does. It uses the same request, so the static-files rule's list of
exceptions that ask the mirror's server stays at two; the exception is renamed for the Records
page. Measured Tue 12-15 with the server idle, a filtered answer took about 2
seconds. In the middle of a refresh, measured on Mon 12-07 and Tue 12-08, the same answer
took 30 to 75 seconds, and the board shows "Loading…" for that long. Refreshes run most
often while events are being played, so that is when a reader is most likely to meet it.
This slowness belongs to the mirror's server, which answers requests and runs the refresh
in one process. It is outside this work: this design adds nothing to work around it and
does nothing to make it worse, since the filtered match boards make the same request the
filtered Noteworthy tab makes. It is expected to change when the server side is reworked,
which is separate, later work.

**The Noteworthy tab is removed; Records is the only place for records.** The six
Noteworthy boards are the first six Match records. As built the Matches page has an
Upcoming tab, for the current season only, and the Noteworthy tab, which is the only tab
of a past season. Every old address keeps working by a redirect:

| Old address | Opens |
|---|---|
| The Noteworthy tab, with any year and filters (`/matches?year=2026&week=3#noteworthy`) | The Highest scores board with the same year and filters (`/records/highest-scores?year=2026&week=3`) |
| The Matches page for a past season (`/matches?year=2025`), which has no tab left | The Highest scores board for that year |

The redirects have no end date. How many outside links point at the Noteworthy tab is not
known.

**The Matches page stays, under the name "Matches".** It holds the Upcoming list alone:
up to 20 matches about to be played across every event, each with its predicted scores,
its favorite and its expected start, sorted soonest first or by the strength or closeness
of the match. With one list left, the page has no tab row, and no year menu, since the
list only ever holds the current season's matches. When no match is scheduled, as
from the end of one season to the start of the next, the page shows a small box in place
of the list:

> **No matches are scheduled right now.** During the season this page lists the next
> matches across all events, with predicted scores and each match's favorite. Past
> seasons' records are on the Records page.

"Records page" in the box is a link. When matches are scheduled but none fits the filters
a reader chose, the page says "No matches fit these filters." and not the box.

**How it rolls out.** Three steps, all run by the build agent:

1. A deploy in which the pipeline writes the record files. No page shows them yet.
2. The record files of past seasons, the 24 seasons from 2002 to 2026 (2021 had none),
   are filled, and checked for every season. This is not run while events are being
   played.
3. A deploy that adds the Records link, takes the Noteworthy tab away and puts the
   redirects above in place.

The record files sit at their own addresses, outside each past season's set of files, so
filling them does not rewrite the rest of a past season.

## How Most improved teams is measured

One number per team says how much it improved from the start of the season to now, and
the board is ranked by it.

- **Percentile.** For every team and season the mirror holds the EPA the team started the
  season with (carried over from its earlier seasons and pulled toward the average) and
  its EPA now. A team's **percentile** at each end is the share of the field it is ahead
  of.
- **Standing.** Each percentile is turned into a **standing**: how many standard
  deviations from the middle of the field that percentile sits on a bell curve (50th is
  0, 84th is +1, 98th is +2, 16th is -1). A standing above the middle is counted one and
  a half times, so a climb into the top counts for more than an equal climb out of the
  bottom, and a climb out of the bottom still counts.
- **Score.** Standing now minus standing at the start.

| Move | Score |
|---|---|
| 41st to 50th | +0.23 |
| 1st to 10th | +1.04 |
| 60th to 80th | +0.88 |
| 90th to 99th | +1.57 |

Three rules go with it:

- **Both percentiles are taken in the same field:** the season's teams that have played
  12 matches so far and had an earlier season to start from. Early in a season that is a
  small field, and it grows.
- **A team with no earlier season to start from is left out.** A rookie, or a team back
  after a missed season, is given the same starting EPA as every other such team (23.7 in
  2026), which says nothing about where it was.
- **A region filter narrows the rows, not the field.** Choosing California lists
  California's most improved teams, each still measured against all teams.

The 2026 top ten, in a field of 2,911 teams:

| # | Team | Percentile, start to now | EPA, start to now | Score |
|---|---|---|---|---|
| 1 | 7725 PrepaTec - NUTS & VOLTS | 0.3 to 73.5 | 0.1 to 79.7 | +3.70 |
| 2 | 10131 Royal Turtles | 21.5 to 97.1 | 24.2 to 199.8 | +3.64 |
| 3 | 9025 Mechameleons | 6.2 to 88.4 | 14.1 to 130.3 | +3.34 |
| 4 | 9470 Ctrl-Alt-Defeat | 72.8 to 99.5 | 49.1 to 278.9 | +2.99 |
| 5 | 2905 Sultans of Turkiye | 38.7 to 95.7 | 31.9 to 185.6 | +2.87 |
| 6 | 1002 CircuitRunners Robotics | 45.2 to 96.2 | 34.5 to 190.4 | +2.78 |
| 7 | 6773 Max Throttle Mavericks | 22.0 to 90.8 | 24.4 to 145.9 | +2.76 |
| 8 | 10254 Regal Seagulls | 50.5 to 96.1 | 37.0 to 189.0 | +2.62 |
| 9 | 9726 Notus Pirates | 12.0 to 81.5 | 18.7 to 103.6 | +2.52 |
| 10 | 7183 W.A.R. | 39.8 to 92.9 | 32.3 to 160.3 | +2.46 |

The weight of one and a half is one named setting. It was tuned on 2026 alone.

**Not known.** How the board looks in the first weeks of a season, when few teams have 12
matches; whether the starting EPA is held for every season back to 2002; whether one and
a half suits other seasons as it suits 2026.

## 5. Smaller leftovers from the December work

The build reports and designs of community round 1, display fixes, page-load performance
and intent reads (starting a page's download when the visitor is about to follow a link)
name these as left open. Five were confirmed in the code or the live data on Tue 12-15
(5.1, 5.2, 5.3, 5.4 and 5.7); the build confirms the other three before changing anything, and for
each finds the cause first, under the fallback rule.

| # | What a visitor sees as of Tue 12-15 | After |
|---|---|---|
| 5.1 | On the Teams page's Breakdown tab for 2026, the Total Fuel, Teleop Fuel and Total Tower columns have no color | Colored by percentile, like the other columns |
| 5.2 | Between the rollover to a new season and the close of the previous one (early November to late December), an event of the previous season that is being played is missing from the Events page and the Matches page unless the reader picks the previous year. In 2026 this was the FIRST Israel Off Season | It is in the Ongoing event group for every reader, and its matches are on the Upcoming tab, while it is being played. In November and December a returning reader's Events page waits for one request, for the index (9 KB), before drawing |
| 5.3 | Twelve events of 2027 have no coordinates, so they are never "nearest" on the home page: all six in Israel, three in Brazil, two in Guangzhou and one in Taipei | Each has coordinates |
| 5.4 | The home page's card for a week with nothing listed says how many events that week has only before the season's first event | The line is there all season |
| 5.5 | In match tables from 2025 on, a four-digit score overlaps the edge of its cell by about 4 pixels at widths near 800 pixels, and a playoff row with three five-digit team numbers touches its neighbour | Neither overlaps or touches at any width |
| 5.6 | A team with no matches shows the tab row until its data arrives; then the row goes and the contents jump up | The team page always shows its tab row. A season with no matches has the Overview tab alone, and the Figures tab appears once there are matches, so nothing moves and no space is left blank |
| 5.7 | The page of a listed team with no season yet (89 teams by the page-load report's count, not rechecked; most of them 2027 rookies) says "Team not found" | The page shows the team's number, name and home, and the line "Team 11234 has not played a match yet." |
| 5.8 | On the home page a week's line of event types ("13 district, 9 regional, 1 district championship") can wrap to two lines | It stays on one line |

Two of these carry more than their line suggests:

- **5.2 on the Events page.** Every reader sees a previous-season event being played,
  placed in the Ongoing event group by the same order as the current season's events. The
  page learns of such an event from the index, the small file that names every prepared
  file (9 KB). From the rollover to the close of the previous season (November and
  December) a returning reader's first draw waits for one request, for the index; the
  page then reads the previous season's events file only while one of its events is being
  played. The rest of the year the page requests nothing more than as built. It cannot be
  seen on the live site again before November 2027, so it is proved by tests on made-up
  dates.
- **5.3 matters to item 3.** Until it is fixed, a reader in Israel would see distant
  events marked "Near you" and none of their own.

**Left out, and why.**

- *Finished 2026 offseason events that read "Ongoing" and show a live icon.* Fixed by the
  no-fallbacks work's settled-events change, merged Tue 12-15: an event that played is
  Completed once it has settled. By the same decision an event that played no match keeps
  its status, so two 2026 events still read "Upcoming" until the season closes. The change
  was merged but not yet deployed on Tue 12-15 at 10:31 PT, when the live data still
  showed the ten events as "Ongoing"; the build checks that they read "Completed" and
  takes the leftover up again only if they do not.
- *Help text that is live but that you have not approved* (the home page's two panels, the
  box at the top of the EPA blog post, five changed panels). Nothing to build; it waits
  for your reading. The 19 Records help panels, whose text is each board's rule from the
  design note, will join it.
- *The simulation before an event uses end-of-event ranking-point strengths.* A change to
  the model, not a small fix.
- *NorCal and SoCal go blank on team rows for about a minute during a full rebuild of the
  current season*, and the *deploy tooling's loose ends*. Both are in files the
  no-fallbacks work is changing; they are raised with that work.
- *The spacing of the home page's in-season list.* It cannot be seen with real data before
  Sun 2027-02-28.
- *Two limits of intent reads* (no head start for a team link without a season; Safari and
  Firefox ignore the reader's data-saving setting). No visitor sees either as a fault.

## 6. Head starts for the next page

A **head start** is a file downloaded before the page that needs it is opened, so that
page draws without waiting for it.

**As built.** A visitor who rests on or touches a link to a team, an event or a match gets
a head start on that page's data. The pages reached from the header (Home, Teams, Events,
Matches) get none: the first visit to each waits for its file.

**The design.** Two additions.

- **The idle set.** After the first page of a visit has drawn and the browser is idle, the
  site downloads a few small files of the current season that the header's pages open
  with. It downloads them once a visit, without unpacking them, so a phone does almost no
  work; a file the browser already holds and that is still current is not asked for again.

  | File | For | Size, preseason (measured Tue 12-15) | Size in season (2026's files) |
  |---|---|---|---|
  | Events file | Events page | 13 KB | 54 KB |
  | Top-100 teams file | Teams page | 11 KB | 19 KB |
  | Home page's two files | Home page | 2.4 KB | not measured |
  | The two requests that find the reader's place | Home page, Events order | 3.4 KB | the same |
  | Record holders file (item 4) | Records, All records view | about 3 KB, estimate | about 3 KB, estimate |
  | Each team's events, only for a reader who follows a team | Events order | 20 KB | not measured |

  That is about 33 KB before the season and about 80 KB during it, and 20 KB more for a
  reader who follows a team.
- **Head starts from the header.** Resting on or touching a header link (Home, Teams,
  Events, Matches, Records) starts that page's first files, by the same rule the site
  uses for team, event and match links. This covers what the idle set leaves out for its
  size: the full season's team list (407 KB for 2027) and any season other than the
  current one.

**What it changes elsewhere.** The reader's place is normally known before the Events page
is opened, so the first Events page of a visit has its "Near you" cards. A reader who
follows a team no longer waits for the list of each team's events.

**What it costs.** Every visit downloads the idle set, whether or not the visitor opens
another page. The files are served from Cloudflare's cache, so the cost is the visitor's
bandwidth and nothing at the mirror's server. A visitor whose browser asks to save data,
or who is on a very slow connection, gets no head starts, as built.

**What it does not do.** During an event a file downloaded a minute earlier may be out of
date by the click. The page then checks for a newer copy as it does now, so a head start
saves the download and not always that check.

**How it is judged.** The page-load harness measures the second page of a visit (Home to
Events, Home to Teams, a team page to Records) before and after, and the first page's
time to content, which must not get slower: the idle set starts only after the first
page's content is drawn.

## Degradations you are deciding to keep

This design has four degradations:

- **The reader's place is not known when the Events page is ready to draw** (the lookup is
  blocked, fails, or has not answered yet). The page puts follows first and leaves every
  other event in the base order, with no "Near you" cards. The home page already keeps the degradation for a lookup that
  fails.
- **The list of each team's events cannot be read.** For a reader who follows a team, the
  Events page draws without step 1 of the order, and the failure is reported to Sentry as
  any failed read is. The other course is the status line in place of the whole Events
  page, for a file that only orders it.
- **The Blue Alliance does not answer the photo request, the picture will not load, or the
  team has no photo.** The box stays empty on a wide screen and nothing is shown on a
  narrower one; the match page shows no photo for that team. A robot photo is decoration,
  and the page cannot tell an ad blocker from a team without a photo.
- **The browser blocks storage.** Follows last for the visit only, so the Events page has
  nothing to put first on the next visit. The site already keeps this one.

A missing record file or events file is not a degradation: the page shows the status line
and the ship check, the check that runs at the end of every deploy, fails. The same holds
for another season's places file.

## Wording a visitor reads

What a visitor reads is quoted where it appears above: "Following", "Near you", the lines
in the Records edge table, the Matches page's box and its "No matches fit these filters.", and "Team 11234 has not played a match yet."

## Risks and unknowns

- **How past seasons' record files get filled has not been tried.** The design puts them
  at their own addresses so that filling them leaves a past season's other files alone;
  that such addresses behave so is read from how team icons are stored, not tested. The
  build fills one past season first and reports how long it took before filling the other
  23. If each season must be recomputed from the start, the filling is hours of the build
  agent's work.
- **A filtered match board is slow whenever a refresh is running, most often while events
  are being played.** The mirror's server
  shares one process with the refresh; on Mon 12-07 and Tue 12-08 it answered in 30 to 75
  seconds in the middle of a refresh. How often readers filter a match board by week is
  not measured; a reader who does so during a refresh meets this. The cause is in the
  server side, which is not part of this work and is expected to be reworked later; the
  filtered match boards get faster when it is, with no change to the Records page.
- **Predictions are recomputed, not stored at match time.** Biggest upsets and Win rate
  against expectation use the chance the mirror computes now for each match. It is
  believed equal to what the site showed live, except where a later correction to an
  earlier result changed a team's rating.
- **Disqualification lists come from The Blue Alliance.** 367 matches of 2026 carry one;
  that every event fills them is believed. If one does not, a match with a disqualified
  alliance scoring nothing could lead Biggest upsets.
- **The 15 KB and 150 KB file sizes are estimates, and the other three record files of a
  season (the All records view's, the team boards' and the event and region boards') have
  no estimate.** The build measures each and reports it before step 3 of the rollout.
- **The idle set's size in season is partly unmeasured**, and how many visitors open a
  second page is not known, so the share of the idle set that is wasted is not known.
- **The first page of a visit may have no "Near you" cards** if the events file is already
  in the browser and so is ready before the place lookup answers. The next page of the
  visit has them.

## Differences from the code as built

| Area | As built | Under this design |
|---|---|---|
| Team season page | The photo box exists only once a photo has arrived | The box is always in the wide layout; on a narrower screen the photo is after the matches |
| Teams page | Tables start at 10 rows | Tables start at 50 rows |
| Events page, Summary tab, current season | Order by state of play, strength and date | Follows first, then the nearest 8 events within 500 miles, per the table in section 3; cards carry "Following" or "Near you" |
| Events page, Summary tab, any other season | Order by state of play, strength and date; a past season gets no "Following" and no "Near you" | "Following" from `team_to_events/{year}` for every season; "Near you" from `event_places/{year}` from 2012 |
| Other seasons' Events order files | None | `team_to_events/{year}` (2002 to the previous season) and `event_places/{year}` (2012 to the previous season) at fixed addresses, written at every publish of their season and filled once for past seasons (`make fill-events-order`) |
| Current season's events file | No coordinates | Each event's coordinates |
| The list of each team's events | Written; read by no page; due to be deleted by the no-fallbacks work (its requirement F3.3) | Kept; read by the Events page for a reader who follows a team; F3.3 and its unit C15 are withdrawn |
| The reader's place | Looked up on every home page load; never kept | Kept in the browser until the tab is closed |
| Prepared files | No record files | The record files in [the details](2026-12-15-remaining-features-design-details.md#new-entities-and-identifiers) |
| Team page's tab row | Hidden for a season with one tab, after being drawn while loading | Always shown |
| The pipeline's own stored state | Read without naming a version; served as cacheable for an hour | Read by exact version and written as not cacheable, so the pipeline never resumes from an older copy |
| Noteworthy file | Read by the Noteworthy tab | Read by no page, and deleted once pages from before the deploy have aged out |
| Header and phone menu | No Records link | Records, between Matches and Misc |
| Matches page | Upcoming and Noteworthy tabs | The Upcoming list alone, with no tab row, and a box describing the page when no match is scheduled; old Noteworthy addresses redirect to Records |
| The static-files rule in the three `CLAUDE.md` files | Names "the filtered Noteworthy tab" as an exception; allows the photo request from The Blue Alliance | Names "a filtered match board on the Records page". |
| Head starts | For team, event and match links only | Also the idle set after the first page of a visit, and the header's links |
| Location tables | Twelve events of 2027 without coordinates; tables for 2026 and 2027 only; a city search takes a same-named city of another state; FIRST's point is never checked, so Torreón, Monterrey, Istanbul and Ankara events and 2026scsc, 2026mexas, 2026txfar lie far from where they were held | Coordinates for each 2027 event, from corrections kept in the input of the program that makes the tables; event tables for every season from 2012 (no team before 2026), made once and not remade; a city search agrees with the event's state or province, FIRST's point farther than 100 km from the event's city is refused, and a correction may replace a source point known wrong |
