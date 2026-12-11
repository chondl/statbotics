# Review as the reader: Community round 1 design

Reviewed Tue 2026-12-08 (Pacific). Main document:
[2026-12-07-community-round-1-design.md](../../2026-12-07-community-round-1-design.md),
read once from top to bottom as the owner. The supporting files were not reviewed in full.
46 of the 94 images were opened, including every image embedded in items 3 (help), 4 (home
page) and 10 (Records page).

In the findings, `design.md` means the main document. Line numbers are those of the file
as it stood when reviewed.

## The five findings that matter most

1. The pictures do not show the proposal as it will ship. Eleven "the mockups predate
   item N" notes ask the owner to add the help button, team icons, the # column, new
   playoff names and the quick links in his head. No picture in the document shows a
   table with all of them together.
2. "Phone match row" is one name for three different drawings: the Playoff Matches tab,
   the home page event card and the Records match board each draw it differently, and the
   Records one contradicts the definition.
3. Many pictures are identified only by alt text, which a rendered page does not show.
   Four of them are pictures of the site as it is now, placed directly under prose that
   describes the proposal.
4. Four of the twelve choices lack required parts, and the eight "Candidate" problems are
   choices for the owner with none of the required parts.
5. The document is 1,728 lines. Terms (90 lines), three help panels in full (75 lines),
   "Problems found on the way", "Differences from the site as built" and "What is not
   known" (165 lines together) carry most of what the owner said he does not care about.

## Lens 1: the set agrees with itself

One thing under two names, or one name for two things:

- design.md:87 — "Phone match row: the phone layout of one match: match name, red alliance above blue, scores beside them, win prediction in one cell" — three pictures carry this name and differ: the Playoff Matches tab (`matches-playoff-tab-proposed-phone.png`) has alliance chips and one "Red 99%" cell; the home page (`home-one-phone.png`) has a column header row and the prediction split over two cells ("Red" above "53% ✓"); the Records board (`records-upsets-phone.png`) has no prediction cell, writes "Predicted 468–160, red 99% to win" as a text line, and shows the video icon and predicted scores that line 1190 says "are left out on a phone" — either redraw the home page and Records pictures as the phone match row, or say at lines 540 and 976 exactly how each differs and why.
- design.md:1470 — "Phone match row: every match table, or the playoff tab only" — "the playoff tab" (also "Playoff tab only", line 1485) is the defined term "Playoff Matches tab" under a second name — use "Playoff Matches tab".
- design.md:128 — "an overview of record holders" — the summary table calls the defined "All records view" an overview — write "the All records view of who holds each record".
- design.md:579 — "The next event card shows the event's name, place, dates, week and district ... a **Top 5 by EPA** ... **At a glance**" — "event card" is defined at line 60 as stage, recent matches, upcoming matches and a top 5 table, and this card holds different parts — define "next event card" as its own term in Terms, or say at line 60 that an event card for an event not yet started holds these parts instead.
- design.md:63 — "Stage: where an event is: "Not started", "Quals 44 of 54", "Alliance selection", "Playoffs", "Finished"" — line 580 gives a sixth value, "Starts in 6 days", and line 597 uses "Not started" for the case of a schedule not posted; the reader cannot tell which a not-yet-started event shows — list all values in the definition and say when each applies.
- design.md:868 — ""Being played" means the event's dates include today, the same rule as a running event on the home page" — the document then has four words for one state: "running event" (defined), "being played" (item 9), "in progress" (line 1062) and "Ongoing" (the Events page group, which problem 4 says is decided differently) — use "running event" in items 9 and 11, and keep "Ongoing" only as the name of the event group, with one sentence saying how the two differ.
- design.md:102 — "Show More: on a board, the button that grows it from 10 rows to 30" — line 970 says that on Best team of each region "Show More shows all (87 in 2026)", which is what the separately defined "Show all N" button does — name that button "Show all 87" on that board, or widen the definition.
- design.md:823 — "The event's summary says: "Offseason: this event has its own EPA..."" — "summary" here means the lines beside an event's match table on a team page, while "summary card" (line 108) is a box on the Events page and "Summary" is a tab and a match page heading — name the team page block once (the document later calls it "the team page's event block", line 1285) and use that name here.
- design.md:1507 — "(the implementer's recommendation)" — every other choice says "(recommended)"; this one attributes the recommendation to a role, and line 1511 adds "The implementer believes the difference is small either way", so the reader cannot tell whether the document recommends it — write "(recommended)" and state the reason as fact or as unknown.

