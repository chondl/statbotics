# Scouting apps on Chief Delphi: what they do, and where Statbotics could help

Conventions. Citations are `topic_id#post` (post URL: `https://www.chiefdelphi.com/t/<topic_id>/<post>`) with username and the UTC date printed in the file (all dates in this brief are UTC dates from the file, not Pacific). "Said" = a user's words; "Interpretation" = mine. Reading: all 16 requested files read in full (449456, 479539 and 509352 in chunks). The other 17 files in the directory were out of scope and not read. Lovat and QRScout threads contain zero mentions of Statbotics/EPA/OPR (grep-confirmed); Lovat's outside data is TBA and the FIRST API only.

## Short answer

- Lovat (8033) is a two-app system (Collection for match scouting, Dashboard for analysis) over one shared server database. It claimed 550 teams and 85,000 reports in 2025 (499233#1). Its outside data is only match schedules (TBA event keys and the FIRST API). No Statbotics/EPA/OPR use appears in any of the five Lovat threads.
- Every Statbotics/EPA use found is in other tools: Viper, Scoutradioz, ObsidianScout, Orpheus, Quick Pick, AllianceOps, Pairwise, a pick-list HTML tool, and the 1676 pre-scouting sheet. About 10 distinct developers or users.
- What they pull: per-team EPA total plus auto/teleop/endgame breakdown, per-event team lists with rank and W/L, and 2025 game-specific breakdown (coral by level, algae net). Alongside, TBA OPR/component OPR/CCWM.
- Most-requested outside number: component OPR next to EPA (3 separate requests, 492345#2, 492345#19, 517475#2). Most-wanted behaviour: refresh/caching and pre-event data when Statbotics is behind (509352#57, 517475#18, 492345#7-10).
- The views that drew praise or requests: picklist builders with weighted or multiple ranking views (517475#18, 492345 users, Lovat picklist tags), the match-planner/whiteboard (Viper), and team compare/lookup (Lovat 455430#110). Venn-diagram "who can do X" filtering got the strongest single endorsement (479539#63).
- Pain points a public stats site could ease: matches missing from TBA (week-0 events, offseason, playoff numbering), scout accuracy checks vs official scores, teams with no scouts, and schedule data before events (Lovat 514682, Viper 509352#33/#49).
- Connectivity: venue internet is repeatedly poor (QR codes, offline-first designs, hotspots). Mobile phones are the primary scouting device for Lovat, Viper, Pairwise.
- A risk signal: Statbotics' future is questioned in two threads (510518#16, 515574#5), and its schedule updates lagged once (509352#57).

## Q1. Lovat

### What it is
| Item | Said | Source |
|---|---|---|
| Two apps | Lovat Collection (scouters, phone/tablet) and Lovat Dashboard (analysts, scouting leads; iOS/Android, web version added 2026). "Match data is stored in a common database where it can be automatically shared throughout your team, or even with others." | 514682#1 frc8033 2026-02-20 |
| Who may use | Collection requires a registered team; Dashboard works without team affiliation | 514682#1; 492533#1 |
| Team join | Scouting lead registers the team in Dashboard; gets a 6-digit team code that scouters enter. In 2024 a team email verification step; unverified teams could not use Collection | 492533#1 (2025-02-21); 455430#12 (2024-02-22) |
| Roles | scouter, analyst (separate, cannot convert), scouting lead (promoted by a lead; export and some settings need lead) | 492533#42 frc8033; 514682#94 frc8033 2026-10-04 |
| Scale | 2024: 250+ teams, 46,000 reports, 75% of tournaments (455430#120). 2025: 500 teams, 55,000 reports by Mar 26 (492533#47); 550 teams, 85,000 reports at Worlds (499233#1). 2026 prelaunch: "100k scout reports ... 83% of events" in 2025 (511796#1) | various |
| Data model | Timestamped events (START/STOP_SCORING with balls-per-second, CLIMB, FEEDING, DEFENDING, CROSS, INTAKE...) plus post-match questions (roles multi-select, driver ability 1-5, defense 1-5, shot accuracy 0-5, climb result). Opinionated, no custom fields, "to make it easier to share data across teams" | 511796#3, #9 frc8033 2026-01-16/21 |
| Auto paths | Paths grouped by start location, names generated from what happened | 455430#7 |
| Practice/offline | Training mode (no upload) 455430#45; QR codes for upload when no internet; reports can be uploaded later from the history tab 492533#10 |
| Analysis | Team lookup (categories, graphs, comments, auto playback), picklists with "team tags" (metrics shown by team), match predictions (mentioned in 499233#1), tournament-rank tag, scouting schedule/tracking, CSV export (lead only, per tournament, by chosen "source teams") | 455430#18, #113; 499233#1 |

### Shared-data / "scouting alliance" model
- Said: data sources are selectable "source teams" in settings; CSV export "uses data from the tournament you have selected, but all the source teams you have selected" (455430#113 frc8033 2024-04-12). Notes are visible to other teams (492533#34 TrevDay, reminder added 492533#38).
- Said: 8033 published all Lovat-registered teams by Worlds division, bolding "substantially scouted" ones, "If you are in need of a scouting alliance consider reaching out to some of the listed teams in your division" (499233#1 frc8033 2025-04-14). Pushback: 449 does not use Lovat (499233#2 GKrotkov); 2 teams said the list overstated use (499233#9 saikiranra; #11 AdamHeard).
- Said: users can nullify other teams' data in settings but cannot see who scouted ("n external reports") (492533#39 Dex999999999, asked; unanswered).
- Interpretation: Lovat's "alliance" is automatic pooling in one database, unlike Viper/Scoutradioz alliances which are agreements between teams.

### Praised (Lovat)
- Ease of use and fast support: 9025 left Google Forms; "any question or problem I encountered was solved within days" (514682#88 umutefetanyeri 2026-04-11). Others: 514682#2 BryceHanson, 514682#73 MegabotDad, 455430#33 sdas ("team lookup feature is CLUTCH!"), 455430#64 BenjaminMiller, 455430#109 kindagood (seeing other teams' reports arrive live), 455430#121 Manish_R.
- Specific: notes and autos (455430#64); scouting schedule (455430#33); CSV export "highly used" (492533#1).

### Asked for / complained about (Lovat)
| Request or complaint | People | Source |
|---|---|---|
| Upload failures ("Invalid input", "match does not exist", tap vs hold bug, undo bug); many 2026 posts | ~10 | 514682#16, #18, #22, #24, #36, #50, #56, #81 etc. |
| Matches missing because event not on TBA (Blue Twilight week 0), offseason (ARL), elim numbering differs from TBA; wants anyone with access to add matches manually | CodaCM, ditty, whatthefrc, Isaac-The-Pro, Yatsuda, ASTRO7605, Manish_R (7) | 514682#16, #63, #80, #89; 455430#14, #67, #121 |
| Practice-match scouting not supported | CodaCM, ditty, wer, sdas (4) | 514682#41, #63, #66; 455430#43 |
| CSV export (2024), then desktop/web Dashboard, open API | Cynosure, jennyfrc, MysticEagle52, JohnFogarty, zachrobo1, BenjaminMiller, BossCamp, Alon22, taciturnaxolotl, ajs2 | 455430#32, #46, #74, #79, #38, #62, #110; 511796#5; 492533#3, #8 |
| Max (not average) in picklists; per-match average rather than totals in tags; trap stat | sdas, Tritium | 455430#33; 492533#41 |
| Two-team side-by-side lookup | BossCamp | 455430#110 |
| Picklist numbers differed from team lookup; no video on picklist sliders | Banders; MegabotDad | 514682#86, #73 |
| Offline: scouting schedule needs wifi; analysts need internet to scan | BenjaminMiller, Parin-4237 | 455430#64-65; 492533#18, #20 |
| See error logs, manage leads, ghost practice set, custom fields | ditty, corner, natrium | 514682#60, #65; 511796#8 |
| Cycle-time timer: tried 2023, "extremely inaccurate due to scouter variance" | elias.vanhoy2996 asked | 492533#19-21 |

### Outside data in Lovat
- Schedules from TBA/FIRST API: "It looks like the app pulls from Blue Alliance" (455430#90 PencilKnot); "FIRST API ... no schedule is available for some events" (455430#67 ASTRO7605); lead asks for schedule as a JSON array keyed by TBA event key (455430#68-70); "FIRST API has been unreliable recently" (455430#88). Events not on TBA/FIRST API need manual schedule from Lovat staff (514682#30).
- Stretch goal: OCR the webcast overlay score to calibrate fuel counts (511796#14) ("supplement that with other sources that are more accurate", 511796#18). Interpretation: this is the closest Lovat comes to wanting official-score data; it names no source.
- No Statbotics, EPA or OPR anywhere in Lovat's five threads.

## Q2. Other apps (one paragraph each)

- **Viper (1073, 509352, stephen.ostermiller; 7th season).** Free, open-source, online/offline scouting with built-in graphs, an "Alliance selection app", a "Match planning whiteboard with stats", pit scouting with photos, FRC and FTC. 2025: 22,000 observations, 28 teams, 59 events (509352#1). Praised in comparison with Maneuver: single-touch actions with no popups, timed auto-to-tele switch, easy export (509352#68 summary, Robotics_rat_Nina #69 agreed on auto switch and defense details; she preferred Maneuver for path drawing). Worlds 2026: used by 8 teams, 6324 "used Viper data to construct an alliance that won Johnson" (509352#67). Uses the FIRST API for schedules and for scouting-accuracy comparison; Statbotics EPA added 2026-04-05 (see Q3). Hardware tiers: free cloud, ~$450 tablets, ~$300 portable server (509352#1).
- **ObsidianScout (5454, 510518, Steve_Stumps).** Configurable web/Windows/Android app, offline-first with later sync. 2026-11-11 update: "You can now pull match data to compare your scouting data XP as well as EPA and OPR" (510518#17); earlier "optional Statbotics integration, but due to the unknown future of statbotics.io, that may be changing" (510518#16). Complaints: pit-scouting upload bug (9506, 510518#6), site down (#12).
- **Open Scouting (3484, 510619, nfoert).** Open, collaborative public data view, offline-capable, uses TBA to autofill ("Use The Blue Alliance to autofill and automate as much of the scouting process as possible", 510619#1), +1/+5/+10 fuel buttons (#22), team nickname from TBA (#17). Requests: offline hybrid/master scouter via QR (VRobot #3, #6), FTC (Zakk_J #10), organizations. Robogram said: "Gonna probably use statbotics for how many fuel they scored. Our scouting data weren't very accurate last year" (510619#14). nfoert: "I see a lot of others mentioning using other sources (TBA/Statbotics) for fuel scores as well" (#16).
- **Orpheus (515574, slothh).** Not a collector: analyzes your CSV/JSON via user-defined mappings. Widgets: table, graph, team info, images, comments, matches; saved team lists for picklists and comparison; "Integration with The Blue Alliance and Statbotics APIs"; "Check the accuracy of your own data against official match results" (515574#1). Planned: weighted matches (less weight to early), conditional columns. 2026-11-23 mhr: "no statbotics" (#3-4); slothh: Statbotics can be turned off, plans to replace with "peekorobo and match13" (#5).
- **Scoutradioz (102, 514644, Ardaglash).** Customizable web platform; 363 teams, 80,000 reports in 2025 (514644#1). 2026 adds display of component EPA and OPR beside scouted data, formula import (e.g. blended TBA+EPA total), and a no-scouting mode showing only EPA/OPR for teams with "a skeleton crew" (514644#1, "Thanks to Abhijit Gupta and team at Statbotics"). Praise: modular forms, scouting alliance run by Zakk_J (#2, #3). Complaints (Roadish, 514644#3): confusing start flow ("press here to scout" button), connection problems, kicked out of preloaded form, cannot re-scout old matches, Google-Sheet schedule import fails on mobile and duplicates scouts, only 10-15 matches visible, constant logouts, notifications broken.
- **QRScout (2713, 449456, Ty_Tremblay).** Static JSON-configured page, offline after first load, scanned into a spreadsheet via a USB QR scanner acting as keyboard. Praise from ~10 teams (333, 8177, 3015, 3504, 3467, 7160 and others: 449456#3, #4, #110, #111, #115, #106). Said: built for New England venues that "act as faraday cages" (#16). TBA match-schedule field is the one data-source wish: AndrewPranger #15, #17, pj_sinclair #82, waveJB #131; deferred in 2024 (#90), "we're able to support a TBA match schedule field" in 2025 (#132). No Statbotics. Pain: spreadsheet paste issues, one QR per match, config reset.
- **Pairwise 2.0 (Skyehawk, 479539).** Qualitative, tier-list ranking with SVD, notes/tags grid, shared read-only links, API key and JSON/CSV export (TD and TIMD formats, #38). Added Statbotics API for EPA traces in shared views (#41), a Venn-diagram query builder over tags and EPA metrics (#60-61), and 2026 CSV import and Maneuver data (#77-78). "I should also note we combined rankings with OPR/EPA etc, we did not use rankings in a vacuum to make pick lists" (#72). Needs internet but caches and syncs (#2); designed for 1-2 lead data enterers (#80).
- **FRC Pick List Maker (Zakk_J, 517475).** Single HTML file: Statbotics fetch by event code, match/pit scouting CSV, weighted criteria, multiple "ranking views", DNP list, photos, CSV export; TBA added later. Praise: Arnaud_Girard "the live ranking tab is insanely useful", multiple rankings for offense/defense picklists (517475#18). Requests: CCWM confusing (#13), refresh/auto-refresh of Statbotics and TBA data (#18), local storage (#18), undo and column moves (Turtles #21), TBA OPR (#2).
- **Quick, Pick! (ShayaanW, 492345).** Statbotics-only picklist for teams without scouting data; drag-and-drop, saved lists, hypothetical events. Skyehawk used it "just to stay organized through selection with the EPA right there" (492345#14). Requests: component OPR toggle (Ben_Martin #2; author promised #4, #19), divider row (Skyehawk #12, #14), notes (jstammler #16), caching/server-side cache (DylanB #9). ShayaanW 2026-03-11: "scouting has largely proven inaccurate for Week 1 events (including ours)" (#19).
- **AllianceOps (7160, 515106, brandonmartinez).** Match briefing, qual-path difficulty, duty planner, weighted picklist with CSV export, event replay; built for teams "short on scouts"; sources "The Blue Alliance and Statbotics" with EPA and scoring breakdown (515106#1). Praise AlexClute #2; question olsonkarlp on mandatory login #3.
- **Public pre-scouting sheet (1676, 519278, Hallry).** Google Sheet by Worlds division, columns for team-entered robot data and "color-coded EPA data gathered directly from Statbotics" (519278#1); EPA refreshed after "recent changes made in Statbotics" (#12, also linking ISR support in Statbotics). Reactions were about form fields (hopper size, left/right terminology, drum shooter option).

## Q3. Where apps pull from, show, or are asked to add Statbotics / EPA / OPR / TBA

| App | What | Source |
|---|---|---|
| Viper | EPA for all teams in an event (cached on its server), on match schedule, hover and team/match click; pre-event prediction from EPA only, switches to scouting-based prediction once data exists; FIRST API data for scores | 509352#57 (2026-04-05) |
| Viper | Motive: Statbotics "wasn't getting updated with match schedules this weekend" so author wanted EPA cached ahead of time | 509352#57 |
| Scoutradioz | Component EPA (Statbotics), OPR (TBA), blended formula; EPA/OPR-only mode | 514644#1 |
| ObsidianScout | EPA, OPR, XP comparison against own data | 510518#17 |
| Orpheus | TBA and Statbotics API; accuracy check vs official results | 515574#1 |
| Pairwise | EPA breakdown (traces, Venn); TBA match videos and team data; "call out anomalous COPR values" | 479539#41, #44, #61, #73, #77 |
| Pick List Maker | Per team: EPA, auto EPA, teleop EPA, endgame EPA, rank, W/L, one request per event; TBA OPR/CCWM added | 517475#1, #13 |
| Quick, Pick! | EPA total plus 2025 breakdown (auto coral, coral on branch, algae net, endgame); one call per team ("you just have to call it separately") | 492345#1, #7-8 |
| AllianceOps | EPA ratings, scoring breakdowns, TBA schedules | 515106#1 |
| 1676 sheet | EPA columns AA-AG, per team | 519278#1 |
| Open Scouting | TBA for events, teams, names; Statbotics only discussed as a source for fuel counts | 510619#1, #16 |
| QRScout | TBA match schedule field, never Statbotics | 449456#132 |

### What users wish the stats source gave them
- Component OPR switchable beside EPA component (Ben_Martin 492345#2; Arnaud_Girard 517475#2; ShayaanW to-do 492345#19).
- Fuel counts from official data "should be more accurate" than scouts (Robogram 510619#14; also Scoutradioz fuel EPA path, 514644#1; Lovat OCR idea 511796#14).
- Pre-event EPA and schedule when the site is behind (509352#57); load and call cost: "30+ seconds" and many calls (492345#7); server-side caching suggested (492345#9). Interpretation: a one-call event-level breakdown table would remove the multi-call pattern, but the file does not say whether Statbotics already has that endpoint ("I think you can retrieve for an event", 492345#8).
- Refresh button or 5-minute auto-refresh in picklist tools (517475#18).
- Stability worry about the site itself (510518#16, 515574#5).

## Q4. Analysis views and which drew the most praise or requests

| View | Where | Reaction |
|---|---|---|
| Picklist builder, weighted/multiple views | Lovat (picklist tags and sliders, 514682#73, #86), Pick List Maker, Quick Pick, AllianceOps, Orpheus, Viper "stats for alliance selection" | Most requested and praised overall. "live ranking tab is insanely useful" (517475#18); defense vs offense lists (517475#18; 492345#12 divider); Lovat users asked for max-not-average (455430#33) and per-match tags (492533#41) |
| Next-match preview/strategy sheet | Viper planner and whiteboard (with drive coach stats profiles, 509352#50), AllianceOps briefing, Pairwise team view, Lovat match predictions | Viper's drive coach requested max-auto stat and quals/playoffs profiles (509352#47, #50); no other outside praise given |
| Team compare/lookup | Lovat team lookup ("CLUTCH", 455430#33); side-by-side requested (455430#110); Open Scouting comparison view v2.1.0 (510619#25); Orpheus compare | Requested twice |
| "Who can do X" lists | Pairwise tag/Venn (479539#60-64), Viper heatmaps and graph filters, Scoutradioz | Strongest single endorsement: "one of the better scouting meetings in terms of efficiency I have been in" (479539#63 Skyehawk) |
| Pit display/photos | Viper photo preload, Pick List Maker photos, Turtles' request for photos to jog scouts' memory (517475#21) | Moderate |
| Scout accuracy vs official scores | Viper (509352#33, #49), Orpheus (515574#1) | Built by two apps; no user thread praise found |
| Auto path viewing | Lovat auto playback (455430#26, #64: "Great to see autos"; "sometimes sketchy"), Maneuver path drawing (509352#68-69) | Valued, plus bug complaints |
| Alliance selection assistant | Viper, AllianceOps, Quick Pick | Quick Pick: built for teams without scouting data (492345#1) |

## Q5. Pain points a public stats site could ease

All items are said by users unless marked interpretation.
- **Missing or wrong schedule data in scouting tools** (largest recurring pain in Lovat): week-0 events not on TBA (514682#16 CodaCM), offseason ARL (514682#89), FIRST API outages (455430#67), elim numbering mismatch with TBA (514682#80), event divisions missing (455430#90-92). Interpretation: a public site that already holds the official schedule and match keys, including offseason and division events, is a data source such tools would use; the file never says Statbotics could do this.
- **Scouting accuracy**: scouts' fuel counts doubted; "Our scouting data weren't very accurate last year" (510619#14); "scouting has largely proven inaccurate for Week 1 events" (492345#19). Viper compares its scouting to FIRST API match scores and sorts by percentage difference (509352#49), and had to sum hub score periods before comparing (509352#47). Scout-error mistakes like match number "6464" are caught only by staff (514682#58).
- **Teams with no scouts or few scouts**: Quick Pick's purpose (492345#1), AllianceOps (515106#1), Scoutradioz EPA-only mode (514644#1), Pairwise poll option "small scouting team ... Statbotics" (479539#39).
- **Pre-scouting before an event**: 1676's public sheet with EPA columns each Worlds (519278#1; 4th year); Viper "pre-event prediction on EPA only" (509352#57); Lovat's 8033 list of Worlds teams as scouting-alliance finder (499233#1).
- **Export formats**: CSV is by far the most requested feature in Lovat's first season (455430#32, #46, #74, #79); Viper "easy to export" praised (509352#68); Pairwise ships TD/TIMD CSV and JSON (479539#38); Pick List Maker CSV, QR codes; Viper imports team 195's public CSV (509352#55). No user mentions a stats-site CSV.
- **Public data sharing**: Viper publishes event CSVs publicly (509352#35), 195 publishes its own data (509352#65), Open Scouting and ObsidianScout offer public data options (510619#5; 510518#17).
- **Offline/QR need**: QR upload is used by Lovat, QRScout and Pairwise-adjacent users (see Q6); picklist tools need event data cached ahead of time (492345#10 caches saved lists "for events where the connection is spotty").

## Q6. Mobile use, venue internet, TBA vs Statbotics

### Phones and mobile
- Lovat: phones/tablets are the scouting device; desktop pain: Alon22 "having to pull up a phone was my biggest annoyance" (511796#5); Windows/Mac only via emulation (455430#63, #112); web Dashboard arrived 2026 (511796#20); Collection on laptops under discussion (511796#20-21).
- Viper: phones and tablets supported, mobile-friendly alliance-selection stats (509352#62), kids' photo upload on tablets (509352#21).
- Pairwise: mobile touch redesign, "two taps" (479539#6); iOS context-menu problems (479539#45, #47).
- Pick List Maker made mobile-friendly after request (517475#4); Orpheus lists mobile support as future (515574#1).
- Some students lack phones (nvixty, 511796#19); Chromebooks block GitHub (449456#179).

### Venue internet (said)
- "most of the venues act as faraday cages" in New England (449456#16 Ty_Tremblay); Indiana too (449456#17); "awful cell service (concrete and metal) and don't have wifi" in PNW (479539#55 Andrew123ast); Skyehawk asks if PNW is disproportionate (479539#56).
- Lovat: no end-to-end offline; the person scanning QR codes needs internet (492533#20 CyberClone); scouting schedule must be pre-loaded on wifi (455430#65); "bad signal here" (455430#102).
- Open Scouting: "we usually have just about enough connection to upload the reports, but that's definitely not a guarantee" (510619#7).
- Scoutradioz at Worlds: "Most of our scouts also had connection issues" (514644#3 Roadish).
- Viper's answer is a portable local server over a router (509352#1, #72). Pairwise recommends hotspot sync (479539#63). Quick Pick saves lists so "one request" instead of many (492345#10).
- Interpretation: any site feeding a scouting workflow should expect static/cacheable data and a single-call pull; live API calls at the venue are unreliable.

### TBA versus Statbotics (what users said)
- TBA is used for identity and logistics: schedules and event keys (Lovat, QRScout, Open Scouting), team nicknames (510619#17), match videos (479539#77), OPR/COPR (514644#1, 479539#44). Statbotics is used for EPA performance numbers and predictions.
- No thread compares them directly in prose. Closest: runneals "ask an AI ... using data from statbotics and the blue alliance" (517475#5); Zakk_J built from "statbotics and the blue alliance" combined and found AI "sometimes pulls the wrong information" (517475#6).
- Statbotics' availability and source: "Statbotics wasn't getting updated with match schedules this weekend" (509352#57); "unknown future of statbotics.io" (510518#16); Orpheus removal plan (515574#5); Pairwise "trying my best to be polite to the Statbotics servers" (479539#61). Another thread is referenced on the topic (chiefdelphi.com/t/statbotics-2026-season/515311, ISR support 519349) but was not read.

## Conflicts and open questions
- Lovat counts: 2025 usage given as 83% of events (511796#1), "a little under 84%" (492533#54), 85,000 reports (499233#1), versus 100k reports (511796#1) for the same year; different counts or different cutoffs, not resolved.
- 8033's registered-team list vs actual users disputed (499233#2, #9, #11).
- Whether Statbotics offers a single-call event breakdown: Quick Pick says per-team calls are needed (492345#7-8); Pick List Maker says "pulls every team at that event in one request" (517475#1). Open.
- Whether TBA "OPR" is meant as total or component: Pick List Maker shows CCWM and users found it confusing (517475#13).
- No thread gives Lovat user views on Statbotics. Lovat asked for no EPA data; do not infer Lovat users want it.

## Not read
- 17 other files in the scout directory (477091, 477701, 491806, 494190, 494454, 495947, 510647, 511161, 511961, 515915, 518630, 518944, 522761, 524944, 526041, 526173) were outside the listed sources.
- Linked pages (docs, GitHub, statbotics-2026-season thread 515311) not available offline.

## Thin or one-off
- Single-person items: Robogram's Statbotics-for-fuel plan (510619#14); Turtles' picklist ideas (517475#21, undo/redo, weighted recency, role assignment; author declined role assignment, #24); jstammler notes request (492345#16); olsonkarlp login (515106#3); AlexClute event-switch bug (515106#2); mhr "no statbotics" (515574#3-4, one person); runneals AI picklist (517475#5).
- Events outside TBA: Lovat staff said they add schedules by hand "several times in the past" (514682#30), so the count of affected events is unknown.
- Over-scouting handled in Viper by criteria order (509352#71): a stats site could offer official scores for tie-breaking (interpretation).
- Viper's AI coding skills (509352#43, #60) and Pairwise swag, theme notes: not relevant.
