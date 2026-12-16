# Review of the match-order rule (`fix/match-order-boundary`, head `f95914cf`)

Reviewed Tue 2026-12-15 13:20 PT. Scope: commits `b9df94f8` and `f95914cf`
(`read_tba.match_times`, `match_frame`, `schedule_key`, their callers, the health
check `match_order`, the note `match-times-placed`, the tests).

Terms used below. **The rule**: `read_tba.match_times`. **Production**: the code at
`origin/cph-staging` (`time or get_match_time(…, untimed_bases)`, season order by time
alone). **Frame**: `match_frame`. **Placed**: given a time one second after the match
before it. **Kept**: left at TBA's scheduled `time`. **Team sequence**: the list of one
team's matches in the season's order; if every team sequence is equal under two codes,
the EPA replay is equal.

Evidence: the pipeline's stored TBA answers for every season 2002 to 2026, as unpacked
under `/tmp/claude-1000/s/048246113061/scratchpad/alhu/cache/x` (3,112 events), read
only. Scripts and outputs are in `/tmp/claude-1000/s/048246113061/scratchpad/review5/`
(`scan.py` and `scan.json`: production against the rule, per season; `adv.py`:
constructed cases on the real function and the real health check; `diffev.py`,
`show.py`: single events). The backend suite passes on this head (978 passed).

Verdict: **ship**, with the step in finding 2 done straight after the ship, and
finding 1 fixed before the 2027 season's first event. Nothing blocks.

## Findings

### 1. One wrong time that is inside the frame drags every later match of the event with it (fix soon after)

The rule keeps a time when it is inside the frame and after the match before it, and
places every other match. It walks the schedule greedily, so a single late time early
in the schedule is kept and every later match, however good its time, is placed after
it, one second apart. Production moved only the one match.

Experiment (`adv.py`, section A), real answers of the Newton division (`2024new`,
140 matches, dates 04-17 to 04-20) and Einstein (`2024cmptx`, 04-20), one time changed:

| Change | The rule | Production |
|---|---|---|
| `qm1` timed Sun 04-21 12:00 UTC (inside the frame) | 139 placed, all 140 division matches after Einstein's last match | 1 match after Einstein |
| `qm60` timed the same | 80 placed, 81 division matches after Einstein's last match | 1 match after Einstein |

Three teams play both events; under the rule their division matches would be rated
after their Einstein matches. The health check `match_order` passes in this case (every
time is inside the frame and in schedule order), so nothing would report it beyond the
note `match-times-placed` with a large count.

No stored event triggers it: over every season the rule places 272 matches at 59
events where the least possible is 242, and no event exceeds the least by more than 5.
It needs a new TBA error of this shape in a live season. The known error class "a block
twelve hours late" (2019isde3) on a division's Saturday morning would have this shape.

Smallest fix: keep the longest increasing run of usable times in schedule order (the
`lnds` in `scan.py` is the computation) and place the rest; a single wrong time then
moves only itself. Add the Newton case as a test.

### 2. After the ship, the trailing season fails `match_order` until a full trailing cycle (fix soon after: a ship step)

Health checks run at the end of every cycle (`data/main.py`, `run_invariants`), and a
partial cycle passes over events that are not active, keeping their stored matches and
so the times production gave them (`data/tba.py`, the `continue` for an event that is
not active). The data model does not change, so the snapshot is not refused and nothing
forces a full cycle.

Experiment (`adv.py`, section E): the real check over the 2026 matches with
production's times fails for 7 matches (`2026azrl_sf1m2`, `sf5m2`, `sf9m2`, `sf11m2`,
…, `2026miwyo_sf3m1`); with the rule's times it fails for none. This is computed from
the stored TBA answers, not read from production's snapshot. The 2026 season is the
trailing season until Mon 12-28 00:00 PT, so each trailing cycle would record
`health-check-failed` for 2026 (one Sentry error, then log lines).

Smallest fix: run `make reprocess-year YEAR=2026` (a full trailing cycle) straight
after the ship and confirm `match_order` passes. Past seasons are not checked until
they are reprocessed, and a reprocess re-reads the stored answers, so they do not fail.

### 3. A placed match can pass the frame's end and the season's end (minor)

`prev += 1` has no upper bound. `adv.py`, section B: with one time at the frame's last
second, the three matches after it are placed past the frame; for an event on 12-31
with `qm1` at 23:59:59 UTC, `qm2` to `qm5` are placed on 01-01 of the next year.
Section C: an event whose dates lie outside its season's year has an empty frame
(first after last) and all its matches are placed from the season's last second
onwards, into the next year. The match's `year` field and the season it is replayed in
do not change (the replay is per season), and `match_order` fails for each such match,
so it is seen. No stored event has a time within reach of its frame's end, and none has
dates outside its season. The docstring's "So no match leaves its event's frame or its
season" is not true of these cases.

