# Playoff matches, alliances, EPA Change and event quick links

Design note for four changes to the mirror's match, event and team pages. Written
Tue 2026-12-08 and revised the same day after review. Every screenshot uses real data:
the 2026 California Northern State Championship (event key 2026cancmp, played Thu 04-09
to Sun 04-12), team 254 in 2026, the 2019 Silicon Valley Regional, the 2026 FIRST Chance
offseason event (4 alliances), Einstein 2026 and the 2026 New England District
Championship finals. The implementation details are in
[the implementer note](matches-implementation.md).

Terms used throughout:

- **Playoffs** are the matches after alliance selection. The site uses this word
  everywhere a user reads it; "elims" goes away from the screen.
- **Alliance number** is the number an alliance gets at selection, 1 to 8.
- **Division alliance** is an alliance that is a whole division's winning alliance. At
  Einstein and at the Michigan, New England, Ontario and Texas championship finals every
  alliance is one, and it is named after its division ("Daly", "Newsom"); it has no
  alliance number.
- **Alliance chip** is the small box in front of an alliance's three team numbers on a
  match table: "A1" to "A8" for a numbered alliance, the first three letters of the
  division for a division alliance ("DAL").
- **Upper bracket** and **lower bracket** are the two halves of the double-elimination
  bracket FRC has used since 2023. Losing in the upper bracket drops an alliance to the
  lower bracket; losing in the lower bracket eliminates it.
- **Win prediction cell** is the coloured cell at the right of a match row that names the
  predicted winner and its chance.
- **Phone match row** is the phone drawing of one match, defined once in the section of
  that name below.
- **EPA Change** is how far one match moved a team's EPA.
- **Win Event** is an alliance's predicted chance to win the playoffs.
- **Quick links** are the links beside an event's or team's title: **TBA**, **FIRST** and
  **Webcast**.
- **Being played**: an event is being played when today falls between the day before its
  start date and the day after its end date, in any season. It is the rule the event page
  already uses to keep its data fresh.

## 1. Playoff matches named and grouped as The Blue Alliance does

### What a user sees

The event tab "Elim Matches" is renamed **Playoff Matches**. Inside it, matches are
named the way The Blue Alliance names them and grouped under round headings.

Today:

![Playoff tab today, desktop](../images/matches-playoff-tab-today-desktop.png)

Proposed:

![Playoff tab proposed, desktop](../images/matches-playoff-tab-proposed-desktop.png)

What changed, row by row:

- **Names.** "Semis 4-1" becomes **Playoff Match 4**. "Finals 1-2" becomes **Finals 2**.
  These are the names The Blue Alliance shows on its event, team and match pages, and the
  numbers FIRST announces in the venue, so a student can match what they hear to what
  they read.
- **Headings.** One heading per round and bracket half, in the order the matches are
  played: Round 1; Round 2, lower bracket; Round 2, upper bracket; Round 3, lower
  bracket; Round 4, upper bracket final; Round 4, lower bracket; Round 5, lower bracket
  final; Finals. Each heading says in grey what is at stake: "loser is eliminated",
  "loser moves to the lower bracket", "winner goes to the Finals", "best of three". The
  Blue Alliance lists rounds only; the bracket half is added here because "can my team
  still play" is the question people in the stands ask.
- **Alliance chips.** Each side starts with its alliance chip, "A3" against "A6".
  Pointing at a chip, or reading it with a screen reader, gives "Alliance 3". This
  answers the Chief Delphi request for the alliance number in the playoff tab.
- **Everything else stays**: the video icon, bold winners, scores, score predictions,
  the win prediction cell, the accuracy line.

The same names are used in every place a playoff match appears:

