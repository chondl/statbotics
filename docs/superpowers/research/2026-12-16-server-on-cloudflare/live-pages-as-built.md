# Live pages as built: what they read, how fresh, how fast

Read-only investigation of the mirror as deployed on Wed 2026-12-16 (release on `cph-staging`
at `636dd9fa`). Part of [the research behind the server-on-Cloudflare design](README.md).
Marks: **M** measured (Pacific time given), **C** read from code (file:line, paths from the
repository root unless absolute), **D** read from a document (path). Terms: the **index** is
`manifest.bin`; a **live copy** is `live/{path}.bin`; an **edge copy** is Cloudflare's cached
copy at one location; a **revalidation** is the edge asking R2 after its copy expired.

## Short answer

1. A live event page (and its match pages) reads one data file, `event/{key}`, 23 to 201 KB
   on the wire: one conditional request to its live copy, or index and live copy together
   then the versioned file when the page holds nothing.
2. **No open page but the home page refreshes**; a reader watching an event sees new scores
   only on a reload. The home page re-reads two small files every 60 s (conditional).
3. **Staleness, TBA score to a reloading reader: typically about 3.5 min, at worst about
   8 min, about 13 min behind a full or trailing run.** The 5-minute tick dominates; then a
   partial run (10 to 51 s), the edge copy (up to 60 s), the page's 60 s reuse of a copy.
4. **Cloudflare answers fast** (M Wed 12-16 17:59 to 18:13 PT, 239 data requests, a home
   cable connection in California): edge hits a median 153 to 173 ms to first byte on a new
   connection, 70 to 80 ms beyond TLS setup; revalidations about 50 to 75 ms more. None waited
   1 s for its first byte (slowest 551 ms, 485 ms of it TLS). Four locations answered (Los
   Angeles 79%), each with its own 60-second edge copy.
5. At the traffic of mid-December 2026 (about 600 to 1,700 page loads a day) most reads of a
   60-second file revalidate. Edge hit counts need the permission **Zone Analytics Read**; they
   were not read.
6. One scored match of the competition season rewrites about 960 files, almost all `team/{n}`; a live event
   page needs only its event file fresh. Offseason matches change no team file.
7. Easy for a faster path: one read function, one reader, live copies, an early head script.
   Hard: the decided rule "no numbers change after a page appears", and the whole event file
   resent on every change.

## 1. Which pages show live data, and what they read

Resolve kinds (`backend/tests/data/prepared_files.json`), from the code:

| Kind | What it means |
|---|---|
| `fixed` | The address is the path itself, `{bucket}/{path}.bin`; no index (C `frontend/src/api/core/resolve.ts:40-44,76-78`). Written by `put_fixed` with its own Cache-Control (C `backend/src/google/site_store.py:825-852`) |
| `manifest` | The index's `blobs[path]` names a versioned key `v2/{path}.{hash12}`, immutable (C `resolve.ts:93-94`; `site_store.py:62`) |
| `live` | Read at the live copy, a byte-identical copy of the version the index names, `public, max-age=60` (C `site_store.py:436-496`); the page treats it as a fixed address and goes through the index on any answer but 200 (C `frontend/src/api/core/paths.ts:44-45`) |
| `live_while_unsettled` | `event/{key}` of a live season: the live copy exists only while the event's window is open, 14 h before its start date to 84 h after its end date, UTC (C `backend/src/site/freshness.py:4-6,23`; `site_store.py:488-495`); otherwise read through the index |
| `hist` | A past season: `hist/{epoch}/{path}.bin`, immutable, by the epoch rule (C `resolve.ts:86-91`) |
| `team_part` | `team/{n}…`: the index's `team_parts[start]` names a part file `v2/manifest/teams/{start}.{hash}`, whose `blobs` names the team's versioned key (C `resolve.ts:96-102`; `frontend/src/api/core/reader.ts:190-203`) |

How an event of a live season is read (C `paths.ts:46-50`, `reader.ts:326-357`,
`frontend/src/api/earlyReads.ts:41-44`): the page holds a fresh copy → live copy only;
holds nothing → **probe**: live copy and index in parallel, then the versioned file unless
the live copy already answered 200; holds a settled copy → index, then the versioned file.

