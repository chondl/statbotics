# Changed rows per publish, and publishing them while readers read

Measured Wed 12-16 16:40 to 18:17 PT from an aarch64 Linux machine on a home cable connection
in California, against a test row store: the SQLite-backed Durable Object `Store`/`main` of the
test Worker `spike-statbotics-sqlite` (1.75 GB, as loaded for
[the API from a SQLite row store](api-from-sqlite-store.md)). Part of
[the research behind the server-on-Cloudflare design](README.md). Marks: **measured**; **computed** (from the stored Parquet with the
pipeline's own rules); **estimated** (reasoning, assumptions stated).

## Short answer

- **Rows changed per scored match, weeks 2–8** (computed): low 480, typical 1,140, high 2,490;
  team_years 353 / 823 / 1,601 of 3,835. **Ranks and percentiles move a quarter of all
  team_years rows at every match**, 62% to 87% at a 5-minute publish of 5 to 20 matches.
  **Week 1** (estimated): each match moves the season's score mean and SD, hence every
  starting EPA: each publish rewrites nearly the season (about 20,000 rows).
- **Row store writes per season** (in place, 1 row written per changed row, measured): **~$18**
  at 5-minute publishes (inside Workers Paid's 50 M rows a month), **~$76** at one publish per
  match (estimated); staged about 6 times that.
- **R2** (estimated): one match changes about 960 files (a `team/{n}` per team whose rank
  moved): **$35** a season at 5-minute publishes, **$122** at one per match; the pipeline as built writes them too.
- **Readers during a 40,000-row write** (measured): back-to-back 500-row transactions slow them
  (lookups 442 ms median, 1.1 s max; pages 1.0 / 2.1 s; normally 80 / 312 ms). **A 50 ms pause
  per batch keeps them normal in 4 of 5 runs** (lookups ≤ 509 ms, pages ≤ 1.7 s; write 5 s);
  the fifth reached 1.4 s / 4.0 s, with reads outside it slow too.
- **In place is cheaper (1 row written per row against 9.7 staged) and, paused, slows readers
  little; staging stalled readers up to 9.9 s.** In place one answer can mix two publishes
  (seen: 200 old + 800 new rows); staged never does, and across a paging run only unpinned.
- **Idle** (measured): first request after 5 minutes idle 250 to 393 ms in 14 of 14, writes
  or not; 8.2 s only once, after about 4.7 h with no request.
- **Not measured**: no pair from a competition season; no pipeline replay; matches per publish assumed.

## Q1. Rows changed per publish

### 1a. Stored versions, diffed by primary key (computed)

272 Parquet objects (150 live); 34 table-seasons have two or more versions: 122 consecutive
pairs (all listed by the measurement script). A row is changed if any column differs exactly. Kinds of
publish from the times and the repository's log (open items, commit 54cdea1c).

| Pair (PT) | Kind | team_years | team_events | matches | events | teams | year |
|---|---|---|---|---|---|---|---|
| 2026, Mon 12-14 11:48 → 12:48 | offseason event update | — | — | — | 1 of 341 (`playoff_type`) | — | — |
| 2027, Fri 12-11 19:17 → Tue 12-15 03:52 | rosters: +1 −2 team years, +17 −5 team events | 3,786 of 3,787 (3,745 only rank/count) | 559 (`num_teams`) | — | 14 | — | 1 |
| 2026, Fri 12-11 19:15 → Tue 12-15 11:13 | +1 team year, +20 team events, videos, population rule | 3,732 (3,031 only rank/count) | 2,622 (`norm_epa` 2,470) | 94 (`video` 69) | 12 | 2, +1 | 1 |
| 2026, Tue 12-15 11:13 → 11:49 | reprocess after a code change | 3,785 | 10,058 | 24,249 of 24,341 | 339 | — | 1 |
| 2027, Wed 12-16 01:10 / 01:26 / 01:41 | re-render chained after 2024 / 2025 / 2026 | 9 / 320 / 156 | 1 / 140 / 38 | — | 0 to 12 | 375 to 404 | — |
| 9 seasons, Tue 12-15 23:47 → Wed 01:42 | match-order republish | 53% to 98% | 19% to 85% | 25% to 98% | 34% to 98% | 2 | 1 |

Most often changed: team_years `total_epa_rank`/`_percentile`, `team_matches` (JSON list of
the team's matches), country and district ranks, team counts; team_events `epa`,
`epa_pre_elim`, `epa_mean`, `norm_epa`; matches `pre_epas`, `epas`, `epa_win_prob`, score
predictions; events `epa_score_rmse`/`_error`, `epa_max`; year its percentiles.

- **One team entering or leaving the season's population changes `total_team_count`, hence
  every percentile: nearly every team_years row changes** (3,786 of 3,787; 3,732 of 3,835).
- **The 2027 teams table flips back and forth**: of its 28 versions, 12 pairs one minute
  apart change only `ca_half` on the same 352 rows (e.g. Tue 12-15 18:46 → 18:47, Wed 12-16
  01:41 → 01:42 PT): two writers disagree on 2027's `ca_half`.

### 1b. One newly scored qualification match (competition season)

**From the code** (`src/data/epa/agg.py`, `calc.py`, `avg.py`, `models/epa/init.py`,
`unitless.py`): the six teams' EPA moves; the five ranks and percentiles (`1 − rank/count`)
move for every team a moved team passes; `norm_epa` comes from a distribution refitted each
run. **The score mean and SD come from week-1 matches**, so in week 1 every starting EPA
moves. Also changed: the six teams' open team events, the event's TBA ranks, their later
matches at the event (later events have no schedule yet), this and their later events, year.

**Computed** (by a simulation script): 2026's state rebuilt mid-week (each team's EPA = post-EPA of its
last season match before then), 100 real qualification matches' per-team EPA changes applied
(median 3.0 points), ranks, percentiles, counts and `norm_epa` recomputed by the pipeline's
rules (it reproduces the stored `norm_epa` of all 3,835 team years and 11,775 team events, and
the stored `total_epa_rank` of 3,412 of 3,714 ranked teams; the rest are ties). Rows changed
besides the six teams', 10th / median / 90th percentile / max:

| 2026 state | team_years (rank or `norm_epa`) | team_events (`norm_epa`) | later matches at the event |
|---|---|---|---|
| week 1 (mean/SD effect not included) | 317 / 892 / 1,676 / 2,738 | 46 / 226 / 700 | 4 / 20 / 44 |
| week 3 | 347 / 817 / 1,595 / 2,238 | 66 / 180 / 585 | 0 / 21 / 46 |
| week 5 | 281 / 756 / 1,265 / 1,706 | 45 / 153 / 342 | 4 / 27 / 46 |
| week 3, 5 matches at once | 1,875 / 2,376 / 2,818 | 307 / 737 / 1,305 | 61 / 116 / 179 |
| week 3, 20 matches at once | 3,092 / 3,222 / 3,422 | 935 / 1,508 / 2,889 | 383 / 451 / 585 |

| Rows changed per scored match, weeks 2–8 | Low | Typical | High | Basis |
|---|---|---|---|---|
| team_years | 353 | 823 | 1,601 | computed |
| team_events | 95 | 220 | 650 | computed + estimated 15 to 35 TBA rank moves |
| matches | 1 | 22 | 47 | computed |
| events | 1 | 8 | 15 | estimated |
| teams | 27 | 64 | 173 | computed |
| year | 1 | 1 | 1 | code |
| **total** | **480** | **1,140** | **2,490** | mean 1,310 |

Week 1 (2,401 of 18,164 season matches in 2026): every publish about 20,000 rows (team_years
3,835, team_events 11,775, events 341, played matches, many teams), estimated.

**Not replayed**: pointing every store path of a local `process_year` at fakes could not be
guaranteed in modest effort. A test in the repository's suite (whose `conftest.py` fakes both
buckets) running 2026 through match N and N+1 would settle it.

### 1c. Write cost

Rows written, **measured** (`rowsWritten`): UPDATE with no indexed column changed **1** per
row, with one indexed column changed **2**; INSERT 1 + indexes (team_years 4, team_events 4,
matches 10, events 3, teams 2, year 1); DELETE **1** per row. In place a match writes its
changed rows + 6 (the six teams' indexed `epa`). Staged (insert + mark old + delete), weighted
by a typical match's rows: about 6 per changed row.

Season at $1.00 per million (estimated; about 6 matches per 5-minute publish in weeks 2 to 8,
about 2,500 such publishes, 360 in week 1; offseason matches are sandboxed, about 40 rows
each, 6,177 in 2026):

| Publishing | Weeks 2–8 | Week 1 | Offseason, reprocesses | Rows | In place | Staged |
|---|---|---|---|---|---|---|
| every 5 minutes | 2,500 × ~4,000 = 10 M | 360 × 20,000 = 7.2 M | ~1 M | ~18 M | **~$18** | ~$110 |
| each match its own | 17,400 × 1,310 = 22.8 M | 2,600 × 20,000 = 52 M | ~1 M | ~76 M | **~$76** | ~$450 |

Per scored match in place: about $0.0013. **R2** (estimated from `site_store.py`,
`site/team.py`, `storage.py`): `team/{n}` carries every season's ranks and `norm_epa`; the 13
`team_years/2026*` files embed the year row. One match: about 905 team files + 13 + 1 to 12
event files + events list + 4 Upcoming + 2 home + records + index and part indexes + about 13
live copies = **about 960 Class A** (400 to 1,700); a 5-minute publish of 5 to 20 matches 2,500
to 3,400. Season: 7.7 M (**$35**) at 5-minute publishes, 27 M (**$122**) at one per match.

### 1d. Ranks and percentiles

**Yes: ranks and percentiles change a quarter of all team_years rows at every match, most of
them at a busy 5-minute publish, and all when the population changes**; `norm_epa` adds a few
hundred team_events and teams rows. Options in the data model, not designed further:
- Ranks and percentiles at read time (a count over the season's 3,835 rows in the group, by
  an index on (year, group, epa)), patched into the stored answer (`json_set`): about 30 to
  100 rows per match.
- `norm_epa` at read time from one row per season of the 101 quantile breakpoints that
  `get_epa_to_norm_epa_func` already interpolates.
- Ranks in a separate narrow table: the same rows billed (per row); saves bytes and CPU only.
- Week 1: the mean and SD held fixed for the week (or daily).

## Q2. Publishing changed rows while readers read

Measured Wed 12-16 17:34 to 17:48 and 18:14 to 18:16 PT. Writes run inside the row store on the
first N live 2026 rows (team_years, team_events, then matches; 40,000 = all 39,951), each
batch one `transactionSync` rewriting the answer text, then a pause (no upload time included).
Readers: open loop, 5 a second: 3 one-row lookups and 2 pages of 1,000 2026 matches (5.8 MB)
per 5. "During" = overlapping the write; write ms client-measured; 99th percentiles of so few
samples equal the max, so they are left out.

| Write | Batch, pause | Write ms | Rows written | Lookups during: n, med / p90 / max | Pages during: n, med / p90 / max |
|---|---|---|---|---|---|
| none: reads over 60 s | | | | 177: 80 / 104 / 306 | 118: 312 / 486 / 1,356 |
| in place 100 / 1,000 | 500, 0 | 153 / 167 | 100 / 1,000 | 0 | 1 each: 176, 224 |
| in place 10,000 | 500, 0 | 771 | 10,000 | 2: 338 / 356 | 2: 577 / 788 |
| in place 40,000, 5 runs | 500, 0 | 2,378 to 2,931 | 39,951 | 42: 442 / 857 / 1,077 | 28: 1,025 / 1,832 / 2,064 |
| in place 40,000 | 100 / 2,000, 0 | 2,782 / 2,266 | 39,951 | 8: 391 / 480 / 930; 7: 953 / 1,356 / 1,361 | 7: 502 / 845 / 919; 5: 1,442 / 1,872 |
| in place 40,000 | 500, 10 ms | 2,563 | 39,951 | 8: 363 / 546 / 753 | 5: 1,090 / 1,706 |
| **in place 40,000, 5 runs** | **500, 50 ms** | **4,532 to 5,473** | **39,951** | **74: 180 / 976 / 1,439** | **54: 472 / 3,130 / 4,005** |
| of which 4 runs (max of each) | | | | 216, 300, 324, 509 | 608, 674, 999, 1,696 |
| of which run 2 (18:14 PT) | | 5,473 | | 17: 943 / 1,291 / 1,439 | 13: 3,025 / 3,900 / 4,005 |
| in place 40,000, sequential pages | 100, 50 ms | 20,546 | 39,951 | | 67: 286 / 424 / 540 (outside: 285 / 535 / 705) |
| staged 1,000 | 500, 50 ms | 368 | 6,001 | 1: 201 | 2: 365 / 727 |
| **staged 40,000** | **500, 50 ms** | **16,237** | **385,753** | **47: 1,922 / 4,776 / 5,655** | **32: 3,424 / 8,893 / 9,885** |

Reads outside each write matched the no-write row (lookups 66 to 95 ms median, pages 272 to
389), except run 2 of the paused set (130 and 434: something beyond the row store slowed it, not
settled). Staged 40,000 by step: insert 305,850, mark old 39,951, flip 1, delete old 39,951;
staged 3,835 team years 23,011 (6.0 a row). In place with `epa` (indexed) also changed: 2.0 a
row. Readers wait behind back-to-back transactions whatever the batch size; a 50 ms pause per
500 rows lets them through, at about 5 s per 40,000 rows (about 0.4 s for a typical 4,000-row
publish, estimated). Staging is slow because each batch inserts rows with all their index
entries: 16 s and readers stalled up to 9.9 s despite the pause.

**Can a reader see a mix of publishes?** (measured)

| Method | Within one answer | Across one bulk paging run |
|---|---|---|
| in place, small transactions | **Yes**: during a 40,000-row write, three consecutive pages held `{"210":200,"300":800}`, `{"210":500,"300":500}`, `{"210":900,"300":100}` | **Yes**: 3 of 3 runs that met the write front held both publishes |
| staged + version pointer | **No**: one query filtered by one version per answer; 0 of 97 pages mixed | **Yes unless pinned**: a slow 4-page run saw versions 4 then 5; a run passing page 1's version (`?v=4`) read version 4 throughout, all 3,835 rows, as old rows were kept 3 s after the flip |

Pinning needs old rows kept until the longest paging run ends, and new rows take new `rid`s
(a real design would page by key). **Cheaper: in place** (1 row written per row against 6 to
9.7), and with the pause it slows readers little. **Safer for consistency: staged** (no answer
mixes, paging can pin), at 6 to 10 times the rows and, as built, stalled readers. If a page
briefly showing two publishes (two teams with the same rank) is acceptable, in place; if not,
staged with pinning and a hold, which makes removing the rank churn of Q1d worth more.

## Q3. First request after idle

Measured, `/v3/team_year/254/2026`, client ms (brackets: test Worker to the row store's last
byte), then a second at once; nothing else requested the test Worker during the waits.

| When (PT, Wed 12-16) | Before it | First | Second |
|---|---|---|---|
| 16:46:20 | about 4.7 h with no request (last: the earlier measurements, 12:05) | **8,196 (6,051)** | 123 (27) |
| 16:51:39, 16:56:49, 17:01:59, 17:07:10, 17:12:21, 17:17:31, 17:22:42, 17:27:52, 17:33:03 | 5 min 10 s idle each | 250, 325, 393, 381, 286, 393, 323, 382, 384 (60 to 182) | 70 to 138 (11 to 78) |
| 17:53:23, 17:58:34, 18:03:45, 18:08:56, 18:14:07 | a 10,000-row in-place write, then 5 min 10 s idle, each | 345, 259, 345, 324, 357 (61 to 102) | 78 to 107 (13 to 33) |

Locations LAX, three SJC or SEA. **Finding**: after 5 minutes idle, with or without a write
before, a first request costs 250 to 400 ms against 70 to 140 warm (14 of 14). **The slow first
request (8.2 s here, 6.8 s in [the API from a SQLite row store](api-from-sqlite-store.md))
followed a long idle (4.7 h here; 3.5 min after a 40,000-row season swap there)**: the
10,000-row write did not bring it back. Likely an evicted row store loading its 1.75 GB again,
not proven; first requests after 30 min, 1 h and 4 h idle would find the threshold.

## Test setup

The test Worker gained write routes for these measurements, and its row store gained the
columns `pub`, `vfrom`, `vto` and the table `livever` for the staged method. The measurements
wrote about 1.2 million rows (about $1.20 at list price). The test Worker
`spike-statbotics-sqlite` and its row store were test resources, removed after the work.
