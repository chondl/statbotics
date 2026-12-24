# Week 1: can the API stay within 5 minutes?

Written Wed 12-23 12:30 PT. The question is the owner's: what can be done about week 1, and which architecture clearly meets the requirement before multi-hour real runs. Nothing in the repository was changed and nothing reached a cloud service. Each figure is marked **M** (measured, and where), **D** (from documentation or the code) or **E** (estimated, with how).

## Short answer

1. **Week 1 is less dire than the design says.** The design's 1.7 ms per row was measured while the row build shared Python's interpreter lock with the file render. Alone, a row costs about 0.3 ms on a fast host and 0.6 ms on a slow one. A week-1 send (about 22 s, **E**) is also shorter than a cycle, so two sends never queue back to back.
2. **As built**, ratings reach the API at worst about **229 s** after TBA posts a score on a slow host, not 294 s (simulated over the recorded first Saturday at real pace). The score's own rows take about 208 s, not 140 s. The cause is one thread doing everything before it hands over a single row: computing ratings 5 s, finding changed rows 5 s, building rows 10 s, rendering files 37 s. Then comes the send, about 22 s.
3. **Smallest fix (recommended), with no new hardware and no API change:**
   - Hand over the score's own rows first, and all other rows before the render.
   - Encode JSON with orjson. It gave byte-identical output on all 17,624 week-1 rows and builds rows about 2.4 times faster.
   - Result: **180 s worst case on a slow host (120 s of margin)**. The score's own rows take about 155 s.
4. **The held case** (33,850 rows, with every later schedule already posted) does not happen: match schedules are posted 24 hours or less before their matches (the owner, Wed 2026-12-23), so TBA holds schedules only for events already under way. Were far-off schedules ever held, updating their rows infrequently until closer to match time is acceptable to the owner; it is not built. If it did happen: 346 s as built, 274 s with the fix, 243 s if the send is also made about four times faster (an estimate).
5. **Product option, the owner's to decide:** 64% of week-1 rows belong to teams that have not played yet. These rows could be refreshed every few minutes instead of every cycle. After 10 minutes such a row is off by a median of 0.14 EPA points (largest 0.71). With the fix this is not needed.
6. **Not known until a real run:** the real send rate of a week-1 cycle to the row store, and API read latency while sends run faster.

## 1. The anatomy of a week-1 cycle

**How it was measured.** These runs reproduce the design's week-1 case on an aarch64 Linux machine (a quota of 8 CPUs; "this machine" below):
- the season as TBA served it 1 s before and 1 s after 2026miche_qm25 (Sat 03-07 12:37 PT), from `make matchday-fetch DAY=2026-03-21`'s recording;
- the pipeline's own code, through `watcher_measure.steps.Pipeline`;
- the watcher's own `Rows` class and `send.plan_publish`;
- the suite's fake row store.

The run reproduced the design's count exactly: **17,624 changed rows**.

The machine was shared with another long run and its load was 7 to 16 throughout. Absolute times on this machine therefore varied up to 4 times between runs. The comparisons below are ratios within one process or CPU-time minima. Container figures come from the design's measurements ([measurements.md](../2026-12-23-match-day-watcher/measurements.md) and its `runs/*.json`).

