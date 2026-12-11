# Adversarial review: display fixes after community round 1 (code and data)

Reviewed Fri 2026-12-11 against the worktree `cr2-polish` (branch `spec/cr2-polish`) and
the public read-only API at api-statbotics.popcornpenguins.com. Nothing was built or
changed. Paths are relative to the worktree root.

Severity: **High** = a load-bearing claim is false and the design rests on it;
**Medium** = the spec is wrong or silent about something a builder must decide;
**Low** = inaccuracy or a gap that is cheap to fix.

## Findings, most serious first

### H1. Four-digit scores do occur, and 964 is not the highest three-digit score

Spec (Risks): "Four-digit scores do not occur (the highest in the data is 964)."

Evidence: `GET /v3/matches?metric=red_score&ascending=false` and `metric=blue_score`:

| Match | Event type | Score |
|---|---|---|
| 2026marc_sf9m1 | offseason | 1265 to 1262 |
| 2018inpla_qf3m1 | district | 1080 (blue) |
| 2018tur_qm55 | champs_div (Turing) | 1035 (blue) |
| 2018nyli_qm1 | regional | 987 (red) |

With `elim=false&offseason=false` the top red score is 987 (2018nyli_qm1), then 885.
964 is 2026dal_f1m1, the highest playoff red score of 2026 only.

Should say: four-digit scores exist at official 2018 events and 2026 offseason events.
State what a four-digit score does in the fixed number area (overflow into the dot
slot, shrink, or clip), and test it at the narrowest width.

### H2. The fit claim at 800 px cannot be reproduced. The Score Preds cells, not the Scores cells, are the narrowest

Spec (fix 17 and Risks): "A three-digit bold score with the slot fits its cell at the
table's narrowest width (800 px) with 3 px to spare on each side." "The slot leaves the
least room in the Scores cells."

Evidence, computed from the classes:
- The table is `min-w-[800px]` with `border-2` (`frontend/src/components/MatchTable.tsx:360`).
  Under Tailwind's border-box sizing the inside is 796 px.
- On the team match list, the Video column is a fixed `w-16` (64 px, `:74`, `:369`) and the
  value column (ΔEPA) is a fixed `w-24` (96 px, `:268`, `:389`). That leaves 636 px for the
  share columns.
- Each score cell is `w-1/14` (`:144`, `:163`): 45.4 px. After the 17 px slot, 28.4 px is
  left for the number.
- Each Score Preds cell is `w-1/2` of `w-1/7`, also 45.4 px, but it carries
  `border-double border-l-4` (`:199`, `:218`). Its content box is 41.4 px, which leaves
  24.4 px after the slot.
- The type is `text-sm` (14 px) below the `lg` breakpoint and `lg:text-base` (16 px) from
  1024 px (`:359`). On the team page the table sits in `lg:w-3/4`
  (`frontend/src/pagesContent/team/overview.tsx:357`), so it reaches its 800 px floor
  while the viewport is at or above 1024 px, that is, at 16 px. The page's font is
  Roboto (`frontend/src/styles/base.css:31`). Its digits are about 0.55 em, so a
  three-digit number is about 26.4 px at 16 px and 23.1 px at 14 px.
- Result at 16 px: Scores have about 1 px to spare on each side, and Score Preds do not
  fit (−1 px). At 14 px: about 2.6 px and 0.6 px.

The "3 px" figure is matched by neither font size, and the spec names neither the font
size nor whether the ΔEPA column is present. The 17 px slot holding three `<sup>●</sup>`
was not measured either. In `team-list-before.png` two dots already take about 12 px.

Also, the picture `team-list-after.png` is captioned "with fixes 9 and 13 to 17", but its
scores and ΔEPA values are still centered ("18" and "487", "+5.2" and "+27.9"). Fixes 16
and 17 are not drawn. Yet the Tests table says 17 is "checked by eye ... against the
pictures here".

Should say: name the width at 16 px with the ΔEPA column present, give the computed
room for both Scores and Score Preds, and pick the slot width from a measured
three-dot width. Either draw fixes 16 and 17 in the picture or change its caption.

### M1. Fix 6 leaves out the event page's Breakdown tab

