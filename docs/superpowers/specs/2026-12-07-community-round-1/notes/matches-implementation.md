# Implementer note: playoff names, alliances before playoffs, EPA Change, quick links

Companion to [the design note](matches.md). Written Tue 2026-12-08 against branch
`spec/community-round-1` (frontend and backend at `c314639`), revised the same day after
[the outside review](../reviews/review-outside.md) (F1, F2, F4, F5, F9, F10) and
[the code review](../reviews/review-code.md) (M4, M9, m1-m5). "Verified" means I read the
code or called the API on Tue 12-08; "believed" means I did not.

Mockups: `mockups/matches/*.html`, served from that folder. They load `site.css` (the
mirror's compiled stylesheet with its Google Fonts import removed; Roboto is used from
the system, as on the live site), `mock.css`, `mock.js` and `data.js` (real data, with
its sources in the header comment). No external requests. The phone match row is defined
in the design note under "Phone match row"; `mock.css` is its reference drawing.

## Owners: each rule lives in one place

The code review (M9) found rules that the first draft would have written twice. Each now
has one owner:

| Rule | Owner | The other side |
|---|---|---|
| Playoff match names, round and bracket half | Backend: `match_name` plus two new match fields, `playoff_round` (1-5, or "finals"/"round_robin") and `bracket` ("upper", "lower", null) | Frontend renders the strings and groups by the fields; it has no naming table. `formatMatch` and `compLevelShortNames` in `frontend/src/components/utils.tsx` go away |
| Alliances | Backend: read from TBA in the pipeline, published in the event file | Frontend reads the event file; the browser's TBA call for alliances goes away |
| Alliance chip text | Backend: `red_alliance`/`blue_alliance` on each playoff match hold the chip text ("A3", "DAL"), and the event file's alliance list holds the full names | Frontend renders |
| EPA after qualifications | Backend: `TeamEvent.epa_pre_elim`, fixed (below) | Alliances tab reads it |
| Win prediction, Win Event and Round 1 predictions | Backend: the EPA model's own `predict_match` | Frontend renders `win_event` per alliance and the Round 1 predictions from the event file |
| "Being played" | Frontend: the date window the event page already uses for the freshness ping (`frontend/src/pages/event/[event_id].tsx` 48-62), factored into one function and used for both the ping and the live Webcast | The backend's trailing-window rule decides which years are live; the Webcast rule does not repeat it |

Shared test vectors are needed only where a rule must exist in both languages; with the
owners above, none is.

## What the code does today

| Area | Where | What |
|---|---|---|
| Short match names | `frontend/src/components/utils.tsx` 3-26 | `formatMatch` gives "Semis 4-1", "Finals 1-2" from comp level, set, match |
| Long match names | `backend/src/utils/utils.py` 9-29, sent as `match_name` by `backend/src/db/models/match.py` 230 | "Semis 4 Match 1", "Finals Match 2", from the key alone. The new names need the event's playoff type and year as well (code review m9) |
| Match table | `frontend/src/components/MatchTable.tsx` | One component for every match table. Groups by comp level (354-387). `min-w-[800px]` (323) makes it overflow a phone; `stacked` mode (used only by `pagesContent/matches/upcoming.tsx` 61) is a two-line layout but still 300 px minimum and keeps all columns |
| Win prediction cell colour | `MatchTable.tsx` 249-264 | `myAlliance ? myAllianceWinner : correctWinner`. `myAlliance` is true only on a team page in the "Team" perspective (`pagesContent/team/overview.tsx` 230-250, default true); event tabs pass `teamNum={null}` (`pagesContent/event/[event_id]/matches.tsx` 75), the Matches page passes 0. A tie is red in both (`winner` "tie" never equals a colour) |
| Noteworthy names | `MatchTable.tsx` 78-82 (`rawTitle`), used by `pagesContent/matches/noteworthy.tsx` 88 | "2026cancmp - sf4-1" |
| Event tabs | `frontend/src/pagesContent/event/[event_id]/tabs.tsx` 106-115 | Alliances and "Elim Matches" exist only when `elimsN > 0`, i.e. a playoff match is in the data (any status) |
| Tab hashes | `pagesContent/shared/tabs.tsx` 32-42 | Hash is the title lower-cased with dashes; renaming the tab changes `#elim-matches` to `#playoff-matches`. Add an alias so old links work |
| Alliances tab | `pagesContent/event/[event_id]/alliances.tsx` | Reads `/event/{key}/alliances` from TBA in the browser (12, 53) with the key embedded in `constants.tsx`, and no error path (`utils.tsx` 66-76 throws on non-200; the promise has no `catch`). All tab contents are rendered hidden (`shared/tabs.tsx` 74-79), so the request runs on every page load once the tab exists. Reads `picks` only (11-20): a backup robot is not listed. EPA columns use the latest EPA (57-59) |
| Match page | `frontend/src/pages/match/[match_id].tsx` | Title `data.match.match_name` (71); browser title is the match key (39-43); prev/next only for quals (51-59) |
| Team page | `pagesContent/team/overview.tsx` 254-320; TBA icon `pagesContent/team/main.tsx` 95-102 | |
| Event header | `frontend/src/pages/event/[event_id].tsx` 86-108 | TBA image link; Twitch icon to TBA GameDay when `status === "Ongoing"`. `event.video` is never used by the frontend |
| "Elim" in the UI | `tabs.tsx` 115, `components/filterConstants.tsx` 148 ("Elims Only"), `pagesContent/blog/intro/main.tsx` 153 ("Quals vs Elims") | All three become "Playoff" wording |

