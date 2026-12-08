# Details: evidence for Match 13 ideas, leaderboards, scouting, phones, Blue Alliance data and faster scores

Evidence for
[the second research document](2026-12-07-match13-scouting-phone-scores.md), sectioned
the same way. A citation `524226#67` means post 67 of Chief Delphi thread 524226, at
`https://www.chiefdelphi.com/t/524226/67`. Usernames, dates and quotes are in the reading
briefs: [Match 13 threads brief](2026-12-07-match13-threads-brief.md),
[scouting apps brief](2026-12-07-scouting-apps-brief.md) and
[scouting needs brief](2026-12-07-scouting-needs-brief.md). No brief describes the
mirror; statements about the mirror come from the "Mirror check" notes here. All checks
were run Mon 2026-12-07.

## 1. The best ideas in Match 13

Pages browsed as a visitor: home, teams, events, stats (both tabs), districts, showdown,
hypothetical, blog, API documentation, team 254 for 2026, event 2026cascmp.

| Idea | Evidence |
|---|---|
| Rating change per match | Praised 524226#67. Mirror check: `/v3/matches?event=2026cascmp` returns `pre_epas` and `epas` for every match |
| Luck table | Match 13 Stats page, "Winrate most above xP expectation" and "most below" (top 25% by xP, 12 or more matches). Mirror check: no such board in `frontend/src/pagesContent/matches/noteworthy.tsx` |
| Event quick links | Praised 524226#10. Mirror check: one icon under the event title at `/event/2026cascmp` |
| Offseason switch | Requests that it apply everywhere: 524226#201, #80, #173. Mirror check: pull request 76 puts offseason boards under the Offseason week |
| Fetch on hover | Explained 524226#34; speed praised by 12 (see the community wishlist details). Mirror check: no match for "prefetch" in `frontend/src`; the framework's own link behaviour was not examined |
| Rank within district | Match 13 team page shows World, USA, California, NorCal. Mirror check: `/team/254/2026` shows Worldwide, USA, California |
| Award banners, district standings | Match 13 team page and `/districts`. Mirror check: no match for "award" or for district points in `frontend/src` or `backend/src` |
| Symbols questioned | 524226#55, #56, #110, #124, #128, #130, #147, #219 |
| xP fast and slow | Described 524226#126, #166; one user liked comparing them, #132 |

## 2. Record leaderboards in detail

- Match 13 Stats page sections: Phase leaders (auto, teleop, endgame), Best records (12 or more matches),
  Winrate most above and most below xP expectation, Bonus RPs, Districts vs Regionals,
  Best team of each region, Strongest countries, Biggest upsets, Highest-scoring
  alliances, Highest combined scores, Highest losing scores, Most endgame points, Most
  fuel in a period, Biggest blowouts, Closest playoff finishes, Most unpredictable events,
  Most Blue Banners Earned. Its Charts tab adds distributions of xP, matches played and
  win rate.