| Place | Today | Proposed |
|---|---|---|
| Event's Playoff Matches tab | Semis 4-1 | Playoff Match 4 |
| Team's match list | Semis 4-1 | Playoff Match 4 |
| Match page title | Semis 4 Match 1 | Playoff Match 4 |
| Browser tab title | 2026cancmp_sf4m1 - Statbotics | Playoff Match 4 - 2026 FIRST California Northern State Championship - Statbotics |
| Noteworthy boards on the Matches page | 2026cancmp - sf4-1 | 2026cancmp Playoff Match 4 |
| Upcoming matches on the Matches page | Semis 4-1 | Playoff Match 4 |
| Matches page filter | Elims Only | Playoffs Only |

Qualification matches keep their names ("Quals 13"). An old link ending in
`#elim-matches` still opens the Playoff Matches tab.

### The 4-alliance bracket

Some events play a smaller double-elimination bracket of 4 alliances: in 2026, the
Michigan championship finals and 15 offseason events. Its rounds, as played at the 2026
FIRST Chance and the 2026 Michigan championship: Round 1 is Alliance 1 against 4 and 2
against 3; Round 2 is the upper bracket final (the two Round 1 winners, winner to the
Finals) and a lower bracket match (the two Round 1 losers, loser eliminated); Round 3 is
the lower bracket final (the loser of the upper final against the winner of the lower
match, winner to the Finals); then the Finals, best of three.

![4-alliance playoff tab, desktop](../images/matches-playoff-tab-4-alliance-desktop.png)

![4-alliance playoff tab, phone](../images/matches-playoff-tab-4-alliance-phone.png)

### Events whose alliances are divisions

At Einstein and at the Michigan, New England, Ontario and Texas championship finals, the
alliances are the winners of the event's divisions. There are no qualification matches
and no alliance selection, and The Blue Alliance names each alliance after its division.
The design follows that:

- **Chips** show the first three letters of the division, "DAL" against "NEW". For
  Einstein these are the same three letters FIRST uses for its division codes. Pointing at
  a chip gives the full name, "Daly". If two divisions of one event shared their first
  three letters, the chips would take as many letters as needed to differ.
- **Bracket and headings** are the same as for numbered alliances: Einstein plays the
  8-alliance bracket, Michigan the 4-alliance bracket, in the order The Blue Alliance
  lists the divisions.
- **The Alliances tab** heads its first column **Division** and lists each division's
  four robots.
- **The match page** says "Red: Daly vs Blue: Newton".
- **A team page** heads the event's playoff rows "Playoffs · Daly".
- **New England, Ontario and Texas** play only a best-of-three final between two
  divisions. Their Playoff Matches tab has one heading, "Finals · best of three, Newsom
  against Burns", and no rounds.

Einstein, Playoff Matches tab:

![Einstein playoff tab, desktop](../images/matches-division-playoffs-desktop.png)

![Einstein playoff tab, phone](../images/matches-division-playoffs-phone.png)

Einstein, Alliances tab after the event:

![Einstein Alliances tab, desktop](../images/matches-division-alliances-desktop.png)

![Einstein Alliances tab, phone](../images/matches-division-alliances-phone.png)

New England, 2-alliance finals:

![New England finals, desktop](../images/matches-division-finals-desktop.png)

![New England finals, phone](../images/matches-division-finals-phone.png)

Match page header at Einstein:

![Einstein match header, desktop](../images/matches-division-match-desktop.png)

![Einstein match header, phone](../images/matches-division-match-phone.png)

### The match page

The match page title becomes the match name, with the event under it, as today. A new
line under the title says the round and bracket half and which alliance is on each side.
The left and right arrows, which today work only for qualification matches, also step
through playoff matches in play order (Playoff Match 3, 4, 5, then Finals 1, 2, 3).

![Match page, proposed, desktop](../images/matches-match-page-proposed-desktop.png)

Today, for comparison:

![Match page today, desktop](../images/matches-match-page-today-desktop.png)

On a phone the title, event, round line and the two alliance labels stack:

![Match page, proposed, phone](../images/matches-match-page-proposed-phone.png)

Today on a phone the title breaks as "Semis 4 Match / 1":

![Match page today, phone](../images/matches-match-page-today-phone.png)

### Older seasons and every format

