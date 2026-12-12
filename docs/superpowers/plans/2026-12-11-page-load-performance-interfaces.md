# Page load performance: interface contract

Every name, address and shape that crosses between the units of the
[build plan](2026-12-11-page-load-performance-plan.md). A unit builds against this page
without seeing another unit's code. Where this page and the plan disagree, this page wins;
where this page and the [decided design](../research/2026-12-11-page-load-performance/page-load-performance.md)
(section 2.1) differ, the plan's section "Decisions the spec did not make" says why.

## 1. Names

Each term below is used with this meaning only, in code comments, tests and documents.

- **the data address**: `BUCKET_URL`, `https://data-statbotics.popcornpenguins.com` in
  production. **The site address**: the static site.
- **logical path**: the name of a prepared file without its address, as today
  (`event/2027casf`, `team/254`, `home/live`).
- **first-view file**: a prepared file a page needs before content drawn.
- **live year**: the current season (`CURR_YEAR`, a build constant), or the trailing season
  (`CURR_YEAR − 1`) before the **trailing close instant**, Dec 28 00:00
  America/Los_Angeles of the trailing season (`Date.UTC(CURR_YEAR − 1, 11, 28, 8, 0)`; the
  backend's rule in `backend/src/data/trailing.py`).
- **live copy**: a copy of a prepared file at the fixed address `live/{logical path}.bin`.
  Live copies exist for exactly these files (the **live set**): every event of a live year
  while it is unsettled, the current season's 11 season parts, and the current season's
  top-100 file. Files already at fixed addresses (`home/…`, `icons/…`, `icon_sheets/…`)
  stay where they are.
- **the copy record**: the R2 object `live/_record.bin` listing each live copy and the
  version it holds.
- **season part**: one of 11 files splitting the current season's team list by thousand
  team numbers, logical path `team_years/{year}.part={start}`.
- **unsettled window**: the interval `[from_ms, until_ms)` during which an event is
  unsettled. **Season windows**: the merged unsettled windows of every event of one season,
  stored in a file as the field `unsettled`.
- **fresh copy** / **settled copy**: a stored copy whose data is, at the moment of reading,
  fresh or settled by the fresh-or-settled rule (section 2.3).
- **probe**: reading an event whose settledness the page does not know: the live copy and
  the index are requested at the same moment; a 200 is drawn, a 404 continues through the
  index already in flight.
- **the store**: IndexedDB through `idb-keyval`, as today. **A hint**: one localStorage
  entry per logical path saying until when the store's copy needs no request.
- **early read**: a request the head script sends while the page's scripts load.
- **icon sheet**: one WebP image holding the icons of one season and one team part;
  **sheet index**: the small prepared file mapping each team of that part to its place in
  the sheet.
- **carried build files**: files under `_next/static/` of earlier builds that a ship uploads
  again beside the new build's files.
- **the default Teams view**: `/teams` with no query parameter other than `year`, and no
  hash: the Insights tab, default sort, no filter, no search.
- **Ship 1**, **the rebuild**, **Ship 2**: the steps of the plan's section "Change-over".

## 2. Shared rules

### 2.1 Unsettled window of one event

From the event's `start_date` and `end_date` (`"YYYY-MM-DD"`, as in every event object):

```
from_ms  = Date.UTC(start_date at 00:00) − 14 h
until_ms = Date.UTC(end_date   at 00:00) + 24 h + 12 h + 48 h
unsettled(now) ⇔ from_ms ≤ now < until_ms
```

The −14 h and +12 h are the gate's own widening for every time zone (`probe_due`); 48 h is
the owner's settling time. In the frontend, an event with a missing or malformed date is
unsettled (a request is the safe error).

### 2.2 Season windows

Every event of the season (all types, offseason included) gives its window; windows are
sorted by `from_ms` and merged when the next `from_ms ≤` the current `until_ms`. The result
is a list of `[from_ms, until_ms]` pairs of integers, `[]` for a season with no events. The
backend leaves out an event without two valid dates and prints
`WARNING: event without dates {key}`. A season-wide view is fresh at `now` when `now` falls
inside a window. **Next unsettled from**: the smallest `from_ms` greater than `now`, or
none.

### 2.3 The fresh-or-settled rule

- A copy is **fresh** at `now` when its windows contain `now`, **settled** otherwise.
- **Settled at** of a copy at `now`: the largest `until_ms` of its windows that is `≤ now`
  (the moment its data last settled), or none when no window has closed.
- **Current until** of a copy written or checked at `fetched_at`:
  fresh → `fetched_at + 60 000`; settled and `fetched_at <` settled at → `fetched_at`
  (already past: the copy may hold data that changed before its event settled); settled
  otherwise → next unsettled from, or `Number.MAX_SAFE_INTEGER` when there is none.
- A copy is used with no request while `now < current until`. A copy past it is not drawn:
  the page waits for current data and draws once. So a settled copy is drawn at once only
  when it was last checked at or after the moment its data settled; afterwards the page
  checks the file in the background (at most once per 60 s per logical path), writes the
  store and the hint, and does not redraw. A file with no windows has no settled at: its
  copy is always drawn at once. Each copy taken while its event was unsettled, or before
  it began, costs one waiting load after the event settles; no page redraws.
- Where a page's windows come from (no extra request):

| file | windows |
|---|---|
| `event/{key}` | the event's own window (2.1), from `event.start_date`, `event.end_date` |
| `team_years/{CURR}.limit=100.metric=epa`, `team_years/{CURR}`, `team_years/{CURR}.part={start}`, `home/listing`, `home/live` | the file's `unsettled` field |
| `team/{n}` on the current-season team page | the season windows of that team's season part (stored or arriving); none known → fresh |
| `team/{n}` on any other page (past or trailing season team page, Compare) | settled |
| `events/{Y}` | the season windows (2.2) of the events it holds: fresh while one of them is unsettled (it shows their live state); a past season's windows all lie behind `now`, so its list is settled |
| `upcoming_matches.*`, `noteworthy_matches/{CURR}` | none known (live lists; the files hold no windows): fresh |
| every other file (`teams/all`, `events/all`, every file of a past season, …) | settled |

### 2.4 Shared vectors

`backend/tests/data/freshness_vectors.json`, committed at step 0 (section 8.1); the backend
and frontend suites both check it, and the backend also checks `trailing.py` against
`trailing_close`.

## 3. Prepared files

All bodies are zlib-compressed JSON (`application/octet-stream`, no `Content-Encoding`)
unless marked as an image. "R2" is the data address's bucket; "Google" is Google's storage,
whose layout the older builds read.

### 3.1 New and changed files

| logical path / R2 key | addressing | `Cache-Control` written | shape | written by | read by |
|---|---|---|---|---|---|
| `live/{path}.bin` for each path of the live set | fixed address, ETag validator, read with `cache: "no-cache"`; absent (404) when not in the live set | `public, max-age=60` | byte-identical to the version the index names | `site_store.sync_live_copies` (3.3); R2 only | event and match pages (unsettled events), current-season team page (season part, unsettled events), default Teams view (top-100), head script |
| `live/_record.bin` (the copy record) | fixed, read by the backend only | `private, max-age=0` | `{"copies": {"event/2027casf": "v2/event/2027casf.3f9a0c1b2d4e", …}}` | `sync_live_copies` | `sync_live_copies` |
| `team_years/{CURR}.part={start}`, 11 starts of `TEAM_PART_STARTS` | versioned in the index (`v2/…{hash}`), plus its live copy | versioned: immutable | `{"year": <year object>, "start": 4000, "team_years": [<row>…], "unsettled": [[from, until]…], "event_windows": {"2027casf": [from, until], …}}`; a row is today's `team_years` row plus `"event_keys": ["2027casf", …]` (sorted, the team's events of the season); rows in the season list's order; a team in the range with no season entry has no row; `event_windows` maps every event the rows name to its window (2.1, `event_window`), leaving out an event without two valid dates (fresh by the rule); the page reads each such event by one request, an unsettled one at its live copy and a settled one through the index. A part without `event_windows` (written before it) is read by its season windows alone | `storage.write_objs` | current-season team page |
| `team_years/{CURR}.limit=100.metric=epa` | as today, plus its live copy | as today | today's shape plus `"unsettled"` | `write_objs` | default Teams view, current season |
| `team_years/{CURR}` | as today (versioned, through the index) | as today | today's shape plus `"unsettled"` | `write_objs` | Teams page (non-default view, and after an action needs it); Compare |
| `team_years/{Y}.limit=100.metric=epa` for every past and trailing season | trailing: versioned in the index; past: `hist/{e}/…` | as today for each layout | today's top-100 shape, no `unsettled`: the season's rows that `_read_team_years` keeps, the 100 of highest `epa`, ties in input order | `storage.render_site_blobs` (so `publish_past_year` and the trailing publish) | default Teams view for that season |
| `home/listing`, `home/live` | fixed, as today | as today | today's shape plus `"unsettled"` (current season windows); the probe-only rewrite of `home/live` keeps the field | `src/site/home.py` | home page |
| `icon_sheets/{year}/{start}` (sheet index) | fixed address, read without `no-cache` | `public, max-age=86400` | `{"year": 2027, "start": 4000, "size": 40, "cols": 32, "sheet": "icon_sheets/2027/4000.3f9a0c1b2d4e", "teams": {"4414": [0, 1], "4400": [1, 0]}}`: value `[slot, white]`, `white` 1 or 0 | `src/google/icons.py` | every page that draws a team icon |
| `{sheet}.webp`, e.g. `icon_sheets/2027/4000.3f9a0c1b2d4e.webp` (image) | immutable, content-hashed name (first 12 hex of SHA-256 of the image bytes), a fixed address outside every epoch | `public, max-age=31536000, immutable`; `Content-Type: image/webp` | lossless WebP, `cols` × `ceil(n / cols)` cells of `size` × `size` px, transparent where empty | `icons.py`, R2 and Google, before its sheet index; a sheet no sheet index names and older than 48 hours is deleted from both by the icon job | every page that draws a team icon |