| Step of one week-1 cycle | This machine | Container, fast host | Container, slow host |
|---|---|---|---|
| Asking TBA | not run | 0.3 s **M** (29 requests) | 0.3 s **M** |
| Computing the season (whole season) | 3.3 to 5.3 s **M** | 1.5 s, step 2.5 s **M** | 5.0 s **E** (2 × fast, the design's rule) |
| Finding changed rows (`plan_publish`: digests) | 2.2 s wall, 3.8 to 4.3 s CPU **M** | 2.7 s **M** (`row_store_plan_s`) | 5.4 s **E** |
| Building 17,624 rows | 12.3 s wall; 9.8 to 11.2 s CPU; 2.9 s at a quiet moment (load 1.9) **M** | 5.5 s **E** (0.31 ms a row) | 10.2 s **E** (0.58 ms a row) |
| Rendering files (full render as built) | not run | 18.7 s **M** | 37 s **E** (2 × fast) |
| Sending 17,624 rows (500 a batch, 0.05 s pauses) | 2.96 s through the fake **M** | about 22 s **E** (800 rows a second) | about 22 s **E** |

**Where the design's 1.7 ms a row came from.** The container figures for week 1 (17,624 rows "built in 21.2 s", 33,850 "in 57.5 s") were taken with the build in a thread while the main thread rendered files and computed the next season. Python's interpreter lock lets only one of them run at a time, so that figure is the build's share of a shared processor, not its cost.

The cost alone comes from the container's rebuild:
- "Every row built" took 13.9 s on a fast host and 25.5 s on a slow host, for 33,334 rows of the 03-21 season (**M**): 0.42 and 0.77 ms a row.
- Scaled by the per-table cost of the two seasons' row mixes on this machine (0.221 ms a row for 03-21 against 0.165 ms for week 1), that gives **0.31 ms a row on a fast host and 0.58 ms on a slow host** (**E**).

The fast host's week-1 cycle agrees with this: build, render (18.7 s) and next computation (6.1 s) all fit inside its 31.1 s.

**The garbage collector is not a factor.** In a process holding what the watcher holds (767,184 tracked objects, **M**), a week-1 build ran no full collection, and `gc.freeze` changed nothing ([gc_watcher.json](week1/gc_watcher.json)).

**Where a row's time goes** (cProfile of building every changed row, 14.2 s profiled, by `week1/anatomy.py`; the profile's output is summarised in this table and not kept, **M**):

| Part | Share | Language or algorithm |
|---|---|---|
| Board columns of the 1,192 completed matches (`boards.board_columns`) | 32% (4.6 s), of which FastAPI's `jsonable_encoder` 2.7 s | Language. A pure-Python recursive encoder; orjson gives the same bytes |
| `answer_json`: `to_dict`, pydantic validate and dump, then Starlette's `json.dumps` | 21% (2.9 s) | Both. Validating an already plain dict is wasted work, and the JSON encoding is slow Python; orjson on `to_dict()` gives the same bytes |
| `to_row` then `from_row`: the model rebuilt from its stored types, JSON columns dumped and parsed again (twice for a match: once for the row, once for its boards) | 27% (3.9 s) | Algorithm. Sharing the rebuilt model between a match's row and its boards takes a match row from 1.27 to 0.81 ms |
| `row_hash`: the columns as sorted JSON, then SHA-256 | 11% (1.5 s; SHA-256 itself 0.2 s) | Language |
| Other | 9% | |

Per row on this machine at a quiet moment (**M**): 0.10 ms for team years and team events, 0.05 ms for events, and **0.68 ms for matches** (board columns and a 13.8 KB request row). Matches are 12% of the rows and about half the build time.

**Finding changed rows** (`plan_publish`, profiled by `week1/anatomy.py`, output not kept) spends 1.7 s of 2.8 s rebuilding an Arrow table from the objects (`parquet.arrow_table` → `to_row`), because the watcher has no Parquet tables to hand it. That cost is the language.

**Sending.**
- **Request size per row** (**M**): 4.4 KB for team years, 2.3 KB for team events, 13.8 KB for matches, 2.2 KB for events.
- **A week-1 cycle's send** is 71.4 MB of JSON. gzip at level 6 makes it 7.3 MB, 9.8 times smaller.
- **Time per batch, by subtraction from the container runs** (**E**):
  - 22,064 rows were sent in a thread in 51.1 s (fast host, real row store, `rows_publish_week1`). The same build into the in-container fake took 21.2 s for 17,624 rows.
  - That leaves about 24.6 s of network for 47 batches: **about 0.52 s per batch of roughly 470 rows**.
  - The slow host's busy-stretch send alone (16.9 s for 5,772 rows, less 6.7 s for the plan and 3.3 s for the build) gives 0.58 s per batch.
  - The result is about 800 rows a second, or 3.5 MB a second.
