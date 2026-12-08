# Help on every page

The most repeated request in two years of Chief Delphi threads, from about 20 people, is
"explain what is on the page": the dots beside a match prediction, the yellow rows, the
colours, "Unitless" against "Normalized" EPA, why Rank on an event page is not the EPA
order, why a team's EPA fell after it won. This design answers those questions where they
come up, with one pattern used the same way on every page and tab.

There are two parts: the **help button** and **help panel** (the pattern), and the text
inside every panel. The complete text, page by page and tab by tab, is in
[help-content.md](help-content.md).

## The help button and the help panel

### What a user sees

Every tab on the site, and the match page, has one **help button**: a question-mark icon
with the word "Help", in the site's link blue. It always sits at the right-hand end of the
first title in the tab, whichever comes first of a heading or a table's title bar.

- **Above a table**, the first title is the table's title bar, so the help button joins
  the search, colour and download icons already there, at the right end. There is no
  icon on any column header.
- **On a tab that opens with a heading** (Simulation, Strength of Schedule, Match
  Predictions, the Figures tabs, Alliance Insights), it sits at the right end of that
  heading's line.
- **On the match page**, which has no tabs, it sits at the right end of the "Summary"
  heading line and covers the whole page.
- **On a tab with no title at all** (both Bubble Chart tabs, a team's season Overview, the
  Upcoming matches tab and both Compare tabs), a slim title line with the tab's name is
  added at the top, with the help button at its right end.

Teams page, Insights tab, at desktop width. The help button is the last item in the
table's title bar:

![Teams page with the help button in the table title bar, desktop](../images/help-button-teams-desktop.png)

The same at phone width. The title bar still fits on one line, and the button is as tall
as the icons beside it (40 pixels):

![Teams page with the help button in the table title bar, phone](../images/help-button-teams-phone.png)

On a page that is not a table, the help button sits at the end of the first heading line.
The match page, desktop and phone:

![Match page with the help button at the end of the Summary heading line, desktop](../images/help-button-match-desktop.png)

![Match page with the help button at the end of the Summary heading line, phone](../images/help-button-match-phone.png)

A tab that opens with a heading, the event Simulation tab, at phone width:

![Simulation tab with the help button at the end of its heading line, phone](../images/help-button-simulation-phone.png)

### What happens on a tap

Tapping the help button opens the **help panel** for that tab. The page behind it dims but
stays in place, so the reader can close the panel and find the column they just read
about.

- **On a computer** the help panel slides in from the right, 420 pixels wide and the full
  height of the window. Most of the table stays visible beside it.
- **On a phone** it rises from the bottom as a sheet, up to 85% of the screen tall, and
  scrolls inside itself. The page never scrolls sideways.
- It closes with the × button at its top right (44 pixels square, easy to hit), by tapping
  the dimmed page, or with the Escape key.
- The panel has a small "Help" label above its title, which is the tab's own title (Team
  Insights, Simulation, Match). Short sections follow, each led by the name of the column,
  colour or control it explains, written exactly as it appears on the page. Colour chips
  in the text are the same colours as the table cells.
- Each section that has more depth in the blog ends with a link to that exact paragraph of
  the blog, not to the top of a long post. Every panel ends with "New to EPA? Read the
  short introduction".

Event page, Insights tab, with the help panel open, on a computer and on a phone:

![Help panel for the event Insights tab, desktop](../images/help-panel-event-insights-desktop.png)

![Help panel for the event Insights tab, phone](../images/help-panel-event-insights-phone.png)

The match page:

![Help panel for the match page, desktop](../images/help-panel-match-desktop.png)

![Help panel for the match page, phone](../images/help-panel-match-phone.png)

The event Simulation tab:

![Help panel for the Simulation tab, desktop](../images/help-panel-simulation-desktop.png)

![Help panel for the Simulation tab, phone](../images/help-panel-simulation-phone.png)

### Edge cases

- **Old seasons.** Seasons before 2016 have no Auto, Teleop, Endgame or bonus ranking point
  figures, so those sections are left out of the panel. The names of the bonus ranking
  points change every season and are filled in for the season shown (Energized,
  Supercharged and Traversal in 2026; two names from 2016 to 2024).
- **The current season before Week 1.** The Teams panel adds a line saying the points are
  on a stand-in scale until Week 1 is played, and that only the order of teams means
  anything. It disappears once Week 1 results exist.
- **Past against current season.** A panel only explains the columns that the tab shows
  for that season: Unitless EPA for the current season, Normalized EPA for past ones.
- **A tab with nothing in it yet** (no upcoming matches, a simulation still loading, an
  event with no schedule) still has its help button, and the panel explains what will
  appear.
- **Several tables on one tab.** The Events Table tab has one table each for Ongoing,
  Upcoming and Completed events. Its help button sits on the first title, the heading of
  the first group; the panel covers all three tables.