### 3.2 Files kept for older builds

These keep being written exactly as today and are no longer read by this build's pages:
`team_to_events`, `icons/{year}/{start}` (the data-URI icon files). Everything else the
older builds read keeps its name and every field (fields are only added).

### 3.3 Live copies: how they are kept

```python
# site_store.py
LIVE_PREFIX = "live/"
LIVE_CACHE = "public, max-age=60"
RECORD_KEY = "live/_record.bin"
def live_key(path: str) -> str: ...                       # "live/" + path + ".bin"
def desired_live_copies(
    blobs: dict[str, str],                                # manifest.blobs (Google's full map)
    events_by_year: dict[int, list[dict]],                # live years' events: key, start_date, end_date
    curr_year: int, now_ms: int,
) -> dict[str, str]: ...                                  # pure: live-set path -> versioned key
def sync_live_copies(manifest, now_ms: int | None = None) -> dict[str, int]: ...  # {"copied", "deleted"}
class FakeMirror:  def copy(self, src: str, dst: str, cache_control: str) -> None: ...
class R2Mirror:    def copy(self, src: str, dst: str, cache_control: str) -> None: ...
def put_image(key: str, data: bytes) -> bool: ...         # R2 then Google at `key` (".webp" included),
                                                          # image/webp, immutable; False when Google has it
```

