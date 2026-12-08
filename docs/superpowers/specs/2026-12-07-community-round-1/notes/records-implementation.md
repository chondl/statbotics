# Records: implementer note

Companion to the design note, [Records](records.md). Everything here was checked on Mon
2026-12-07 between 23:40 and 23:59 Pacific time against the live mirror
(`api-statbotics.popcornpenguins.com`, bucket `blobs-statbotics.popcornpenguins.com`) and
the code on branch `spec/community-round-1`. "Verified" means I ran it or read it;
"believed" means I did not.

## What the code does today

- `frontend/src/pagesContent/matches/tabs.tsx:41-44`: the Matches page has an Upcoming
  tab (current year only) and a Noteworthy tab. For any past year Noteworthy is the only
  tab.
- `frontend/src/pagesContent/matches/noteworthy.tsx`: `NoteworthySection` (lines 24-95)
  draws one board as a green value column plus `MatchTable` with `min-w-[720px]`, inside
  a sideways-scrolling box (line 56). That box is why a phone shows only the red
  alliance. `defaultFilters` (97-103) are country, state, district, playoff, week. The
  offseason notice is at 162-168. The six boards are built at 172-257; the auto, teleop
  and endgame boards only from 2016 (line 214).
- `frontend/src/api/matches.tsx:3-40`: `getNoteworthyMatches` builds
  `/noteworthy_matches/{year}?country=&state=&district=&elim=&week=` and caches it in
  IndexedDB (1 minute for a live year, 1 hour otherwise).
- `backend/src/site/match.py:119-146`: the endpoint. `backend/src/db_duckdb/main.py:473-537`:
  `_noteworthy_filters` (offseason events excluded unless `week == 9`) and
  `get_noteworthy_matches`, six `ORDER BY ... LIMIT 30` queries over the matches joined to
  events.
- `backend/src/google/storage.py:400-409`: `write_objs` publishes
  `noteworthy_matches/{year}` for `CURR_YEAR` only, unfiltered. Filtered views always go to
  the live API.
- Header links: `frontend/src/pagesContent/navbar.tsx:111` (desktop) and `:184` (phone
  menu).
- Filter options: `frontend/src/components/filterConstants.tsx`, `districtOptions` 79-96
  (includes `regionals`), `weekOptions` 126-138 (9 = Offseason), `playoffOptions` 145-149.
- EPA box colours: `frontend/src/components/Table/shared.tsx:53-59` (`CONDITIONAL_COLORS`,
  `getEPAColor`). Bonus ranking point names per year: `frontend/src/constants.tsx:58`
  (`RP_NAMES`).

### Measured on today's Noteworthy

- `noteworthy_matches/2026` is **not in the bucket** (verified: 404 at `v2/`, `hist/1/`,
  `hist/2/`, `hist/3/`; the manifest has no entry). 2026 is the trailing year, and
  `write_objs` publishes only `CURR_YEAR` (2027). So every 2026 Noteworthy view goes to the
  live API: 1,040,562 bytes of JSON, 2.96 s (verified with curl), about 156 KB after
  compression (my zlib figure; the API answers with gzip when asked). Most of the weight
  is `pre_epas` and `epas` on each of the 180 match objects, which the boards never show.

## Data the boards need, and whether the mirror holds it

