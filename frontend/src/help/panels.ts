// The text of every help panel (item 3), chosen by season. Import-free, erasable
// TypeScript. The text is the approved help-content.md, word for word, with the changes
// the owner's choice 4 decided (the sentences that explained the four faults fixed on the
// site are gone) and item 14 dropped (light blue dots when Show team icons is cleared).
//
// Markup: **bold**, [label](href), `chip` (drawn as the site's color chips). A section
// that is an array is a bulleted list. `{RP names}` and `{RP labels}` are filled in from
// the season's ranking point names by `fillSeason`.

export type HelpPanelKey =
  | "teams.insights"
  | "teams.breakdown"
  | "teams.bubble"
  | "teams.figures"
  | "event.insights"
  | "event.breakdown"
  | "event.qual_matches"
  | "event.alliances"
  | "event.playoff_matches"
  | "event.bubble"
  | "event.figures"
  | "event.simulation"
  | "event.sos"
  | "events.summary"
  | "events.table"
  | "team.overview"
  | "team.figures"
  | "team.summary"
  | "matches.noteworthy"
  | "matches.upcoming"
  | "compare.this_year"
  | "compare.all_time"
  | "match"
  | "home"
  | RecordsPanelKey;

// One panel per Records board, by the board's key (pagesContent/records/boards.ts).
export type RecordsPanelKey =
  | "records.high_score"
  | "records.combined_score"
  | "records.losing_score"
  | "records.high_auto_score"
  | "records.high_teleop_score"
  | "records.high_endgame_score"
  | "records.upsets"
  | "records.blowouts"
  | "records.closest_playoff"
  | "records.best_records"
  | "records.win_rate_vs_expected"
  | "records.win_streaks"
  | "records.most_matches"
  | "records.epa_leaders"
  | "records.most_improved"
  | "records.unpredictable_events"
  | "records.best_team_by_region"
  | "records.strongest_countries"
  | "records.districts_vs_regionals";

export type PanelSection = string | string[];

export type PanelContent = { title: string; sections: PanelSection[]; footer: string };

export type PanelContext = { year: number; currYear: number; beforeWeek1: boolean };

export const HELP_PANEL_KEYS: HelpPanelKey[] = [
  "teams.insights",
  "teams.breakdown",
  "teams.bubble",
  "teams.figures",
  "event.insights",
  "event.breakdown",
  "event.qual_matches",
  "event.alliances",
  "event.playoff_matches",
  "event.bubble",
  "event.figures",
  "event.simulation",
  "event.sos",
  "events.summary",
  "events.table",
  "team.overview",
  "team.figures",
  "team.summary",
  "matches.noteworthy",
  "matches.upcoming",
  "compare.this_year",
  "compare.all_time",
  "match",
  "home",
  "records.high_score",
  "records.combined_score",
  "records.losing_score",
  "records.high_auto_score",
  "records.high_teleop_score",
  "records.high_endgame_score",
  "records.upsets",
  "records.blowouts",
  "records.closest_playoff",
  "records.best_records",
  "records.win_rate_vs_expected",
  "records.win_streaks",
  "records.most_matches",
  "records.epa_leaders",
  "records.most_improved",
  "records.unpredictable_events",
  "records.best_team_by_region",
  "records.strongest_countries",
  "records.districts_vs_regionals",
];

// Every link target a panel may use: the blog headings given an `id` for them.
export const BLOG_ANCHORS: string[] = [
  "/blog/intro",
  "/blog/intro#how-does-the-epa-model-work",
  "/blog/intro#what-other-factors-does-the-epa-model-consider",
  "/blog/intro#how-can-i-use-the-epa-model",
  "/blog/intro#what-do-the-colors-mean",
  "/blog/epa#year-normalized-epa",
  "/blog/epa#unitless-epa",
  "/blog/epa#component-epa",
  "/blog/models#predictive-power",
  "/blog/sos#methodology",
];

export const FOOTER = "New to EPA? [Read the short introduction](/blog/intro)";

// ---------- Shared sections ----------

const EPA =
  "**EPA** (Expected Points Added) estimates how many points a team adds to its alliance's score in a typical match, leaving out penalty points. Add three EPAs to get an alliance's predicted score. [How EPA works](/blog/intro#how-does-the-epa-model-work)";

const COLORS =
  "**Colors** place each number among every team this season, not only the teams shown: `bottom 25%`, no color for the middle half, `top 25%`, `top 10%`, `top 1%`. RP columns use fixed cutoffs instead: `0.5 and up`, `0.75 and up`, `above 1`. The palette button turns colors off. [What the colors mean](/blog/intro#what-do-the-colors-mean)";

const RP_COLUMNS =
  "**RP columns** ({RP names}) show how much a team helps its alliance earn each bonus ranking point. They are not chances. Add the three partners' values: 0.5 means about a 50% chance, 1.0 about 88%, 0 about 12%.";