Figures that differ:

- design.md:732 — "NorCal 141 teams and SoCal 150 among teams that played" — 141 + 150 = 291, and the Teams table picture shows "1 - 10 of 291" for California, but the team page picture (`small-norcal-team-desktop.png`) shows the California rank card as "out of 292" beside "NorCal, out of 141"; line 731 also says the rule "leaves no team unplaced" — say which count is right, or what the extra team is.
- design.md:731 — "every one of the 122 teams at the two championships" — the pictures show the Northern championship with "Rank: 1 of 60" and line 1268 gives the Southern championship 60 teams, which makes 120 — correct the figure or say what 122 counts.
- design.md:709 — "3,666 for 2026" — the rank card in Terms (line 113) and in `small-norcal-team-desktop.png` reads "out of 3729" for the same season — say in one clause why the two counts differ (teams that played against teams ranked), or use one.
- design.md:1092 — "only Offseason does (128 in 2026)" — line 1502 says "Of 134 offseason events in 2026" — say what 128 counts, or reconcile.
- design.md:583 — "strength as its place among the season's events by Top 8 EPA" — the picture (`home-none-desktop.png`) reads "124th of 190 events" while the same page says "All 224 events of 2027" — say why 190, or correct the mockup.
- design.md:1106 — "the 2026 Completed event group of 339 events" — the counts on Sat 2026-03-21 at line 1062 sum to 340 events for the season — a one-event difference the reader will notice; state the season total once.

Statements another part contradicts:

- design.md:121 — "A help button above every table and tab" — line 265 says each tab has one help button, at its first title, and "There is no icon on any column header"; a tab with two tables gets one — write "one help button on every tab".
- design.md:265 — "Every tab on the site, and the match page, has one help button" — the All records view pictures (`records-entry-desktop.png`, `records-entry-phone.png`) show three, one beside each board group heading, and line 333 says the Records page gets "one panel per board"; nothing says what the All records view itself gets — say what the All records view has and redraw or caveat the picture.
- design.md:301 — "the panel's title, which is the tab's own title" — the examples give panel titles that are not the tab's name: tab "Qual Matches" has "Match Predictions" (line 360), tab "Insights" has "Team Insights" (picture), tab "SOS" has "Strength of Schedule" — write "the first title in the tab" as line 266 does.
- design.md:373 — "once the match is played, it turns green if the favourite won and red if it lost" — on the team page pictures (`matches-team-event-proposed-desktop.png`, `matches-team-offseason-proposed-desktop.png`) the cell is green when the team won and red when it lost, whatever was predicted: Quals 4 reads "Lose 1%" in green after a win; Chezy Champs Quals 33 reads "Lose 44%" in red after a loss — say in item 8 what the colour means on a team page, and whether the help text covers it.
- design.md:170 — "Values show as ">99%" and "<1%" at the ends, so a near certainty does not read as a certainty" — match predictions on the same site keep showing "100%" (pictures; and the help text at line 390 explains "100% means 99.5% or more, not a certainty") — say that the two differ on purpose, or apply one rule.
- design.md:158 — "Quals 120 at 11:54 AM" — item 1 writes clock times in 12-hour form and item 4 in 24-hour form ("about 23:31", "Break until Tue 08:00"), while line 616 says times appear "as everywhere on the site" — use the form the site uses in both items.
- design.md:227 — "checked against TBA once an hour, and at most every five minutes while someone has a running event's page open" — line 487 says the home page's dot is green "while the data is under 20 minutes old" and the page "reads new data every minute"; the reader cannot tell whether an open home page counts as "a running event's page" and so whether the line will sit amber for most of each hour — add one sentence at line 486 saying how often the home page's data changes during an event.
- design.md:966 — "the board title with the **Show More** button and the help button at the right of the same line" — the pictures put Show More directly after the title at the left, show a second Show More under the table, and on a phone show it only under the table — describe the buttons as drawn, or redraw.
- design.md:835 — "The match page repeats it under its heading" — the picture (`matches-match-page-proposed-desktop.png`) carries a different sentence: "How far this match moved each team's EPA. Playoff matches count one third as much as qualification matches." — quote the sentence that ships.
- design.md:1303 — "Its file was also missing for 2015, 2019 and 2024 when checked on Tue 2026-12-08, and for 2026 on Mon 2026-12-07; only 2027 has it" — "only 2027 has it" says every past year is missing, which makes the list of four years meaningless — say either "missing for every past year checked" or which years have it.
- design.md:529 — "Under the event card: what the last result was, a Webcast link ... and "Open event page"" — in every picture these sit inside the event card, as its last line — write "At the foot of the event card".