Smallest fix: when the run of placed matches would pass `last`, place the tail
backwards from `last` (or fail loudly for an empty frame), and test both.

### 4. At a double elimination event played as two-match series, the rule replaces correct times (minor)

`2026azrl` (off-season) played each bracket set as two matches, round by round:
`sf1m1 … sf4m1`, then `sf1m2 … sf4m2`. Its TBA times equal its `actual_time`s. The
rule's order from 2023 is set then match, so it places 8 correctly timed matches, up
to 96 minutes from when they were played (`sf6m1`: 18:00 to 19:36 UTC). Sets of one
round share no team, so no team sequence changes and the EPA is the same; the effect is
the published `time` of those 8 matches and a note that reports an error where TBA had
none. The mirror case (a best-of-three bracket before 2023 with a replay) also leaves
team sequences alone. Smallest fix: none needed for ratings; if the published time
matters, order a round's sets by the event's `playoff_type` instead of the season.

### 5. The published `time` is the placed time, and TBA's time is not kept (minor, to be known)

`Match.time` is one field: the ordering key, and the `time` of the API (`/v3/match`,
`/v3/matches`, `to_dict`) and of the prepared files (event file matches, team match
rows, home files). Nothing keeps TBA's original. Under the rule:

- 272 matches at 59 events of the seasons with times (2006, 2014 to 2026) publish a
  placed time, not TBA's. Most differ by seconds to minutes; at 7 events by 6 to 17
  hours (`2023nhgrs` 16.9 h, `2017mishe` 11.2 h, `2018rismi` 10.7 h, `2019isde3`
  10.3 h, `2018isde3` 9.3 h, `2024micmp2` 8.3 h, `2016waamv` 7.7 h), where TBA's time
  was itself the error.
- Every match of an event with no times (every season before 2014, some off-season
  events) gets a different synthetic time than production's (start + index, not
  start + match number or + 300 + 10 × set + match). Both are synthetic.
- Pages do not show `time`: match tables show `predicted_time`. The one place a page
  falls back to `time` is the home page's upcoming matches (`predicted_time ?? time`),
  for a match that has no `predicted_time`.

Not a regression for visitors; an API user reading `time` as TBA's schedule sees the
placed value for those 272 matches. Smallest fix if that matters: a second field for
TBA's scheduled time. The owner's call; nothing here needs it to ship.

### 6. Every season before 2014 republishes under a new year epoch at its next reprocess, with no rating change (minor, to be known)

The times of nearly all matches before 2014 change (the investigating agent's 2010
run: 5,456 of 5,567 retimed, largest EPA change 0.0), and `time` is in the published
files, so `publish_past_year` will find the pages different and advance the year epoch
of each of 2002 to 2013 when that season is next reprocessed; the seasons 2014 to 2024
that hold a placed match advance too, with real changes. Event pages of those seasons
also list playoff matches match then set (`qf1m1, qf2m1, …`) where production listed
set then match. Nothing reprocesses a past season by itself unless TBA changes a path
(the sweep). One-time, by design of the year epoch; no fix proposed.

### 7. A malformed match now stops the event's read earlier (minor)

`match_times` reads `m["set_number"]`, `m["match_number"]` and `m["key"]` of every
match before the loop that sets an unreadable match aside. `adv.py`, section D: a match
without `set_number` raises `KeyError`; a playoff match whose `set_number` is null
raises `TypeError` in the sort. Production set aside a match whose alliances were
unreadable without reading those fields, and recorded `tba-unreadable`. No stored
answer has such a match. Smallest fix: leave matches for which `_match_teams` is `None`
out of `members`.

## By hunt area

