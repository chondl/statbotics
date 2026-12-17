# Review 2 of the server-on-Cloudflare design

Reviewed Wed 2026-12-16 (Pacific):
[the server-on-Cloudflare design](2026-12-16-server-on-cloudflare-design.md), read once
top to bottom as its reader: the owner, who approves the design and makes its seven
choices from the page alone and was not present at the measurements. The four lenses were
applied, then the three extra checks (numbers, the seven choices, one name per thing).
The document was not edited. Line numbers are the document's; `D` stands for
`docs/superpowers/specs/2026-12-16-server-on-cloudflare-design.md`.

Severity: **High** would mislead the approval or a choice; **Medium** stops the reader or
leaves a decision without a fact; **Low** is a small disagreement.

Counts: 3 High, 19 Medium, 22 Low.

All six linked files exist, and every in-page anchor matches a heading.

## Arithmetic that was redone and holds

So that the findings below are read against what is sound:

- Calendar: 48 + 80 + 237 = 365 days; 2 × 24 = 48 and 7 × 11 = 77 (about 80) match days.
- Container: 14 × $0.076 = $1.06; 14 × $0.148 = $2.07; 24 × $0.148 = $3.55; 08:00 Eastern
  to 19:00 Pacific is 14 hours.
- Choice 1's writes: $18 + $35 = $53 and $76 + $122 = $198.
- Yearly average: (3 × 6 + 7 × 18 + 2 × 58) / 12 = $21.67 and
  (3 × 16 + 7 × 37 + 2 × 163) / 12 = $52.75, so $22 to $53; $53 is $3 over $50.
- Competition month: 5.35 + 24 × 1.06 + 53 / 2 = $57.29 and
  5.35 + 8 + 24 × 2.07 + 198 / 2 = $162.03 (with up to $2 for other days), so $58 to $163.
- Lateness, designed: 30 + 0 + 30 + 5 + 0 + 8 = 73 s (about 1.25 min);
  60 + 51 + 51 + 10 + 0 + 15 = 187 s (about 3 min). As of Wed 12-16:
  150 + 30 + 0 to 30 = 180 to 210 s (about 3.5 min at the top);
  300 + 51 + 60 + 60 = 471 s (about 8 min); with 280 s more, 751 s (12.5 min, given as 13).
- Choice 2: reload only on the designed pipeline, 60 + 51 + 51 + 10 + 60 = 232 s (about
  4 min); announced, typical 30 + 30 + 5 + 1.5 = 66.5 s (1.1 min).
- Requests: 331,606 + 251,865 = 583,471, 89.7% of 650,293; 7.68 and 5.83 a minute over
  43,200 minutes; 600 / 50 = 12; 20,000 × 4 × 600 = 48 million; 48 × $0.30 = $14.40;
  20,000 / 15 = 1,333 a second; 4 × 75 ms = 0.3 s.
- Others: 768 + 790 + 1,535 = 3,093; 17 + 1 + 2 = 20; 47 / 165 = 28.5%; $0.35 for 1.75 GB.

## Lens 1: the set agrees with itself

### High

- D:316 — "A partial run already under way | 0 | 280 s behind a full run | 0 | 51 s" —
  the as-of-Wed-12-16 worst case counts a full run and the designed worst case does not,
  although the design keeps full runs in the same single container, and a deploy "stops a
  run in progress" (D:202); the Summary's "3 min worst" against "8 to 13 min worst" (D:32)
  therefore compares unlike cases — say whether a partial run waits behind a full run
  under the design and when full runs happen; if it waits, add the designed
  behind-a-full-run worst case (and the restart after a deploy) to the table, the Summary,
  the watcher table (D:179) and choice 2 (D:465).
- D:357 — "$18 to $76 a season at $1 per million rows" and D:358 "$35 to $122 a season at
  $4.50 per million files" — neither range follows from the parts stated at D:365-372:
  the high end of rows is 17,400 × 1,140 + 2,600 × 20,000 = 71.8 million rows, $72 not
  $76; the low end is 2,500 × 1,140 + 360 × 20,000 = 10.1 million, $10 not $18; files are
  20,000 × 960 × $4.50 = $86 not $122, and 2,860 × 960 × $4.50 = $12 not $35. These
  ranges carry choice 1 ($53 to $198), choice 4 and the competition month — state what a
  five-minute publish that covers several matches changes (rows and files), and how many
  files a week-1 match changes, so each end can be recomputed, or correct the ranges.