const NEGATIVE =
  "**Negative numbers.** A small negative figure, like -0.9, means the team adds close to nothing in that part of the game. Read it as zero.";

const MATCH_ROWS =
  "**Match rows.** Bold marks the winner in Scores and the favorite in Score Preds. A dot (●) after a score is a bonus ranking point: earned, after an actual score; more likely than not, after a predicted one. Playoff predictions have no dots, because playoffs award no ranking points. Win Pred shows the favorite and its chance of winning, and stays white until the match is played. Then it turns green if the favorite won and red if it lost or the match was tied. On a team page in the Team perspective, Win Pred shows this team's own chance (\"Win 97%\", \"Lose 1%\") and turns green when the team's alliance won and red when it lost or tied, whatever was predicted. Before a match is played, Scores shows its expected start, in your time zone.";

const OFFSEASON =
  "**Offseason events.** Each team starts an offseason event from its end-of-season EPA, and its EPA moves only inside that event. Offseason matches never change a team's season EPA, record or rank, because those events often change the rules.";

const AXES_2016 =
  "**Axes.** By default, across is Teleop EPA and up is Auto + Endgame EPA, so stronger teams sit further up and right. Each faint diagonal line joins points with the same total EPA; lines further from the bottom-left corner mean a higher total.";
const AXES_OLD = "**Axes.** By default, across is EPA and up is Wins.";
const ZOOM = "**Zoom.** Drag across an area to zoom in. Reset zoom goes back.";

// ---------- Panels ----------

type Build = (c: { y: number; current: boolean; from2016: boolean; beforeWeek1: boolean }) => {
  title: string;
  sections: (PanelSection | false)[];
};

function breakdown(first: string): Build {
  return ({ y }) => ({
    title: "EPA Breakdown",
    sections: [
      first,
      y === 2026 &&
        "**2026 columns**. Fuel columns are fuel points in each period. First Shift Fuel covers shifts 1 and 2, Second Shift Fuel shifts 3 and 4. Teleop Fuel already includes Transition, both shifts and Endgame Fuel, so do not add Teleop Fuel to Endgame Fuel. Tower columns are tower points. Total Points is Total Fuel plus Total Tower.",
      y !== 2026 &&
        "**Columns**. Each column is one scoring action of that season's game, grouped under the headings above the column names.",
      "**Colors** compare each cell with all teams' values in that column this season, using the key below the table.",
      NEGATIVE,
      "[Component EPA](/blog/epa#component-epa)",
    ],
  });
}

// ---------- Records boards (rules from the Records design note) ----------
// Written during the build to the standard of help-content.md; not yet approved by the
// owner.

const MATCH_FILTERS =
  "**Filters.** Week picks one week's matches. Country, State and District pick events by where they were held. Comp Level picks qualification or playoff matches.";
const MATCH_OFFSEASON =
  "**Offseason** matches count only when Week is set to Offseason, and then alone, because those events often change the rules.";
const EARLIER_FIRST = "**Ties.** Equal values: the earlier match first.";
const LEFT_OUT =
  "**Left out.** A match with a disqualified team is left out: a disqualified alliance scores nothing, and its loss says nothing about the prediction. So is a match with a placeholder team (9970 to 9999), which stands in for an unnamed team.";
const MINIMUM =
  "**Minimum.** A team is listed once it has played 12 matches in the season. Placeholder teams (9970 to 9999) are never listed.";
const TEAM_REGION = "**Region filters** pick teams by their home, as on the Teams page.";
const TEAM_OFFSEASON =
  "**Offseason** (in Week) ranks offseason records alone, with the 12 matches counted at offseason events. Otherwise offseason matches never count.";
const NO_OFFSEASON =
  "Offseason matches never change a team's season EPA or record, so the board has no Offseason choice.";

const scoreBoard =
  (title: string, ranks: (from2016: boolean) => string, extra: string[] = []): Build =>
  ({ from2016 }) => ({
    title,
    sections: [ranks(from2016), ...extra, EARLIER_FIRST, MATCH_OFFSEASON, MATCH_FILTERS],
  });

const partBoard = (title: string, part: string): Build =>
  scoreBoard(title, () => `Matches ranked by the most points one alliance scored in ${part}.`, [
    "**Offered** only for seasons with a score breakdown: from 2016, once the season's game is known.",
  ]);