Status out of date:

- design.md:1713 — "The help panels for the home page and the Records boards are not written yet" — this is unfinished work listed under "What is not known", while line 333 says those pages "get panels written the same way" — state it in item 3 as part of the design ("their text is not in this spec") and drop it from the unknowns.

## Lens 2: nothing is assumed beyond the declared prerequisites

The document has no prerequisites, so every term must be given on the page.

Never defined:

- design.md:583 — "Top 8 EPA" — not defined, and it decides the "Strength" line — add "(the average EPA of its eight best teams)" or whatever it is.
- design.md:669 — "one season picture" — the option is named but never explained; the reader cannot tell it is one image file holding every team's icon for the season — say so at first use and in the choice at line 1443.
- design.md:1387 — "new work in each update cycle" — "update cycle" (also line 1689) is not defined — write "each time the mirror refreshes its data (hourly, or every five minutes during events)".
- design.md:1604 — "The manifest every page reads each minute" — "manifest" is not defined — define in a clause, or move the item (see the fifth heading).
- design.md:503 — "the stand-in point values the site gives every team before its game exists" — "stand-in" values and the "stand-in scale" of line 353 are not explained; the reader does not know what he would see on the Teams page before Week 1 — add one sentence with an example value.
- design.md:227 — "until December 27, the previous season" — the date is given with no reason — say what happens on that date.
- design.md:235 — "the two field changes from June 2026 that break older apps" — the changes are not named; they are only in the note small.md — name them in a clause.
- design.md:1428 — "the lifetime boards people praised on another statistics site" — the site is not named — name it.

Labels that mean something only to whoever did the work:

- design.md:1347 — "Six things the help designer found" — "the help designer", "the designers" (1567), "the implementer" (1507, 1511), "a designer's note" (1593) and "designer reconciliations" (1719) are roles from the design work the owner was not present for — write "this design" or drop the attribution.
- design.md:201 — "Implementer note: matches-implementation.md, "Feature 2"" — "Feature 1" to "Feature 4" are the note's own numbering and differ from the item numbers (item 1 is "Feature 2", item 12 is "Feature 1") — refer by item number or by the note's heading text.
- design.md:609 — "under the recommended option of the data choice" — "the data choice" is a stand-in for the choice titled "Where the home page's data comes from" — use the title.

Used before its definition:

- design.md:149 — "Win Event" — used in the table of item 1 before the sentence at line 167 that explains it (it is in Terms, 60 lines earlier among 50 other terms) — acceptable if Terms stays; if Terms is trimmed as proposed below, define at line 149.

Defined only in a details file, where the main document relies on it:

- design.md:229 — "Four plain rules follow, including ..." — one of the four rules is quoted; the other three are only in small.md — list all four in a line, since the owner approves what the page promises app authors.
- design.md:438 — "The text of all 23 panels is in help-content.md" — approving item 3 means approving 20 panels the page does not show — acceptable as a pointer, but say so plainly: "approving this item approves that text; read it there".
- design.md:441 — "the panel text follows them; the list is in the implementation overview" — the same list is on this page at lines 1634 to 1638 — point there instead.
- design.md:932 — "Each board's exact rules, minimums and tie order are in records.md" — acceptable; the page states the rule that matters for each board.