- **The fake's cost**: 2.96 s for 17,624 rows, about 13% of the real send. Contained runs cannot show send time.
- **The row store's own work** ([sqlite_proxy.json](week1/sqlite_proxy.json), **M**): the same read-then-update statements as `row_store.ts` `rows()`, in Python's SQLite on local disk, take 60 ms (team events) to 140 ms (matches) of CPU per 1,000 rows. Parsing the JSON body takes 25 to 70 ms more. So each batch's 0.5 s is mostly transfer and request latency, not the Durable Object.

**How the slow host's worst case divides, as built** (one cycle's processor time, before the send):

| Link | Seconds | Share |
|---|---|---|
| Computing ratings | 5 | 9% |
| Finding changed rows | 5.4 | 9% |
| Building rows | 10.2 | 18% |
| Rendering files | 37 | 64% |

All four run on one thread before any row is handed over. The send (about 22 s) follows in the rows writer's thread.

## 2. Which rows change in a week-1 cycle, and why

All counts are from comparing every row before and after the score, field by field ([diff_rows.json](week1/diff_rows.json), [derivable.json](week1/derivable.json), **M**). Before the score, 957 of 3,758 team years had played.

| Table | Changed | Kinds | What changes |
|---|---|---|---|
| Team years | 3,744 | 2,787 teams that have not played (start-only); 957 played | `epa.stats.start` (3,190 rows), `total_points` and breakdown, `stats.max` and `pre_champs`, ranks and percentiles (1,393), `norm` (140) |
| Team events | 11,495 | 8,514 start-only; 2,037 later events of teams that played elsewhere (their start is the team's current rating); 944 at the event being played | `stats.start` (9,845), `total_points` and breakdown (about 9,600) |
| Matches | 2,041 | **1,192 completed**, 849 not yet played | `pred.*` (scores 1,816, win probability 1,319, RPs 520): predictions made again from the moved pre-match ratings; `epas`/`pre_epas` of the score's teams |
| Events | 343 | 314 upcoming, 28 ongoing, 1 completed | `epa.mean`, `max`, `top_8`, `sd`, `top_24` |
| Year | 1 | | 56 fields: the season's means, percentiles, accuracy |
| Teams | 0 | | |

**Why.** `avg.py` takes the season's means and spread from completed week-1 matches, rounded to 2 decimals. One score moved the score mean from 117.57 to 117.66 (**M**). `get_init_epa` makes every team's starting vector from those means and from the team's normalised EPA in earlier seasons, so every starting rating moves. Through the rating loop that moves every later rating, every prediction (past matches included) and every event aggregate.

**How large the changes are** (**M**):
- A typical change is in the second decimal: 0.02 EPA points at the median, 0.05 at the 90th percentile, about 0.07% of the value.
- `stats.start` moved at most 0.19 points.
- Predictions moved 0.03 points at the median; win probabilities moved 0.0001.
- Every change is a real change of the stored, rounded value.

**Start-only rows: 11,301 of 17,624 (64%).** These are rows of teams with no match yet this season. In every one, the EPA equals the start, and mean, max and pre-playoff values are 0 (checked over all 11,301). The row is therefore a closed-form function of two inputs:
- the team's earlier normalised EPA (one or two numbers per team, already known);
- about 20 season averages.

The other **6,323 rows** cannot be derived that way: 957 played team years, 2,981 team events of teams that played, 2,041 matches, 343 events and the year.

**The claim of the API investigation of the same day checked** (its write-up is not kept here). It says no small set of season-wide numbers reproduces week-1 ratings, and that the limit is building rows.
- **The first part holds only for teams that have played.** For the 64% that have not, a small set of season numbers does reproduce the rows.
- **The second part does not hold.** Building costs 0.3 to 0.6 ms a row, not 1.7 ms. The binding links are the single-thread cycle (render before hand-over) and the send.
- Its "1,963 unplayed matches" also understates what moves: 1,192 completed matches change their predictions too.

**Is the 33,850 case real?**
- **What the recording can show.** It holds every answer as finally recorded, with `post_result_time` for scores, but no time when each event's schedule first appeared. The stand-in serves an event's matches as `[]` before its start date (`stand_in/timeline.py`), which is an assumption.
- **What is believed (not measured).** A qualification schedule is generated at the event by the field system after practice, and posted the evening before or the morning of qualification. Playoff matches appear as alliances are picked.
- **So on a week-1 Saturday,** TBA holds schedules only for that weekend's events, which are already in the 17,624. Team lists of later events are posted weeks ahead, and those rows (the 8,514 start-only team events) are already counted.
- **Conclusion.** The held case needs schedules posted a week or more ahead, which does not happen: the owner stated on Wed 2026-12-23 that match schedules are posted 24 hours or less before their matches.
- **The first real check:** the watcher's `seen` journal (or the starter's digests) in week 0 and week 1 of 2027 shows when each `event/{key}/matches` first stopped being empty.