const RECORDS_PANELS: { [key in RecordsPanelKey]: Build } = {
  "records.high_score": scoreBoard(
    "Highest scores",
    (from2016) =>
      from2016
        ? "Alliances ranked by their score without the foul points the other alliance gave them."
        : "Alliances ranked by their full score.",
    [
      "**One entry per match.** Each match appears once, under its higher score, so the top of the board is really the highest winning score. The value's color shows which alliance set it.",
    ]
  ),
  "records.combined_score": scoreBoard("Highest combined scores", (from2016) =>
    from2016
      ? "Matches ranked by both alliances' scores added together, without foul points."
      : "Matches ranked by both alliances' full scores added together."
  ),
  "records.losing_score": scoreBoard(
    "Highest losing scores",
    () => "Matches ranked by the losing alliance's full score, fouls included.",
    ["The value's color shows the losing alliance."]
  ),
  "records.high_auto_score": partBoard("Highest auto scores", "the autonomous period"),
  "records.high_teleop_score": partBoard("Highest teleop scores", "the teleoperated period"),
  "records.high_endgame_score": partBoard("Highest endgame scores", "the endgame"),
  "records.upsets": () => ({
    title: "Biggest upsets",
    sections: [
      "Matches won by the alliance Statbotics gave the lowest chance of winning before the match. The value is that chance, colored by the winning alliance.",
      "A tied match is not an upset.",
      LEFT_OUT,
      "**Ties.** Equal chances: the earlier match first.",
      MATCH_OFFSEASON,
      MATCH_FILTERS,
    ],
  }),
  "records.blowouts": () => ({
    title: "Biggest blowouts",
    sections: [
      "Matches ranked by the winning margin, in full score with fouls included.",
      "A tied match is not a blowout.",
      LEFT_OUT,
      "**Ties.** Equal margins: the earlier match first.",
      MATCH_OFFSEASON,
      MATCH_FILTERS,
    ],
  }),
  "records.closest_playoff": () => ({
    title: "Closest playoff finishes",
    sections: [
      "Playoff matches ranked by the smallest winning margin, in full score. A match level on points and decided by the tiebreaker has a margin of 0.",
      LEFT_OUT,
      "**Ties.** Equal margins: the higher-scoring match first.",
      MATCH_OFFSEASON,
      "**Filters.** Week picks one week's matches. Country, State and District pick events by where they were held. The board holds playoff matches only, so it has no Comp Level.",
    ],
  }),
  "records.best_records": () => ({
    title: "Best records",
    sections: [
      "Teams ranked by win rate: wins plus half of ties, divided by matches played, over the season's official events.",
      MINIMUM,
      "**All time** ranks whole team histories since 2002 and asks for 100 matches.",
      "**Ties.** Equal rates: more wins first.",
      TEAM_OFFSEASON,
      TEAM_REGION,
    ],
  }),
  "records.win_rate_vs_expected": () => ({
    title: "Win rate against expectation",
    sections: [
      "Teams that won far more, or far less, often than Statbotics expected.",
      "**Expected** is a team's expected win rate: the average, over its season matches, of the chance Statbotics gave its alliance before each match. **Gap** is the win rate minus the expected rate, in percentage points. **Extra Wins** is the wins (ties counting half) minus the wins expected.",
      "**Who is listed.** Teams in the top quarter by EPA that have played at least 12 matches in the season. Above expectation lists those furthest above; Below expectation those furthest below. Without the top-quarter limit, both ends of the board fill with teams whose expected win rate is set almost entirely by their partners. Placeholder teams (9970 to 9999) are never listed.",
      "**Ties.** Equal gaps: more matches first.",
      NO_OFFSEASON,
      TEAM_REGION,
    ],
  }),
  "records.win_streaks": () => ({
    title: "Win streaks",
    sections: [
      "Teams ranked by their longest run of wins in a row through the season, in the order the matches were played, across events. A loss or a tie ends a run.",
      '**"running"** marks a run that is still going.',
      MINIMUM,
      "**All time** ranks whole team histories since 2002, and a run may go on from one season into the next.",
      "**Ties.** Equal runs: the one that started earlier first.",
      "Offseason matches never count.",
      TEAM_REGION,
    ],
  }),
  "records.most_matches": () => ({
    title: "Most matches played",
    sections: [
      "Teams ranked by the number of matches they played at the season's official events.",
      MINIMUM,
      "**All time** counts every official match since 2002.",
      "**Ties.** Equal counts: more wins first.",
      TEAM_OFFSEASON,
      TEAM_REGION,
    ],
  }),
  "records.epa_leaders": ({ from2016 }) => ({
    title: "EPA leaders",
    sections: [
      from2016
        ? "Teams ranked by their current EPA in one part of the game. The switch picks the part: Auto, Teleop, Endgame or one of the season's bonus ranking points ({RP names}). Each value is the number in that column of the Teams table. A season whose game has no score breakdown yet ranks total EPA alone."
        : "Teams ranked by their current EPA. Seasons before 2016 have no parts to choose.",
      MINIMUM,
      "**Ties.** Equal values: higher total EPA first.",
      NO_OFFSEASON,
      TEAM_REGION,
      EPA,
    ],
  }),
  "records.most_improved": () => ({
    title: "Most improved teams",
    sections: [
      "Teams ranked by how far they have climbed against all other teams since the season began. It changes as results arrive; once the season ends it is that season's final ranking.",
      "**Percentile.** A team's EPA at the start of the season (carried over from its earlier seasons) and its EPA now each place it among the field: the share of teams it is ahead of.",
      "**Standing.** Each percentile becomes a standing: how many standard deviations from the middle of the field it sits on a bell curve (50th is 0, 84th is +1, 16th is -1). A standing above the middle counts one and a half times, so a climb into the top counts for more than an equal climb out of the bottom.",
      "**Score.** Standing now minus standing at the start.",
      "**The field** is the season's teams that have played 12 matches so far and had an earlier season to start from. A rookie, or a team back after a missed season, starts from the same EPA as every other such team, which says nothing about where it was, so it is left out. Placeholder teams (9970 to 9999) are never listed.",
      "**Ties.** Equal scores: higher EPA now first.",
      "**Region filters** narrow the rows, not the field: each team listed is still measured against all teams.",
      NO_OFFSEASON,
    ],
  }),
  "records.unpredictable_events": () => ({
    title: "Most unpredictable events",
    sections: [
      "Events with at least 50 completed matches, ranked by how often Statbotics picked the winner right before each match, lowest first. A tied match counts as a wrong pick.",
      "**Accuracy** turns red when it is below the season's median accuracy.",
      "**Ties.** Equal accuracy: more matches first.",
      "**Offseason** events count only when Week is set to Offseason, and then alone.",
      "**Filters.** Week picks one week's events. Country, State and District pick events by where they were held.",
    ],
  }),
  "records.best_team_by_region": () => ({
    title: "Best team of each region",
    sections: [
      "Each US state, Canadian province and other country, ranked by the EPA of its highest-rated team. Teams counts the region's teams that played a season match; placeholder teams (9970 to 9999) are not counted.",
      "**Filters.** Country and State narrow the regions listed: choosing a country lists its states or provinces.",
      "Show More lists every region.",
    ],
  }),
  "records.strongest_countries": () => ({
    title: "Strongest countries",
    sections: [
      "Countries with at least 8 teams that played, ranked by the average EPA of their 8 best teams. Using the best 8 keeps a country with many teams from being pulled down by its newest ones, and a country with three strong teams from topping the list.",
      "Each row also shows the country's median EPA and its best team.",
    ],
  }),
  "records.districts_vs_regionals": () => ({
    title: "Districts against regionals",
    sections: [
      'Each district, and every team not in a district as one row named "Regional teams", ranked by the median EPA of its teams that played.',
      "Each row also shows the average EPA of its 8 best teams, its best team, and how many of the season's top 100 teams by EPA it holds.",
    ],
  }),
};