## Lens 3: the facts that matter, in prose

Figures piled up without a sentence saying what they show:

- design.md:1089 — "How often 50 is enough, counted over every day of 2026 and 2027: Ongoing never passes 50 (the most was 41) ... (the largest week has 42) ... (128 in 2026)" — five counts to support a number the owner chose himself — keep "Ongoing never passes 50; Upcoming and Completed do for most of the season, which is where the new order and the second button matter", move the rest to small-implementation.md.
- design.md:1303 — "missing for 2015, 2019 and 2024 when checked on Tue 2026-12-08, and for 2026 on Mon 2026-12-07" — a list of years and check dates with no conclusion — replace with the one fact the owner needs: which pages are slow and by how much.
- design.md:1477 — "the 2026 season page for 254 is about 7,600 pixels tall" — a figure that supports no stated conclusion; the reader cannot tell whether the phone match row makes the page taller or shorter — say what it becomes under the recommended option, or cut.

Figures with no statement of what they measure:

- design.md:1587 — "(5940 at the 2026 California Northern State Championship: 223.96 against 216.0)" — it does not say which number is the stored figure and which the right one — label both.
- design.md:482 — "On a phone the content starts about 200 pixels from the top" — the phone pictures show the heading at about 240 pixels, and the sentence does not say where content starts on the page as it is now — give the comparison or cut.
- design.md:995 — the Win rate against expectation picture has an "Extra Wins" column the prose never mentions — add a clause.

Conclusions with no fact behind them:

- design.md:1361 — "The first three are small." — nothing says what makes them small, and it is an effort size (see the fifth heading) — state what each fix changes on screen and leave the size out.
- design.md:1511 — "The implementer believes the difference is small either way." — a belief with no fact; the facts two lines up (two of four codes tried were wrong) point the other way — cut, and let the figures stand.
- design.md:608 — "The page costs about the same to load as with one event" — the choice at line 1386 gives 13 KB against under 1 KB — write "stays small (about 13 KB)" or just "loads quickly".

A fact that overturns what the reader would assume, placed where he may miss it:

- design.md:878 — "You asked for the YouTube playlist. TBA does not publish match playlists, so there is no source for one" — a part of the owner's request is not delivered, and the summary row for item 9 (line 127) does not say so — add "no YouTube playlist: TBA has none" to the summary row.
- design.md:1570 — "Alliance numbers are never saved ... **In scope.**" — four "In scope" problems add work outside the 16 items that the owner approves implicitly; nothing in the summary says so — add one line under the summary table: "Approving items 1, 3, 4, 8, 12 and 13 also approves the fixes marked In scope in Problems found on the way".

## Lens 4: each thing explained once

The set has one main document; its summary table is the map and the "Supporting documents"
table lists the rest. No owner conflicts between main documents are possible. The findings
are repeats inside the main document.