## 3. Remedies

All lateness figures are worst cases on a slow host with TBA's edge copy at its full 61 s, built from the step times in section 1. The table compares the remedies; their text follows it.

| Remedy | Ordinary case | Held case | Cost | Risk to exactness | Production change |
|---|---|---|---|---|---|
| As built | 229 s | 346 s | | | |
| (d) Reorder the hand-over | 192 s | 296 s | none | none | `watcher._hand_over`, `Rows.changed` |
| (a) orjson, with (d) | **180 s** | **274 s** | none | none: byte-identical on 17,624 rows | `answer.py`, `boards.fastapi_json`, `rows._dumps`/`row_hash`, NaN check |
| (c) gzip and 2 to 4 requests at once, with (a) and (d) | about 164 s | about 243 s | none | none | `client.py`, API Worker `publish.ts` |
| (d) Priority groups, 3 commits a cycle | playing rows at about 166 s | | none | none | `send_plan` commits per group |
| (f) In-place coalescing | no change at the estimated rates | insurance | none | none | `writers.Writer` |
| (b) A second process for rows | about −5 s | about −10 s | +1.8 GB (+$73 a year) | none | a process boundary |
| (e) Derive start-only rows at read | −6 to −10 s | about −20 s | Worker port and schema | medium | large |
| (g) Product option: start-only rows on a slower clock | own and playing rows as now | | none | **figures differ** (owner's decision) | writer schedule |

**Simulation** ([sim.py](week1/sim.py), [sim.json](week1/sim.json)). This is a discrete-event model of the watcher's cycle loop and rows writer over the 1,151 scores of Sat 2026-03-07 at their recorded times. It uses the step times above and a send of 800 rows a second (**E**). Worst lateness to the API, with the API Worker's cache included:

| Case and variant | Fast host: own / other rows | Slow host: own / other rows |
|---|---|---|
| Ordinary, as built | 150 / 172 s | 207 / 229 s |
| Ordinary, hand-over reordered | 126 / 153 s | 160 / 192 s |
| Ordinary, reordered, writer sending 3,000 rows a second | 126 / 137 s | 160 / 176 s |
| Held case, as built | 199 / 242 s | 303 / 346 s |
| Held case, reordered | 164 / 217 s | 234 / 296 s |
| Held case, reordered, 3,000 rows a second | 164 / 186 s | 234 / 265 s |

These runs keep the as-built build of 0.58 ms a row. Adding orjson takes about 12 s more off the ordinary case and 23 s off the held case on a slow host. With the TBA age drawn uniformly from 0 to 61 s, the 90th percentile is about 25 s lower.

**(a) Build rows faster.**
- **orjson, measured** ([fast_build.py](week1/fast_build.py), [fast_build.json](week1/fast_build.json)):
  - orjson replaces the three encodings: the answer body (`orjson.dumps(model.to_dict(), option=OPT_NON_STR_KEYS)` in place of pydantic, Starlette and `json.dumps`), the board rows (in place of `jsonable_encoder`) and the row hash's sorted columns (`OPT_SORT_KEYS`).
  - **Every one of the 17,624 rows (columns, body and hash) is byte-identical** to the pipeline's.
  - Re-encoding the reference bodies alone was also identical for orjson, for pydantic's Rust `dump_json` and for `json`.
  - Time: **0.611 → 0.308 ms a row** (CPU, best of 3, same process; 2.0 times faster). With the match model shared between row and boards, **0.255 ms a row (2.4 times faster)**.
- **Not a free swap.** orjson writes NaN as `null` where `json` raises. A check for non-finite numbers before encoding keeps each encoding's own rule: the refusal in the hash's columns and the board rows, `null` in the answer as the route's pydantic step writes it: 0.07 ms a match row, much less for the others (**M**).
- **Cost.** The change sits in shared code (`row_store/answer.py`, `boards.py`, `rows.py`), so the tick changes too. `inputs_version` moves, and the next release rebuilds every row, owed as a release rebuild, as any code change does.
- **Building straight from Arrow columns, and DuckDB or Polars writing bodies column-wise: not tried.** The bodies are nested objects from each model's `to_dict` (the 2026 game's breakdown included), with Python's float notation. Reproducing that column-wise is a second implementation of every `to_dict`, with high exactness risk, for a step that is no longer binding.
- **A Rust extension.** What remains after orjson is Python walking objects (`to_dict`, `to_row`, `from_row`). Only a port of every model's `to_dict`, with pydantic's JSON-mode rules, would remove it. It would save at most about 4 s twice on a slow host (build 4.3 s → about 0). It is not needed, and exactness would rest on a second implementation. The owner decided on Wed 2026-12-23 that no hot loop is rewritten in Rust: most of week 1's lateness is fixed waiting, and the levers first in line if more margin is needed are a shorter cycle and a shorter API Worker cache.
- **The same reasoning for finding changed rows.** A Rust or Arrow digest could take it from about 5.4 s to about 1 s on a slow host (**E**, from the 1.7 s of `to_row` in its profile). That saves about 4 s twice. Not built, by the owner's decision above (no hot loop rewritten in Rust).
- **The rating code** stays unchanged in Python by requirement. In week 1 the saved point cannot help, because every week-1 score forces the whole season.