The mirror covers 2002 to now, and the playoff format changed several times. The design
follows The Blue Alliance's names for each format, so a match has the same name on both
sites. Counts are of The Blue Alliance's 2026 events (361 in all).

| Seasons | Format | 2026 events | Match names | Headings |
|---|---|---|---|---|
| 2023 to now | Double elimination, 8 alliances | 318: every regional, district event, district championship with qualifications and championship division, Einstein, 106 offseason events | Playoff Match 1 to 13, Finals 1 to 3 | Round 1 to Round 5 with bracket half, Finals |
| 2023 to now | Double elimination, 4 alliances | 16: the Michigan championship finals (division alliances) and 15 offseason events | Playoff Match 1 to 5, Finals 1 to 3 | Round 1 to Round 3 with bracket half, Finals |
| 2023 to now | Best-of-three finals between 2 division alliances | 3: New England, Ontario and Texas championship finals | Finals 1 to 3 | Finals |
| 2023 to now | A finals tied after three matches | any | Finals 4, 5, 6 | Finals; the extra matches carry "(Overtime)" after the name |
| Any season | A match replayed | any | Playoff Match 5 (Play 2), as The Blue Alliance writes it | Same round as the first play |
| 2002 to 2022, except 2015 | Best-of-three bracket of 8 alliances | none | Quarters 2 Match 1, Semis 1 Match 2, Finals 1 | Quarterfinals, Semifinals, Finals, each "best of three" |
| 2015 (except three offseason events) | Average-score playoffs: each alliance plays twice a round, the best averages go on | none | Quarters 1 to 8, Semis 1 to 6, Finals 1 and 2 | Quarterfinals, Semifinals: "ranked by average score"; Finals |
| 2017, 2018, 2019, 2022 Championship Einstein | Round robin of 6 division alliances, then a best-of-three final | 1 offseason event | Round Robin Match 1 to 15, Finals 1 to 3 | Round robin, Finals |
| Offseason and preseason events | Brackets of 2, 4 or 16 alliances, custom formats | 23 | Eighths 1 Match 1 for 16 alliances; The Blue Alliance's generic "Semis 1 Match 2" for custom formats | By level, as for 2002 to 2022 |

Round-robin Einstein is the one place the design departs from The Blue Alliance, which
labels those matches "Semis 1 Match 7" under a "Semifinals" heading although they are a
round robin. "Round Robin Match 7" says what the match is.

Alliance chips appear wherever The Blue Alliance has the alliances, which is every event
from 2010 on. Events from 2002 to 2009 have no alliance data at The Blue Alliance (none of
the six tried had any), so their playoff tables show no chips; nothing else changes.

A 2019 event with the proposed design:

![2019 playoff tab, desktop](../images/matches-playoff-tab-2019-desktop.png)

![2019 playoff tab, phone](../images/matches-playoff-tab-2019-phone.png)

### Colour of the win prediction cell

The win prediction cell is white until the match is played. After it, the cell turns
green or red by one of two rules, as the site does today on every page:

- **Event tabs, the Matches page, and a team page in the "Predicted Winner"
  perspective**: green when the predicted winner won, red when it lost.
- **A team page in the "Team" perspective, the default**: the cell shows the team's own
  prediction ("Win 97%", "Lose 1%") and turns green when the team's alliance won, red when
  it lost, whatever was predicted. So "Lose 1%" in green means the team was given a 1%
  chance and won. The perspective control above the team page's tables already says
  "Team (Green = Team Won Match)" and "Predicted Winner (Green = Correct Prediction)".

A tied match turns the cell red under both rules, because a tie is neither a correct
winner nor a team win. The mockups follow both rules exactly. Help text that explains the
colour must give both rules, or say which perspective it describes.

### Phone match row

Section 5 of the phone research found that a match table at phone width shows the red
alliance and cuts off the blue alliance and the scores. Every match table on a phone
(below 768 pixels) is drawn as follows, wherever it appears.