## Feature 1: names, grouping, alliance chips

### Formats and counts

TBA `/events/2026` (361 events, verified), `playoff_type` by event type:

| playoff_type | Events |
|---|---|
| 10, double elimination 8 | 318: 56 regional, 125 district, 11 district championship, 10 district championship division, 8 championship division, 1 championship finals (Einstein), 106 offseason, 1 preseason |
| 11, double elimination 4 | 16: 2026micmp (district championship) and 15 offseason |
| 9, bracket of 2 | 3: 2026necmp, 2026oncmp, 2026txcmp (district championship finals) |
| 4, round robin of 6 | 1 offseason (2026nhmm) |
| 1, bracket of 16 | 7 (2 offseason, 5 preseason) |
| 2, bracket of 4 | 2 offseason |
| 8, custom | 5 (4 offseason, 1 preseason) |
| 0 or none | 9 (offseason and preseason) |

The mirror does **not** hold `playoff_type`. TBA's event object, which `read_tba.get_events`
already fetches (webcasts read at 300-310), carries it: store it on the event. Without it,
a 4-alliance bracket cannot be told from an 8-alliance one whose later rounds are not yet
scheduled, and type 9 cannot be told from an 8-alliance event still in its finals.

### Double-elimination rounds

8 alliances (TBA `playoff_type_helper.get_double_elim_round` and `DOUBLE_ELIM_MAPPING`,
read Tue 12-08; every 2026cancmp and 2026cmptx match checked against it): Round 1 = sets
1-4, Round 2 = 5-8, Round 3 = 9-10, Round 4 = 11-12, Round 5 = 13, then `f1m1`-`f1m3`,
overtime `f1m4`-`f1m6`. Upper = 1-4, 7, 8, 11; lower = 5, 6, 9, 10, 12, 13. Routing: M1 1v8,
M2 4v5, M3 2v7, M4 3v6; M5 L1vL2, M6 L3vL4, M7 W1vW2, M8 W3vW4; M9 L7vW6, M10 L8vW5;
M11 W7vW8, M12 W10vW9; M13 L11vW12; Finals W11vW13.

4 alliances, **observed** on 2026micmp and 2026orwv (each match's teams mapped to their
position in `/event/{key}/alliances`, Tue 12-08): set 1 A1vA4, set 2 A2vA3, **set 3 W1vW2
(upper final)**, **set 4 L1vL2 (lower)**, set 5 L3vW4 (lower final), Finals W3vW5. Round 1 =
sets 1-2, Round 2 = 3-4, Round 3 = 5 (TBA `get_double_elim_4_round`). The first draft had
sets 3 and 4 reversed.

### Names

From TBA `Match.verbose_name` (`src/backend/common/models/match.py`): double elimination
"Playoff Match {set}", with " (Play {m})" for replays, finals "Finals {m}"; 2015
(`EventHelper.is_2015_playoff`: year 2015 except `cc`, `cacc`, `mttd`) "{Quarters|Semis} {m}";
otherwise "{Quarters|Semis|Eighths} {set} Match {m}" and "Finals {m}". TBA's classic site
shows these on event, team and match pages (verified for 2026cancmp, 2019casj, 2015casj,
2019cmptx, 2026cc). TBA's newer site (`pwa/app/lib/matchUtils.ts` `matchTitleShort`)
shortens double-elimination names to "Match 4" under a round heading. "(Overtime)" on
finals 4-6 and "Round Robin Match {m}" are this design's; whether FIRST calls the extra
finals "overtime" is believed from TBA's code comment.