Spec: "Every table of teams on the event page shows 50 rows when the page opens:
Insights, Alliances, Simulation and SOS." and "the event page's four tables set to 50."

Evidence: the event page has a Breakdown tab for `BREAKDOWN_YEARS`
(`frontend/src/pagesContent/event/[event_id]/tabs.tsx:50-63`, `:140`). It renders
`BreakdownTable`, which renders `InsightsTable` (`frontend/src/components/Table/BreakdownTable.tsx:235`).
`InsightsTable` renders the shared `Table` with `paginate={true}`
(`InsightsTable.tsx:190-193`), and `Table` starts every table at `pageSize: 10`
(`Table.tsx:48-51`). So Breakdown pages at 10 exactly like Insights. Alliances never has
more than 10 rows (at most 8 alliances), so the setting changes nothing there.

The same component also serves the Teams page's Breakdown tab
(`pagesContent/teams/breakdownTable.tsx:49`) and the team page's all-years view
(`pagesContent/team/summaryOverview.tsx:167`). The spec names neither.

Should say: five event tables (Insights, Breakdown, Alliances, Simulation, SOS), and
that the Teams page's Breakdown tab and the team page's all-years table keep 10.

### M2. Choice 2's table misses a doubled heading, the event page's Simulation tab

Spec: "Five other tabs have the same repeat ... Not known. Nothing; all six were read in
the code."

Evidence: the tab is titled "Simulation" (`event/[event_id]/tabs.tsx:152`) and its
content opens with `TitleLine title={<span ...>Simulation</span>}`
(`event/[event_id]/simulation.tsx:257-260`). Every other `TitleLine` was checked. Teams
Bubble Chart (`teams/tabs.tsx:55`), Event Bubble Chart (`event/[event_id]/tabs.tsx:69`),
Upcoming (`matches/upcoming.tsx:137`), This Year (`compare/singleYear.tsx:31`) and All
Time (`compare/multiYear.tsx:97`) are doubled, as the spec says. Alliances / "Alliance
Insights", Qual and Playoff Matches / "Match Predictions", event Figures / "Top 16 Teams
by EPA", Teams Figures / "Team EPA Over Time", SOS / "Strength of Schedule", team Figures
/ "EPA Over Time", and the team all-years Overview / "Normalized EPA over Time" differ.
The events page's `TitleLine title=""` (`events/shared.tsx:111`) and the match page's
"Summary" (not under a tab of that name) are not repeats.

Should say: six other tabs, Event Simulation added, so option 1 fixes seven. The
Simulation tab's first row is an explanatory paragraph (`simulation.tsx:263`), so it has
no natural row for the help button.

### M3. The in-season home page is not built from the same panels, so fix 18's values do not "carry over"

Spec: "The same values apply to the in-season home page, whose panels are built from the
same parts: the events panel and the panels beside it get the same border-to-contents
space and the same distance between panels."

