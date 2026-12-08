# Statbotics Chief Delphi threads: bugs, requests, usage

Conventions. Citations are `topic_id#post` with username and the UTC post date (Pacific is 7 to 8 hours earlier; only the timeline in section 5 is converted). "Developer" is Strategos; the repo URLs in the threads are `github.com/avgupta456/statbotics`, and holazola addresses him as "Abhijit" (485043#177), so Strategos = avgupta456 is inferred, not stated. "Official site" is statbotics.io. "Mirror" is chondl's fork (the owner of our fork; his posts are listed as data, not as user demand). Counts are distinct usernames who raised or agreed with the item in the 18 threads. "Stated" means the user said it; "Interpretation" marks my reading.

Truncation: none. All 18 files were read in full (5,815 lines).

## Short answer

Top bugs, ranked by distinct people:
1. Schedule/event sync stalls: new events, schedules, divisions or alliances not appearing for hours or days. About 19 people (2026: 13 in 515311; 2025: 6). Developer fixed individual cases and once a config bug (515311#68); no systemic fix.
2. Slow site, "team not found / event not found", search box eating input or showing the wrong team. About 18 people across 2025 and 2026.
3. API 500s and outages. About 16 people, 2025 and 2026. From June 2026 the official API and site were down for long stretches.
4. Simulation and prediction errors: sorted by team number, wrong tiebreaker, ties counted as upcoming, RP thresholds not updated after rule changes (TU19, DCMP thresholds). About 12 people.
5. Match results pulled before the score breakdown exists, so EPA and rank are wrong for a few minutes (shown as fouls or 0). 8 people; developer acknowledged in 2025 (485043#173) and it recurred in 2026.
6. Event page EPA differs from team page EPA (stale data). 3 people plus chondl's PRs.
7. 2015 season shows only about 83 teams. 5 people, never answered.

Top requests, ranked by distinct people:
1. Offseason events, offseason EPA, hypothetical (user-built) events: about 12 people. Developer first partly added it (June 2025), then planned to remove it (515311#104), then went silent. The mirror does it.
2. API access: auth, keys, server-side filtering, bulk endpoints, breakdowns on the teams endpoint, schema docs. About 10 people.
3. "Load All Teams" / teams page: auto-load, keep region filter, loading indicator. 5 people.
4. Defense metric (EPR/DPR style): 5 people, developer did not respond.
5. Bubble charts: team colors (3 people, developer said yes in 2025, never confirmed shipped) and other axes (2 people).
6. Endgame fuel counted as endgame EPA (3 people, no developer reply).
7. Simulation should use current RP rules (4 people).
8. Missing region filters (Wisconsin, South Carolina, Europe done; SoCal/NorCal not).

Availability: last developer post in these threads is Sat 2026-06-13 16:07 PDT (515311#118). Official site/API broken from mid-June 2026; Vercel production paused by 2026-11-22; chondl wrote on 2026-11-24 that he "reached out to the owner of statbotics a couple of time ... but haven't reached him" (515311#151).

Main users (stated): match prediction and strategy, alliance selection and picklists, event EPA rankings, team EPA history graph, rank simulation near end of quals, API pulls into scouting tools and Google Sheets.

## 1. Bugs and data problems

Developer status key: Fixed = developer said so in thread; Ack = acknowledged, no fix stated; None = no developer reply seen.

| # | Problem | Reporters (count) | Developer | Open at end? |
|---|---|---|---|---|
| 1 | Schedules/events not syncing 2026 | Splash3015 515311#31 (2026-03-13), MARS_James #42 (03-20), jdaming #51 (03-27), osofdez #53, NolanV #54, Banders #56, Wesley #58, HeroBrayden #59, tonnieboy300 #65 (all 04-03), Strawberry #79 and Bochek #80 (04-15, Ontario divisions), ItayKauf #126 and nado #127 (06-28/29, ISDE1/2). 13 | Ack #68 (2026-04-04): "a small misconfiguration where the system was not updating the event status and therefore not fetching match schedules." No reply on Ontario or ISDE | Ontario and ISDE unresolved. Users (s-neff #81) guess a weekly cron job; that is a user guess, not confirmed |
| 2 | Same, 2025 | AmitN 485043#99 (ISR4, 2025-03-11), Naumann #127 (ISR DCMP, 03-25), DrewT #168 (Newton 8 matches behind, 04-17), AaronHuang 496148#1 and overclockedfyre #2 (2025ontor, 03-18), pigrammer #199 (not updating since August 2025; guesses an offseason event that later added teams broke the sync). 6 | Fixed 496148#3 ("Should be working now"); ISR4 traced to async DB change and rolled back 485043#103; none for #127, #168, #199 | #199 and Oct-Nov 2025 silence ended only with an unannounced reset (MARS_James #204, 2026-01-05) |
| 3 | Alliances/elims tab empty until first match | World 515311#24 (MNDU, said fixed), Pickle_Face5 #39 | None for #39 | Open |
| 4 | Match result pulled before breakdown: shown as fouls/0, EPA and rank briefly wrong | Raysine #44 (03-20) and #78 (04-12), alpha_star #38, Isaac-The-Pro #96 (explained by Barnav #99), therekrab #77, FinIce #69/#71, 2025: John_Bottenberg 485043#175, pigrammer #169, GIML #172. 8 | Ack 485043#173 (2025-04-18): "Statbotics sometimes pulls incomplete match results from TBA ... I'll try to fix this for next year!" | Still reported Apr-May 2026; open |
| 5 | Event page EPA stale vs team page | FinIce 515311#69, therekrab #77 (254: 311.5 vs 360.8), John_Bottenberg 485043#175 (50.2 vs 60.2). 3 | None; chondl says his PRs fix "EPA consistency across pages and the API" (#131) | Fixed only in the mirror (per chondl) |
| 6 | Simulation sorts teams by team number (Istanbul) | burmsrock 515311#12, Swerveman #13, chadr03 #14 | Fixed #20 ("not handling the 3rd ranking point correctly") | Fixed |
| 7 | Simulation tiebreaker / ties | LaviRZ 485043#66 (isde2), Anteprefix #75/#78 (coopertition tiebreaker shows 581 locked #1 wrongly) | Fixed #70 (ties counted as Upcoming), #118 (FIRST API coopertition bug worked around) | Fixed |
| 8 | Simulation not updated for new RP rules | LaviRZ 485043#162, NathanNFM 515311#83 (TU19), Nips #91 (champs divisions), MajorTom 518221#1 (DCMP predicts RP with non-DCMP thresholds). 4 | 2025: "No, but I think it should still be reasonably well calibrated" (#163). 2026: none | Open |
| 9 | Replayed match not handled | Banders 515311#72 (PCH DCMP qual 22) | None | Open |
| 10 | Wrong breakdown values | 2025: auto coral double counted, processor algae EPA wrong (DrewT/Asaf/DavidMasin on -1 scores, Martini159 485043#114/#116 L1 coral line) | Fixed #57, #62, #70, #118 | Fixed |
| 11 | Scorer errors in match data (74-point auto, DOOF #106; LaviRZ #136 bumping) | 2 | #139: "I don't think I have the bandwidth to go through all the matches and correct scoring mistakes." Declined | Open by decision |
| 12 | Endgame fuel counted in endgame EPA | Goodapple25 515311#8, alex12391 #11, jtrv #37 (possible double count with teleop; shows `endgamePoints` 72 in `hubScore`). 3 | None. Michael_Kaurich #9 says "working as intended" | Open |
| 13 | "Team not found / event not found", slow, page blank | 2026: BethMo #46 (03-22), MBoehm #92 (04-30), Tyler_S #94, seoj1257 #123 (06-20), mountain2me #155 (search field, 12-03). 2025: Cake #100, alexbailey791 #101, Hanson #102 (site down 03-11), guineawheek #152 ("It always takes 10-30 seconds to load any page"), indefensible #105, Max_Morehead #144, Jwal #149 (10 minute hangs), Banders #150, Eliot #104 | Ack #93 ("I'll spin up some more servers!"); #154 ("Statbotics has gotten a lot slower for sure"); #159/#164 caching to Google Cloud Storage made event, teams and team pages faster in April 2025 | Recurring each comp season; mirror's static-file design addresses it |
| 14 | Search bar: eats input, shows previous team's data, URL not updating on year change | Richard_McCann 485043#90/#91, MearBetal #97, superdude311 #166, grahamsh #167 ("+1, this happens to me all the time"), guineawheek #152, Akash_Rastogi #17 (URL), mountain2me 515311#155. 8 | Fixed #93 for the stale-team case (async DB, later rolled back #103) | Intermittent; chondl's fork has "navbar search no longer drops typed text" (git log c314639 history, not from threads) |
| 15 | Teams page, previous years: "An error has occurred" | Nessie 515311#119, #121 | None | Open (site later down) |
| 16 | "This Week" filter does nothing | wolly_efendi 515311#43 and #66 | None (2025 same filter fixed 485043#70) | Open |
| 17 | 2015 season shows about 83 teams | Benjamin_Bissell 485043#174, Otter502 502070#1, Nick_Coussens 485043#197, MOCTA1189 #198, MARS_James 507555#31 (kingbrandon14 #32 agrees). 5 | None. Ekcrbe 507555#54: 2015 only has finals scores | Open |
| 18 | Stale team names / emoji teams | ConnorLagercrantz 485043#36, Zatack7 #24/#37 (team 4990), AmitN #99 | Fixed #65 (names) | Fixed |
| 19 | SoS "undefined" | ks68 515311#32 (team registered but plays no quals; Anteprefix #33 explains) | None | Cosmetic, open |
| 20 | Overconfident predictions | Goodapple25 515311#73 (1% for 254), IvyWing 485043#206 (100%) | None; Torrance #75 and Zaque 485043#209 ("mostly rounding") explain | Open as a display issue (Interpretation) |
| 21 | EPA spike for best team at first event; high unitless | alexbailey791 515311#15, pigrammer #17 explains | Weekly rescale promised #1, #23 (final after week 1) | By design |

## 2. Feature requests and quality-of-life

| Request | Who (count) | Developer response |
|---|---|---|
| Offseason events (TBA-listed) | Banders 485043#160, ItayKauf #176, holazola #177, jckwik #179/#181, slothh 515311#110 ("nothing that has SOS, EPA, predictions, etc all in one convenient place"), sgeckler #114, Banders 522599#25, MonsTR440 #152, Isaac-The-Pro 522599#33. 9 | 2025-06-22 #187: "There is now support for offseason events that don't have B teams." 2026-05-04 plan #104: "Remove offseason events. They add a lot of edge cases." No later reply. Mirror supports them (515311#144, #151, #154) |
| EPA that updates in offseason, per event | ItayKauf 485043#189/#191, s3529 #192, JamesO1086 515311#101, Banders 522599#25, Isaac-The-Pro (show both). 5 | Declined #190/#194: "I am not optimizing for offseason predictive power." Mirror does separate per-event offseason EPA (515311#141, #144) |
| Hypothetical (user-built) events | Parin-4237 485043#20, danielbatmanj #123, holazola #177 ("over 700 hits in a single CD thread"), jckwik #181, sgeckler 515311#114. 5 | Promised #3, then #187 "I did not have time to implement hypothetical events ... probably not anytime soon." Not done |
| API auth / keys | Dev proposed #104; boomhaeur 515311#106, MBoehm #107, bdaroz 485043#40, Julian_C 515311#120, bigbossg13 #115 (wants a key; thought auth existed), ChipmunkP 504802#4 | Planned; #116 "There's currently no authentication"; #118 accidentally committed a block, removed. Never announced |
| Faster CSV updates, server-side field filtering, all-team EPA in one call | pigrammer 515311#108, Skyehawk 485043#29, Tony131 515311#45 (EPA breakdowns back on `teams/`), Rush_A #30 | None |
| Strength of schedule in API | brennan-macaig 485043#6 | Declined #35 (needs simulation, compute-heavy) |
| Field dictionary for `team_event` response | CoachPrash 485043#98, Korngut 482653#1 | None (paulonis answered Korngut) |
| Python client | Skyehawk #4, jtrv #10, Stroopy #23, Mateo #9 | Fixed in a day (#25), later "Delete the Python API" planned (515311#104) |
| Team colors on bubble charts (frc-colors) | Hyperspace1710 485043#19/#72, pevvvvvvvvv #121, DOOF #122 (agrees). 3 | #73 "I'll add them back in the next week or two." No confirmation; asked again 03-25 |
| Bubble chart axes (teleop+endgame; auto vs teleop+endgame) | ThatChair 515311#48, goatoush #98. 2 | None |
| Endgame = tower only | Goodapple25, alex12391 (515311#8, #11). 2 | None |
| Load All Teams: auto-load on sort, keep region filter, spinner | Garrison 485043#109, Max_Morehead #144, Jwal #149, indefensible #105. 4 | #103 introduced it for performance; no later change |
| Defense metric (expected points removed) | dev (user) 485043#151, TheComputer314 #153, Practicality 517970#6/#8, Zook #9, Andrew123ast #10. 5 | None |
| Simulation to use new RP rules | See bug 8. 4 | None in 2026 |
| Rank column in tables; alliance number in elim tab | dan 515311#90, 485043#64 (one person) | None |
| Week number in "Next Event"; competing tab per week | wolly_efendi 515311#43, FrcProgrammer 485043#79 | None |
| Link to a specific team-year | waxton 485043#205 | None |
| More regions: Wisconsin, South Carolina, Europe, SoCal/NorCal | GregBilletdeaux 515311#3, dcnemesis 485043#69, alicen #11, LachlanN 515311#41 | First three done within a day (#4, 485043#70); SoCal/NorCal none |
| Match videos linked as on TBA | DrewT 485043#76 | None |
| Rebalance projected EPA of unplayed teams from teams already played | DOOF 485043#61/#63, MOCTA1189 #74 | Partly #62 (set from week-1 score distribution) |
| Remove one event from a team's EPA | Parin-4237 #113 | Answered by user Zaque #115 (recency weighting) |
| Calibration view (predicted vs actual win %) | 6834CADguy 515311#76 | None |
| Biggest YoY swing, average EPA per season graph | MBoehm 515311#47, jgwentworth96 507555#23 | Community answers only (pigrammer #49) |
| Israeli teams initial EPA | AmitN 515311#82 | Done in 3 days #86 (zero mean reversion, ISR practice event used), "80% of matches" accuracy claim |
| Inactive teams searchable | Nick_Coussens 485043#197 | None |
| Human players credited in auto EPA | JerJerBinks 515311#26 | Explained by user MARS_James #28 |
| Single-match leaderboard for offseason | MonsTR440 515311#152 | Done in mirror #154 |

## 3. What people use Statbotics for (stated)

- Match strategy and alliance selection: HeroBrayden 515311#61 "Match strategy and alliance selection"; 5454 pulling EPA for predictions (514974#5); swara (#8), skipinator (#2). Counter-view: crh_redbird1 #60/#64 bans the drive team from looking at win percentages; says it is only useful "to know who is best to play defense on."
- Alliance picklists and scouting supplement: 516721 (mray190 #11, DOOF #7, Chris_J #12, GKrotkov #8), 514974. Critics: John_Bottenberg 516721#5 "garbage metrics" at week 1, SpencerS #1.
- Rank simulation near the end of quals: Anteprefix 485043#78 "it can matter for strategy on the last few matches"; teaa.queenn 499100#1 (90,000 sims per division); chadr03 515311#14.
- Team page history and summary tab: 507555 (about 80 posts); Osby #8, jgwentworth96 #23 "I never knew this page existed", zachmck16 #37.
- Teams/bubble charts, district and country filters: BethMo 515311#40, LachlanN #41, alicen 485043#11.
- Breakdown by period and game element: ThatOneShoelace 515311#34, Martini159 485043#114.
- Preseason projections (yellow teams): FrcProgrammer 485043#15, Joseph1825 #31.
- Strength of schedule: ks68 515311#32, brennan-macaig 485043#6.
- Matches leaderboard and comparisons: MonsTR440 515311#152.
- Offseason events: see section 2.
- Third-party tools built on the API: Maneuver (ShinyShips 515311#2), PitRadar (boomhaeur #106), Arcbotics TBA extension (512666), MCP server (515565), Apex (522599, own EPA), Fantasy First picklists (bigbossg13 515311#115), Google Sheets (482653), pRidge uses EPA as prior (519531).
- Statbotics predicted 80% of 2026 matches (Strategos 515311#86). Interpretation: the headline figure users rely on is win probability and EPA ranking.

## 4. Confusions a label, tooltip or explainer would fix

- Unitless vs normalized vs "2026 EPA": waxton 515311#109, lmcginnisno1 485043#81, Joseph1825 485043#31/#33 (1580 unitless became 54.3). pigrammer answered with the blog post.
- Yellow projected EPA before play: "I pulled some numbers out of thin air" (Strategos 485043#35). Users don't know it is a rescaling (FrcProgrammer #15, max_c #22).
- Why teams that have each played one match have different auto/teleop values: alicen 485043#86 (answer: seeded from prior years, TNorris #87).
- Event page "rank" is RP rank, not EPA rank: FinIce 515311#69, MARS_James #70.
- Tower breakdown numbers look "way too low": ThatOneShoelace #34, JerJerBinks #35: share per alliance member.
- Win probability: HeroBrayden #25 (formula), wolly_efendi 485043#30/#49, Goodapple25 515311#73, IvyWing 485043#206; wrong explanation by DomEd38 #207 corrected by Zaque #209 ("rounding").
- Dots next to match predictions mean ranking points: LTCjRet 485043#156.
- EPA falls after a win/overperformance: Isaac-The-Pro 515311#96 (actually the transient bug), DOOF 485043#126, kingbrandon14 507555#43 (elim scores capped, EPAs dropped), zachmck16 #37.
- "Normalized EPA 1500 = average" and not comparable across years as raw: Torrance 507555#13, Ekcrbe #24.
- Load All Teams: JoeLemonade 485043#132, MOCTA1189 #110 (top 100 only), scimn27/leo-les joking #134/#135.
- What is shown on a TBA-extension ranking (season vs event EPA): Stephen_Scott 512666#6.
- Offseason EPA does not change: JamesO1086 515311#101, ItayKauf 485043#189.
- OPR/EPA do not measure "points scored by this robot": veg 516721#36; EPA ignores defense: Practicality 517970#6.
- Discoverability: summary tab (507555), district view hidden in Teams bubble chart dropdown (BethMo 515311#40).
- Match page 1-0 null matches: rjbell4 485043#108 (placeholder opponent teams; no EPA effect, #112).

## 5. Availability timeline (Pacific dates; UTC post time in brackets)

- Mon 2025-02-03 19:25 PST (2025-02-04 03:25 UTC), 485043#3: "I unfortunately had to make some breaking changes to the API. The v2/ endpoints are deleted ... the v1 website is deleted." Korngut's Google Sheets feed broke the same day (482653#8, 404 "Not Found"). Python API fixed Wed 02-05 (#25).
- Sat 2025-02-22/Sun 02-23: one app made about 15 requests per second to `2024inbbb`; developer split website and API instances (485043#38), blocked the IP (#43, Sun 02-23 08:26 PST).
- Tue 2025-03-11: site down for several people (#100-#102). Thu 03-13 (UTC): async DB queries rolled back; teams page loads 100 teams (#103).
- Tue 2025-03-25: API 500s (#120, #128, #129), "Service should be restored now" (#131, 15:35 PDT).
- Fri 2025-04-04: "As usage has picked up over the years, Statbotics has gotten a lot slower for sure" (#154). Sun 04-13: pages now served from Google Cloud Storage JSON files (#164). WCP sponsorship (#161).
- Sun 2025-06-22: offseason events without B teams added (#187).
- Mon 2025-07-28 and Wed 07-30: 2025 data endpoints return 500 (armando_mm09 485043#196; nado, wjojarth 504802#1, #3). No developer reply.
- Fri 2025-09-05: "Ever since the beginning of August, Statbotics hasn't been updating" (pigrammer #199). Oct-Dec: users ask when 2026 will start (#200, #201, #202). Mon 2026-01-05: reset and events appear with no announcement (#204).
- Sun 2026-03-01 16:27 PST (03-02 00:27 UTC), 515311#1: developer says he is "busier with personal commitments and won't push out major changes during the season."
- Fri 2026-04-03 to Sat 04-04: sync outage, 13 reports; fix at Fri 04-03 23:24 PDT (#68): "I was away from my computer all day."
- Thu 2026-04-30: "team not found" again; "I'll spin up some more servers!" (#92, #93). Fri 05-01: 500 on `team_events?type=champs_div` (pigrammer #95) and 500 for GKrotkov (519531#24); pRidge posted CSVs instead.
- Mon 2026-05-04 05:31 PDT, 515311#104: offseason plan: remove offseason events, delete Python API, delete TeamMatch, extract an EPA library, "Add authentication to the API".
- Fri 2026-06-12 19:02 PDT, #116: "the website was broken today while I updated the database and server." Sat 06-13 16:07 PDT (#118): "Sorry I was testing and accidentally committed it." Last developer post in these threads.
- 2026-06-15 to 06-21: Teams page errors (Nessie #119), "team not found" (seoj1257 #123), API 500s (Steve_Stumps #124), "I think there is a backend transition to API keys" (Skyehawk #125), 504802#5 Steve_Stumps: no keys used. Tue 06-30: "Is the API still not working/in the process of moving to API keys?" (7250Nathan #129).
- Thu 2026-07-09: "the website is still completely down" (lasersushi #130; GitHub issues 414 and later 418 cited in 523282#2).
- Fri 2026-07-10 18:35 PDT (07-11 UTC): chondl posts the mirror (#131). Tue 07-28: "The Statbotics API has been down for a while" (paulonis 504802#9). Mon 08-10: API 500s (523282#1), mirror and Railway deployment listed as alternatives (#7, DavidMasin). Mon 08-17: "Currently Statbotics API is down" (512666#10); Electro: "didn't statbotics stop getting updated at all?" (#12).
- Sat 2026-09-05: "Statbotics.io appears to be working again!" (Squirre1Master #142). Thu 09-10: "broken again" (seoj1257 #143).
- Sat 2026-11-21: ThraceAerospace hopes to "switch back to the official statbotics API for the 2027 season"; chondl: "I'll definitely keep it up if the official site doesn't come back" (#146, #147). Sat 11-21 (UTC 11-22): "Statbotics' Vercel production is paused and the site is no longer deploying" (nocontextdoruk #149; CodaCM #150 "Im getting that too").
- Tue 2026-11-24: chondl: "I've reached out to the owner of statbotics a couple of time to offer to help ... but haven't reached him" (#151).

## 6. API users

What they rely on (stated):
- REST `v3/team_year/<team>/<year>` for EPA breakdown and record (paulonis 485043#88), `team_event(s)`, `match`, `event`, `team_events?type=champs_div&year=2026` (pigrammer 515311#95). Fields `epa_win_prob`, `epa_winner`, `red_epa_sum`, `blue_epa_sum` for Google Sheets (paulonis 482653#2).
- Python client `statbotics==3.0.0`; defense analysis (Stroopy 485043#23); jtrv "probably one of the larger users" (#10).
- Whole-season bulk pulls (pigrammer 515311#108) and local caches (GKrotkov 519531#5).

What broke them:
- v2 deletion and v3 rearrangement (Feb 2025: Mateo 485043#9, Korngut 482653#8, BASE #128 "Invalid query").
- Misconfigured clients and 15 requests per second (485043#38).
- 500 errors: 2025-03-25, July 2025, 2026-05-01, from 2026-06-20 on.
- Schema drift: `epa.total_points.mean` became `epa.total_points` after upstream PR 412 (paulonis 504802#11, #12).
- Docs page "try it" still points to api.statbotics.io (paulonis 515311#138).
- Python API deletion planned (515311#104).

What they ask for: keys and stable rate limits, field filtering, bulk endpoints, SoS, breakdown on the `teams/` endpoint, field dictionary, faster CSVs (section 2). Alternatives named: the mirror's API, DavidMasin's Railway deployment, Peekorobo (rhettadam 523282#8, 512666#13). paulonis warns Peekorobo overpredicts for weaker teams (522599#28).

## 7. Thin or one-off (cheap and sensible)

- Show the event week number in the "Next Event" tab (wolly_efendi 515311#43).
- Link to a specific team-year page (waxton 485043#205).
- Alliance number in the elim matches tab (dan 485043#64). Number column in tables (dan 515311#90).
- Alliances and elims tab populated after alliance selection (Pickle_Face5 515311#39).
- Tooltip for dots as RP markers (LTCjRet 485043#156) and for unitless/normalized/yellow projection (section 4).
- Show Auto vs Teleop+Endgame on bubble charts (goatoush 515311#98, ThatChair #48).
- Loading spinner (indefensible 485043#105).
- Search deceptively failing: "Load All Teams" on first sort click (Garrison 485043#109).
- Search for inactive teams (Nick_Coussens 485043#197).
- Link match videos listed on TBA (DrewT 485043#76).
- Average EPA per season line on history graph (jgwentworth96 507555#23).
- Ratings of calibration (win % vs actual) (6834CADguy 515311#76).
- Replay handling (Banders 515311#72).
- Per-event EPA display next to season EPA on team and event tables (Stephen_Scott 512666#6, mirror already did for offseason).

## Not read

Eight other files in the directory, not in the assigned list and not opened: 498117, 509593, 514459, 521489, 524226, 524505, 525300, 525401 (about 5,300 lines). Thread 507555 is mostly users posting their own team graphs; I read it in full but only a few posts bear on bugs.

## Conflicts and open questions

- Developer first said offseason support was added (485043#187), then listed "Remove offseason events" (515311#104) while users (slothh #110, sgeckler #114) asked to keep it; no resolution before he went silent.
- Whether the "weekly cron" explanation (s-neff 515311#81) is true is unverified; the developer's own cause was a status-update misconfiguration (#68).
- Whether colored dots (2025) shipped is unknown from these threads.
- Strategos = avgupta456 is an inference from repo URLs.