`sync_live_copies`: reads the copy record (absent: empty) and the live years' event lists
(`events/{CURR}` and `events/{trailing}` from Google, through `manifest.blobs`); computes
the desired live set (`team_years/{CURR}.limit=100.metric=epa`, the 11
`team_years/{CURR}.part={start}`, and each `event/{key}` of a live year unsettled at `now`);
copies R2 `{key}.bin` to `live/{path}.bin` server-side (S3 `CopyObject`,
`MetadataDirective=REPLACE`, `Cache-Control: public, max-age=60`,
`Content-Type: application/octet-stream`, 32 at a time) for every path whose versioned key
differs from the record; deletes `live/{path}.bin` for every recorded path no longer
desired; then writes the record. It runs after each `manifest.bin` write (end of
`publish_index`) and at the start of every gate call (`GET /v3/site/update_curr_year`,
under `PIPELINE_LOCK.try_hold()`, skipped when busy). A failed copy or delete raises
`MirrorWriteError` and leaves the record unchanged for that path, so the next run (at most
one five-minute tick later) repeats it. With nothing to change it reads three objects (the
record and two event lists) and writes nothing. Mirror mode `off`: nothing.

**Objects written per refresh, worst case:** one copy per live-set file whose version
changed in that refresh, at most the unsettled events (tens in a busy week of the season)
plus 12 (11 season parts and the top-100 file); one delete per event that became settled
since the last run; one record write. A new process, a ship or a reprocess job copies
nothing already current.

**The 404 at the edge.** An event outside the live set answers 404 at its live address.
Cloudflare caches a 404 from R2 without `Cache-Control` for 3 minutes at each edge
location (documented default, not yet seen on this account; `check-prepared` records
`cf-cache-status` of a repeated 404), so a settled event costs at most one bucket read per
3 minutes per edge location, whatever the number of visitors. The same cache can hide a
new live copy for up to 3 minutes; the page then continues through the index (a probe), so
nothing breaks.

### 3.4 Season windows in the backend

```python
# backend/src/site/freshness.py  (new; stdlib only)
def event_window(start_date: str, end_date: str) -> tuple[int, int] | None: ...  # None: invalid dates
def season_windows(events: list) -> list[list[int]]: ...   # events: objects or dicts with key, start_date, end_date
```

### 3.5 The declared list

`backend/tests/data/prepared_files.json` as committed at step 0 (section 8.2). Resolve
kinds added: `"live"` (versioned in the index and a live copy at all times, byte-identical
to the versioned object); `"live_while_unsettled"` (versioned in the index, and a live copy
exactly while the event is unsettled). Page kind added: `"older_builds"` (read only by
builds before this change). `year_from_path` gains `^icon_sheets/(\d{4})/\d+$` on both
sides, and the shared vectors two entries (section 8.3).

## 4. Frontend data layer

### 4.1 `src/api/core/freshness.ts` (new, import-free)

```ts
export type UnsettledWindow = [number, number];
export const FRESH_MS = 60_000;
export const SETTLED_UNTIL = Number.MAX_SAFE_INTEGER;
export function eventWindow(startDate: string | null | undefined, endDate: string | null | undefined): UnsettledWindow | null; // null: malformed
export function isFresh(windows: UnsettledWindow[] | null, now: number): boolean;   // null: true
export function nextUnsettledFrom(windows: UnsettledWindow[], now: number): number | null;
export function currentUntil(windows: UnsettledWindow[] | null, fetchedAt: number, now: number): number;
export function trailingCloseMs(trailingYear: number): number;
export function isLiveYearAt(year: number, currYear: number, now: number): boolean;
```

