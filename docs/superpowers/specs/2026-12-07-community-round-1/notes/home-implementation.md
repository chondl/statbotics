# Home page "what is happening now": implementer note

Companion to the design note [home.md](home.md). Mockup: `mockups/home/home.html`, with
states `?state=pre` (preseason), `?state=one`, `?state=busy`, `?state=none`; add
`&expand=2026onham&all=1` for an opened event row and `&shot=1` to hide the mockup bar.
Checks below were made between Mon 12-07 23:30 PT and Tue 12-08 00:15 PT unless stated.

## Owner decisions this design follows

- **Current season only.** The home page shows events of `CURR_YEAR` only
  (`frontend/src/constants.tsx:19`, 2027 today). After the rollover, events of the
  previous year, offseason included, are never shown as running or next. The trailing
  year (`manifest.trailing_year`) plays no part in the home page.
- **Preseason state** from the rollover until the week of the season's first event.
- The offseason 0-0-0 records bug is fixed as its own item this round; the event card
  shows real records and relies on that fix for offseason events of the season's year.

## What the code does today

- `frontend/src/pages/index.tsx:8-63` renders the splash only: `spline.png`, the gradient
  title, the EPA sentence, links to `/teams` and `/blog`. It fetches no data itself.
- Every page, the home page included, loads `manifest.json` and, for the navbar search,
  `teams/all` and `events/all` (`frontend/src/api/header.tsx:9-15`, 15-minute expiry).
  Verified in the browser with a cold cache: those three requests and nothing else.
- The Events page decides "Ongoing" by a date window, not by status
  (`frontend/src/pagesContent/events/shared.tsx:49-74`), but against the UTC date
  (`new Date().toISOString()`, line 49), not the event's local date.
- The event page loads one blob, `event/{key}` (`frontend/src/api/event.tsx`, 1-minute
  expiry), and fires the freshness ping `GET /v3/site/ping/event/{key}`
  (`frontend/src/pages/event/[event_id].tsx:47-61`). The ping starts one probe of the
  whole year at most every 300 s, whichever key it carries
  ([DATA-REFRESH.md](../../../rig/DATA-REFRESH.md), section B). The home page needs one
  ping per load while any event is running, not one per event.
- Season-level files that exist for 2027 (manifest, verified): `events/2027`,
  `team_years/2027`, `team_years/2027.limit=100.metric=epa`, `noteworthy_matches/2027`.
  No such top-100 file exists for 2026.

## Why ten finished events say "Ongoing", and the rule to use

`get_event_status` (`backend/src/data/tba.py:70-101`) returns `ONGOING` for a live year
when an event has matches and either no playoff match exists (`not elim_started`) or the
finals are not finished (`num_upcoming_matches > 0` and no alliance has two finals wins).
Nothing in it looks at dates, so an event whose TBA data never reaches a decided final
stays `ONGOING` for ever. Checked against the API for four of the ten:

| Event | Dates | Matches in the mirror | Why it stays Ongoing |
|---|---|---|---|
| `2026wvrox` | 07-31 to 08-01 | 120 quals played, `qm121`-`qm125` Upcoming | Scheduled quals never played |
| `2026rsr` | 09-18 to 09-19 | `f1m1` played, `f1m2` and `f1m3` Upcoming | Final not decided in TBA's data |
| `2026kylou` | 07-10 to 07-11 | `sf8m1` Upcoming | A playoff match never played |
| `2026catstd` | 10-10 | 9 quals, no playoff matches | Playoffs not in TBA (`status_str` "Quals Over") |

`2026gasuw`, `2026pacra`, `2026paphi1`, `2026txdri1`, `2026txman1` and `2026wieau` also
read "Quals Over", the same case as `2026catstd` (from `status_str`; their matches were
not fetched).

A side effect, believed and not measured: `event_active` (`tba.py:307-309`) treats any
`ONGOING` event as active, so these ten keep their TBA probes in the full cycle for ever.
The partial gate (`check_year_partial`, `tba.py:117-131`) does skip them after end date
plus three days.