Changing `match_name` changes a public API field's values; keep `comp_level`,
`set_number`, `match_number` unchanged.

**Order within a round**: TBA orders by set then match (series together); the mirror
today orders by time. The mockups use TBA's order.

### Alliance chips and division alliances

- **The key bug.** `backend/src/tba/read_tba.py` `get_event_alliances` (513-534) keys its
  dicts by the string `team[3:]`; `backend/src/data/tba.py` 480-481 looks them up by the
  integer team, so `TeamEvent.elim_alliance` and `is_captain` are never set. Verified:
  `record.elim.alliance` is null for all 60 teams at 2026cancmp and all 59 at 2019casj.
  Fix by converting through `parse_team` (so "frc604B" packs correctly).
- **Store the whole list on the event**: for each alliance, TBA's `name`, `picks`,
  `backup` and position in the list. About 2 KB of JSON per event (2,092 bytes measured
  for 2026cancmp), under 0.5 KB compressed. The Alliances tab reads it; no browser call.
- **Chip text**, set on each playoff match as `red_alliance`/`blue_alliance`: "A{n}" when
  TBA's name is "Alliance {n}"; otherwise the name is a division's, and the chip is its
  first three letters, upper-cased, lengthened letter by letter until unique within the
  event. Observed names (TBA `/event/{key}/alliances`, Tue 12-08): 2026cmptx "Archimedes",
  "Curie", "Daly", "Galileo", "Hopper", "Johnson", "Milstein", "Newton", in bracket order
  (sf1m1 is Archimedes against Newton, list 1 against 8); 2026micmp "DTE Energy",
  "Consumers", "Hemlock", "Aptiv"; 2026necmp "Newsom", "Burns". Division alliances list
  four robots. An alliance may field a different three in each match; a robot never fielded
  at the event has no team event there, and the tab shows a dash for its EPA. At 2026cmptx
  every alliance fielded the same three throughout (24 team events for 32 members,
  verified), so each row has one dash.
- Match a side to its alliance by its first robot among `picks` plus `backup.in`
  (TBA `findAllianceNumber` does the same).
- TBA has alliances from 2010 on. None of 2002ca, 2003ca, 2005ca, 2007ca, 2009ca, 2007cmp
  has any (verified; 2010ca, 2011ca do). Old events can carry stale status (2010ca alliance
  1 still says "playing", verified), so `status` is not shown.

### Win prediction cell colour

No change. The rule (from `MatchTable.tsx` 249-264, verified on the live pages: 254's
2026cancmp Quals 4 reads "Lose 1%" in green; the event's Semis 4-1 reads "Red 50%" in red):
on a team page in the "Team" perspective, green if the team's alliance won; everywhere
else, green if the predicted winner won; red otherwise, ties included; white before the
match is played.

## Feature 2: alliances before the first playoff match

### Where the data comes from

The browser's TBA call is removed; the mirror's pipeline is the only reader. What must
change for the mirror's copy to be timely (all verified by reading the code):

1. **Gate.** `check_year_partial` (`backend/src/data/tba.py` 151-159) probes an event's
   `/alliances` etag only when `qual_matches > 0` and `current_match >= qual_matches`.
   Division-alliance events have `qual_matches == 0` (verified: 2026cmptx, 2026micmp,
   2026necmp), so their alliances never move the gate. Probe also when the event is being
   played and has no qualification matches.
2. **Upcoming events.** The ingest reads alliances only for Ongoing and Completed events
   (`tba.py` 403-436). Einstein before its first match is Upcoming, so its alliances are
   never read. Read them for Upcoming events inside their date window too.
3. **The partial shortcut.** `tba.py` 376-380 skips an event in a partial cycle when its
   matches did not change. Alliances are posted between the last qualification match and
   the playoff schedule, with no match change, so they would be skipped until the
   schedule arrives, which is the bug this feature fixes. Skip only when matches and
   alliances are both unchanged.

Freshness after these: within about five minutes while anyone has the event's page open
(the read-triggered ping, `DATA-REFRESH.md` §2, 300 s cooldown), within an hour otherwise.
If TBA is down, the pipeline keeps the last copy and the page shows it.

Cost: the browser's request (2,092 bytes, per page view, using the bundled key) goes away;
the event file grows by the alliance list (about 2 KB raw).

### Observed TBA alliances responses

- During qualifications: `null`, HTTP 200, `Cache-Control: max-age=61`. Observed for
  2026isios (FIRST Israel Off Season, being played) at 00:35 and 00:46 PT Tue 12-08 by the
  recorder in `evidence/tba-2026isios/` and by my own request; 50 of 54 qualification
  matches played, no playoff matches yet.
- After the event: eight objects with `picks`, `declines`, `backup`, `name`, `status`
  (verified, 2026cancmp).
- **Between alliance selection and the first playoff match: not observed** (believed:
  the list with `status` "playing" and zero records). The design does not depend on
  `status`, only on `name`, `picks` and `backup`.
- At division-alliance events, whether TBA posts each division as it finishes or all at
  once: not observed.

### Tab rule

Show the Alliances and Playoff Matches tabs when any of:
- a playoff match exists;
- alliances exist;
- `qual_matches > 0`, every qualification match is Completed, and today is not past the
  event's end date (code review m1: `current_match` counts every level, and finished
  events with no playoffs, such as 2026catstd, or no matches at all would otherwise show
  the tabs forever).

