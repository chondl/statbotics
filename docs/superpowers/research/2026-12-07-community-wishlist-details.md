# Details: evidence behind the community wishlist

Evidence for [the community wishlist](2026-12-07-community-wishlist.md), sectioned the same
way. A citation `515311#68` means post 68 of Chief Delphi thread 515311, at
`https://www.chiefdelphi.com/t/515311/68`. Citations are posts, and one person may have
several. Where the main document's count says "about", the posts here are the main ones
and the full tally with usernames, dates and quotes is in the two reading briefs:
[Statbotics threads brief](2026-12-07-statbotics-threads-brief.md) and
[Match 13 threads brief](2026-12-07-match13-threads-brief.md). Neither brief describes the
mirror; every statement about the mirror comes from the "Mirror check" notes
here.

## What was read

Statbotics threads: 515311 (2026 Season), 485043 (2025 Season), 523282, 504802, 482653
(API help), 519349, 522599, 512666, 517970, 516721, 507555, 496148, 502070, 499100, 518221,
515565, 519531, 514974.

Match 13 and six other sites: 524226 (Match 13), 525300 (Brennanbibic), 525401 (RFORCE),
521489 (agameserver), 514459 and 498117 (Peekorobo), 524505 (FIRSTpick), 509593 (SPLAT).

Match 13 pages browsed: home, teams, events, stats, districts, showdown, hypothetical,
blog, API documentation, team 254, event 2026cascmp.

## The state of the original site

- Checks run Mon 2026-12-07 about 15:36 PT: `www.statbotics.io` gave HTTP 402 with the
  header `x-vercel-error: DEPLOYMENT_DISABLED`; `statbotics.com` did not resolve;
  `api.statbotics.io/v3/team_year/254/2026` returned data.
- Developer's last post: 515311#118, Sat 2026-06-13 16:07 PT.
- The week after: teams page errors 515311#119, "team not found" #123, API errors #124
  (Mon 2026-06-15 to Sun 2026-06-21).
- "Completely down": 515311#130 (Thu 2026-07-09). API down: 504802#9 (Tue 2026-07-28),
  523282#1 (Mon 2026-08-10). Working again 515311#142 (Sat 2026-09-05), broken again #143
  (Thu 2026-09-10). Hosting paused: 515311#149 and #150 (Sat 2026-11-21).
- "Will not be coming back": 514459#24, rhettadam, the Peekorobo developer,
  Sat 2026-08-15 17:31 PT.
- Posts naming the mirror's API: 515311#146, 523282#7.

## Bugs users reported

| Bug | Citations and mirror check |
|---|---|
| Events and schedules not appearing | 2026: 515311#31, #42, #51, #53, #54, #56, #58, #59, #65, #79, #80, #126, #127. 2025: 485043#99, #127, #168, #199; 496148#1, #2. Developer's cause for the Fri 2026-04-03 case: 515311#68. Mirror's refresh is described in `docs/superpowers/rig/DATA-REFRESH.md` |
| API errors | 485043#120, #128, #129, #196; 504802#1, #3; 515311#95, #124; 519531#24; 523282#1, and others in the Statbotics threads brief, sections 1 and 5. Mirror check: four requests to the mirror's API on Mon 2026-12-07 all returned data |
| Slow, blank, "team not found" | 515311#46, #92, #94, #123; 485043#100, #101, #102, #104, #105, #144, #149, #150, #152. Developer: 485043#154, #164. Mirror check: pull requests 33 to 38 and the commits of Thu 2026-07-09 ("Serve team and event pages bucket-first") |
| Result read before score detail | 515311#38, #44, #69, #77, #78, #96; 485043#169, #172, #175 (8 usernames). Developer: 485043#173. Mirror check: `defer_missing_breakdown` in `backend/src/tba/read_tba.py`, merged Fri 2026-07-10 (commit 5c40b11) |
| Search box | 485043#17, #90, #91, #97, #152, #166, #167; 515311#155. Mirror check: pull request 78 |
| 2015 teams | 485043#174, #197, #198; 502070#1; 507555#31. Mirror check: `/v3/team_years?year=2015` returns full pages of 1,000 at offsets 0 and 1000 |
| Simulation and rule changes | 485043#162; 515311#83, #91; 518221#1 |
| Event page EPA differs from team page | 515311#69, #77; 485043#175. Mirror check: commit 5c40b11 ("Merge epa-consistency"), and the specification `docs/superpowers/specs/2026-07-09-epa-consistency-and-bucket-first-serving-spec.md` |
| Alliances tab empty | 515311#24, #39 |
| "This Week" filter | 515311#43, #66. Related mirror change: pull request 77, which honours `?week=` in page addresses |
| Replayed match | 515311#72 |
| Past-year teams page error | 515311#119, #121. Mirror check: `/teams?year=2015` loaded in a browser |
| Strength of schedule "undefined" | 515311#32 |
| Documentation "try it" | 515311#138. Mirror check: `/docs/rest` embeds `api-statbotics.popcornpenguins.com/docs` |