The current-season rule already keeps these 2026 events off the home page in 2027. The
same failure will recur with 2027 offseason events, so the rule must not rest on status.

**Rule for the home page.** An event is a running event when its year is `CURR_YEAR` and
today's date in the event's time zone lies between `start_date` and `end_date`,
inclusive. Status labels the stage only. A finished event (decided final) stays as
"Finished" until its last local day ends.

The mirror does not store the time zone. TBA's full event record has it (verified:
`2026isios` gives `Asia/Jerusalem`, `2026catstd` gives `America/Los_Angeles`). Store it
with the event. Until then, a fallback that never drops a running event is: running if
`start_date <= date(now + 14 h)` and `end_date >= date(now - 12 h)` in UTC; it shows an
event up to a day early or late at the edges.

Separately, `get_event_status` could add a date cut-off (a live-year event whose
`end_date` is more than the three grace days past becomes `COMPLETED`). That fixes the
Events page and the API too; the home page does not need it.

## Which state the page is in

Let `first` be the earliest `start_date` of any `CURR_YEAR` event, and `switch` the Monday
of the Monday-to-Sunday week containing `first`. For 2027, `first` is 2027-02-28
(`2027isde1`, a Sunday) and `switch` is Mon 2027-02-22.

| Date | State |
|---|---|
| Before `switch` | Preseason |
| From `switch`, any running event | Event cards (1 to 3) or Your events plus event rows (4 or more) |
| From `switch`, no running event, a later `CURR_YEAR` event exists | No events running: next event(s), all events sharing the earliest later start date |
| From `switch`, no later `CURR_YEAR` event | One line: "No more 2027 events are scheduled." |

`switch` is computed on the date only, in the reader's clock; a day's difference at the
edge is harmless. If `CURR_YEAR` has no events yet (the days right after a rollover, before
TBA lists the season), the preseason state shows its last-season card only.

## Data the design needs, and whether the mirror holds it

### In season

| Needed | Held? | How checked |
|---|---|---|
| Event name, place, dates, type, week, teams, Top 8 EPA | Yes, `events/{year}` and `/v3/events` | API |
| Stage ("Quals 44 of 54" etc.) | Partly. `status_str`, `current_match`, `qual_matches` exist but rest on the status above; derive from matches | API |
| Last 3 results with predicted winner and probability | Yes: `result`, `pred.winner`, `pred.red_win_prob` per match | API, `/v3/matches?event=2026isios` |
| Next 3 matches with expected time | Yes: `predicted_time` is stored (`backend/src/tba/read_tba.py:474`) | Code and API. For `2026isios_qm47` the mirror held 23:30 PT, TBA's own predicted time was 23:53 PT at 23:47 PT. Believed cause: the mirror is a cycle behind and TBA moves the value as the event runs late. Not verified |
| A played match whose score is held back | Shows as status `Upcoming` with no score (`defer_missing_breakdown`, `read_tba.py:426-436`). Rule: an unplayed match scheduled before the latest completed match is "score not posted yet" | API: `2026isios_qm41` Upcoming while `qm42`-`qm44` Completed; TBA gives `actual_time` set and score -1 |
| Rank | Yes, `team_events[].record.qual.rank` | API |
| Record and ranking points | Yes for official events. At offseason events every team reads 0-0-0 today (`backend/src/data/wins.py:35-40` skips `OFFSEASON` matches); fixed as a separate item this round | API, live page, TBA rankings |
| EPA per team | Yes | API |
| Norm EPA for an event before the season's first matches | Yes, `team_events[].epa.norm`; `NORM_MEAN = 1500` (`backend/src/models/epa/constants.py:1`) | API, code |
| Winning alliance after the final | Believed yes: the event blob carries alliances (`tba.py` reads `/alliances`); not checked for a winner field | Code only |
| Webcast | Yes, `video` on the event | API |
| Freshness | `manifest.cycle` is stamped on every manifest write (`backend/src/google/storage.py:145-184`) | Manifest. Believed: a cycle that finds nothing new does not rewrite the manifest, so "Updated" means "last change", not "last check". The live-now file should carry the time of the last TBA check as well |
| Event time zone | **No** | Code: no `timezone` in `backend/src` |

