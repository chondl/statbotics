# Second review as the reader: Community round 1 design

Reviewed Tue 2026-12-08 (Pacific). Main document:
[2026-12-07-community-round-1-design.md](../../2026-12-07-community-round-1-design.md),
2,201 lines, read once from top to bottom as the owner. The
[implementation overview](../implementation-overview.md) and the notes were opened only
where the main document points, and three times to check a fact the main document leaves
out. 48 of the 79 embedded images were opened, including all 37 `final-*` images. The first
review is [review-reader.md](review-reader.md).

In the findings, `design.md` means the main document. Each finding is marked **must fix**
(it would mislead a decision or leave one undecidable) or **should fix**.

Count: 5 must fix, 54 should fix.

## The five findings that matter most

1. **Filtered Records boards are said to cost "a second or two"; item 16 says the same kind
   of request takes 30 to 75 seconds during events.** (must fix, Lens 1)
2. **The page never says whether an open home page keeps the five-minute refresh going.**
   Without that, the amber "No new results for 47 min" line may be the normal state of
   item 4 during an event. (must fix, Fit: missing facts)
3. **The past-season reprocess, which five items depend on, has no stated run length.** It
   pauses the refresh for "about 24 runs"; how long each pause lasts is not given and not
   listed as unknown. (must fix, Fit: missing facts)
4. **Item 12 changes three values outside programs read, while choice 2 promises app
   authors notice before any field changes.** The page does not say whether the API page
   announces these changes, and offers no option. (must fix, Fit: missing facts)
5. **The document grew from 1,728 to 2,201 lines.** Five closing sections (about 130 lines)
   restate the items or record how the draft was corrected. The ten cuts are listed at the
   end. (should fix, Lens 4)

## Findings of the first review: resolved or not