### 4.2 `src/api/core/resolve.ts`, `src/api/core/paths.ts`

```ts
// resolve.ts
const FIXED_PREFIXES = ["home/", "icons/", "icon_sheets/"];
export function liveKey(path: string): string;  // fixed paths unchanged; otherwise "live/" + path
// paths.ts
paths.yearTeamYears(year, limit, currYear)  // limit 100 → "team_years/{year}.limit=100.metric=epa" for every season
paths.seasonPart(year: number, start: number) => `team_years/${year}.part=${start}`
paths.iconSheetIndex(year: number, start: number) => `icon_sheets/${year}/${start}`
export type Address = "fixed" | "index" | "probe";
export function addressFor(path: string, currYear: number, now: number, heldFresh: boolean | null): Address;
// "fixed": home/*, team_years/{currYear}.limit=100.metric=epa, team_years/{currYear}.part={s},
//          event/{key} of a live year when the held copy is fresh (heldFresh === true);
// "probe": event/{key} of a live year with no held copy (heldFresh === null);
// "index": everything else, including team/{n} and every held settled event.
```

### 4.3 `src/api/core/reader.ts`

```ts
export type Reader = {
  read<T>(path: string): Promise<Fetched<T>>;                 // as today
  readWithAddress<T>(path: string): Promise<{ result: Fetched<T>; address: string | null }>;
                                                              // read, with the URL it read (null: none resolved)
  resolve(path: string): Promise<string | null>;              // the URL the current index gives, or null
  readLive<T>(path: string): Promise<Fetched<T>>;             // GET ${bucket}/${liveKey(path)}.bin, cache "no-cache"
  readProbe<T>(path: string): Promise<{ result: Fetched<T>; address: string | null }>;
                                                              // only for an event the page holds nothing about
                                                              // live copy and index together; the versioned
                                                              // read starts once the index is in hand unless
                                                              // the live copy has already answered 200; a 200
                                                              // wins and the versioned body is left unread
  readFixed<T>(path: string, opts?: { revalidate?: boolean }): Promise<Fetched<T>>;
  prefetch(path: string): Promise<void>;                      // resolve through the index and fetch the bytes
                                                              // into the browser's cache; no inflate, no parse
  manifest(): Promise<ManifestJson | null>;
  isLiveYear(y: number): Promise<boolean>;                    // kept; no longer awaited before the store
};
```

`readLive` answers `{ status: "missing", path }` on any non-200.

### 4.4 `src/api/storage.tsx`

```ts
export const version = "v7";                                   // store keys `v7_${path}`
export type Freshness<T> =
  | { kind: "own"; windows: (data: T) => UnsettledWindow[] | null }   // the file holds its windows
  | { kind: "given"; windows: UnsettledWindow[] | null };             // the caller supplies them; null: fresh
export function readFreshOrSettled<T>(path: string, freshness: Freshness<T>): Promise<Fetched<T>>;
export function peekStored<T>(path: string): Promise<{ data: T; fetchedAt: number } | null>;
export function prefetchFile(path: string): Promise<void>;     // reader.prefetch
export function readFixed<T>(path: string, opts?: { revalidate?: boolean }): Promise<Fetched<T>>; // as today
export function iconSheetUrl(sheetKey: string): string;        // `${BUCKET_URL}/${sheetKey}.webp`
export function readImageBlob(url: string): Promise<Blob | null>;
export function earlyHead(): { preconnect: string; script: string };   // for _document.tsx
export function startIntentRead(destination: Destination, gate: Gate): Promise<unknown>; // intent reads
```

**Intent reads** (design: [intent reads](../specs/2026-12-12-intent-reads-design.md)).
`src/api/core/pageReads.ts` holds the one function per page kind that says what a page
reads first: `destinationOf(pathname, currYear)` (null for any page but a team, event or
match page), `readTeamPage(team, year, deps)`, `readEventFile(key, read)` and
`readPageFirst(destination, deps)`; `getTeamYear` and `getEvent` call them, and so does
`startIntentRead`, which reads through `readFreshOrSettled` with the page's own freshness
and is not tracked by the early-read handover. An intent read leaves out only what a page
does after a failed first read (`teams/all`, `events/all`, `readNow` of `team/{n}`).
`src/api/core/intent.ts` starts one when a mouse or pen rests on an in-site link for
`INTENT_DWELL_MS` (80) or presses it, a touch is held there as long or released (a tap),
or keyboard focus shown as focused rests there for `INTENT_FOCUS_DWELL_MS` (300); never on
scrolling. At most one per destination per `FRESH_MS`; at most `INTENT_MAX_REQUESTS` (6)
requests in flight, each file read counted by `maxRequests(path, currYear, now)`
(`core/paths.ts`); none under `saveData` or an `effectiveType` of `2g` or `slow-2g`; none
for the page shown. `readFreshOrSettled(path, freshness, { intent: true })` marks the memo
entry, and a page read sharing it reads again at once if it fails. A team page's move to
the team's last season is `lastSeasonOf`, followed by intent reads too. A fault other than
a failed network read is reported once per visit with `console.warn`.
`src/api/intentReads.ts` listens on the document, installed by `_app.tsx`.

