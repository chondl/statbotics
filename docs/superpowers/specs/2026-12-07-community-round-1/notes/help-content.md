# Help panels: the complete text

This is the text of every help panel, organized by page and tab, as it would ship. The
pattern that shows it (the help button and the help panel) is described in
[help.md](help.md). Every claim was checked against the site's code and the live mirror;
[help-implementation.md](help-implementation.md) lists the checks and the figures behind
each example.

## How to read this file

- Each panel starts with its title, shown at the top of the help panel.
- **Bold lead-ins** start the sections inside the panel.
- *[2016 on]* marks a section hidden for seasons before 2016, which have no Auto, Teleop,
  Endgame or RP figures. *[current season]* and *[past seasons]* mark sections shown only
  for that kind of season. "Current season" means the season the site treats as current
  (2027 today).
- `{RP names}` is filled in from the season's ranking point names. For 2026 it reads
  "Energized RP, Supercharged RP, Traversal RP"; seasons from 2016 to 2024 have two.
- "Shared:" means the panel includes that shared section here, word for word.
- Chip names in code style, such as `top 1%`, are drawn as the real color chips.
- Every panel ends with the shared footer.
- Each panel is written to be read on a phone in about a minute: 150 to 280 words with
  its shared sections.
- The blog anchors these links need are listed at the end.

## Shared sections

Written once so that the same thing is always explained the same way.

### Shared: EPA