**(b) Several processes, or a larger container.**
- **Why the design's second process saved only 7 s of 54.** The child ran the whole publish step (plan, build, send) while the parent rendered.
  - What it gained was only the interpreter-lock contention between build and render.
  - The child's time (38.4 s) was mostly the sequential send waiting on the network, which more processors do not shorten.
  - The fork cost 1.8 GB (**M**).
- **The ceiling.** Building 17,624 rows takes 10.2 s on a slow host (4.3 s with orjson). Split over two processes it saves at most about 5 s (2 s with orjson), less the cost of pickling about 70 MB of rows back.
- **A larger container** does not make a host faster per thread. Hosts differ about twice in speed by placement. Cloudflare's types are standard-3 (2 vCPU, 8 GiB) and standard-4 (4 vCPU, 12 GiB) (Cloudflare's container documentation). CPU is billed only when used. The fork's memory would push the watcher to 10 GiB: about 2 GiB × 4,066 watch hours × $0.0000025 per GiB-s ≈ **$73 a year** (**E**).
- **Not recommended.** orjson gains more, with no memory.

**(c) Send faster.**
- **The protocol allows** at most 1,000 rows a batch (`MAX_BATCH_ROWS`). A Workers request body may be up to 100 MiB (**D**).
- **The Durable Object runs one call at a time.** Each batch is one `transactionSync` taking about 0.06 to 0.14 s of SQLite work per 1,000 rows (**M**, proxy). So the object's ceiling is several thousand rows a second, and the 800 rows a second seen is transfer and latency.
- **Three levers:**
  - batches of 1,000 with no pause: −1.8 s of pauses;
  - gzip bodies: 9.8 times fewer bytes. gzip costs about 2.5 s of CPU per cycle at level 6 on this loaded machine, less at level 1, and zlib releases the interpreter lock. The API Worker's `publish.ts` reads `request.text()`; it would decompress a `Content-Encoding: gzip` body through `DecompressionStream`, a small change;
  - two to four batches in flight, each its own call. The Durable Object serialises them, so ordering by key stays safe.