Evidence: the preseason page's panels are `Card` (`pagesContent/home/parts.tsx:119-124`,
used at `preseason.tsx:78`, `:135`). The in-season "Events this week" state does not use
`Card`. It is one bordered box (`eventList.tsx:385`, `border border-gray-200 rounded`),
with a filter bar at `px-2.5 md:px-3` (`:386`), a header row at `px-3` (`:424`) and event
rows inside it. Nothing sits beside it, so there is no "distance between panels" on that
state. An opened row's card body is its own three-column grid (`:320`, `md:grid-cols-3
gap-3.5 md:gap-5 px-3 md:px-4`). Only the "nothing listed" state uses `Card`
(`nothingListed.tsx:84`), again with a three-column grid (`:100`).

Raising the column gap from 20 to 48 px in a three-column grid takes 56 px from the
columns, not 28 px as in the preseason page's two columns.

Should say: name each in-season element and its new value. These are the events box's
inner padding, the open card body's grid gap and padding, and the nothing-listed cards.
Then state whether the three-column grids get 48 px. The claim "the page gets about
130 px longer" holds for the preseason page only.

### M4. Fix 10 does not say what happens while the page loads, or where else a single tab occurs

Spec: "When a team's season has only the Overview tab, the tab row is not drawn."

Evidence:
- `pagesContent/team/tabs.tsx:22-40`: while `teamYearData` is undefined (first load, and
  every season switch), `matches` is `[]`, so `tabs` is `[Overview]` alone and
  `TabsSection` shows "Loading data, please wait..." (`shared/tabs.tsx:128-131`). A rule
  of "one tab, no row" would hide the row during every load and bring it back when the
  data arrives, so every team with matches would jump.
- `TabsSection` is shared. The team page's all-years view always has one tab, Overview
  (`team/summaryTabs.tsx:47`). The Matches page in a past season has one tab, Noteworthy,
  because Upcoming is `year === CURR_YEAR` only (`matches/tabs.tsx:42`). A rule placed in
  `TabsSection` changes both of these.

Should say: whether the row shows while loading (recommended: keep the row until the
count is known), and whether the rule is the team season view's only or every single-tab
row (team all-years view, past-season Matches page).

### M5. Fix 8's help button position is wrong for a team that has played, and for a team with a photo

Spec: "The help button moves to the right end of the first row of the tab's contents, the
'EPA Breakdown' row."

Evidence: from the first completed match, fix 11 brings back the record line, which
comes before EPA Breakdown (`team/overview.tsx:158-165` then `:166`). The first row is
then the record sentence. With a robot photo, the record and EPA Breakdown rows sit in a
left column `lg:w-auto lg:flex-grow` beside a 300 px image (`:157`, `:238-242`). "The right
end of the row" is then mid-page, left of the photo, not at the tab's right edge where
the button is today. The picture shows only a team without matches and without a photo.

Should say: one fixed place in both states, for example the EPA Breakdown row in every
case or the tab's top-right corner, and what happens beside a photo.

### M6. Fix 9 is silent on the in-season home page's match tables, which share the cell that draws the check

Spec: "This holds in every match table ... The home page's 'Latest result' keeps both
marks."

Evidence: an opened event card on the in-season home page draws "Recent matches" (and
the next matches) with `PhoneMatchRow` on computers too (`home/eventList.tsx:208-214`,
`:322-325`). `PhoneMatchRow` takes its mark from `winPrediction`
(`components/PhoneMatchRow.tsx:101`, `:199`), the function the match tables use
(`MatchTable.tsx:71`). Removing the check at the source removes it in these home tables
too. The spec's definition of a match table does not include them. "Latest result" is
independent (`homeLogic.ts:239-252`, drawn at `eventList.tsx:91-100`), so the spec is
right that it can keep both marks.

Should say: whether the home card's match rows lose the check (consistent with fix 9) or
keep it. Add them to the term's list of places.

### M7. The listing file is not rewritten on a schedule, so fixes 2 and 5 may not show for days after shipping

Spec: "the page is right as soon as the next rebuild writes the file."

Evidence: `publish_home` runs only inside a data cycle (`backend/src/data/main.py:180`,
`:305`). A probe that finds nothing new rewrites only the live file's `checked_at`
(`home.py:518-532`; `DATA-REFRESH.md` §8: listing "rewritten only when its content
changes"). In the preseason, a cycle runs only when TBA posts something. The rule "you own
correctness in production; observing the feature work is done" (`CLAUDE.md`) then cannot
be met at ship time.

Should say: after `make ship`, the listing is rewritten by a named Makefile target (for
example `make reprocess-curr-year`, per DEPLOY.md). Fixes 2 and 5 are verified live
after that.

### M8. The Upcoming tab is not the match table the spec defines

Spec (terms): a match table has "Match, Red Alliance, Blue Alliance, Scores, Score Preds,
Win Pred" and appears on "the Matches page's Upcoming and Noteworthy tabs". Fix 12: "Both
mix qualification rows and playoff rows from many events, so a chip pushes only some
rows' team numbers sideways".

Evidence: Upcoming draws one `MatchTable` per match with `stacked={true}`,
`showVideo={false}` and `showSubHeaders={false}` (`matches/upcoming.tsx:59-67`). That is a
one-row table headed Match / Alliances / Time / Preds (`MatchTable.tsx:371-377`), with red
over blue. Its matches are unplayed, so fixes 9, 15 and 17 have nothing to act on there.
With one row per table, a chip cannot misalign other rows. The remaining reason is the
out-of-context alliance name. Chips do show there today: `AllianceChip` draws whenever the
match carries `red_alliance`, with or without the `alliances` prop (`PhoneMatchRow.tsx:30-52`).

Should say: define the Upcoming tab's table separately (stacked, one per match). Give
fix 12's reason for it as the alliance named out of its event. List which match-table
fixes apply there (12 and 13's "unchanged" only).

### M9. Fix 3's "Championship line stays as it is today" contradicts using the file's type names

Spec: "The Championship line below it stays as it is today: dates and city." and "The fix
makes the page use the file's names."

Evidence: `preseason.tsx:57` reads `pre.events_by_type.cmp_division`, which is always 0
today (the file says `champs_div`, `backend/src/types/enums.py:36`), so the suffix
"8 divisions and Einstein" (`:66`) never shows. Once the page reads `champs_div`, the line
becomes "dates, city, 8 divisions and Einstein". The same rename turns `weekTypesText`'s
Week 8 into "Championship: 8 divisions and Einstein" (`homeLogic.ts:509-518`), which fix 4
replaces with "Championships".

Should say: whether the Championship line gains "8 divisions and Einstein" (what the code
was written to do) or stays at dates and city (then the suffix code is removed).

### M10. Fix 5 does not say where the names come from or what shape the field has, and the "either order" claim rests on both

Spec: "`last_champions` gains each team's name ... the page reads the new field when
present and falls back ... So the site and the backend can ship in either order."

Evidence:
- `build_listing`'s `names` holds this cycle's teams. In the full cycle those are pruned
  to teams at this season's events (`main.py:285-286`, `prune_teams`), so a 2026 champion
  not registered for 2027 has no name there. `prev_season` reads only the top
  `LAST_TOP` team-years of last season (`home.py:164-165`). A builder must add a lookup.
- The page renders each champion as `{t}` (`preseason.tsx:184-189`). If `teams` became a
  list of objects, an old page would fail on the new file. Either order holds only if
  the name is a new field beside `teams: number[]` (`frontend/src/types/home.ts:70`).

Should say: the names come from last season's team-years (or the Team table), and the
shape is additive, for example `names: string[]` parallel to `teams`. Under `make ship`
the realistic mixes are a new page with an old file (until M7's rewrite) and an old open
tab with a new file. Both are covered by an additive field.

### L1. Fix 16's "true minus sign" and equal-width digits are already today

Evidence: `formatEpaChange` already writes "−" (U+2212) (`components/epaChange.ts:38-44`),
and `EpaChangeSpan` already sets `fontVariantNumeric: "tabular-nums"`
(`EpaChangeValue.tsx:14`). `epaChange.test.mjs:23` already pins "−1.3". The empty value is
an en dash "–", not a hyphen. The Tests row "14, 16: ... a fall is written with a true
minus sign" adds nothing and does not test the alignment. Should say: the change is
right alignment (and the dash's position) only.

### L2. Not every column is a share of the width

Spec: "The table's columns are shares of its width." Video (64 px) and the value column
(96 px) are fixed (`MatchTable.tsx:74`, `:268`). Only the inner six are shares. The
conclusion (no column changes width) holds. The premise matters for H2's arithmetic.

### L3. Choice 1's facts about today's button and the home star

Spec: "the star's tap area is 40 px square on a phone, the size the button has today" and
"The home page already uses a bare star for following an event".

Evidence: the team page uses the non-compact button, `h-9 px-3` with the word: 36 px
tall and wider than tall (`components/FollowButton.tsx:37`, used at
`team/main.tsx:124`). The 40 px square is the compact (event) button on phones. That
compact button keeps `rounded border` (`:36-41`), so the home star is bordered, not bare.
Option A also puts the star on the title line, which `PageLayout` renders from a string
`title` (`pagesContent/shared/layout.tsx:52`). "What changes where" does not mention this
shared layout.

### L4. Fix 18's "inside a panel" value is horizontal only

Spec: "Inside a panel, from its border to its contents | 16 px (12 on a phone)".
Evidence: `px-3 md:px-4` horizontally, but `py-2.5 md:py-3` (10 / 12 px) vertically
(`preseason.tsx:79`, `:136`). Should say whether the top and bottom go to 24 / 16 as well.

### L5. Existing tests that pin text this spec changes are not listed

Only the check-mark test is named. Also affected:
- `frontend/tests/home.test.mjs:365-370`: `typesText` with `cmp_division`/`cmp_finals`
  ending ", Championship", and `weekTypesText` → "Championship: 8 divisions and Einstein".
- `frontend/tests/home.test.mjs:371`: `countriesText` cutting at four, which fix 2 replaces.
- `backend/tests/test_home_files.py:172`, `:180`: exact `events_by_type` and exact
  `last_champions` equality.
- `frontend/tests/matchRow.test.mjs:50-71`: the named check-mark test.

### L6. Fix 11 with offseason-only matches

`numCompletedMatches` counts every completed match, offseason included
(`team/tabs.tsx:23`). The season record excludes offseason matches (help
`panels.ts:103`). A team whose only completed matches in a season are offseason ones gets
the Figures tab and, by fix 11's rule, "a record of 0-0-0". Should say which matches count.

### L7. The fake data cannot be rendered in a browser as the Risks section says

Spec: "Its spacing is checked against the recorded in-season fixtures from community
round 1." The fixtures (`frontend/tests/fixtures/home/listing-2026-03-21.json`,
`live-2026-03-21.json`) are read only by node tests. Nothing in `frontend/src` loads a
fixture, and the preview address serves the live bucket (DEPLOY.md). Should say how the
page is shown with them, for example by intercepting the two home reads in `playwright-cli`.

### L8. Counting

"Sixteen are settled by what you said; two carry a choice". The table marks 17 as Settled
(fix 8 included) and 1 (fix 7) as a choice. Choice 2 is a question beside a settled fix.

## Per-lens dispositions

1. **Identity & entities.** Pass, checked. No new entity, identifier or id grammar. The
   followed-team list keeps its key, the team number. `last_champions` gains a display
   name, not an identifier.
2. **Single source of knowledge.** Finding. Event type names live in three places: the
   backend `EventType` (`enums.py:31-38`), `TYPE_NAMES` / `weekTypesText` (`homeLogic.ts:460-518`)
   and `districtLabel` (`nothingListed.tsx:23-33`). The raw-label bug came from the two
   frontend copies drifting from the backend, and the spec corrects the strings without a
   guard. The only listing fixture has no championship types (`listing-2026-03-21.json`:
   district and regional only). Recommend one frontend map used by both home files, and a
   test that feeds the map every `EventType` value.
3. **State layer & caching.** Finding: M7. The listing file is rewritten only on a data
   cycle, so the shipped fix depends on an unstated rebuild. There is no new state. The
   page size and the follow list are in-browser and eventually-consistent-tolerant by
   nature.
4. **Config, secrets & environment.** Pass, checked. There are no new config values,
   environment variables or secrets. The page size of 50 is a component setting.
5. **Layering & placement.** Low finding (L3). Option A needs a slot in the shared
   `PageLayout` title line, which "What changes where" omits. The match-name shortening
   stays in the page, and the backend keeps owning `display_name`. That placement is right.
6. **Succession.** Finding. The fallback to "today's lookup" for champion names has no
   sunset. Under `make ship` it is needed only until the first rewrite (M7). Remove it in
   the same change, or state the condition. The dead `cmp_division`/`cmp_finals` keys in
   `homeLogic.ts` and `nothingListed.tsx` should be removed, not kept beside the new keys.
   `MARKS.check` is unused once fix 9 lands. Narrative sweep: the help panel in "Help
   text to approve" is right. `panels.ts` mentions no check mark, page size, Follow on the
   team page, or "Playoff Match" (verified), so no other panel changes.
7. **Vocabulary & naming.** Low finding. The spec uses "panel" for the home page's
   bordered sections (fix 18) and for help panels ("Help text to approve"). Name the
   first "card", as the code does (`Card`). "ΔEPA" on the column and "EPA Change" on the
   match page are a deliberate, documented mapping, and the proposed help text states it.
   That is acceptable. The defined term "match table" is wrong for Upcoming (M8) and
   leaves out the home card's match rows (M6).
8. **Security invariants.** Pass, checked: security-neutral. The tenet holds: no new
   file, no server call, no Worker, and the two exceptions are untouched
   (`api/serverExceptions.ts` is unchanged by any fix). Following stays in local storage.
   No new outbound channel.
9. **Proportionality.** Low finding. The browser measurement for "and N more" (a layout
   effect plus a re-measure on resize and font load) serves a case the spec says no 2027
   week reaches. The cheapest sufficient version is a fixed cap, for example nine
   countries, with "and N more" after it. Measure only if a real week overflows. The
   either-order fallback (lens 6) is likewise cost without a matching risk.

## Claims verified correct

- The listing file names the types `champs_div` and `einstein` (`enums.py:36-37`, written
  by `_enum(e.type)` at `home.py:193-194`, `:215`). The page expects `cmp_division` and
  `cmp_finals` (`homeLogic.ts:464-465`, `nothingListed.tsx:29-30`). Today `typesText`
  prints them raw through its `rest` loop.
- 2027 data (`/v3/events?year=2027`): 61 regionals, 129 district, 25 district_cmp,
  8 champs_div, 1 einstein. Week 8 has 9 events, all championship, country USA. Week 2 by
  count then name is "USA, Canada, Australia, China, Chinese Taipei, Israel". Week 3 has
  the most countries, seven.
- Week countries are sorted by name today (`home.py:216`). `teams_by_country` is already
  count then name (`:219`).
- The 2026 champions are 4065 Nerds of Prey, 4414 HighTide, 1323 MadTown Robotics (event
  2026cmptx). The page takes names only from `top_projected` and `last_top`
  (`home/main.tsx:132-134`).
- Fix 18's "Today" column: between panels 16 (`Card mb-4`), banner to title 20 (Intro
  `mb-4` collapsing with HeadLine `md:mt-5`), horizontal inner 16/12, column gap 20,
  stats to columns 12, above "First events" 16 (`mt-4`), under column titles 6
  (`SectionTitle mb-1.5`), phone stack gap 14 (`gap-3.5`).
- Fix 6: "Rows / Page" offers 10/25/50/100, and the controls show only above 10 rows
  (`Table.tsx:66-71`, `:142`).
- Fix 10: Figures appears only with a completed match (`team/tabs.tsx:37-40`). `#figures`
  with no Figures tab falls back to the first tab (`shared/tabsLogic.ts:8-13`), today too.