The `/apikey` page: `frontend/src/pages/apikey.tsx` line 5 sets the API address to
`https://api.statbotics.io`. Seen stuck on "Loading..." in a browser on Mon 2026-12-07. The
cause is read from the code, not confirmed by a network trace.

## Small features and conveniences users asked for

| Request | Citations and mirror check |
|---|---|
| Explain what is on the page | Statbotics: 515311#109, #69, #34, #73, #96; 485043#81, #31, #15, #86, #156, #206, #126. Match 13: 524226#55, #56, #110, #124, #128, #130, #147, #219 |
| API conveniences | 515311#108, #45, #30; 485043#29, #98; 482653#1; 504802#11; 524226#24, #267 |
| Jump to the live event | 524226#136, #138, #146, #233 |
| Events by strength | 524226#240, #243, #244, #192. Mirror check: "Max EPA" and "Top 8 EPA" columns in `frontend/src/pagesContent/events/insightsTable.tsx` |
| Team colors on bubble charts | 485043#19, #72, #121, #122. Developer agreed: 485043#73. Mirror check: no match for "frc-colors", "teamColor" or "team_color" in `frontend/src` or `backend/src` |
| Rank column following the sort | 515311#90; 524226#48, #300 |
| Clickable chart points | 524226#16, #92, #94 |
| Bubble chart view | 515311#48, #98. Mirror check: `frontend/src/components/Figures/Bubble.tsx` takes its x, y and size axes from the column options |
| Week number with next event | 515311#43 |
| Alliance number on playoff matches | 485043#64 |
| California region filters | 515311#41. Mirror check: no match for "NorCal" or "SoCal" in `frontend/src` or `backend/src` |
| Inactive teams in search | 485043#197 |
| Calibration page | 515311#76. Mirror check: no such page among `frontend/src/pages` |
| Offseason events | 485043#160, #176, #177, #179; 515311#110, #114, #152; 522599#25, #33. Developer's plan to remove: 515311#104. Mirror check: pull requests 13, 40 and 47 |
| EPA responding to offseason play | 485043#189, #192; 515311#101; 522599#25, #33. Developer declined: 485043#190, #194. Mirror check: pull requests 60 and 61, and `docs/superpowers/specs/2026-07-30-per-event-offseason-epa-design.md` |

## What Match 13 shows about taste

- Speed praised: 524226#3, #6, #8, #18, #25, #29, #35, #70, #88, #147, #197, #304.
  Disputed: #32, #33. "The bar is set very low": #46.
- One place for everything: 524226#10, #147.
- Rating change after each match: 524226#67.
- Leaderboards: 524226#27, #28, #246, #282, #289; 525300#9, #12, #19, #22, #25.
- Unexplained symbols: the Match 13 citations of "Explain what is on the page" above.
- Unexplained method: 524226#2, #4, #67, #76, #150, #157, #227.
- Colors: 524226#109, #114, #131.
- Accuracy claim doubted: 524226#20, #33, #15. "A truly beautiful model": #59.

## Left out on purpose

| Idea | Citations |
|---|---|
| API keys | 515311#106, #107, #115, #120; 485043#40; 504802#4 |
| Hypothetical events | 485043#20, #123, #177, #181; 515311#114. Promised: 485043#3. Dropped: 485043#187 |
| Defense rating | 485043#151, #153; 517970#6, #9, #10. "Quite poor": 514459#32 |
| Endgame fuel | 515311#8, #11, #37; "working as intended" #9 |
| Scoring mistakes | 485043#106, #136; declined #139 |
| "Keep things very minimal" | 524505#20 |