`readFreshOrSettled` order: the in-memory memo (kept while `now < current until`); then
the store; then, when the copy is absent or past its current until, the network by
`addressFor(path, CURR_YEAR, now, heldFresh)` (`heldFresh`: whether the held copy is fresh
at `now`; null without one): `"fixed"` → `reader.readLive`; for a live copy, falling back
to `reader.readWithAddress` on `missing`; for a file at its own fixed address (`home/…`,
`icons/…`, `icon_sheets/…`) there is no fallback, since a read without `no-cache` would take
the browser's own copy as current; `"probe"` → `reader.readProbe`; `"index"` →
`reader.readWithAddress`. An event with no held copy is treated as held when data the
page has used says what it is, so an unsettled event's file is never transferred twice:
its own window decides (from a season part's `event_windows`, or its dates in the season's
event list); else its season's windows (from a season
part, the top-100 file, the season list or home's files): none containing `now` → settled
(index only), one containing `now` → unsettled (live copy only; a 404 there goes on
through the index, a stage later, and the page still draws once). Only an event the page
holds nothing about is probed. A background check that finds the
address unchanged writes the hint. The current-season team page writes `team/{n}`'s hint
again under the windows of the season part it read (`rehint`). A network answer is returned at once; the store write and the
hint write are not awaited. A failed read serves a stored copy of any age, as today. The
background check of a settled copy writes the store and the hint only, never the memo, and
starts after the page's second idle moment (`requestIdleCallback`, else `setTimeout(0)`;
the first can come before the page has drawn). It uses the record the load read. When the
record holds an `address` and the file is read through the index, it asks the index
(`reader.resolve`); the same address names the same bytes, and nothing is read or
written. Otherwise it reads the file once (one inflate and one parse) and writes the
record; it compares nothing. At the first idle moment of a visit the build deletes every
`v6_` store entry once.

Store record at `v7_${path}`: `{ data, fetchedAt: number, checkedAt: number, address?:
string | null }`; `address` is the URL the data was read from through the index (a
versioned or epoch key), null for a live copy or a fixed address.
Hint: localStorage key `statbotics.current.v1:${path}`, value the current until in ms (a
number), written with every store record and every background check.

### 4.5 Early reads

```ts
// src/api/earlyReads.ts (new, import-free)
export const HINT_PREFIX = "statbotics.current.v1:";
export const EARLY_GLOBAL = "__statboticsEarly";
export const EARLY_SCRIPT_MAX_BYTES = 1200;
export function earlyRequests(
  loc: { pathname: string; search: string; hash: string },
  now: number,
  hint: (path: string) => number | null,
  cfg: { bucket: string; currYear: number }
): string[];                         // absolute URLs to request with cache "no-cache"
export function earlyScript(cfg: { bucket: string; currYear: number }): string;
// an IIFE, at most EARLY_SCRIPT_MAX_BYTES: for each URL,
// window[EARLY_GLOBAL][url] = fetch(url, { cache: "no-cache" }), in a try/catch
```

A hint is **absent** (no entry), **expired** (in the past) or **current** (in the future).

| page address | early reads |
|---|---|
| `/` | `home/listing.bin`, `home/live.bin`, each unless its hint is current |
| default Teams view, `year` absent or `CURR` | `live/team_years/{CURR}.limit=100.metric=epa.bin` unless its hint is current |
| default Teams view, `year=Y ≠ CURR` | `manifest.bin` unless the hint of `team_years/{Y}.limit=100.metric=epa` is current |
| any other Teams address | `manifest.bin` unless the hint of `team_years/{Y}` is current |
| `/team/{n}`, `/team/{n}/{CURR}` (`n` digits) | `live/team_years/{CURR}.part={start of n}.bin` unless its hint is current; `manifest.bin` unless the hint of `team/{n}` is current |
| `/team/{n}/{Y}`, `Y ≠ CURR` | `manifest.bin` unless the hint of `team/{n}/{Y}` is current |
| `/event/{key}`, `/match/{key}_…`, live year at `now` | hint of `event/{key}` absent: `live/event/{key}.bin` and `manifest.bin`; expired: `live/event/{key}.bin`; current: none |
| the same, not a live year | `manifest.bin` unless the hint of `event/{key}` is current |
| any other | none |

Handover: `storage.tsx` gives the reader a fetch that, for a request with
`cache: "no-cache"` whose URL is in `window[EARLY_GLOBAL]`, takes that promise (deleting the
entry) instead of sending a new request. Each early read is used at most once, and only by
the page's first reads: `makeEarlyHandover` (in `earlyReads.ts`) counts the page's reads
in flight (`readFreshOrSettled`, `readFixed`, `isLiveYear`), and at the first idle moment
with none in flight it deletes every early read not taken. A later request of the same URL
sends its own, so no request receives an answer from the HTML's load.