Per-match fields (verified on `/v3/matches?year=2026`, 24,326 matches): `pred.winner`,
`pred.red_win_prob`, `pred.red_score`, `pred.blue_score`, `result.winner`, scores with and
without fouls, auto, teleop and endgame points, `alliances.*.dq_team_keys`,
`pre_epas`, `epas`, `video`. In DuckDB the same are `epa_win_prob` (red's chance) and
`red_dq`, `blue_dq` (comma lists) in `backend/src/db/models/match.py:53` and `:113`.
`pred.red_win_prob` was present on all 18,164 completed season matches of 2026.

Published files the browser can already use (verified by downloading and decompressing):

| File | Size (compressed) | Holds what the boards need |
|---|---|---|
| `team_years/{year}` | 629,795 B for 2026, 3,666 teams | Season record (W, L, T, count), EPA with breakdown including the bonus ranking points, country, state, district |
| `events/{year}` | 40,473 B for 2026, 340 events | Week, type, location, `metrics.win_prob` with `count`, `acc`, `mse` |

The season record in `team_years` excludes offseason events: for all 3,666 teams it equals
my own count of each team's non-offseason completed matches (verified, 0 differences).
The event `acc` counts quals and playoffs and treats a tie as a wrong pick: I recounted it
from the matches for 2026ncash (49 of 75), 2026mndu2 (61 of 93) and 2026txwac (61 of 65),
all equal (verified).

### Board by board

| Board | Where it comes from |
|---|---|
| Six score boards | Existing `noteworthy_matches` query, unchanged |
| Biggest upsets, Biggest blowouts, Closest playoff finishes | New keys in the same query (below). Needs the backend |
| Best records (season) | Browser, from `team_years/{year}` |
| Best records (offseason, all time) | New `team_records` files |
| Win rate against expectation | New `team_records/{year}`: needs the sum of win chances per team, which only per-match data gives |
| Win streaks | New `team_records/{year}` and `team_records/all` |
| Most matches played (season) | Browser from `team_years/{year}`, except the events column, which comes from `team_records/{year}` |
| Most matches played (offseason, all time) | New `team_records` files |
| EPA leaders | Browser, from `team_years/{year}`, sorted by one breakdown field |
| Most unpredictable events | Browser, from `events/{year}` |
| Best team of each region, Strongest countries, Districts against regionals | Browser, from `team_years/{year}` |
| All records view | New `records/{year}`: the first row of every board for the default scope |

### New prepared files

1. **Three more keys in `noteworthy_matches`**, same filters, 30 rows each:
   - `upsets`: `WHERE result winner in (red, blue) AND red_dq = '' AND blue_dq = ''`,
     `ORDER BY CASE WHEN winner = 'red' THEN epa_win_prob ELSE 1 - epa_win_prob END ASC, time ASC`.
   - `blowouts`: same DQ condition, `ORDER BY abs(red_score - blue_score) DESC, time ASC`.
   - `closest_playoff`: `elim AND winner in (red, blue)`, same DQ condition,
     `ORDER BY abs(red_score - blue_score) ASC, (red_score + blue_score) DESC, time ASC`.
     The Comp Level filter is ignored for this key.

   Also publish `noteworthy_matches/{trailing_year}` while the trailing window is open, and
   send a slim match row (no `pre_epas`, `epas`) to the boards. Both are believed to cut
   the 2026 view from 1 MB and 3 s to one cached file of a few tens of KB; not measured.
2. **`team_records/{year}`**, one array per team that played: team, season W, L, T,
   expected wins (sum of its alliance's win chance), events played, longest win streak
   with its first and last match keys and a "still running" flag, offseason W, L, T and
   matches. Built from 2026 data without the events count and flag: 3,823 rows, 227,571 B
   raw, **60,119 B compressed** (verified by building it). Adding each team's country,
   state, district and EPA lets the team boards filter by region without also fetching
   `team_years` (630 KB); believed about 75 KB compressed with them.
3. **`team_records/all`**: the same counts and streaks across every season, streaks
   allowed to cross seasons. About 9,500 teams (believed, from Brennanbibic's team
   count). Believed about 150 KB compressed by scaling item 2. Past seasons never change,
   so only the current year's part needs recomputing.
4. **`records/{year}`**: the first row of every board, season and offseason, for the All
   records view. The top 10 of all my computed boards came to 35,674 B raw and 7,695 B
   compressed (verified), so first rows alone are believed under 3 KB.

### Cross-season queries

`/v3/matches` without `year` pages 1,000 rows at a time (verified: offset 225,000 returns
1,000 rows, offset 250,000 returns none), so all matches are between 225,000 and 250,000
rows. From a browser that is about 240 requests of about 745 KB each (verified for one
page), not practical. In the backend's DuckDB it is one query; believed cheap, not timed.
`/v3/team_years` without `year` holds about 60,000 rows (verified: offset 60,000 returns
23).

## Requests and bytes a user pays

| View | Requests | Bytes (compressed) |
|---|---|---|
| All records | 1 | `records/{year}`, believed under 3 KB |
| A match board, default scope | 1 | `noteworthy_matches/{year}`, shared by all nine match boards |
| A match board, filtered | 1 live API call per filter set | As today |
| A team board | 1 or 2 | `team_records/{year}` (about 60-75 KB); EPA leaders and the region boards use `team_years/{year}` (630 KB), the same file the Teams page loads and caches |
| Most unpredictable events | 1 | `events/{year}`, 40 KB, shared with the Events page |

## Checking the derived boards on real 2026 data

I downloaded every 2026 match, team year, event and team event from the API and computed
each board with the rules in the design note (scripts kept outside the repository). The
mockups carry the top tens of Biggest upsets, Win rate against expectation (above) and
Most unpredictable events. Checks that the rules give sensible answers:

- **Win streaks** top three: 3467 (54), 118 (52), 4414 (50). Brennanbibic's streaks board
  lists exactly these three 2026 runs with the same first and last matches (verified on
  its page), which also confirms the time ordering across events.
- **Win rate against expectation**: 5584 and 4795, first and second here, are first and
  second on Match 13's own board, which uses its own rating (verified on its page).
- **Biggest upsets without the disqualification rule** puts first two playoff matches where
  a whole alliance was disqualified and scored 0: `2026tuak2_sf1m1` (0 to 24) and
  `2026oncmp2_sf1m1` (0 to 213) (verified, `dq_team_keys` lists all three teams). 367 of the
  2026 season matches have a disqualified team.
- **Closest playoff finishes without the rule** includes `2026txmca_sf6m1`, 0 to 0 between
  teams 9991 to 9999, which are placeholder teams in TBA's data (verified on the API). With
  the rule, the board starts with six playoff matches level on points and decided by the
  tiebreaker, led by `2026nytr_sf12m1` (381 to 381), then 18 matches won by one point.
- **Most unpredictable events**: 205 season events had 50 or more matches; accuracy
  ranged from 65.3% (2026ncash) to 93.8% (2026txwac), median 80.3%. Eight of the bottom
  ten are in weeks 1 and 2, as expected when the site knows least.

Win rate against expectation, below expectation, 2026 (top quarter by EPA, EPA 80.46 or
more, at least 12 matches, 775 teams):

| # | Team | EPA | Record | Won | Expected | Gap |
|---|---|---|---|---|---|---|
| 1 | 2990 Hotwire | 101.3 | 11-18-0 | 37.9% | 53.0% | -15.0 |
| 2 | 668 The Apes of Wrath | 91.0 | 11-19-0 | 36.7% | 51.2% | -14.5 |
| 3 | 467 Center of Mass | 81.5 | 12-30-0 | 28.6% | 43.0% | -14.4 |
| 4 | 1740 Cyber Colonels | 81.2 | 11-19-0 | 36.7% | 48.1% | -11.4 |
| 5 | 1810 CATATRONICS | 102.0 | 12-12-0 | 50.0% | 60.8% | -10.8 |
| 6 | 7656 MC Hammers | 92.2 | 14-16-0 | 46.7% | 57.0% | -10.3 |
| 7 | 957 SWARM | 103.4 | 19-21-1 | 47.6% | 57.6% | -10.1 |
| 8 | 2521 SERT | 87.4 | 17-24-0 | 41.5% | 51.2% | -9.8 |
| 9 | 4607 C.I.S. | 123.3 | 16-16-0 | 50.0% | 59.3% | -9.3 |
| 10 | 6357 The Spring Konstant | 83.9 | 18-30-0 | 37.5% | 45.9% | -8.4 |

Without the top-quarter limit (all 3,100 teams with 12 or more matches), the below side is
led by teams with EPA from 0.6 to 23.6, for example 7903 Tigers, 1-17 with EPA 0.6 and an
expected win rate of 31%. Their expectation comes from their partners, so the board would
measure partners, not the team. That is why the design keeps Match 13's limit.

## Build notes

- A new page, `/records` and `/records/[board]`, reusing `TabsSection` for the four tabs,
  `FilterBar` with a per-board set of filters, and `MatchTable` for match boards on a
  desktop. The phone match block and team row are new; the phone match block is the same
  shape the phone-layout work for match tables needs, so the two should share one
  component.
- The board list on a phone is a native `<select>` with `<optgroup>` per group, so the
  phone draws its own touch-sized list.
- URL parameters: `year` (a number or `all`), `week`, `country`, `state`, `district`,
  `playoff`, and `side` (above, below) or `part` (auto, teleop, endgame, rp_1..rp_3) where
  a board has a switch.
- If the owner chooses **Move** for the Noteworthy tab, `/matches?...` for a past year and
  any Noteworthy link redirect to `/records/highest-scores` with the same filters.

## Risks

- **Predictions are recomputed, not stored at match time.** The mirror replays the season
  whenever results change, and `epa_win_prob` is recomputed from the EPAs before each
  match. Believed equal to what the site showed live, except where a later correction to
  an earlier result changed a team's EPA. Biggest upsets and Win rate against expectation
  inherit this.
- **Upsets often come from a broken robot**, not a better opponent: the favourite in the
  2026 record upset was predicted 468 and scored 89. The board says "lowest chance before
  the match", which stays true; the help overlay should say so.
- **Offseason rules vary**, so offseason records stay on their own boards, as Noteworthy
  does today.
- **Seasons before 2016** have no foul-free score and no auto, teleop or endgame split in
  the noteworthy query; the boards inherit today's handling.
- **Week 8** contains both the championship divisions and Einstein; no separate
  "Championship" choice is added.

## Assumptions about The Blue Alliance

- The disqualification lists come from TBA's match record (`dq_team_keys`), which the
  mirror stores per alliance. Verified present for three 2026 matches; that TBA fills them
  for every event is believed.
- Placeholder teams (9991 to 9999) appear in TBA's playoff records for at least one 2026
  event (2026txmca, verified on the mirror's API). The disqualification rule removes the
  one such match found; a placeholder match without a disqualification would still appear,
  believed rare.