- Match 13 has no declines board; declines appear on its event alliances tab (524226#90).
- Brennanbibic.com leaderboards: Lifetime Points, Win Rates, Most Matches, Streaks,
  Awards, Declines, Rookie Classes. Other pages: Playoff Alliances, Cycle Times, Team
  Registration, Event History.
- Mirror check: `frontend/src/pagesContent/matches/noteworthy.tsx` has Highest (Clean)
  Scores, Highest Combined (Clean) Scores, Highest Losing Scores, Highest Auto, Teleop
  and Endgame Scores.
- The Brennanbibic author added win-rate boards within two days of a request
  (525300#9, #15).
- Requests and praise: 524226#27, #28, #246, #282, #289; 525300#9, #12, #19, #22, #23,
  #25, #31, #32. Upsets asked: 524226#27, #28. Win rate asked: 525300#9, offseason
  version #23. Awards boards asked: 525300#19, #25. "Dropdown to select event type":
  525300#12.

## 3. What people want for scouting

Threads read (32): Lovat 514682, 511796, 492533, 455430, 499233; apps 509352, 510518,
510619, 515574, 514644, 449456, 479539, 517475, 492345, 515106, 519278; needs 510647,
522761, 511961, 511161, 477091, 477701, 524944, 494454, 495947, 491806, 518630, 526173,
526041, 518944, 494190, 515915.

| Item | Citations |
|---|---|
| No universal scouting app | 522761#2, #4, #5, #8, #14, #15 |
| "Just use statbotics and have someone watch" | 494454#18 |
| "Fine at roughly sorting teams", weak on roles | 510647#18 |
| "Very helpful when trying to make a picklist"; the misleading sub-component | 494190#13 |
| Unreliable for mid-ranked teams | 515915#22; 510647#79; 524944#8 |
| Check scouts against official scores | 524944#2, #3, #4, #5, #8, #9, #10; 491806#10, #20, #26, #49, #52. Mirror check: `/v3/matches?event=2026cascmp` returned 135 matches with the score breakdown of each alliance in one request |
| Picklist | 477701#8; 477091#36, #39; 526041#2, #4, #9, #17; 494454#39. Tools on Statbotics data: 517475, 492345, 515106 |
| Poor venue internet | 477091#18, #36; 491806#4; 522761#6, #12; 449456#16, #17; 479539#55; 514644#3. Mirror check: no match for "serviceWorker", "next-pwa" or "workbox" in `frontend/src`, `frontend/next.config.js` or `frontend/package.json` |
| Recent form | 526041#19; 491806#29; 494454#39; 477091#39 |
| Reliability and climbing for a third pick | 526041#2, #3, #9, #10, #11, #12, #15, #17 |
| Predicted rankings | 477701#9; 526173#1, #5 |
| Endgame EPA as climbing only | 515915#13, #14; and 515311#8, #11, #37 from the community wishlist |
| Component OPR beside EPA | 492345#2, #19; 517475#2. Mirror check: "OPR" appears only in the blog pages of `frontend/src` |
| "Stop scouting data the API provides you" | 491806#1; climbs miscounted about 20%: #20; a week 0 comparison giving a climb error of 3.1%: #22; wrong robot credited: #6, #9, #42; "tried and failed" not recorded: #18, #29 |

Mirror check for per-robot data: TBA's record of match `2026cascmp_qm10` has, per
alliance, `autoTowerRobot1` to `3` and `endGameTowerRobot1` to `3`.
`backend/src/tba/breakdown.py` contains no field name with "Robot" in it.

## 4. Lovat and the other scouting apps

- Lovat's site (lovat.app, home page): two apps, team lookup, match prediction,
  picklists, offline transfer by QR code, "230,000+ scout reports", "850+ registered
  teams".
- Lovat's data model and pooling: 511796#3, #9; 455430#113; 492533#1. No custom fields:
  511796#9. Schedule complaints: 514682#16, #63, #80, #89; 455430#14, #67, #121. Web
  version and export asked: 455430#32, #46, #74, #79; 511796#5. Open interface asked:
  492533#3, #8.
- No mention of Statbotics, EPA or OPR in threads 514682, 511796, 492533, 455430,
  499233 (searched by the reader).
- Viper: 509352#57. Scoutradioz: 514644#1. ObsidianScout: 510518#16, #17. Orpheus:
  515574#1, #5. Pairwise: 479539#41, #61. Pick List Maker: 517475#1, #2, #18. Quick Pick:
  492345#1, #2, #7, #8, #9. AllianceOps: 515106#1. Pre-scouting sheet: 519278#1.
- One request per team believed necessary, "30+ seconds": 492345#7, #8. Mirror check:
  `/v3/team_events?event=2026cascmp` returned all 60 teams with the full EPA breakdown in
  one request.

## 5. Statbotics on a phone

Method: Chromium driven by `playwright-cli`, window 390 by 844, pages of
statbotics.popcornpenguins.com: `/`, `/teams`, `/events`, `/event/2026cascmp`,
`/team/254`, `/team/254/2026`, `/match/2026cascmp_qm10`, `/matches`, `/compare`.

- Page wider than the window: `/teams` and `/event/2026cascmp` have a document width of
  397 against 390.
- Event tabs: labels at horizontal positions 0, 128, 256, 384, 512, 640, 768, 896, 1024,
  in the order Insights, Breakdown, Bubble Chart, Qual Matches, Alliances, Elim Matches,
  Figures, Simulation, SOS.
- Event table: 1,004 wide inside a 358-wide scrolling box; the first header and cells
  have `position: static`.
- Team season page: 7,591 tall; 821 links or buttons shorter than 28 pixels, which are
  the team numbers in the match tables.
- Screenshots were read for the team season, event and match pages: they show the header
  with a "..." icon and a menu icon and no search box, and the event title ending in
  "...". Whether the tab row can be swiped was not tested.

## 6. Why people go to The Blue Alliance

| Reason | Citations and mirror check |
|---|---|
| Official scores | 524944#2 and the other "check scouts" citations in section 3 |
| Match video | 491806#54; 479539#77; and 485043#76 from the community wishlist's threads. Mirror check: `frontend/src/pagesContent/match/[match_id]/video.tsx` and the play icon in match tables |
| Schedule | 455430#90; 449456#132; 510619#1. Mirror check: "next match" appears in `frontend/src` only as the next-match arrow of the match page |
| Component OPR | 515915#4, #7, #26, #34; 495947#10; 491806#30 |
| Awards | 524226#147; 525300#19, #25. Mirror check: no match for "award" in `frontend/src` or `backend/src` |
| District points | 525300#14 |
| Robot photos | Mirror check: a photo is shown at `/team/254/2026` |
| Live webcast | No citation. From the author's knowledge of TBA. Mirror check: `backend/src/tba/read_tba.py` reads the first webcast of each event; `frontend/src/pagesContent/events/insightsTable.tsx` has a Video column linking to TBA's live page |

## 7. Getting scores faster

- Only source: `backend/src/tba/main.py` sets the address prefix to
  `https://www.thebluealliance.com/api/v3/`. No match for "frc-api", "firstinspires",
  "webhook" or "nexus" in `backend/src`.
- Schedule of checks: `docs/superpowers/rig/DATA-REFRESH.md`, section 3: hourly scheduler
  job, and a ping from the event page limited to one check per 300 seconds; a change
  starts a full-season replay.
- TBA's timing: for the 135 matches of `2026cascmp` (2026 FIRST California Southern State
  Championship), `post_result_time` minus
  `actual_time` had minimum 177, median 204, 90th percentile 333 and maximum 592 seconds.
- TBA polling "every minute or two":
  `https://blog.thebluealliance.com/2017/06/13/tech-talk-how-the-blue-alliance-gets-data/`.
- TBA webhooks, the `match_score` notification: `https://thebluealliance.com/apidocs/webhooks`.
- FIRST API registration and terms: `https://frc-events.firstinspires.org/services/API`
  and `https://frc-events.firstinspires.org/services/api/terms`.
- That the FIRST API carries no offseason events is from the author's knowledge and from
  Lovat staff adding schedules by hand for events on neither service (514682#30). It was
  not checked against the FIRST API.
