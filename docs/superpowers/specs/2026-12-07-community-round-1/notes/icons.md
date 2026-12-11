# Team icons, team colours and the # column

**Superseded in part on Thu 12-10.** The owner replaced this note's icon delivery (one
image per list with an index, per-event files, single icon files) with one set of icon
files per season read by every page. See
[the implementation overview, section 5](../implementation-overview.md#5-team-icons-in-team-lists).
What a user sees is unchanged and approved.

Designer: `icons`. Four changes: team icons in team lists, team icons on the bubble
chart, team colours on the bubble chart, and a # column that counts the rows in the
order shown.

Mockups, one HTML file per view (the bubble chart files have a working checkbox):
[Teams table](../mockups/icons/teams-table.html),
[Teams table page 5](../mockups/icons/teams-table-page5.html),
[Teams table with search](../mockups/icons/teams-table-search.html),
[event Insights](../mockups/icons/event-insights.html),
[header search](../mockups/icons/header-search.html),
[event bubble chart](../mockups/icons/event-bubble.html) and
[on a phone](../mockups/icons/event-bubble-phone.html),
[Teams bubble chart](../mockups/icons/teams-bubble.html) and
[on a phone](../mockups/icons/teams-bubble-phone.html).
The implementer note is [icons-implementation.md](icons-implementation.md).

Terms used throughout:

- **Team icon**: the small square picture shown before a team number. It is the team's
  FIRST avatar, the 40 by 40 pixel image each team uploads to FIRST for the season.
- **Placeholder**: the empty light grey square shown in place of a team icon when a
  team has no avatar.
- **Team colours**: a team's two colours (a main colour and a second colour), taken from
  FRC Colors, a community list of team colours.
- **# column**: the new first column that counts 1, 2, 3 down the table in the order the
  rows are shown.

## 1. Team icons in team lists

### What a user sees

Every list of teams shows each team's icon just before its number. The icon is a small
square, 20 pixels on a computer and 16 pixels on a phone, with slightly rounded corners.
It sits on the same line as the number, so rows keep their height and a long table reads
as before.

![Teams table, California, sorted by Auto EPA, with team icons and the # column](../images/icons-teams-table-desktop.png)

Team icons appear in:

- the Teams page: the Insights and Breakdown tables;
- the event page: the Insights, Breakdown, Alliances, SOS and Simulation tables;
- the search box in the header, in its list of results;
- the team page, beside the team's name at the top (40 pixels on a computer, 32 on a
  phone);
- the Compare page: in the list for picking teams and on each chosen team;
- leaderboards and team lists on the home page, wherever they appear.

They do not appear in match tables, where six team numbers share a row, nor on the
match page.

![Event Insights table, 2026 Southern California State Championship, sorted by Auto EPA](../images/icons-event-insights-desktop.png)

![Search box results for "254", with team icons](../images/icons-header-search-desktop.png)

On a phone the icon is smaller and the Number column is no wider than today: the column
was already as wide as its heading, "Number". Tables that scroll sideways inside
themselves today still do, by the same amount.

![Event Insights table on a phone](../images/icons-event-insights-phone.png)

![Search box results on a phone](../images/icons-header-search-phone.png)

### Teams without an avatar

About one team in four has no avatar for the season (a sample of 200 teams for 2026
found 149 with one). Those teams get a placeholder: an empty light grey square of the
same size. The placeholder keeps every number in the column lined up and does not draw
attention. In the event table above, team 2659 (RoboWarriors) has no avatar.

### White avatars

Some teams draw their avatar in white on a clear background, for display on the
coloured screens at events. On the site's white page such an icon would vanish, so it is
shown on a dark grey square instead. About 3 in 100 avatars are like this, including
team 4414 (HighTide), the top team of 2026.

### Which season's icon

A page about a season shows the icons from that season. A team with no avatar that
season shows its most recent earlier one. FIRST avatars began in 2018, so pages for
seasons before 2018 show each team's 2018 icon, or the placeholder. The search box, which
lists every active team, shows the current season's icons.

Second robots at offseason events, such as 604B, show the icon of their team (604).

### Speed

Team icons arrive in one file per list, not one per team:

- An event page loads one small picture holding the icons of all the event's teams
  (about 41 KB for 60 teams). Every table and the bubble chart on the event page use it.
- The Teams page loads one picture holding every icon of the season (about 2 MB). Its
  tables and its bubble chart use it, so sorting, filtering and paging show icons at
  once, with no flicker.
- Places that show one team or a handful (the team page, the search box, the Compare
  page) load each icon on its own, about 1 KB each.

Each of these is kept by the browser. A second visit downloads nothing for icons until
an icon changes, which for most teams is once a season or never. On a very first visit,
the table draws straight away with placeholders and the icons fill in together when
their picture arrives. "Choice for the owner" below covers the size of the Teams page
picture.

## 2. Team icons on the bubble chart

### What a user sees

The bubble chart, on the Teams page and on the event page (tab Bubble Chart), draws each
team as its team icon instead of a dot. A checkbox below the chart, **Show team icons**,
is ticked by default. Clearing it draws dots in team colours (section 3). The setting is
remembered on that device, for both pages.

![Event bubble chart with team icons, hovering team 3476](../images/icons-event-bubble-on-desktop.png)

- **Size.** Icons are 20 pixels on a computer and 12 pixels on a phone. The team numbers
  above the strongest teams stay as they are today.
- **Overlap.** Stronger teams are drawn on top of weaker ones, so the teams at the top
  right, the ones people look for, are never hidden.
- **Hover and tap.** Pointing at a team, or tapping it on a phone, enlarges its icon to
  40 pixels and shows the box with the team's values, now headed by its icon, number and
  name. Tapping elsewhere closes it.
- **No avatar.** A team without an avatar is drawn as the placeholder, the same grey
  square as in the tables.
- **The size axis.** When a column is chosen for Z-Axis, icon size follows it, from 12
  to 32 pixels on a computer and 8 to 20 on a phone, so bigger still means more.

### A crowded chart

The Teams page chart plots every team that has played, 3,666 teams for 2026. Thousands of
icons on top of each other would be a smear. When more than 150 teams are on the chart,
only the 150 standing out furthest on either axis are drawn as icons, and the rest stay
as today's light blue dots underneath. Zooming in (drag a box on the chart) recounts the
teams in view, so a zoomed area of 150 teams or fewer shows every one as an icon. On a
phone the limit is 40.

![Teams page bubble chart with team icons for the 150 standout teams](../images/icons-teams-bubble-on-desktop.png)

### On a phone

Today the chart on a phone is 351 by 197 pixels, too short to tell icons apart. On a
phone the chart becomes square, as tall as it is wide. The page still does not scroll
sideways, and the checkbox row is 44 pixels tall, easy to hit with a finger.

![Event bubble chart on a phone, with team icons](../images/icons-event-bubble-on-phone.png)
![Teams page bubble chart on a phone, with team icons](../images/icons-teams-bubble-on-phone.png)

For comparison, the chart today:

![Event bubble chart today](../images/icons-today-event-bubble-desktop.png)
![Event bubble chart on a phone today](../images/icons-today-event-bubble-phone.png)

## 3. Team colours on the bubble chart

### What a user sees

With **Show team icons** cleared, each team is a dot in its team colours: the main colour
fills the dot and the second colour forms a ring around it. A thin dark edge around every
dot keeps white and yellow teams visible on the white chart. When a team's main colour
is close to white, the two colours swap places, so the dot never looks hollow. A line
under the checkbox credits the source: "Team colors from FRC Colors".

![Event bubble chart with team colours](../images/icons-event-bubble-off-desktop.png)
![Teams page bubble chart with team colours](../images/icons-teams-bubble-off-desktop.png)
![Event bubble chart with team colours on a phone](../images/icons-event-bubble-off-phone.png)
![Teams page bubble chart with team colours on a phone](../images/icons-teams-bubble-off-phone.png)

Dots are 12 pixels across on a computer, slightly larger than today's 10, so the two
colours can be told apart. With a Z-Axis column chosen, dots follow it as today but are
never smaller than 6 pixels.

### Teams without colours

FRC Colors has colours for about 3 in 4 of 2026's teams, nearly all of them teams with an
avatar. A team without colours keeps today's light blue dot. On the 2026 Southern
California State Championship chart, 59 of 60 teams have colours.

## 4. The # column

### What a user sees

Team tables get a first column headed **#**. It counts 1, 2, 3 down the table in the
order the rows are shown, after the page's filters. A user who filters the Teams page to
California and sorts by Auto EPA reads "7" beside their team and can say "we are 7th in
auto in California".

The # column looks different from the two ranks that already exist, so nobody mixes them
up:

- It is the first column, before Number. Its heading and numbers are small and grey, not
  black, like a row count in a spreadsheet.
- Its heading cannot be clicked to sort. Pointing at it shows "Position in this list as
  sorted and filtered".
- **EPA Rank** on the Teams page stays as it is: the team's world rank by EPA, the same
  whatever the sort or filter. **Rank** on the event page stays the event's ranking by
  ranking points.

![Teams table today, sorted by Auto EPA, for comparison](../images/icons-today-teams-table-desktop.png)

### Rules

- **Sorting.** Clicking any column heading renumbers the rows from 1 in the new order.
  Sorting from low to high counts from the lowest. With no heading clicked, the # column
  follows the table's normal order: EPA on the Teams page, Rank on the event page.
- **Ties.** Teams with the same shown value in the sorted column share a number, and the
  next number is skipped: 46, 47, 47, 49. The phone image below shows such a tie. A user
  sorted by Auto EPA can then say "tied 47th".
- **Paging.** Numbering runs across pages: rows 41 to 50 show 41 to 50, not 1 to 10.
- **Filters.** The page's filters (country, state, district and the eye button that
  hides teams yet to play) decide which teams are counted. Changing one renumbers.
