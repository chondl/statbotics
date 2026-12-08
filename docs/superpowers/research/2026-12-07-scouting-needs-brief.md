# What FRC teams want from scouting, strategy and alliance-selection tools (Chief Delphi, 16 threads)

Conventions: every cite is `topic_id#post username YYYY-MM-DD`. Dates are the UTC dates printed in the files. Post URL is https://www.chiefdelphi.com/t/<topic_id>/<post>. All 16 files were read in full (3,852 lines). "Users said" and "my reading" are kept apart; lines marked **Reading:** are my interpretation. People counts are my tally of distinct usernames within these 16 threads only, so they are lower bounds on the wider community and sample is skewed to strategy-minded posters.

## Short answer
- Teams do not want a Statbotics-as-scouting-app. Most want less manual collection: pull what is official (API, TBA), scout only what is not, and use EPA/OPR as a first sort and a sanity check. Many people say this (Q2, Q4).
- Top asks of any tool, by distinct people: (1) validate scouts against official match scores (about 12 people); (2) picklist/alliance-selection support that outputs an ordered list (about 8); (3) offline or poor-venue-internet tolerance (about 8); (4) easy export to spreadsheet/CSV (about 5); (5) shared data across teams (about 8).
- Concrete workflow most quoted: sort by EPA/OPR for a rough list, then watch matches or use qualitative notes to decide. Several say EPA "is fine at roughly sorting teams" but poor at "which robot is best at X role" (510647#18 XaulZan11).
- Where numbers are doubted: spread among mid-ranked teams, outlier-sensitivity, slow convergence, interaction effects (Q7). One skeptic with data (515915#22 John_Bottenberg) and one preference for OPR over EPA as "event specific" (526041#16 seb2724).
- Small teams (2 scouts or fewer): lean on API/EPA, scouting alliances, shared public data (Lovat, Purple Warehouse, Viper public), pit scouting and one qualitative watcher. Their gap is knowing who to watch and being told fast (Q3).
- Official per-robot data is thin: only endgame and auto leave are per robot, everything else per alliance. Even those are sometimes mis-attributed (Q4).
- Fuel counting in 2026 was widely seen as too hard to scout; people fell back on cOPR/EPA (r-squared 0.89/0.91 vs one team's scouting) (Q7, Q5).
- Phones: some teams use phones online; others say venues have no cell or WiFi. Offline-tolerance is a repeated need. TBA is the source for official scores, video, cOPR and API; Statbotics for EPA, predictions and pre-scouting (Q8).
- Simplicity warning: "universal scouting app" thread ends in "never going to be one"; avoid scope creep (Thin or one-off).

## Q1. What teams want from a strategy/scouting system
Ranked by number of separate people raising it (tally across all 16 threads). Evidence people listed are examples.

| # | Want | People | Evidence (topic#post username date) |
|---|---|---|---|
| 1 | Check scouting data against official scores / flag bad reports | ~12 | 524944#2 jack3j 2026-10-04; 524944#3 stephen.ostermiller; 524944#5 Floopy; 524944#9 QGhost; 524944#4 CommonII; 524944#8 Turtles; 524944#10 MARS_James; 491806#10 chadr03 2025-02-17; 491806#26 GKrotkov; 491806#49 XaulZan11 2025-03-18; 491806#52 CoreyBrown; 491806#20 BrennanB |
| 2 | Less data to collect, simpler scout UI, work backwards from the decision | ~8 | 477091#39 Bilby 2025-01-03 "they are all about outputs, not about inputs"; 477091#33 john3928 2024-12-26 "If something isn't a part of the decision, don't collect it"; 494454#12 K.Lavish 2025-03-06; 494454#4 Skyehawk; 515915#3 force 2026-03-09; 515915#17 Nick.kremer; 515915#16 Richard_Wallace (#16 post 515915#16 2026-03-09); 477091#11 Skyehawk |
| 3 | Pull official/API data automatically | ~8 | 491806#1 jaredhk 2025-02-15; 494454#2 EricH 2025-03-06; 494454#3 Katie_UPS; 494454#4 Skyehawk; 491806#30 mray190 2025-02-18; 491806#47 CSteiner 2025-03-10; 511961#2 ShinyShips 2026-01-17; 477091#32 BrandonM_2252 2024-12-26 |
| 4 | Picklist tools: drag-to-reorder, saved, tick off as picked; ordered list output; DNP list; backups | ~8 | 477701#8 Footie 2024-12-30 (item 4); 477091#39 Bilby; 477091#36 Justin_Buist 2025-01-03 ("do not pick and pick lists"); 526041#17 Henrique_Schmit 2026-11-11 (DNP); 526041#9 slothh 2026-11-10; 526041#2 JoashJ1710; 494454#39 force 2025-03-07 (3x8 plus backups); 526041#4 XaulZan11 (rank top 25-30) |
| 5 | Offline / poor-internet tolerance | ~8 | See Q8 |
| 6 | Shared/pooled data between teams, scouting alliances | ~8 | 495947#9 NathanJ 2025-03-17; 494454#15 thisjustin; 494454#40 trixydevs; 522761#1 Showblown 2026-07-21; 518944#3 stephen.ostermiller 2026-04-21; 518944#4 FinIce; 495947#22 stephen.ostermiller; 477091#7? not; 515915#19 Omri 2026-03-10 |
| 7 | Easy export to spreadsheet/CSV, graphs | ~5 | 477091#1 TFM110 2024-12-20 ("export to a spreadsheet cleanly"); 477091#10 GKrotkov; 477091#30 FrcProgrammer 2024-12-26; 477091#28 Korngut; 511161#2 Skyehawk wiki table has "Data Export / Vis" column |
| 8 | Scout scheduling / coordinator, avoid duplicate-scouted robots, auto-advance to next match | ~4 | 477701#2 TrevDay 2024-12-30; 477701#8 Footie; 494454#26 Skyehawk 2025-03-06 ("when-to-observe" tool); 477701#10 stephen.ostermiller (match planner) |
| 9 | Match planning view: next-match teams with key stats, whiteboard, photos | ~3 | 477701#10 stephen.ostermiller 2025-01-01; 511161#2 (Maneuver whiteboard); 522761#1 Showblown (save/share strategy drawings, pull Statbotics info) |
| 10 | Predicted final rankings / alliance simulation before selection | ~3 | 477701#9 john3928 2024-12-31 (Monte Carlo of alliances); 526173#1 Weeks1983 2026-11-13; 526173#5 Turtles 2026-11-14 |
| 11 | Auto path viewing / auto compatibility | ~3 | 477701#2 TrevDay; 477701#6 MeBeMe; 477091#23 MartinLM 2024-12-20 |
| 12 | Automated (video/vision) scouting | ~6, but speculative | 477701#3 trixydevs, #5 pigrammer, #6 MeBeMe; 495947#16 kingc95; 510647#65 Turtles, #66 Asaf 2026-01-15 |
| 13 | Per-match timeline of scoring | 1 | 510647#31 Skyehawk 2026-01-11 "It is the timeline of when the scoring happed during the match I am after. I can't get that from tba" |

Quotes where wording matters:
- 477701#8 Footie: "Picklist of teams, that you can drag into a different order than just sorting by a stat. Then save it and check those teams off as they are picked during alliance selection."
- 477091#10 GKrotkov: "It's important to distinguish between 'how do I collect data?', 'how do I manage the data?', and 'how do I communicate the data?'"
- 477091#11 Skyehawk 2024-12-20: "The biggest thing the community needs to improve imo is the workflow between the various parts."
- 477091#39 Bilby: "What you want is an easy to follow list of teams during alliance selection."
- 515915#13 Footie 2026-03-09 (stat wish): "Endgame EPA should = Climb EPA" (because 2026 "Endgame points" includes fuel scored during endgame). 515915#14 Haxo: "Yes". 515915#21 JoshPeterson: "Peekorobo separates this out and keeps climbing separate as the endgame in their model".
- 510647#16 Turtles 2026-01-11: EPA/OPR "estimates also come in quite late, and aren't too helpful for real-time data" (want early-event numbers).
- 494454#41 Calvin-Hobbes17 2025-05-24: "the statbotics auto scout feature is good if you have little to no people in the stands."

**Reading:** things that sit naturally next to a stats site: official-score validation reference, per-team official per-robot fields, early-event numbers, picklist-friendly sortable tables, export, event prediction. Things that do not: scout assignment, QR/offline data entry, match whiteboards.

## Q2. How teams use Statbotics, EPA, OPR, TBA today

| Workflow (users said) | Cite |
|---|---|
| "just use statbotics and have someone watch the matches subjectively" is "a pretty strong heuristic" (guess, with a 449 scouted-vs-EPA difference histogram) | 494454#18 GKrotkov 2025-03-06 |
| Statbotics for "a general idea as to who's gonna be a top team" in your division (prescouting) | 518944#2 rileybrownLFC 2026-04-21 |
| Statbotics "will give you a reasonable probability for the outcome of the match" for choosing which upcoming match to prepare | 518944#5 Richard_McCann 2026-04-21 |
| "looking at Statbotics EPA was very helpful when trying to make a picklist having no idea what I was doing" | 494190#13 Wesley 2025-03-06 |
| EPA + OPR + public quantitative data + own qualitative scouting | 494190#10 pmattin5459 2025-03-05 |
| Poor/inconsistent scouting: "solely epa and qualitative scouting for picklists" | 494190#6 TrevDay 2025-03-04; 494454#29 TrevDay (2 scouts: "lots of pit scouting and epa") |
| Take EPA rankings for picklist; "turn your scouting crew into a cheerleading squad" (joking) | 491806#47 CSteiner 2025-03-10 |
| Third pick: "We looked at statbotics, than went by personal observations" and it worked | 526041#15 LukeElPollo 2026-11-10 |
| Third pick data: "scouting data, EPA, OPR and what we call qualitative/princess scouting" | 526041#10 Yonathan_devash |
| Sanity check on scouts: "relied on OPR as a sanity check" | 515915#33 CoreyBrown 2026-03-18 |
| Scouting sheet "combines cOPR data from TBA with 3 ranking characteristics we are gathering qualitatively" | 515915#17 Nick.kremer 2026-03-09 |
| "I'd much prefer opr to epa when deciding on a scoring robot since it is competition specific and doesn't hold on to grudges like epa" | 526041#16 seb2724 2026-11-10 |
| Average EPA with own rough fuel counts to rate a robot | 515915#11 prodbymtan 2026-03-09 |
| Compare scouting to average of xP, EPA, OPR, ACE | 524944#13 CommonII 2026-10-04 |
| Sort remaining by auto and endgame score and average score as proxy for "general driving ability" after filtering inconsistent bots | 526041#17 Henrique_Schmit 2026-11-11 |
| Prediction sites: "match13 or statbotics" for predicted final rankings | 526173#3 Turtles 2026-11-13 |
| Use EPA "mostly" instead of counting fuel | 515915#13 Footie |
| Component OPR on TBA event Insights for "Net Algae Count" etc.: "Through no manual data collection, you have a 70% solution" | 495947#10 bathtubed 2025-03-17 |
| cOPR/OPR from TBA to approximate fuel per robot | 515915#4 galacticdragon, #7 Nick.kremer, #26 Richard_McCann, #34 Jo_scouterlife |
| Pre-scouting page built on TBA component OPR (swaps from averages to cOPR) | 491806#30 mray190 2025-02-18 |
| Skyehawk (author of Pairwise): EPA as base, rough counter as sanity check, flag high-variance teams | 510647#14 Skyehawk 2026-01-11 |

What they say the numbers are good at:
- Rough sorting of an event: 510647#18 XaulZan11: "EPA is fine at roughly sorting teams at an event."
- Matching scouts closely over 12+ matches: 494190#2 markyg (39.67 vs 39.3), 494190#3 Kevin_Leonard (auto 15.4 vs 15.7, teleop 49 vs 47.0). 515915#9 XaulZan11: "Our auto scouting data compared to auto cOPR had an r-squared of .89. In tele this was .91."
- OPR as predictor: 515915#33 CoreyBrown: "OPR is _very_ indicative of results in this year's game" (sum of top two OPRs on an alliance drives the result).
- Can beat noisy scouting: 494190#5 Trent: EPA/OPR may "actually be giving you a more accurate representation of what a team is contributing to an alliance than scouting data alone"; captures bumping/enabling partners. 515915#36 Stephen_Scott / 510647#80: EPA/OPR "capture the impact of actions like passing or herding".

What they say they are bad at:
- Wide variance outside the top: 515915#22 John_Bottenberg 2026-03-10 (FMA Warren Hills): "some other teams were very highly overrated or underrated by a factor of 2 or more"; "EPA and OPR might be accurate for ranking the top couple teams at the event, but the rest of us are just caught up in this variance".
- Roles and specific tasks: 510647#18 XaulZan11: struggles with "which robot is best at X role?", "which robot is best at Y auto mode", "what role is this team best at?"
- Component breakdowns can mislead: 494190#13 Wesley: team 95 had L2/L3 coral EPAs of ~1 despite no way to score L2/L3.
- Mid/low teams: 510647#79 Turtles 2026-03-02: OPR "way off for mid-low level bots". 524944#8 Turtles: OPR "VASTLY different" from scouting; "I personally think OPR/EPA are not very good this year". 524944#15/#17 Turtles: EPA, xP, ACE "iffy".
- Outlier sensitivity: 494190#11 Alex_Y: "statistics can be clingy to outliers".
- Slow to catch up: 494190#8 TrevDay: "epa takes a second to normalize to a team's current performance". 510647#16 Turtles: estimates "come in quite late".
- Defense/driver/cooperation not in numbers: 526041#2, #9, #16 (see Q6).
- Playoff play differs: 494190#3 Kevin_Leonard: EPAs "diverge from scouting data as they start employing strategies that are optimized to win".
- Not what you picked by: 515915#36 John_Bottenberg 2026-03-18: "most picks at Great Northern were out of order according to Statbotics EPA"; 515915#37 CoreyBrown "We did not feel like epa aligned with performance at this event, but did feel like opr was more indicative".
- Scouting-first view: 515915#16 Richard_Wallace: purpose is "To make a pick list"; a more accurate fuel count "is not as important to your team as several other, more qualitative factors".
- Ordering by RP/ranking is wrong: 526173#4 slothh 2026-11-13: "Ranking points should never be used to decide what team to pick."

## Q3. Small teams, few or no scouts

What they do (users said):
- Use the API for what the field records: 494454#2 EricH 2025-03-06 "Use the API for stuff the field records. Less data you need to collect."
- Two scouts, one per alliance side, "hard and not 100% accurate": 494454#3 Katie_UPS. Two scouts: 494454#29 TrevDay "lots of pit scouting and epa". 494454#34 AntPoison: 2 people can get "158 data points" from 79 quals; by QM30 cross off teams "gone, not able to pick".
- Scouting alliances: 494454#3 Katie_UPS, #16 Indiebot, #21 stephen.ostermiller (joins if team brings a tablet, uses his system), #34 AntPoison, #40 trixydevs, #11 ElliotS (FIRES data public, 2877), 495947#5 Chase1699, 495947#19 RedLeader342 (state youth council alliance, data provided to all), 518944#3-4.
- Ask a partner for their data: 494454#6 waialua359 "OR you select a team and ask if they have scouting data. Happens all the time for us."
- Watch Day 1, then scout only picklist teams Day 2: 494454#23 Steven_Lane; 494454#39 force.
- Mentors/parents scout: 494454#2 EricH, #36 evanperryg, #3 Katie_UPS.
- Don't scout whole match: 494454#36 evanperryg "Optimize for data quality"; one-bot-per-scout, K.Lavish #12 "Less is more!".
- Remote or recorded-video scouting: 494454#25 IKE 2025-03-06.
- Use the oldest method: 495947#7 John_Bottenberg "one qualitative scout... make a list of 24 teams".
- Worlds with no scouts: 518944#1 MerryMid 2026-04-20 asks; answers: prescout spreadsheet plus Statbotics (#2 rileybrownLFC), join a scouting alliance (#3, #4), scout only teams in your qualification schedule (#5 Richard_McCann), and send notes to drive team by text/Discord/shared sheet.

Tools they are pointed to: Lovat (all data viewable by account; CSV export limited to scouting leads then) 494454#15 thisjustin, #37, 495947#23 frc8033; The Purple Warehouse 494454#15, 522761#9 computerguy; Scoutradioz; Viper public data 495947#22; Pairwise "for use by teams of any size" 511161#2; Peekorobo 511961#5; QRScout, Google Forms 494454#28 Corbin, #29 TrevDay; Statbotics auto scout 494454#41; TBA component OPR 495947#10; worlds prescouting database thread 511161#2 (link to topic 519278, which was not in this read set); match schedule tool "when-to-observe" 494454#26.

What they lack (users said):
- Not knowing which teams to watch: 518944#1 MerryMid "how should I pick? Randomly?"
- Burned by thin scouting: 494454#7 OKolodner "just been burned in the past!!"
- Trust: 494454#23 Steven_Lane prefers own scouts to scouting alliances for "accountability"; 522761#10 XaulZan11 privacy of notes and picklists on another team's platform.
- Scouting alliances "often easier said than done" 494454#3 Katie_UPS; need training 494454#21, #40.
- Data quality of newcomers: 494454#27 XaulZan11 "inexperienced scouts will be overwhelmed".
- Dissent: 494454#32 TrevDay (2025-03-06) "i don't see scouting as a necessity... i'd rather have a cheer team"; 495947#7 John_Bottenberg on needing only one qualitative scout.
- 494454#25 IKE: if inexperienced, data entry paper path needs "2 data input persons".

**Reading:** a stats site is already a de-facto "small team data layer". Gaps it could fill without scouting features: sort/filter that tells you which teams to watch (e.g. teams in your next matches, teams near selection cutoff), and a clear statement of how much to trust numbers early in an event.

## Q4. "Stop scouting data the API provides you" (491806)

Official per-robot data (author jaredhk 491806#1 2025-02-15): "Some data is provided as an aggregate for the alliance (e.g. in 2025, CORAL scoring locations) and other data is provided per-robot (e.g. in 2025, end game)." Names "PARKED, ended on the DEEP CAGE" and "who LEFT in auto". Recommendation: "Stop scouting the available per-robot data!" with Google Sheets scripts (FRC-API-for-Google-Sheets). Author says the sheet has "no math calculating success rates or sorting by who is best at something -- the analysis is on you."
- Alliance-only: coral and algae counts and locations, penalties (491806#9 Steven_Carmain: "who scored coral and algae is not in the API, just the alliance did it. Penalties are per alliance."); cooperation bonus (491806#6 stephen.ostermiller: pull it from the API). Also 495947#4 EricH 2025-03-17: "Right now, Leave and Climb are what's recorded by robot. Those are human-scored"; 495947#6 Joseph1825 / #26 itayVolk: field scorers record how many pieces, not which robot.
- The 2025 FMS/API shows teleop reef counts including auto-scored coral, trough separate (491806#39 mojo_wire 2025-02-19); TBA's display of teleop coral was wrong in preseason (491806#41 mojo_wire). Footnote for any site that shows breakdowns.
- 2026: ShinyShips 511961#2 (2026-01-17): "we currently don't know what the post match data looks like that will come from FIRST/TBA". 524944#5 Floopy: "since last year blue alliance only gave us the alliance scores". 510647#29 Turtles: "just take the total score and subtract any climbs or penalties" for total fuel.

Replies:
- Agree and extend: 491806#8 Jwal ("spend your scouts time... on gathering what you can't get"); 491806#20 BrennanB: "STOP SCOUTING CLIMBS AND AUTO MOBILITY" because teams "fail to count climbs correctly on avg ~20% of the time"; 491806#30 mray190 (TBA component data "solid", hard to justify manual scouting for pre-scouting); 491806#47 CSteiner.
- Caveats on reliability of API: down for many events in 2024 (491806#3 bathtubed, #15 Pizzatc, #10 chadr03 "no longer rely on the API"); venue wifi and cell (#4 XaulZan11); edge case "robot successfully deep climb, but their partner touches them on a last second park" (#4); who-did-it attribution: #6 stephen.ostermiller "The API can tell you that only robots one and two climbed, but the team numbers... can't necessarily be determined"; #9 Steven_Carmain "some refs just jam 2 robots left the line and don't check the team number"; counter: #28 JeffB two referees must agree, #20 BrennanB "less than 1-2 matches an event", #56 BrennanB mobility has one ref, climb two.
- Week-0 spot check: 491806#42 XaulZan11 2025-02-22: API said 501, 166, 5494 achieved mobility; video said 2877, 177, 88 (errors in matches 3, 4, 5 of first five). #44 Peter_Matteson disputes team 177, so even the checker is unsure. 491806#46 Lyanthropos and #45 JR0405: red/blue ordering confusion in a sheet; #48 jaredhk confirms author's mistake (alliances_0 is blue).
- Even supporters scout partly for validation: 491806#26 GKrotkov, #22 stephen.ostermiller (climb error 3.1%, park 13.5% in week 0), #29 Footie (scouts "Success/Tried and Failed/Didn't Attempt" which API lacks, #18), #25 George1902.
- Using it as validator: 491806#10 chadr03 "we do use it as a sanity check"; #49 XaulZan11 "we had 32% of our matches that were corrected" at St. Louis, #54 target "73% of matches accurate".
- No place lists which per-robot fields exist: 491806#18 Footie "I can't find a good place that it lists what any other per robot options there are in the API".

**Reading, which data a stats site could show per team** (all would be official, stated as per-robot by users): per-match endgame result (none/park/deep etc.), auto leave. From these simple rates: leave %, climb/park success counts per event. Label them as FMS data entered by officials, with a note that mislabelled robots happen occasionally and that "attempted but failed" is not available. Alliance-only items (coral by level, penalties, RPs) should not be shown as per-team stats except through a clearly-labelled estimate (that is exactly what component EPA/OPR is).

## Q5. Scout accuracy and evaluation (524944, 491806, 515915, 477091)

Methods people use to check scouts against official scores (users said):
| Method | Cite |
|---|---|
| Sum the 3 scouts' per-robot counts for an alliance and compare to TBA total; flag if "off by a certain margin" | 524944#2 jack3j 2026-10-04 |
| Report of scouting accuracy by event; suspect reports excluded from stats and re-scouted from video; scout ranking by error and number of matches | 524944#3 stephen.ostermiller (public.viperscout.com/scouting-accuracy.html) |
| Excel adds up per-team scores and compares to alliance score; accuracy column | 524944#5 Floopy |
| Scale each robot's number to the official alliance total ("percentage of the measured alliance score or value*the tba reported score") | 524944#9 QGhost |
| Spreadsheet comparing Lovat vs average of xP, EPA, OPR, ACE; "average deviation of 31%" | 524944#4, #11, #13 CommonII |
| ~10% error vs TBA totals in 2026; "2025 and 2024 were probably 5-8%" | 524944#8 Turtles |
| Flag matches where own data is >1 off the API per reef level and >2 off for process/net; re-watch with TBA video; 32% corrected | 491806#49, #51, #54 XaulZan11 |
| Weight a "trusted" scout ranked by frame-by-frame benchmark matches | 524944#7 Turtles |
| Pit-scouting declared capabilities flag "impossible" data; average vs max flags | 524944#10 MARS_James |
| Compare team's own scouting average with EPA (39.67 vs 39.3) | 494190#2 markyg |
| Validate each match "per level" quickly | 491806#56 BrennanB |

Is there a wish for a public reference? Users said: the original question 524944#1 SpongyBotCD 2026-10-04: "With no database to check against it is hard to know if they are close to the right number without scouting the match yourself. Specifically I would like something objective." Answers all point to TBA/official scores, which exist for alliance totals. Related wishes: 495947#9 NathanJ a site where everyone posts scouting data (2025-03-17); 495947#22 stephen.ostermiller wants Lovat data downloadable by everyone and an API; 522761#1 Showblown shared data. No one asked for a reference of a per-team "true" value beyond official match scores. **Reading:** an official, per-match, per-alliance score breakdown with easy export, and EPA/component estimates as cross-check, would be what these people use. Caveat voiced: official scorers/refs also err (524944#10 MARS_James, 2023 mobility credit error; 491806#42 XaulZan11).

## Q6. Third-pick and second-day picklists (526041, 526173; also 494454, 491806)

Data people look for, with number of separate people (526041 plus related):
| Data | People | Cites |
|---|---|---|
| Reliability / breakdown rate | ~8 | 526041#2 JoashJ1710; #3 seb2724; #10 Yonathan_devash; #11 Steve_Stumps; #9 slothh; #12 Yatsuda; #15 LukeElPollo; #17 Henrique_Schmit ("robots that break down 3 or more times will end up on the list") |
| Driver skill | ~7 | 526041#2, #3, #9, #10, #11, #16 seb2724, #17 |
| Defense ability / role | ~8 | 526041#2, #3, #9, #10, #11, #15 LukeElPollo, #16, #17 |
| Cooperation / drive-team fit, Do-Not-Pick list | ~5 | 526041#9 slothh "uncooperative or rude... do-not-pick list"; #11 Steve_Stumps; #12 Yatsuda; #17 |
| Fouls | 2 | 526041#9 slothh ("getting a lot of penalties?"); #17 Henrique_Schmit ("repeatedly causing multiple fouls") |
| Fit for alliance gaps (complement, not best robot) | ~7 | 526041#2, #4, #10, #12, #16, #19 virtual, #5 (526173) Turtles |
| Scoring output (EPA/OPR/scouted) | ~5 | 526041#10, #16 (prefers OPR), #15, #17 ("sort ... by autonomous and endgame score", average score), #19 |
| Consistency / variance | 2 | 526041#17 Henrique_Schmit; 515915#22 John_Bottenberg |
| Recent trend over season average | 4 | 526041#19 virtual 2026-11-12 "filter our data to only the most recent 3-5 matches in order to catch teams that others might miss (early breakdowns, improving drive team)"; 491806#29 Footie "Under Review list"; 494454#39 force; 477091#39 Bilby "averages do not matter as much as performance in the final rounds" |
| Climb / can-fit (2026 trench) | 2 | 526041#11 Steve_Stumps "do they fit under the trench or, in previous years, can they climb"; 526041#17 |
| Drivetrain type (swerve) | 1 | 526041#17 |
| No-shows | 0 | not raised anywhere in the 16 files |

How picklists are built: rank top 25-30 not a short list (526041#4 XaulZan11 2026-11-10; 526041#13 snichols; 526041#9 slothh); different lists per need (526041#10, #19); picklist meeting at end of Day 1, revise before last quals (526173#2 Footie 2026-11-13; 526041#6 EEMAN; 494454#39 force); a method not a list (526041#17); third robot depends on seed: top alliances want defense/reliability, bottom alliances want output (526041#15 LukeElPollo, #16 seb2724), disputed by 526041#18 Henrique_Schmit. Weeks1983 526173#1 proposes simulating remaining matches (EPA/Elo/Glicko-2, "72% accurate" quoted) to predict ranking; pushback: 526173#2 Footie ("pretty standard"), 526173#4 slothh (rankings should not drive picks). 526173#5 Turtles uses predicted rankings to forecast who will pick, decline, scorch.

Which could come from official match data (**Reading**, none stated by users as such): scoring output and consistency by match (from official scores plus component estimates), auto/endgame result per robot (official per-robot), recent-match trend vs season average (derived from official data), schedule/rank. Breakdowns and no-shows are not discussed in these threads as an official-data item; Statbotics-style data would only know match results. Fouls: users say penalties are per alliance (491806#9 Steven_Carmain), so per-team fouls are not official. Defense, driver skill and cooperation: not derivable from official data (526041 all).

## Q7. Component breakdown accuracy (494190, Mar 2025 week 1)
Question 494190#1 Kadd 2025-03-04: accuracy of TBA COPR and Statbotics EPA breakdown "at calculating game piece counts and scoring contribution".
- Close to scouting for a well-sampled team: markyg #2 (39.67 scouted vs 39.3 EPA); Kevin_Leonard #3 (3467: auto EPA 15.4 vs 15.7 scouted, teleop 49 vs 47.0, "decent metric tbh (given 12+ qualification matches)").
- OPR weaker than EPA in one district: Korngut #4 (Israel District 1): EPA "very successful", OPR "average deviation of about 5 points".
- Different metrics: Trent #5 says EPA/OPR measure contribution including effects on partners, so scouting averages are not a ground truth.
- Negative case: Phoebe_R #7, #9 (2025-03-04/05): EPA 20.3 vs about 9 points higher scouted average, team "heavily underrated". TrevDay #8: EPA slow to normalize; later matches reasonable. Alex_Y #11: slows partners/outliers. Kadd #12: wants to investigate.
- Breakdown misleading: Wesley #13: L2/L3 coral EPAs of ~1 for a team that could not score there; "watching even a few matches" shows partners score there while they take L4.
- Related: 494454#18 GKrotkov: histogram of EPA minus 449 scouting; valid because 2025 had few "setup" tasks; 494454#22 caveats on opportunity cost and interaction effects (L4 vs L2 value). 510647#79 Turtles 2026 week 0: OPR/cOPR "accuratly follow some bots... but way off for mid-low level". 515915#9 XaulZan11 r-squared 0.89/0.91 for cOPR auto/tele. 515915#22 John_Bottenberg large misses at one district event.
- Sample note: 494190 sample is week 1 of 2025 only and anecdotes, no systematic test.
- **Reading:** breakdown numbers are trusted at team level for whole-event totals after about 12 matches; trusted much less for individual sub-components (level splits) and for teams with partner-dependent roles. Show uncertainty or matches-played with them.

## Q8. Phone/mobile use, internet, TBA vs Statbotics
Internet/offline (users said):
- 477091#16 Footie 2024-12-20: "every person at the event over the age of 5 has a smart phone with cell service"; builds phone-based app. 477091#3 Footie: caches reports on device through blips.
- 477091#18 XaulZan11: "Not all events have good enough cell service... spotty enough reception that I wouldn't trust it to scout with at 3 events post-covid."
- 477091#36 Justin_Buist: state events "no cell or WiFi service in the arena. So, being able to blink offline is mandatory". 477091#15 stephen.ostermiller wants WiFi hotspot instead of USB-wired tablets; 477091#14 Skyehawk "offline is a need to have" is changing; 477091#17 DavidMasin: arena wifi was good once.
- 491806#4 XaulZan11: "all core functions of our scouting system cannot rely on phone service, outside APIs or data" (uses API to flag matches).
- 477091#5 ip6059: Lovat had "issues with the API being down and connectivity".
- 522761#6 BrandonM_2252 2026-07-21: "problems of internet connection and data transfer"; some teams use paper or scanners. 522761#12 Showblown: QR code relay when only one phone has cell service.
- 477091#32 BrandonM_2252: when API broke, "we had to manually enter every match final score".
- 518944#5 Richard_McCann: pits "a long ways away" from the stands, notes by text/Discord/shared sheet. 526041#7 seb2724 and 526041#5 oroxc0: phone call or group chat to the person on the field during alliance selection.
- 477091#33 john3928 gives Amazon Fire tablets instead of school Chromebooks; Footie wants phones.

TBA vs Statbotics (users said, roles):
- TBA: official scores, match video IDs (491806#54 XaulZan11), API source for scouting apps, event insights page with OPR/cOPR (515915#26 Richard_McCann; 495947#10 bathtubed), validation reference (524944#2).
- Statbotics: EPA with component breakdowns, win probability, prediction, event alliances page (515915#36 John_Bottenberg), pre-scouting of a division (518944#2), 2025 "auto scout feature" (494454#41), predicted rankings (526173#3 Turtles).
- Users say TBA is "official/objective", Statbotics a "model" that needs time to normalize (494190#8). A user mentions Peekorobo as a similar data site (511961#5 rhettadam).

## Conflicts and open questions
- Does scouting beat EPA/OPR? 2025: several say Statbotics so accurate that scouting is optional (494454#32 TrevDay, 495947#7 John_Bottenberg). 2026: John_Bottenberg 515915#22 says not blindly; CoreyBrown 515915#33 says OPR very indicative. Mixed, depends on game and event.
- EPA vs OPR preference differs by person (526041#16 seb2724 and 515915#37 CoreyBrown favour OPR in 2026; 494190#4 Korngut favours EPA in 2025).
- Reliability of official per-robot data: BrennanB says refs "pretty solid"; stephen.ostermiller, Steven_Carmain, XaulZan11 report mis-attribution (491806#42, #43).
- Whether offline matters: Footie says no; XaulZan11, Justin_Buist say yes.
- Open: what 2026 official score breakdown contains per robot (not stated in these files; Jan 2026 post says it was unknown); what "Endgame" EPA should include (515915#13).

## Not read
Everything assigned was read in full. Other files in the directory (449456, 455430, 479539, 492345, 492533, 499233, 509352, 510518, 510619, 511796, 514644, 514682, 515106, 515574, 517475, 519278) were not in scope and were not opened; threads linked inside posts (e.g. 510951, 509952, 516183) were not available.

## Thin or one-off
- Timeline of scoring per match (510647#31 Skyehawk) - 1 person.
- AI/vision scouting hopes (477701, 510647) - speculative, none concrete for a stats site.
- Monte Carlo alliance simulator (477701#9 john3928) - 1 person; 526173 has 2 related.
- "Universal scouting app" (522761): many say it will not happen: 522761#2 bdaroz (xkcd 927), #4 Dieter ("I want my data to look different from yours"), #5 Mike_FRC_56 (students learn), #8 Turtles, #14 FRCAlum, #15 ShinyShips ("I don't think there will ever be a 'universal' scouting app"). Privacy of picklists (522761#10 XaulZan11, #11 Turtles). **Reading:** supports staying a data/stats site.
- Fuel counting methods 2026 (515915, 510647): +1/+5/+10 buttons, timer x shots per second, category buckets, per-robot percent of alliance total (515915#23 jaje), scout accuracy ~70% single, ~86% pooled 4-6 scouts (515915#19 Omri). Notable for stats: in 2026 many gave up counting and used cOPR (515915#4, #7, #17, #26, #33).
- "Scouting is part of the challenge" argument: 495947#8 pigrammer, #15 Footie, #27 force; against making official data per-robot.
- Alliances 5-8 triple offense (526041#9 slothh). Scouting culture/motivation (477701#11 force, 495947#25 philso).