- D:382 — "the competition season | 2 | $58 to $163" and D:34 "$58 to $163 in each of the
  two competition months" — the figure is half a season's writes in each month, but by
  the page's own figures week 1 alone is 52 of the 71.8 million rows at the high end
  (2,600 × 20,000), so the first month costs far more than the second and neither is
  "$58 to $163" — give the two months separately, or call the figure the average of the
  two months and state the dearest month.

### Medium

- D:34 — "$20.60 at Google, flat" against "$6 to $16 … $22 to $53" — the designed figures
  include the $5 Workers Paid plan and the as-of-Wed-12-16 figure leaves it out (D:385-387
  says it is paid "beside it") — compare on one basis: $25.60 as of Wed 12-16, or the
  designed figures without the plan.
- D:39 — "meets it at the low and middle of its ranges" against D:367 "The design sits
  between, nearer the high end" — the budget sentence leans on the middle while the cost
  section places the design near the top of the write ranges, and no expected yearly
  figure is given — state one expected yearly average with its assumptions and judge the
  budget against that.
- D:70 — "about 4.5 min" (270 s) for a full run, D:95 "full runs of 479 and 503 s", D:316
  "280 s behind a full run", D:31 "up to 503 s during a full run" — a full run has three
  lengths on the page — give one figure, or say what differs between the measurements
  (one season against several, with and without API load).
- D:134 — "33 at once needed 15.7 s" against D:94 "the last waited 39 s" and D:235
  "15 to 39 s in a burst" — the same burst of 33 bulk pages has two as-built durations
  with no word on what differs — say what the 15.7 s measures (encoding time alone, or a
  different run) or use one figure.
- D:243 — "about 75 ms for a bulk page of matches, and took 1.2 to 2.1 s for the 33" —
  33 × 75 ms is 2.5 s, more than the measured 1.2 to 2.1 s, so either the 75 ms or the
  burst is not of bulk pages of matches; the 0.3 s wait under the cap (D:30, D:245, D:562)
  is built on the 75 ms — reconcile the two and recompute the wait if 75 ms changes.
- D:31 — "a publish slowed one test read in five to 1.4 s" — the section says one run in
  five, in which a lookup took 1.4 s and a bulk page 4.0 s (D:254-255); the Summary names
  the smaller figure and turns a run into a read — write "in one test run of five a lookup
  took 1.4 s and a bulk page 4.0 s".
- D:190 — "about 30 addresses" purged at a publish against D:370 "about 960 prepared
  files" changed by a scored match — the page does not say what happens to the edge
  copies of the other 930 or so replaced files, while D:304 says an edge copy "lasts until
  the publish that replaces it" — say which files are purged, how long the edge copies of
  the rest last and how late their readers are.
- D:381 — "offseason events | 7 | $18 to $37" — the parts give 5.35 + 11 × 1.06 = $17.01
  at the low end and 5.35 + 8 + 11 × 2.07 + 2 = $38.12 at the high end; the low is rounded
  up a dollar and the high is a dollar under its parts — recompute with one rounding rule
  (the no-events row, $5.35 given as $6, has the same upward rounding).
- D:396 — "a match changes about 30 to 100 rows, not 1,140" — with the 820 team rows gone
  (D:369-370) 320 rows remain, not 30 to 100 — say which other rows stop changing, or
  correct the figure.

### Low

- D:508 — "$110 to $450" — six times $18 to $76 is $108 to $456; the low end is rounded
  up and the high end down — write "$108 to $456" or "about $110 to $460".
- D:507 — "about 6 per changed row in a season's cost; 9.7 in the test" — two ratios with
  no reason why the cost uses the smaller; at 9.7 the range is $175 to $737 and "six
  times as much" (D:516) becomes ten — say why 6 holds over a season.
- D:465 — "about 1.1 and 2.8 min" — the announced worst case sums to 60 + 51 + 51 + 10 + 2
  = 174 s, 2.9 min — write 2.9.
- D:33 — "54 to 66 ms more when it does not" — the table's ranges (D:297-298) differ by 54
  at the low ends and 60 at the high ends; 66 cannot be checked from the page — give the
  per-file differences' range as such, or 54 to 60.