The selection message names the last qualification match, not a time: the mirror stores
`time` (scheduled) and `predicted_time`, not TBA's `actual_time` (`read_tba.py` 419-474,
code review m4).

### EPA after qualifications

`TeamEvent.epa_pre_elim` (`backend/src/data/epa/agg.py` 209-214) is the EPA *before* the
last qualification match (`qual_tms[-1].pre_epas`). Verified: 5940 at 2026cancmp has
`pre_elim` 223.96 but entered the playoffs at 216.0. Change it to the last qualification
match's `epas` (post) value and have the Alliances tab read it.

### Win Event and Round 1 predictions

Computed in the backend after the EPA replay, with the model's own `predict_match` for
each pair of alliances (28 pairs for 8 alliances), then an exact enumeration of the
bracket: 2^13 outcomes for the 13 matches and the best-of-three final (`p² + 2p²(1−p)`).
Played matches are fixed to their results. Published in the event file as `win_event`
per alliance and as predicted scores and win chance for each Round 1 pairing.

Why not in the browser (code review M4): summing the three EPAs and applying
`1/(1+10^(k(R−B)/score_sd))` reproduces the stored predictions for 2024 to 2026 but not
2023, whose capped scoring is applied in `post_process_breakdown`. My check of every
playoff match at Einstein: 2023cmptx worst difference 0.118 (sf6m1: 0.243 against a stored
0.361), 2024cmptx 0.0002, 2025cmptx 0.0001, 2026cancmp 0.0001. Using `predict_match` keeps
one owner and is right for every season.

Shown only while the event's playoffs are unfinished and the event is in a live year
(`trailing.is_live_year`), for playoff types 10, 11 and 9. The 4-alliance routing is the
observed one above. Result for 2026cancmp: Alliance 1 99.8%, Alliance 4 0.1%, the rest
under 0.1%. It ignores that EPA moves during the playoffs and ignores overtime finals.

The enumeration used for the mockups:
`/tmp/claude-1000/s/692560288724/scratchpad/design/matches/extract.py` (scratch, temporary;
the published numbers are in `mockups/matches/data.js`).

## Feature 3: EPA Change

- **All data already held; no added bytes or requests** (verified):
  - Event file (`/v3/site/event/{key}`, `backend/src/site/event.py` 56-80):
    `team_matches[]` carries `epa` (before) and `post_epa` (after). 2026cancmp: 1,250,229
    bytes of JSON, 174,425 zlib-compressed.
  - Team-year file (`/v3/site/team/{n}/{year}`): `team_matches[]` with `epa` and
    `post_epa` (254 in 2019: 56 entries, none missing `post_epa`). For the current year
    the frontend builds the same from event files (`frontend/src/api/team.tsx` 45-47).
  - Match file (`/v3/site/match/{key}`, `site/match.py` 23-47): six entries with both.
  - Public API: `/v3/matches` returns `pre_epas` and `epas`. `/v3/team_matches` does not
    exist on the mirror (404, verified).
- **Change = `post_epa − epa`**, one decimal. Not played: no `post_epa`; show a dash.
- **Playoffs** (verified, `backend/src/models/epa/main.py` 219-224, `breakdown.py`
  190-200): weight `ELIM_WEIGHT = 1/3`; ranking-point components not updated; match count
  not incremented. No update (`template.py` 101-116) for placeholder teams, a playoff match
  where a whole alliance is disqualified, or a match of fouls only: 0.0.
- **Offseason** (verified, `template.py` 64-75, `main.py` 26-72): sandbox forked from the
  real rating, `SANDBOX_SEED_COUNT = 0`; the same subtraction is right. Offseason team
  events have zero records (`src/data/wins.py` excludes offseason matches; `backend/CLAUDE.md`
  gotcha), so the mockup omits the Record line there.
