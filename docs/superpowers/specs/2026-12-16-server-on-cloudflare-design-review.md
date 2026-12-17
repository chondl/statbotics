# Review of "The mirror's server on Cloudflare"

Reviewed: [the design](2026-12-16-server-on-cloudflare-design.md), read once, top to
bottom, as the project's owner who must approve it and make its choices from the page
alone. In every finding, `design:N` means line N of that file. Each finding carries a
severity:

- **High**: would mislead the approval or one of the choices.
- **Medium**: stops the reader, or leaves a decision without a fact it needs.
- **Low**: a small disagreement or a gap that costs a second look.

Counts: 9 High, 24 Medium, 28 Low, 61 findings in all.

The links to the two earlier reports, the deploy guide and the data refresh guide resolve,
and every in-page anchor matches its heading. The research folder is not yet there, as
stated in the brief.

## Lens 1: the set agrees with itself

Figures are under [Check 1](#check-1-every-number-agrees), names under
[Check 3](#check-3-one-name-per-thing). The findings here are statements that another
part contradicts.

- design:15 — "No process stands between a client and its answer, so nothing can stall it: not a rebuild, not a deploy, not another client." — **High.** The page's own measurements show stalls: a lookup of 1.4 s and a bulk page of 4.0 s during a publish, a median wait of 442 ms unpaced (design:216-219), and first requests of 6.8 s and 8.2 s after idle (design:213), which also contradicts "no cold start" (design:322). — State the claim as measured: what was seen to delay an answer and by how much, and drop "nothing can" and "no cold start".
- design:14 — "The public API is answered at Cloudflare's edge" — **Medium.** The row store "lives in one Cloudflare location, in the western United States" (design:210), so only the API Worker and the cache are at the edge and every uncached answer comes from one location. — Say in the summary that the API Worker runs at the edge and reads one row store in one location, and say what a client sees when that location is unavailable.
- design:142 — "the cap queues and does not refuse" — **Medium.** Choice 5 refuses: "Longest wait in the queue: 30 s, then 429" (design:461). — Say the cap queues for up to 30 s and then refuses.
- design:285 — "purges are free and far inside the limit" — **Medium.** The list of what is not known says it is not known whether the zone's plan honours purges "at the rate needed" (design:514), and the page gives neither the limit nor the number of purges a publish makes. — Give the limit and the purges per publish, or mark the cost-table cell as not yet confirmed.
- design:323 — "What is operated: two Workers" — **Medium.** The move names a third, "The legacy address's Worker is in a second Cloudflare account" (design:499), and the site itself is served by a Worker. — Count every Worker the design operates and say which account each is in.
- design:108 — "Every API route keeps its address, its parameters and its answers." — **Low.** The order of tied rows changes, "the first release's one visible difference" (design:191). — Add the exception to the bullet that states the requirement.

## Lens 2: nothing is assumed beyond the declared prerequisites

- design:35 — "the $50 ceiling" — **High.** The ceiling appears once, with "the", and is never introduced: the page does not say whose ceiling it is, whether it is per month or an average, or where it was set, yet the design exceeds it. — Introduce it in one sentence with its source and its period.
- design:204 — "2.1 to 7.5 s in a container stand-in" — **Medium.** "Container stand-in" is never defined, and it sits in the column headed "As of Wed 12-16", which elsewhere holds production figures. — Say what was run and where, or give the production figure.
- design:28 — "API, 99th percentile, ordinary request" — **Low.** "Ordinary request" is not defined; the latency table has no row of that name. — Name the request kinds it covers (design:202).
- design:465 — "on the zone's plan" — **Low.** The plan is never named (also design:514), and two conclusions rest on what it allows. — Name the plan.
- design:192 — "the first release's one visible difference" — **Low.** "First release" is used once and not defined; the page otherwise speaks of "the move". — Use "the move", or define the release.
- design:543 — "two writers disagree on `ca_half`" — **Low.** A column name that means something only to whoever did the work. — Say in words what the column holds.

## Lens 3: the facts that matter, in prose

- design:197 — "Client time, 50 samples a row." — **High.** A 99th percentile of 50 samples is the slowest or second-slowest sample, taken with no other load and from one region; the summary sets it ("under 0.3 s measured", design:28) against 19.1 s over 32,206 production requests of every kind, bulk pages included. — Say the designed figures are the worst of 50 unloaded samples, and compare like with like: the same request kinds on both sides.
- design:29 — "1.9 to 3.1 s, no other client delayed" — **Medium.** The page does not say that a second client was measured during the burst, nor whether the burst ran under the cap of 4 that choice 5 proposes. — Add the one measurement that carries "no other client delayed" and the cap in force.
- design:153 — "learns of a change at TBA within a minute and starts a run" — **Medium.** How the watcher learns is not stated, and the list of what is not known says webhooks may not be enabled (design:520); "up to 60 s" (design:250) and both designed totals rest on it. — State the mechanism that holds if there are no webhooks (for example a poll each minute) and its cost.
- design:251 — "the same" — **Medium.** The designed publish does different work from the publish as built (paced row writes to the row store, about 960 file writes, purges), and no measurement of its duration is given. — Give the measured or estimated duration of a designed publish, or mark it not known.
- design:234 — "70 to 86 ms" — **Medium.** Every cell of this table is a range and the page does not say what the range spans (files, locations, repeated runs). — Add one sentence saying what varies.
- design:528 — "The root `CLAUDE.md`: the description of the mirror's server" — **Medium.** The list of what changes elsewhere omits the page code that choice 2's recommendation needs (the re-read timer, the notice) and the image workflow of choice 6. — Add them, each conditional on its choice.
- design:137 — "API keys are optional: a client with a key gets a higher cap and budget." — **Low.** "Keys issued by hand on request" (design:470) does not say by whom; if it is the owner, "Nothing else" (design:49) is wrong. — Say who issues a key and how a client sends it.
- design:115 — "which the row store returns in about 35 ms" — **Low.** The figure does not say where it was measured; the same request is 556 ms at the client (design:203). — Say it is time inside the row store.
- design:213 — "slow twice (6.8 s and 8.2 s, 1 in 10 tries after long idle)" — **Low.** "Twice" and "1 in 10" do not say how many tries there were. — Give the count: 2 of N.
- design:171 — "waits for a run in progress or stops it" — **Low.** The page does not say which of the two happens, or when. — State the rule.
- design:328 — "A check compares the two after each publish" — **Low.** The page does not say whether the check covers the changed rows or the whole row store, and its reads are not in the cost table. — Say its scope and that its cost is counted.
- design:33 — "$20.60 a month, flat" — **Low.** The as-built cost has no parts and no source, and the page does not say whether it includes anything paid to Cloudflare. — Add what it covers and a link.
- design:545 — "(165 requests in the latency lines' first day)" — **Low.** It is unclear whether 165 is the requests or the failures, and whether the replay keeps or cures the fault. — Say which, and what the design does with it.

## Lens 4: each thing explained once

Lens 4: pass. The set is one main document, so there is no document map and none is
needed; within the page, repeated material is headline figures quoted from the section
that owns them (the summary table, the SQLite sort figures at design:316-319 and
design:438-439).

## Check 1: every number agrees

- design:292 — "offseason events (about 11 event days) | $17 to $30" — **High.** The range equals the plan and row store ($6) plus 11 days of container ($11 to $24.20) and nothing else: the writes of 129 offseason events are in no row, and "a season" in the two write rows (design:283-284) does not say whether it covers them. — Say what "a season" covers in the write rows and add offseason writes to the month they fall in; the yearly average changes with it.
- design:283 — "$20 to $80 a season ($1 per million rows; a scored match changes about 1,140 rows)" — **High.** The ranges cannot be rebuilt from the page: the number of scored matches or publishes is never given, and the two rows imply different counts (17,500 to 70,200 at 1,140 rows; 8,100 to 28,200 at 960 files and $4.50 per million, design:284). — State the count of publishes a season and what makes the low and the high end of each range.
- design:291 — "no events (4 to 5 months of a year)" — **Medium.** The yearly average of $21 to $46 follows only from about 3 months with no events and 7 with offseason events (2 × $57 + 7 × $17 + 3 × $6 = $251, or $20.90 a month; with 4.5 and 5.5 it is $19.50 to $42), and 80 event days at 11 a month is also 7 months. — Give the count of months of each kind that the average uses, in the table.
- design:30 — "stalls of 17 to 500 s" — **Medium.** 500 s appears nowhere else; the body gives 17 to 33 s for the table refresh, 16 to 20 s at a deploy, a median of 37.6 s for a new instance and a 90th percentile of 140 s during a run (design:82-84). — Use figures the body carries, or add the 500 s stall to the body.
- design:153 — "about 1.5 min, typically 1 min" — **Medium.** The lateness table gives the same quantity as "about 1 min typical, 2 min worst" (design:254), and its parts sum to 111 s before choice 2's interval. — Use one worst figure in both tables.
- design:120 — "and for at least a minute in any case" — **Medium.** A cached API answer can therefore be a minute older than the publish, which no lateness figure includes: the watcher table's "Data is at most this late" (design:151) holds for pages only. — Add the API's lateness, or say the column is for pages.
- design:254 — "13 min behind a long run" — **Medium.** The same table gives the run and publish as "about 30 s, 51 s worst" (design:251) and the text says a run takes 10 to 51 seconds (design:257); 13 minutes needs a run of about five minutes that the page never mentions. — Say what a long run is and how long it takes.
- design:280 — "where the API gets about 0.9 million a month" — **Medium.** The latency lines give 32,206 requests in 16 h 50 min (design:86), about 1.4 million a month, and the two heaviest clients at 7.7 and 5.8 a minute being 90% (design:89, design:453) give about 0.65 million. — State the monthly count once with its period, and reconcile the other two.
- design:299 — "about 20,000 rows a publish, against 1,140 later" — **Medium.** Three statements cannot hold for one count of teams' rows: "nearly every team's row" is about 20,000, "a quarter of all teams' rows change at every match" (design:303), and a match changes 1,140 rows in all (a quarter of 20,000 is 5,000). — Say which rows each figure counts.
- design:254 — "about 3.5 min typical" — **Low.** The parts as stated sum to 4 min (150 s + 30 s + half of each 60 s). — Show which parts make 3.5 min, or correct it.
- design:32 — "70 to 80 ms when the edge holds it, 50 to 75 ms more when it does not" — **Low.** The pages table gives medians of 70 to 86 ms (design:234), and its rows differ by 54 to 66 ms. — Quote the table's figures.
- design:282 — "$1 to $2.20 a day awake 14 hours; $3.56 for 24 hours at full CPU" — **Low.** 14 hours at the full-CPU rate is $2.08, below the range's upper end; and the page does not say why 14 hours. — Correct one figure and give the source of 14 hours.
- design:293 — "$57 to $158" — **Low.** The low end follows from its parts ($6 + $24 + $27.50); the high end is $160 ($6 + $52.80 + $101). — Correct it or show the parts.
- design:310 — "3,122 lines: 768 of routes, 790 of DuckDB reads, 1,535 of row models" — **Low.** The parts sum to 3,093. — Correct the total or name the missing 29 lines.
- design:402 — "about 6 times as many" — **Low.** The cost row beside it is 5.5 times ($110 to $450 against $20 to $80, design:403), and the recommendation says "six times as much" (design:410). — Use one ratio.
- design:345 — "re-reading every 10 s | … about $21.60 for that day" — **Low.** Choice 2 recommends 15 seconds (design:376), and $21.60 follows only from ten hours at a price per request that the page does not give. — Use the recommended interval and state the hours and the price.
- design:281 — "1.75 GB stored" — **Low.** Choice 4 gives a SQLite store of all seasons with answers and indexes as "about 1.5 GB" (design:425); the page does not say whether these are one quantity, nor the store's size limit and yearly growth. — Say how the two relate and give the headroom.
- design:396 — "A publish changes hundreds to thousands of rows." — **Low.** Elsewhere a publish changes about 1,140 rows, about 20,000 in a season's first week (design:299), and the test wrote 40,000 (design:216). — Use the same figures.
- design:354 — "at most about $200 a season" — **Low.** The same section lists the season's real write volume as not known (design:358), so the figure is an estimate, not a maximum. — Say "estimated at up to".

## Check 2: each choice can be decided from its own section

- design:35 — "The two competition months cost more than the $50 ceiling and the rest of the year far less." — **High.** Exceeding the ceiling is a trade-off for the owner, yet it is stated as a fact and is none of the six choices; the two levers that would lower it (design:300-305) are not said to be in the design or out of it. — Give it its own choice section: the ceiling, the cost under each lever, what each lever takes, a recommendation and what is not known.
- design:451 — "Choice 5: the limits for heavy clients" — **High.** The section offers one set of figures and no option to choose between, gives no cost of the mechanism, and leaves "What a client sees" blank in three of five rows. — Give at least the alternatives that differ for a client (a lower or higher cap, no budget, keys required), what each of the two heavy clients sees under each, and the cost.
- design:361 — "Choice 2: how an open page shows a new score" — **High.** The section holds two decisions (how a page learns of a score, and how it shows it, design:380), so the page asks for seven choices, not six (design:40); the second has no cost and no "not known". — Split it into two sections, or count seven.
- design:374 — "Risk | … | none found" — **High.** The page's one named risk, that Cloudflare's protections may challenge a venue's single address making thousands of requests (design:260-264), grows with a re-read every 15 seconds from every open page, and the choice does not mention it. — State the risk in this row with the request rate it implies from one venue.
- design:340 — "A live container serves" — **Medium.** The option's own running cost is missing (a container awake through every event day, of some size), so only its saving is shown; and "As of Wed 12-16" (design:337) gives no figure and nothing a user sees. — Add the container's cost for a season beside the write saving, and the as-built lateness figures.
- design:475 — "Choice 6: where the container image is built" — **Medium.** The section has no statement of how the image is built as of Wed 12-16, no cost for either option (the time added to a ship, GitHub minutes), nothing on what a user sees, and no "not known". — Add the four.
- design:431 — "Measured on one machine, single-threaded, each producing the JSON answer (medians):" — **Medium.** The table measures API requests, which bears on the row store already designed, not on the pipeline's own reads and writes, which the section itself says are "not measured" (design:429). — Move the table to the section on the row store and leave a sentence here.
- design:254 — "**about 1 min typical, 2 min worst**" — **Low.** The designed total assumes choice 2's recommendation; under "Reload only" the page's one-minute reuse stays and the worst is about 3 min. — Say which option the total assumes, and give the total under each option in choice 2.
- design:409 — "The mix lasts the few seconds a publish takes" — **Low.** No figure on the page gives how long a publish's writes take. — Give the measured duration.

## Check 3: one name per thing

- design:401 — "What a reader can see | one answer may hold rows of two publishes" — **Medium.** Throughout choice 3 "reader" means an API client (also design:396, design:404, design:410), where elsewhere it is a person looking at a page and "client" is the defined term (design:68). — Use "client" in choice 3 and define "reader" under Terms.
- design:283 — "$20 to $80 a season" — **Medium.** "Season" names two things: one year's data ("recomputes a whole season", design:159; "24 seasons", design:427) and the competition season of March to May ("A season's first week", design:297; "in-season", design:510). — Keep "competition season" for the second everywhere and define "season" under Terms.
- design:60 — "the pipeline's writing of one run's results" — **Medium.** "Run" is never defined, and the page has "a run", "its full-season run" (design:148), "a long run" (design:254), "one kind of run" (design:301), "a rebuild" (design:16, design:30) and "the table refresh" (design:83) without saying which are the same thing; "recomputes a whole season" at every publish (design:159) makes "one kind of run needs it" unclear. — Define "run" and each kind once, and use those names.
- design:333 — "written to the edge stores" — **Medium.** "Edge stores" and "a live container" (design:334) are not defined: the first seems to be the row store and R2 together, the second is not said to be the pipeline container or a new one, and "live" is a defined term for events (design:65). — Define both in the section's first paragraph and pick a word other than "live" for the container.
- design:21 — "where today they wait out a 60-second lifetime" — **Low.** The page's name for the state as built is "As of Wed 12-16"; "today" stands in for it here and at design:310, design:371 and design:426. — Use "as of Wed 12-16" throughout.
- design:512 — "A replay test in the suite settles it." — **Low.** "Replay" already names the replay of recorded API requests against the API Worker (design:187); here it is a season run through the pipeline. — Give the second its own name.
- design:415 — "Choice 4: the pipeline's own table store" — **Low.** The same thing is "its tables" (design:164), "the pipeline's tables" (design:327), "the pipeline's own store" (design:420) and "table store", close to "row store", a different thing. — Pick one name and add it to Terms.
- design:162 — "the edge copies of the live files it replaced" — **Low.** "Live files", "live page data" (design:32), "page data" (design:141) and "static files" (design:343) all stand for prepared files, or those of a live event. — Use "prepared file" and "prepared file of a live event".