- D:33 — "A prepared file of a live event" — the measurement (D:291-293) spans the index,
  a file of a live season, a home page file and a settled event's file, none of them a
  live event's file — label the row "a prepared file".
- D:394 — "A quarter of the teams' rows" — 820 of 3,835 is 21% — write "a fifth" or give
  the figure.
- D:360 — "purges are free" against D:192 "its documentation states no price for a purge"
  and "the zone is believed to be on" the Free plan, while D:567 asserts "on the Free zone
  plan" — a belief in one place is a fact in two others — state the plan once as checked
  or as believed, and the purge price the same way everywhere.
- D:627 — "the two slow first requests after hours without a request" — one of the two
  followed 3.5 idle minutes (D:249) — write "after an idle period".
- D:424 — "data changes every few seconds across up to 38 events" — the high end of the
  cost section is about 20,000 scored matches over 48 match days of 14 hours, one every
  two minutes on average — give the busiest day's rate or drop "every few seconds".

## Lens 2: nothing is assumed beyond the page

### Medium

- D:365 — "about 2,500 publishes in weeks 2 to 8 and 360 in week 1" — "week 1" and "weeks
  2 to 8" are never defined against the competition season of Tue 03-03 to Sat 05-02
  (nearly nine weeks), and 2,860 five-minute publishes is 60 a match day, five hours of
  the fourteen awake hours, with no word on why — define the weeks and say what the count
  assumes (publishes only in five-minute spans that hold a scored match, if that is it).
- D:177-181 — "Matches are being played at a live event | every minute" — the page never
  says how the watcher knows matches are being played; "by the calendar" (D:172) and the
  14 awake hours of 08:00 Eastern to 19:00 Pacific (D:362) leave out events whose matches
  fall outside those hours (events outside North America), for both lateness and
  container cost — state the rule the watcher uses and what it costs for such events.

### Low

- D:16-23 — "the four causes of the stalls", "the static-files rule", "TBA", "publishes" —
  the Summary uses terms that Terms defines only after it (D:59-84) — move Terms above
  the Summary's table or gloss each at first use.
- D:480 — "The page design holds a decided rule: no numbers change after a page appears"
  — the rule has no link and no place named, though choice 3 amends it — link to where the
  rule is written (D:639 says it is in the root `CLAUDE.md`).
- D:1, D:83-84, D:650 — "the mirror", "the fork", "upstream Statbotics", "the failure
  check", "the allowed-fallbacks list and its two guards", "route family" — used without a
  definition; the owner knows them, a later reader of the approved design may not — add
  one sentence each to Terms, or links.

## Lens 3: the facts that matter, in prose

### Medium

- D:142-143 — "A cached answer is used until the next publish and never after it, so the
  cache adds no lateness" — no fact says how (a purge of every cached answer, or a
  version in the cache key), what it costs, or what becomes of an answer cached during a
  publish's writes, which under choice 4's "rows change in place" may hold rows of two
  publishes and would then be served until the next publish — add the mechanism in one
  sentence and say how an answer cached during the writes is kept out.
- D:251-252 — "As built the API is seldom idle: one client asks every 15 seconds" — the
  fact does not carry to the design: that client's repeated request is answered from the
  cache (D:153) and does not reach the row store, so the row store can sit idle, and one
  slow start followed only 3.5 idle minutes — say how often the row store is expected to
  be idle under the design and what a client sees then (6.8 to 8.2 s against a 2 s
  target), or list it as a risk with its test.
- D:318 — "5 s | 10 s, estimated" for the publish's writes and purge — the 5 s is the
  measured time to write 40,000 rows (D:188), while a publish after week 1 writes 1,140
  rows and 960 files, whose writing was not measured (D:622-623) — say what the 5 s
  stands for at this publish size and mark the typical figure as estimated too.

### Low

- D:516-517 — "the ratings of two publishes a minute apart differ in their decimals" — no
  figure backs it, and the page elsewhere says ranks change at every match for a fifth of
  the teams (D:394) — give the measured difference or drop the clause.
- D:558-559 — "16 with one", "6,000 with one" — the keyed figures have no backing, where
  the unkeyed ones rest on the heaviest pattern seen — add one sentence on why sixteen
  and six thousand.

## Lens 4: each thing explained once

