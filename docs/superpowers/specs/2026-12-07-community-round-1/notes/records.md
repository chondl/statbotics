# Records: a page of record leaderboards

Designed Tue 2026-12-08. All figures in the pictures are real 2026 results taken from the
mirror on Mon 2026-12-07 at 23:44 Pacific time.

## What changes

Today the mirror has six record boards, all about single matches, stacked one under another
in the Noteworthy tab of the Matches page. On a phone each board is a wide table that shows
the red alliance and hides everything to its right.

![Today: the Noteworthy tab on a desktop](../images/records-today-desktop.png)

![Today: the Noteworthy tab on a phone](../images/records-today-phone.png)

The design adds twelve boards, for eighteen in all, and gives them their own page, called
**Records**, with a link in the site header between Matches and Misc (and in the phone
menu). Eighteen boards on one long page would be too much to scroll, so the page shows the
boards one at a time and adds an overview that shows who holds each record.

The boards fall into three groups:

- **Match records**: the six boards that exist today, plus Biggest upsets, Biggest blowouts
  and Closest playoff finishes.
- **Team records**: Best records, Win rate against expectation, Win streaks, Most matches
  played and EPA leaders.
- **Event and region records**: Most unpredictable events, Best team of each region,
  Strongest countries and Districts against regionals.

## The All records view

Opening Records shows the **All records** view: one card per board, under the three group
headings. Each card names the board and shows the record holder with the record value in a green box, so a visitor sees the season's records
without opening anything. Tapping a card opens that board.

![All records on a desktop](../images/records-entry-desktop.png)

The All records view shows the whole season only. Week and region choices belong to the
boards themselves (see "Scope controls" below), which keeps the first view to one small
download.

On a phone the cards stack in one column. What each board measures is in the help panel
of its group, not on the card.

![All records on a phone](../images/records-entry-phone.png)

## Moving between boards

On a desktop, four tabs sit under the page title, in the same style as the tabs on the
Teams and Event pages: **All records**, **Match records**, **Team records** and **Event and
region records**. A group tab opens the group's first board and shows a row of
**board buttons**, one per board in the group; the current board's button is filled blue.
Any board is two clicks from anywhere on the site: Records in the header, then the card.
Between boards it is one or two clicks: a board button, or a group tab and then a board
button.

On a phone the tabs and board buttons would not fit, so one **board list** replaces them: a
drop-down at the top of the page that names the current board and, when tapped, lists All
records and every board under its group heading. Any board is two choices away: tap the
list, tap the board. From another page on a phone it is the site menu, Records, then a
card.

![The board list open on a phone](../images/records-picker-phone.png)

Every board has its own web address, and the address keeps the year, week and region
chosen, for example `statbotics.popcornpenguins.com/records/upsets?year=2026&week=3`. A
link shared in a team chat opens exactly the board and scope the sender saw.

## What one board looks like

Each board has, from top to bottom:

- the board title, with the **Show More** button beside it as on today's Noteworthy
  boards, and the **help control** (a "?" in a circle, with no word beside it) at the
  right edge of the same line. The help control opens the help panel with the full rules
  of the board, including any minimum and how ties are ordered; the page itself carries no
  sentence explaining the board. The help panel's look and behavior belong to the designer
  of the help control, and this design only reserves its place;
- the table, 10 rows long;
- a line saying how many rows are shown out of how many.

**Show More** grows the board from 10 rows to 30. Boards that can never have more than 20
rows (Strongest countries, Districts against regionals) show every row and have no
button. Best team of each region shows 10 regions, and Show More shows all of them (87 in
2026).

Every team row has a 20-pixel grey square before the team number. It holds the place of
the team icon that another designer is adding to team lists.

### A match board: Biggest upsets

Match boards keep today's Noteworthy table on a desktop: the record value in a green
column on the left, then the video, the match, both alliances, the scores, the predicted
scores and the prediction. In Biggest upsets every prediction cell is red, because on
every row the site's pick lost.

![Biggest upsets on a desktop](../images/records-upsets-desktop.png)

On a phone each match becomes one block: the value and rank on the left, then the event
name and match, the red and blue alliances on two tinted lines with their scores, the
winner in bold, and one line with the prediction. The whole block opens the match page;
the video icon opens the video. Nothing scrolls sideways.

![Biggest upsets on a phone](../images/records-upsets-phone.png)

The 2026 Biggest upsets board is led by Qual 74 of the Michigan State Championship's DTE
Energy Foundation Division, where the site gave the blue alliance of 217, 8352 and 9771 a
1.0% chance and they won 201 to 89. Most of the ten are championship and playoff matches
between strong alliances, such as the California Northern State Championship's Finals 1,
won 644 to 627 by an alliance given 1.9%.

### A team board: Win rate against expectation

Team boards use the look of the Teams table: number, name as a link, EPA in a colored
box, then the board's own columns. Win rate against expectation has an **Above
expectation** and **Below expectation** switch beside its title; each side has its own
address.