Resolved: finished-page pictures now exist for items 1, 3 to 6, 8, 10 to 12 and 15; every
picture has a visible caption and every picture of the site as it is today is labelled
"Today"; the 292, 122, 3,666 against 3,729, 190 of 224 and 134 offseason figures are
explained; "running event", "being played" and "Ongoing" are each defined; the colour of
the win prediction cell on a team page is stated; clock times in the text are 12-hour;
every choice has its parts and the choices run in item order; role names ("the
implementer", "the help designer") are gone; the "small" and "more work" effort words are
gone; the YouTube playlist and the in-scope fixes are in the Summary.

Not resolved, each repeated as a finding below:

- The length (first review, finding 5). The document is longer.
- ">99%" for Win Event against "100%" for match predictions, with no sentence saying the
  two differ on purpose.
- Whether an open home page counts as "a page of an event being played" for the refresh.
- The match page help panel picture still shows a draft paragraph; the caption now admits
  it instead of the picture being retaken.
- "Phone match row" still has one drawing that departs from its definition (the home
  page's playoff rows have no alliance chips), and one picture that predates it.
- "7,600 pixels" still has no figure for what the page becomes.
- Build notes pointers still end every item.
- "What is not known" still restates each item's own unknowns.
- The "Older seasons" table of item 12 is still in the body.

## Lens 1: the set agrees with itself

Statements another part contradicts:

- **must fix** — design.md:1124 — "A filtered board (a week or region chosen) loads from the server, as filtered Noteworthy boards do today, so it takes a second or two longer than the default view" — design.md:1539 says asking the server takes "30 to 75 seconds when it is busy refreshing, which is most of the time while an event of the live seasons is being played", and the records note confirms a filtered board is one live server request — state the real wait during an event, and either accept it in a sentence the owner approves or say which filters get prepared files.
- **must fix** — design.md:947 — "an offseason event with no FIRST code" — the yellow band in `matches-event-links-proposed-desktop.png` describes the same case as "Offseason event with no page on FIRST's site (2026 Chezy Champs): the FIRST link is left out", which is neither option of choice 8 (the recommended option keeps 3 links that lead to FIRST's not-found page) — correct the band, and say whether Chezy Champs has no code or a dead one.
- should fix — design.md:41 — "appear within about five minutes of The Blue Alliance posting them" — design.md:259 adds "while anyone has the event's page open, and within the hour otherwise" — put the condition in the Summary row.
- should fix — design.md:194 — "Win Event reads ">99%" and "<1%" at the ends" — the win prediction cell on the same pages reads "100%" (`final-team-254-desktop.png`, and the help text at design.md:431 explains "100% means 99.5% or more") — say in one sentence that the two differ on purpose, or use one rule.
- should fix — design.md:2001 — "such as 8-1-0 at rank 4 above 6-1-0 at rank 3" — rank 4 is below rank 3; `final-isios-today-desktop.png` shows 1574 at rank 4 under 2630 at rank 3 — write "8-1-0 at rank 4, below 6-1-0 at rank 3".
- should fix — design.md:1076 — "Its first column is the board's place, not the # column" — `final-records-luck-desktop.png` heads that column "#", the same heading as the # column — head it "Place" in the mockup, or say the heading is shared.
- should fix — design.md:1263 — "the alliance chip (playoffs only)" — in `final-home-busy-desktop.png` and its phone picture the Buckeye Regional card's Playoff Match 1 to 4 rows have no alliance chips — add the chips or say the home page leaves them out.
- should fix — design.md:1232 — "Round 1 · upper bracket, loser moves to the lower bracket" — the other seven headings are written "Round 2 · Lower bracket · loser is eliminated" (capital, second dot), and the match page writes "Round 1 · upper bracket" with no stake — give Round 1 the same form as the rest.
- should fix — design.md:1441 — "A line under the checkbox credits the source" — `final-teams-bubble-desktop.png` (checkbox ticked) has no credit line; `icons-event-bubble-off-desktop.png` (cleared) has it — say the line shows only while the checkbox is cleared, if that is the design.

Figures that differ:

- should fix — design.md:632 — "all 361 events of 2026 and 227 of 2027 carry one at TBA" — the home page and Events pictures count 224 events for 2027 (design.md:582, 1153), and the 2026 Events page sums to 340 (design.md:1160) — say in a clause why the mirror's counts are lower than TBA's.
- should fix — design.md:1202 — "how long 150 cards take to draw" — design.md:1194 gives the busy Saturday as "138 cards" — use one figure.

One thing under two names, or one name for two things:

- should fix — design.md:55 — "Offseason records" — "records" names both win-loss records (items 15, 4, 8) and the Records page's record boards (item 10); the Summary row and the heading "15. Records at offseason events" can be read as boards — write "Win-loss records at offseason events" in both.
- should fix — design.md:48 — "Rating change per match" — four Summary rows name their item differently from its heading: row 2 ("/apikey says no key is required" against "The API page says no key is required"), row 8 (against "EPA Change for each match"), row 15, row 16 ("Missing prepared files for past years" against "Prepared files for past years") — use the heading in the row.
- should fix — design.md:1099 — "with an overview first ... the overview shows every record" — the defined name is "All records view" — use it.
- should fix — design.md:89 — "the daily sweep and the daily team refresh" — design.md:92 and 700 call it "the nightly sweep", and "refresh" is the defined term for a different thing — pick "nightly sweep", define it in Terms, and rename "daily team refresh".
- should fix — design.md:1644 — "any failed health line" — the same thing is "a health field" (1623), "health fields" (1660) and "health check" (2018) — one name.
- should fix — design.md:1658 — "The deploy check ... every ship ... the deploy has already rolled" — "ship" and "deploy" alternate through item 17 — one word.

## Lens 2: nothing is assumed beyond the declared prerequisites

- should fix — design.md:512 — "from the rollover" — "rollover" is used on eight lines (among them 512, 615, 1535, 1585, 1597, 1627, 2056) and never defined; "the window close" (1621, 2050, 2054) is explained only inside the definition of "live seasons" at line 84 — add both to Terms: the day in October the site's current season becomes the next year, and the day the previous season stops refreshing.
- should fix — design.md:102 — "about 100 bucket reads" — "bucket" (also 1620, "a stand-in bucket") is not defined — write "reads of the prepared files' storage" or drop the count.
- should fix — design.md:1668 — "the daily list, the count and the slow-request alert" — stand-ins for "declared list of prepared files" and "fallback count" — use the names.
- should fix — design.md:92 — "once a week without the "changed?" shortcut" — a builder's phrase with no explanation — write "and once a week a full fetch of every event" as line 700 does.
- should fix — design.md:2173 — "(2026isios, Tue 12-08 00:35)" — an event code where the rest of the page says "FIRST Israel Off Season" — use the name.

Lens 2 otherwise passes: Top 8 EPA, season picture, site index, stand-in scale, the two API
field changes, Match 13 and the four cache rules are now given on the page.

## Lens 3: the facts that matter, in prose

- should fix — design.md:1910 — "254's 2026 season page is about 7,600 pixels of that" — a figure with no comparison; the reader cannot tell whether the phone match row makes the page longer — give the length under the recommended option or cut the figure.
- should fix — design.md:1561 — "Until every season is reprocessed, past seasons are stored in two forms. Queries across seasons, such as the All time boards, must read both; the build checks that they do" — a builder's fact that supports no decision here — move to the overview's Rollout section, which already holds it.
- should fix — design.md:629 — "The file is served at a fixed address with a one-minute cache, so reading it each minute does not also cost the 128 KB site index that other pages fetch" — mechanism; the 13 KB figure in the line before is the fact — move.
- should fix — design.md:1202 — "(estimated well under a second)" — an estimate with nothing behind it, beside "Not known" — cut the parenthesis.

## Lens 4: each thing explained once

The set has one main document and its Summary table is the map. The findings are repeats
inside the main document; each is one of the ten cuts at the end.

- should fix — design.md:2167 — "## What is not known" — all twelve bullets restate an item's or a choice's own "Not known" (lines 265, 268, 484, 636, 772, 987, 1135, 1367, 1516, 1677, 1841, 1987, 2006) — cut the section.
- should fix — design.md:2031 — "1. Alliance numbers are never saved. ... Fixed by items 1 and 12." — problems 1 to 13 each say only "Fixed by item N", and each is stated in that item; seven of them are listed a third time at design.md:1607 — keep problems 14 to 21, which are the ones outside the round.
- should fix — design.md:2139 — "## Differences from the site as built" — about twenty of its lines restate the items (the tab rename at 1213 and 1250, the Alliances tab at 182, the Events page at 1155, `/apikey` at 289, the Records link at 1008, the quick links at 939, the home page picture at 505, the bubble chart at 734 and 1453, the arrows at 1254) — keep it as the list of names that change, one line each.
- should fix — design.md:81 — "## What this round adds to run" — the operating cost of each item is given three times: the Summary column, this table, and each item's "What it takes to run, and risks" (for example the avatar fetch at 45, 92 and 699; FRC Colors at 54, 94 and 1466) — make this table the owner and leave each item its risks and unknowns.
- should fix — design.md:17 — "## Settled decisions" — every bullet is stated again in its item (659, 512, item 15, 289, 944, 240) — see cut 6.

## Fit to the reader

### Decisions the page does not give the facts for

- **must fix** — design.md:111 — "at most every five minutes while someone has a page of an event being played open" — item 4 (product, engineering): the page does not say whether an open home page counts. If it does not, the home page's data is up to an hour old during an event and the Updated line (design.md:507) is amber for most of each hour; if it does, the home page becomes what drives the refresh in a competition week. The home page note says the page sends one request per load — state on the page which it is, and what a home page left open for an hour shows.
- **must fix** — design.md:89 — "about 24 runs, one season each. Each run pauses the hourly refresh, the daily sweep and the daily team refresh while it runs" — items 5, 9, 12, 15 and 16 (engineering): how long one run pauses the refresh is not given, nor how many requests the 2017 to 2024 runs make of TBA, and neither is listed as unknown; "A run during an event delays that event's results until it ends" cannot be weighed without it — give the measured length of one run, or say it is not known and how it will be learned.
- **must fix** — design.md:1359 — "a program that parses the old form breaks" — item 12 (product): three API values change (match names, the alliance field, the event status string), choice 2 (design.md:1716) promises that the API page "will say so first if an address or field has to change", and the page does not say whether the API page announces these changes, how many outside programs read the mirror's API, or what keeping the old names in the API would cost — add a choice, or one paragraph in item 2 stating that the API page lists the three changes.
- should fix — design.md:415 — "approving this item approves it" — item 3 (UX): 20 of the 43 panels (the home page, the All records view and 18 boards) are not written, so approving item 3 approves text nobody has read — say who approves that text and when, or take those panels out of the approval.
- should fix — design.md:1063 — "A match board keeps today's Noteworthy table on a computer" — item 10 (UX): on a computer each row names its event by code ("2026micmp1 Quals 74") while the phone layout gives the event's name; the page does not say this is kept from today or ask — say so, or name the event.
- should fix — design.md:2055 — "A previous season's event being played is missing from the Events and Matches pages" — problems 14 to 21 each carry a recommendation with no statement of what the fix would change for a user or cost to run; problem 16 touches the settled decision that an event being played keeps its live link in any season — for problem 16 at least, say what a user would see if it were fixed.

### Build detail still in the main document

- should fix — design.md:2110 — "## New entities and identifiers" — 24 rows of addresses, parameter names (`year`, `week`, `side`, `part`, `rp1`), tab anchors, prepared file kinds and stored fields — the overview's section of the same name holds the builder's table; keep on this page only the three facts the owner decides on: the new addresses are permanent, the API values of item 12 change, the CSV gains a column.
- should fix — design.md:274 — "Build notes: [alliances before the first playoff match](...)" — a Build notes line and a Mockups block end each of 17 items; the Supporting documents table and the overview list the same files — keep one mockup link per item, drop Build notes.
- should fix — design.md:1618 — "*Adds*: one shared list and a health field on the server's status page" — item 17's six changes each carry "Runs" and "Adds" lines (a counter reset at each deploy, a stand-in bucket, "the current season is a fixed value read throughout the code") — keep Checks, You see, Would have caught and Risk; move the rest to silent-degradation.md.
- should fix — design.md:758 — "351 by 197 pixels" — pixel sizes remain at 592 (400), 1261 (768), 1418 (24), 1453 (10, 12, 6), 1738 (73, 40) — keep the two a user would notice (the square phone chart, the help button's width in choice 3).
- should fix — design.md:94 — "An answer with under 2,000 teams or a malformed colour is ignored" — stated again at 1467 — keep "a bad answer from FRC Colors is ignored" once.

### Pictures

Every "today" picture is labelled "Today". Sixteen captions carry a "Not drawn here" list
(lines 179, 204, 214, 221, 320, 672, 749, 795, 911, 956, 1290, 1304, 1312, 1334, 1403,
1447); each says exactly what is missing, which is acceptable. The findings:

- should fix — design.md:392 — "These pictures predate the finished pages: the match title still reads "Qual 25" in today's form, the header lacks Records, and the Summary paragraph is an earlier draft" — the only desktop picture of an open help panel shows text that will not ship — retake both from the finished match page mockup.
- should fix — design.md:566 — "This picture predates the finished pages: its match rows are an earlier drawing" — `home-busy-expanded-phone.png` also writes times in 24-hour form ("Break until about 11:30"), which the caption does not mention and design.md:620 rules out — retake.
- should fix — design.md:193 — "Proposed, finished page: the Alliances tab on Sun 04-12 after selection" — `final-event-alliances-desktop.png` shows "0" under Pick 3 EPA for every alliance with no third pick, which reads as an EPA of zero — draw a dash, as the Record column does.
- should fix — design.md:1499 — "Proposed, finished page, the same moment: real records, Ranking Score and RPs" — in `final-isios-proposed-desktop.png` the RPs column is cut off at the right edge (choice 13), so the desktop picture does not show one of the three things item 15 fixes — say so in the caption, as item 5's caption does.
- should fix — design.md:1447 — "Not drawn here: the title line and help button, the quick links, the "Playoff Matches" tab name and, on the phone, the square chart of item 6" — no picture shows an event bubble chart as it ships, with icons or with colours; the reader must add four or five things to two pictures — add one finished picture of the event bubble chart, or accept.
- should fix — design.md:860 — "Over the table one line gives the team's EPA when the event started and ended" — on a computer the line is in the event block to the left of the table (`final-team-254-desktop.png`); only on a phone is it over the table — write "In the event block".

### Effort words, estimates, priorities, ordering

No time estimate and no priority list was found.

- should fix — design.md:1615 — "Ordered by risk, riskiest first" — the six changes of item 17 are ranked, with "Risk: highest" and "Risk: low"; the owner did not ask for an order — say in the same sentence that the order is not a build order, or list them unranked with each risk stated.
- should fix — design.md:1894 — "Build it now (recommended)" — "now" (also in the list at line 73) implies a later round — name the option "Include All time".
- should fix — design.md:2062 — "Recommended: fix with the next phone work" — also "move photos to the mirror later" (2069) and "until worked on" (1771): sequencing words — write "Recommended: not in this round".

### Sentences that read as machine-written

- should fix — design.md:1771 — "the other three are explained honestly until worked on" — replace with "the help text explains the other three".
- should fix — design.md:1818 — "The season picture: the only way to keep sorting free of flicker and a 100-row page to one request." — replace with "The season picture: icons do not flicker after a sort, and a 100-row page makes one request."
- should fix — design.md:1605 — "Nothing pushes." — replace with "Nothing tells anyone."
- should fix — design.md:474 — "Five things the help text explains rather than hides: see choice 4." — replace with "Five confusing things on the site: see choice 4."
- should fix — design.md:1563 — "Item 17's checks are what keeps this from recurring." — replace with "Item 17's checks report it if it happens again."

### History and rejected options in the body

- should fix — design.md:2075 — "## Adversarial review (folded in)" — a 21-row table of what the draft got wrong and how it was corrected, then "Confirmed true by the reviews" — this is history; cut (cut 1 below).
- should fix — design.md:1667 — "Not proposed: a scheduled browser check of pages ..., a scheduled comparison with TBA, a slower test tier, a browser beacon, a dashboard" — rejected options in the body — move to silent-degradation.md.
- should fix — design.md:19 — "You made these after writing the list." — also "items 13 to 16 are the ones you added after it" (line 9): history of the design work — cut.

### The ten passages to cut or shorten at least cost

1. design.md:2075 to 2108, "Adversarial review (folded in)", 34 lines. Cut whole. The
   reviews are linked from Supporting documents and cited in the overview.
2. design.md:2167 to 2186, "What is not known", 20 lines. Cut whole. Every bullet is in an
   item's or a choice's "Not known".
3. design.md:2110 to 2137, "New entities and identifiers", 28 lines. Cut to three
   sentences. The builder's table is in the overview, "New entities and identifiers".
4. design.md:2031 to 2048, problems 1 to 13, 18 lines. Cut. Each is in its item; line 37
   already says approving an item approves its fixes. Cut the repeat list at 1607 to 1611.
5. design.md:17 to 33, "Settled decisions", 17 lines. Cut to nothing, or to one line
   naming the eight decisions with item numbers. Each is stated in its item.
6. design.md:2139 to 2165, "Differences from the site as built", 27 lines. Shorten to the
   renamed labels (about eight lines). The behaviour changes are in the items.
7. The Mockups and Build notes blocks at the end of items 1 to 17 (for example 271 to 274,
   1371 to 1375), about 55 lines. Keep one mockup link per item. The rest is in Supporting
   documents and the overview's "Items" section.
8. design.md:1613 to 1669, item 17 "Proposed changes", 57 lines. Shorten to a table of six
   rows: the change, what you see, what it would have caught, its risk. "Runs", "Adds" and
   "Not proposed" are in silent-degradation.md, "What to change".
9. design.md:1315 to 1328, the "Older seasons" table of item 12, 14 lines. Keep the
   sentence above it and the 2019 picture; move the table to matches.md.
10. The "What it takes to run" bullets that repeat the table at 81 to 104: item 5 (699 to
    709), item 7 (832 to 841), item 14 (1466 to 1469), item 16 (1557 to 1560), about 30
    lines. Keep each item's risks and unknowns; the table owns the operating cost.

Together these remove about 290 lines and no fact the owner decides on.