- **Search.** Typing in the table's search box narrows the rows but does not renumber.
  Each team keeps the number it has in the full list, so a user can search for their own
  team and read its position at once.

![Searching "Penguin" in the California list keeps each team's position](../images/icons-teams-search-desktop.png)

![Teams table on a phone, page 5, with a tie at 47](../images/icons-teams-table-phone.png)

- **CSV download.** The downloaded file starts with a # column and lists the rows in the
  order shown, all pages of them. When a search is active the file holds the matching
  rows, each with its full-list number. Today the file ignores the sort.
- **On a phone** the # column adds about 24 pixels to a table that already scrolls
  sideways inside itself. The page itself does not get wider.

### Which tables

The Teams page's Insights and Breakdown tables, and the event page's Insights,
Breakdown, SOS and Simulation tables. The Alliances table does not get it, since its rows
are already numbered alliances, and neither do match tables nor the events list.

## Choice for the owner: how the Teams page gets its icons

The Teams page lists up to 3,666 teams (2026), in any order the user sorts. Two ways to
deliver their icons:

- **One season picture (recommended).** About 2 MB, one download, the first time anyone
  on that device opens the Teams page in a season, and again only when an icon changes
  (the picture is rebuilt at most once a day). Afterwards every sort, filter, page and the
  bubble chart show icons at once. Cost: on a slow phone connection at an event, the
  first visit takes a few extra seconds before the icons appear; the table itself is not
  delayed. For scale, the Teams page already downloads 630 KB of team data for 2026.
- **One small file per team.** About 1 KB per team shown: 10 for the default 10 rows, 100
  for 100 rows, 150 for the bubble chart's standout teams. Cost: each sort or new page
  shows rows whose icons appear a moment later, one by one, and a 100-row page makes 100
  requests.

The recommendation is the season picture, because it is the only way to meet "sorting
never flickers" and "a table of 100 rows does not make 100 requests" together.

## Choice for the owner: using FRC Colors

FRC Colors publishes its code under the Apache 2.0 licence but states no terms for its
colour data. The design copies all team colours once a day into the site's own files,
never from a visitor's browser, and credits FRC Colors under the chart. Two ways:

- **Go ahead with the credit line and send its author a courtesy note** (recommended).
- **Ask its author first and wait for a yes.**
