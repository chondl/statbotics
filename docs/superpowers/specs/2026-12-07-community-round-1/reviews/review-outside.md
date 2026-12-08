# Adversarial review: outside systems and failure modes

Reviewer focus: assumptions about systems the mirror does not control, and what a user sees
when they fail. Spec under review:
[2026-12-07-community-round-1-design.md](../../2026-12-07-community-round-1-design.md),
[implementation-overview.md](../implementation-overview.md) and the six implementer notes in
[notes/](../notes/). Observations were made Tue 2026-12-08 between 00:25 and 00:50 PT.
Raw responses and the scripts that fetched them are in the reviewer's scratch folder
`/tmp/claude-1000/s/692560288724/scratchpad/review-outside/` (`bin/` scripts, `tba/`,
`tbaweb/`, `first/`, `frccolors/` responses). That folder is temporary. About 45 TBA API
requests, 9 TBA web pages, 35 FIRST pages, 3 FRC Colors and GitHub requests and 17 YouTube
oEmbed requests in all.

## Verdict

Not ready as written: the playoff design (items 1 and 12) misses the championship formats where the alliances are divisions. Its 4-alliance bracket is also wrong, which TBA data shows today.
Several outside-system "beliefs" can be settled now. Three are contradicted: a per-event avatar bulk endpoint exists, FIRST answers 404 for bad codes, and the 4-alliance routing is wrong.
The rule that each outside system has a fake kept true by recorded evidence is not met. Neither is the owner's scope test on new moving parts: the operator steps and new scheduled jobs are not put to the owner.

## Findings

### F1 (material). Championship formats with division alliances are not designed