![Win rate against expectation on a desktop](../images/records-luck-desktop.png)

On a phone a team row shows the rank, the icon and number in bold, the name and record
below, the won and expected rates in small type, and the gap in a green box. The whole row
opens the team's season page.

![Win rate against expectation on a phone](../images/records-luck-phone.png)

In 2026, team 5584 ICRobotics leads: it won all 15 of its matches, where the predictions
added up to about 75% wins, a gap of 24.6 points, or 3.7 more wins than expected. Eastbots
(4795) won 54 of 64 against an expected 64%, 12.9 more wins than expected. The Below
expectation side is led by 2990 Hotwire, which won 38% of 29 matches against an expected
53%.

### An event board: Most unpredictable events

Event boards also use the Teams table look, with the event name as a link to the event.
The accuracy box is red because every event on this board is below the season's usual
accuracy.

![Most unpredictable events on a desktop](../images/records-unpredictable-desktop.png)

![Most unpredictable events on a phone](../images/records-unpredictable-phone.png)

In 2026 the site picked the right winner in 65.3% of the 75 matches at the FNC District UNC
Asheville Event; the median across the season's 205 events was 80.3%. Eight of the ten
least predictable events were in weeks 1 and 2, when the site knows least about each team.
Choosing a later week in the Week filter shows which later events surprised the site.

## Scope controls

The year is chosen at the top of the page, as on every other page. Under the board buttons
is the same row of filters the site uses today. A filter that does not apply to the open
board is not shown, rather than shown and ignored.

- **Week** lists All, Week 1 to Week 8 and Offseason, as today. Offseason events often
  play with changed rules, so, as today, their matches count only when Week is set to
  Offseason, and never under All. On team boards Week lists only All and Offseason,
  because a team's season record is not split by week.
- **Country**, **State** and **District** narrow by region. On match and event boards the
  region is where the event was held, as today. On team boards it is the team's home, as
  on the Teams page. On Best team of each region, choosing a country lists that country's
  states or provinces.
- **Comp Level** (All, Quals Only, Elims Only) applies to match boards, as today.
- **All time** is a choice at the top of the year list on the three boards whose numbers
  mean the same in every game: Best records, Win streaks and Most matches played. On
  those boards it ranks whole team histories, and a win streak may run from one season
  into the next. Scores, EPA and predictions are not comparable across games, so the
  other boards do not offer it. Choosing another board while on All time switches the
  year back to the current season.

| Board | Year | All time | Week | Region means | Comp Level |
|---|---|---|---|---|---|
| The six score boards | Yes | No | All weeks and Offseason | Event location | Yes |
| Biggest upsets, Biggest blowouts | Yes | No | All weeks and Offseason | Event location | Yes |
| Closest playoff finishes | Yes | No | All weeks and Offseason | Event location | No, playoffs only |
| Best records, Most matches played | Yes | Yes | All or Offseason | Team's home | No |
| Win streaks | Yes | Yes | No | Team's home | No |
| Win rate against expectation | Yes | No | No | Team's home | No |
| EPA leaders | Yes | No | No | Team's home | No |
| Most unpredictable events | Yes | No | All weeks and Offseason | Event location | No |
| Best team of each region | Yes | No | No | Narrows the regions listed | No |
| Strongest countries, Districts against regionals | Yes | No | No | No | No |

## The boards, one by one

"Win rate" everywhere means wins plus half of ties, divided by matches played. "Season"
means every official event of the year, quals and playoffs, without offseason events.

### Match records

Each row shows the match as described above and opens the match page.

| Board | What it ranks |
|---|---|
| Highest scores | Alliances by their score without foul points given by the other side (from 2016; earlier years use the full score). Each match appears once, under its higher score. Equal scores: the earlier match first. |
| Highest combined scores | Matches by both alliances' scores added, without foul points (from 2016). Equal sums: the earlier match first. |
| Highest losing scores | Matches by the losing alliance's full score, fouls included. Equal scores: the earlier match first. |
| Highest auto scores, Highest teleop scores, Highest endgame scores | Matches by the most points one alliance scored in that part of the match. From 2016 only. Equal scores: the earlier match first. |
| Biggest upsets | Matches won by the alliance the site gave the lowest chance of winning before the match; the value is that chance. Matches with a disqualified team are left out, because a disqualified alliance scores nothing and its loss says nothing about the prediction. Equal chances: the earlier match first. |
| Biggest blowouts | Matches by the winning margin in full score. Matches with a disqualified team are left out. Equal margins: the earlier match first. |
| Closest playoff finishes | Playoff matches by the smallest winning margin in full score. A match level on points and decided by the tiebreaker has a margin of 0. Matches with a disqualified team are left out. Equal margins: the higher-scoring match first. |

### Team records

Each row opens the team's page for that season (for All time, the team's page).