`src/pages/_document.tsx` (new) puts in `<Head>`, before Next's scripts:
`<link rel="preconnect" href={preconnect} crossOrigin="anonymous" />` and
`<script dangerouslySetInnerHTML={{ __html: script }} />` from `earlyHead()`.

## 5. Icons

- A page maps a team to its icon in three steps: start = `teamPartStart(team)` (as today,
  `num % 65536`); read the sheet index `icon_sheets/{year}/{start}`; `teams[String(team)]`
  gives `[slot, white]` (no entry: placeholder tile). Cell: `col = slot % cols`,
  `row = floor(slot / cols)`.
- Drawn with CSS on a sized box of `d` px: `background-image: url(iconSheetUrl(sheet))`,
  `background-size: (cols × d)px auto`, `background-position: −(col × d)px −(row × d)px`.
  `white` 1 → the dark tile behind it, as today.
- The bubble charts need one image per point: `api/icons.ts` reads the sheet once with
  `readImageBlob`, decodes it with `createImageBitmap(blob)`, crops each needed cell with
  `createImageBitmap(bitmap, sx, sy, size, size)`, draws it on an `OffscreenCanvas` and
  gives `URL.createObjectURL(await canvas.convertToBlob({ type: "image/png" }))`, cached per
  team for the visit.

```ts
// src/components/teamIconLookup.ts (import-free)
export type SheetIndex = { year: number; start: number; size: number; cols: number; sheet: string;
                           teams: Record<string, [number, 0 | 1]> };
export type IconCell = { sheet: string; col: number; row: number; cols: number; size: number; white: boolean };
export function iconCell(index: SheetIndex | null | undefined, team: number): IconCell | null;
export function cellStyle(cell: IconCell, sheetUrl: string, displayPx: number): { backgroundImage: string; backgroundSize: string; backgroundPosition: string };
export function cropRect(cell: IconCell): { sx: number; sy: number; sw: number; sh: number };
// src/api/icons.ts
export function peekSheetIndex(year: number, start: number): SheetIndex | null | undefined;
export function loadSheetIndex(year: number, start: number): Promise<SheetIndex | null>;
export function iconImageUrls(year: number, teams: number[]): Promise<Map<number, string>>;  // bubble charts
```

## 6. Hosting

`frontend/public/_headers`:

```
/*
  Cache-Control: public, max-age=14400
/_next/static/*
  ! Cache-Control
  Cache-Control: public, max-age=31536000, immutable
```

The detach line `! Cache-Control` is documented by Cloudflare for Workers static assets and
not yet seen on this account; the ship check makes it seen (plan, U5.3). Its model for
tests is `frontend/tests/cloudflareHeaders.mjs` (section 8.4).

Carried build files (`docs/superpowers/rig/deploy/site_static.py`, stdlib plus the
`gcloud storage` command). The archive is `--archive gs://$(BUCKET_NAME)/site-builds`,
passed by the Makefile from its `BUCKET_NAME` variable: `files/{encoded path}` and
`builds.json`, a list of
`{"build_id": str, "staged_at": ISO-8601 UTC, "shipped_at": ISO-8601 UTC | null, "files": [path, …]}`.
`builds.json` holds the real paths under `_next/static`; an object's name is its path
percent-encoded with `/` kept (`urllib.parse.quote(path, safe="/")`), because
`gcloud storage` reads `[`, `]`, `*` and `?` in any path as wildcards and the export names
page chunks `[team]` and the like. No gcloud argument holds a wildcard character other
than the `**` that lists the archive.
An absent `builds.json` is an empty list. **Retained builds:** the latest build with a
`shipped_at`, and every shipped build whose next shipped build shipped less than 7 days
ago. An entry with `shipped_at: null` (staged, not confirmed live: it may have gone live
with its `shipped` step failing) is carried until 7 days after the first build after it
shipped.

```
site_static.py stage   --archive A <out_dir>   # before the upload to Cloudflare: list the new build's own
                                               # files (into <out_dir>/.own-static.json), upload those the
                                               # archive lacks, append the build with shipped_at null, then
                                               # copy every retained build's files that out/ lacks
site_static.py shipped --archive A <out_dir>   # after a successful upload: set this build's shipped_at,
                                               # drop builds no longer retained and files no retained build lists
```

Pure functions under test: `retained(builds, now, keep_s) -> list`,
`files_to_carry(builds, own, now, keep_s) -> set[str]`,
`files_to_drop(builds, archive_files, now, keep_s) -> set[str]`.

## 7. New identifiers and file ownership

New identifiers, each derived from a durable id (event key, team number, season): R2 keys
`live/{path}.bin`, `live/_record.bin`, `icon_sheets/{year}/{start}.bin` and
`icon_sheets/{year}/{start}.{hash}.webp`; logical paths `team_years/{year}.part={start}`
and `icon_sheets/{year}/{start}`; store keys `v7_{path}`; localStorage keys
`statbotics.current.v1:{path}`; the global `window.__statboticsEarly`; the archive
`gs://statbotics-staging-site/site-builds/`.

Ownership. Files committed at step 0 are owned afterwards by the unit named here; no other
unit edits them.

