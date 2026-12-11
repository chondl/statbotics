# Match13 and other FRC stats-site threads: what mainstream users value, and what they miss from Statbotics

Conventions. Citations are `topic_id#post` (user, date). Dates are the UTC dates printed in the files; a post made before about 07:00 UTC falls on the previous day in Pacific. Where the day matters (Q4) I give Pacific. "Said" means a user wrote it; "My reading" marks my interpretation. Size tags (small / medium / large) are my estimate for an existing stats site. All 8 files were read in full; none truncated. Some post numbers are absent from the files (524226 lacks #22, #23, #31, #36, #39, #42, #45, #50, #99, #141, #189, #224, #285; the rhettadam #31 post survives only as a quote in 524226#35 and 524226#46). Distinct-people counts therefore may be slightly low.

## Short answer
Ranked by number of separate people who raised it (praise counts as a vote). Counts are in the sections below.
1. Fast, instant-feeling navigation and a polished, responsive UI: about 13 people praised it, 4 disputed Match13's speed claim (524226). Medium: preload on hover, thin client, cached data.
2. Explain every symbol, column and metric (tooltips, legend, glossary page, how the number is computed): about 8 asked what a symbol or column meant, and 7 more asked how xP is computed (524226). Small.
3. Leaderboards and record tables of fun facts (win rate, offseason win rate, most matches, most awards, upsets, award leaderboards): about 10 people across 524226 and 525300, and the Brennanbibic developer added several within days. Small each.
4. Fresh data and prompt offseason coverage; automate updates: 9 people asked the SPLAT developer to run their district (509593); 5 people raised offseason events or bracket quirks on Match13 (524226). Medium (pipeline, not UI).
5. Jump straight to the live or current event, and scroll to the relevant section on arrival: 4 people (524226). Small.
6. Mobile app, offline use, always-open phone page: 3 people asked for an app (524226); agameserver already ships "save event offline" as a PWA (521489#5). PWA offline: medium. Native app: large.
7. API that is easy to use and cheap to call in bulk (one call for all teams at an event, alliance and station on matches, working docs page): 5 people (524226). Small to medium.
8. Sort and filter by a column, with rank that follows the sort and event strength sorting: 5 people (524226#48, #148, #240, #243, #300). Small.
9. Colour accessibility and colour meaning (red-green colour-blind, red/blue used for loss): 3 people (524226#109, #114, #131). Small.
10. Charts where you can click a point to go to the match or year: 3 people (524226#16, #92, #94). Small.
11. Hypothetical or what-if event or match: 3 people asked (524226#193, #245; 524505#4); the Brennanbibic division simulator was praised (525300#17). Medium.
12. Component breakdown finer than auto/tele/endgame, and phase splits per alliance: 3 people (514459#19, 524226#267, #187). Medium to large (storage).
13. Match predictions must be as of before the match (no leakage): 5 people pushed this on Peekorobo (498117#26, #29, #31, #32, #33); the developer rebuilt it as walk-forward (514459#25). Medium.
14. Table export and columns for spreadsheets: 2 people (524226#279, #290). Small.
15. Not asked for, cheaply copyable: daily trivia game (Fresh Tracks, Peekorobo and Brennanbibic games) drew the most engagement of any extra, but it is off-mission for a Statbotics mirror.
What to avoid: a second rating number with a confusingly similar name (498117#2, #4), hand-tuned multi-parameter models (498117#20), per-person or per-role ratings (525401#8), prediction markets or accounts (524505#20), more symbols and orbs without a legend (524226#55, #56).

## Q1 Match13: what it has, and how it was received
Source of the feature list: Connor_H (developer) or users; marker P = praised by users, C = criticised or questioned, S = said to be better than Statbotics or other sites, "-" = no reaction found.

| Feature | Said by | Reaction |
|---|---|---|
| Speed ("faster than any similar site"); hover preload makes navigation instant | 524226#1 Connor_H 2026-09-17; preload explained 524226#34 grahamsh | P by rponmalai #3, nobody5690 #6, Icanari #8, dan_frc #18, Justin_Montois #25, grahamsh #29, saikiranra #35, slxxplxss #70, poyrazhcelikk #88, JimB1918 #147, mhr #197, 4ras #304. C: Zakk_J #32 "the loading time difference is negligible", chrisfloberg #33 (same speed as Peekorobo), plus a quoted rhettadam. guineawheek #46: "the bar is set very low here, and when the standard is statbotics" (S, implicitly). Connor_H #59 declined to publish speed benchmarks. |
| Prediction accuracy claim ("better prediction accuracy than anyone") with benchmark charts (winner accuracy, calibration, RP, score error, early event, seasons) | 524226#1, #14, #59 | C: ipadovani #20 "Anecdotally it doesn't seem noticeably more accurate... it only narrowly beat EPA", asks to restrict claim to OPR and EPA; chrisfloberg #33, #52 (wants numbers); aung #15 asks how much better than Statbotics (no number given); AcesJames #9 and gerthworm #30 mocking. P: nobody5690 #62 "Extremely impressive numbers!". Connor_H #59: "I believe EPA is a truly beautiful model and very hard to beat." |
| xP rating (point units like EPA), xP-fast and xP-slow columns, normalised xP (1500 centre, 250 SD), 2027 seeding from prior seasons | 524226#14, #126, #154, #166 | P: Aahan_1105 #132 "love being able to view and compare XP Fast/Slow, EPA, and OPR". C/open: method write-up asked for by Tunik #2, T-Mac #4, Dyhl #67, Bjorn #76, elias.vanhoy2996 #150, Robogram #157, ShutNeptune #227; write-up not delivered by 2026-10-02 ("working on it I promise", #170). A blog post "what-is-match13" exists (#156). |
| Team search, team summary (win-rate graph, xP history, season timeline playbar, season history, name history, badges, "rewind" view, offseason toggle) | users | P: nobody5690 #41 playbar; saikiranra #35 rewind and offseason toggle fast; four #84 / Connor_H #90 name history. C: olsonkarlp #91 "Sat out 2020" badge "really uninteresting". |
| Match page: xP change after each match, expected-score bell curve, win probability, predicted vs actual RP dots, upset dots, video link | Dyhl #67, Connor_H #113, #129 | P: Dyhl #67 "XP (+/-) being shown after the result of the match". C: chrisfloberg #55, #56 and Levi.Schlender #110, TorstenTortise #128 could not decode the dots or orbs; Connor_H explained in-thread (#113, #129), no docs page. |
| Event page: hypothetical match schedule, dot plot under match breakdown, "high impact" (thunder) matches, quicklinks to Statbotics, TBA and YouTube for prescouting, strength headers, live view, alliance tab with declines | users | P: flopfisher #10 quicklinks; chrisfloberg #55 dot plot and hypothetical schedule. C: SM7160 #124 and ItayKauf #219 asked what "high impact" means. |
| Showdown / compare teams view (pick teams, compare metrics, bubbles per match) | nobody5690 #16, Dyhl #67, #92 | P: Dyhl #67. Requests in Q2. |
| Maps: team map, xP map, district map, globe hover | NatalieV #12, Mike_Marandola #95, ljarymowycz #114 | P: Mike_Marandola #95 "Exactly what I want out of an FRC team map", NatalieV #12. C: ljarymowycz #114 colour scale for red-green colour blindness; Taylor #98 Israel missing as district. |
| Decline and scorch data (scraped from CD threads and videos, crowdsourced form) | Connor_H #90 | P: Skyehawk #81 "Still a cool feature if reasonably accurate". C: guineawheek #239 scorch detection should ignore backup bots. Not in API: Connor_H #90 "still considering whether to expose it in the api". |
| Hypothetical tool (pick 6 teams: win probability, RP probability, score distributions, breakdowns) | paulonis 524505#19 | P: paulonis "Easy team selection... Nice." |
| Custom formulas and table columns, table export | MonsTR440 #256, Connor_H #283 | - |
| Apple Wallet live schedule (iOS 27, needs linked team and experimental toggle) | Connor_H #212 | P: ItayKauf #213 "Wow.", Quettabyte #214, alexahowdoicode #226 asks Google Wallet. Needs linked team at the event (#218). |
| Fresh Tracks daily trivia game (not a stats feature) | Connor_H #158 | P: Akash_Rastogi #160 "This is the feature that made me bookmark this site", Kevin_Leonard #159, seoj1257, s3529, T-Mac, waxton, ItayKauf, UpRight, EEMAN, nrglord, chatterfang, slothh. |
| Themes (day/night, golden hour, sunrise/sunset transitions) | Aahan_1105 #120, 00magikarp #232 | P: Aahan_1105, 00magikarp, poyrazhcelikk #88. Connor_H refused weather-based theming (#122 "no"). |
| 2027 events, seeded xP, offseason events (CORI) | Connor_H #164, #166, #179, #186 | P: Quettabyte #182 "following Cori with it". C: f4wke5 #252 and Souklopath #247 asked how 2027 numbers exist. |
| Accounts with linked team, sessions 6 months, email one-time code, mirrors for blocked networks | Connor_H #235, #238, #275, #303 | Blocked on school networks: BadQmen #236, MonsTR440 #237, slothh #302, 7250Nathan #305. |
| API v1 (Bearer key, rate limit, test page) | Skyehawk #24, jstammler #249 | See Q7. |
| Everything-in-one: stats, awards, photos, history, FRC Locks, dark mode | JimB1918 #147 2026-09-23 | P: "It seems you put all the normal bits that I have to go to different sources to figure out all in one site." |

Described as better than Statbotics or others (said, not shown): Connor_H #14 "The prediction systems are much more elaborate than say Statbotics"; Connor_H #154 normalised xP "aims to better fit to a 1500 median and 250pt SD than Statbotics does"; dan_frc #18 "I'll definitely be using this over statbotics"; SM7160 #87 "i was opposed to this but now i'm switching to it" (does not name Statbotics); Match13 speed vs Peekorobo (grahamsh #29, #34). Disputed: ipadovani #20.

## Q2 What users asked Match13 to add or fix
Counts are distinct users in 524226 (posts cited). Developer response in last column.

| Request | People | Who | Developer response |
|---|---|---|---|
| Explain symbols, orbs, dots, columns; tooltips; a glossary page | 8 | chrisfloberg #55 #56, Levi.Schlender #110, SM7160 #124, TorstenTortise #128, hobbitses #130, JimB1918 #147, ItayKauf #219, nobody5690 #62 (metric) | Answered individually (#113, #126, #129, #220); no docs page seen. |
| Publish how xP works | 7 | Tunik #2 #100, T-Mac #4, Dyhl #67, Bjorn #76, elias.vanhoy2996 #150, Robogram #157, ShutNeptune #227 (also Demestro #145 asks for source code) | Blog post #156; "writeup (working on it I promise)" #170. Source code: no answer found. |
| Jump to live/current event; auto-scroll to relevant section; split bracket matches into rounds | 4 | jjsessa #136, slxxplxss #138, Mirkwood815 #146 ("Bumping this. It is kinda annoying having to scroll all the way down"), hobbitses #233 (more buttons to team-at-event page) | #137 "Going to be addressing a lot of it in the coming weeks". No specific reply. |
| Mobile app or offline use | 3 (plus 1) | slxxplxss #70 #138, Quettabyte #214 #277, hobbitses #233; Hadia13 #140 wants a pit display with upcoming matches and odds | #72 "In the works, maybe by comp season". Back/forward in iOS web app: #283 "Gonna work on this". pigrammer #78 says the phone site already works great. |
| Colour: palette for red-green colour blindness; red/blue text confused with alliance colours | 3 | ljarymowycz #114, bdaroz #131 ("As the token color blind guy"), Kevin_Leonard #109 | No reply to #114 or #131 found. |
| Rank column that reflects current sort or filter | 2 asked, 1 praised | TorstenTortise #48, muffinofsteel #300; prensing #148 praised it | #301 "You can click the rank column header to get the filtered rank". |
| Sort events by strength; breakdown by state | 4 | MonsTR440 #240, trixydevs #243, Turnips #244, prensing #192 (aggregate stats per event: top xP, median, top 8 average) | MonsTR440's request shipped same day (#241). |
| Offseason toggle should apply everywhere; skip junk offseason bracket matches | 3 | MonsTR440 #201, PixL #80, JackS #173 | #90 engine already skips weird matches; #205 "Slowly working on getting all of them to follow the offseason toggle". #174 bug fix. |
| Offseason events missing or mis-bracketed | 3 | Quettabyte #177, aciarniello #184, jtrv #185 (a TBA maintainer) | #179 "Up"; #186 bracket-detection fix. bdaroz #178 explains TBA offseason import. |
| Click a chart point to open the match or year; overlay two teams on the showdown graph; hover values | 3 | Dyhl #92, olsonkarlp #94, nobody5690 #16 | No reply found. |
| API: bulk, alliance and station, docs, end-of-quals xP | 5 | See Q7 | Mostly done (#272, #283). |
| Hypothetical event on the map or add team to a hypothetical event | 2 | gdgr #193, 7250Nathan #245 | No reply found. |
| Records and leaderboards (largest upsets, per-award, most m13 wins, custom stat sorting, all-time highest xP) | 5 | jtrv #27, trixydevs #28, Travis_Hoffman #282, DOOF #289, fennquadnine #246 | Travis_Hoffman: posted tables (#283). Others: no reply found. |
| Table export and normalised data in a spreadsheet | 1 (2 posts) | mhr #279 #290 | #283 "Added norm xP as an optional column on the tables, so you can use the built in table export functionality". #290: no reply found. |
| Pre-playoff and post-event xP/EPA per event (hidden by default) | 2 | Ben_Martin #40, jtrv #195 (API) | No reply found. |
| Season xP should weigh the last two events, not only the last (champs events drag it down) | 1 | Hadia13 #140 | No reply found. |
| Team lineage, sister teams | 1 | FinIce #102 | No reply found. |
| Backup teams list for an event | 1 | JOEL340 #264 | Answered by bdaroz #268 (TBA), warns rank order is not reliable. |
| Theme extras (golden hour, weather) | 3 | Aahan_1105 #120, 00magikarp #232, Eugene_Fang #121 | Weather: "no" (#122). |
| FTC version | 1 | Acfrockstar10 #139 | No reply found. |
| Hover on logo for team number or name; sort by predicted score on event page; larger text; padding for 5-digit teams; sharper logos | 1 each | elias.vanhoy2996 #294, slothh #306, Quettabyte #182, ShinyShips #123, 4ras #304 | No reply found. |
| Bug reports | many | trixydevs #26 (+3 shown as +1), Zaque #97 (trend smoothing), Taylor #98 (Israel), olsonkarlp #94 (2015 ties; EricH #105 says consistent with 2015 rules), Dee9277 #135 (arrow-key + Enter goes to typed team), ngreen #200 (state filter KS vs Kansas), spidernh #194 (multi-division award missing on team page), Luke_Schuster #265 (pre-2002 seasons), waxton #115 (mobile recently-viewed jumps), JackS #173 | Fast fixes: #116, #174, #272 (Luke_Schuster: "Resolved this."), #119, #118. |

## Q3 Every comparison with Statbotics
Miss, prefer, or found lacking:

| Theme | Quote and cite |
|---|---|
| Speed (Statbotics slow) | 524226#46 guineawheek 2026-09-17: "to be fair, the bar is set very low here, and when the standard is statbotics you can see how people might be easily impressed, right?" Nobody contradicted this. |
| Prefers Match13 | 524226#18 dan_frc 2026-09-17: "I'll definitely be using this over statbotics". |
| Miss: filter events by strength | 524226#240 MonsTR440 2026-10-28: "I keep instinctively trying to do that and then remember that it isn't statbotics". Connor_H added sort-by-strength headers (#241). My reading: Statbotics' event list had a strength filter that users relied on. |
| Miss: breakdown by scoring element | 514459#19 slothh 2026-08-16: "like how in 2025 statbotics had a breakdown of all levels of coral and algae". Same user: "statbotics and OPR already cover this niche". rhettadam #23: "This would require a lot of work to implement, but it is totally feasible." |
| Miss: normalised rating scale | 524226#227 ShutNeptune 2026-10-22: "a formula similar to how statbotics ranked people". Connor_H #154 targets "better fit to a 1500 median and 250pt SD than Statbotics does". |
| Miss: pre-event predictions (QM1) | 498117#30 rhettadam 2025-11-12: "Statbotics has score predictions for QM1 of Rocket City Regional". pigrammer #33 says Statbotics predictions are frozen at match time ("they haven't changed since the match was played"). |
| Prefers Statbotics (a user's own EPA higher) | 498117#3 XaulZan11 2025-04-06: "My team's EPA is higher on Statbotics so I will continue using that". |
| Statbotics as the standard to beat | 524226#15 aung asks "how much of an increase are we looking at? Say compared to Statbotics?"; 525401#1 Enzo_C 2026-10-19: "I don't claim it predicts matches. Statbotics already does that well." 525401#10: rank correlation with Statbotics 2026 is 0.74. |
| Another site's predictions closer than Statbotics | 521489#10 UncleRick4539 2026-06-02: "after the first few matches at the competition it actually got the predictions closer than Statbotics did." |
| Statbotics' author on feature gap | 498117#2 Strategos 2025-04-06 (the Statbotics developer): "The website has a lot of features, including some I wished I had implemented in Statbotics but never got around to." Also worries about "two separate websites with separate EPA numbers"; Griffin #4: "can we all just let statbotics.io own the term EPA for FRC?" |
| Other sites build on it | 521489#1 Aidenk7: pulls from "TBA, Statbotics, FIRST, and Nexus"; 509593#14 CHS_Splatter: match predictor "essentially ripped from Statbotics'"; 509593#16: "Statbotics does this for me. They have all of the documentation and formulations for it". 525300#14 virtual: "district points and progression are a stat that is kind of overlooked with TBA and statbotics". 524226#10 flopfisher: Match13 event pages carry quicklinks "to statbotics, tba, and youtube". |
| Offseason | 498117#15 Smtopps 2025-11-02: "Is it possible to get overtime Sunday event soon. It's on blue Alliance and statbotics." (Statbotics had it.) |
| UI, mobile, API of Statbotics | No user in these 8 files compared Statbotics' UI, mobile layout or API with another site, beyond the speed line above. |

## Q4 Statbotics availability
| Date | Cite | Quote |
|---|---|---|
| Sat 2026-08-15 17:26 PT (2026-08-16 00:26 UTC) | 514459#21 gdgr | "Not clear statbotics still exists, the backend has been down for months." |
| Sat 2026-08-15 17:27 PT | 514459#22 slothh | "True, and the GitHub repo hasn't had any activity in a while iirc" |
| Sat 2026-08-15 17:31 PT | 514459#24 rhettadam | "As far as I can tell, Statbotics will not be coming back, at least not under the original developer. I think he has moved on from developing Statbotics because he just doesn't have the time. He's not involved in FRC anymore as far as I know as well." and "Luckily I've seen some users retain the original data and are hosting their own forks of the API." |
| Mon 2026-10-19 UTC | 525401#1, #10 Enzo_C | Uses Statbotics 2026 data for a rank correlation, in the present tense. My reading: the data may be a cached copy; this conflicts with "down for months" (see Conflicts). |
| Sun 2026-05-31 UTC | 521489#1 Aidenk7 | Site pulls from Statbotics; no outage mentioned. |
| Thu 2026-03-25 UTC | 509593 title and #1 | SPLAT "powered by TBA and Statbotics", still working then. |
Nothing about Statbotics being down appears in 524226 (Match13), 525300, 525401 (beyond the above), 524505. No statement about Statbotics API authentication appears in any of the 8 files.

## Q5 Other sites: small features that drew reaction
Peekorobo (514459, 498117):
- Compare chart x-axis ordered by event week: bug reported by gdgr 514459#16, fixed in 4 minutes (#20). Small.
- Games restored (Higher/Lower, Duel, Match Predictor): slothh #17 asked, rhettadam restored them (#25). 1 requester.
- Walk-forward match predictions with a "scope" pill per team (prior season, prior event, in-event) and per-match rating charts: 514459#25; the drive was criticism from paulonis 498117#26, BrennanB #29, PixL #31, jtrv #32, pigrammer #33.
- Defense indicator (opponent actual vs predicted score) for scouting triage: ThePolarModel 514459#26, trixydevs #28 asked; paulonis #27, #30 warned it is very noisy and best used "as a flag for which matches to put in your video review queue". 2 asked.
- Finer score breakdown (slothh #19, 1 person), hourly TBA refresh (izachto 498117#13 asked, bdaroz #16 says TBA itself lags by a day or more outside events).
- "Filter matches by team" on the event page and "Recent Events" on team page: described by rhettadam 498117#1, no user reaction.
- Confidence factor: gdgr 514459#16 "Love the inclusion of that confidence factor" vs hand-tuned criticism (Q6).
Brennanbibic (525300):
- Win-rate leaderboard: MonsTR440 asked #9 (2026-10-20); delivered by #15 (2026-10-22); praised #12 "I love the new win rate leaderboard, and the dropdown to select event type!". Offseason win rate: asked #23, delivered by #24.
- Division simulator: Midnightamithest42 #17 "spent hours looking at the divisions simulator"; playoff-seed page MonsTR440 #16; decline leaderboard MonsTR440 #31; district points and progression virtual #14; registration tracker (hourly) in #1.
- More leaderboards asked: matches played slothh #22; most awards of any kind slothh #25 (BrennanB #28 "Can do!"); single-season award, banner, win leaderboards MonsTR440 #19; filter by rookie year MonsTR440 #32.
- URL parameters for custom pairs (six degrees): Kevin_Leonard #21 "just edit the url" replied to JerJerBinks #20.
- Games engagement: tyron256 #3, Dominick_Ferone #6, virtual #14, Turnips #4, eleanor0403 #30 (district-specific versions).
agameserver (521489): offline PWA "save event offline" (Aidenk7 #5, no reaction by users but the developer called it out as important for events); "event story" (highest scoring, closest, biggest upset, over/underperformer) and "event chaos index" and season wrapped (aycaelvin #4 "This is a goldmine"); UncleRick4539 #8 used it at competitions. Electro #15 asked to add Match13 data.
SPLAT (509593): district and event placement tables with DCMP/Worlds qualification odds. Reaction: levyishai #9 "in love with the website design", jdunston94 #33 wants team name next to the number; 9 users asked for their district to be re-run (JamesonPi #27 #34, KWise.PHR #38, crummyh #39, Sean_win23 #42, Jenna_Tripoli #43, Banders #47, Logandelaar #50, Phoebe_R #52, AaronHuang #54); decline-aware odds Aidan-Mundy #57; open-source ask JamesonPi #29 (refused, "API keys all over it"). Mobile unstable (Isaac-The-Pro #2), team-number search needs a dropdown click (Another_Person1 #4).
FIRSTpick (524505): Midnightamithest42 #4 "I've always wanted a mode where I can put in 6 teams, and have it run the odds of winning". Skyehawk #20 "keep things very minimal". Stalled by 2026-10-01 (#39).
RFORCE (525401): no small features praised; see Q6.

## Q6 Complexity, clutter: evidence for what NOT to copy
- Symbols without a legend: chrisfloberg 524226#56 "by symbols i mean orbs / theres a lot of orbs / what do they mean"; Levi.Schlender #110 "What do the colored dots represent? And the line underneath them?"; upset dot palette has 4+ colours (Connor_H #129 table).
- Low-value badge on the top line: olsonkarlp 524226#91 "'Sat out 2020' is a really uninteresting badge".
- Colour meaning overloaded: Kevin_Leonard 524226#109 "mostly when using red or blue to signify something other than the red/blue alliance".
- Too much scrolling: jjsessa 524226#136 "I spent a TON of time scrolling".
- Model complexity: Connor_H 524226#234 "Deliberately cut out some steps of the model that added a lot of complexity for little gain". paulonis 498117#20 lists 12 tunable parameters in Peekorobo's ACE and asks how they were chosen; rhettadam #21 "None of these parameters are random or optimized by an algorithm. They were hand-tuned". paulonis 498117#35 shows overprediction bias from the naive allocation.
- Second rating with a near-identical name: Strategos 498117#2, Griffin #4 (see Q3).
- Role and person ratings: RockRGI 525401#8 "You have rankings for 'driver', 'programmer', and 'coach'... a duplication of the overall team rank"; bathtubed #2, GKrotkov #6, gdgr #14 (award prices too high), Alon22 #16 ("FRC awards are a black box"). 5 people objected to award-based ratings.
- Defense rating: paulonis 514459#27 "extraordinarily difficult"; #32 DPR is "quite poor at identifying top defenders and has mostly vanished".
- Prediction markets, accounts, extra profile data: Skyehawk 524505#20 "For the love of all that is holy no market... There is no need for user age, profile pictures, live chat or anything else like that"; 524505#18 U6C3H9 "Robotics polymarket without the money" (neutral). 
- Games hurting focus: Peekorobo games removed because "buggy and slow" (514459#18). 
- Positive counterpoint: mhr 524226#197 "I love it for not being too complex, yet having so much detail and features."
- No user wrote "cluttered" or "too complicated" about Match13 itself. These are my closest matches. Trust issue: grahamsh 524226#101 and poyrazhcelikk #104 on suspected AI-made sites; aycaelvin-type praise for "goldmine" data goes to sites with depth, not decoration.

## Q7 API: what consumers ask for and value
| Ask or praise | Who | Developer response |
|---|---|---|
| One request for all stats of all teams at an event; rate limit worry | Skyehawk 524226#24 2026-09-17: "grabbing all stats for all teams at an event... that just creates a lot of requests" | Connor_H #283: `/v1/events/{eventKey}/teams` "is one request and covers every match at the event, so it is the cheapest option on rate limits". |
| Docs: what the key-name field means; what "Bearer" means | jstammler #249 2026-11-06 | Connor_H #250 pointed to Stack Overflow; no docs change confirmed. |
| Test Request button on docs page fails ("Failed to fetch") because of CORS | jstammler #257; jtrv #258 diagnoses; 7250Nathan #260 routes via a Cloudflare worker | Connor_H #272 "Fixed the API testing feature on that page." |
| Team order, alliance and station on `/v1/matches/{matchKey}`; mapping of Rp1/Rp2/Rp3 | jstammler #267 | #272 "Changed this to carry this data." "Added this." |
| Auto/tele/end split per alliance and per match; prediction breakdown | jstammler #267, #278 | #272 "will at some point before season"; today sum the teams' values. |
| Per-match team subset endpoint | jstammler #278 | Declined: #283 (filter the event call). |
| End-of-quals xP on team-event rows | jtrv #195 | No reply found. |
| Decline data in the API | BrennanB #82 ("being able to use this data in other projects would be cool"), gerthworm #77 | Connor_H #90 not yet; offers the dataset by direct contact. |
| Games data (Fresh Tracks) in API | UpRight #196 | No reply found. |
| Client libraries and integrations | project516 #60 (Dart client), ShinyShips #123 (Maneuver), 7250Nathan #260 (stats card) | - |
| "I would generally say it does, and will increase over time, but will not ever have 100% coverage" | Connor_H #272 | Coverage policy. |
Other sites: Peekorobo API with key in `X-API-Key` header, interactive docs, and a Discord bot (514459#13, #14; no user feedback on it in thread). Statbotics API: no statement in these files (see Q4). agameserver: Electro 521489#15 wants Match13 data merged. SPLAT: JamesonPi 509593#29 asked for open source.

## Conflicts and open questions
- "Statbotics backend down for months" (514459#21, 2026-08-15) vs Enzo_C using Statbotics 2026 data in 525401#10 (2026-10-19). Not resolved; may be a cached copy or a fork.
- Match13's "faster than any similar site" is disputed by 4 people against Peekorobo, and no benchmark is given (524226#59). Praise is strong, but 524226#46 suggests the comparison base was Statbotics, so any fast mirror may feel better.
- Accuracy claim: charts were posted but I cannot read the images; ipadovani #20 saw only a narrow edge over EPA. CommonII #149 ("~10% deviation from some other statistics is fairly significant") has no visible context.
- Counts are of distinct people who posted in these 8 threads; praise and request counts overlap and lean toward Match13 users in the first week (524226 got 295 posts).
- Whether the Statbotics strength filter (524226#240) is the only Statbotics feature users reached for: only one user said it.

## Thin or one-off (cheap and sensible)
- Rank column that follows the sort or filter (524226#48, #148, #300): in the same family as the top asks; small.
- Event strength sort and aggregate per-event stats by region (524226#240 #243 #192): small.
- Hover team name or number on logos (524226#294): small.
- Sort event page by predicted score (524226#306): small.
- Pre-playoff and post-event rating per event (524226#40): small, store two snapshots.
- URL pattern `/team/1234/2026` (Kevin_Leonard 524226#109): small.
- Season-long rating that weights the last two events (524226#140): small.
- Tooltips on all column headers (524226#147): small.
- Clickable chart points to match and year (524226#92, #94): small.
- Team name next to number on tables (509593#33): small.
- Exact team number in search goes straight to the page (509593#4; 524226#135): small.
- Show where a team's rating came from at match time (prior season, prior event, in-event) (514459#25): small if the data is stored.
- Event story (highest score, closest match, biggest upset) (521489#1): small.
- Save-event-offline PWA (521489#5): medium.
- Hourly registration tracker and decline-aware DCMP odds (525300#1; 509593#57): medium.

## Not read
Other files in /tmp/claude-1000/s/692560288724/scratchpad/cd/raw/ (482653, 485043, 496148, 499100, 502070, 504802, 507555, 512666, 514974, 515311, 515565, 516721, 517970, 518221, 519349, 519531, 522599, 523282) were outside the 8 named sources. Images in all threads (benchmark charts, screenshots) cannot be read from the text files, so chart contents are not described.
