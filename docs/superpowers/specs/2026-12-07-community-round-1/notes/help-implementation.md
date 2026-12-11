# Help on every page: implementer note

Design: [help.md](help.md). Panel text: [help-content.md](help-content.md). Mockups:
`mockups/help/` (`teams-insights.html`, `event-insights.html`, `match.html`,
`event-simulation.html`; append `#help` to a URL to open its panel). Paths below are
relative to `frontend/src/` unless they start with `backend/`.

## What the code does today

- **Table title bar.** `components/Table/InsightsTable.tsx` renders the title (`:83`)
  and the Search, Toggle Highlight, Download CSV and Expand icons (from `:86`), each a
  `hover_icon` (40×40) with a DaisyUI `tooltip`. Every table on the site that has a
  title bar goes through this component, including `BreakdownTable`, the simulation, SOS,
  alliances, events table and team summary tables.
- **Key.** `TableKey` (`components/Table/shared.tsx:191`) prints "Key (Percentile)"
  under tables with `includeKey` (default true).
- **Colours.** `getEPAColor` (`shared.tsx:61`) compares with the season's `p25/p75/p90/p99`
  times a multiplier; `getRPColor` (`shared.tsx:98`) uses fixed cut-offs 0.5/0.75/1 and is
  chosen by column id (`shared.tsx:135`, ids `rp_1_epa`..`rp_3_epa`) or by row name in
  `components/Table/MatchBreakdown.tsx:46-77`. Season percentiles are computed in
  `backend/src/data/epa/agg.py:154-180` over every team-year of the season.
- **Yellow rows.** `InsightsTable.tsx:55-56`: Teams page when `next_event_key` is truthy
  and record is `0-0-0` (`next_event_key` defaults to the string "N/A", so in practice any
  team with no matches); event page when `first_event` and rank is -1.
- **Dots.** `components/MatchTable.tsx:153-155` and `:199-201` (and the blue copies):
  one `●` per bonus RP with value above 0.5; predictions skip elims.
- **Headings that will carry the help button** (first title of each tab):
  `pagesContent/teams/figures.tsx:16`, `pagesContent/event/[event_id]/matches.tsx:63`,
  `alliances.tsx:173`, `figures.tsx:53`, `simulation.tsx:247`, `sos.tsx:264`,
  `pagesContent/team/figures.tsx:24`, `pagesContent/team/summaryOverview.tsx:149`,
  `pagesContent/events/summary.tsx:73` and `pagesContent/events/insightsTable.tsx:239`
  (first group heading), `pagesContent/matches/noteworthy.tsx:45` (first section),
  `pagesContent/match/[match_id]/summary.tsx:21` (match page).