**Design element.** Spec item 12, "Older seasons" table, line 1170: "2023 on, some district
championships (16 events in 2026) | Double elimination, 4 alliances". Term "Alliance number:
1 to 8, given at alliance selection" (line 82) and "Alliance chip ... A1 to A8" (line 83).
Item 1 tab rule (lines 145-148, overview item 1: "show both tabs when every qualification
match is completed"). Edge cases (lines 188-196) list 16-alliance, round robin and custom
formats only.

**Check.** `GET /api/v3/events/2026` and `/events/2027` (full records), counting
`playoff_type` and `event_type`; `/event/{2026necmp,2026micmp,2026cmptx,2022cmptx}/alliances`
and `/matches/simple`; TBA web pages for 2026micmp and 2026necmp
(`bin/batch2.sh`, `bin/tbaweb.sh`).

**Observed.**
- Of the 16 type-11 (4-alliance double elimination) events in 2026, **15 are offseason**
  events (type 99). The only district championship among them is 2026micmp, Michigan's
  finals between its four division winners.
- Three 2026 district championships are **type 9, "Elimination Bracket (2 Alliances)"**:
  2026necmp, 2026oncmp and 2026txcmp, a best-of-three finals between two division winners. They
  have only `f1m1` to `f1m3`. The spec's table does not mention this format. 2027 repeats
  it: 2027necmp, oncmp and txcmp are type 9, and 2027micmp is type 11 with four
  divisions.
- At these events and at Einstein, TBA names each alliance after its division
  ("DTE Energy", "Consumers" at 2026micmp; "Newsom", "Burns" at 2026necmp; "Archimedes" to
  "Newton" at 2026cmptx, listed alphabetically). No alliance number is given at a
  selection. The bracket pairs them by list position (2026cmptx `sf1m1` is list 1 against
  list 8).
- These events have **no qualification matches**. Under the item 1 rule ("every
  qualification match completed"), zero of zero is complete, so both tabs appear on the
  first morning. The Alliances tab would then show "Alliance selection is next.
  Qualification matches ended with Quals N at ..." with nothing to fill N.

**What a user sees if unchanged.** On the most-watched events of the season (Einstein and
the Michigan, New England, Ontario and Texas championship finals), chips read "A1" and "A2"
where TBA and the venue say "Archimedes" or "Burns". The team page heading says "Playoffs ·
Alliance 3" for a division winner. The Alliances tab shows a broken selection message
all day. The spec's 4-alliance row describes an offseason format as a championship one.

**Smallest fix.** In item 12, replace the 4-alliance row's text with "mostly offseason
events; Michigan's championship finals". Add a row for type 9 ("2 alliances, division
winners: Finals 1 to 3; heading Finals"). Add one edge case to items 1 and 12: "At
Einstein and at district championship finals, alliances are divisions. The chip and the
team page heading show the division name, the tabs follow the playoff matches only, and
the selection message is not shown." In the overview's entity table, say that the
alliance's identifier at these events is TBA's `name`, not a number.

### F2 (material). The 4-alliance bracket routing and halves are wrong, and a played event shows it

**Assumption.** Overview line 306: "4-alliance halves believed".
[matches-implementation.md](../notes/matches-implementation.md) lines 46-48 ("3 lower, 4
upper, 5 lower") and 123-124 (routing "M3 L1vL2, M4 W1vW2, M5 L4vW3").

**Check.** For 2026micmp and 2026orwv (both type 11, played through), map each playoff
match's first red and blue team to its alliance's position in `/event/{key}/alliances`
(`bin/batch2.sh` and the inline script in the review session).

**Observed.** On both events: set 1 is A1 against A4, set 2 is A2 against A3, **set 3 is
W1 against W2 (upper)**, **set 4 is L1 against L2 (lower)**, and set 5 is L3 against W4
(lower final). This is the reverse of the note for sets 3 and 4. TBA's 2026micmp page
groups Playoff Match 3 and 4 under "Round 2".

**What a user sees if wrong.** At every 4-alliance event (Michigan's championship
finals and about 15 offseason events a year), the headings say the winner of Match 3
"moves to the lower bracket" when it goes to the upper. The Win Event figures are computed
over a bracket that does not exist.

**Smallest fix.** Correct the two lines in the matches note. In the overview, change line
306 to "Observed against 2026micmp and 2026orwv". Add 2026orwv to item 12's test table.
Remove the bullet "Which bracket half each round of the 4-alliance ... belongs to" from the
spec's "What is not known" (line 1687).

### F3 (material). The Updated line cannot tell "TBA quiet" from "TBA down" from "mirror stuck"

**Design element.** Spec lines 485-489 (green under 20 minutes; amber "Results may be
behind" when older and a match was due). Overview item 4 "checked-at and changed-at
times". [home-implementation.md](../notes/home-implementation.md) line 114 ("The live-now
file should carry the time of the last TBA check") and lines 169-178 ("built once per
cycle").

**Check.** Read [DATA-REFRESH.md](../../../rig/DATA-REFRESH.md) §3 "The shared gate": a
probe that finds no etag change returns `skipped` and writes nothing. Only a real change
starts a cycle.

**Observed (from the code's design record).** A file "built once per cycle" is never
written when the gate skips. So `checked_at` advances only when something changed, which
makes it the same as `changed_at`. When TBA is down, the gate's probe raises, and nothing
is written either. The overview names no writer for `checked_at` on the skip path, and
the gate is designed to write nothing.

**What a user sees.** During a field delay (no match played, so no TBA change), the line
turns amber "Results may be behind" while the mirror is current. During an hour-long TBA
outage the user sees exactly the same amber line, so it does not say what happened. The
event page, which most readers open next, has no freshness line at all.

**Smallest fix.** Choose one of two, and say which in the overview:
- (a) Drop `checked_at`. Word the amber line as "No new results for 47 min" (a fact about
  the data, true in every case).
- (b) Have the gate stamp its last successful probe time somewhere the page already
  reads (the manifest is re-read every minute). This is a new write on the hot path,
  and a lens 9 cost to name.

(a) is the cheaper one and enough.

### F4 (material). Item 1 rests on a browser-to-TBA request with an embedded key and no failure state

**Design element.** Overview item 1: "the existing browser request to TBA's alliances
endpoint". Matches note lines 85-88. Spec Problem 11 (line 1606) notes the key in the
bundle but leaves it a candidate.

**Check.** `frontend/src/pagesContent/event/[event_id]/alliances.tsx:53`
(`getAlliances(eventId).then(...)`, no `catch`) and `frontend/src/utils.tsx:66-76`
(`readTBA` throws on any non-200). `GET /event/2026isios/alliances` during that event's
qualifications.

**Observed.** During quals the endpoint answers `null` (4 bytes, 200, `max-age=61`). That
settles the "before selection" half of overview line 308, which was only believed. The
frontend has no error path. If TBA is down, slow, rate-limits the shared key, or revokes it,
the promise rejects and the tab keeps its waiting message, "appear here as soon as The Blue
Alliance posts them ... Reload the page". The mirror already fetches and etag-probes
`/alliances` every cycle ([DATA-REFRESH.md](../../../rig/DATA-REFRESH.md) §3), so it holds a
copy no more than five minutes old while anyone has the page open.

**What a user sees.** In the gap item 1 exists to fill, a TBA hiccup leaves the Alliances
tab, Win Event and the Round 1 bracket all empty. A reader who reloads as told sees the
same thing. Every reader's browser also spends the shared key.

**Smallest fix.** One sentence in item 1: "If The Blue Alliance cannot be reached, the tab
shows the alliances from the mirror's last update, marked with their time." In the
overview, use the mirror's copy (`elim_alliance`, which the key-bug fix fills) as the
fallback. Also add the browser-side TBA call to the outside-systems table with its
stand-in (see F6).

### F5 (material). The live Webcast link disappears for previous-season events still being played

**Design element.** Overview lines 235-237: "Running event rule. An event of `CURR_YEAR`
whose local dates include today ... Used by item 4 and by item 9's live Webcast." Spec line
868: "'Being played' means ... the same rule as a running event on the home page".

**Check.** `GET /event/2026isios` on Tue 2026-12-08 00:25 PT: dates 12-06 to 12-08,
`Asia/Jerusalem`, two YouTube webcasts. `/event/2026isios/matches/simple`: qm49 played
00:17 PT, qm50 to qm54 pending. `CURR_YEAR` is 2027.

**Observed.** An event of the trailing year was being played while this review ran. The
mirror keeps such events fresh on purpose (the trailing window,
[DATA-REFRESH.md](../../../rig/DATA-REFRESH.md) §1). Today its event page shows the live
icon (status Ongoing). Under the rule as written it shows no live Webcast, because 2026 is
not `CURR_YEAR`. Every offseason event from the October rollover to Dec 27 is in this
position.

**What a user sees.** A regression: the live link vanishes from the event pages of
late-season offseason events, the ones the trailing window was built for.

**Smallest fix.** Item 9 defines "being played" by dates alone, for any live year (the
current year, or the trailing year while its window is open). The home page keeps its
owner-decided `CURR_YEAR` filter on top. This splits the shared piece into two names:
"being played" (dates) and "running event" (dates plus current season). Lens 7 then
holds as well.

### F6 (material). No stand-in and no durable recorded evidence for the outside systems

**Design element.** Overview "Tests" (lines 427-431): "No test reaches TBA, FIRST, FRC
Colors or the mirror: record the responses the notes used and replay them."
[icons-implementation.md](../notes/icons-implementation.md) lines 18-20: raw TBA responses
are in the designer's scratch folder, "which is temporary". The small and matches notes say
the same of their scripts.

**Check.** Read `backend/tests/`. TBA is faked ad hoc per test (`monkeypatch` of
`get_*_tba` functions, a fake `session` in `test_tba_fetch.py`). No recorded-response store
exists (`backend/tests/data/` holds two vector files). Listed
`/tmp/claude-1000/s/692560288724/scratchpad/design/` (132 MB, still present, will be
cleared).

**Observed.** The overview's outside-systems section gives status and impact for each
assumption, but for no system does it say:
- what stands in for it in tests (TBA in the backend; TBA in the browser for alliances;
  FRC Colors; the Census table; FIRST, YouTube and Twitch, which are links only and need
  no fake, and the overview should say so);
- where the recorded responses will live, or which ones to keep (2026cancmp event and
  alliances; 2026isios matches with qm41 at -1; 2026micmp and 2026orwv for 4-alliance
  routing; 2026necmp for type 9; 2026cmptx and 2022cmptx; a `team_media` page; the FRC
  Colors `?all` answer; the two Census files with their vintage).

The fakes are also not marked with which behaviours were seen and which are only believed.

**What a user sees if wrong.** Nothing at first. The cost arrives later: when production
disagrees, nobody can tell whether the fake or TBA changed. The evidence behind every
"observed" row disappears with the scratch folder.

**Smallest fix.** Add a column "Stand-in in tests / recorded evidence" to each table in the
overview's "Assumptions about outside systems". Add one paragraph: "Recorded responses are
committed under `backend/tests/data/tba/` (and `frontend/.../fixtures/`) with the fetch date.
Each fake marks believed behaviours. Copy the listed files out of the scratch folder before
it is cleared."

### F7 (material). The avatar fetch is a new scheduled job of unstated trigger and size, and a bulk form exists

**Design element.** Overview item 5 and line 302 ("No bulk avatar endpoint in API v3 |
Believed"). [icons-implementation.md](../notes/icons-implementation.md) lines 141-147
(daily conditional fetch plus a weekly unconditional refetch, "believed to fit beside
`refresh_teams`") and 243-245 (about 3,800 requests, 16 minutes). Spec item 5 line 660:
"a page about a season shows that season's icons".

**Check.** TBA's OpenAPI document (`/swagger/api_v3.json`, version 3.29.13), the paths
containing "media". Then `GET /event/2026cascmp/team_media`.

**Observed.** **`/event/{event_key}/team_media` exists.** For 2026cascmp, one request (154
KB, `max-age=61`) returned 182 media items including **59 avatars with `base64Image`**, all
for 2026. A season's sprites need about one request per event (361 events in 2026, fewer
with avatars) instead of about 3,800. Event sprites need exactly one. Other gaps:
- The overview does not say which trigger runs the job (a new Cloud Scheduler job, the
  hourly gate, the daily sweep). It does not say whether the job holds `PIPELINE_LOCK`. A
  16-minute run under the lock during an event would make the gate answer
  `pipeline-busy`, delaying results.
- The job fetches "live years" only, yet pages about 2018-2025 must show those seasons'
  icons. No backfill of past seasons is planned or costed. With per-team requests it would
  be about 8 x 3,800 requests; with `team_media` it would be a few thousand.

**What a user sees.** If the job holds the lock: results that lag at the busiest time. With
no backfill: every past-season page shows placeholders, against item 5's edge case.

**Smallest fix.** Overview line 302 becomes "Observed: per-event bulk
`/event/{key}/team_media`". The icons note uses it. Name the trigger (the existing daily
sweep, outside the lock). Add a one-time past-season backfill to item 5's backend list.
State it in the spec as a cost (see F8).

### F8 (material). New operator steps and moving parts are not put to the owner

The owner's scope test is "not dramatically more complicated". The owner-facing spec names
some costs (GitHub issues to read, the courtesy note) but not these:

| New step or part | Where it hides | Surfaced to the owner? |
|---|---|---|
| Post-deploy `make reprocess-curr-year`, because new ingest fields (time zone, playoff type, FIRST code, webcasts, city, postal code) are on events whose etags have not moved ([DATA-REFRESH.md](../../../rig/DATA-REFRESH.md) §4) | Not stated anywhere | No |
| Reprocessing every past year (2002-2026) so alliance chips, playoff type and FIRST codes reach past seasons (matches note "Risks") | Overview item 12, one clause | No |
| Hand-written California aliases (North Hollywood, Winnetka, Carmel, and Ventura for events), and a new one each time a `WARNING` is logged for an unplaced team, which only works if someone reads the log | [small-implementation.md](../notes/small-implementation.md) 192-198 | No: spec line 771 says only "a team with no usable address appears under neither half" |
| Checking FIRST's California rule and the championship rosters each season | Spec "What is not known" | Listed as unknown, not as a yearly step |
| Daily avatar job plus weekly full refetch (F7); daily FRC Colors fetch | Icons note | Partly: item 14 says "once a day". [DATA-REFRESH.md](../../../rig/DATA-REFRESH.md) says "no second scheduler", and no update to it is planned |
| A live-now file rewritten every cycle and required to agree with the event page; `team_records/all` recomputed on every result | Owner choice "Where the home page's data comes from" | Yes, as a cost |
| FRC Colors as a new outside dependency | Item 14, owner choice | Yes |
| Switching on GitHub issues and reading them; a courtesy note to FRC Colors' author | Owner choices | Yes |

**Smallest fix.** Add one section to the spec, "What this round adds to running the
mirror", listing the first five rows in plain words. Add the new scheduled work to
[DATA-REFRESH.md](../../../rig/DATA-REFRESH.md)'s narrative-sweep list. Of the five, the
past-year reprocess and the alias upkeep are the ones a reader of the spec would not
guess.

### F9 (minor). FIRST answers 404, not 200, for a code it does not know

**Assumption.** Overview line 322 ("A missing page answers 200 with 'Team or Event Not
Found'. Observed for four codes"). Spec owner choice "The FIRST quick link at offseason
events", lines 1497-1500 ("a wrong link cannot be detected").

**Check.** `bin/first.sh`, plus `curl -s -o /dev/null -w '%{http_code}'
https://frc-events.firstinspires.org/2026/{OMB,AZRL,zzzzqq,cc,MAWOR1,nshor,azgle}`, both
GET and HEAD.

**Observed.** OMB, AZRL, zzzzqq and cc answer **404**, with the "Team or Event Not Found"
text in the body. MAWOR1, nshor and azgle answer 200. Either FIRST changed, or the
designer's check read the body and not the status.

**What a user sees.** Nothing directly. The owner choice is framed on a false premise.

**Smallest fix.** Correct line 322 and the choice's "What it is" paragraph. Do not add a
link checker (lens 9). The existing two options stand, and "Never for offseason" loses
part of its reason.

### F10 (minor). FIRST team pages do not exist before 2015

**Design element.** Spec item 9 "Team page" (lines 883-885): FIRST link "for the year
shown".

**Check.** `curl -s -o /dev/null -w '%{http_code} %{redirect_url}'
https://frc-events.firstinspires.org/{2002,2006,2010,2012,2013,2014,2015,2026,2027}/team/254`.

**Observed.** 2002 to 2014 answer **302 to the generic `/Teams/TeamSummary`**. 2015,
2026 and 2027 answer 200. Old event pages (2002/ca, 2010/ca) answer 200 with "Limited data
is available".

**What a user sees.** On team pages for 2002 to 2014, the FIRST link opens an unrelated
search page.

**Smallest fix.** Item 9: "The team FIRST link is shown from 2015." Add the cut-over to the
overview's FIRST table as observed.

### F11 (minor). "Score not posted yet" can be false, and can stay for hours

**Design element.** Spec line 523; overview line 292.

**Check.** `/event/2026isios/matches/simple` at 00:26 PT; `backend/src/tba/read_tba.py:24-35`.

**Observed.** qm41 had `actual_time` Mon 12-07 22:43 PT and score -1 at Tue 12-08 00:26 PT,
1 h 43 min later, with qm42 to qm49 all scored. Separately, the mirror defers a match
whose score TBA has posted but whose breakdown is missing, for up to 24 hours
(`BREAKDOWN_GRACE_SECONDS = 24 * 3600`, year 2016 on). In that case TBA, one tap away
through the new quick link, shows the score while the card says "score not posted yet".
`post_result_time` is null on every 2026isios match, so it cannot help.

**What a user sees.** A card claiming TBA has no score when TBA shows one. Or a stale
"not posted" line among Recent matches for the rest of the day.

**Smallest fix.** Word it as "Quals 41, result not in yet". Say that Recent matches counts
it as one of its three only within the last N matches (a number for the designer).

### F12 (minor). Avatars removed by FIRST have no takedown path

**Design element.** Item 5 edge cases; icons note (weekly unconditional refetch, single
icon files cached a week, past-year sprites under `hist/` that "never change after the
year closes").

**Observed (design reading).** If FIRST removes an offensive avatar, the current season
falls back to the team's earlier avatar automatically within a day to a week, and the
single icon files stay cached a further week. A past season's sprite keeps the avatar for
ever unless that year is reprocessed. No operator path is described.

**What a user sees.** An avatar FIRST took down, still shown on the mirror for up to two
weeks, and for ever on that season's pages.

**Smallest fix.** One line in the icons note: "To remove an avatar now, run `make
reprocess-year YEAR=…` (past) or the avatar step (current). It rebuilds the sprite under
a new hash." Rare enough that nothing more is worth building (lens 9).

### F13 (minor). Browser storage failures are described only as "clears it"

**Design element.** Spec line 617 ("a reader who clears it loses them") and the "Things the
browser remembers" list; icons note line 206 (`localStorage`).

**Observed (code and platform behaviour, not a device test).** Today's only
`localStorage` use (`pages/apikey.tsx`) is unguarded. When storage is blocked (cookies off
in Firefox or Chrome), `localStorage` access throws. A private window keeps choices only
until it closes. Safari deletes storage written by a site's scripts after seven days of
browser use without a visit to that site (WebKit's tracking prevention, documented by
WebKit, believed, not tried here). A reader who follows an event in Week 1 and returns in
Week 3 on an iPhone may find "Your events" empty.

**What a user sees.** At worst a home page that fails to draw (blocked storage). More
often, follows and filters that quietly vanish.

**Smallest fix.** One edge case in item 4: "If the browser cannot store choices, Follow
still works for the visit. Choices may be forgotten by private windows, and by Safari
after a week away." In the overview: all storage reads and writes are guarded.

### F14 (minor). FRC Colors: no fail-closed rule, and the values reach SVG unchecked

**Design element.** Spec item 14 line 1269 ("the chart still works when FRC Colors is
down"); icons note lines 194-196 ("the previous index stays").

**Check.** `curl 'https://api.frc-colors.com/v1/team?all'`; GitHub API for the repository.

**Observed.** 200, 329,287 bytes, 3,206 teams, `cf-cache-status: DYNAMIC`, no
`Cache-Control`, no rate-limit headers (matches the note). The repository was renamed to
`jonahsnider/frc-colors.com`. It is Apache-2.0 for code, was pushed to on Mon 2026-12-07,
and is not archived. The README still states no terms for the data. "Previous index stays"
covers a failed request, but not a 200 with an empty or reshaped body. The colours become
SVG fill and stroke values.

**What a user sees.** If the site returns an empty list, every dot turns light blue the
next day. If the site goes away for good, colours freeze and new teams stay light blue,
with the credit line still shown.

**Smallest fix.** One line in the icons note: "Keep the previous colours unless the
answer parses and has at least, say, 2,000 teams. Accept only `#rrggbb` values." That is
also the lens 8 guard.

### F15 (minor). A cancelled or deleted event, and a followed key that no longer exists

**Observed (design reading).** Nothing in the spec or notes covers an event that TBA
cancels or deletes mid-week. A cancelled event that keeps its dates is a running event
for its whole date range, showing "Not started" and "Schedule not posted yet". A followed
key that vanishes from the season is not handled.

**Smallest fix.** One edge case in item 4: "An event with no schedule by its last day
shows as Not started and leaves with its dates. A followed event that no longer exists is
dropped from Your events."

### F16 (minor). The 122-of-122 check includes one team placed by a hand-written alias

**Design element.** Spec line 731: "places every one of the 122 teams at the two
championships on the side FIRST used".

**Check.** An independent placement (`bin/halves.py`, postal code to county first, then
city to county, with the Census files the designer downloaded) over the full team
records from `/district/2026ca/teams`, `/district/2027ca/teams` and
`/event/2026{cancmp,cascmp}/teams`.

**Observed.** 2026: 296 teams, 144 north and 149 south automatically, 3 unplaced (11024
North Hollywood, 9772 Winnetka, 2035 Carmel). With the aliases this gives 145 and 151, as
the note says. Rosters: 61 of 61 at cancmp and 60 of 61 at cascmp placed correctly. The
62nd (11024) is unplaced without its alias, and the alias was written knowing the
answer. **2027 (not checked by the designers): 301 teams, 151 north and 147 south, the same
3 unplaced, no new ones.** 2027 California events: 18, 9 per side by reading their cities,
two in Ventura needing the alias. Note `/teams/simple` omits `postal_code`, so the ingest
must read the full team record.

**What a user sees.** Nothing. The claim is one team stronger than its evidence.

**Smallest fix.** Spec line 731: "121 of the 122 by rule, and one through a hand-written
entry". Overview line 344 and spec line 1706: mark 2027 teams and events as observed. Note `/teams/simple` in
the small note.

### F17 (minor). One playoff naming function in two languages

**Design element.** Overview "Playoff naming function" (lines 238-240): "One function ...
Used everywhere ..., including the backend's `match_name`". The backend is Python and the
frontend TypeScript.

**Smallest fix.** Follow the repo's precedent (`tests/data/year_from_path_vectors.json`,
checked by both suites). Put the (year, playoff type, level, set, match) to name table in
one vectors file that both implementations test against. Include the 2026micmp, 2026necmp
and 2022cmptx rows.

## Failure modes, from the user's side

| Failure | What the design says the user sees | Disposition |
|---|---|---|
| TBA down or slow for an hour during an event | Home: amber "Results may be behind" if a match was due. Alliances tab: nothing designed | F3, F4 |
| TBA posts a score without its breakdown | "Score not posted yet", though TBA shows a score, for up to 24 h | F11 |
| Avatar missing | Placeholder; earlier year's avatar | Covered |
| Avatar changes mid-season | Sprite rebuilt at most daily; single files up to a week late | Covered (stated) |
| Avatar offensive, removed by FIRST | Nothing | F12 |
| Webcast link dead | Nothing. Sample: 15 of 16 last-day 2026 YouTube recordings public, 1 answered 403 | Minor; acceptable as is, say so in item 9 |
| Event has no time zone | Date window a day wide | Covered. Observed 0 of 361 (2026) and 0 of 227 (2027) events lack `timezone`, so the fallback is rarely needed |
| Event added mid-week | Picked up by the events etag within the hour | Covered by existing pipeline |
| Event cancelled mid-week | Nothing | F15 |
| Team at two events in one week (division and division finals, Week 0 plus an event, two offseasons) | Nothing explicit. Each event card and sprite is per event; harmless | Pass |
| Season rolls over | Owner decision: home page current season only; preseason state | Covered for home; F5 for the Webcast |
| Offseason event uses B-teams | Base team's icon; FIRST link left out | Covered. Not covered: halves for a B-team (it has no address). It appears under neither half, which is right |
| FRC Colors disappears | "Chart still works" | F14 |
| County rule changes for 2027 | Listed as not known | F8 (yearly step), F16 (2027 teams now observed) |
| District changes its championship structure | Not designed; it already happened in 2027 data (types 9 and 11 with divisions) | F1 |

## Observed and confirmed

- `timezone` present on every 2026 (361) and 2027 (227) event (`/events/{year}`).
  Upgrade overview line 290 from "two events".
- `playoff_type` present: 2026 counts 318 type 10, 16 type 11, 7 type 1, 5 custom, 3 type 9,
  2 type 2, 1 type 4, 9 none or 0 (`/events/2026`).
- `first_event_code`: in 2027, equals the event code for every official event except the
  8 Einstein divisions (long names); missing for the 2 preseason events. FIRST pages answer
  200 for 2026 cancmp, archimedes, cmptx, micmp, micmp1, necmp, txcmp2, 2027 cancmp and
  micmp4, 2022 cmptx, 2019 casj, 2015 casj and 2010 ca; team 254 and 6238 for 2026, 254
  for 2019 and 2027.
- Alliances answer `null` before selection (2026isios, during quals), `max-age=61`.
  After the event: `status`, `double_elim_round`, `record` (2026cancmp). Einstein lists a
  fourth member (2026cmptx: 5940, 9470, 3006, 7407).
- Match names on TBA's site: "Playoff Match N" and "Finals N" (2026cancmp, 2026micmp),
  "Finals 1-3" (2026necmp), "Quarters N Match M" (2019casj), "Quarters N" and "Semis N"
  (2015casj), "Semis 1 Match 7" for 2022 Einstein round robin (2022cmptx, type 4).
- Avatars: 40 x 40 base64 in `details.base64Image`; 254's 2026 and 2027 avatars are
  byte-identical; 254 has no avatar in 2017.
- YouTube webcasts: 770 of 772 2026 entries are 11-character video ids, so a dated entry
  names one video. 15 of 16 sampled last-day videos are public by oEmbed. 39 Twitch
  entries in 2026. GameDay `/gameday/{key}` redirects to `/gameday#layout=0&view_0={key}-0`.
- FRC Colors `?all`: as the note states (F14).
- FIRST's California rule: the source PDF exists at the cited address (Rev. Feb 5, 2025),
  county list as quoted. No 2026 or 2027 edition at the same address pattern (404). The
  PDF itself says division counts at the two championships may grow "in the future".
- Not observable now: alliances between selection and the first playoff match. 2026isios
  was in quals at 00:26 PT with selection due within hours. Fetching
  `/event/2026isios/alliances` then would settle overview line 308. Twitch VOD retention
  needs Twitch credentials.

## Per-lens disposition

1. **Identity and entities: finding (F1).** At Einstein and district championship finals,
   an alliance's identity is its division name, not a number. The design invents the
   "A1" to "A8" chip grammar and applies it where it is wrong. The overview has a "New
   entities and identifiers" table. The owner-facing spec has no such section and the
   hand-off should point at the overview's. The other new identifiers (sprite paths,
   `avatars/{year}/{team}.webp`, `district=norcal`) are durable and documented.
2. **Single source of knowledge: findings (F17, and F3 in part).** The playoff naming
   function lives in two languages with no shared vectors. The live-now file "must agree
   with the event page", which the owner choice names as a cost, but with no guard. The
   California county list becomes a code table copied from FIRST's PDF. That is
   acceptable, since it is derived from a cited source, if the source and its date are
   recorded beside it.
3. **State layer and caching: findings (F3, F13).** `checked_at` has no writer on the
   gate's skip path. Browser storage for follows and filters is tolerant of eventual
   consistency (losing it costs a re-follow), but its loss modes are not stated.
   Sprites use content hashes and the manifest. The single icon files' one-week cache
   is a stated trade-off.
4. **Config, secrets and environment: finding (F4).** Item 1 extends reliance on the TBA
   key shipped in the frontend bundle. No new secret is introduced. FRC Colors needs no
   key. FRC Colors data must fail closed (F14).
5. **Layering and placement: findings (F4, F7).** Item 1 places an outside system (TBA) on
   the browser's critical path when the backend already owns that data. The avatar job's
   place (trigger, lock) is unstated. Everything else puts outside calls in the pipeline,
   which is right.
6. **Succession: finding (minor, within F8).** The Twitch icon, `/apikey` and the key code
   are retired explicitly. [DATA-REFRESH.md](../../../rig/DATA-REFRESH.md)'s "no second
   scheduler" statement must change if a daily avatar or colours job is added. It is not
   in the narrative-sweep list. Not checked: whether the browser's per-team TBA media
   calls (`getMediaUrls`) are retired or left beside the new icons.
7. **Vocabulary and naming: finding (F5).** "Being played" (item 9) and "running event"
   (item 4) are defined as one rule but need to differ by season, so give them two names.
   "Alliance number" is used for division alliances (F1). "Score not posted yet" names a
   state the mirror created, not TBA (F11).
8. **Security invariants: minor finding (F14).** FRC Colors strings go into SVG
   attributes; accept only `#rrggbb`. Avatar PNGs from TBA are decoded at build time;
   they are 40 x 40 and at most 33 KB as measured, so a size cap before decoding is
   enough. The spec does not say it is security-neutral; with these two guards it is.
   The embedded TBA key (F4) is an existing exposure that item 1 deepens, and the
   hand-off should name it.
9. **Proportionality: findings (F7, F8).** New moving parts: daily avatar fetch and weekly
   full refetch, daily FRC Colors fetch, live-now file per cycle, `team_records/all`
   recomputation, and the past-season icon backfill. Operator steps: post-deploy and
   past-year reprocesses, hand-written aliases and reading the log for new ones, a
   yearly California rule check, GitHub issues to read, a courtesy note. Only the last
   two, and the live-now cost, are put to the owner. Rejected as not worth building:
   a FIRST link checker (F9), any automated takedown (F12), and a gate-side
   freshness stamp (F3 option b) unless the owner wants it.