- **The together figure is unmeasured:** about 3,000 to 6,000 rows a second is **E**.
- **Reads during writes.**
  - A read queued behind a batch waits at most that batch's transaction (about 0.1 s for 1,000 rows, **E**).
  - The production replay of week 1 (about 40,000 rows a publish, one every 2 minutes, 500-row batches) kept lookups at a 99th percentile of 838 ms, against 739 ms for weeks 2 to 8, verdict "paced batches hold" (**M**, the server-on-cloudflare progress, step 9).
  - A faster send packs the same work into a shorter burst. Its effect on reads must be measured in the rehearsal's read probes before it is relied on.

**(d) Order and priority.**
- **What the code does today.** `Rows.changed` builds every changed row before `files.render`, and both row batches are handed over after the render (`watcher.py` `_hand_over`). So the score's own 75 rows wait for 10 s of building and 37 s of rendering on a slow host.
- **The remedy:**
  - build the own rows first (75 rows, about 0.05 s) and hand them over at once;
  - build the rest and hand them over before the render, sent in priority groups. First the playing rows (6,323: team years and team events of teams that have played, matches, events), then the start-only rows (11,301);
  - commit after each group (one commit per priority group and live season: 3 a cycle with one live season, up to 6 while the trailing season is live too).
- **Why not commit every batch.** The API Worker's cache key holds the publish number (`cache.ts` `cacheKey`). Committing every batch (35 a cycle) would empty the cache about once a second all week-1 day.
- **What a client sees, ordinary case on a slow host, with (a):**

| Rows | As built | With (a) and (d) |
|---|---|---|
| The score's own rows | 208 s | 155 s |
| Playing rows | 229 s | 166 s |
| Start-only rows | 229 s | 180 s |

**(e) Derive at read only the week-1 part.**
- **What would move to the API Worker.** The 11,301 start-only rows would be computed at read from per-team earlier normalised EPA (stored once) and the season's averages (one row). That is a port of `get_init_epa`: numpy array arithmetic, `inv_unit_sigmoid` (a logarithm) for the RP components, clipping, and `r()` rounding to 2 decimals.
- **The ranks and percentiles of those team years** would come with it, which is the A1 machinery of the API investigation.
- **Effect.** A week-1 cycle would go from 17,624 rows to about 6,300. That saves 6 to 10 s twice in the ordinary case after (a).
- **Exactness** depends on JavaScript's `Math.log` agreeing with the C library's in the last bit wherever a value sits at a rounding tie. That can be proven only by comparing derived with stored values for every team of every season at many sets of averages (contained). The risk is medium.
- **Production change:** schema placeholders, sorting by a derived column, a Worker module and its tests, for one week a year.
- **Not recommended now.** Week 1 is inside without it.

**(f) Coalescing.**
- **What is done today.** `writers.Writer` drops a waiting batch's rows when a newer batch holds them. A batch already being sent runs to its end.
- **Why it rarely matters.** The design's worst case of two sends back to back needs a send longer than a cycle. With the step times above, a slow host's cycle is 52 to 58 s and the send 22 s, so the simulation shows no backlog in either case: in-place coalescing changed nothing at 800 rows a second.
- **It is still cheap insurance** against a row store slower than estimated: a pending row keeps its place in the queue when a newer value replaces it, so every row is refreshed within one queue's drain.