| unit | owns |
|---|---|
| U1 backend | `backend/**`, including `tests/data/prepared_files.json`, `tests/data/year_from_path_vectors.json`, `tests/data/freshness_vectors.json`; `docs/superpowers/rig/DATA-REFRESH.md` |
| U2 data layer | `frontend/src/api/**` except `api/icons.ts`; `frontend/src/pages/_document.tsx`; `frontend/tests/fetchers.test.mjs`, `guards.test.mjs`, `yearFromPath.test.mjs`, new `freshness.test.mjs`, `earlyReads.test.mjs`, `store.test.mjs`; `frontend/CLAUDE.md` |
| U3 first view | `frontend/src/pagesContent/**`; `frontend/src/pages/**` except `_document.tsx`; `frontend/src/components/Table/**`; `frontend/tests/tabs.test.mjs`, new `firstView.test.mjs` |
| U4 icons | `frontend/src/api/icons.ts`; `frontend/src/components/TeamIcon.tsx`, `teamIconLookup.ts`, `Figures/Bubble.tsx`; `frontend/tests/teamIcons.test.mjs`, `bubbleIcons.test.mjs` |
| U5 hosting | `frontend/public/_headers`; `frontend/tests/hosting.test.mjs`, `cloudflareHeaders.mjs`; `docs/superpowers/rig/deploy/**` (including `DEPLOY.md`) |
| U6 page suite | `frontend/tests/pages/**`; the `test:pages` script in `frontend/package.json` |

## 8. Step 0

Committed by the coordinator on the build branch before any unit starts, with these two
documents. Afterwards the frontend suite passes; the backend suite passes except
`test_rollover_rehearsal.py`, which fails on the newly declared files until U1 lands
(nothing ships in between).

### 8.1 `backend/tests/data/freshness_vectors.json` (new)

```json
{
  "event_windows": [
    {"start_date": "2027-03-05", "end_date": "2027-03-07",
     "window": [1804154400000, 1804680000000],
     "at": [[1804154399999, false], [1804154400000, true],
            [1804679999999, true], [1804680000000, false]]}
  ],
  "season_windows": [
    {"events": [["2027-03-05", "2027-03-07"], ["2027-03-08", "2027-03-09"],
                ["2027-03-12", "2027-03-14"], ["2027-04-01", "2027-04-03"]],
     "windows": [[1804154400000, 1805284800000], [1806487200000, 1807012800000]],
     "next_from": [[1805284800000, 1806487200000], [1807012800000, null]]},
    {"events": [], "windows": [], "next_from": [[1804154400000, null]]}
  ],
  "trailing_close": [{"year": 2026, "close_ms": 1798444800000},
                     {"year": 2027, "close_ms": 1829980800000}],
  "live_year_at": [
    {"curr_year": 2027, "year": 2027, "now": 1829980800000, "live": true},
    {"curr_year": 2027, "year": 2026, "now": 1798444799999, "live": true},
    {"curr_year": 2027, "year": 2026, "now": 1798444800000, "live": false},
    {"curr_year": 2027, "year": 2025, "now": 1700000000000, "live": false}
  ]
}
```

### 8.2 `backend/tests/data/prepared_files.json` (replaced)

```json
{
  "team_part_starts": [0, 1000, 2000, 3000, 4000, 5000, 6000, 7000, 8000, 9000, 10000],
  "season_kinds": ["current", "trailing", "past"],
  "page_kinds": ["any", "home", "teams", "events", "event", "team", "team_year", "match", "matches", "compare", "older_builds"],
  "files": [
    { "path": "manifest.json", "resolve": { "yearless": "fixed" },
      "pages": ["any"] },
    { "path": "teams/all", "resolve": { "yearless": "manifest" },
      "pages": ["any"] },
    { "path": "events/all", "resolve": { "yearless": "manifest" },
      "pages": ["any"] },
    { "path": "team_to_events", "resolve": { "yearless": "manifest" },
      "pages": ["older_builds"] },
    { "path": "upcoming_matches.limit=20.metric=predicted_time", "resolve": { "yearless": "manifest" },
      "pages": ["matches"] },
    { "path": "upcoming_matches.limit=20.metric=max_epa", "resolve": { "yearless": "manifest" },
      "pages": ["matches"] },
    { "path": "upcoming_matches.limit=20.metric=sum_epa", "resolve": { "yearless": "manifest" },
      "pages": ["matches"] },
    { "path": "upcoming_matches.limit=20.metric=diff_epa", "resolve": { "yearless": "manifest" },
      "pages": ["matches"] },
    { "path": "home/listing", "resolve": { "yearless": "fixed" },
      "pages": ["home"] },
    { "path": "home/live", "resolve": { "yearless": "fixed" },
      "pages": ["home"] },
    { "path": "icons/{year}/{start}", "resolve": { "current": "fixed", "trailing": "fixed", "past": "fixed" },
      "pages": ["older_builds"] },
    { "path": "icon_sheets/{year}/{start}", "resolve": { "current": "fixed", "trailing": "fixed", "past": "fixed" },
      "pages": ["home", "teams", "event", "team", "team_year", "compare", "any"] },
    { "path": "events/{year}", "resolve": { "current": "manifest", "trailing": "manifest", "past": "hist" },
      "pages": ["events"] },
    { "path": "team_years/{year}", "resolve": { "current": "manifest", "trailing": "manifest", "past": "hist" },
      "pages": ["teams", "compare"] },
    { "path": "team_years/{year}.limit=100.metric=epa", "resolve": { "current": "live", "trailing": "manifest", "past": "hist" },
      "pages": ["teams"] },
    { "path": "team_years/{year}.part={start}", "resolve": { "current": "live" },
      "pages": ["team"] },
    { "path": "event/{event}", "resolve": { "current": "live_while_unsettled", "trailing": "live_while_unsettled", "past": "hist" },
      "pages": ["event", "match", "team"] },
    { "path": "noteworthy_matches/{year}", "resolve": { "current": "manifest", "trailing": "manifest", "past": "hist" },
      "pages": ["matches"] },
    { "path": "team/{team}", "resolve": { "yearless": "team_part" },
      "pages": ["team", "team_year", "compare"] },
    { "path": "team/{team}/{year}", "resolve": { "trailing": "team_part", "past": "hist" },
      "pages": ["team_year"] }
  ]
}
```