- Fix 11: a past season with no matches shows only "No matches played."
  (`overview.tsx:110-116`). The record line shows today in the current season
  regardless (`:158-165`).
- Fix 8: the "Overview" `TitleLine` is a slim title with a rule (`TitleLine.tsx:31-37`).
- Fix 13: `display_name` gives "Playoff Match N", "(Play M)", "Finals N", "Round Robin
  Match N" and "Quarterfinal N Match M" (`backend/src/data/playoffs.py:202-219`). The team
  list's playoff heading is "Playoffs" / "Playoffs · Alliance N"
  (`matchGroups.ts:139-145`). Noteworthy shows `event display_name`
  (`MatchTable.tsx:31-36`, `rawTitle` at `noteworthy.tsx:97`). The match page's heading
  and title use `matchHeading` / `matchPageTitle` (`matchNames.ts:34-41`).
- Fix 14: the column header is `valueColumn.header = "EPA Change"` on both layouts
  (`overview.tsx:91`, `PhoneMatchRow.tsx:74`). The match page's section is headed
  "EPA Change" (`match/[match_id]/epaChangeSection.tsx:79`).
- Fix 15: the double rule left of the value column (`MatchTable.tsx:268`) and the rule
  left of the Win label (`:240`) are as described. No rule is drawn between label and
  percent today.
- Fix 17: dots show from 2016, the third from 2025, none on playoff rows
  (`MatchTable.tsx:39-46`, `:155-157`, `:212-214`). An unplayed match's Scores cell shows
  the expected start, centered (`:179-191`).
- Fix 12: the team list and the event tabs pass chips. Noteworthy and Upcoming draw
  chips from the match's own `red_alliance`.
- Help: only `team.overview` names "EPA Change" (`panels.ts:310`). No panel mentions the
  table check mark, the page size, the tab row or the team page's Follow button.
- Tenet: no fix adds a read. `home/listing` stays in `backend/tests/data/prepared_files.json:22`
  by path only, so a new field does not touch the declared list.