**(g) A product option for the owner.** The owner should decide only if the real run shows the engineering margin is not there.
- **What it is.** In week 1, the start-only rows (teams with no match yet this season) are sent every M minutes instead of every cycle. Scores, records and every rating of a team that has played stay within the 5-minute requirement and exact.
- **What a client would see differ from upstream,** for up to M minutes plus the chain, on those teams only: `epa.total_points`, `epa.breakdown.*` and `epa.stats.start` (equal to each other in these rows), their team years' ranks and percentiles, and the events' EPA aggregates where such teams are entered.
- **How large the difference is,** measured over the recorded Saturday from 12:37 PT ([drift.json](week1/drift.json), **M**):

| After | Scores | Median | 90th percentile | Largest |
|---|---|---|---|---|
| 5 minutes | 11 | 0.04 points | 0.05 points | 0.08 points |
| 10 minutes | 17 | 0.14 points | 0.24 points | 0.71 points |
| 20 minutes | 39 | 0.24 points | 0.40 points | 1.15 points |

  The same rows carry 15 to 55 points of starting EPA.
- **A weaker variant,** freezing the averages for every team between refreshes, would make playing teams' figures inexact too. It is not proposed.
- **Rules that apply.** Either form is a degradation: it goes in the design document and on the allowed-fallbacks list, by the repository's rule.

**(h) Anything better.**
- **Take rendering off the rows' cycle.** Render in its own process, or alternate cycles in week 1. The cycle the rows wait for would then shrink from 52 s to 15 s (ordinary) and from 95 s to 46 s (held case), worth about 37 s and 50 s on a slow host (**E**). It costs a second process's memory or a change to the files' cadence.
- **The season-wide figures already decided to move out of team and event files** lower uploads. Whether they also shorten the render was not measured.

## 4. Recommendation

**The smallest set:**
1. Hand-over order, with priority groups committed separately.
2. orjson with the non-finite check.
3. In-place coalescing in the rows writer, as insurance.

Sending faster ((c): gzip and parallel requests) is the next step only if the real run's send rate is below about 500 rows a second, or if the held case is ever seen.

**The lateness chain after the set, slow host, ordinary case:**

| Link | Seconds | Basis |
|---|---|---|
| TBA's own cache | 61 | seen |
| The cycle under way | 52 | ask 0.3 **M**; compute 5.0, plan 5.4, render 37 **E** from **M** (2 × fast host); build 4.3 **E** (0.58 ms a row ÷ 2.4) |
| Ask, compute, plan, build, to hand-over | 15 | as above |
| Send 17,624 rows | 22 | **E**, 800 rows a second; the score's own rows go first, in under 1 s |
| The API Worker's cache | 30 | code |
| **Total** | **180** | 120 s of margin; the score's own rows about 155 s; playing rows about 166 s |

**Other cases:**
- **Fast host:** about 151 s. The cycle is under 30 s, so the 30 s interval sets the wait.
- **Held case, slow host:** 61 + 95 + 46 + 42 + 30 = **274 s, 26 s of margin**. With (c) at 3,000 rows a second it is 243 s.
- **If the held case ever appears** and margin matters, take rendering off the rows' cycle ((h)) or the product option ((g)).

**Cost.** No container change (1 vCPU, 8 GiB stays) and no API change. With (c), one small API Worker change. No added running cost.

**How it would be proven in contained tests:**
- **Bytes.** `test_row_store_answer.py` and `test_row_store_changed_rows.py` hold the orjson path to the server's bytes for every table, NaN refusal included. This run's 17,624-row comparison becomes a test over the recorded week-1 slice.
- **Order.** A test in `watcher_fakes` with the clock under control holds the order: the own batch is handed over before the other rows are built, the other rows before the render, and one commit per group.
- **Writer.** A writer test covers in-place coalescing: a row's queue position is kept, and every row is refreshed within one drain.
- **Week-1 counts.** `watcher_harness` runs a week-1 scenario on the recorded 03-07 slice: 17,624 rows changed, and own rows sent first.
- **Lateness.** The fake row store takes a per-batch delay as a setting (the calibrated figure, a fraction of a second in tests). A simulation-style test then reports the lateness distribution over the recorded Saturday on a moved clock. It reports the figure; no time bound decides pass or fail.