### 8.3 Year-from-path

- `backend/tests/data/year_from_path_vectors.json`: append
  `{"path": "icon_sheets/2027/4000", "year": 2027}` and
  `{"path": "team_years/2027.part=4000", "year": 2027}`.
- `backend/src/google/year_path.py`: append to `_YEAR_PATTERNS`
  `re.compile(r"^icon_sheets/(\d{4})/\d+$")` with the comment
  `# icon_sheets/Y/{start}: fixed sheet indexes, one per season and team part.`
- `frontend/src/api/yearFromPath.ts`: append to `YEAR_PATTERNS` `/^icon_sheets\/(\d{4})\//`
  with the comment `// icon_sheets/Y/{start}`.

### 8.4 `frontend/tests/cloudflareHeaders.mjs` (new)

```js
// A model of Cloudflare's `_headers` matching for Workers static assets, used by the
// hosting test and the page suite's fake site address. Documented by Cloudflare, not yet
// seen on this account, except the default (seen): rules apply in file order; a pattern
// may hold `*` (any characters); a header set by several matching rules is joined with
// ", "; a line `! Name` removes what the default or earlier rules set; a rule that sets
// Cache-Control replaces the default "public, max-age=0, must-revalidate".
export const DEFAULT_CACHE_CONTROL = "public, max-age=0, must-revalidate";

export function parseRules(text) {
  const rules = [];
  let current = null;
  for (const raw of text.split("\n")) {
    const line = raw.replace(/\s+$/, "");
    const trimmed = line.trim();
    if (!trimmed || trimmed.startsWith("#")) continue;
    if (!/^\s/.test(line)) {
      current = { pattern: trimmed, ops: [] };
      rules.push(current);
      continue;
    }
    if (!current) throw new Error(`header line before any path: ${line}`);
    if (trimmed.startsWith("!")) {
      current.ops.push({ remove: trimmed.slice(1).trim().toLowerCase() });
    } else {
      const i = trimmed.indexOf(":");
      current.ops.push({ name: trimmed.slice(0, i).trim().toLowerCase(), value: trimmed.slice(i + 1).trim() });
    }
  }
  return rules;
}

function matches(pattern, path) {
  const esc = pattern.split("*").map((s) => s.replace(/[.+?^${}()|[\]\\]/g, "\\$&"));
  return new RegExp("^" + esc.join(".*") + "$").test(path);
}

export function headersFor(text, path) {
  const out = { "cache-control": DEFAULT_CACHE_CONTROL };
  let isDefault = true;
  for (const rule of parseRules(text)) {
    if (!matches(rule.pattern, path)) continue;
    for (const op of rule.ops) {
      if (op.remove) {
        delete out[op.remove];
        if (op.remove === "cache-control") isDefault = false;
      } else if (op.name === "cache-control" && isDefault) {
        out[op.name] = op.value;
        isDefault = false;
      } else {
        out[op.name] = out[op.name] ? `${out[op.name]}, ${op.value}` : op.value;
      }
    }
  }
  return out;
}
```

### 8.5 `frontend/tests/fetchers.test.mjs`

In `buildBucket`, the branch `else if (c.how === "manifest")` becomes
`else if (c.how === "manifest" || c.how === "live" || c.how === "live_while_unsettled")`,
and inside it, after the versioned object is set:

```js
      if (c.how !== "manifest") objects.set(`live/${c.path}.bin`, body);
```

The test "every declared file reads from the bucket alone" is unchanged: it reads these
through the index.

### 8.6 `backend/tests/test_declared_list.py`

`KINDS` gains the two resolve kinds of section 3.5:
`KINDS = {"fixed", "manifest", "team_part", "hist", "live", "live_while_unsettled"}`.
