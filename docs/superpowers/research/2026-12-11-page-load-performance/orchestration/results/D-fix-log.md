# D: fix log for the three reviews

The report was rewritten in one pass: [page-load-performance.md](../../page-load-performance.md)
(661 lines, from 730) and a new
[page-load-performance-details.md](../../page-load-performance-details.md). Edge locations
were recounted with [harness/d-locations.js](../../harness/d-locations.js) (output
`harness/d-locations.txt`), which uses `report.js`'s own median and content-drawn rules
so that its all-runs medians equal the harness summary's. No reviewer finding was
rejected. The five diagrams are unchanged except the prose under each.

## F, claims review

| # | defect | done |
|---|---|---|
| F1 | edge locations understated | Recounted: 823 of 1,628 records off LAX, 08:31 to 09:43 PT (F said 09:41; the last off-LAX record is a `phone` trace at 09:43). Section 3 "Edge location", 5.11 and the verdict state it; every table names its locations; the focus table carries LAX-only medians (all `direct` cells have 7 or 8 LAX runs); `phone`, other page kinds and in-site have no cell with 5 LAX runs, said so; the cold `broadband` column left the main report for the details with the reason; the blog/docs comparisons, in-site figures and traces are labelled Dallas; the variation is a finding (5.11, *Cloudflare*) with its cost (first byte +20 to 55 ms; cold 1,734 against 965 ms). |
| F2 | semi-warm floor | Stated with an open connection (160 to 200) and a new one (290 to 330) in the verdict, 2.2 and 2.4.1; which one a returning visitor gets (hours: new, believed; minutes: not known); figures under 2.4.1 (a); zone settings not counted; past-season Teams "not derived" and excluded from ranges; the 2.2 column header says `repeat-expired` and "lower bound". |
| F3 | "cold cannot reach 250 ms with any design" | Withdrawn. 2.2 "Cold" gives the blog's 388 ms as this build from Dallas with the stylesheet wait, the design's sum for the data pages (420 to 650, details 2.2), and by arithmetic about 170 to 220 ms for a page with first view and styles in the HTML from Los Angeles: just reachable, not measured (2.4.6). |
| F4 | change 1 within the cost requirement | Moved to owner's choice 2.4.2 with bucket reads and writes stated, digest skips (changed teams only; count per refresh not measured); recommends (b) conditionally, decides nothing. |
| F5 | change 2 within the third requirement | Moved to owner's choice 2.4.1 with the added render (60 to 270 ms on `phone`, after content drawn) as a trade-off for the owner; recommends (b) with the reason. 2.4.3 (fixed addresses) treated alike. Changes 3 to 5, which raise no bucket reads and add no main-thread work, stay recommended. |
| F6 | team chain double-counted on `repeat-expired` | 5.2 and 2.4.2 now say about 25 to 45 ms beyond the index. |
| F7 | "90th percentile" is the slowest of 9 | The term is gone: tables give "slowest run"; LAX-only counts (3 of 14 repeat, 2 of 14 repeat-expired with every run under 250 ms) in the verdict; cold slowest LAX run 754 to 1,975 ms in section 3. |
| F8 | hidden-tab gain | "up to" and "upper bound" in the verdict, 2.3 and 5.3. |
| F9 | edge wait wholly Cloudflare | 5.4: 36 ms at Cloudflare by `curl`; about 15 ms more seen only in the browser, unexplained; the busy-file check kept only in the ledger; section 7 says "whether". |
| F10 | Early Hints 90 ms | "gain not known; at most 13 to 25 ms, only if Cloudflare sends them for these files". |
| F11 | "read the index once per page" | Removed; change 5 is only the store check. |
| F12 | `tabs.tsx:137-141` | Now `170-172` (details 5.3); verified in the source. |
| F13 | cold floors optimistic | Recomputed with the data file waiting for the page's scripts: teams 560 to 610, event and match 530 to 580, team 600 to 650, home 420 to 450 (details 2.2). |

## E, figures check