### Preseason (all checked against the API on Tue 12-08)

| Needed | Held? | Source |
|---|---|---|
| Events count and mix (224: 61 regional, 129 district, 25 district championship, 8 divisions, Einstein) | Yes | `/v3/events?year=2027` |
| Calendar by week: start-date range, count, mix, countries | Yes: `week`, `start_date`, `type`, `country`, `district` | Same |
| First events | Yes | Same, sorted by `start_date` |
| Championship dates and state | Yes: `2027cmptx`, TX, 04-28 to 05-01 | Same. The city is not held; the mockup says "Texas" |
| Teams count (3,838), rookies (298), teams by country | Yes: `rookie_year`, `country` | `/v3/team_years?year=2027`, all pages (every team also has `competing.next_event_key`) |
| Top projected teams | Yes: `epa.norm`, sorted by `metric=epa`; first event from `competing.next_event_name` and `next_event_week` | `/v3/team_years?year=2027&metric=epa` |
| Last season's champions | Yes: `2026cmptx` finals, 4065, 4414, 1323 beat 868, 2910, 2046 2-1. The fourth alliance member (1538) came from TBA's alliances; believed to be in the mirror's event blob, not checked | `/v3/matches?event=2026cmptx`, TBA |
| Last season's top 5 | Yes: final `epa.total_points` | `/v3/team_years?year=2026&metric=epa` |

**Placeholders never shown.** Before the 2027 game exists, every 2027 team's EPA in points
is a stand-in: total split equally over auto, teleop and endgame (team 10000:
2.42/2.42/2.42) and three equal ranking-point values (0.1211 each); `/v3/year/2027` gives
`score_mean` 30.0 split 10/10/10 and ranking-point means 0.5. The preseason state shows
Norm EPA instead. Kickoff changes none of these values in the mirror (believed: they change
with the season's code update and the first played matches); the page has nothing to
switch at kickoff.

## Measured sizes and request counts

Transfer sizes as served (compressed):

| File | Bytes |
|---|---|
| `manifest.json` (every page, every minute) | 127,879 |
| `teams/all` (navbar) | 95,041 |
| `events/all` (navbar) | 22,372 |
| `events/2026` | 40,473 |
| `events/2027` | 10,123 |
| `team_years/2027.limit=100.metric=epa` | 10,658 |
| `team_years/2027` (all teams) | 406,938 |
| `event/2026cmptx` | 22,065 |
| `event/2026isios` (38 teams, 54 matches) | 62,158 |
| `event/{key}` for the 38 events running Sat 2026-03-21 | 3,537,806 in all; min 65,866, median 95,611, max 116,863 |

What the home page would add on top of today's three requests (manifest, teams, events):

| State | From today's files | With a live-now file |
|---|---|---|
| Preseason | 3 requests, about 43 KB (`events/2027`, the 2027 top-100, `event/2026cmptx`), plus last season's top 5, which has no small file (the whole of a season's team list is about 400 KB) or an API call | 1 request, about 2 KB (estimated, not measured) |
| No events running | 1 request, about 10 KB, plus the next event's teams, which have no blob of their own | 1 request, about 1 KB |
| 1 running event | 2 requests, about 70 KB (season list and event file) | 1 request, under 1 KB |
| 38 running events | 39 requests, about 3.5 MB | 1 request, about 13 KB |

The in-season estimate comes from the busy-week reconstruction: the full card content for
all 38 events (3 recent, 3 upcoming, top 5 with names, stage, rank 1, next) was 55,171
bytes of JSON and 12,780 bytes zlib-compressed; one event was 610 bytes. Re-read each
minute while open, that is about 13 KB a minute at the busiest.