- **Only 3 robots per side are rated** (`main.py` 143-144); a fourth gets a dash.

## Feature 4: quick links

- **TBA**: `https://www.thebluealliance.com/event/{key}`; team
  `https://www.thebluealliance.com/team/{n}/{year}`.
- **FIRST event page**: `https://frc-events.firstinspires.org/{year}/{code}` with TBA's
  `first_event_code`, which the mirror does not hold: store it from the event object
  `get_events` already fetches. Observed Tue 12-08: FIRST answers **404** for a code it
  does not know (OMB, AZRL, zzzzqq, cc, arc; my first draft wrongly said 200, having read
  only the page title) and 200 for a known one. All 215 regional, district and
  championship events of 2026 have a code; the 8 championship divisions differ from the
  TBA key (`2026arc` → `archimedes`), and so do some offseason events (`2026orwv` →
  `orwil2`). Of 108 offseason events with a code, 105 answer 200 and 3 answer 404 (OMB,
  AZRL, wavan); 26 offseason events have no code. Rule: show FIRST whenever the code is
  present. No link checker.
- **FIRST team page**: `https://frc-events.firstinspires.org/{year}/team/{n}`, from 2015
  on: 2002 and 2014 answer 302 to `/Teams/TeamSummary` (a search page); 2015 and 2026
  answer 200 (observed Tue 12-08; the outside review found the same 302 for 2006, 2010,
  2012 and 2013). Not for packed ids above 65535.
- **Webcast**:
  - *Live*: while the event is being played, `https://www.thebluealliance.com/gameday/{key}`.
    "Being played" is the date window of the existing freshness ping in
    `frontend/src/pages/event/[event_id].tsx` 48-62 (start date minus one day to end date
    plus one day, reader's clock), with no year test. Today's header shows the link on
    `status === "Ongoing"`; the date rule keeps it for 2026isios (Sun 12-06 to Tue 12-08,
    being played on Tue 12-08, `CURR_YEAR` 2027) and does not depend on the status, which
    stays "Ongoing" for some finished trailing-year events until window close (code review
    m6).
  - *After the event*: the YouTube webcast with the latest `date`; when that day has
    several (2026cmptx has four dated Sat 05-02), the first listed. The backend keeps only
    the first webcast today (`read_tba.py` 300-310): store the last-day YouTube channel
    instead or as well. 296 of the 306 2026 events with a YouTube webcast date every one.
    Hidden for Twitch-only events after they end (Twitch deletes past broadcasts; believed
    7 to 60 days by account type).
- **Match 13 for reference** (Tue 12-08): event icons for TBA, Statbotics, FIRST Inspires
  and a "YouTube playlist" menu; names only in hover tooltips. Its match page shows each
  robot's rating with a signed change ("213.0 −2.7").
- FIRST's logo: the mockup uses a generic calendar icon (believed: FIRST's logo is
  subject to its brand rules).

## Costs

| Change | Requests | Bytes |
|---|---|---|
| Playoff names and grouping | none | `playoff_type` (about 20 bytes per event), `playoff_round` and `bracket` (about 30 bytes per playoff match) |
| Alliance chips and list | none; the browser's TBA call goes away | about 34 bytes per playoff match plus the alliance list, about 2 KB raw per event |
| Win Event, Round 1 predictions | none | about 15 bytes per alliance and 60 per Round 1 pairing |
| EPA Change | none | none |
| Quick links | none | `first_event_code` and the last-day webcast: under 100 bytes per event |

## Risks

- **Public API values change**: `match_name`, and `record.elim.alliance` once the key bug
  is fixed (TBA's alliance name, null at events without alliances).
- **Past-year pages are immutable hist blobs** (`backend/CLAUDE.md`, "Past-year pages").
  New fields reach a past year only when that year is reprocessed. Until then, past events
  keep today's names and show no chips; the frontend must fall back to today's
  rendering when the new fields are absent.
- **The partial-cycle shortcut** (item 3 under "Where the data comes from") is the piece
  most likely to be missed: without it, nothing changes for users.
- **Win Event near 100%** can read as certainty: ">99%" and "<1%" and the one-line
  explanation above the table are the guard.

## Still believed, not observed

- TBA's alliances response between alliance selection and the first playoff match
  (2026isios had not reached selection when last checked, 00:46 PT Tue 12-08).
- Whether TBA posts division alliances one by one as divisions finish.
- That FIRST calls finals 4-6 "overtime".
- How the phone match row feels on a real phone.