| Board | What it ranks | A row shows |
|---|---|---|
| Best records | Teams with at least 12 matches by win rate (on All time, at least 100 matches). Equal rates: more wins first. | Record, matches, win rate, EPA |
| Win rate against expectation | Among the top quarter of teams by EPA that played at least 12 season matches, the teams whose win rate is furthest above (or below) their **expected win rate**: the average, over the team's matches, of the chance the site gave its alliance before each match. The gap is the difference in percentage points. Equal gaps: more matches first. | EPA, record, won, expected, gap, extra wins |
| Win streaks | Teams by their longest run of wins in a row through the season, in the order the matches were played, across events. A loss or a tie ends a run. Equal runs: the one that started earlier first. | Length, the first and last match of the run (both links), the events it spanned |
| Most matches played | Teams by the number of matches played. Equal counts: more wins first. | Matches, events, record |
| EPA leaders | Teams by their current EPA in one part of the game. A switch picks the part: Auto, Teleop, Endgame, or one of the year's bonus ranking points (in 2026: Energized, Supercharged, Traversal), whose value is the same number shown in that column of the Teams table. Equal values: higher total EPA first. | The part's EPA, total EPA |

The top-quarter limit on Win rate against expectation keeps the board about teams people
watch. Without it, both ends of the board fill with teams whose EPA is near zero, whose
expected win rate is set almost entirely by their partners. In 2026 the limit is an EPA of
80.5, which 775 teams reached.

### Event and region records

| Board | What it ranks | A row shows, and links to |
|---|---|---|
| Most unpredictable events | Events with at least 50 completed matches by how often the site's pre-match pick of the winner was right, lowest first. A tie counts as a wrong pick. Equal accuracy: more matches first. | Week, location, teams, matches, picks right, accuracy. Links to the event |
| Best team of each region | Each US state, Canadian province and other country, by the EPA of its highest-rated team. | Region, team, EPA, number of teams in the region. Links to the team |
| Strongest countries | Countries with at least 8 teams that played, by the average EPA of their 8 best teams. Using the best 8 keeps a country with many teams from being pulled down by its newest ones, and a country with three strong teams from topping the list. | Teams, best-8 average, median EPA, best team. Links to the best team |
| Districts against regionals | Each district, and all teams not in a district as one row named "Regional teams", by the median EPA of their teams that played. | Teams, median EPA, best-8 average, best team, how many of the world's top 100 teams it holds |

## What a user meets at the edges

- **A season that has not started.** Cards and boards say "No matches played yet in
  2027" instead of an empty table. Team boards that need a minimum (12 matches) stay empty
  until some team reaches it, and say so.
- **During an event weekend.** Records change as results arrive; a board shows the
  standing at the last refresh, like the rest of the site. A team's Win streaks row marks a
  run that is still going with the word "running".
- **Few rows.** A narrow scope (one week in one state) may give fewer than 10 rows. The
  board shows what there is and hides Show More.
- **Long names.** On a desktop names are shown in full, as in the Teams table. On a phone
  event and team names end in "..." on one line; the full name is on the page the row
  opens.
- **Old seasons.** Before 2016 the score boards use full scores, and the auto, teleop and
  endgame boards are not offered, as today. EPA leaders offers only the parts and bonus
  ranking points that year's game had.
- **Ties.** A tied match is neither an upset nor a blowout. It counts as half a win in win
  rates and ends a win streak.
- **Disqualifications.** A match where any team was disqualified is left out of Biggest
  upsets, Biggest blowouts and Closest playoff finishes. It still counts in a team's
  record, because the result stands.

## Choice for the owner: what happens to the Noteworthy tab

The six Noteworthy boards become the first six Match records. Two ways to treat the old
tab:

- **Move.** The Noteworthy tab leaves the Matches page, and old links to it open Match
  records with the same year and filters. The Matches page keeps its Upcoming tab, which
  exists only for the current season. For past seasons the Matches page has no other tab,
  so its header link would open Match records for that year. One place for every record;
  the Matches page becomes the page for matches still to be played.
- **Keep both.** The Noteworthy tab stays as it is and Records repeats its six boards. Nothing
  existing moves, but the same boards live in two places with two looks, and the phone
  layout must be built twice or Noteworthy stays broken on phones.

I recommend **Move**: it keeps one name and one place for each board, and it fixes
Noteworthy on phones without extra work.

## Choice for the owner: All time on three boards

All time needs one new computation over every match since 2002, run on the server; the
other sixteen boards need nothing of that size.

- **Build All time now** for Best records, Win streaks and Most matches played. Users get
  the lifetime boards people praised on Brennanbibic. Cost: one more prepared file of
  about 150 KB, recomputed when the season's results change.
- **Leave All time out** for now. Every board is season by season; the year list has no
  All time choice.

I recommend **building it now**: these are the boards people asked for, and the data is
already held.
