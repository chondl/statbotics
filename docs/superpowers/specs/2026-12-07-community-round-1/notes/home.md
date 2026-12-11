# Home page: what is happening now

**Superseded in part on Thu 12-10.** The owner replaced this note's in-season layouts (one
to three event cards, event rows above four, "Your events", filters, the request for a
refresh) with one list of rows that open into cards, fed by two static files. The design
is stated in [the spec, item 4](../../2026-12-07-community-round-1-design.md#4-home-page-shows-what-is-happening-now)
and for the builder in
[the implementation overview](../implementation-overview.md#4-home-page). This note's
preseason section still stands; the rest is the record of the first design.

Today the home page is a splash: a picture, the line "Modernizing FRC Data Analytics", one
sentence about EPA and two buttons. It shows nothing about the events being played, so a
student in the stands who opens the site has to go to Events, find the right year, and find
the event.

![The home page today, desktop](../images/home-today-desktop.png)

The proposed home page follows the season the site is on (2027 today). Before that season
starts it shows the season ahead. Once the season starts it shows the events running now,
with the key facts for each directly on the page. When nothing is running, it shows the
next event.

## Terms used in this note

- The **season** is the year the site is on: the year its Teams and Events pages open to.
  Today that is 2027. The home page shows only that season's events. An event of an
  earlier year never appears, even if it is still being played.
- The **preseason state** is what the page shows from the day the site moves to a new
  season until the week of that season's first event.
- A **running event** is an event of the season whose dates, in the event's own time
  zone, include today. An event that finished months ago is not running, whatever its
  status says.
- An **event card** is the full block for one event: its stage, Recent matches, Upcoming
  matches and a Top 5 table.
- An **event row** is the one-line summary of an event: stage, latest result, the team at
  rank 1, and the next match.
- The **stage** says where the event is: "Not started", "Quals 44 of 54", "Alliance
  selection", "Playoffs" or "Finished".
- **Follow** is the star button on every event card and event row. A followed event shows
  under **Your events** at the top of the page. The browser remembers it; there are no
  accounts.
- The **Updated line** says when the data on the page last changed.
- The **intro band** is the short introduction to EPA with the Explore Teams and Read Blog
  buttons.
- A **break** is a gap of 20 minutes or more before the next scheduled match: lunch,
  overnight, or a field fault.
- **Projected EPA** is a team's rating before it has played in the season, carried over
  from its past seasons. It is shown as **Norm EPA**, the site's scale on which 1500 is an
  average team in any year.

## The states of the page, and when each applies

```mermaid
flowchart TB
  A["Site moves to the new season"] --> B["Preseason state"]
  B -->|"Monday of the week<br/>the first event starts"| C{"Any running event?"}
  C -->|"No"| D["No events running:<br/>next event"]
  C -->|"1 to 3"| E["Event cards"]
  C -->|"4 or more"| F["Your events as cards,<br/>other events as rows"]
```

- **Preseason state**: from the day the site moves to the new season until the Sunday
  before the week in which the season's first event starts. For 2027 the first event is
  ISR District Event #1, starting Sun 2027-02-28, so the preseason state runs until
  Sun 2027-02-21.
- **In season**, from Monday of the week the first event starts (Mon 2027-02-22) until the
  site moves to the next season: the page shows running events when there are any, and
  otherwise the next event. This covers the days between event weekends, and the
  offseason events of the same year after the last official event.
- Kickoff (when the game is announced in January) changes nothing on the page. Nothing on
  the preseason page depends on the game, and no ratings in 2027 points exist until
  matches are played.

## What every visitor sees first

The intro band sits at the top of every state of the page. On a desktop it keeps the
"Modernizing FRC Data Analytics" title, one sentence on what EPA is ("The Expected Points
Added (EPA) metric rates each team by the points it adds to its alliance's score."), and
the two buttons.
On a phone it keeps the sentence and the buttons and drops the title, so the content
starts about 200 pixels from the top. The picture is gone. A first-time visitor still
learns what EPA is and where to read more, but the introduction is no longer the whole
page.

Under it, the heading says what the page shows ("The 2027 season", "Events running now
(1)", "Your events (2)", "No events running") and, on the right, the Updated line:
"Updated 23:31, 2 min ago". The dot beside it is green while the data is less than 20
minutes old. If it is older and a match was due in that time, the dot turns amber and the
line reads "Updated 47 min ago. Results may be behind." The page reads new data every
minute while it is open, without reloading or losing the reader's place.

## Preseason: the season ahead

This is the page today, Tue 2026-12-08, with the mirror's real 2027 data.

![Preseason, desktop](../images/home-preseason-desktop.png)

The heading is "The 2027 season". The page has two cards.

The first card is the season's shape:

- Four figures: 224 events, 3,838 teams, 298 rookie teams, and the days to the first event
  (82 today).
- **Calendar by week**: one line per competition week, with the range of start dates, a
  bar for the number of events, the mix of event types ("18 district, 7 regional"), and
  where they are ("USA 20, Israel 3, Brazil, Mexico"). Each line opens the Events page for
  that week.
- **At a glance**: events by type, teams by country, and the Championship's dates and
  place.
- **First events**: the five earliest events with their start dates, and a link to all of
  the season's events.

The second card is about teams:

- **Top 10 projected teams**: the ten highest projected EPAs, shown as Norm EPA, each with
  the first event the team is registered for and its week. No sentence under the table
  explains the projection; the column header says Norm EPA.
- **Last season: 2026**: the champions (the Einstein-winning alliance of 4414, 1323, 4065
  and 1538), listed by number and name, and the top 5 teams by final 2026 EPA, in 2026
  points, with links to 2026's teams and events.

The site gives every 2027 team a stand-in EPA in points (split evenly over auto, teleop
and endgame) and stand-in ranking-point values. These numbers come from no game and the
page never shows them. Norm EPA is used instead because it does not depend on the game.

![Preseason, phone](../images/home-preseason-phone.png)

On a phone the four figures sit two by two, and each calendar line becomes a short block:
week, dates and bar on one line, the mix and places under it. In the projected teams
table the event names are cut with "…"; each is a link to the event.

## One event running

The mockup for this state uses real data from the FIRST Israel Off Season (`2026isios`)
as the mirror held it on Mon 12-07 at 23:31 PT, during its second day of qualifications.
It is **sample data** for "one event running". The page would not show this event today:
it belongs to 2026, and the site is on 2027.

![One event running (sample data), desktop](../images/home-one-desktop.png)

When one to three events are running, each gets a full event card. The card header gives
the event's name (a link to its event page), place, dates, number of teams and type, the
stage, and the Follow button. A thin bar under the header fills as qualification
matches are played.

The card has three parts, side by side on a desktop and stacked on a phone:

- **Recent matches**: the last three matches with a result, newest first, in the site's
  existing match-table style. Each shows both alliances, both scores, the predicted
  winner and its win probability. The probability is green with a check mark when the
  prediction was right and red with a cross when it was wrong, so a colour-blind reader
  can tell them apart. A match that was played but whose score is not posted yet stays in
  the list as "Quals 41, score not posted yet" rather than disappearing.
- **Upcoming matches**: the next three unplayed matches in schedule order, with the
  predicted winner, win probability and the expected start time ("about 23:31"). The time
  is the field's own estimate, which moves later when the event runs late, not the
  printed schedule.
- **Top 5 by rank**: the official standing, the top five teams by ranking points, with
  each team's record and EPA. Rank is what decides alliance selection, so it comes
  first; EPA beside it shows which leaders are strong and which have had an easy schedule.

Under the card: a Watch link when the event has a webcast, and "Open event page".

![One event running (sample data), phone](../images/home-one-phone.png)

On a phone the order is Recent matches, Upcoming matches, Top 5. Match rows are 60 pixels
tall and the Follow button 40, so each is a fair finger target. The page never scrolls
sideways at 390 pixels.

## A busy week

Built from real 2026 week 3 data as if it were Sat 03-21 at 10:30 PT, when 2026 was the
site's season: 38 official events were running at once. The reader follows two of them.

![A busy week, desktop](../images/home-busy-desktop.png)

With four or more running events, the page changes shape so that it does not become a
wall:

- **Your events** come first, each as a full event card.
- **Other events running now** follow as event rows, one line each on a desktop, in
  alphabetical order by name. Each row still shows key information directly: stage with
  its bar, the latest result with its prediction mark, the team at rank 1 with its record,
  and what is next ("Quals 3 at 10:38", "Break, Quals 15 at 11:00", "Playoffs about
  11:00").
- Above the rows sit the site's existing Country, State and District filters. The browser
  remembers the choice, so a Michigan reader who picks District "FIM" sees the 6 FIM
  events every time they return. Your events are never filtered out.
- Twelve rows show at first; the existing "Show More" button shows the rest.
- Tapping a row opens its event card in place under the row; tapping again closes it.

Getting to one's own event takes one of three routes: Follow it once and it is at the top
on every visit; set a filter once; or type in the search box in the header, as today.

![A busy week, phone: Your events first](../images/home-busy-phone.png)

On a phone each event row becomes a short block: name and Follow star, stage and bar, then
"Last", "Next" and "Rank 1" on their own lines.

![A busy week, phone: an event row opened into its event card, with a break](../images/home-busy-expanded-phone.png)

The opened row above is the ONT District McMaster University Event during its break. The
note "Break until about 11:30." sits above Upcoming matches, so a
reader knows the field has stopped on purpose rather than that the data is stuck.

## No events running, in season

This is the page on Mon 2027-02-22, the first day after the preseason state ends, with
the mirror's 2027 data. The next event is ISR District Event #1 (`2027isde1`),
Sun 02-28 to Tue 03-02. The same state appears on the weekdays between event weekends
and between offseason events later in the year.

![No events running, desktop](../images/home-none-desktop.png)

The **next event** is the season's event with the earliest start date after today. If
several start on that date, each gets a card, up to three; beyond three they show as event
rows, as in a busy week.

The Next event card shows:

- Name, place, dates, week and district, with "Starts in 6 days" as its stage and the
  Follow button.
- **Top 5 by EPA**: the five highest-rated teams registered, the same table a running
  event shows before it has rankings. Until the season's first matches are played the
  ratings are projected EPA, so the table shows Norm EPA, named in its column header.
  Once the season has started it shows EPA in points.
- **At a glance**: number of teams; strength as its place among the season's events by
  Top 8 EPA, the same measure as the Events page column ("124th of 190 events"); how many
  events share its week; and whether the schedule is posted.
- **Next to start after it**: the next five events with their start dates, and a link to
  the season's full events list.

![No events running, phone](../images/home-none-phone.png)

After the season's last event of the year, with no further event on the calendar, the
card is replaced by one line: "No more 2027 events are scheduled." with a link to the
season's events list.

## Behaviour in edge cases

- **Schedule not posted.** The event is running but has no matches: stage "Not started",
  Recent matches reads "No matches played yet", Upcoming matches reads "Schedule not
  posted yet", and the Top 5 becomes **Top 5 by EPA**, since there are no rankings.
- **Schedule posted, no match played.** Upcoming matches lists the first three; the row
  says "Quals 1 at 10:50".
- **Break.** A note "Break until about 11:30" sits above Upcoming matches; the event row's
  Next column says "Break, Quals 15 at 11:00" in orange. Overnight the note gives the day:
  "Break until Tue 08:00".
- **Between quals and playoffs.** After the last qualification match the stage is
  "Alliance selection". Under the last qualification match, Upcoming matches reads
  "Alliance selection, then playoffs about 12:30." The Top 5 keeps the final qualification ranking.
- **Playoffs.** Upcoming matches lists the next playoff matches once they are posted. The
  table is titled **Top 5 after quals**.
- **After the final.** The stage is "Finished" and Upcoming matches is replaced by the
  winning alliance's teams. The event stays on the page until the end of its last day in
  its own time zone, then leaves.
- **A score held back.** A match that was played but has no score yet appears in Recent
  matches as "score not posted yet" and never in Upcoming matches.
- **Very long names.** Event names wrap to two lines on an event card and are cut with
  "…" on an event row (the full name is the link to the event page). Team names in Top 5
  are cut to one line ("Desert Eagles in memory of Yehonatan Maimon" becomes "Desert
  Eagles in memory of…").
- **40 events at once.** Covered above. The page costs about the same to load as with one
  event; see the implementer note.
- **Offseason events of the season's year.** They count as running events like any other,
  with their real records and ranking points.
- **Events of an earlier year.** Never shown, even while being played after the site has
  moved to the new season. Their event pages still work from the Events page and search.
- **Old seasons.** Past seasons stay on the Events and Teams pages; the preseason state
  shows only the previous season's champions and top 5.
- **Times.** Times appear in the reader's own clock, as everywhere else on the site. The
  mockups show Pacific time.

## Choice for the owner: where the page's data comes from

**What it is.** In season the page needs, for each running event, its last three results,
next three matches and top five teams. In the preseason it needs the season calendar,
the top projected teams and last season's champions. The site already publishes one file
per event, which the event page uses, and season files used by the Events and Teams
pages.

**What the code would do with today's files.** At one event the page would load the
season's events list and the event's file, about 70 KB. On Sat 2026-03-21, with 38 events
running, it would load 38 event files, about 3.5 MB, before showing anything. That is too
much for a phone in a venue. The preseason state would load about 43 KB from three files
plus last season's team ratings, for which no small file exists.

**Option A: a new prepared "live now" file.** Each update cycle also writes one small file
holding exactly what the home page shows in its current state. Measured on the rebuilt
week 3 data: about 13 KB for 38 events, under 1 KB for one event; the preseason content
is about 2 KB. The page makes one request, and re-reads it each minute. Cost: new work in
the update cycle, and the file must be kept in step with the event page so the two never
disagree.

**Option B: no new file.** Event rows are built from the season's events list (about
10 to 40 KB) and show only the stage; full event cards are built from event files, which
the page loads only for followed events and for a row the reader opens (about 60 to 120 KB
each). Cost: event rows lose the latest result, rank 1 and next match, so a busy week no
longer shows key information directly on the page.

**Recommendation: A.** It is the only option that meets "key information directly on the
page" at 40 events and keeps the page light.

**Not known.** How the mirror behaves under competition-week load; the file's size in a
season with longer team names or more events (scales with the number of running events,
about 340 bytes each when compressed).