const PANELS: { [key in HelpPanelKey]: Build } = {
  ...RECORDS_PANELS,
  "teams.insights": ({ current, from2016, beforeWeek1 }) => ({
    title: "Team Insights",
    sections: [
      "Every team this season, best EPA first.",
      EPA,
      from2016 && "**Auto, Teleop and Endgame EPA** split EPA by period of the match.",
      from2016 && RP_COLUMNS,
      from2016 &&
        "An RP almost no alliance earns, like the 2026 Traversal RP, leaves every team near the same low value.",
      !current &&
        "**Normalized EPA** puts every season on one scale: 1500 is about average, 1800 about the top 1%, 2000 an all-time great season. HighTide (4414) led 2026 with an EPA of 356.9, which became 1997. [Normalized EPA](/blog/epa#year-normalized-epa)",
      current &&
        "**Unitless EPA** turns EPA into the same 1500-centered scale with a fixed formula based on Week 1 scores, so it can run past 2000. Once the season is over, this column shows Normalized EPA instead. [Unitless EPA](/blog/epa#unitless-epa)",
      "**EPA Rank** ignores filters. **Record** includes playoffs but not offseason events; Winrate counts a tie as half a win.",
      COLORS,
      "**Yellow rows** are teams with no matches yet this season. Their EPA is a projection: 70% from their last season's Normalized EPA, 30% from the one before, pulled 40% of the way toward 1450 (rookies start at 1450). Their own results take over within a few matches." +
        (current ? " Hide Projections removes these rows." : "") +
        " [Team history](/blog/intro#what-other-factors-does-the-epa-model-consider)",
      current &&
        beforeWeek1 &&
        "**Before Week 1**: EPA points are on a stand-in scale. Compare teams by order, not by the numbers.",
    ],
  }),
  "teams.breakdown": breakdown(
    "Each team's EPA split into the scoring actions of this season's game. Every figure is in points and, like EPA, is one team's share of its alliance's score, so it looks small next to alliance totals."
  ),
  "teams.bubble": ({ from2016 }) => ({
    title: "Bubble Chart",
    sections: [
      "Each team is drawn as its team icon, or as a light blue dot when Show team icons is cleared, placed by two of its numbers this season. On a crowded chart only the teams that stand out most are drawn as icons; the rest are light blue dots.",
      from2016 ? AXES_2016 : AXES_OLD,
      "**Menus.** X-axis and Y-axis choose what to plot. Z-axis sets the size of each team; Constant makes every team the same size.",
      "**Labels.** Team numbers appear beside teams in the top 50 on either axis. Point at or tap a team to see its values.",
      ZOOM,
      "**Filters.** Country, State and District narrow the chart to one area. Teams with no matches yet are hidden; the note above the chart says how many and can show them.",
    ],
  }),
  "teams.figures": () => ({
    title: "Team EPA Over Time",
    sections: [
      "Pick teams to draw how their EPA changed, match by match, through the season.",
      "**Reading the lines.** Each point is a team's EPA after the match named when you point at it. Start is its EPA before its first match; End is its EPA now, or at season's end.",
      "**Buttons.** The podium adds the three best teams for the chosen measure. The % button puts the bottom axis in share of the season, so teams with different numbers of matches line up. The menu switches between EPA, Auto, Teleop, Endgame and RP EPA.",
      "**Why lines rise.** Teams improve their robots through a season, scores rise, and EPA rises with them. HighTide (4414) went from 113.7 before its first 2026 match to 356.9 at the end.",
    ],
  }),
  "events.summary": () => ({
    title: "Events",
    sections: [
      'Every event this season, grouped as Ongoing, Upcoming and Completed. Each card shows the week and dates; an ongoing card also shows how far the event has got. Each group shows up to 50 events; Show all (for example "Show all 239") lists every event in the group.',
      "**Order.** Ongoing lists events playing matches first, then the strongest field. Upcoming lists the soonest first and Completed the most recent first. Events with the same date are listed strongest first, by the average EPA of their teams.",
      "**Weeks.** Week 8 is the FIRST Championship. Offseason marks events after the season.",
      OFFSEASON,
    ],
  }),
  "events.table": () => ({
    title: "Event Insights",
    sections: [
      "One row per event, strongest field first. Ongoing, Upcoming and Completed events each get a table.",
      "**EPA columns.** Max EPA is the best team's EPA. Top 8 EPA is the 8th-best team's, so it shows how deep the top of the field is. Top 24 EPA is the 24th-best team's: eight alliances of three need 24 teams. Mean EPA averages every team. At the 2026 California Northern State Championship they were 343.4, 201.0, 125.5 and 119.7. A finished event uses each team's EPA after the event; an upcoming one, its EPA today.",
      "**Colors** use the team color key: a blue Top 8 EPA means the 8th-best team there is in the top 1% of all teams.",
      "**More columns.** The + button adds date, location, Matches, Accuracy and MSE. Accuracy is the share of played matches the favorite won. MSE measures how far the win chances were from what happened: 0 is perfect, 0.25 no better than calling every match 50–50. The California Northern State Championship scored 80.9% and 0.117. [Predictive power](/blog/models#predictive-power)",
    ],
  }),
  "event.insights": ({ current, from2016 }) => ({
    title: "Team Insights",
    sections: [
      "Every team at this event, with its EPA after its latest match here (or today, before the event starts).",
      "**Rank** is the official ranking. It orders teams by ranking points (RPs), not by EPA. At the 2026 California Northern State Championship, Ctrl-Alt-Defeat (9470) ranked 2nd with an EPA of 253.7, and Citrus Circuits (1678) 6th with 274.3.",
      "**Ranking Score** is RPs per qualification match. **Record** and **RPs** count qualification matches only.",
      EPA,
      !current &&
        "**Normalized EPA** puts EPA on a scale that is the same every season: 1500 is about average, 1800 about the top 1%. [Normalized EPA](/blog/epa#year-normalized-epa)",
      current &&
        "**Unitless EPA** puts EPA on the same 1500-centered scale with a fixed formula. [Unitless EPA](/blog/epa#unitless-epa)",
      from2016 && RP_COLUMNS,
      COLORS,
      "**Yellow rows** are teams at their first event of the season, before rankings exist. Their EPA is a projection from past seasons.",
    ],
  }),
  "event.breakdown": breakdown(
    "Each team's EPA at this event, after its latest match here, split into the scoring actions of this season's game."
  ),
  "event.bubble": ({ from2016 }) => ({
    title: "Bubble Chart",
    sections: [
      "Each team at this event is drawn as its team icon, or as a light blue dot when Show team icons is cleared, placed by two of its numbers here.",
      from2016 ? AXES_2016 : AXES_OLD,
      "**Menus.** X-axis and Y-axis choose what to plot, including Rank (the official ranking) and RPs / Match. Z-axis sets the size of each team; Constant makes every team the same size.",
      "**Labels.** Team numbers appear beside teams in the top 50 on either axis, which at most events is nearly every team. Point at or tap a team to see its values.",
      ZOOM,
    ],
  }),
  "event.qual_matches": ({ from2016 }) => ({
    title: "Match Predictions",
    sections: [
      "Every qualification match, with the prediction made before it and the result. Tap a match for its full breakdown.",
      "**Accuracy** is the share of played matches the favorite won. Across 2026 it was 79%." +
        (from2016
          ? " Each RP accuracy counts every alliance in every match: right when the RP was given better than even odds and earned, or worse odds and not earned."
          : ""),
      MATCH_ROWS,
      "**Predictions.** A predicted score is three EPAs added together, plus an allowance for penalty points (about 4% in 2026). The win chance comes from the gap between predicted scores: in 2026 a 30-point gap meant about 61%, a 100-point gap about 81%. [How to use EPA](/blog/intro#how-can-i-use-the-epa-model)",
    ],
  }),
  "event.alliances": () => ({
    title: "Alliance Insights",
    sections: [
      "The playoff alliances, in alliance order (Alliance). At events whose alliances are divisions, the first column is Division.",
      "**Total EPA** adds the captain, the first pick and the stronger of the second and third picks, because only three robots play in a match. Each team's EPA is its EPA after qualifications, the one the playoff predictions use. At the 2026 California Northern State Championship, alliance 1 (254, 1323, 6238) had a Total EPA of 825 and won the event.",
      "**A dash in an EPA column** means that team did not play in any match at this event, so there is no EPA for it here. You see this at Einstein, where each alliance brings four teams and some alliances play the same three every match. In 2026 Archimedes never fielded 3006, so its Pick 2 EPA is a dash.",
      "**Win Event** is the alliance's chance of winning the playoffs, from the same predictions as every match, played through the whole bracket. It is shown from the moment every alliance is formed until the last final is played. During alliance selection the table shows the picks The Blue Alliance has posted so far.",
      "**Record** is the alliance's playoff wins, losses and ties, from The Blue Alliance.",
      "**Colors.** Team EPA cells use the season color key. Total EPA is compared with 2.5 times the single-team cutoffs.",
      "**Alliance Bar Chart** stacks each alliance's captain, first pick and second pick EPA.",
    ],
  }),
  "event.playoff_matches": () => ({
    title: "Match Predictions",
    sections: [
      "Every playoff match, with the prediction made before it and the result. Tap a match for its full breakdown.",
      "**Accuracy** is the share of played playoff matches the favorite won.",
      MATCH_ROWS,
      "**Playoffs and EPA.** A playoff match moves EPA a third as much as a qualification match, because the same three teams play together every time and it is hard to tell who did what. [Quals vs playoffs](/blog/intro#what-other-factors-does-the-epa-model-consider)",
    ],
  }),
  "event.figures": ({ from2016 }) => ({
    title: "Figures",
    sections: [
      "**Top 16 Teams by EPA** shows the 16 teams with the highest EPA here." +
        (from2016 ? " Each bar splits into Auto, Teleop and Endgame." : ""),
      "**Team EPA vs. Rank** places each team by official rank (across) and EPA (up). A team high on the chart but far to the right ranked lower than its EPA suggests; the SOS tab can help explain why.",
      "**Team EPA Over Time** draws the EPA of the teams you pick after each qualification match here. The podium button adds the three best teams.",
    ],
  }),
  "event.simulation": () => ({
    title: "Simulation",
    sections: [
      "The simulation plays out the qualification matches 1,000 times (change it in the Run box) and counts where each team finishes. Results change a little every run.",
      "**Simulate from.** Drag the slider to pick a starting point. Matches before it keep their real results; the rest are simulated. Before Schedule Release uses random schedules; Schedule Release uses the real one with nothing played.",
      "**Each simulated match** picks a winner with the same win chance as the match predictions, from each team's EPA at the starting point, and draws bonus RPs from the RP chances. EPAs stay fixed through a run, so it cannot foresee a robot improving or breaking.",
      "**Columns.** Predicted Rank orders teams by Mean Rank, their average finish. 5% Rank and 95% Rank hold the middle 90% of finishes: 1 and 6 means 1st to 6th in 9 runs out of 10. Mean RPs is the average RP total. The + button shows P(1), P(2) and so on: the share of runs finishing in each place.",
      "**The EPA column** is each team's EPA at the starting point, the one the run used.",
    ],
  }),
  "event.sos": () => ({
    title: "Strength of Schedule",
    sections: [
      "How much a team's schedule helped or hurt it, compared with random schedules at the same event. It says nothing about how good the team is.",
      "**Scores** run from 0 to 1. Higher means harder than most random schedules; 0.5 is typical. `above 0.67` marks the hardest third and `below 0.33` the easiest.",
      [
        "**RP Score**: the share of random schedules that would have given the team at least as many RPs as its real one.",
        "**Rank Score**: the same, for average rank.",
        "**EPA Score**: partners against opponents. Strong partners and weak opponents score low.",
        "**Composite Score**: the average of the three.",
      ],
      "**Using EPAs from.** Before Event uses the EPAs teams arrived with: how the schedule looked when it came out. After Event uses the EPAs they left with: how hard it turned out.",
      "**Details.** The + button adds the simulated RPs and rank on random and real schedules, and average partner and opponent EPA. Results change a little every run. [Strength of schedule](/blog/sos#methodology)",
    ],
  }),
  "team.summary": () => ({
    title: "Team Summary",
    sections: [
      "**Normalized EPA over Time** shows the team's Normalized EPA for each season. It ranks a team against everyone that season, so it compares fairly across years even though every game scores differently. The flat Baseline at 1500 is about average; 1800 is about the top 1%. [Normalized EPA](/blog/epa#year-normalized-epa)",
      "**Years Summary.** EPA Rank is the team's place by EPA at the end of each season, worldwide and in its country, district and state. EPA Percentile is the share of teams at or above it, so smaller is better: Popcorn Penguins (6238) finished 2026 360th worldwide, shown as 9.7%, the top 9.7%.",
      "**The current season** is a projection until the team plays its first match.",
    ],
  }),
  "team.overview": () => ({
    title: "Season Overview",
    sections: [
      "**EPA boxes.** The colored boxes are the team's EPA this season: Auto, Teleop, Endgame and Total. The blue boxes rank it by EPA worldwide, in its country, district and state; tap one to see that list.",
      "**Offseason line.** The team's EPA at each offseason event. It never changes the season EPA.",
      "**Each event** shows the team's official rank there, its record with playoffs included, and its EPA after that event.",
      "**Perspective.** Team shows Win or Lose with this team's alliance's chance of winning, and turns the cell green when the team won, red when it lost or tied. Predicted Winner shows the favorite and turns the cell green when the prediction was right, red when it was wrong or the match was tied.",
      MATCH_ROWS,
      "**ΔEPA** is the EPA change: how many points this match moved the team's EPA. It goes up when its alliance scored more than predicted and down when it scored less, so it can fall after a win. Playoff matches count one third as much.",
      "**Underlined** numbers are this team and its alliance's score.",
    ],
  }),
  "team.figures": () => ({
    title: "EPA Over Time",
    sections: [
      "The team's EPA after each of its matches this season, offseason matches left out. The menu switches between EPA, Auto, Teleop, Endgame and RP EPA; Split Events colors each event separately.",
      "**Ups and downs.** EPA follows points, not wins. It drops after a win if the alliance scored less than predicted, and rises after a loss if it scored more. Popcorn Penguins (6238) lost Qual 25 at the 2026 California Northern State Championship, but its alliance scored about 100 points more than its three EPAs, and its EPA rose from 121.3 to 128.1.",
      "**How far it moves.** Each team takes a third of its alliance's miss, and its EPA moves by a third of that share early in the season, falling to a fifth after a dozen qualification matches. Playoff matches count a third as much. [What else the model considers](/blog/intro#what-other-factors-does-the-epa-model-consider)",
    ],
  }),
  match: ({ from2016 }) => ({
    title: "Match",
    sections: [
      "What Statbotics predicted for this match, and what happened.",
      "**Summary** shows the predicted score, the favorite's chance of winning and the final score. A predicted score is three EPAs added up, plus an allowance for penalty points (about 4% in 2026). The chance comes from the gap between predicted scores: in 2026 a 30-point gap meant about 61%, a 100-point gap about 81%. 100% means 99.5% or more, not a certainty.",
      "**Match Breakdown.** Each team column is that team's EPA going into the match (for a match not yet played, its EPA today). Predicted adds up the three teams; Actual is the official score. Fouls is penalty points awarded to the alliance." +
        (from2016
          ? " {RP labels} are the season's bonus ranking points ({RP names}). In those rows Predicted is the chance of earning it and Actual is 1 if the alliance did."
          : ""),
      "**Colors.** Team cells use the key below the table. Predicted and Actual use three times those cutoffs, the level of three such teams together.",
      "**Why EPA can fall after a win.** EPA follows points, not wins. In Qual 25 at the 2026 California Northern State Championship, red (6962, 254, 1678) won 617 to 294 but fell far short of its predicted 835, so each red team's EPA dropped 14.2. Blue lost but scored about 100 more than its three EPAs, so each blue team's rose 6.7. [How EPA works](/blog/intro#how-does-the-epa-model-work)",
    ],
  }),
  "matches.upcoming": () => ({
    title: "Upcoming Matches",
    sections: [
      "Matches expected to start soon at events happening now, with their predictions.",
      "**Each match** shows its event, the alliances, the expected start in your time zone, and under Preds the predicted scores, the favorite and its chance of winning. A dot (●) after a predicted score is a bonus ranking point the alliance is more likely than not to earn.",
      "**Filters.** Country, State and District pick events by location. Comp Level picks qualification or playoff matches. Time Range keeps matches starting within the next 15 minutes to 2 hours, or All Matches.",
      "**Sort.** Max EPA puts the highest predicted alliance score first, Sum EPA the highest combined predicted score, Diff EPA the closest predicted matches. The refresh button reloads the list.",
    ],
  }),
  "matches.noteworthy": ({ from2016 }) => ({
    title: "Noteworthy Matches",
    sections: [
      "The season's record-setting matches. The colored score shows which alliance set it.",
      from2016 &&
        "**Clean scores**. Highest Clean Scores and Highest Combined Clean Scores leave out penalty points. Highest Losing Scores includes them.",
      "**One entry per match.** Each match appears once, so the top of Highest Clean Scores is really the highest winning score.",
      from2016 &&
        "**Auto, Teleop and Endgame** list the highest single-alliance score in each period of the match.",
      "**Weeks.** Pick a week to see its records. Offseason matches are ranked only under Offseason, because those events often change the rules.",
    ],
  }),
  "compare.this_year": () => ({
    title: "Compare This Year",
    sections: [
      "Pick teams to draw their EPA, match by match, through the current season. Before the season's first matches there is nothing to draw yet.",
      "**Reading the lines.** Each point is a team's EPA after the match named when you point at it. The podium adds the three best teams for the chosen measure; the % button puts the bottom axis in share of the season.",
    ],
  }),
  "compare.all_time": () => ({
    title: "Compare All Time",
    sections: [
      "Pick teams to draw their Normalized EPA for every season they played. The flat Baseline at 1500 is about average; 1800 is about the top 1%.",
      "**Why Normalized EPA.** Every game scores differently, so raw EPA points cannot be compared across years. Normalized EPA ranks each team against everyone that season, which puts a 2015 season and a 2026 season on the same footing. [Normalized EPA](/blog/epa#year-normalized-epa)",
    ],
  }),
  // Written during the build to the standard of help-content.md; not yet approved by the
  // owner. `beforeWeek1` on the home page means its preseason state.
  home: ({ beforeWeek1 }) =>
    beforeWeek1
      ? {
          title: "The Season Ahead",
          sections: [
            "This season's events and teams, as registered so far.",
            "**Calendar by week** groups events by the week they start: the range of start dates, how many events, their types and places. Tap a week for its events.",
            "**Top 10 projected teams** are ranked by a projection from past seasons, shown as Normalized EPA: 70% from the team's last season, 30% from the one before, pulled 40% of the way toward 1450 (rookies start at 1450). Their own results take over within a few matches. 1500 is about average, 1800 about the top 1%. [Team history](/blog/intro#what-other-factors-does-the-epa-model-consider)",
            "**Last season** shows its champions and the five teams with the highest Normalized EPA at its end. [Normalized EPA](/blog/epa#year-normalized-epa)",
            EPA,
          ],
        }
      : {
          title: "Events This Week",
          sections: [
            "Every event of this season being played now or starting within four days.",
            "**Rows.** Each row shows the event's stage, its latest result and what is next. Tap a row to open its card or close it; the page remembers your choice.",
            "**Latest result** shows the winning alliance and the score, the winner's first. ✓ means Statbotics predicted the winner; ✗ means it did not, or the match was tied.",
            '**The card** shows the last three results, the next three matches with The Blue Alliance\'s estimated start (it moves later when an event runs late), and the Top 8 by the official ranking, with each team\'s record and EPA. Before an event has a ranking, the Top 8 is by EPA. A match played but not yet scored shows as "result not in yet".',
            "**Rows open at first.** Up to four: events of the teams you follow, then events you follow, then the events nearest you. Your place is the city of the Cloudflare data center serving this page; it is never asked for, stored or sent.",
            "**Follow.** The star follows an event. Type a team number in the Team # box to follow a team; × removes it. Follows stay in this browser only. A followed team is marked in the Top 8, or listed under it with its rank.",
            '**Updated** is when the page\'s data last changed; the page checks for new data every minute while open. "No new results" means Statbotics checked and The Blue Alliance had nothing new although a match was due. "Not checked since" means the latest checks failed, so results may be behind.',
            "**Nothing this week.** When no event is listed, the page shows the next event to start, its Top 8 by EPA, and its strength: its place among the season's events by Top 8 EPA, the EPA of each event's 8th-best team.",
            EPA,
            OFFSEASON,
          ],
        },
};

export function getPanel(key: HelpPanelKey, ctx: PanelContext): PanelContent {
  const built = PANELS[key]({
    y: ctx.year,
    current: ctx.year >= ctx.currYear,
    from2016: ctx.year >= 2016,
    beforeWeek1: ctx.beforeWeek1,
  });
  return {
    title: built.title,
    sections: built.sections.filter((s): s is PanelSection => s !== false && s !== ""),
    footer: FOOTER,
  };
}

// Fills the season's ranking point names: "Energized RP, Supercharged RP, Traversal RP"
// and "RP1, RP2 and RP3" (two names: "RP1 and RP2").
export function fillSeason(panel: PanelContent, rpNames: string[]): PanelContent {
  const names = rpNames.join(", ");
  const labels = rpNames.map((_, i) => `RP${i + 1}`);
  const labelText =
    labels.length <= 1 ? labels.join("") : `${labels.slice(0, -1).join(", ")} and ${labels[labels.length - 1]}`;
  const fill = (s: string) => s.split("{RP names}").join(names).split("{RP labels}").join(labelText);
  return {
    ...panel,
    sections: panel.sections.map((s) => (Array.isArray(s) ? s.map(fill) : fill(s))),
  };
}