- design.md:1616 — "What changes elsewhere that is not obvious from the sections" — most of the section restates the sections: the Alliances tab changes (1627, from 164 to 174), the Events page (1632, from 1069 to 1079), `/apikey` and the top bar (1642, from 213 to 216), the Records header link (1649, from 902), the NorCal address (1648, from 750), the help text list (1634, from 439), and all of "Looks" (1671 to 1677) — keep only what no section states: the blog wording, the six renamed boards, the API's playoff match names and alliance numbers, the CSV change, the removed error messages, the Python manual line.
- design.md:1679 — "What is not known" — seven of the twenty bullets restate a choice's own "Not known" or an item's text (1681 from 1396; 1683 from 1492; 1699 from 1313; 1703 from 1468; 1700 partly; 1697 and 1713 are status) — keep here only unknowns that belong to no choice, and link the rest.
- design.md:1595 — "Six confusing labels and colours (Breakdown colours, the key label, ...)" — the six are listed a third time (first at 444, in full at 1350) — replace problem 7 with one line linking the choice.
- design.md:1613 — "Offseason records 0-0-0 and missing prepared files for past years are items 15 and 16" — a problem list entry that only points back to two items — cut.
- design.md:614 — "Finished events marked "Ongoing": running means "today is within the event's dates"" — the date rule and its reason are given three times (614, 868, 1573) — state it once in the definition of "running event" and refer to it.
- design.md:1186 — "The phone match row puts one match in each row: the match name wrapped onto two lines ..." — the layout is described in Terms (87), here, and again in the choice (1472 to 1478, "Today" paragraph repeats line 1186's first sentence) — keep the full description here, a one-line definition in Terms.
- design.md:198 — "The mockups predate item 3, so they show no help button." — the same kind of note appears eleven times (198, 510, 540, 564, 673, 716, 760, 1008, 1110, 1198, 1244) — see the fifth heading for the fix.
- design.md:1286 — "(the Chezy Champs picture in item 8 is where it appears)" — the offseason record is explained at 610, 830 and 1284; fine as cross-references, but line 830 and line 1286 each send the reader to the other — keep the explanation in item 15 only.

## Fit to the owner's request

### Pictures: what the images show against what the prose says

General:

- design.md:162 — "![Alliances tab during alliance selection, desktop](...)" — sixteen pictures are identified only by alt text (lines 162, 209, 459, 632, 689, 714, 789, 828, 847, 887, 1006, 1065, 1087, 1163, 1182, 1213), which a rendered page does not show — put a visible caption line above each ("Now:" or "Proposed:" and what to look at).
- design.md:689 — "![Event bubble chart today](...)" — a picture of the site as it is now sits directly under the paragraph describing the proposal, with no visible label; the same at 789 (team page event block), 1163 (match page) and 1213 (Teams table, placed under the description of the # column, which it does not have) — label each "Now", and at 1213 put the proposed picture (`icons-teams-table-desktop.png`) first.
- design.md:198 — "The mockups predate item 3, so they show no help button." — across the eleven such notes, no picture shows a finished table: the help pictures lack team icons, the # column and quick links; the icon pictures lack the help button; the Records pictures lack icons, the help button and new match names; several caveats are also missing (the match page and bubble chart pictures lack the help button and title line; the Alliances picture lacks team icons; the bubble chart pictures show the bare TBA icon) — add one sentence at the top of the document ("each picture shows its own item only; other items' changes are not drawn in"), delete the eleven notes, and add one composite picture of the Teams table with help button, team icons and # column together, since that is the table the owner will see most.
- design.md:876 — "The yellow notes are the mockup's captions, not part of the page." — said only in item 9, but the same yellow notes appear in item 1's pictures 700 lines earlier — move the sentence to the top of the document.
- design.md:508 — "<img ... home-preseason-phone.png" width="300"" — this phone picture is 2,620 pixels tall and `records-entry-phone.png` about 2,250; at width 300 the small text is hard to read and each adds several screens to the document — crop each to its first two screens.

Item 3 (help):

- design.md:286 — "![Match page, help button at the end of the Summary line, desktop] | <img ... help-button-simulation-phone.png" — the row is headed "Desktop | Phone" but pairs the match page on a computer with the Simulation tab on a phone, with nothing visible saying so; line 313 does the same (Simulation on a computer beside the match page on a phone) — pair like with like (`help-button-match-phone.png`, `help-panel-match-desktop.png` and `help-panel-simulation-phone.png` exist and are unused) or caption each cell.
- design.md:276 — "On a tab with no title (both Bubble Chart tabs, a team's season Overview, the Upcoming tab, both Compare tabs), a title line with the tab's name is added" — the title line is new on six tabs and no picture shows it — add one picture of a Bubble Chart tab with its title line.
- design.md:316 — "The match page picture on the phone shows an earlier draft of the Summary paragraph" — the picture contradicts the quoted text by the document's own admission — retake the picture and delete the sentence.
- design.md:274 — "On the match page it sits at the right end of the "Summary" heading line" — the picture shows it at the right edge of the page while "Summary" is centred, 500 pixels away; correct as worded, but the reader should be told it is far from the heading — add "at the page's right edge".

Item 4 (home page):

- design.md:493 — "The first block shows the season's shape: four figures ..., a calendar by week ..., the Championship's dates and place, and the five first events" — the picture also has an "At a glance" block with the count of each event type and "Teams by country", which the prose does not mention, and "At a glance" is used in the prose only for the No events running state — mention the block.
- design.md:496 — "a calendar by week (dates, ...)" — the dates drawn are not week ranges ("Week 3, Tue 03-16 to Fri 03-19"; "Week 8, Wed 04-28" for a Championship that runs to Sat 05-01); the reader cannot tell what the dates are — say what they are (first and last event start?) or fix the mockup.
- design.md:540 — "On a phone the match rows here are the phone match row of item 12" — they are not drawn as one (see Lens 1) — fix as there.
- design.md:545 — "as if it were Sat 2026-03-21 at 10:30 PT" — the pictures match the prose: 2 followed events, 36 others, 12 rows, the filters, the break note. No finding beyond the "Show More" and "Semis 1-1" caveats the text already gives.
- design.md:486 — "If it is older and a match was due in that time, the dot turns amber" — no picture shows the amber line; small, but it is the page's only warning state — add a cropped picture or accept.

Item 10 (Records page):

- design.md:937 — "Each board card names the board, says in one line what it measures, and shows the record holder with the value in a green box" — matches the pictures, with one oddity: Most unpredictable events shows 65.3% in a green box on its board card and in a red box on its own board — say which ships.
- design.md:976 — "On a phone each match is a phone match row (item 12), with the value and place on the left and the event name above" — see Lens 1: the picture is a different layout.
- design.md:988 — "Team boards use the look of the Teams table: number with its team icon, name, EPA in a coloured box" — the picture also has a first column headed "#" giving the place; item 13's "Which tables" (line 1240) does not list Records team boards — say whether this is the # column or the board's place.
- design.md:1006 — "![Most unpredictable events, desktop]" — matches the prose. `records-unpredictable-phone.png` exists and is not embedded; no finding.

Other items:

- design.md:180 — "Times show a dash until the schedule is posted" — in the phone picture the dash is in the Scores column and there is no time column — write "the Scores cell shows a dash until the schedule is posted, then the start time".
- design.md:1127 — "Round headings, in play order: Round 1; Round 2, lower bracket; ..." — the pictures write "Round 1 · upper bracket, loser moves to the lower bracket" and capitalise "Lower bracket"; the summary row (line 130) writes "Round 1, upper bracket" — give the headings exactly as drawn.
- design.md:1284 — "After the fix, an offseason event's pages show each team's real record" — item 15 has no picture, and the picture it points to (Chezy Champs in item 8) does not show the Record line — add one picture: an offseason event's Insights table now, with 0-0-0 in the Record column, which is enough to picture the fix.

### Implementation detail to move to the implementation overview

- design.md:200 — "Mockups: before-playoffs.html. Implementer note: matches-implementation.md, "Feature 2"." — every item ends with implementer-note pointers (16 times), and "Supporting documents" lists the same notes — keep the mockup link, move the implementer pointers to the implementation overview.
- design.md:296 — "420 pixels wide" — pixel sizes run through the document: 420 and 85% (296 to 298), 20 and 16 (628), 40 and 32 (639), 44 (705), 351 by 197 (704), 12 to 32 and 8 to 20 (702), 36 (857), 390 (875), 40 (1076), 32 (1189), 24 (1233), 6 (1264), 73 and 40 (1334 to 1337) — keep the two or three a user would notice (icon size beside the number, the square chart on a phone), move the rest.
- design.md:307 — "The text arrives with the page, so once a page has loaded its panels open instantly" — keep "panels open instantly and work without a signal"; the mechanism moves.
- design.md:1106 — "Opening the 2026 Completed event group of 339 events took 73 milliseconds on a desktop machine" — a measurement — keep "opening a long group is immediate", move the figure.
- design.md:1269 — "The mirror copies the colours once a day; a visitor's browser never contacts FRC Colors" — mechanism — keep "the chart still works when FRC Colors is down".
- design.md:1281 — "The mirror leaves offseason matches out when it counts records, so the event's own record is never filled in" — cause, not what a user sees — move.
- design.md:1313 — "The cause is not proven. The likely one is that the mirror writes these two files only for the current season." — move; item 16 needs only "which pages are slow now and how fast they will be".
- design.md:1644 — "keeping `year` (a year or `all`), `week`, `country`, `state`, `district`, `playoff` and a board's side or part in the address" — parameter names — keep "the address keeps the year and filters", move the names.
- design.md:1650 — "such as `/blog/intro#how-does-the-epa-model-work`" — move.
- design.md:1654 — "The API's `match_name` for playoff matches changes" — the owner should see that outside programs can break; keep that sentence without the field name, move "The fields for level, set and match number do not change".
- design.md:1662 — "The API's "Missing API key", "Invalid API key" and "Rate limit exceeded" messages are removed with the unused key code. They are never shown today." — nothing a user sees — move.
- design.md:1570 — "The mirror reads each event's alliances from TBA but never stores which team is in which alliance" — problems 1, 3, 5, 8, 10 and 11 are stated as internals (what is stored, a 128 KB manifest, a key inside the code) — for each, keep one sentence on what a user sees and what the owner is asked, and move the mechanism.
- design.md:1689 — "Whether TBA's expected start times lag one update cycle in the mirror; seen once." — also 1690, 1695, 1709 ("taken from a TBA code comment") and 1712 are builder's unknowns that change nothing the owner decides — move.
- design.md:1378 — "The mirror publishes one file per event ... about 70 KB ... about 3.5 MB" — the home page data choice is written in files and kilobytes; the user-visible difference is one sentence (a busy week's event rows show stage only) — consider whether this is the owner's choice at all; if it stays, lead with what the user sees and keep one figure (3.5 MB on a phone in a venue).

### Sections longer than their decision needs

- design.md:24 — "## Terms" — 90 lines and about 55 terms before the summary; the owner knows EPA, RP, SOS, TBA and FIRST, and most page terms are defined again where first used — move the Summary above Terms and cut Terms to the terms used across items (mirror, Normalized and Unitless EPA, prepared file, running event, event card, event row, phone match row, alliance chip, board, board group, # column).
- design.md:337 — "### How the text is written" and "### Three panels in full" — about 100 lines; one panel shows the voice — keep the Match panel (it answers the question the owner's users ask most), cut the other two to links, cut "How the text is written" to the three bullets that affect what a user reads (short, recurring explanations word for word, seasons differ).
- design.md:595 — "### Edge cases" (item 4) — thirteen bullets, four of which restate earlier text ("40 events at once: covered above", "Events of an earlier year never appear", "Finished events marked Ongoing", "Offseason events of the current season") — cut those four.
- design.md:984 — "The 2026 Biggest upsets board is led by Qual 74 ..." — the three example paragraphs (984, 997, 1002) read the pictures back to the reader — cut each to a caption; keep the sentence on why the top-quarter limit exists.
- design.md:1165 — "### Older seasons" — an eight-row table of formats back to 2002 — keep the first two rows and the 2019 picture, with one sentence that older formats keep TBA's names; move the table.
- design.md:1565 — "## Problems found on the way" — 50 lines, 15 items — cut to the problems the owner is asked to decide (see the next subsection) and the four In scope ones as a single sentence under the summary.
- design.md:1679 — "## What is not known" — 20 bullets — after the moves above, about six remain.
- design.md:727 — "FIRST splits teams by the county of their registered address: the line is the northern border of San Luis Obispo, Kern and San Bernardino counties. The mirror can apply the rule from TBA's team addresses." — fine as is; listed only to say it is the right length.

### Items whose section does not let him picture the result

- Item 3: the title line is not pictured (see above).
- Item 13: the first picture under the heading is the table without the # column, unlabelled (see above).
- Item 15: no picture (see above).
- Item 16: no picture; acceptable, since nothing changes but speed. State the expected load time beside the "about 30 seconds" and "about 3 seconds" it replaces, so there is a result to picture.
- Items 1, 2, 4 to 12 and 14 can each be pictured from their section, subject to the caveats above.

### Time estimates, effort sizes, priorities, build order

No time estimate and no priority list was found. Effort sizes and ordering:

- design.md:1361 — "The first three are small." — effort size — cut.
- design.md:1363 — "the last three are more work" — effort size — cut.
- design.md:1370 — "How much work the last three are; not estimated." — effort — cut.
- design.md:1482 — "The same work as the other option, because it is one drawing." — effort comparison — replace with what differs for a user, or cut.
- design.md:1413 — "the phone layout is built twice or Noteworthy stays cut off on phones" — effort as a cost — keep only "Noteworthy stays cut off on phones".
- design.md:1345 — "Fix six confusing things first, or explain them" — "first" sets a build order — retitle "Fix six confusing things, or explain them".
- design.md:1466 — "Item 14 waits for the answer." — sequencing; acceptable as a consequence of the option, listed for completeness.

### Sentences that read as machine-written filler

- design.md:261 — "One pattern answers these where they come up." — replace with "The help button answers them on the page where they come up."
- design.md:804 — "That is the "why did EPA fall after a win" question, answered where it arises." — replace with "This is the case users ask about: EPA falling after a win."
- design.md:608 — "**40 events at once**: covered above." — a bullet that says nothing — cut.
- design.md:1322 — "Where a section above had to show one option to be drawn, it shows the recommended one and says so." — replace with "The pictures above show the recommended option of each."
- design.md:348 — "Honest about limits: it says where a number is an estimate" — replace the label with "Limits stated:".
- design.md:1410 — "One place and one look for every record, and the phone layout is built once." — replace with "Every record is in one place and looks the same."

### Choices lacking a required part

Required parts: what the thing is, what the site does now with figures, each option, what
each costs and what a user sees under it, a recommendation, what is not known.

- design.md:1437 — "### How the Teams page gets its team icons (item 5)" — no "Today" part (the Teams page has no icons and downloads 630 KB; the figure is buried in an option) — add it.
- design.md:1457 — "### Using FRC Colors' data (item 14)" — no "Today" part, no cost for going ahead (what happens if the author objects after launch), and no statement of what a user sees while item 14 waits under the second option — add all three.
- design.md:1495 — "### The FIRST quick link at offseason events (item 9)" — no "Under the other option" line, and the recommendation is hedged as "the implementer's" — add the line and state the recommendation plainly.
- design.md:1535 — "### How firm the "staying" statement is (item 2)" — no "Today" part (what the site says now about its future), no "Not known" part, and no cost given for "As written" or "No statement" beyond one sentence — add them.
- design.md:1549 — "### NorCal and SoCal before 2026 (item 7)" — no "Today" part and no "Not known" part (line 1706 holds one that belongs here: whether FIRST's rule is unchanged for 2027) — add them.
- design.md:1345 — "### Fix six confusing things first, or explain them (item 3)" — the cost of each option is given only as effort ("small", "more work"); what a user sees is in the table — replace the effort words with nothing; the table carries the choice.
- design.md:1399 — "### The Noteworthy tab: move it to Records, or keep both (item 10)" — "Today" has no figures (how many boards, how they load on a phone); minor — add "six boards, cut off on a phone".
- design.md:1567 — ""Candidate" means you may add it or leave it." — eight Candidate problems (2, 4, 5, 6, 8, 9, 10, 11) are choices for the owner given in two or three lines each, with no options, no cost and no recommendation — either move each into "Choices for the owner" with the required parts, or state that none is proposed for this round and move the list to the implementation overview.
- design.md:1320 — "## Choices for the owner" — the twelve choices run in the order items 3, 3, 4, 10, 10, 5, 14, 12, 9, 2, 2, 7, which matches nothing else on the page and can be read as a ranking — order them by item number.