Sizes and headers M Wed 12-16 18:12 PT. Wire: zlib bytes as sent (no `Content-Encoding`);
JSON: inflated. Browser-visible Cache-Control of every
60-second file is `public, max-age=14400` (the zone's 4-hour Browser Cache TTL rewrites the
bucket's `max-age=60`; D [the page load report](../2026-12-11-page-load-performance/page-load-performance.md) §2.3); pages read
those files with `cache: "no-cache"`, so the browser always asks (C `reader.ts:119-127,141`).

| Page | File, in order | Resolve | Wire / JSON | Edge lifetime |
|---|---|---|---|---|
| Event, live event | `event/{key}`: live copy, or probe (live copy + `manifest.bin` → `v2/event/…`) | live_while_unsettled | 23 to 201 KB / 0.17 to 1.31 MB (2026cmptx, laman, cascmp, new) | live copy 60 s; versioned immutable |
| Match | the same `event/{key}`, match taken from it (C `frontend/src/api/match.tsx`) | as above | as above | as above |
| Team, current season | `team_years/2027.part={start}` live copy, beside `manifest.bin` → team part → `team/{n}`; then each `event/{key}` its row names (C `frontend/src/api/core/teamYear.ts:62-77`) | live; team_part; live_while_unsettled | part 33 to 39 KB / 245 to 301 KB; team part 15 KB / 45 KB; `team/254` 1 KB / 8 KB | 60 s; immutable |
| Home, live section | `home/listing`, `home/live`, in parallel (C `frontend/src/api/home.ts`) | fixed | 2.0 KB / 7.6 KB; 386 B | 60 s (C `backend/src/site/home.py:41`) |
| Matches, Upcoming (unfiltered) | `manifest.bin` → `v2/upcoming_matches.limit=20.metric={sort}` | manifest | 10 B now (offseason: empty) | index 60 s; file immutable |
| Teams table, current season | `team_years/2027.limit=100.metric=epa` live copy; the full list `team_years/2027` through the index for "all" (prefetched, C `frontend/src/pages/teams/index.tsx:38`) | live; manifest | 10.8 KB; 407 KB / 3.3 MB | 60 s; immutable |
| (every index read) | `manifest.bin` | fixed | 9.2 KB | 60 s (C `site_store.py:63`) |

The index is read at most once a minute per document (C `reader.ts:15,138-149`). Upcoming
holds no windows, so it is always fresh: every load after a minute asks the index again
(C `frontend/src/api/core/store.ts:87`). On Wed 12-16 no event was live: the live set
was the 2027 top-100 file and 11 season parts (M, `live/_record.bin`); 2026orbb's window
opens Fri 12-18 02:00 PT (the index's `trailing_windows`).

## 2. Does an open page refresh?

| Page | Refresh | Request |
|---|---|---|
| Home | every 60 s, a `setInterval` (C `frontend/src/pagesContent/home/main.tsx:39,64`) | both files with `cache: "no-cache"`: the browser sends `If-None-Match`, the edge answers 304 when unchanged (C `home.ts:20`). `home/live` changes at every probe while a listed event is in its dates (`checked_at`; D [DATA-REFRESH.md](../../rig/DATA-REFRESH.md) §8) |
| Event, match | none: one read per key (C `frontend/src/pages/event/[event_id].tsx:25-29`, `pages/match/[match_id].tsx:29-33`) | — |
| Team, Teams, Matches | none (no timer, focus or visibility handler anywhere in `frontend/src` but the home page's; C grep) | — |

**A reader watching an event page sees new scores only on a reload**, and a reload within
60 s of the page's last read reuses that copy without a request (C `frontend/src/api/core/freshness.ts:8,97`).

## 3. How stale a live page can be, end to end

| Link | Typical | Worst | Source |
|---|---|---|---|
| TBA posts the score → next tick | 150 s | 300 s | D [DATA-REFRESH.md](../../rig/DATA-REFRESH.md) §3(A): tick `*/5`, probes every tick while an event is in its dates |
| Tick (gate probe) | 0.4 s | 8.7 s (95%); 51 s slowest | D [the pipeline run lines design](../../specs/2026-12-15-pipeline-run-lines-design.md):158 |
| Partial run: event file, index, then live copies, then home files | about 30 s | 51 s (70 s in an older measurement) | D [the no-fallbacks code review](../../specs/2026-12-11-no-fallbacks-review-code.md):108; D [RIG.md](../../rig/RIG.md):147; order C `site_store.py:409-433`, `backend/src/data/main.py:194-197` |
| A full (261 s) or trailing (280 s) run already under way: ticks skip as busy | 0 | about 280 s more | D run lines design :158; C [backend/CLAUDE.md](../../../../backend/CLAUDE.md) "Pipeline lock" |
| Edge copy of the live copy / index | 0 s quiet location, about 30 s busy one | 60 s (seen old at 51 s, new at 62 s) | C `site_store.py:30-33`; M ages up to 51 s |
| Browser: open event page | never | never | §2 |
| Browser: reload's reuse of a fresh copy (memory or store) | 0 s for a new visit | 60 s | C `freshness.ts:97` |
| **Total to a reloading reader** | **about 3.5 min** | **about 8 min; about 13 min behind a long run** | sum |

The store's head start (20 / 100 / 150 ms; 100 ms for an event file) adds time only when
the store is slow, never staleness: an expired fresh copy is never drawn (C
`store.ts:153-174`; D [the open items](../../plans/2026-12-15-no-fallbacks/open-items-for-the-owner.md):81-94).

## 4. Measurements

Wed 12-16 17:59 to 18:13 PT, from an aarch64 Linux machine on a home cable connection in
California, curl 8.5, one request at a time, a new TLS connection per request, 32 rounds
about 25 s apart (M; by the measurement script, whose raw lines are not kept here). TTFB is
`time_starttransfer`; "beyond TLS" subtracts `time_appconnect` (TLS ready: median 87 ms,
90% 121 ms) and stands for the wait on an open connection. With 8 to 32 samples per row the
99% is about the largest value. Files: the index; the live copy
`live/team_years/2027.limit=100.metric=epa`; `home/live`; the immutable
`v2/event/2026orbb.25a2f39f94dc` (4 KB). No 2026 event had a live copy on Wed 12-16, so a 2026
event page read the index then its versioned file; the live copy row stands for an event's live
copy (same headers, same path through Cloudflare).

| File | Edge status | n | TTFB p50 / p90 / p99 ms | Beyond TLS p50 / p90 / p99 ms | Total p50 ms | Bytes |
|---|---|---|---|---|---|---|
| index | HIT | 21 | 173 / 220 / 291 | 76 / 108 / 152 | 173 | 9,247 |
| index | REVALIDATED | 11 | 224 / 295 / 370 | 124 / 169 / 177 | 225 | 9,247 |
| index, `If-None-Match` | 304, HIT | 32 | 182 / 219 / 243 | 80 / 116 / 157 | 182 | 0 |
| live copy (top 100) | HIT | 21 | 162 / 192 / 223 | 70 / 107 / 113 | 163 | 10,781 |
| live copy (top 100) | REVALIDATED | 11 | 232 / 271 / 326 | 146 / 179 / 184 | 234 | 10,781 |
| live copy, `If-None-Match` | 304, HIT | 32 | 147 / 195 / 267 | 69 / 97 / 167 | 147 | 0 |
| `home/live` | HIT | 8 | 180 / 202 / 220 | 86 / 117 / 123 | 180 | 386 |
| `home/live` | REVALIDATED | 8 | 236 / 265 / 274 | 136 / 163 / 180 | 237 | 386 |
| immutable event file | HIT | 32 | 153 / 223 / 257 | 76 / 99 / 166 | 154 | 4,016 |
| immutable, `If-None-Match` | 304, HIT | 32 | 162 / 239 / 253 | 69 / 116 / 176 | 162 | 0 |
| 15 rarely read immutable event files | HIT (all; age 11 to 14 h) | 15 | 151 / 458 / 551 | 66 / 229 / 412 | 174 | 43 to 126 KB |
| live copy of a settled event (probe) | 404 EXPIRED | 3 | 223 / 245 / 251 | 143 / 163 / 168 | 225 | 6.5 KB page |
| event page HTML | HIT | 6 | 172 / 190 / 192 | 88 / 101 / 104 | 173 | 4.5 KB |
| `_app` script, largest (zstd) | HIT | 6 | 181 / 198 / 202 | 92 / 103 / 104 | 210 | 93 KB |

- **Locations** (`cf-ray`), all 239: Los Angeles 191, Seattle 22, San Jose (nearest) 14,
  Portland 12. Revalidations: 11 of 32 plain requests per 60-second file at 25 s spacing.
- **No edge MISS was seen**, even on the rarely read files (why not established; Smart Tiered
  Cache is on). The earlier report measured a miss at 243 ms against 64 ms for a hit, tiered
  cache off (D [the page load report](../2026-12-11-page-load-performance/page-load-performance.md) §6.10).
- **304s**: every `If-None-Match` answered 304, in about a 200's time (small files); all
  followed a 200 at once, so a 304 on an expired edge copy was not sampled.

## 5. When a live file changes, how long until it is seen

(a) **A request to Cloudflare returns the new content** 0 to 60 s after the write: at once
at a location whose copy has expired (the usual case at mid-December traffic, below), up to
60 s at a location read in the last minute (C `site_store.py:30-33`; M ages up to 51 s). With
Smart Tiered Cache on (D [the page load report](../2026-12-11-page-load-performance/page-load-performance.md) §2.3), an upper tier's copy may add its remaining age, still
within the one `max-age` (believed: the `age` header seen never passed 51 s).

(b) **A reader with the page open**: the event, match and team pages never show it; a
reload shows it once both the reuse minute (C `freshness.ts:97`) and the edge copy have
passed, so 0 to 120 s after the write. The home page: 0 to 120 s after the write, by its
60-second re-read.

**Misses at a 60 s lifetime.** Each location keeps its own copy, and one vantage point was
answered by four locations. With reads of one file at one location arriving at random at
rate r, a read finds a current copy with probability 1 − e^(−60r):

| Reads of the file at one location | Finds a current edge copy | Revalidates (+50 to 75 ms) |
|---|---|---|
| 6 an hour | 10% | 90% |
| 30 an hour | 39% | 61% |
| 60 an hour | 63% | 37% |
| 300 an hour | 99% | 1% |

Mid-December traffic sits at the top of this table (M, Cloudflare account analytics, read Wed
12-16 18:00 PT): beacon page loads 1,658 on Wed 12-16 (measurement traffic included), 864 on Sat
12-12, 589 on Sun 12-13, many countries; bucket reads on Wed 12-16 PT: `manifest.bin` 491,
`home/listing` 342, `home/live` 315, top-100 live copy 207, season parts 29 to 100 each,
probes of settled events' live copies up to 33 each; 33 index writes. A popular event read
several times a minute at one location would hit. Edge hit counts per file need the
permission **Zone Analytics Read**; they were not read.

## 6. Files one scored match changes

From the code (C `backend/src/google/storage.py:333-383`, `backend/src/site/team.py:16-29`,
`site_store.py:409-433,466-496`) and the 2026 data (D
[changed rows per publish](changed-rows-per-publish.md) §1a, §1c):

| Kind | Files, current-season match | Wire size each (M) |
|---|---|---|
| Event file `v2/event/{key}` + its live copy | 1 + 1 copy | 23 to 201 KB |
| `team/{n}` | one per team whose season row changed: about 350 / 820 / 1,600 (10th / 50th / 90th) | about 1 KB |
| Team part files (address lists) | up to 11 | about 15 KB |
| Season list, top 100, 11 season parts + 12 live copies | 13 + 12 copies | 407 KB; 11 KB; 33 to 39 KB |
| `events/{year}`, index | 1 + 1 | 55 KB (2026); 9 KB |
| Upcoming (4), home (2), record files (changed ones), Noteworthy | 7 to 14 | small |

The about 960 of [changed rows per publish](changed-rows-per-publish.md) holds: `team/{n}` is re-rendered whenever the team's season row
changes, and the row holds its ranks and percentiles, which a match moves for a quarter of
all teams (C `storage.py:374-382`, `team.py:24-29`). Bytes: about 2 MB a match, the season
list 407 KB of it. Offseason matches (the trailing season until Mon 12-28) are sandboxed:
no season row changes, so only the event file, `events/2026`, the Upcoming files and the
index change (C [backend/CLAUDE.md](../../../../backend/CLAUDE.md) "Offseason EPA"; home files
are the current season's only, D [DATA-REFRESH.md](../../rig/DATA-REFRESH.md) §8).

**What a live event page needs fresh:** only `event/{key}` (the match page the same file).
A playing team's page needs its season part and `team/{n}`; home `home/live`; the Teams
table its top-100 file. None needs the other 900-odd files at that moment.

## 7. What makes a faster live path easy or hard

Easy:
- **One read path.** Every page read goes through `readFreshOrSettled` (C
  `frontend/src/api/storage.tsx`, `core/store.ts`) and one reader that alone calls `fetch`
  for data (C `core/reader.ts`); each page kind's first reads are one function in
  `core/pageReads.ts`, shared with intent reads and the idle set.
- **Fixed addresses exist.** Live copies already give an event one conditional request, and
  the head script requests it from the HTML before the scripts run (C `earlyReads.ts:41-44`).
- **A polling pattern exists** (the home page's re-read), and the edge keys on the query
  string (C `reader.ts:16-19`): a new address gets past a 60 s edge copy with no Worker.

Hard:
- **"No numbers change after a page appears"** is a decided rule of the page design (D
  [the page load report](../2026-12-11-page-load-performance/page-load-performance.md):143).
  Updating an open event page needs that rule changed.
- **The whole event file is resent and re-inflated on every change**: up to 201 KB on the
  wire and 1.3 MB of JSON for a championship division; no smaller live file exists.
- **Lifetimes stack**: edge `max-age=60` (C `site_store.py:63,448`), the page's 60 s reuse
  (C `freshness.ts:8`), the index's 60 s per document (C `reader.ts:15`), behind the 5-min tick.
- **The static-files rule**: no Worker on a page's request; a guard test holds the server exceptions
  (filtered Records boards, filtered Upcoming; C `frontend/src/api/serverExceptions.ts`) at two.
- **Static export hydrated on the client**, no server rendering: data comes after the HTML,
  started early only by the head script. **No service worker**; the store is IndexedDB.