**A single prepared live-now file is needed** for the busy case (the design note puts the
choice to the owner and recommends it). Suggested shape: built once per cycle for
`CURR_YEAR` only (next to the `upcoming_matches` blobs in `write_objs`,
`backend/src/google/storage.py:411-430`), registered in the manifest like the other
versioned blobs, holding the state and its content: for each running event the full card;
or the next event(s) with top 5 and strength rank; or the preseason summary (counts, weeks,
first events, top 10 projected, last season's champions and top 5). Plus `checked_at` and
`changed_at`. Followed events are stored in the browser only, so the file holds every
running event's card; at about 340 bytes an event that is cheaper than a second request.
The preseason content changes rarely; the file is still rewritten each cycle so the page
has one source.

## How the mockup data was made

- Preseason: `/v3/events?year=2027` (224 events), all 3,838 rows of
  `/v3/team_years?year=2027` for counts, `/v3/team_years?year=2027&metric=epa` for the top
  10, `/v3/team_years?year=2026&metric=epa` for last season's top 5,
  `/v3/matches?event=2026cmptx` and TBA's `2026cmptx` alliances for the champions. "82
  days" counts from Tue 2026-12-08 to Sun 2027-02-28.
- No events running: the same 2027 data, presented as on Mon 2027-02-22 ("Starts in 6
  days"); `/v3/team_events?event=2027isde1` (26 teams). Strength rank 124 of the 190
  events with a Top 8 EPA.
- One event (sample data): `/v3/event`, `/v3/matches`, `/v3/team_events` for `2026isios`,
  fetched Mon 12-07 23:42 PT (mirror cycle 23:31 PT). Under the current-season rule the
  page would not show this event; it stands in for any one running event. Records come
  from TBA rankings, as the mirror will show once the records fix lands. Upcoming times
  are TBA's `predicted_time` values.
- Busy week: the 38 official events whose dates include Sat 2026-03-21 (2026 counts per
  week: 29, 33, 39, 36, 21, 25, 20, 9). Their real matches and team events were fetched
  from the API and the state at Sat 03-21 10:30 PT rebuilt: a match counts as played if
  completed and its time is before then (the mirror's `time` is the scheduled time); ranks
  are rebuilt from the played quals at 3 RP a win, 1 a tie, 1 for each of the three bonus
  RPs, ordered by average RP then average score, so they approximate TBA's order; EPA is
  each team's pre-match EPA in its next match. Playoff alliances are shown as later
  played, though during alliance selection the page would show "Playoffs about 11:00"
  only.

## Risks

- The home page becomes the page most people open during events. Its cost is one small
  file, but the manifest it depends on is 128 KB every minute already; that is today's
  cost on every page and is worth shrinking separately.
- Time zones: without TBA's `timezone` the fallback window shows some events up to a day
  early or late.
- Late offseason events of the previous year (such as `2026isios` in December) disappear
  from the home page at the rollover by decision; readers reach them through Events and
  search.
- The "score not posted yet" rule relies on schedule order; a replayed match listed out of
  order could be mislabelled. Believed rare; not checked.
- Followed events live in the browser's storage; a reader who clears it loses them.
- Competition-week behaviour of the mirror has not been observed.

## What is assumed about The Blue Alliance

| Assumption | How known |
|---|---|
| TBA's event record has `timezone` | Verified for two events |
| TBA's `predicted_time` moves later as an event runs late, and is a better start estimate than `time` | Verified once: `2026isios_qm47` `time` 23:30 PT, `predicted_time` 23:53 PT at 23:47 PT |
| A played match can have `actual_time` and a score of -1 for a while | Verified: `2026isios_qm41` |
| TBA's rankings give record and ranking score for offseason events | Verified for `2026isios` |
| TBA's alliances list a fourth member and a "won" status for Einstein | Verified for `2026cmptx` |
| Some offseason events never get playoff or final results in TBA | Verified from the mirror's copies of the ten events above; not checked in TBA directly |
