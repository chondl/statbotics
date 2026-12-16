# Remaining features: the Records interface between units C and D

What unit C (the Records writer, backend) writes and unit D (the Records pages, frontend)
reads. Both units build from this file alone and do not talk to each other. Rules of each
board (what it ranks, ties, minimums, disqualified and placeholder matches) are in
[the Records design note](../specs/2026-12-07-community-round-1/notes/records.md), as
corrected by section 4 of [the details](../specs/2026-12-15-remaining-features-design-details.md#4-records);
the design is [the remaining-features design](../specs/2026-12-15-remaining-features-design.md#4-records).
This file fixes names, shapes, units and counts; it does not restate the rules.

Terms are the design's: board, board group, record files, prepared file. A **variant** is
one of the views a board keeps in a file under one key: a `side`, a `part`, or the
Offseason view of a team or event board. A **row type** is one of the JSON object shapes
in section 2.

## 1. The 19 boards

### Names, keys, groups

The key is the board's name in every record file, in the server's filtered answer and in
the code of both units. The first six are the Noteworthy file's and the API's keys as built.

| # | Board | Slug (`/records/{slug}`) | Key | Board group (`group`) | Row type |
|---|---|---|---|---|---|
| 1 | Highest scores | `highest-scores` | `high_score` | `match` | MatchRow |
| 2 | Highest combined scores | `highest-combined-scores` | `combined_score` | `match` | MatchRow |
| 3 | Highest losing scores | `highest-losing-scores` | `losing_score` | `match` | MatchRow |
| 4 | Highest auto scores | `highest-auto-scores` | `high_auto_score` | `match` | MatchRow |
| 5 | Highest teleop scores | `highest-teleop-scores` | `high_teleop_score` | `match` | MatchRow |
| 6 | Highest endgame scores | `highest-endgame-scores` | `high_endgame_score` | `match` | MatchRow |
| 7 | Biggest upsets | `biggest-upsets` | `upsets` | `match` | MatchRow |
| 8 | Biggest blowouts | `biggest-blowouts` | `blowouts` | `match` | MatchRow |
| 9 | Closest playoff finishes | `closest-playoff-finishes` | `closest_playoff` | `match` | MatchRow |
| 10 | Best records | `best-records` | `best_records` | `team` | TeamRow / AllTimeRow |
| 11 | Win rate against expectation | `win-rate-against-expectation` | `win_rate_vs_expected` | `team` | TeamRow |
| 12 | Win streaks | `win-streaks` | `win_streaks` | `team` | TeamRow / AllTimeRow |
| 13 | Most matches played | `most-matches-played` | `most_matches` | `team` | TeamRow / AllTimeRow |
| 14 | EPA leaders | `epa-leaders` | `epa_leaders` | `team` | TeamRow |
| 15 | Most improved teams | `most-improved-teams` | `most_improved` | `team` | TeamRow |
| 16 | Most unpredictable events | `most-unpredictable-events` | `unpredictable_events` | `region` | EventRow |
| 17 | Best team of each region | `best-team-of-each-region` | `best_team_by_region` | `region` | RegionRow |
| 18 | Strongest countries | `strongest-countries` | `strongest_countries` | `region` | CountryRow |
| 19 | Districts against regionals | `districts-against-regionals` | `districts_vs_regionals` | `region` | DistrictRow |

Board group labels: `match` "Match records", `team` "Team records", `region` "Event and
region records". Boards appear in this table's order in the tabs, the board list and the
All records view.

### Filters, seasons without a breakdown, rows shown

"Region" means where the event was held on match and event boards, and the team's home on
team boards. A dash means the filter is hidden on that board and its parameter is dropped.

| Board | `year` | All time | `week` | `country` `state` `district` | `playoff` | `side` / `part` | Without breakdown | Rows shown |
|---|---|---|---|---|---|---|---|---|
| 1–3 | yes | – | All, 1–8, Offseason | event | yes | – | offered (full scores) | 10, Show More to 30 |
| 4–6 | yes | – | All, 1–8, Offseason | event | yes | – | **not offered** | 10, Show More to 30 |
| 7, 8 | yes | – | All, 1–8, Offseason | event | yes | – | offered | 10, Show More to 30 |
| 9 | yes | – | All, 1–8, Offseason | event | – (playoffs only) | – | offered | 10, Show More to 30 |
| 10 Best records | yes | yes | All, Offseason (none on All time) | team's home | – | – | offered | 10, Show More to 30 |
| 11 Win rate | yes | – | – | team's home | – | `side`: above, below | offered | 10, Show More to 30 |
| 12 Win streaks | yes | yes | – | team's home | – | – | offered | 10, Show More to 30 |
| 13 Most matches | yes | yes | All, Offseason (none on All time) | team's home | – | – | offered | 10, Show More to 30 |
| 14 EPA leaders | yes | – | – | team's home | – | `part`: the season's parts | offered, total EPA only, no `part` | 10, Show More to 30 |
| 15 Most improved | yes | – | – | team's home (narrows rows, not the field) | – | – | offered | 10, Show More to 30 |
| 16 Unpredictable | yes | – | All, 1–8, Offseason | event | – | – | offered | 10, Show More to 30 |
| 17 Best team | yes | – | – | `country` and `state` only: narrow the regions listed | – | – | offered | 10, Show More shows all |
| 18 Countries | yes | – | – | – | – | – | offered | all rows, no button |
| 19 Districts | yes | – | – | – | – | – | offered | all rows, no button |

- **Without breakdown** means a season before 2016, or one whose game has no score
  breakdown yet (2027 until after kickoff): the file field `breakdown` is `false`.
- Show More appears only when the board, after filters, has more than 10 rows. The line
  under the board is "Showing {shown} of {total}.", where `total` is the board's row count
  after filters, capped at 30 except on boards 17–19.
- EPA leaders' parts: `auto`, `teleop`, `endgame`, `rp_1`, `rp_2` (2016 on), `rp_3` (2025 on);
  labels Auto, Teleop, Endgame and the season's names in `RP_NAMES`.

### Columns

Every board starts with the rank (`#`). The **value** is the number in the green box (on a
phone, and on the All records card); on match boards it is the green column at the left,
as on the Noteworthy boards.

**Match boards** (MatchRow), on a computer: value column, Video (a play icon linking to
`https://www.youtube.com/watch?v={video}` in a new tab, `target="_blank"
rel="noopener noreferrer"`, built by `matchVideo` in `frontend/src/components/quickLinks.ts`;
no icon when `video` is null), Match
(`event_name` and `name`, link `/match/{key}`), Red (`red`, chip `red_alliance`), Blue
(`blue`, chip `blue_alliance`), Scores (`red_score`, `blue_score`, `winner` in bold),
Score Preds (`red_score_pred`, `blue_score_pred`), Win Pred (`red_win_prob`, `pred_winner`
against `winner`). The value column reads `value`, colored red or blue by `value_side`:

| Board | Value header | `value` | `value_side` | `red_value` / `blue_value` |
|---|---|---|---|---|
| `high_score` | Score | higher side's score without fouls (full score before 2016) | that side | each side's score without fouls (full before 2016) |
| `combined_score` | Combined | sum of the sides' scores without fouls (full before 2016) | null | each side's score as summed |
| `losing_score` | Losing Score | losing side's full score | that side | each side's full score |
| `high_auto_score`, `high_teleop_score`, `high_endgame_score` | Auto / Teleop / Endgame | higher side's points in that part | that side | each side's points in that part |
| `upsets` | Chance | winner's chance before the match, percent | winner | null |
| `blowouts` | Margin | winning margin, full score | winner | null |
| `closest_playoff` | Margin | winning margin, full score (0 when decided by tiebreaker) | winner | null |

`value_side` is null where both sides' numbers are equal.

**Team boards** (TeamRow; `/team/{team}/{year}` links), after # come Number (`team`,
with the 20 px icon square) and Name (`name`):

| Board | Columns after Number, Name | Value |
|---|---|---|
| `best_records` | EPA (`epa`), Record (`w`-`l`-`t`), Matches (`matches`), Win Rate (`win_rate`) | `win_rate` |
| `best_records`, Offseason | EPA (`epa`), Record (`off.w`-`off.l`-`off.t`), Matches (`off.matches`), Win Rate (`off.win_rate`) | `off.win_rate` |
| `win_rate_vs_expected` | EPA, Record, Won (`win_rate`), Expected (`expected`), Gap (`gap`), Extra Wins (`extra_wins`) | `gap` |
| `win_streaks` | EPA, Length (`streak`, and "running" when `running`), First Match (`event_names[streak_first_event]` with `streak_first_name` under it, link `/match/{streak_first}`), Last Match (`event_names[streak_last_event]` with `streak_last_name` under it, link `/match/{streak_last}`), Events (`streak_events` alone: "4 events", "1 event") | `streak` |
| `most_matches` | EPA, Matches (`matches`), Events (`events`), Record | `matches` |
| `most_matches`, Offseason | EPA, Matches (`off.matches`), Events (`off.events`), Record (`off.*`) | `off.matches` |
| `epa_leaders` | {Part} EPA (`parts[part]`), Total EPA (`epa`); without breakdown: EPA (`epa`) alone | `parts[part]`, or `epa` |
| `most_improved` | Percentile (`improved.pct_start` to `improved.pct_now`), EPA (`improved.epa_start` to `improved.epa_now`), Score (`improved.score`) | `improved.score` |

EPA cells are colored by `percentiles.total_points` (a part's cell by that part's entry),
as the Teams table colors them.

**All time** (AllTimeRow; links `/team/{team}`): no EPA column.

| Board | Columns after Number, Name | Value |
|---|---|---|
| `best_records` | Record, Matches, Win Rate | `win_rate` |
| `win_streaks` | Length (and "running"), First Match, Last Match (each the event's name with the match's name under it), Events (the count) | `streak` |
| `most_matches` | Matches, Events, Record | `matches` |

**Event and region boards**:

| Board | Columns after # | Value |
|---|---|---|
| `unpredictable_events` | Event (`name`, link `/event/{event}`), Week (`week`; 9 is "Offseason"), Location (`city`, `state`, `country`), Teams (`teams`), Matches (`matches`), Picks Right (`correct`), Accuracy (`accuracy`, red when below `accuracy_median[variant]`) | `accuracy` |
| `best_team_by_region` | Region (state label for `kind` `state`, else `country`), Team (`team` and `name`, link `/team/{team}/{year}`), EPA (`epa`), Teams (`teams`) | `epa` |
| `strongest_countries` | Country (`country`), Teams (`teams`), Best 8 (`best8`), Median EPA (`median`), Best Team (`team`, `name`) | `best8` |
| `districts_vs_regionals` | District (label of `district` from the District filter's labels; null is "Regional teams"), Teams, Median EPA (`median`), Best 8 (`best8`), Best Team (`team`, `name`), Top 100 (`top100`) | `median` |

## 2. The record files

### Where they live

| File | Holds | Read by | Freshness in the browser |
|---|---|---|---|
| `records/{year}/holders` | first row of every board offered, default view | the All records view | year = `CURR_YEAR`: `OWN_WINDOWS`; else `SETTLED` |
| `records/{year}/matches` | the nine match boards, default view, 30 rows each | match boards with no week, region or Comp Level | the same |
| `records/{year}/teams` | the six team boards, every variant, every eligible team | team boards | the same |
| `records/{year}/regions` | the four event and region boards, every variant | event and region boards | the same |
| `records/all/teams` | the three All time boards | team boards with `year=all` | always `OWN_WINDOWS` |

- **Address.** A fixed address, like `home/…`: R2 key `{path}.bin`, never through the
  index or a season's epoch. Backend: written with `site_store.put_fixed(path,
  compress(payload), "public, max-age=60")` (R2 first, skipped when unchanged). Frontend:
  `"records/"` joins `FIXED_PREFIXES` in `src/api/core/resolve.ts`, and the page reads with
  `readFreshOrSettled(path, freshness)`.
- **Encoding.** zlib-compressed JSON (`storage.compress`), as every prepared file. No NaN;
  absent values are `null`.
- **Year from path.** `records/{year}/…` joins the year-from-path rule on both sides
  (`backend/src/google/year_path.py` with `tests/data/year_from_path_vectors.json`, unit
  C; `frontend/src/api/yearFromPath.ts`, unit D). `records/all/teams` has no year.
- **Declared list.** Added in step 3's change (unit F), with a new page kind `records`:

  ```json
  { "path": "records/{year}/holders", "resolve": { "current": "fixed", "trailing": "fixed", "past": "fixed" }, "pages": ["records"] },
  { "path": "records/{year}/matches", "resolve": { "current": "fixed", "trailing": "fixed", "past": "fixed" }, "pages": ["records"] },
  { "path": "records/{year}/teams", "resolve": { "current": "fixed", "trailing": "fixed", "past": "fixed" }, "pages": ["records"] },
  { "path": "records/{year}/regions", "resolve": { "current": "fixed", "trailing": "fixed", "past": "fixed" }, "pages": ["records"] },
  { "path": "records/all/teams", "resolve": { "yearless": "fixed" }, "pages": ["records"] }
  ```

### Fields every season file carries

| Field | Type | Meaning |
|---|---|---|
| `year` | int | the season |
| `breakdown` | bool | the season has a score breakdown; `false` before 2016 and while the game's breakdown is the placeholder |
| `played` | bool | at least one completed match at a season (non-offseason) event |
| `unsettled` | `[[from_ms, until_ms], …]` | **present only while the season is live** (current season; trailing season inside its window), the output of `freshness.season_windows`. `holders` and `matches`: windows of the season's non-offseason events. `teams` and `regions`: windows of every event (their Offseason variants change with offseason events). Absent on a past season |

`records/all/teams` carries `played` and always `unsettled`: the windows of the
non-offseason events of every live season.

### How the edges are represented

| Situation | In the data | The page shows |
|---|---|---|
| No matches played yet | `played: false`; every board array and order list empty; every holder `row: null`, `count: 0` | "No matches played yet in {year}" on cards and boards |
| 12-match minimum not reached | `played: true`; the team board's order list empty; its holder `row: null` | "No team has played 12 matches yet in {year}" (team boards and their cards) |
| A board offered but with no qualifying row (e.g. no event with 50 matches) | `played: true`, empty list | empty table, "Showing 0 of 0." |
| Season without breakdown | `breakdown: false`; keys `high_auto_score`, `high_teleop_score`, `high_endgame_score` absent from `matches` and `holders`; `epa_leaders` has the single variant `total` | boards 4–6 not listed; EPA leaders without part switch |
| Win streak still going | TeamRow / AllTimeRow `running: true` | "running" on the row |
| Narrow filter | rows narrowed by the page from the file (team, event, region boards) or the server's 30 (match boards) | the rows there are; no Show More at 10 or fewer |

`running`: on a season board, the run ends at the team's latest completed season match and
the season is `CURR_YEAR`. On All time, the run ends at the team's latest completed season
match of any season and that match is in `CURR_YEAR` or `CURR_YEAR − 1`.

### Row types

Values in the examples are illustrative, not real results; use none of them as test data.

**MatchRow.** The existing MatchRowData (contract 5.4, backend `site.home.match_row`,
frontend `components/matchRow.ts`), so `PhoneMatchRow` and `winPrediction` take it as is,
plus eight fields.

| Field | Type | Notes |
|---|---|---|
| `key`, `name`, `red`, `blue`, `red_alliance`, `blue_alliance`, `red_score`, `blue_score`, `winner`, `pred_winner`, `red_win_prob`, `red_score_pred`, `blue_score_pred`, `time`, `predicted_time`, `status` | as MatchRowData | `red_win_prob` 0–1, unrounded; scores full scores |
| `event` | string | event key |
| `event_name` | string | the event's name |
| `week` | int | 1–8, 9 for offseason |
| `elim` | bool | playoff match |
| `video` | string \| null | as `Match.video` |
| `value` | number \| null | per the value table above; points as int, `upsets` a percent with 1 decimal; null only for a completed match from 2016 on where a side scored more than 0 and has no breakdown (such a match sorts last) |
| `value_side` | `"red"` \| `"blue"` \| null | |
| `red_value`, `blue_value` | int \| null | |

```json
{"key":"2026micmp2_qm74","name":"Quals 74","red":[8344,5667,3604],"blue":[217,8352,9771],
 "red_alliance":null,"blue_alliance":null,"red_score":89,"blue_score":201,"winner":"blue",
 "pred_winner":"red","red_win_prob":0.9897,"red_score_pred":468.2,"blue_score_pred":301.5,
 "time":1775840400,"predicted_time":1775840412,"status":"Completed","event":"2026micmp2",
 "event_name":"FIM State Championship presented by DTE Energy Foundation - DTE Energy Foundation Division",
 "week":6,"elim":false,"video":"x1y2z3","value":1.0,"value_side":"blue","red_value":null,"blue_value":null}
```

**TeamRow** (`records/{year}/teams`, one per team in any order list).

| Field | Type | Unit, rounding | Null when |
|---|---|---|---|
| `team` | int | team number; above 65535 a packed second robot (show with `formatTeamNumber`) | never |
| `name` | string | the season's team name | never |
| `country`, `state`, `district`, `ca_half` | string \| null | team's home that season, as `team_years/{year}` rows | unknown; `ca_half` before 2026 or outside California |
| `epa` | number | season EPA now (`epa.breakdown.total_points`), 1 decimal | no season match |
| `w`, `l`, `t`, `matches`, `events` | int | season record, matches, events played | never (0) |
| `win_rate` | number | (w + t/2) / matches, percent, 1 decimal | `matches` is 0 |
| `expected` | number | mean of the alliance's chance before each season match, percent, 1 decimal | `matches` is 0 |
| `gap` | number | `win_rate − expected` from unrounded values, points, 1 decimal | `matches` is 0 |
| `extra_wins` | number | (w + t/2) − sum of chances, 1 decimal | `matches` is 0 |
| `streak` | int | longest season win run | 0 when no win |
| `streak_first`, `streak_last` | string | match keys | `streak` is 0 |
| `streak_first_name`, `streak_last_name` | string | the matches' display names | `streak` is 0 |
| `streak_first_event`, `streak_last_event` | string | event keys, names in the file's `event_names` | `streak` is 0 |
| `streak_events` | int | events the run spans | 0 when no win |
| `running` | bool | see above | never |
| `parts` | object | `{auto, teleop, endgame, rp_1, rp_2, rp_3}` as the season has them; points 1 decimal, RPs 2 decimals; `{}` without breakdown | never (may be `{}`) |
| `improved` | object \| null | `{pct_start, pct_now, epa_start, epa_now, score}` (section 4) | team not in the Most improved field |
| `off` | object \| null | `{w, l, t, matches, events, win_rate}` over offseason events only | no offseason match |

```json
{"team":5584,"name":"ICRobotics","country":"USA","state":"WA","district":"pnw","ca_half":null,
 "epa":121.4,"w":15,"l":0,"t":0,"matches":15,"events":2,"win_rate":100.0,"expected":75.4,
 "gap":24.6,"extra_wins":3.7,"streak":15,"streak_first":"2026wasno_qm4","streak_last":"2026wabon_f1m2",
 "streak_first_name":"Quals 4","streak_last_name":"Finals 2","streak_first_event":"2026wasno",
 "streak_last_event":"2026wabon","streak_events":2,"running":false,
 "parts":{"auto":30.2,"teleop":70.1,"endgame":21.1,"rp_1":0.81,"rp_2":0.64,"rp_3":0.22},
 "improved":{"pct_start":61.0,"pct_now":88.2,"epa_start":40.3,"epa_now":121.4,"score":1.18},"off":null}
```

**AllTimeRow** (`records/all/teams`): `team`, `name`, `country`, `state`, `district`,
`ca_half` (the team's current home, from `teams/all`'s Team row), `w`, `l`, `t`,
`matches`, `events`, `win_rate`, and the streak fields as in TeamRow (a run may cross
seasons). Official events of every season since 2002 only.

```json
{"team":254,"name":"The Cheesy Poofs","country":"USA","state":"CA","district":"ca","ca_half":"norcal",
 "w":1102,"l":231,"t":9,"matches":1342,"events":121,"win_rate":82.4,"streak":61,
 "streak_first":"2018casj_qm3","streak_last":"2018cmptx_f1m1","streak_first_name":"Quals 3",
 "streak_last_name":"Finals 1","streak_first_event":"2018casj","streak_last_event":"2018cmptx",
 "streak_events":5,"running":false}
```

**EventRow**: `event` (key), `name`, `week` (int, 9 offseason), `city`, `country`,
`state`, `district`, `ca_half` (string or null, the event's), `teams`, `matches`,
`correct` (int), `accuracy` (percent, 1 decimal; a tie is a wrong pick).

```json
{"event":"2026ncash","name":"FNC District UNC Asheville Event","week":2,"city":"Asheville",
 "country":"USA","state":"NC","district":"fnc","ca_half":null,"teams":38,"matches":75,"correct":49,"accuracy":65.3}
```

**RegionRow**: `kind` (`"state"` for a US state or Canadian province, `"country"` for any
other country), `country`, `state` (code, null for `kind` `country`), `team`, `name`,
`epa` (1 decimal), `teams` (teams of the region with a season match).

```json
{"kind":"state","country":"USA","state":"CA","team":4414,"name":"HighTide","epa":356.9,"teams":312}
```

**CountryRow**: `country`, `teams`, `best8` (1 decimal), `median` (1 decimal), `team`,
`name`, `epa`.

```json
{"country":"USA","teams":2398,"best8":306.7,"median":61.2,"team":4414,"name":"HighTide","epa":356.9}
```

**DistrictRow**: `district` (a code from `VALID_DISTRICTS`, null for "Regional teams"),
`teams`, `median`, `best8`, `team`, `name`, `epa`, `top100` (teams in the season's top 100
by EPA).

```json
{"district":"isr","teams":74,"median":137.8,"best8":211.0,"team":1690,"name":"Orbit","epa":301.6,"top100":3}
```

### The five files

**`records/{year}/holders`**

```json
{"year":2026,"breakdown":true,"played":true,"unsettled":[[1772064000000,1772697600000]],
 "event_names":{"2026mabos":"New England District Boston Event"},
 "holders":{
   "high_score":{"variant":"all","row":{"…MatchRow…":0},"count":30},
   "win_rate_vs_expected":{"variant":"above","row":{"…TeamRow…":0},"count":775},
   "epa_leaders":{"variant":"auto","row":{"…TeamRow…":0},"count":3100},
   "most_improved":{"variant":"all","row":{"…TeamRow…":0},"count":2903},
   "unpredictable_events":{"variant":"all","row":{"…EventRow…":0},"count":205},
   "best_team_by_region":{"variant":"all","row":{"…RegionRow…":0},"count":87}}}
```

One entry per board offered for the season (19, or 16 without breakdown). `variant` is the
default view: `all`, `above` for Win rate, `auto` (or `total`) for EPA leaders. `row` is
that view's first row, in the board's row type; `count` its full row count. The file also
carries `event_names`, the names of the event keys the holder rows' streak fields name.

**`records/{year}/matches`**

```json
{"year":2026,"breakdown":true,"played":true,"unsettled":[[1772064000000,1772697600000]],
 "boards":{"high_score":[/* 30 MatchRow */],"combined_score":[],"losing_score":[],
   "high_auto_score":[],"high_teleop_score":[],"high_endgame_score":[],
   "upsets":[],"blowouts":[],"closest_playoff":[]}}
```

Each board: its 30 first rows in the default view (all weeks, every region, both comp
levels, official events only), in rank order. Offseason and every filter go to the
server (section 3).

**`records/{year}/teams`**

```json
{"year":2026,"breakdown":true,"played":true,"unsettled":[[1772064000000,1772697600000]],
 "percentiles":{"total_points":{"p99":250.1,"p90":160.2,"p75":110.4,"p25":40.3},"auto_points":{"…":0}},
 "event_names":{"2026wasno":"PNW District Snohomish Event","2026wabon":"PNW District Bonney Lake Event"},
 "teams":[/* TeamRow, any order */],
 "orders":{
   "best_records":{"all":[5584,4414],"offseason":[]},
   "win_rate_vs_expected":{"above":[5584,4795],"below":[2990,668]},
   "win_streaks":{"all":[3467,118,4414]},
   "most_matches":{"all":[118],"offseason":[]},
   "epa_leaders":{"auto":[2056],"teleop":[],"endgame":[],"rp_1":[],"rp_2":[],"rp_3":[]},
   "most_improved":{"all":[7725,10131,9025,9470]}}}
```

- `orders[board][variant]` is the board's ranking as team numbers, first place first,
  holding **every** team that qualifies under the board's rule, not a top 30. The page
  narrows by region (rows whose home matches, `matchesDistrict` for `district`) and takes
  the first 30. The page never sorts.
- `percentiles` is `year.percentiles` exactly as `team_years/{year}` carries it.
- `event_names` covers every event key the rows name.
- Offseason variants (`best_records.offseason`, `most_matches.offseason`) rank offseason
  records (`off`), with the 12-match minimum counted in offseason matches; placeholder
  teams 9970–9999 never appear.

**`records/{year}/regions`**

```json
{"year":2026,"breakdown":true,"played":true,"unsettled":[[1772064000000,1772697600000]],
 "percentiles":{"total_points":{"p99":250.1,"p90":160.2,"p75":110.4,"p25":40.3}},
 "accuracy_median":{"all":80.3,"offseason":77.9},
 "boards":{
   "unpredictable_events":{"all":[/* EventRow */],"offseason":[/* EventRow */]},
   "best_team_by_region":{"all":[/* RegionRow */]},
   "strongest_countries":{"all":[/* CountryRow */]},
   "districts_vs_regionals":{"all":[/* DistrictRow */]}}}
```

Every qualifying row, in rank order: every event with at least 50 completed matches (the
page narrows by `week` and region), every region, every country with 8 teams, every
district and the one regional row. `accuracy_median[variant]` is the median accuracy over
that variant's rows (null when it has none).

**`records/all/teams`**: `played`, `unsettled`, `event_names`, `teams` (AllTimeRow) and
`orders` for `best_records`, `win_streaks`, `most_matches`, each `{"all": [...]}`, every
qualifying team (Best records: 100 matches; the other two: 12 matches).

## 3. The server's filtered answer

**Who asks.** A match board (`group` `match`) whose page has any of `week`, `country`,
`state`, `district`, `playoff` set reads the server. Everything else reads a file:

| View | Source |
|---|---|
| All records view | `records/{year}/holders` |
| Match board, no week, region or Comp Level | `records/{year}/matches` |
| Match board with any of them, `week=9` included | the server |
| Team board, any filter, any variant | `records/{year}/teams` |
| Team board, `year=all` | `records/all/teams` |
| Event and region boards, any filter, any variant | `records/{year}/regions` |

**Request**, as built for Noteworthy and unchanged: the frontend calls
`getFilteredNoteworthyMatches(year, {country, state, district, elim, week})` in
`src/api/serverExceptions.ts` (path from `noteworthyPath`):
`GET {BACKEND_URL}/noteworthy_matches/{year}?country=…&state=…&district=…&elim=…&week=…`,
only the parameters that are set, in that order. Page `playoff` becomes `elim` with the
same values (`qual`, `elim`); `week` is 1–8 or 9 (Offseason: offseason events alone). One
answer serves all nine match boards for that year and filter set; the page keeps answers
by year and filters as the Noteworthy tab does, and shows "Loading…" while waiting.

**Response**: the six keys as built, unchanged (`Match.to_dict` rows, the part keys
present from 2016), plus four added keys:

```json
{"high_score":[/* APIMatch */],"combined_score":[],"losing_score":[],
 "high_auto_score":[],"high_teleop_score":[],"high_endgame_score":[],
 "upsets":[/* APIMatch */],"blowouts":[/* APIMatch */],"closest_playoff":[/* APIMatch */],
 "records":{"high_score":[/* MatchRow */],"combined_score":[],"losing_score":[],
   "high_auto_score":[],"high_teleop_score":[],"high_endgame_score":[],
   "upsets":[],"blowouts":[],"closest_playoff":[]}}
```

- `upsets`, `blowouts`, `closest_playoff`: the three new boards in the old rows' shape,
  30 rows each (R4.4).
- `records`: the nine boards for these filters in exactly the `boards` shape of
  `records/{year}/matches` (MatchRow, 30 rows, part keys absent when `breakdown` is false),
  built by the same function that builds the file (R4.1). **The Records page reads only
  `records`.**
- `closest_playoff` (both places) ignores `elim`: playoffs only, whatever the Comp Level.
- An answer that is not 200 or cannot be read is the status line, as built.

## 4. Most improved teams

Rule (details, section 4): the field is the season's teams with at least 12 season matches
whose starting EPA the EPA model made from an earlier season of the team's own; placeholder teams left out. Percentile at the start is the mid-rank share
of the field with a lower starting EPA (`epa.stats.start`); percentile now the same for
current EPA. Each percentile, held between 0.05% and 99.95%, becomes the standard normal
quantile, multiplied by 1.5 (one named constant) when above zero; score = now − start.
Equal scores: higher EPA now first. A region filter narrows the rows; the field stays
every team.

| Field (`TeamRow.improved`) | Type | Rounding |
|---|---|---|
| `pct_start`, `pct_now` | number | percent, 1 decimal, unclamped (the clamp is for the quantile only) |
| `epa_start`, `epa_now` | number | 1 decimal |
| `score` | number | 2 decimals, signed |

Team and name are the TeamRow's `team` and `name`. The page shows "{pct_start} to
{pct_now}", "{epa_start} to {epa_now}" and the score with its sign ("+3.70"), as the
design's top-ten table. Check value on 2026: field 2,911; first four 7725 (+3.70), 10131
(+3.64), 9025 (+3.34), 9470 (+2.99).

## 5. Page parameters

Address `/records` (All records view) or `/records/{slug}`.

| Parameter | Values | Default | In the address |
|---|---|---|---|
| `year` | 2002–`CURR_YEAR` except 2021; `all` on boards 10, 12, 13 | the site's selected year | always written |
| `week` | `1`–`8`, `9` (Offseason); boards 10 and 13: `9` only | All | dropped when All |
| `country` | the Country filter's values | All | dropped when All |
| `state` | the State filter's values | All | dropped when All |
| `district` | the District filter's values, `norcal`, `socal`, `regionals` included | All | dropped when All |
| `playoff` | `qual`, `elim` | All | dropped when All |
| `side` | `above`, `below` (board 11) | `above` | dropped when `above` |
| `part` | `auto`, `teleop`, `endgame`, `rp_1`–`rp_3` the season has (board 14) | `auto`; none without breakdown | dropped when `auto` |

- A parameter the open board does not offer is dropped from the address, both on arrival
  and when moving to another board; `year=all` on a board without All time becomes the
  current season.
- The All records view takes `year` only.
- Example: `/records/biggest-upsets?year=2026&week=3&state=MI`.

## 6. Sizes, 2026, compressed

Estimated by building rows of these shapes with 2026's counts (3,100 teams with 12
matches, 205 events with 50 matches, 87 regions) and zlib level 9. Made-up values
compress worse than real ones, so each figure is an upper bound; the implementer note's
real 3,823-row team table without names, parts or EPA came to 60 KB. The build measures
the real files (R4.11).

| File | Estimate | Design's figure |
|---|---|---|
| `records/2026/holders` | 2–3 KB | about 3 KB |
| `records/2026/matches` | 15–21 KB | about 15 KB |
| `records/2026/teams` | 170–340 KB (rows about 2/3, orders about 1/3) | none |
| `records/2026/regions` | about 9 KB | none |
| `records/all/teams` | 150–365 KB | about 150 KB |

## The team boards' files are split in two (binding; overrides sections 2, 3 and 6)

Measured on real 2026 data, the team boards' file holding every qualifying team weighs
402 KB, and All time's about 434 KB. A team board's default view must not read that. So
each is two files of the same shape:

| File | Holds | Read when |
|---|---|---|
| `records/{year}/teams` | the first 30 team numbers of every `orders[board][variant]`, and in `teams` only the TeamRows those lists name | a team board with no `country`, `state` or `district` set |
| `records/{year}/teams_full` | every qualifying team, as section 2 describes `records/{year}/teams` | a team board with `country`, `state` or `district` set |
| `records/all/teams` | the same cut of the All time boards | `year=all`, no region set |
| `records/all/teams_full` | every qualifying team of the All time boards | `year=all`, a region set |

- Both files of a pair carry `counts`: `{board: {variant: n}}`, the number of qualifying
  teams of each variant, so the page writes "Showing 30 of 2,909" from either file.
- Everything else (`year`, `breakdown`, `played`, `unsettled`, `percentiles`,
  `event_names` cut to the rows held) is as section 2. The `_full` files take the same
  freshness, address rule and year-from-path rule; `records/all/teams_full` has no year.
- The declared list gains both `_full` paths beside the five of section 2.
- A view never reads both files of a pair.

## Choices made here

- Keys for the 13 new boards as in section 1 (`upsets`, `blowouts`, `closest_playoff` from the implementer note).
- Match rows in the file are MatchRowData plus eight fields, not `Match.to_dict`, to keep the file near the design's 15 KB.
- The server answer gains a fourth key, `records`, with MatchRows for all nine boards; the Records page reads only it, so file and server rows share one shape and the frontend computes no value.
- Team and event boards hold every qualifying row (ordered team-number lists for team boards) so region narrowing is exact; this makes `records/{year}/teams` the largest record file.
- Offseason variants of Best records and Most matches played count the 12-match minimum in offseason matches.
- All time has no Week filter; Win streaks and Most matches played on All time ask 12 matches; All time rows show no EPA column and use the team's current home for region filters.
- `running` rule as in section 2 (season boards: current season only; All time: last match in the current or previous season).
- EPA leaders in a season without breakdown keeps one variant, `total`, with no part switch.
- Best team of each region offers Country and State only (no District).
- All records cards carry the holder's row and the board's row count only, not the mockup's second places ("next:", "then Canada").
- Most improved percentiles display with one decimal ("0.3 to 73.4"), as the design's top-ten table, not ordinals.
- `year` always stays in the address; other parameters drop when default; parameters a board does not offer are dropped.
- An offered board with no qualifying row shows an empty table and "Showing 0 of 0.".
- Trailing-season record files carry `unsettled` while live, but the page judges every non-current season's record files `SETTLED`, as the details' freshness table says.
- The year-from-path vectors (unit C) and `yearFromPath.ts` (unit D) change together: the frontend vector test passes only once both are merged.