**EPA** (Expected Points Added) estimates how many points a team adds to its alliance's
score in a typical match, leaving out penalty points. Add three EPAs to get an alliance's
predicted score. [How EPA works](/blog/intro#how-does-the-epa-model-work)

### Shared: Colors

**Colors** place each number among every team this season, not only the teams shown:
`bottom 25%`, no color for the middle half, `top 25%`, `top 10%`, `top 1%`. RP columns
use fixed cutoffs instead: `0.5 and up`, `0.75 and up`, `above 1`. The palette button
turns colors off. [What the colors mean](/blog/intro#what-do-the-colors-mean)

### Shared: RP columns *[2016 on]*

**RP columns** ({RP names}) show how much a team helps its alliance earn each bonus
ranking point. They are not chances. Add the three partners' values: 0.5 means about a 50%
chance, 1.0 about 88%, 0 about 12%.

### Shared: Negative numbers *[2016 on]*

**Negative numbers.** A small negative figure, like -0.9, means the team adds close to
nothing in that part of the game. Read it as zero.

### Shared: Match rows

**Match rows.** Bold marks the winner in Scores and the favorite in Score Preds. A dot
(●) after a score is a bonus ranking point: earned, after an actual score; more likely
than not, after a predicted one. Playoff predictions have no dots, because playoffs award
no ranking points. Win Pred shows the favorite and its chance of winning, and stays white
until the match is played. Then it turns green if the favorite won and red if it lost or
the match was tied. On a team page in the Team perspective, Win Pred shows this team's own
chance ("Win 97%", "Lose 1%") and turns green when the team's alliance won and red when it
lost or tied, whatever was predicted. Before a match is played, Scores shows its expected
start, in your time zone.

### Shared: Offseason events

**Offseason events.** Each team starts an offseason event from its end-of-season EPA, and
its EPA moves only inside that event. Offseason matches never change a team's season EPA,
record or rank, because those events often change the rules.

### Shared: Footer

New to EPA? [Read the short introduction](/blog/intro)

---

## Teams page

### Insights tab

**Panel title: Team Insights**

Every team this season, best EPA first.

Shared: EPA

**Auto, Teleop and Endgame EPA** *[2016 on]* split EPA by period of the match.

Shared: RP columns

An RP almost no alliance earns, like the 2026 Traversal RP, leaves every team near the
same low value. *[2016 on]*

**Normalized EPA** *[past seasons]* puts every season on one scale: 1500 is about average,
1800 about the top 1%, 2000 an all-time great season. HighTide (4414) led 2026 with an EPA
of 356.9, which became 1997. [Normalized EPA](/blog/epa#year-normalized-epa)

**Unitless EPA** *[current season]* turns EPA into the same 1500-centered scale with a
fixed formula based on Week 1 scores, so it can run past 2000. Once the season is over,
this column shows Normalized EPA instead. [Unitless EPA](/blog/epa#unitless-epa)

**EPA Rank** ignores filters. **Record** includes playoffs but not offseason events;
Winrate counts a tie as half a win.

Shared: Colors

**Yellow rows** are teams with no matches yet this season. Their EPA is a projection: 70%
from their last season's Normalized EPA, 30% from the one before, pulled 40% of the way
toward 1450 (rookies start at 1450). Their own results take over within a few matches.
*[current season:]* Hide Projections removes these rows.
[Team history](/blog/intro#what-other-factors-does-the-epa-model-consider)

**Before Week 1** *[current season, until Week 1 results exist]*: EPA points are on a
stand-in scale. Compare teams by order, not by the numbers.

Shared: Footer

### Breakdown tab *[2024 to 2026 seasons]*

**Panel title: EPA Breakdown**

Each team's EPA split into the scoring actions of this season's game. Every figure is in
points and, like EPA, is one team's share of its alliance's score, so it looks small next
to alliance totals.

**2026 columns** *[2026 only]*. Fuel columns are fuel points in each period. First Shift
Fuel covers shifts 1 and 2, Second Shift Fuel shifts 3 and 4. Teleop Fuel already includes
Transition, both shifts and Endgame Fuel, so do not add Teleop Fuel to Endgame Fuel. Tower
columns are tower points. Total Points is Total Fuel plus Total Tower.

**Columns** *[2024 and 2025]*. Each column is one scoring action of that season's game,
grouped under the headings above the column names.

**Colors** compare each cell with all teams' values in that column this season, using
the key below the table. *[2026, until fixed:]* Total Fuel, Teleop Fuel and Total Tower
show blue for every team; ignore their color.

Shared: Negative numbers

[Component EPA](/blog/epa#component-epa)

Shared: Footer

### Bubble Chart tab

**Panel title: Bubble Chart**

Each team is drawn as its team icon, or as a dot in its team colors when Show team icons
is cleared, placed by two of its numbers this season. On a crowded chart only the teams
that stand out most are drawn as icons; the rest are light blue dots.

**Axes.** *[2016 on]* By default, across is Teleop EPA and up is Auto + Endgame EPA, so
stronger teams sit further up and right. Each faint diagonal line joins points with the
same total EPA; lines further from the bottom-left corner mean a higher total.
*[before 2016]* By default, across is EPA and up is Wins.

**Menus.** X-axis and Y-axis choose what to plot. Z-axis sets the size of each team;
Constant makes every team the same size.

**Labels.** Team numbers appear beside teams in the top 50 on either axis. Point at or
tap a team to see its values.

**Zoom.** Drag across an area to zoom in. Reset zoom goes back.

**Filters.** Country, State and District narrow the chart to one area. Teams with no
matches yet are hidden; the note above the chart says how many and can show them.

Shared: Footer

### Figures tab

**Panel title: Team EPA Over Time**

Pick teams to draw how their EPA changed, match by match, through the season.

**Reading the lines.** Each point is a team's EPA after the match named when you point at
it. Start is its EPA before its first match; End is its EPA now, or at season's end.

**Buttons.** The podium adds the three best teams for the chosen measure. The % button
puts the bottom axis in share of the season, so teams with different numbers of matches
line up. The menu switches between EPA, Auto, Teleop, Endgame and RP EPA.

**Why lines rise.** Teams improve their robots through a season, scores rise, and EPA
rises with them. HighTide (4414) went from 113.7 before its first 2026 match to 356.9 at
the end.

Shared: Footer

---

## Events page

### Summary tab

**Panel title: Events**

Every event this season, grouped as Ongoing, Upcoming and Completed. Each card shows the
week and dates; an ongoing card also shows how far the event has got. Each group shows up
to 50 events; Show all (for example "Show all 239") lists every event in the group.

**Order.** Ongoing lists events playing matches first, then the strongest field. Upcoming
lists the soonest first and Completed the most recent first. Events with the same date are
listed strongest first, by the average EPA of their teams.

**Weeks.** Week 8 is the FIRST Championship. Offseason marks events after the season.

Shared: Offseason events

Shared: Footer

### Table tab

**Panel title: Event Insights**

One row per event, strongest field first. Ongoing, Upcoming and Completed events each get
a table.

**EPA columns.** Max EPA is the best team's EPA. Top 8 EPA is the 8th-best team's, so it
shows how deep the top of the field is. Top 24 EPA is the 24th-best team's: eight
alliances of three need 24 teams. Mean EPA averages every team. At the 2026 California
Northern State Championship they were 343.4, 201.0, 125.5 and 119.7. A finished event uses
each team's EPA after the event; an upcoming one, its EPA today.

**Colors** use the team color key: a blue Top 8 EPA means the 8th-best team there is in
the top 1% of all teams.

**More columns.** The + button adds date, location, Matches, Accuracy and MSE. Accuracy is
the share of played matches the favorite won. MSE measures how far the win chances were
from what happened: 0 is perfect, 0.25 no better than calling every match 50–50. The
California Northern State Championship scored 80.9% and 0.117.
[Predictive power](/blog/models#predictive-power)

Shared: Footer

---

## Event page

### Insights tab

**Panel title: Team Insights**

Every team at this event, with its EPA after its latest match here (or today, before the
event starts).

**Rank** is the official ranking. It orders teams by ranking points (RPs), not by EPA. At
the 2026 California Northern State Championship, Ctrl-Alt-Defeat (9470) ranked 2nd with an
EPA of 253.7, and Citrus Circuits (1678) 6th with 274.3.

**Ranking Score** is RPs per qualification match. It skips matches where a team was
disqualified, so it can be higher than the official figure. **Record** and **RPs** count
qualification matches only.

Shared: EPA

**Normalized EPA** *[past seasons]* puts EPA on a scale that is the same every season: 1500 is
about average, 1800 about the top 1%. [Normalized EPA](/blog/epa#year-normalized-epa)

**Unitless EPA** *[current season]* puts EPA on the same 1500-centered scale with a fixed
formula. [Unitless EPA](/blog/epa#unitless-epa)

Shared: RP columns

Shared: Colors

**Yellow rows** are teams at their first event of the season, before rankings exist.
Their EPA is a projection from past seasons.

Shared: Footer

### Breakdown tab *[2024 to 2026 seasons]*

**Panel title: EPA Breakdown**

The same text as the Teams page Breakdown panel, except the first sentence, which reads:

Each team's EPA at this event, after its latest match here, split into the scoring
actions of this season's game.

### Bubble Chart tab

**Panel title: Bubble Chart**

Each team at this event is drawn as its team icon, or as a dot in its team colors when
Show team icons is cleared, placed by two of its numbers here.

**Axes.** *[2016 on]* By default, across is Teleop EPA and up is Auto + Endgame EPA, so
stronger teams sit further up and right. Each faint diagonal line joins points with the
same total EPA; lines further from the bottom-left corner mean a higher total.
*[before 2016]* By default, across is EPA and up is Wins.

**Menus.** X-axis and Y-axis choose what to plot, including Rank (the official ranking)
and RPs / Match. Z-axis sets the size of each team; Constant makes every team the same
size.

**Labels.** Team numbers appear beside teams in the top 50 on either axis, which at most
events is nearly every team. Point at or tap a team to see its values.

**Zoom.** Drag across an area to zoom in. Reset zoom goes back.

Shared: Footer

### Qual Matches tab

**Panel title: Match Predictions**

Every qualification match, with the prediction made before it and the result. Tap a match
for its full breakdown.

**Accuracy** is the share of played matches the favorite won. Across 2026 it was 79%.
*[2016 on]* Each RP accuracy counts every alliance in every match: right when the RP was
given better than even odds and earned, or worse odds and not earned.

Shared: Match rows

**Predictions.** A predicted score is three EPAs added together, plus an allowance for
penalty points (about 4% in 2026). The win chance comes from the gap between predicted
scores: in 2026 a 30-point gap meant about 61%, a 100-point gap about 81%.
[How to use EPA](/blog/intro#how-can-i-use-the-epa-model)

Shared: Footer

### Alliances tab

**Panel title: Alliance Insights**

The playoff alliances, in alliance order (Alliance). At events whose alliances are
divisions, the first column is Division.

**Total EPA** adds the captain, the first pick and the stronger of the second and third
picks, because only three robots play in a match. Each team's EPA is its EPA after
qualifications, the one the playoff predictions use. At the 2026 California Northern
State Championship, alliance 1 (254, 1323, 6238) had a Total EPA of 825 and won the event.

**A dash in an EPA column** means that team did not play in any match at this event, so
there is no EPA for it here. You see this at Einstein, where each alliance brings four
teams and some alliances play the same three every match. In 2026 Archimedes never fielded
3006, so its Pick 2 EPA is a dash.

**Win Event** is the alliance's chance of winning the playoffs, from the same predictions
as every match, played through the whole bracket. It is shown from the moment every
alliance is formed until the last final is played. During alliance selection the table
shows the picks The Blue Alliance has posted so far.

**Record** is the alliance's playoff wins, losses and ties, from The Blue Alliance.

**Colors.** Team EPA cells use the season color key. Total EPA is compared with 2.5
times the single-team cutoffs.

**Alliance Bar Chart** stacks each alliance's captain, first pick and second pick EPA.

Shared: Footer

### Playoff Matches tab

**Panel title: Match Predictions**

Every playoff match, with the prediction made before it and the result. Tap a match for
its full breakdown.

**Accuracy** is the share of played playoff matches the favorite won.

Shared: Match rows

**Playoffs and EPA.** A playoff match moves EPA a third as much as a qualification match,
because the same three teams play together every time and it is hard to tell who did what.
[Quals vs playoffs](/blog/intro#what-other-factors-does-the-epa-model-consider)

Shared: Footer

### Figures tab

**Panel title: Figures**

**Top 16 Teams by EPA** shows the 16 teams with the highest EPA here. *[2016 on]* Each bar
splits into Auto, Teleop and Endgame.

**Team EPA vs. Rank** places each team by official rank (across) and EPA (up). A team high
on the chart but far to the right ranked lower than its EPA suggests; the SOS tab can help
explain why.

**Team EPA Over Time** draws the EPA of the teams you pick after each qualification match
here. The podium button adds the three best teams.

Shared: Footer

### Simulation tab

**Panel title: Simulation**

The simulation plays out the qualification matches 1,000 times (change it in the Run box)
and counts where each team finishes. Results change a little every run.

**Simulate from.** Drag the slider to pick a starting point. Matches before it keep their
real results; the rest are simulated. Before Schedule Release uses random schedules;
Schedule Release uses the real one with nothing played.

**Each simulated match** picks a winner with the same win chance as the match predictions,
from each team's EPA at the starting point, and draws bonus RPs from the RP chances. EPAs
stay fixed through a run, so it cannot foresee a robot improving or breaking.

**Columns.** Predicted Rank orders teams by Mean Rank, their average finish. 5% Rank and
95% Rank hold the middle 90% of finishes: 1 and 6 means 1st to 6th in 9 runs out of 10.
Mean RPs is the average RP total. The + button shows P(1), P(2) and so on: the share of
runs finishing in each place.

**The EPA column** is each team's EPA now (or after the event), not the EPA the run used.
At the 2026 California Northern State Championship, Before Schedule Release puts Citrus
Circuits (1678) first: it arrived with the highest EPA, 358.7, and left with 274.3.

Shared: Footer

### SOS tab

**Panel title: Strength of Schedule**

How much a team's schedule helped or hurt it, compared with random schedules at the same
event. It says nothing about how good the team is.

**Scores** run from 0 to 1. Higher means harder than most random schedules; 0.5 is
typical. `above 0.67` marks the hardest third and `below 0.33` the easiest.

- **RP Score**: the share of random schedules that would have given the team at least as
  many RPs as its real one.
- **Rank Score**: the same, for average rank.
- **EPA Score**: partners against opponents. Strong partners and weak opponents score low.
- **Composite Score**: the average of the three.

**Using EPAs from.** Before Event uses the EPAs teams arrived with: how the schedule looked
when it came out. After Event uses the EPAs they left with: how hard it turned out.

**Details.** The + button adds the simulated RPs and rank on random and real schedules,
and average partner and opponent EPA. Results change a little every run.
[Strength of schedule](/blog/sos#methodology)

Shared: Footer

---

## Team page

### Summary (year menu set to Summary), Overview tab

**Panel title: Team Summary**

**Normalized EPA over Time** shows the team's Normalized EPA for each season. It ranks a
team against everyone that season, so it compares fairly across years even though every
game scores differently. The flat Baseline at 1500 is about average; 1800 is about the top
1%. [Normalized EPA](/blog/epa#year-normalized-epa)

**Years Summary.** EPA Rank is the team's place by EPA at the end of each season,
worldwide and in its country, district and state. EPA Percentile is the share of teams at
or above it, so smaller is better: Popcorn Penguins (6238) finished 2026 360th worldwide,
shown as 9.7%, the top 9.7%.

**The current season** is a projection until the team plays its first match.

Shared: Footer

### Season page (a year chosen), Overview tab

**Panel title: Season Overview**

**EPA boxes.** The colored boxes are the team's EPA this season: Auto, Teleop, Endgame
and Total. The blue boxes rank it by EPA worldwide, in its country, district and state;
tap one to see that list.

**Offseason line.** The team's EPA at each offseason event. It never changes the season
EPA.

**Each event** shows the team's official rank there, its record with playoffs included,
and its EPA after that event.

**Perspective.** Team shows Win or Lose with this team's alliance's chance of winning, and
turns the cell green when the team won, red when it lost or tied. Predicted Winner shows
the favorite and turns the cell green when the prediction was right, red when it was
wrong or the match was tied.

Shared: Match rows

**EPA Change** is how many points this match moved the team's EPA: up when its alliance
scored more than predicted, down when it scored less, so it can fall after a win. Playoff
matches count one third as much.

**Underlined** numbers are this team and its alliance's score.

Shared: Footer

### Season page, Figures tab

**Panel title: EPA Over Time**

The team's EPA after each of its matches this season, offseason matches left out. The
menu switches between EPA, Auto, Teleop, Endgame and RP EPA; Split Events colors each
event separately.

**Ups and downs.** EPA follows points, not wins. It drops after a win if the alliance
scored less than predicted, and rises after a loss if it scored more. Popcorn Penguins
(6238) lost Qual 25 at the 2026 California Northern State Championship, but its alliance
scored about 100 points more than its three EPAs, and its EPA rose from 121.3 to 128.1.

**How far it moves.** Each team takes a third of its alliance's miss, and its EPA moves by
a third of that share early in the season, falling to a fifth after a dozen qualification
matches. Playoff matches count a third as much.
[What else the model considers](/blog/intro#what-other-factors-does-the-epa-model-consider)

Shared: Footer

---

## Match page

**Panel title: Match**

What Statbotics predicted for this match, and what happened.

**Summary** shows the predicted score, the favorite's chance of winning and the final
score. A predicted score is three EPAs added up, plus an allowance for penalty
points (about 4% in 2026). The chance comes from the gap between predicted scores: in 2026
a 30-point gap meant about 61%, a 100-point gap about 81%. 100% means 99.5% or more, not a
certainty.

**Match Breakdown.** Each team column is that team's EPA going into the match (for a match
not yet played, its EPA today). Predicted adds up the three teams; Actual is the official
score. Fouls is penalty points awarded to the alliance. *[2016 on]* RP1, RP2 and RP3 are
the season's bonus ranking points ({RP names}). In those rows Predicted is the chance of
earning it and Actual is 1 if the alliance did.

**Colors.** Team cells use the key below the table. Predicted and Actual use three times
those cutoffs, the level of three such teams together.

**Why EPA can fall after a win.** EPA follows points, not wins. In Qual 25 at the 2026
California Northern State Championship, red (6962, 254, 1678) won 617 to 294 but fell far
short of its predicted 835, so each red team's EPA dropped 14.2. Blue lost but scored about
100 more than its three EPAs, so each blue team's rose 6.7.
[How EPA works](/blog/intro#how-does-the-epa-model-work)

Shared: Footer

---

## Matches page

### Upcoming tab *[current season only]*

**Panel title: Upcoming Matches**

Matches expected to start soon at events happening now, with their predictions.

**Each match** shows its event, the alliances, the expected start in your time zone, and
under Preds the predicted scores, the favorite and its chance of winning. A dot (●) after
a predicted score is a bonus ranking point the alliance is more likely than not to earn.

**Filters.** Country, State and District pick events by location. Comp Level picks
qualification or playoff matches. Time Range keeps matches starting within the next 15
minutes to 2 hours, or All Matches.

**Sort.** Max EPA puts the highest predicted alliance score first, Sum EPA the highest
combined predicted score, Diff EPA the closest predicted matches. The refresh button
reloads the list.

Shared: Footer

### Noteworthy tab

**Panel title: Noteworthy Matches**

The season's record-setting matches. The colored score shows which alliance set it.

**Clean scores** *[2016 on]*. Highest Clean Scores and Highest Combined Clean Scores leave
out penalty points. Highest Losing Scores includes them.

**One entry per match.** Each match appears once, so the top of Highest Clean Scores is
really the highest winning score.

**Auto, Teleop and Endgame** *[2016 on]* list the highest single-alliance score in each
period of the match.

**Weeks.** Pick a week to see its records. Offseason matches are ranked only under
Offseason, because those events often change the rules.

Shared: Footer

---

## Compare page

### This Year tab

**Panel title: Compare This Year**

Pick teams to draw their EPA, match by match, through the current season. Before the
season's first matches there is nothing to draw yet.

**Reading the lines.** Each point is a team's EPA after the match named when you point at
it. The podium adds the three best teams for the chosen measure; the % button puts the
bottom axis in share of the season.

Shared: Footer

### All Time tab

**Panel title: Compare All Time**

Pick teams to draw their Normalized EPA for every season they played. The flat Baseline at
1500 is about average; 1800 is about the top 1%.

**Why Normalized EPA.** Every game scores differently, so raw EPA points cannot be compared
across years. Normalized EPA ranks each team against everyone that season, which puts a
2015 season and a 2026 season on the same footing.
[Normalized EPA](/blog/epa#year-normalized-epa)

Shared: Footer

---

## Link targets

No blog heading has an `id` today, so none of these anchors works yet. Each must be added
to the heading named. Two targets on the introduction page are inside collapsed sections:
a link to them must open the section as well as scroll to it.

| Link text | Target | Where it must land |
|---|---|---|
| How EPA works | `/blog/intro#how-does-the-epa-model-work` | Heading "How does the EPA model work?" |
| Team history; Quals vs playoffs; What else the model considers | `/blog/intro#what-other-factors-does-the-epa-model-consider` | Heading "What other factors does the EPA model consider?" (collapsed: must open) |
| How to use EPA | `/blog/intro#how-can-i-use-the-epa-model` | Heading "How can I use the EPA model?" |
| What the colors mean | `/blog/intro#what-do-the-colors-mean` | FAQ list item "What do the colors mean?" (needs an `id` on the list item) |
| Read the short introduction | `/blog/intro` | The page itself (works today) |
| Normalized EPA | `/blog/epa#year-normalized-epa` | Heading "Year Normalized EPA" |
| Unitless EPA | `/blog/epa#unitless-epa` | Heading "Unitless EPA" |
| Component EPA | `/blog/epa#component-epa` | Heading "Component EPA" |
| Predictive power | `/blog/models#predictive-power` | Heading "Predictive Power" |
| Strength of schedule | `/blog/sos#methodology` | Heading "Methodology" |