**Shape.** One match is one row, 64 pixels tall: two lines of 32 pixels, red on top
(background #FFEEEE), blue below (#EEEEFF), with a 1-pixel grey line (#D1D5DB) under the
row. The columns, left to right:

| Column | Width | Content |
|---|---|---|
| Match | 64 px (60 px when a value column is present) | The match name as a link, 12 px, centred, spanning both lines and wrapping ("Playoff / Match 4", "Quals 13") |
| Alliances | the rest of the width | Top line: the red alliance chip (playoffs only), then the three red team numbers in equal thirds, each a link 32 pixels tall. Bottom line: the same for blue. The winning alliance's numbers are bold; on a team page the team's own number is underlined |
| Scores | 46 px (44 px with a value column) | Top line the red score, bottom line the blue score, the winner's bold and the loser's light. In qualification matches the ranking-point dots follow the score as 7-pixel superscripts |
| Win Pred | 48 px (46 px with a value column) | One cell spanning both lines: the label ("Red" or "Blue"; "Win" or "Lose" on a team page) above the percentage, 12 px, coloured by the rule in "Colour of the win prediction cell" |
| Value (optional, at most one) | 46 px | One cell spanning both lines, 13 px, centred: a single number the page adds, such as EPA Change on a team page or a board's record value. Signed values are green (#15803D) for a gain and amber (#B45309) for a loss, with a "+" or a "−". A dash when there is no value |

**Header row.** Light grey (#F0F0F0), 12 px: "Match", "Alliances", "Scores", "Win Pred",
then the value column's own name ("EPA Change"), which may wrap to two lines.

**Group headings.** A full-width light grey row between groups of matches: the heading
in 14 px and its grey note in 12 px after it, wrapping when needed ("Round 2 · Lower
bracket · loser is eliminated").

**An unplayed match.** The Scores column becomes one cell spanning both lines that shows
the predicted start time, 11 px italic, wrapped as "Sun / 1:38 PM", in the reader's time
zone; a dash when there is no time. The win prediction cell is white.

**Left out on a phone.** The video icon and the predicted scores. Both are on the match
page, one tap away through the match name.

The mockups' stylesheet [`mock.css`](../mockups/matches/mock.css) draws this row with the
classes `.mt` (table; `.mt.has-chg` when a value column is present), `.hdr` and `.hb`
(header row), `.grp` (group heading), `.row`, `.name`, `.al.red` and `.al.blue`,
`.chip`, `.sc.red` and `.sc.blue`, `.time`, `.p2` (the win prediction cell) and `.chg`
(the value column), switching at 767 pixels.

Today, phone:

![Playoff tab today, phone](../images/matches-playoff-tab-today-phone.png)

Proposed, phone:

![Playoff tab proposed, phone](../images/matches-playoff-tab-proposed-phone.png)

Every match table on the site is drawn by the same piece of the site, so this layout
applies to qualification matches, team pages and the Matches page too. That is the
recommendation; see "Choice for the owner" below.

## 2. Alliances and playoffs before the first playoff match

### What is wrong today

The Alliances and Elim Matches tabs appear only once the event's data holds at least one
playoff match. At 2026cancmp the last qualification match was scheduled for 11:54 AM on
Sun 04-12 and the first playoff match for 1:35 PM. During that gap the alliances existed
but the tabs did not, until The Blue Alliance posted the playoff schedule and the mirror
read it. Two people reported this on Chief Delphi.

### Where the alliances come from

The mirror reads the alliances from The Blue Alliance itself, in the same update that
reads matches, and the page shows the mirror's copy. While anyone has a page of an event
that is being played open, the mirror checks The Blue Alliance at most every five minutes;
otherwise once an hour. So alliances appear on the page within about five minutes of The
Blue Alliance posting them. Today the reader's browser asks The Blue Alliance directly;
that request goes away.

If The Blue Alliance cannot be reached, the page keeps showing what the mirror last read:
the alliances if it had them, otherwise the waiting message. Nothing on the page depends
on the reader's browser reaching The Blue Alliance.

### What a user sees at each moment

| Moment | Alliances tab | Playoff Matches tab |
|---|---|---|
| Qualification matches still being played | Not shown | Not shown |
| Last qualification match played, alliance selection under way | Shown, with a short message (below) | Shown, with "The playoff bracket starts after alliance selection." |
| Alliances posted, playoff schedule not posted | The alliances, their EPA, and Win Event | Round 1 pairings with predictions; no times yet |
| Schedule posted, first match not played | As above | The Round 1 matches with their predicted start times |
| During the playoffs | As above, Win Event updated after each match; Record fills in | Played matches with scores; matches not yet played with their times. Later rounds appear as the bracket fills in |
| After the event | Record for each alliance; Win Event no longer shown | Complete, as in section 1 |
| An event that ended with no playoffs (some offseason events stop after qualifications) | Not shown | Not shown |

The two tabs are hidden while qualification matches are still being played so that the
tab row, already too long for a phone, does not grow with tabs that have nothing in them.

During alliance selection:

![Alliances tab during selection](../images/matches-before-playoffs-waiting-desktop.png)

The message reads: "Alliance selection is next. Qualification matches are over; the last
was Quals 120. The eight alliances appear here a few minutes after The Blue Alliance
posts them, with each alliance's EPA and its predicted chance to win the event. Reload the
page to check." It names the last match, not a time, because the mirror keeps the time a
match was scheduled, not the time it was played.

Alliances posted, schedule not posted:

![Alliances tab after selection, desktop](../images/matches-before-playoffs-alliances-desktop.png)

The Alliances table changes in four ways:

- The first column is headed **Alliance**, not "Rank", because it is the alliance number
  (**Division** at events whose alliances are divisions).
- A **Win Event** column comes right after the four teams, so that on a phone it is on
  screen without scrolling sideways. At 2026cancmp it gave Alliance 1 (254, 1323, 6238)
  more than 99%, and Alliance 1 won. Values under 1% show as "<1%".
- The EPA columns show each team's EPA after qualifications, which is what the playoff
  predictions use. Today the tab shows the EPA at the moment the page is read, which after
  the event includes playoff matches.
- A backup robot called in is listed as Pick 3 of its alliance. Today it is left out.

![Alliances tab after selection, phone](../images/matches-before-playoffs-alliances-phone.png)

The Playoff Matches tab at the same moment lists Round 1, which the bracket fixes by
alliance number (1 plays 8, 4 plays 5, 2 plays 7, 3 plays 6), with predicted scores and
win chances. The times show a dash until the schedule is posted.

![Playoff tab before the schedule, desktop](../images/matches-before-playoffs-bracket-desktop.png)

![Playoff tab before the schedule, phone](../images/matches-before-playoffs-bracket-phone.png)

### Win Event: where it is shown

Win Event is each alliance's chance to win the playoffs. The mirror works it out with the
very predictions it makes for each match, played through the whole bracket, so it always
agrees with the match predictions on the same page, in every season's scoring (the 2023
game capped scoring in a way a simple sum of EPAs gets wrong, which is why the work is not
done in the browser).

It is shown:

- from the moment alliances are posted until the last final is played,
- at events the mirror is still updating: this season's events, and the previous season's
  offseason events until Mon 12-28,
- for the 8-alliance and 4-alliance double-elimination brackets and for 2-alliance finals,
  that is, events from 2023 on.

After an event ends, and at every older event, the column is not shown; the Record column
gives each alliance's result. For 2015, round robins, brackets of 16 and custom formats
it is not shown at all.

### Events whose alliances are divisions

At Einstein and the Michigan, New England, Ontario and Texas championship finals there
are no qualification matches and no alliance selection. There:

- **Before any division has finished**: the Alliances and Playoff Matches tabs are not
  shown.
- **As divisions finish**: the Alliances tab appears with the divisions known so far and
  this message instead of the selection message: "Einstein is played by the eight
  division winners. Three divisions have finished. Each division's alliance appears here
  when its finals end. The bracket and predictions appear when all eight are known."
  (For the district championship finals the message names their own number of divisions.)
- **All divisions known**: as for numbered alliances, from "Alliances posted" on.

![Einstein while divisions finish](../images/matches-division-waiting-desktop.png)

Whether The Blue Alliance posts each division's alliance as its finals end, or all eight
together, has not been observed; the design works either way.

### Edge cases

- **Old events with no alliance data** (2002 to 2009): the Alliances tab is not shown;
  the Playoff Matches tab works from matches alone.
- **Events with 4 or 16 alliances, or a round robin**: Win Event is shown only for the
  formats listed above, not guessed for others.
- **An alliance whose teams have no EPA yet** (a week 0 event, an offseason event with
  new B robots): Win Event is computed from the EPA they have, which for a new robot is
  its starting EPA, as for every other prediction on the site.

## 3. EPA Change for each match

### Team page

Each event's match table on a team page gets an **EPA Change** column: how far that
match moved the team's EPA, signed, one decimal: "+13.4", "−2.6". Gains are green, losses
are amber; the sign carries the meaning for anyone who cannot tell the colours apart. Red
is not used, because on this site red means the red alliance.

Over each event's table, the event summary gains one line: **EPA: 331.7 → 343.4 (+11.7)**,
the team's EPA when the event started and when it ended.

Today:

![Team page event today, desktop](../images/matches-team-event-today-desktop.png)

Proposed:

![Team page event proposed, desktop](../images/matches-team-event-proposed-desktop.png)

The team's playoff rows also carry their alliance chips, and the playoff heading names
the team's alliance: "Playoffs · Alliance 1" ("Playoffs · Daly" at Einstein).

On a phone, EPA Change is the value column of the phone match row:

![Team page event proposed, phone](../images/matches-team-event-proposed-phone.png)

![Team page playoffs proposed, phone](../images/matches-team-playoffs-proposed-phone.png)

Today on a phone, for comparison:

![Team page event today, phone](../images/matches-team-event-today-phone.png)

(The mockups leave out the ranking-point dots beside qualification scores; they stay as
they are today.)

### Match page

A new **EPA Change** section sits between Summary and Match Breakdown. It shows the six
teams in two small tables, red and blue, each row with the team's EPA before the match,
after it, and the change. On a phone the two tables stack.

![EPA Change on the match page, phone](../images/matches-match-epa-change-proposed-phone.png)

The desktop version is in the match page screenshot in section 1. In Playoff Match 4 all
six teams lost EPA, including the blue alliance that won, because both alliances scored
about 75 points below the 566 predicted. That is the "why did EPA fall after a win"
question users ask, answered on the page where it arises.

### The event's match tables

The event's Qual Matches and Playoff Matches tabs do not get EPA Change. Six numbers per
row would not fit a phone, and the match page has them one tap away.

### What it shows in each case

| Case | EPA Change shows |
|---|---|
| Match not yet played | A dash |
| Qualification match | The change, often several points early in the season |
| Playoff match | The change, which is smaller: a playoff match moves EPA one third as much as a qualification match, and does not move the ranking-point parts of EPA at all |
| Playoff match where a whole alliance was disqualified, or a match whose points all came from fouls | 0.0: the site does not update EPA from such matches |
| A fourth robot on an alliance that played in a match (older seasons) | A dash: the site rates three robots per alliance |
| Offseason event | The change to that event's own EPA. The mirror computes a separate EPA inside each offseason event, starting from the team's season EPA, and offseason matches never move the season EPA. The event's summary says so: "Offseason: this event has its own EPA. Its EPA changes do not move the season EPA." |
| Old seasons, 2002 to 2015 | The change in total EPA, as for later years |

The offseason case, Chezy Champs 2026, where 254's event EPA went from 327.8 to 301.0:

![Team page, offseason event](../images/matches-team-offseason-proposed-desktop.png)

### Explaining it to a newcomer

The help control another designer is adding above tables carries this sentence for
EPA Change:

> EPA Change is how many points this match moved the team's EPA: up when its alliance
> scored more than predicted, down when it scored less, so it can fall after a win.
> Playoff matches count one third as much.

The match page repeats the short form under its heading.

## 4. Quick links

### What a user sees

Beside the event title, up to three links, each an icon with a word, so nobody has to
guess what an icon means:

1. **TBA**: the event on The Blue Alliance (exists today as a bare icon). Always shown.
2. **FIRST**: the event on FIRST's official results site, frc-events.firstinspires.org.
   Shown whenever The Blue Alliance gives the event a FIRST code. Every 2026 regional,
   district and championship event has one, and 108 of 134 offseason events do; of those 108, FIRST has a page for
   105, and the other 3 lead to FIRST's own "Team or Event Not Found" page.
3. **Webcast**: while the event is being played, The Blue Alliance's GameDay viewer, with
   a green dot for live. This holds for an event of any season, so a previous season's
   offseason event played in December keeps its live link. After the event, the recording
   of the last day's stream on YouTube, the day the playoffs were played.

Each link is a 36-pixel-tall rounded button, opens in a new tab, and has a full name for
screen readers and a hover title: "The Blue Alliance: event page", "FIRST: official event
page", "Webcast: recording of Sun 04-12".

Today:

![Event title today, desktop](../images/matches-event-links-today-desktop.png)

Proposed, five cases:

![Event quick links, desktop](../images/matches-event-links-proposed-desktop.png)

A link that does not exist is left out, not greyed:

- **FIRST** is left out when The Blue Alliance has no FIRST code for the event: 26
  offseason events in 2026, Chezy Champs and the FIRST Israel Off Season among them.
- **Webcast** is left out before an event is being played, for events with no webcast,
  and after an event whose stream was on Twitch, because Twitch deletes recordings after
  weeks. Most events before 2023 streamed on Twitch.

On a phone the links sit centred on one row under the title; all three fit at 390 pixels:

![Event quick links, phone](../images/matches-event-links-proposed-phone.png)

![Event title today, phone](../images/matches-event-links-today-phone.png)

Match 13 also links a "YouTube playlist". The Blue Alliance does not publish match
playlists, so there is no source for one. Each match's own video stays on its match page.

### Team page

The team page gets the matching pair: **TBA** (exists today as a bare icon) and
**FIRST**, the team's page on FIRST's results site for the year shown. FIRST has team
pages from 2015 on; for 2002 to 2014 it sends the reader to a general search page, so
the FIRST link is shown only for 2015 and later. Second robots at offseason events (such
as 604B) are not teams at FIRST and get no FIRST link.

![Team quick links, desktop](../images/matches-team-links-proposed-desktop.png)

![Team quick links, phone](../images/matches-team-links-proposed-phone.png)

## Choice for the owner: phone match row for every match table, or the playoff tab only

**What it is.** The phone match row in section 1 fixes the cut-off blue alliance and
scores that the phone research found.

**What the code does today.** One table drawing serves every match table: the event's
Qual Matches and Playoff Matches tabs, every event on a team page, and the Matches page's
Upcoming and Noteworthy lists. At phone width all of them show the red alliance and cut
off the rest; the team season page for 254 in 2026 is about 7,600 pixels tall.

**Options.**

1. *Every match table.* The phone match row appears wherever a match table is drawn. The
   work is the same as for option 2, because it is one drawing. Users see the same table
   everywhere. Qualification tables also show ranking-point dots beside the scores; the
   phone match row keeps them, smaller.
2. *Playoff tab only.* The drawing gets a switch that only the playoff tab turns on.
   Qualification matches and team pages stay cut off on a phone, and the site has two
   looks for the same kind of table.

**Recommendation.** Option 1. It costs no more work, fixes the most-visited broken table
(the team page), and keeps one look.

**Not known.** How the layout feels under a thumb on a real phone; the screenshots are
from a desktop browser narrowed to 390 pixels.