- **Long event and team names** do not affect the help button: it sits on a line whose
  title is short and fixed ("Team Insights", "Simulation", "Summary").
- **Offline in the stands.** The help text arrives with the page itself, so once a page
  has loaded, its help panels open instantly and work without a signal.

## The help text for every page

Every page and tab has its own panel: Teams (Insights, Breakdown, Bubble Chart, Figures),
Events (Summary, Table), the event page (all nine tabs), the team page (the all-years
Summary, a season's Overview and Figures), the match page, Matches (Upcoming, Noteworthy)
and Compare (This Year, All Time). That is 23 panels. The full text is in
[help-content.md](help-content.md).

How the text is written:

- **For a student new to FRC statistics.** Plain words, active voice, one idea per
  sentence. Terms are defined once and then used the same way everywhere: EPA, Normalized
  EPA, Unitless EPA, RP columns, projection.
- **Short.** Each panel reads on a phone in about a minute, 150 to 280 words. Depth lives in
  the blog, one link away.
- **Shared sections.** Six explanations come up on many pages (what EPA is, the colours,
  the RP columns, negative numbers, how to read a match row, offseason events). Each is
  written once and appears word for word wherever it is needed, so the site never explains
  the same thing two ways.
- **Real 2026 examples.** For instance: at the 2026 California Northern State
  Championship, Ctrl-Alt-Defeat (9470) ranked 2nd with an EPA of 253.7 while Citrus
  Circuits (1678) ranked 6th with 274.3, which shows that Rank is not the EPA order. In
  Qual 25 at that event the red alliance won 617 to 294 but fell far short of its predicted
  835, so each red team's EPA dropped 14.2, while each team on the losing blue alliance
  gained 6.7.
- **Honest about limits.** The panels say where a number is only an estimate (projections,
  the simulation), where the site's figure differs from the official one (Ranking Score
  after a disqualification), and where a colour means nothing (three Breakdown columns,
  until that fault is fixed).

What the text answers, from the list of confusions in the threads:

| Confusion in the threads | Where the answer is |
|---|---|
| Dots beside a prediction | Shared section "Match rows": every match list, the event match tabs, a team's season |
| Yellow figures for teams that have not played | Teams Insights and event Insights, "Yellow rows" |
| "Unitless" against "Normalized" EPA, "1500" | Teams Insights, event Insights, team Summary, Compare All Time |
| Event Rank is by ranking points, not EPA | Event Insights, "Rank", with a 2026 example |
| EPA falls after a win | Match page and a team's season Figures, with a 2026 example |
| Cell colours | Shared section "Colours", and the RP cut-offs that differ from the key |
| Strength of schedule | SOS tab |
| Reading the simulation | Simulation tab, including why its predicted order can differ from the EPA column |
| EPA breakdown columns, "too low" tower numbers | Breakdown tabs: every figure is one team's share |
| Offseason EPA kept separate | Shared section "Offseason events": Events Summary, a team's season Overview |
| Win probability | Qual Matches and the match page: where it comes from, and that 100% is not certain |
| District view in the Bubble Chart | Teams Bubble Chart, "Filters" |

## Choice for the owner

### The help button: icon with a word, or icon alone

You suggested a small icon. The design adds the word "Help" beside it.

- **Icon and "Help" (recommended).** About 73 pixels wide. A reader who has never seen the
  site knows what it is without hovering, which matters on a phone, where there is no
  hover. It still fits the table title bar at phone width with room to spare.
- **Icon alone.** 40 pixels wide, the same as the search and download icons. Quieter, but
  it looks like the icons beside it, and the people asking "what does this mean" are the
  ones least likely to try an unlabelled icon.

### Fix six confusing things, or explain them

While checking every claim, I found six things on the site that are wrong or confusing in
themselves. The help text explains each one as it is today. Fixing them first would make
the help text shorter and the site clearer.

| What a user sees | What the help text says today | If fixed |
|---|---|---|
| On a Breakdown tab, Total Fuel, Teleop Fuel and Total Tower are blue for every team, even at -1.6 | "Ignore their colour" | Colours mean the same as in every other column; the sentence goes |
| The key under tables says "Key (Percentile)", but the RP columns are coloured by fixed cut-offs | Explains the two rules | A second, short key line for RP columns |
| The same figure is called "Normalized EPA" on some pages and "Norm EPA" on others | Uses both names where each appears | One name everywhere |
| Ranking Score can be higher than the official one after a disqualification (MadTown Robotics at the 2026 California Northern State Championship: 4.73 on the site, 4.33 official) | Says it can differ | Matches the official figure |
| The Simulation's EPA column is not the EPA the simulation used | Explains it with an example | Show the EPA the run used |
| The blog's EPA post describes an older update rule and an older way of predicting ranking points | Links only to the parts of that post that are still true | Update the post |

I recommend fixing the first three, which are small, and keeping the explanations for the
other three until they are worked on.