| # | item | done |
|---|---|---|
| E1 | 109 ms connection setup | "110 to 120 ms" (G pooled 110; snapshot cold `direct` 120). |
| E2 | script share | "three fifths to four fifths on cold loads, as little as half on the home page's repeat load". |
| E3 | index 85 ms in 2.4.2 | 2.4.3 now "66 to 83 ms" (the index alone, or a data request's wait); 5.6 66 to 68. |
| E4 | beacon 10 KB untraceable | Traced: 10,478 bytes, `harness/data/home__cold__direct__r01.json` (details 5.12). |
| E5 | home chain mixed basis | Moved to details on one basis: 274 against 178 ms to first byte. |
| E6 | 7 to 80 ms | 7 to 70 ms on `direct`. |
| E7 | 117 KiB | about 115 KiB (93.3 + 22.2 KiB on the wire). |
| E8 | beacon denominator | 1,548 of 1,548 page loads; the other 80 of 1,628 records are 70 in-site moves and 10 compare actions (snapshot run counts). |
| E9 | 163 to 241 | 163 to 239 (details). |
| E10 | in-site design 110 to 250 | 70 to 250 in the verdict; table recomputed (home 110 to 160 as it revalidates its files). |
| E11 | `reader.ts:86-97` | `87-97`, verified. |
| E12 | `storage.tsx:44-49` | `46-49`, verified. |
| E13 | "about 850 requests" | Main report no longer counts; details: about 740 kept in files, the ledger's 850 includes requests not kept. |

## Lens review

| finding | done |
|---|---|
| L1 tab-rendering cost under several figures | One figure, 362 to 451 ms after the data arrived, with the 286 ms task "within it"; verdict list reordered by its figures. |
| L1 "every focus page kind" covers past-season Teams | Ranges exclude it; "not derived" where it applies. |
| L1 in-site 110 to 250 | 70 to 250. |
| L1 rebuild date | One statement: live Fri 12-11 about 05:22 PT, the end of the rebuild of Mon 12-07 to Fri 12-11; the baseline is "from before the static site went live". |
| L1 stage against phase | "phase" for timed intervals, "request stage" for request sets; both defined. |
| L1 "the design" two meanings | "the recommended design" and "the rebuild's design", defined. |
| L1 "slow phone" | Defined in Terms against the `phone` profile. |
| L1 gap that was decided | *gap* now defined to include choices of the rebuild's design that can change; 5.9 and 5.10 read accordingly. |
| L1 index 66 to 68 against 85 | 66 to 68 for the index alone throughout; 83 is a data request's wait, named so. |
| L1 home reads the index | Said under the home diagram (the header's search). |
| L1 storage read against bucket read | "bucket read" defined and used. |
| L1 104 KB team file | 102 KiB (104,380 bytes); one unit. |
| L2 `direct` and vantage point before the verdict | Terms. |
| L2 "G" and "snapshot" labels | Replaced by linked file names ("harness summary", `G-latency.md`). |
| L2 the mirror's server | Defined in Terms. |
| L2 long frame | Main report uses "long task"; long animation frames only in the details. |
| L2 season list | Tied to `team_years/2027` at first use (2.4.2). |
| L2 "final records", validation gate | Removed; the gate is stated in one sentence and in full in the details. |
| L3 real-latency rises not findable | The control column is in the table. |
| L3 design figures depend on 2.4.1 | Stated under each option; zone settings not counted. |
| L3 "any design" claim | Withdrawn (F3). |
| L3 Worker sentence unsupported | Rewritten: what bounds a cold load is round trips and edge time; 2.4.6 is the static form of server rendering, with its figures. |
| L3 design arithmetic not shown | Details 2.2, linked. |
| L3 change paragraphs too dense | A table of the three recommended changes and one or two sentences each; sums in the details. |
| L3 code references pile up | Moved to details section 5. |
| L3 eight limits in one sentence | Main keeps HTTP/3 off, the gate and the 150 ms case; the rest in the details. |
| L3 other page kinds table | Main keeps blog, docs-api and not-found; the rest in the details. |
| L3 hosting reasons, disagreements | Moved to details sections 6 and 5. |
| L3 3,788 and 1 + 1 + 224 | "3,788 teams in 2027"; "home, `/teams`, the 224 event pages of 2027". |
| L4 mechanisms in section 4 and 5 | Section 4 keeps each diagram with one sentence and a link to its cause. |
| L4 revalidation mechanism in four places | Owned by 5.10; 2.1, 2.4.3 and 2.4.5 give a gist. |
| L4 causes stated three times | 2.3 gives the cause's number and the gain only. |

## Round 2: review 2 and the claims re-check

Main report 661 lines (limit 661); details 278. No diagram changed.

### The five that blocked handover

| finding | done |
|---|---|
| Busy time larger than the load | Cause: the trace runs are separate runs with tracing on (`harness/run.js trace`, 3 per cell), slower than the load runs, and busy time is bounded by the traced run's own content drawn (busy is below it in every cell). Fixed by presenting each traced run's content drawn beside its busy time, stating that traced runs took 0.9 to 1.8 times the load runs' time on `direct` cold and 1.2 to 3.3 times on `phone` repeat, and carrying over only the busy share (`direct` cold 18 to 51%, `phone` cold 42 to 84%, `phone` repeat 76 to 94%). The slow-phone floor now comes from the load runs (team page repeat on `phone`, 511 to 588 ms); the verdict says repeat loads on `phone` take 0.5 to 2.1 s, matching section 3. The old busy-time table is gone. |
| Savings written as load times | Every option of every owner's choice now gives load times, savings separately: 2.4.1 (a), (b), (c); 2.4.2 (a) 900 to 1,000 cold and 330 to 410 in-site, (b) 600 to 650 and 190 to 250, saving about 300 and 160 to 220; 2.4.3 (a) and (b); 2.4.4 (a) and (b) 90 to 130 ms; 2.4.5 0-RTT 260 to 300; 2.4.6 (a) and (b); 2.4.7 (a) and (b). Sums in details 2.2. |
| "The only way the typical visitor reaches 250 ms" | 2.4.1 now: (b) brings the semi-warm load under 250 ms only with the connection still open; on a new connection no option of 2.4.1 is, unless the HTML is also kept (2.4.4 (b)). |
| Changes numbered 3 to 5 | Renumbered 1 to 3 in both files; references in 2.4.3, 2.4.7 and details 2.2 and 2.3 fixed. |
| "Typical visitor" | Terms: that most visits are semi-warm loads is the owner's statement given as direction; traffic was not examined; conclusions resting on it are conditional. Section 7 lists it. |

### Claims re-check (N1 to N3 and the rest)

| item | done |
|---|---|
| N1 | About 220 ms at the median (185 to 260 across the scenarios' medians), "at the edge of 250 ms, not under it", in the verdict, 2.2, 2.4.6 and details 2.2. |
| N2 | 2.4.1 (a) on a new connection: about 490 to 550 ms, with the data address's connection; sum in details 2.2. |
| N3 | Team cold without one file per team: about 900 to 1,000 ms (2.2 table, 2.4.2, details). |
| Details 2.3 mixed edge locations | Replaced with Los Angeles-only `broadband` figures: home 144 against event 194 to 248, up to about 105 ms. |
| Verdict figures only in linked files | "3 of 14 and 2 of 14" moved from the verdict to section 3's spread paragraph with its source; the verdict now uses the focus table's slowest-run column (13 of 14 repeat cells over 250 ms); shell drawn dropped from the verdict. |
| Blog 253 / 357 ms | `harness/d-blog-cold.js` prints `ttfb`, `cdDom`, the stylesheet's `end` and `fcp` for the five records (`harness/d-blog-cold.txt`); cited in 2.2 and details 2.2. |
| Memory cache on repeat (re-check note) | Not added; the `repeat-expired` lower-bound sentence covers the direction (it is faster than a real semi-warm load). |

### Smaller lens findings of review 2

| finding | done |
|---|---|
| four to seven requests "after its scripts" | two to five. |
| 170 to 220 ms range | N1. |
| "slowest page in every load mode" | "slowest focus scenario". |
| "the others from Boston" | "almost all from Boston" (12 Portland responses). |
| 1,734 against 965 ms and 1.27 times | The verdict says which compares whole runs and which compares runs within their cell. |
| proxy HTTP/3 cost | "believed" in section 3. |
| "warm time" | "semi-warm and repeat time". |
| kinds defined late | Terms entry "kind of cause"; section 5 refers to it. |
| event design assumption only in details | Stated under the 2.2 heading. |
| `phone` understatement unexplained | One sentence in section 3: the profile holds each request to 150 ms but does not slow connection setup. |
| "the token" | "the read-only Cloudflare token used here". |
| "the ledger", "validation gate" in main | Dropped from the main report; both stay in the details. |
| "floor" undefined | Defined in Terms; 2.2 retitled "Load times, observed and under the recommended design". |
| option (c) of 2.4.1 | Time, cost and when to choose it given. |
| 5.9 without a change or choice | New owner's choice 2.4.7 (a top-100 file for past seasons) with load times, cost and unknowns. |
| icon files 4.3 MB unexplained | One clause under change 1: requested after content drawn today, only for rows shown under the change. |
| quotations piled in 2.1 | Two sentences kept; quotations and references moved to details 2.1. |
| "99% of the derived rise" | 3,023 ms measured against 3,060 ms derived, summed over five. |
| home in season "two more requests" | Named: `/cdn-cgi/trace` and `colos.json`. |
| team chain explained three times | 2.4.2 now one sentence and a link to 5.2; section 4 one sentence. |
| semi-warm figures in three places | Kept in 2.2 and, by the coordinator's ruling that each option states its load time, in 2.4.1; the verdict quotes the headline only. |

### Open, for the owner

- The design figures for the event page assume its visible tab renders as fast as the
  match page; the traces do not separate it.
- The past-season Teams page under the recommended design without 2.4.7 (b) is not
  derived.
- Whether most visits are semi-warm loads; whether a returning visitor's connection is
  still open after minutes.