**What a real run has to confirm:**
1. **The send rate** of a week-1 cycle from the container to the real row store, with the TBA cache emptied (never measured; 800 rows a second is by subtraction). Try batches of 500 and 1,000, with and without gzip, one and two to four requests in flight.
2. **API read latency** while those sends run (the rehearsal's read probes).
3. **The build per row** in the container alone (0.31 and 0.58 ms are derived).
4. **When TBA first serves each event's schedule** in week 0 and week 1 of 2027.

**Pages in week 1.** As built, finding and building rows (5.4 s and 10.2 s on a slow host) run on the same thread before the render. The design's page chain left them out:
- **Ordinary case:** a page loaded is 160 → about 176 s and within a visit 220 → about 236 s. That is inside the limit.
- **Held case:** 232 → about 262 s loaded and 292 → about **322 s within a visit, over the limit**.
- **orjson** takes about 6 s (ordinary) and 11 s (held case) off both. The reorder in (d) does not move the render.
- **Conclusion.** The ordinary week 1 does not threaten pages. The held case would.

## Files

All under `week1/` beside this file (each run from `backend/`):
- **Scripts:** [anatomy.py](week1/anatomy.py), [diff_rows.py](week1/diff_rows.py), [derivable.py](week1/derivable.py), [fast_build.py](week1/fast_build.py), [gc_check.py](week1/gc_check.py), [gc_watcher.py](week1/gc_watcher.py), [sqlite_proxy.py](week1/sqlite_proxy.py), [appearances.py](week1/appearances.py), [sim.py](week1/sim.py), [drift.py](week1/drift.py).
- **Outputs:** the `.json` and `.log` files beside them (the three cProfile outputs, `profile_*.txt`, held local file paths and are not kept: their figures are in the tables above, and `anatomy.py` writes them again with the paths stripped), and `data/week1_appearances.json` (the scores of 03-05 to 03-08 from the recording).
- **Removed after use:** the 159 MB of pickled season state and rows, and the TBA reader's temporary cache.
- **Built from these findings:** the hand-over order, orjson and in-place coalescing (`backend/src/watcher/handover.py`, `backend/src/row_store/answer.py`, `backend/src/watcher/writers.py`); the simulation now follows the watcher's own order and queue (`backend/watcher_measure/week1_sim.py`, held by `backend/tests/test_watcher_week1_sim.py`), and the byte-for-byte proof over whole seasons is `make row-encoding-check`.
- **Measured once built** (Wed 12-23, on the same machine, load 23 to 31): `make row-encoding-check DAY=2026-03-21` found all 687,113 rows equal (every table of production's 23 past seasons, 2002 to 2025, and of 2026 at the recorded Saturday's start, after 2026miche_qm25 and at the Saturday's end). What it did not cover: 2027 (a season with no match yet), 2026 at its end, and the teams table of 2027, the rows production publishes now; it ran once, outside `make test` and `make ship`. Those rows are covered instead by the encoder's own proof: the only places where orjson writes otherwise than the encodings it replaced are the three the encoder settles (a number that is not finite, a float outside Python's fixed notation, an integer past 64 bits), and `backend/tests/test_row_store_encoding.py` plants a NaN and both infinities in every JSON column and every float column of every table and builds the row both ways (the answer writes `null` inside a JSON column, as the route's pydantic step does; a float column's row is refused by the hash, as before), beside every row of the API fixture (2002, 2019, 2026 and 2027, every table) and every row the tick builds at each cycle of the recorded slice. The build with the guarded orjson took 0.402 ms a row against 0.544 ms (CPU, same process, the encoders alternating first slice by slice) at the week-1 moment, 1.35 times faster, and 1.4 to 2.2 times on 2025's rows; less than the 2.4 times above, which left out the check for numbers orjson writes otherwise (about 0.01 to 0.02 ms a row) and the table JSON columns `to_row` still writes with Python's own encoder. At 0.43 ms a row the simulation gives own rows 157 s, playing rows 167 s and start-only rows 182 s.