Lens 4: pass, with one note. The set is one main document, so there is no document map
and no second owner to conflict with. Within the page the lateness figures (Summary,
watcher table, lateness table, choice 2), the cap's 0.3 s (Summary, limits, choice 6) and
the write ranges (cost table, choices 1 and 4) recur as headline figures with links to
their owning section, which the lens allows.

## Check: the seven choices, each from its own section

Checked for each: what it is, what happens as of Wed 12-16 with figures, each option, its
cost and what a user sees, a recommendation, what is not known.

### Medium

- D:422-454 (choice 1) — "What it saves is the write cost, estimated at up to $198 a
  season" — the saving is not net: the serving container is awake 24 hours "on every day
  an event is live" at up to $3.55 a day against 14 hours on match days, the number of
  days on which an event is live is nowhere given (only 128 match days), and the crowd
  row adds $14.40 a day; with the included 50 million written rows a month not subtracted
  (D:373-374) the write cost itself may be lower — give each option's cost for a year
  (container, writes, requests) in the table, with the count of days on which an event is
  live.
- D:456-476 (choice 2) — "about 1,300 requests a second from one address, which
  Cloudflare's protections may challenge; tested before a championship" — the recommended
  option rests on a test not yet run, and the section does not say what a reader sees if
  the protections do challenge (D:329 says a challenge breaks the request) or what the
  fallback choice is then — add what the reader sees on a challenge and what is done if
  the test fails (a longer interval, a setting, or the announced publish).
- D:478-497 (choice 3) — "Recommendation: both, by what moves" — the recommended option is
  not a column of the table, so its row values (a score appears in place, the rankings
  wait behind the notice) must be assembled by the reader, and the table does not say
  what "in place" does to a reader's sort or scroll position — add a fourth column for
  the recommended mix.

### Low

- D:549-575 (choice 6) — the section opens with "As of Wed 12-16" and has no "What it is"
  paragraph, unlike the other six; D:563 says a venue's API clients "share one cap of 4",
  while D:150-151 identifies a client by address together with user agent, so only
  clients with the same user agent share it — add the opening sentence and make the venue
  row agree with the identity rule.
- D:577-595 (choice 7) — "Recommendation: the GitHub workflow." — the reason given is how
  a failure reports, not why this option wins over the one "used for the measurements"
  that "depends on nothing outside Cloudflare" — state the deciding reason (the table's
  fragility row, if that is it).

Choices 4 and 5 are complete as they stand, apart from the figures found above (D:507,
D:508, D:516).

## Check: one name per thing

### Medium

- D:17 — "a rebuild, a deploy, a table reload and another client's burst" — "rebuild" is a
  second name for a run (Terms defines "run", "partial run" and "full run", D:68-70), and
  the four causes are named differently from the table that owns them (D:92-97) — use
  "a run" and the table's four names.
- D:357-358, D:447-450, D:507 — "a season" ("$18 to $76 a season", "up to $198 a season",
  "in a season's cost") — Terms gives "season" to one year's data and "competition
  season" to the weeks of official events (D:76-77); here "season" means the competition
  season — write "a competition season" in each.

### Low

- D:36 "The budget this is held to" (money) and D:156 "A budget of requests per minute" —
  one word for two things — name the second "request allowance" or the first "the cost
  limit".
- D:174 "TBA's score notices" and D:487 "By a notice" (a line on the page) — one word for
  two things — call the first by its own name (TBA's webhooks, defined once).
- D:105 "Two user agents", D:551-552 "the two heaviest user agents" against "client"
  (D:81) — the page slides between user agent and client for the same consumers — say
  once that these two user agents are treated as two clients, then use "client".
- D:204 "`make ship` remains the only way to deploy", D:587 "A ship depends on", D:595
  "adds to a ship" — "ship" and "deploy" name one thing — define "a ship" as one run of
  `make ship`, or use "deploy" throughout.
- D:7 "the build" (the implementation work), D:209 "the image build" and D:56 "the agent
  that runs the build" — "build" serves the work and the image's construction — keep
  "build" for the work and "image construction" (or similar) for the other.
- D:341 "No event | 237" and D:20 "the 237 days of a year with no event" against D:181
  "No event is live" — the 237 days are days that are not match days, and on some an
  event is still live — head the row "No match day".