1. **Can the rule move a match where it does not belong?** On the stored answers, no:
   under the rule no match of any season is outside its frame or its year, no two
   matches of an event share a time, and each event's order equals its schedule order
   (0 events failing each, `scan.py`). Constructed: yes in two ways, findings 1 and 3.
   Chain start: one second before the earlier of the event's first day (00:00 UTC,
   clamped to the frame) and its earliest usable time; a wrong early first time is
   kept (as production), a wrong late first time is finding 1. Year's end: clamped by
   the frame except finding 3. Two events for one team: the order in which each team
   meets its events is unchanged in every season (0 teams), and no team's run at an
   event is newly split (0 new, 0 removed). Divisions before Einstein: holds in every
   season with times. Events with no times: placed from the first day in schedule
   order; times and the listing order of playoff sets differ from production, team
   sequences are equal in every season before 2014 (0 teams changed). Wrong dates:
   2019nyli2 (played 2.3 days after its listed end) is inside the frame and kept
   whole. Day 1 wrong, day 2 right: the day 1 times, if inside the frame, are kept and
   day 2 is placed after them; order right, inside the frame. Time zones: an event east
   of UTC starts before its first day's 00:00 UTC and is kept (the frame's three days
   cover it). 2015: one set per round, ordered by match number, which is the played
   order (checked at 2015arc). Double elimination replays (`sf9m2`) follow their set.
   Two-match series: finding 4. Not caused by this change and equal under both codes:
   placeholder robots 9970 to 9999 make team runs interleave between off-season events
   on the same days (53 event pairs in 2025, 57 in 2026) and between 2022arli and
   2022waspo.
2. **Bracket order per season.** The rule's order agrees with TBA's scheduled times at
   all but 43 events of all seasons (2006: 1, 2015: 4, 2016: 2, 2017: 15, 2018: 3,
   2019: 8, 2022: 1, 2023: 1, 2024: 2, 2025: 4, 2026: 2), and there the times are the
   error (looked at 2017cama, 2017gaalb, 2019dal, 2019mijac, 2019caoc, 2015pahat,
   2024necmp, 2025miro, 2022tuis2: a tiebreaker or a round scheduled before the match
   it follows) except 2026azrl (finding 4). Against `actual_time`, playoff order
   disagrees at 24 of 118 events in 2015, 12 of 135 in 2016, 25 of 164 in 2017, 8 of
   178 in 2018, 16 of 193 in 2019, 5 of 52 in 2020, 14 of 183 in 2022, 10 of 184 in
   2023, 20 of 190 in 2024, 11 of 287 in 2025, 13 of 322 in 2026. In the five looked
   at (2015casj, 2017miwmi, 2019wimi, 2023mawor, 2023bcvi) `actual_time` is wrong in a
   block, hours early, and the rule is right. 2006 and 2010 have neither time; their
   team sequences equal production's.
3. **No change where nothing was wrong.** Order within the event changes at 43 events
   with times (list above; the agent's 21 counts fewer because most of the 43 move one
   to three matches) and at nearly every event without times (playoff sets, no team
   sequence changed). Times change with the order unchanged at 16 events with times
   (53 matches, almost all two matches sharing a second, moved by 1 s; 2025mifli,
   2025nhmm, 2025vabrb: untimed playoff matches). Every event whose times the rule did
   not all use is noted; none changes without a note. Team sequences change for 413
   team seasons, all at those events. Readers of `Match.time`: the replay and
   aggregation (`calc.py`, `agg.py`), `playoffs.py`, the checks, the page builders'
   sorts (`site/event.py`, `team.py`, `home.py`, `noteworthy.py`), the API's `time` and
   its sort, the frontend's sorts and the home page's fallback; the settled rule and
   the windows come from event dates, not match times. `defer_missing_breakdown` now
   reads the placed time. Published time: finding 5. Year epochs: finding 6.
4. **The global order across events.** An event whose times the rule uses whole keeps
   exactly TBA's times, so two such events interleave as before. The season's order is
   time then key in `calc.py`, `agg.py`, `playoffs.py` and the checks; times within an
   event are distinct, so ties are only across events and break on the key. The page
   builders sort by time alone; within an event that is now total. The rule gives the
   same times whatever order TBA lists the matches in (the test, and by construction).
5. **The health check and the note.** The check fails for each bad case tried on real
   2025alhu times (`adv.py`, section F: a time in 1900, one second past the frame, in
   the next year, no time, a qualification match after the next, a final before a
   semifinal, a set before the set ahead of it, a qualification match after a playoff
   match, two matches in one second); it names a neighbour, not always the moved match
   (`f1m1 before sf13m1` names `sf12m1`). It passes over 2006, 2013, 2019, 2024, 2025
   and 2026 under the rule (0 failing) and in the suite's rehearsal. It does not read
   results or status, so upcoming matches and an event running late cannot fail it; an
   event whose listed dates change while its matches are not read again could, at the
   frame's edge only. It fails on production's stored times: finding 2. Not covered by
   it: finding 1.
6. **Tests.** Real TBA answers for five events, one of them through the ingest, the
   replay and the checks; the clock is fixed, nothing sleeps or reaches the network;
   the whole suite took 12 s. They would catch a change to the order, the frame or the
   check. They do not cover a late time early in the schedule (finding 1), the frame's
   end (finding 3) or two events sharing teams.
