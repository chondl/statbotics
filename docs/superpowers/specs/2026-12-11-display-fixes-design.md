# Display fixes after community round 1

Written Fri 2026-12-11 (Pacific) from your review of the live site that morning. This is
a design for you to approve or redirect. Nothing in it is built. It holds 18 display
fixes. Seventeen are settled by what you said. Fix 7 is [Choice 1](#choice-1-where-the-follow-button-goes).
Two more choices ask how far two settled fixes reach:
[Choice 2](#choice-2-the-same-doubled-heading-on-other-pages) for fix 8 and
[Choice 3](#choice-3-where-else-a-lone-tab-is-hidden) for fix 10. Fix 14 brings one help
wording to approve, under [Help text to approve](#help-text-to-approve).

The "after" pictures are the live pages with the changes drawn onto them in the browser,
so the data in them is real. "Before" pictures are the live site on Fri 12-11. Phone
pictures are 390 px wide.

Terms used below:

- A **card** is one of the bordered boxes on the home page.
- A **help panel** is the box of explanation that a help button (the circled question
  mark) opens.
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

## The 18 fixes

| # | Where | Fix | Status |
|---|---|---|---|
| 1 | Home | The highlighted week in "Calendar by week" has space between its edge and "Week" | Settled |
| 2 | Home | The country line shows every country, ordered by event count then name | Settled |
| 3 | Home | The Events line leaves out championship divisions and Einstein | Settled |
| 4 | Home | Week 8's types line says "Championships" | Settled |
| 5 | Home | Every champion of last season shows its name | Settled |
| 18 | Home | More space between and inside the cards | Settled, see the pictures |
| 6 | Event | Every team table on the event page shows 50 rows at first | Settled |
| 7 | Team | The Follow button is quieter and apart from the outside links | [Choice 1](#choice-1-where-the-follow-button-goes) |
| 8 | Team | One "Overview", not two | Settled; [Choice 2](#choice-2-the-same-doubled-heading-on-other-pages) asks about other pages |
| 10 | Team | No tab row when "Overview" is the only tab | Settled; [Choice 3](#choice-3-where-else-a-lone-tab-is-hidden) asks about other pages |
| 11 | Team | No "record of 0-0-0" line before the team has played | Settled |
| 9 | Match tables and match rows | No check mark in a green Win Pred cell | Settled |
| 12 | Noteworthy and Upcoming tabs | No alliance chips | Settled |
| 13 | Match tables and match rows | "Playoff Match 12" reads "Match 12" where the playoff context is already stated | Settled |
| 14 | Team match list | The EPA change column's header is "ΔEPA" | Settled; [help text to approve](#help-text-to-approve) |
| 15 | Match tables | No rule on either side of the Win Pred cell | Settled |
| 16 | Team match list | ΔEPA values line up on the decimal point | Settled |
| 17 | Match tables | Scores and Score Preds line up on their last digit | Settled |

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
Championship line reads as it does on Fri 12-11: dates and city, with no count of
divisions.

**Fix 4, Week 8.** The types line reads "Championships". The count beside the bar stays
9, and the country line stays.

**Fix 5, champion names.** "Champions:" shows each team's number and name: "4065 Nerds
of Prey, 4414 HighTide, 1323 MadTown Robotics".

**Fix 18, space.** The cards keep their borders, order and contents. Only spacing
changes:

| Where | On Fri 12-11 | After |
|---|---|---|
| Between one card and the next | 16 px | 32 px (24 on a phone) |
| From the banner to "The 2027 season" | 20 px | 36 px |
| Inside a card, from its border to its contents, on all four sides | 16 px at the sides and 12 px above and below (12 and 10 on a phone) | 24 px (16 on a phone) |
| Between a card's left and right columns | 20 px | 48 px |
| From the four number boxes to the columns below | 12 px | 28 px |
| Above "First events" | 16 px | 32 px |
| Under each column title | 6 px | 10 px |
| Between stacked blocks on a phone | 14 px | 24 px |

The preseason page gets about 130 px longer on a computer.

These values apply to the preseason home page, pictured above, and to the cards the home
page shows in a week with no events listed, which are the same kind of card (their three
columns get a 32 px gap, not 48). The in-season list of events is one box of rows, not a
set of cards, and keeps its spacing in this round: see
[Not in this round](#not-in-this-round).

## Event page (fix 6)

Every team table on the event page shows 50 rows when the page opens: Insights,
Breakdown, Simulation and SOS. The "Rows / Page" menu keeps its choices of 10, 25, 50 and
100, and opens set to 50. The menu and the page arrows show, as before, only when the
table has more than 10 rows. The Alliances tab's table never has more than eight rows
and is unaffected.

An event with 50 teams or fewer shows all of them on one page. A championship division
(about 75 teams) or a large district championship still pages.

The same kind of table on the Teams page, the Events page and a team's all-years view
keeps 10 rows at first.

## Team page (fixes 7, 8, 10, 11)

Fix 7 is [Choice 1](#choice-1-where-the-follow-button-goes); the pictures here draw its
option A.

A team that has not played this season, before:

![Team 4451 in 2027 on Fri 12-11](2026-12-11-display-fixes/images/team-empty-before.png)

After:

![Team 4451 in 2027 with fixes 7, 8, 10 and 11](2026-12-11-display-fixes/images/team-empty-after.png)

A team that has played, before:

![Team 4414 in 2026 on Fri 12-11](2026-12-11-display-fixes/images/team-played-before.png)

After:

![Team 4414 in 2026 with fixes 7 and 8](2026-12-11-display-fixes/images/team-played-after.png)

**Fix 8, one "Overview".** The heading "Overview" under the tab row is removed, with the
rule below it. The help button moves to the right end of the first line of the tab's
contents and opens the same help panel. That line is the record line when the team has
played and the "EPA Breakdown" line when it has not. When the team has a robot photo,
the photo keeps the top right corner and the help button sits just left of it, as in the
picture of team 4414.

**Fix 10, no lone tab.** When a team's season has only the Overview tab, the tab row is
not drawn. The Figures tab appears, and the tab row with it, once the team has a
completed match. While the page is still loading the tab row is drawn as it is on Fri
12-11, so the page of a team that has played does not jump; the page of a team that has
not played loses the row when its data arrives. An address ending in `#figures` for a
team without that tab shows the overview.

**Fix 11, no empty record.** The line "Team 4451 (ROBOTZ Garage) had a record of 0-0-0
in 2027." is left out while the team's record for that season is 0-0-0. The season
record does not count offseason matches, so a team whose only matches are offseason ones
has no record line, and it does have the Figures tab.

A past season in which the team played no match keeps its single line, "No matches
played."

## Match tables (fixes 9 and 12 to 17)

The team match list, before:

![Team 4451's first event of 2026 on Fri 12-11](2026-12-11-display-fixes/images/team-list-before.png)

After:

![The same table with fixes 9 and 13 to 17](2026-12-11-display-fixes/images/team-list-after.png)

**Fix 9, no check mark.** A green Win Pred cell has no mark. A red one keeps its ✗. This
holds in every match table and in match rows, including the match rows of an opened
event on the in-season home page. The cell still tells green from red without color: a
red cell has a mark and a green one has none. The line "Latest result" on the in-season
home page keeps both marks, because it has no colored cell and the mark is the only
signal there.

**Fix 13, match names.** A double-elimination playoff match is named "Match 12", not
"Playoff Match 12", in the two places where the words around it already say playoff:
under a "Playoffs" heading in the team match list, and on an event's Playoff Matches
tab. This holds for match tables and for match rows. "Match 5 (Play 2)" follows the same
rule. "Finals 1", "Round Robin Match 3" and the older "Quarterfinal 1 Match 2" are
unchanged. Everywhere else the name stays "Playoff Match 12": the match page's heading
and browser title, the Noteworthy and Upcoming tabs, and the home page.

**Fix 14, header.** The column on the team match list is headed "ΔEPA", in the match
table and in match rows. The match page's own section about the same number keeps its
heading "EPA Change".

**Fix 15, rules.** The double rule between Win Pred and ΔEPA is removed, and no rule is
drawn between "Win" and the percent. The Win Pred cell's color marks the column. The rule
between Score Preds and Win Pred, and the table's outer border, stay.

**Fix 16, decimal alignment.** ΔEPA values are set against the right of their column, so
the decimal points fall in one line. The digits already have equal widths and a fall
already uses a true minus sign, which is as wide as the plus sign. A match with no value
keeps its dash, placed on the decimal point's line.

**Fix 17, score alignment.** In Scores and Score Preds each number ends on a fixed line
in its cell, and the ranking point dots sit in a slot of fixed width to its right. The
slot is as wide as the most dots the season can award: three since 2025, two from 2016
to 2024. A score with no dots, a playoff score, and a score with every dot all end on
the same line. To keep the slot narrow the dots are drawn at 9 px, down from about 12.
Seasons before 2016 have no dots and no slot, and their numbers stay centered. The
winner stays bold and the team's own alliance stays underlined. Before a match is played
the Scores cell shows its expected start, centered.

The narrowest a match table gets before it scrolls sideways goes from 800 px to 860 px,
because at 800 px a bold three-digit Score Pred and the slot do not fit their cell (they
overlap its edge by 2 px, measured). At 860 px they fit with 2 px to spare. See
[Risks](#risks) for what that costs and for four-digit scores.

Fixes 15 to 17 apply to match tables only. Match rows do not form columns.

**Fix 12, alliance chips.** The Noteworthy tab, before:

![The Noteworthy tab on Fri 12-11](2026-12-11-display-fixes/images/noteworthy-before.png)

After:

![The Noteworthy tab with fixes 9, 12 and 17](2026-12-11-display-fixes/images/noteworthy-after.png)

The Noteworthy tab and the Upcoming tab draw no alliance chips, at any width. On the
Noteworthy tab the rows mix qualification and playoff matches from many events, so a chip
pushes only some rows' team numbers sideways and names an alliance out of its event. On
the Upcoming tab each match stands alone, so nothing is pushed, but the chip still names
an alliance out of its event. The team match list and an event's two match tabs keep
their chips, including the team's own alliance's chip.

The Upcoming tab's matches have not been played, so fixes 9, 15 and 17 change nothing
there.

## Choices

### Choice 1: where the Follow button goes

**What it is.** The Follow button on a team's page adds the team to the visitor's
followed teams, which the home page uses to pick which events to open. The list is kept
in that browser only.

**On Fri 12-11.** It is a bordered button, 36 px tall, with a star and the word
"Follow", placed directly after the outside links:

![The Follow button on Fri 12-11](2026-12-11-display-fixes/images/follow-today.png)

You asked for it to be less prominent and not grouped with the links to The Blue
Alliance and FIRST.

**Option A: a star after the team number.** A gray outline star with no border and no
word, on the title line after "Team 4451". The outside links stay on the name line
below. When the team is followed the star is filled and gold. Its name on hover and to a
screen reader is "Follow team".

![Option A](2026-12-11-display-fixes/images/follow-a.png)

![Option A, following](2026-12-11-display-fixes/images/follow-a-on.png)

![Option A on a phone](2026-12-11-display-fixes/images/follow-a-phone.png)

**Option B: a star before the team's icon.** The same star at the left end of the name
line, with the icon and name between it and the outside links.

![Option B](2026-12-11-display-fixes/images/follow-b.png)

![Option B on a phone](2026-12-11-display-fixes/images/follow-b-phone.png)

**Option C: a small text link under the name.** "☆ Follow" in small gray type, centered
under the name line. It reads "★ Following" when on.

![Option C](2026-12-11-display-fixes/images/follow-c.png)

![Option C on a phone](2026-12-11-display-fixes/images/follow-c-phone.png)

| | A | B | C |
|---|---|---|---|
| Apart from the outside links | On another line | Same line on a computer, far end; another line on a phone | On another line |
| Says what it does without hovering | No | No | Yes |
| Adds height to the page | None | None | About 20 px |

**Recommendation: A.** It is the quietest, it is tied to the thing being followed (the
team), and it cannot be read as a third outside link. The home page already uses a star,
in a small bordered box, for following an event, so the meaning carries over. Its cost
is that a first-time visitor learns what the star does only by hovering or tapping it; C
avoids that cost and is the choice if you want the word kept.

**Not known.** Whether visitors find a bare star. Nothing records how often Follow is
used, by design: the list is kept in the browser and never sent anywhere.

In all three options the star's tap area is 40 px square.

### Choice 2: the same doubled heading on other pages

**What it is.** Fix 8 removes the "Overview" heading that repeats its tab's name. Six
other tabs have the same repeat: a heading under a tab of the same name, carrying that
tab's help button. The Teams page's Bubble Chart tab on Fri 12-11:

![The Teams page's Bubble Chart tab on Fri 12-11](2026-12-11-display-fixes/images/doubled-bubble-chart.png)

| Page | Tab and heading | First line of the tab's contents, where the help button would go |
|---|---|---|
| Teams | Bubble Chart | The line of filters and axis menus, at its right end |
| Event | Bubble Chart | The line of axis menus, at its right end |
| Matches | Upcoming | The line of filters, at its right end |
| Compare | This Year | The line with the team picker, at its right end |
| Compare | All Time | The line with the team picker, at its right end |
| Event | Simulation | A paragraph of text; the help button takes the right end of the paragraph's first line |

Other tabs do not repeat: their headings differ from the tab ("SOS" and "Strength of
Schedule", "Figures" and "EPA Over Time"), or the tab has no heading.

**Option 1: fix all seven.** Each of the six loses its heading and the rule under it,
like Overview, and its help button moves to the place in the table. The visitor sees the
tab's contents start about 40 px higher, with the help button level with the first
controls.

**Option 2: fix only the team page's Overview.** The other six stay as in the picture.

**Recommendation: option 1.** The repeat is the same defect in each place, and a visitor
moves between these pages. Its cost is six more placements of the help button, each
beside different controls.

**Not known.** How the help button sits beside each of the six sets of controls; only
the team page is pictured. On a phone the controls wrap, and the button may need the end
of their first line.

### Choice 3: where else a lone tab is hidden

**What it is.** Fix 10 hides the tab row when a team's season has only one tab. Two other
places always or sometimes show one tab with nothing to switch to:

| Page | When | The lone tab |
|---|---|---|
| A team's all-years view | Always | Overview |
| Matches | Any past season | Noteworthy (Upcoming exists only for the current season) |

**Option 1: hide a lone tab row everywhere.** One rule: a tab row with one tab is not
drawn, once the page has loaded. On the Matches page for a past season the word
"Noteworthy" then no longer appears above the table; the page title "Matches" and the
table's own controls remain.

**Option 2: only the team's season view,** as fix 10 says.

**Recommendation: option 1 for the team's all-years view, option 2 for Matches.** The
all-years view is the same page as fix 10 and its lone "Overview" says nothing. On the
Matches page the tab is the only place that names the table as "Noteworthy", so hiding
it would lose information.

**Not known.** Nothing.

## Help text to approve

One help panel names the column that fix 14 renames. The team page's "Season Overview"
help panel says on Fri 12-11:

> **EPA Change** is how many points this match moved the team's EPA: up when its
> alliance scored more than predicted, down when it scored less, so it can fall after a
> win. Playoff matches count one third as much.

Proposed:

> **ΔEPA** is the EPA change: how many points this match moved the team's EPA. It goes
> up when its alliance scored more than predicted and down when it scored less, so it
> can fall after a win. Playoff matches count one third as much.

No help panel mentions the check mark in match tables, the tab row, rows per page, or
the Follow button on a team's page, so nothing else in the help changes.

## What changes where

For whoever builds it. This section also records how the code differs from the design
on Fri 12-11.

- **Event type names.** The listing file names the two championship event types
  `champs_div` and `einstein`. The home page's code expects `cmp_division` and
  `cmp_finals`, so it prints the file's names raw; that is where "8 champs_div, 1
  einstein" came from. The page gets one table of type names, keyed by the file's names
  and used by every place on the home page that names an event type. The old keys are
  removed, along with the code that would add "8 divisions and Einstein" to the
  Championship line.
- **Listing file, two changes** (the backend's `src/site/home.py`). Each week's
  `countries` list is ordered by event count then name. `last_champions` gains a field
  `names`, a list parallel to `teams`, filled from last season's team records; `teams`
  stays a list of numbers. The page on Fri 12-11 finds champion names only in the file's
  two top-team lists, which is why team 4065 has none. The page reads `names`, and keeps
  the lookup in the top-team lists for a file written before the change.
- **The listing file is rewritten only when a rebuild runs**, not at a ship. The ship
  for this round is followed by `make reprocess-curr-year`, and fixes 2 and 5 are checked
  on the live site after it.
- **The country line's cut** is a two-line limit in the style sheet. Nothing is measured
  in the browser.
- **Match names** are shortened by the page, in the two places named under fix 13. The
  prepared files and the API keep "Playoff Match 12".
- **Rows per page** becomes a setting of the shared table, which the event page's tables
  set to 50.
- **Option A of Choice 1** puts the star on the title line, which is drawn by the layout
  shared by every page with a year menu; the layout gains a place for it.
- **Pages still read only static files.** No fix adds a file, a call to the mirror's
  server, or a Worker. The filtered Noteworthy and Upcoming tabs call the mirror's server
  exactly as before; only how their rows are drawn changes.

No outside system is involved, and nothing here rests on an assumption about one.

## Tests

Each fix with behavior is tested once, at the lowest level that can show it. All are
fast tests of logic or of rendered markup; none needs a browser.

| Fix | Test |
|---|---|
| 2 | Backend: a week's countries come out by count then name |
| 3, 4 | The Events line and the types line for the file's real type names, including a week with only championship events. A test feeds the type-name table every event type the backend can write and fails on a raw name |
| 5 | Backend: the listing file carries champion names, including a champion not entered in the new season. Frontend: a champion outside both top-team lists shows its name; a file without `names` still renders |
| 6 | The event page's tables open at 50 rows; the Teams page's opens at 10 |
| 8, 10, 11 | The team page for a season with a 0-0-0 record: no tab row, no "Overview" heading, no record line; with one completed match all return except the heading; while loading, the tab row is drawn |
| 9 | A green Win Pred cell has no mark and a red one has ✗, under both Perspective settings |
| 12 | Noteworthy rows and Upcoming matches carry no chip; a team match list row does |
| 13 | The short name under a playoff heading; the full name elsewhere; other name forms unchanged |
| 14 | The header text in the match table and in match rows |
| 15, 16, 17 | Markup: no rule on the Win Pred cell or the ΔEPA column; ΔEPA cells right-aligned; each score cell has a slot whose width follows the season, and none before 2016 |

Fixes 1 and 18 change spacing values only and have no behavior to test; the pictures
here are their reference. After the ship I compare the live pages with these pictures,
as the last step of checking the work in production; it is not a step of the ship.

Tests that pin text this round changes are rewritten with it: the home page's type and
country text tests, the backend's listing file tests, and the Win Pred mark tests.

The ship check opens the home page, a team page and the Matches page and fails on a
missing file.

## Risks

- **Fix 17 raises the width at which a match table starts to scroll sideways, from 800
  px to 860 px.** A match table scrolls inside its own box when the box is narrower than
  that. On a team's page the box is three quarters of the window on a computer, so the
  table scrolls for windows from 1024 px to about 1150 px wide, where on Fri 12-11 it
  scrolls from 1024 px to about 1070 px. On an event's page the table has the full
  width, and the range grows from 768–830 px to 768–890 px.
- **Four-digit scores.** They are rare but real: 1265 to 1262 at a 2026 offseason event,
  1080 and 1035 at official 2018 events. A four-digit score keeps its last digit on the
  line and extends left. In a 2018 table (two-dot slot) it fits at 860 px. In a table
  from 2025 on (three-dot slot) it overlaps the left edge of its cell by about 3 px at
  860 px and fits from about 910 px.
- **Fix 9 and color.** A visitor who cannot tell the green from the red still has the
  mark on red cells.
- **Fix 10 on a slow load.** A team with no matches shows the tab row until its data
  arrives, then loses it, and the contents move up by the row's height.
- **Fixes 2 and 5 are not visible until the rebuild after the ship** has rewritten the
  listing file.

## Not in this round

- **Spacing of the in-season list of events.** It is one box of rows, built differently
  from the preseason cards, and it cannot be seen with real data until the season starts
  on Sun 2027-02-28. Nothing on the site can show the recorded in-season test data in a
  browser. Its spacing is best judged then.
- The Perspective choice still shows on a team page with no matches to apply it to.
- A week's types line ("13 district, 9 regional, 1 district championship") can wrap to
  two lines.
- The bold winner's digits are slightly wider than the loser's, so digits other than the
  last can sit about a pixel apart between rows.
- Playoff rows in the team match list stay tight at narrow widths, where three team
  numbers and a chip share a cell.

## Adversarial review (folded in)

Two independent reviews were made on Fri 12-11 before you saw this: one checked every
claim against the code and the public data ([code review](2026-12-11-display-fixes/reviews/review-code.md),
20 findings), and one read the document cold as its reader
([document review](2026-12-11-display-fixes/reviews/review-document.md), 16 findings).
All are folded in above. The ones that changed the design:

- **Four-digit scores exist** (the draft said they did not), and **a bold three-digit
  Score Pred did not fit at 800 px** (the draft said it fit with room to spare; measured,
  it overlaps by 2 px). Fix 17 now sizes the slot by season, draws the dots smaller, and
  moves the scroll width to 860 px; Risks states both costs.
- **Fix 6 missed the event page's Breakdown tab**, which pages the same way. It is now
  included.
- **Choice 2 missed the event page's Simulation tab.** It is now the seventh.
- **Fix 10 as drafted would have hidden the tab row while every team page loaded,** and a
  shared rule would have changed the all-years view and the Matches page unasked. The
  loading case is now stated and the other pages are Choice 3.
- **Fix 9 was worded as "correct prediction",** which is wrong under the team page's
  default Perspective, where green means the team won. It is now stated by the cell's
  color. The in-season home page's match rows, which share the cell, are now named.
- **Fix 18 did not carry over to the in-season page** as the draft claimed; that page is
  built differently. It is now out of this round, with the reason.
- **The listing file is not rewritten by a ship,** so fixes 2 and 5 need the rebuild
  that now follows it.
- **The draft checked spacing "by eye" as a step of shipping.** Alignment now has markup
  tests, and the comparison with these pictures is production checking after the ship.
- **"And N more" by measuring in the browser was more machinery than the case needs.**
  The country line now has a plain two-line limit.

Lens dispositions from the code review: no new entity or identifier; no new setting or
secret; no security invariant touched (pages still read only static files, following
stays in the browser); one finding on duplicated knowledge (event type names in three
places), answered by the single type-name table and its test; one on succession (old
type keys and the unused check mark are removed with the change).
