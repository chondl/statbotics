# Display fixes after community round 1

Written Fri 2026-12-11 (Pacific) from your review of the live site that morning, and
revised the same day with your decisions on its three choices, your approval of the help
wording, and four more fixes (19 to 22). It holds 22 display fixes, all settled. The
record of what you decided is under [Your decisions](#your-decisions). Four more fixes
from your look at the shipped round are under
[Follow-up fixes (23 to 26)](#follow-up-fixes-23-to-26); where they differ from the text
above them, they are the design.

"Before" pictures are the live site on Fri 12-11. "After" pictures of the home page are
the live page with the changes drawn onto it; the other "after" pictures are the built
pages. Phone pictures are 390 px wide.

Terms used below:

- A **card** is one of the bordered boxes on the home page.
- A **help panel** is the box of explanation that a help button (the circled question
  mark) opens.
- The **tab row** is the row of tabs under a page's title.
- In the home page's "Calendar by week", each week has a **types line** ("18 district, 7
  regional") and under it a **country line** ("USA, Israel, Brazil, Mexico").
- The **listing file** is the prepared file `home/listing` that the home page reads.
- A **match table** is the table with one row per match and the columns Match, Red
  Alliance, Blue Alliance, Scores, Score Preds and Win Pred. It appears on a team's page
  (the **team match list**, one table per event), on an event's Qual Matches and Playoff
  Matches tabs, and on the Matches page's Noteworthy tab.
- **Match rows** are the same matches drawn two lines to a match. Every match table turns
  into match rows on a phone, and the in-season home page uses match rows inside an
  opened event at every width.
- The **Upcoming tab** of the Matches page draws each match as a small table of its own
  (Match, Alliances, Time, Preds), with the red alliance above the blue.
- An **alliance chip** is the small outlined box naming a playoff alliance, such as "A1".
- The **Win Pred cell** is the colored cell holding the percent. After a match it is
  green or red. What green means depends on the page: on a team's page with Perspective
  set to Team (the default) green means the team's alliance won; everywhere else green
  means the favorite won.

## The 22 fixes

| # | Where | Fix |
|---|---|---|
| 1 | Home | The highlighted week in "Calendar by week" has space between its edge and "Week" |
| 2 | Home | The country line shows every country, ordered by event count then name |
| 3 | Home | The Events line leaves out championship divisions and Einstein |
| 4 | Home | Week 8's types line says "Championships" |
| 5 | Home | Every champion of last season shows its name |
| 18 | Home | More space between and inside the cards |
| 6 | Event | Every team table on the event page shows 50 rows at first |
| 7 | Team | The Follow button is a bare star after the team number |
| 8 | Team and six other tabs | No heading that repeats the tab's name |
| 20 | Every tab that has such a help button | The help button sits on the tab row, at the right margin |
| 10 | Team | No tab row when "Overview" is the only tab |
| 11 | Team | No "record of 0-0-0" line before the team has played |
| 19 | Team | No Perspective control when the team has no matches |
| 9 | Match tables and match rows | No check mark in a green Win Pred cell |
| 12 | Noteworthy and Upcoming tabs | No alliance chips |
| 13 | Match tables and match rows | "Playoff Match 12" reads "Match 12" where the playoff context is already stated |
| 14 | Team match list | The EPA change column's header is "ΔEPA" |
| 22 | Team match list | The ΔEPA header is set to the right, over its values |
| 15 | Match tables | No rule on either side of the Win Pred cell |
| 16 | Team match list | ΔEPA values line up on the decimal point |
| 17 | Match tables | Scores and Score Preds line up on their last digit |
| 21 | Match tables | Narrower Video, Match and ΔEPA columns; wider team numbers |

## Home page (fixes 1 to 5 and 18)

Before:

![The home page on Fri 12-11](2026-12-11-display-fixes/images/home-before.png)

After, with the pointer over Week 1:

![The home page with fixes 1 to 5 and 18](2026-12-11-display-fixes/images/home-after.png)

After, on a phone:

![The top of the home page on a phone with fixes 1 to 5 and 18](2026-12-11-display-fixes/images/home-after-phone.png)

**Fix 1, highlight.** The highlight under the pointer reaches 12 px past the row's text
on each side and has rounded corners. The text itself does not move: "Week 1" stays under
the "C" of "Calendar by week".

**Fix 2, country line.** The country line lists every country with an event that week,
in order of how many events it has, most first, and by name among countries with the
same count. Week 2 reads "USA, Canada, Australia, China, Chinese Taipei, Israel". The
line may wrap onto a second line. If a list ever needed a third line it would be cut at
the end of the second with "…"; "and N more" is no longer used. No week of 2027 comes
close: the longest list, Week 3's seven countries, takes two lines on a computer and one
on a phone.

**Fix 3, Events line.** "At a glance" reads "61 regionals, 129 district events, 25
district championships". Those add to 215. The "224 events" box above still counts the
eight championship divisions and Einstein, which the Championship line stands for. The
Championship line gives dates and city, with no count of divisions.

**Fix 4, Week 8.** The types line reads "Championships". The count beside the bar stays
9, and the country line stays.

**Fix 5, champion names.** "Champions:" shows each team's number and name: "4065 Nerds
of Prey, 4414 HighTide, 1323 MadTown Robotics".

**Fix 18, space.** The cards keep their borders, order and contents. Only spacing
changes:

| Where | On Fri 12-11 | After |
|---|---|---|
| Between one card and the next | 16 px | 32 px (24 on a phone) |
| From the banner to the page's heading ("The 2027 season") | 20 px | 36 px (24 on a phone) |
| Inside a card, from its border to its contents, on all four sides | 16 px at the sides and 12 px above and below (12 and 10 on a phone) | 24 px (16 on a phone) |
| Between a card's left and right columns | 20 px | 48 px |
| From the four number boxes to the columns below | 12 px | 28 px |
| Above "First events" | 16 px | 32 px |
| Under each column title | 6 px | 10 px |
| Between stacked blocks on a phone | 14 px | 24 px |

The preseason page gets about 130 px longer on a computer.

These values apply to the preseason home page, pictured above, and to the cards the home
page shows in a week with no events listed, which are the same kind of card (their three
columns get a 32 px gap, not 48). The space above the page's heading applies in every
state of the home page. The in-season list of events is one box of rows, not a set of
cards, and keeps its spacing in this round: see [Not in this round](#not-in-this-round).

## Event page (fix 6)

Every team table on the event page shows 50 rows when the page opens: Insights,
Breakdown, Simulation and SOS. The "Rows / Page" menu keeps its choices of 10, 25, 50 and
100, and opens set to 50. The menu and the page arrows show only when the table has more
than 10 rows. The Alliances tab's table never has more than eight rows.

An event with 50 teams or fewer shows all of them on one page. A championship division
(about 75 teams) or a large district championship still pages.

The same kind of table on the Teams page, the Events page and a team's all-years view
keeps 10 rows at first.

## Tabs and their help buttons (fixes 8 and 20)

A tab's contents do not open with a heading that repeats the tab's name. Seven tabs had
one: the team page's Overview, Bubble Chart on the Teams page and on the event page,
Upcoming on the Matches page, This Year and All Time on the Compare page, and Simulation
on the event page. The Teams page's Bubble Chart tab before:

![The Teams page's Bubble Chart tab on Fri 12-11](2026-12-11-display-fixes/images/doubled-bubble-chart.png)

After:

![The Teams page's Bubble Chart tab with fixes 8 and 20](2026-12-11-display-fixes/images/doubled-bubble-chart-after.png)

The help button that the heading carried sits on the tab row, at the right margin. It
opens the help panel of the selected tab and changes with the tab. On a phone the tabs
scroll sideways beside it and the button stays at the right end.

A tab whose help button has another home keeps it there: the tables with a title bar
(Insights, Breakdown and the like) and the tabs whose heading differs from the tab's
name ("SOS" and "Strength of Schedule", "Figures" and "EPA Over Time"). For those tabs
the tab row shows no button.

Where a page has no tab row (fix 10), the help button sits at the top right corner of
the contents.

## Team page (fixes 7, 10, 11, 19)

A team that has not played this season, before:

![Team 4451 in 2027 on Fri 12-11](2026-12-11-display-fixes/images/team-empty-before.png)

After:

![Team 4451 in 2027 with fixes 7, 8, 10, 11, 19 and 20](2026-12-11-display-fixes/images/team-empty-after.png)

A team that has played, before:

![Team 4414 in 2026 on Fri 12-11](2026-12-11-display-fixes/images/team-played-before.png)

After:

![Team 4414 in 2026 with fixes 7, 8 and 20](2026-12-11-display-fixes/images/team-played-after.png)

**Fix 7, Follow.** The Follow button is a gray outline star with no border and no word,
on the title line after "Team 4451". The outside links stay on the name line below. When
the team is followed the star is filled and gold. Its name on hover and to a screen
reader is "Follow team", and its tap area is 40 px square.

**Fix 10, no lone tab.** When a team's season has only the Overview tab, the tab row is
not drawn. The Figures tab appears, and the tab row with it, once the team has a
completed match. While the page is still loading the tab row is drawn, so the page of a
team that has played does not jump; the page of a team that has not played loses the row
when its data arrives. An address ending in `#figures` for a team without that tab shows
the overview. A team's all-years view, which only ever has the Overview tab, never draws
the tab row. The Matches page for a past season keeps its lone "Noteworthy" tab, the only
place that names that table.

**Fix 11, no empty record.** The line "Team 4451 (ROBOTZ Garage) had a record of 0-0-0
in 2027." is left out while the team's record for that season is 0-0-0. The season
record does not count offseason matches, so a team whose only matches are offseason ones
has no record line, and it does have the Figures tab.

**Fix 19, no idle Perspective.** The Perspective control is not shown while the team has
no matches listed in that season, played or scheduled. Once a schedule is posted it
shows, because it already changes the Win Pred cell's words before play.

A past season in which the team played no match keeps its single line, "No matches
played."

## Match tables (fixes 9, 12 to 17, 21, 22)

The team match list, before:

![Team 4451's first event of 2026 on Fri 12-11](2026-12-11-display-fixes/images/team-list-before.png)

After:

![The same table with fixes 9, 13 to 17, 21 and 22](2026-12-11-display-fixes/images/team-list-after.png)

**Fix 9, no check mark.** A green Win Pred cell has no mark. A red one keeps its ✗. This
holds in every match table and in match rows, including the match rows of an opened
event on the in-season home page. The cell still tells green from red without color: a
red cell has a mark and a green one has none. The line "Latest result" on the in-season
home page keeps both marks, because it has no colored cell and the mark is the only
signal there.

**Fix 13, match names.** A double-elimination playoff match is named "Match 12", not
"Playoff Match 12", in the two places where the words around it already say playoff:
the team match list, under its "Playoffs" heading, and an event's Playoff Matches tab.
This holds for match tables and for match rows. "Match 5 (Play 2)" follows the same
rule. "Finals 1", "Round Robin Match 3" and the older "Quarterfinal 1 Match 2" are
unchanged. Everywhere else the name stays "Playoff Match 12": the match page's heading
and browser title, the Noteworthy and Upcoming tabs, and the home page.

**Fixes 14 and 22, header.** The column on the team match list is headed "ΔEPA", in the
match table and in match rows. In the match table the header is set to the right, over
the values. The match page's own section about the same number keeps its heading "EPA
Change".

**Fix 15, rules.** The double rule between Win Pred and ΔEPA is removed, and no rule is
drawn between "Win" and the percent. The Win Pred cell's color marks the column. The rule
between Score Preds and Win Pred, and the table's outer border, stay.

**Fix 16, decimal alignment.** ΔEPA values are set against the right of their column, so
the decimal points fall in one line. A match with no value shows its dash at the right
too.

**Fix 17, score alignment.** In Scores and Score Preds each number ends on a fixed line
in its cell, and the ranking point dots sit in a slot of fixed width to its right. The
slot is as wide as the most dots the season can award: three since 2025, two from 2016
to 2024. A score with no dots, a playoff score, and a score with every dot all end on
the same line. To keep the slot narrow the dots are drawn at 9 px, down from about 12.
Seasons before 2016 have no dots and no slot, and their numbers stay centered. The
winner stays bold and the team's own alliance stays underlined. Before a match is played
the Scores cell shows its expected start, centered.

**Fix 21, column widths.** The room freed from three columns goes to the team numbers
and the score cells:

| Column | On Fri 12-11 | After |
|---|---|---|
| Video | 64 px | 48 px |
| ΔEPA | 96 px | 64 px |
| Match | 14.3% of the rest | 12% of the rest |
| Each alliance | 21.4% | 22.5% |
| Each of Scores, Score Preds, Win Pred | 14.3% | 14.3% |

On the 974 px table pictured, each team number's cell goes from 58 px to 65 px. The
Noteworthy tab's Match cell also names the event, so that table keeps the wider Match
column and gains only from the narrower Video column.

The narrowest a match table gets before it scrolls sideways stays 800 px. There a bold
three-digit Score Pred with its slot fits with 1 px to spare, measured on the built
table; without fix 21 it would not have fit.

Fixes 15 to 17, 21 and 22 apply to match tables only. Match rows do not form columns.

**Fix 12, alliance chips.** The Noteworthy tab, before:

![The Noteworthy tab on Fri 12-11](2026-12-11-display-fixes/images/noteworthy-before.png)

After:

![The Noteworthy tab with fixes 9, 12, 17 and 21](2026-12-11-display-fixes/images/noteworthy-after.png)

The Noteworthy tab and the Upcoming tab draw no alliance chips, at any width. On the
Noteworthy tab the rows mix qualification and playoff matches from many events, so a chip
pushes only some rows' team numbers sideways and names an alliance out of its event. On
the Upcoming tab each match stands alone, so nothing is pushed, but the chip still names
an alliance out of its event. The team match list and an event's two match tabs keep
their chips, including the team's own alliance's chip.

The Upcoming tab's matches have not been played, so fixes 9, 15 and 17 change nothing
there.

## Follow-up fixes (23 to 26)

From your look at the shipped round on Fri 12-11. They replace two statements above:
fix 9 now leaves no mark in the Win Pred cell at all, and fix 21's Video column has no
header.

**Fix 23, Video header.** The Video column of a match table has no header text. The play
icon in each row says what the column is.

**Fix 24, no mark on red.** A red Win Pred cell has no ✗; the cell is color only, as on
the original Statbotics, and the green and red fills are unchanged. A visitor who cannot
tell the two colors apart reads the outcome from the row, where the winner's score and
team numbers are bold and, on a team's page, the team's own score is underlined. The
cell also says its outcome in words to a screen reader and on hover: "Red 84%: the
favorite lost or tied", or on a team's page "Win 79%: the team's alliance won". The line
"Latest result" on the in-season home page keeps its ✓ and ✗.

**Fix 25, Qual Matches heading.** The match table on an event's Qual Matches tab has no
"Qualifications" heading row: every row there is a qualification match and the tab says
so. The Playoff Matches tab keeps its round headings and the team match list keeps
"Qualifications" and "Playoffs", which separate two kinds of row. The line "Remember,
match predictions are just for fun, you control your own destiny!" stays; it is the
original site's.

**Fix 26, bubble chart icons.** A team's logo under the pointer grows around its center,
on the Teams page and the event page. Each logo is centered on its point by a shift of
half its size; the code that enlarged a logo replaced that shift, so the logo's corner
jumped to the point and it grew down and to the right. The enlarging now keeps the shift.
The dark tile behind a white logo grows with it.

Tests: the Win Pred cell's words under both Perspective settings, before play and on a
tie; the enlarging keeps a logo centered on its point. Fixes 23 and 25 are one setting
each and are checked on the built pages.

## Your decisions

All made on Fri 12-11.

- **Where the Follow button goes (fix 7):** a bare star after the team number. The
  other two placements considered were a star before the team's icon and a small text
  link under the name.

  ![The Follow button on Fri 12-11](2026-12-11-display-fixes/images/follow-today.png)

  ![The star after the team number](2026-12-11-display-fixes/images/follow-a.png)

  ![The star when following](2026-12-11-display-fixes/images/follow-a-on.png)

  ![The star on a phone](2026-12-11-display-fixes/images/follow-a-phone.png)

- **The doubled heading on other pages (fix 8):** fix all seven tabs, with the help
  button on the tab row (fix 20).
- **A lone tab on other pages (fix 10):** hide it on a team's all-years view; keep it on
  the Matches page for a past season.
- **Help wording (fix 14), approved.** The team page's "Season Overview" help panel
  reads:

  > **ΔEPA** is the EPA change: how many points this match moved the team's EPA. It goes
  > up when its alliance scored more than predicted and down when it scored less, so it
  > can fall after a win. Playoff matches count one third as much.

  No other help panel names anything this round changes.
- **Team's own chip:** kept in the team match list.

## What changes where

For whoever builds it. This section also records how the code differed from the design
on Fri 12-11.

- **Event type names.** The listing file names the two championship event types
  `champs_div` and `einstein`. The home page's code expected `cmp_division` and
  `cmp_finals`, so it printed the file's names raw; that is where "8 champs_div, 1
  einstein" came from. The page has one set of type names, keyed by the file's names
  (`frontend/src/home/homeLogic.ts`), used by every place on the home page that names an
  event type. The old keys are removed, along with the code that would add "8 divisions
  and Einstein" to the Championship line.
- **Listing file, two changes** (the backend's `src/site/home.py`). Each week's
  `countries` list is ordered by event count then name. `last_champions` gains a field
  `names`, a list parallel to `teams`, filled from last season's team records; `teams`
  stays a list of numbers. The page on Fri 12-11 found champion names only in the file's
  two top-team lists, which is why team 4065 had none. The page reads `names`, and keeps
  the lookup in the top-team lists for a file written before the change.
- **The listing file is rewritten only when a rebuild runs**, not at a ship. The ship
  for this round is followed by `make reprocess-curr-year`, and fixes 2 and 5 are checked
  on the live site after it.
- **The country line's cut** is a two-line limit in the page's styling. Nothing is
  measured in the browser.
- **Match names** are shortened by the page, in the two places named under fix 13. The
  prepared files and the API keep "Playoff Match 12".
- **Rows per page** is a setting of the shared table
  (`frontend/src/components/Table/rowsPerPage.ts`), which the event page's tables set
  to 50.
- **The tab row** (`frontend/src/pagesContent/shared/tabs.tsx`) draws the selected tab's
  help button when the tab names a help panel, and hides a lone tab where the page asks.
- **The Follow star** sits on the title line, which is drawn by the layout shared by
  every page with a year menu; the layout has a place for it.
- **Pages still read only static files.** No fix adds a file, a call to the mirror's
  server, or a Worker. The filtered Noteworthy and Upcoming tabs call the mirror's server
  exactly as before; only how their rows are drawn changes.

No outside system is involved, and nothing here rests on an assumption about one.

## Tests

Each fix with behavior of its own is tested once, at the lowest level that can show it.
The frontend's tests are fast tests of logic and of the source text; none needs a
browser.

| Fix | Test |
|---|---|
| 2 | Backend: a week's countries come out by count then name |
| 3, 4 | The Events line and the types line for the file's real type names, including a week with only championship events. A test reads every event type from the backend's source and fails if the home page would print one raw |
| 5 | Backend: the listing file carries champion names, filled from last season's records. Frontend: a champion outside both top-team lists shows its name; a file without `names` still renders |
| 6 | The event page's team tables set 50 rows per page; the Teams page, Events page and all-years view do not |
| 8, 20 | None of the seven tabs has a title line; each names its help panel on its tab, and every help panel is still placed by some page |
| 10 | The rule for drawing the tab row: hidden for a lone tab where the page asks, drawn while loading, never drawn on a page whose tabs do not change |
| 11 | A 0-0-0 record is not shown; any other is |
| 9 | A green Win Pred cell has no mark and a red one has ✗, under both Perspective settings |
| 12 | The Noteworthy and Upcoming tabs turn chips off; the team match list does not |
| 13 | The short name where the context says playoff; the full name elsewhere; other name forms unchanged |
| 17 | The dot slot's width by season: none before 2016, two dots to 2024, three from 2025 |

Fixes 1, 7, 14 to 16, 18, 19, 21 and 22 change styling, placement or one word, and are
checked on the built pages against the pictures here. After the ship I compare the live
pages with these pictures as the last step of checking the work in production; it is not
a step of the ship.

The ship check opens the home page, a team page and the Matches page and fails on a
missing file.

## Risks

- **Four-digit scores.** They are rare but real: 1265 to 1262 at a 2026 offseason event,
  1080 and 1035 at official 2018 events. A four-digit score keeps its last digit on the
  line and extends left. In a 2018 table (two-dot slot) it fits at the narrowest width.
  In a table from 2025 on (three-dot slot) it overlaps the left edge of its cell by about
  4 px at 800 px and fits from about 850 px.
- **Playoff rows at the narrowest width.** Three five-digit team numbers and a chip still
  touch at 800 px. Fix 21 gives them 7 px more each at 974 px and less at 800 px.
- **Fix 9 and color.** A visitor who cannot tell the green from the red still has the
  mark on red cells.
- **Fix 10 on a slow load.** A team with no matches shows the tab row until its data
  arrives, then loses it, and the contents move up by the row's height.
- **Fixes 2 and 5 are not visible until the rebuild after the ship** has rewritten the
  listing file.
- **A bare star says less than a button with a word.** A first-time visitor learns what
  it does by hovering or tapping it. Nothing records how often Follow is used, by
  design: the list is kept in the browser and never sent anywhere.

## Not in this round

- **Spacing of the in-season list of events.** It is one box of rows, built differently
  from the preseason cards, and it cannot be seen with real data until the season starts
  on Sun 2027-02-28. Nothing on the site can show the recorded in-season test data in a
  browser. Its spacing is best judged then.
- A week's types line ("13 district, 9 regional, 1 district championship") can wrap to
  two lines.
- The bold winner's digits are slightly wider than the loser's, so digits other than the
  last can sit about a pixel apart between rows.

## Adversarial review (folded in)

Two independent reviews were made on Fri 12-11 of the first draft, before you saw it: one
checked every claim against the code and the public data
([code review](2026-12-11-display-fixes/reviews/review-code.md), 20 findings), and one
read the document cold as its reader
([document review](2026-12-11-display-fixes/reviews/review-document.md), 16 findings).
All are folded in above. Your later decisions and fixes 19 to 22 were not reviewed
again, at your word. The findings that changed the design:

- **Four-digit scores exist** (the draft said they did not), and **a bold three-digit
  Score Pred did not fit at 800 px** (the draft said it fit with room to spare). Fix 17
  sizes the slot by season and draws the dots smaller; fix 21's wider score cells then
  made it fit without raising the width at which the table scrolls.
- **Fix 6 missed the event page's Breakdown tab**, which pages the same way.
- **The doubled headings missed the event page's Simulation tab.**
- **Fix 10 as drafted would have hidden the tab row while every team page loaded,** and a
  shared rule would have changed the all-years view and the Matches page unasked.
- **Fix 9 was worded as "correct prediction",** which is wrong under the team page's
  default Perspective, where green means the team won. It is stated by the cell's color.
- **Fix 18 did not carry over to the in-season page** as the draft claimed; that page is
  built differently.
- **The listing file is not rewritten by a ship,** so fixes 2 and 5 need the rebuild
  that follows it.
- **The draft checked spacing "by eye" as a step of shipping.** The comparison with these
  pictures is production checking after the ship.
- **"And N more" by measuring in the browser was more machinery than the case needs.**
  The country line has a plain two-line limit.

Lens dispositions from the code review: no new entity or identifier; no new setting or
secret; no security invariant touched (pages still read only static files, following
stays in the browser); one finding on duplicated knowledge (event type names in three
places), answered by the single set of type names and its test; one on succession (old
type keys and the unused check mark are removed with the change).