- **Tabs with no title**, which get a slim title line: Teams and event Bubble Chart
  (`components/Figures/Bubble.tsx:243`, the component's root), team season Overview
  (`pagesContent/team/overview.tsx:126`), Upcoming (`pagesContent/matches/upcoming.tsx:128`),
  Compare This Year and All Time (`pagesContent/compare/singleYear.tsx`,
  `multiYear.tsx`).
- **Tabs** are rendered by `pagesContent/shared/tabs.tsx`; the active tab is the URL hash.
- **Blog headings** have no `id`: `pages/blog/epa/index.tsx` (`<h3>`/`<h4>` from line 21),
  `pages/blog/sos/index.tsx:20-203`, `pages/blog/models/index.tsx:19-137`,
  `pagesContent/blog/intro/main.tsx:110,130,169`. The intro's "What other factors" section
  is collapsed by `showFactors` state (`main.tsx:16`, `:130`); the colours answer is a list
  item at `main.tsx:290`.

## What the design needs

- **Components.** A `HelpButton` (react-icons `MdHelpOutline`, already a dependency, the
  icon alone with no word; `aria-label="Help"` and `title="Help"`; 40 px tall like
  `hover_icon`; `aria-haspopup="dialog"`) and a
  `HelpPanel` (right drawer at `md:` and up, 420 px; bottom sheet below `md`, max 85vh,
  inner scroll; dimmed backdrop; close button 44×44; Escape and backdrop tap close; focus
  moves into the panel on open and back to the button on close; no transition or
  animation on the panel or the backdrop, it appears and disappears at once). The mockups'
  CSS is a working reference.
- **Tab row on a phone** (owner's decision, Thu 12-10; `pagesContent/shared/tabs.tsx`).
  Below `md`: each tab button loses `w-32` and takes its text width plus 12 px padding
  each side, `whitespace-nowrap`; the row keeps `overflow-x-scroll scrollbar-hide`; a
  24 px fade to white at each edge where tabs are cut off (tracked from the row's scroll
  position); the selected tab is scrolled into view on mount and on hash change. `md` and
  up are unchanged. The page must be exactly the viewport's width at 390 px (today the
  tab row makes it 6 to 7 px wider).
- **Placement.** `InsightsTable` gains an optional `help` prop rendered after the existing
  icons. A small `TitleLine` wrapper (heading left, help button right) replaces the
  headings listed above and provides the slim title line for untitled tabs. On the match
  page the heading stays centred (a three-column grid, button in the right column).
- **Content.** One module of panel definitions keyed by page and tab, with shared sections
  as reusable fragments. Season-dependent parts:
  - RP names from `RP_NAMES[year]` (`constants.tsx:58`); RP and component sections only for
    `year >= 2016`; the third RP from 2025.
  - Unitless versus Normalized follows the table: `year >= CURR_YEAR` shows Unitless
    (`pagesContent/teams/insightsTable.tsx`, `event/[event_id]/insightsTable.tsx`).
  - "Before Week 1" note: show on the current season when no team-year has a played match
    (`record.count === 0` for all), which is the data the Teams page already holds.
    The stand-in scale itself is the 2027 placeholder in `backend/src/data/avg.py:80-99`.
  - Breakdown panel: the 2026 section for 2026; the generic sentence for 2024 and 2025.
- **Data.** None new. No request to the API or The Blue Alliance; every number in the text
  is fixed. Verified: nothing in the panels reads live data.
- **Weight.** Ship each page's panels inside that page's existing JavaScript, not as a
  separate request, so a panel opens instantly and offline once the page has loaded.
  Measured: all 23 panels plus shared sections are about 4,000 words; the whole of
  `help-content.md` (with its notes) is 24,417 bytes raw and 8,358 bytes gzipped. The
  heaviest page, the event page with nine panels, is believed to add about 4 KB gzipped
  of text; the Teams page about 2 KB. No new requests.

## Blog anchors to add

None exists today (checked in the source above and on the live mirror). Add `id`s:
`/blog/intro#how-does-the-epa-model-work`,
`#what-other-factors-does-the-epa-model-consider` (must also open the collapsed section
when the hash matches), `#how-can-i-use-the-epa-model`, `#what-do-the-colors-mean` (on the
FAQ list item); `/blog/epa#year-normalized-epa`, `#unitless-epa`, `#component-epa`;
`/blog/models#predictive-power`; `/blog/sos#methodology`. The full table is at the end of
[help-content.md](help-content.md). `/blog/v2` is not linked: it is release history.

## How each claim was checked

Code was read on branch `spec/community-round-1`; API figures were fetched from the mirror
between Mon 12-07 23:40 and Tue 12-08 00:10 PT; TBA figures with the API key in the same
window.

| Claim in the panels | Evidence |
|---|---|
| EPA excludes penalty points; predicted score = sum × (1 + foul rate) | `backend/src/models/epa/main.py:180-188`; `Year.get_foul_rate` `backend/src/db/models/year.py:176`; 2026 foul_mean 4.75 / no_foul_mean 127.5 = 3.7%; qm25 red 804.95 × 1.0373 = 834.93 |
| Win chance from score gap; 30 pts ≈ 61%, 100 pts ≈ 81% | `main.py:177-178`, k = -5/8, 2026 score_sd 93.78 (Week 1, `backend/src/data/avg.py:9-40`); computed with the foul scaling removed |
| Favourite won 79% of 2026 matches | `/v3/year/2026` metrics.win_prob.season acc 0.7913 over 24,294 |
| EPA update: share of alliance miss ÷ 3; 1/3 early, 1/5 after 12 quals; playoffs 1/3 | `main.py:86-90` (percent_func × 2/3 from 2016), `:192-217`, `:219-224`, `constants.py` ELIM_WEIGHT |
| qm25 example: red −14.2, blue +6.7 | `/v3/matches?event=2026cancmp`: red non-penalty 592 vs EPA sum 804.95, (−212.95/3) × 0.2 = −14.2; blue 294 vs 193.2, +6.72; 254 347.68 → 333.48, 6238 121.33 → 128.05 |
| RP columns: sum through sigmoid; 0.5 → 50%, 1.0 → 88%, 0 → 12% | `backend/src/models/epa/breakdown.py:16-20`, `math.py` `unit_sigmoid` |
| Traversal RP almost never earned in 2026 | season rp_pred traversal accuracy 0.9964 while predicting ≈0.002; Week 1 mean 0.0 |
| Normalized EPA: 1500 average, 1800 top 1% | `backend/src/models/epa/unitless.py`; 2026 played teams: mean 1502, median 1480, 35 of 3,666 at 1800+ (0.95%) |
| Unitless formula, HighTide 2334 | `unitless.py:11`; 1500 + 250 × (356.94 − 132.03/3) / 93.78 = 2334 |
| Projection 70/30, 40% toward 1450, rookies 1450 | `backend/src/models/epa/init.py:33-40`, `constants.py` |
| Season record includes playoffs, excludes offseason; event record excludes DQ and surrogate | `backend/src/data/wins.py:30-90` |
| Rank from TBA rankings | `backend/src/data/tba.py:478`, `backend/src/tba/read_tba.py:485-505` |
| 1323: site 4.73, official 4.33, one DQ | site `/v3/team_events` 52 RPs / 11; TBA `/event/2026cancmp/rankings` sort_orders 4.33, matches_played 12, dq 1; qm61 dq_team_keys [1323] |
| Event Insights examples (9470 253.7 rank 2; 1678 274.3 rank 6) | `/v3/team_events?event=2026cancmp` and the live page |
| Event EPA = after latest match there; before event = current | `backend/src/models/template.py:119-128`, `backend/src/data/epa/calc.py:45-57` |
| Max/Top 8/Top 24/Mean EPA; 343.4/201.0/125.5/119.7; 80.9%, 0.117 | `backend/src/data/epa/agg.py:216-230`; `/v3/events?year=2026` |
| Alliance Total EPA and 773 | `pagesContent/event/[event_id]/alliances.tsx:61-76`; TBA alliances; team EPAs 343.4 + 315.3 + 114.4 |
| Simulation mechanics; EPA column vs EPA used; 1678 358.7 → 274.3 | `pagesContent/event/[event_id]/worker.ts:99-240, 242-460`, `simulation.tsx:134-145`; `/v3/team_events` stats.start; live run (1678 predicted 1st) |
| SOS score meanings, colour thirds | `worker.ts:463-575`; `shared.tsx:173-187` |
| Breakdown: shift grouping, Teleop Fuel includes endgame, Total = Fuel + Tower | `backend/src/tba/breakdown.py:769-800`, `backend/src/breakdown.py:205-220`; 4414: 75.01+36.42+82.07+77.44+87.57 = 358.51, 358.51 − 1.57 = 356.94 |
| Breakdown fault: three columns always blue | `/v3/year/2026` has no percentiles for total_fuel, teleop_fuel, total_tower; `getEPAColor` with undefined stats falls through to blue; seen on the live Teams Breakdown tab |
| 6238 2026: 360th, 9.7%, Normalized 1646 | live team summary table |
| HighTide 113.7 → 356.9 | `/v3/team_year/4414/2026` stats.start, epa |
| Offseason: event-scoped EPA, never season EPA or record | `backend/src/models/epa/main.py:26-71`, `backend/src/models/template.py:66-75,119-128`, `agg.py:16-18, 204-207`, `wins.py:36` |
| Bubble labels top 50, diagonal lines equal total, zoom | `components/Figures/Bubble.tsx:97-141, 185-195` |
| Upcoming sorts | `backend/src/db_duckdb/main.py:574-583` |

## Faults found (user-visible)

Listed in the design note as a choice for the owner.

1. **Breakdown colours.** Total Fuel, Teleop Fuel and Total Tower have no season
   percentiles in `/v3/year/2026`, so `getEPAColor` returns blue for every value
   (`shared.tsx:61-95`: comparisons with `undefined` are false). Either compute those
   percentiles in `agg.py` (they are derived keys, `backend/src/breakdown.py:205-220`) or
   leave the cells uncoloured when stats are missing. Then drop the "ignore their colour"
   sentence from the Breakdown panel.
2. **Key label.** "Key (Percentile)" is shown under tables whose RP columns use fixed
   cut-offs.
3. **Two names.** "Normalized EPA" (Teams, team summary) and "Norm EPA" (event Insights,
   charts) are one figure.
4. **Ranking Score after a DQ.** `wins.py` drops DQ'd matches from the event record, so
   `rps_per_match` divides by fewer matches than FIRST does.
5. **Simulation EPA column.** It shows the event-end EPA (`simulation.tsx:140`) while
   the run uses `epa.stats.start` or post-match EPAs (`worker.ts:121, 278, 328`). Also,
   for points the pre-event run uses start EPAs but RP strengths fall back to end-of-event
   values (`worker.ts:124-131`, marked TODO). The panel text avoids claiming when the RP
   strengths are taken from.
6. **Blog EPA post is out of date.** It gives K = 0.5 → 0.3 (code: two thirds of that from
   2016, `main.py:86-90`), a margin parameter rising to 1 (code: 0 after 2003,
   `main.py:80-84`), and says RP predictions use the ILS model (code: EPA through a
   sigmoid). The panels link only to its Unitless, Year Normalized and Component sections,
   which match the code.

## Risks

- **Drift.** The text describes code (cut-offs, update rates, foul allowance). A change to
  `getEPAColor`, `percent_func`, `ELIM_WEIGHT` or the projection constants must update the
  panels. Suggest adding "review help text" to the Season Prep checklist in
  `frontend/CLAUDE.md`, since the Breakdown panel's 2026 section and the RP names are
  game-specific.
- **Examples age.** All examples name 2026 explicitly, so they stay true; they may be
  refreshed with the 2027 season.
- **Preseason note.** Depends on the placeholder means in `avg.py` existing only until
  Week 1; if that code changes, the detection rule (no played matches) still holds.
- **Other designers.** If the event tab row is changed to wrap (phone research, section 5),
  nothing here moves: the help button is inside each tab, not on the tab row.

## Believed, not verified

- Highcharts drag-to-zoom on a touch screen: the Bubble Chart panel says "Drag across an
  area to zoom in"; behaviour under a finger was not tested.
- The page-weight figures per page (about 4 KB and 2 KB gzipped) are estimates from the
  word counts, not measured builds.
- The Teams Figures and Compare This Year lines (`components/Figures/YearLine.tsx`) may
  include offseason matches, unlike the team Figures tab; the panels make no claim either
  way.
- Outside system: The Blue Alliance is assumed to keep publishing `/event/{key}/rankings`
  with `sort_orders` and `dq` as it does today; this was checked on 2026cancmp only.
