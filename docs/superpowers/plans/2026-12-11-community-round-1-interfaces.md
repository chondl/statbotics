# Community round 1: interface contract

> ## Orchestrator's amendments (Thu 2026-12-10 23:41 PT): these win over everything below and over the spec
>
> They come from a calibration run on the real Cloudflare account
> ([evidence](../specs/2026-12-07-community-round-1/evidence/cloudflare-calibration.md))
> and from the shipping order.
>
> **A1. Shipping order.** The backend ships first, while the PRESENT frontend stays
> deployed and keeps reading Google's storage and the site API. Then every season is
> reprocessed. Then the new frontend goes live as a static site at Cloudflare (ship 2).
> So every backend change must leave the present frontend working: no field it reads is
> removed or renamed in the event, team, team-year, events and team-years files or in
> `/v3/site/*`; the site API routes and `/v3/site/ping/event/{id}` stay; the GCS layout
> (`manifest.json` schema 1 with the full `blobs` map, `v2/…`, `hist/…` under today's
> names) stays exactly as it is.
>
> **A2. Storage: Google stays, Cloudflare R2 is a mirror in a new layout.** Replace 3.1
> with this. `storage.py` keeps writing every object to GCS as today (new objects too:
> `icons/…`, `home/…`, per-season Noteworthy). `backend/src/google/site_store.py` adds
> `mirror_put(key: str, data: bytes, cache_control: str) -> None` and
> `mirror_delete(keys: list[str]) -> None`, called for every site-read object at the same
> point it is written to or deleted from GCS. R2 key = GCS key + `.bin`
> (`v2/event/2026casj.3f9a0c1b2d4e.bin`, `hist/4/event/2025casj.bin`). The R2 index is
> `manifest.bin`: schema 2 with `team_parts` per 3.3, zlib-compressed JSON like every other
> prepared file, `Cache-Control: public, max-age=60`, written last, after the GCS manifest.
> Team part files exist only in R2 (`v2/manifest/teams/{start}.{hash}.bin`). All R2 objects
> are `application/octet-stream` with no `Content-Encoding`. The mirror is on when the
> environment has `R2_ACCOUNT_ID`, `R2_ACCESS_KEY_ID`, `R2_SECRET_ACCESS_KEY` and
> `R2_BUCKET` (S3 API, endpoint `https://{R2_ACCOUNT_ID}.r2.cloudflarestorage.com`, `boto3`
> added to requirements); off otherwise (tests, local), where `mirror_put` records into an
> in-memory fake the tests can read. A failed mirror write raises, so the cycle fails before
> either index is written. No conditional (`If-Match`) write is needed: the pipeline lock
> already makes one writer. BE-3 also writes `backend/scripts/copy_gcs_to_r2.py`: copies
> every existing `v2/…` and `hist/…` object and builds `manifest.bin`, parallel, resumable,
> safe to rerun.
>
> **A3. Frontend addresses.** `BUCKET_URL` for the new frontend is the R2 address
> (`https://data-statbotics.popcornpenguins.com`, a build setting). A resolved URL is
> `${BUCKET_URL}/${key}.bin`; `resolvePath` appends `.bin`. The index is `manifest.bin`.
> The index and `home/live` are fetched with `fetch(url, { cache: "no-cache" })` (Cloudflare
> rewrites their `max-age` for browsers; a conditional request answers 304 cheaply). The
> reader keeps the index in memory for 60 seconds as today.
>
> **A4. Static hosting.** Replace the `_redirects` block of 4.3 with:
>
> ```
> /apikey               /docs/api               301
> /team/:team/:year     /_shell/team-year       200
> /team/:team           /_shell/team            200
> /event/:event_id      /_shell/event           200
> /match/:match_id      /_shell/match           200
> ```
>
> A rewrite target with square brackets answers 307, so FE-1 adds
> `frontend/scripts/postexport.mjs` (run after `next build`) that copies
> `out/event/[event_id].html` → `out/_shell/event.html`, `out/match/[match_id].html` →
> `out/_shell/match.html`, `out/team/[team].html` → `out/_shell/team.html`,
> `out/team/[team]/[year].html` → `out/_shell/team-year.html`; `frontend/public/_headers`
> with `/_next/static/*` → `Cache-Control: public, max-age=31536000, immutable`; and
> `frontend/wrangler.toml` for an assets-only Worker (`[assets] directory = "./out"`,
> `html_handling = "auto-trailing-slash"`, `not_found_handling = "404-page"`, no `main`,
> no routes: the orchestrator adds the route at deploy). `package.json` gains
> `"export": "NODE_ENV=production next build && node scripts/postexport.mjs"`. The
> Dockerfile is left alone. The orchestrator owns `docs/superpowers/rig/deploy/**` for the
> site; BE-3 touches it only for the backend's R2 environment and the five-minute schedule.
>
> **A5. The visitor's place comes from Cloudflare's trace address, not from headers.** The
> mirror's Cloudflare access cannot manage zone rules, so delete the `x-visitor-*` headers
> from 3.5. Every Cloudflare-served site answers `GET /cdn-cgi/trace` (same origin as the
> site, plain text, one `key=value` per line, no Worker) with `colo=SJC`: the airport code
> of the Cloudflare data center serving the visitor. FE-4 owns
> `frontend/src/api/home.ts` `visitorPlace(): Promise<{lat: number; lon: number} | null>`:
> it fetches `/cdn-cgi/trace` (relative URL; this one `fetch(` is allowed by the guard
> because the file is under `src/api/`), reads `colo`, and looks it up in
> `frontend/public/data/colos.json` (`{"SJC": [37.36, -121.93], …}`, a static file made
> once on the development side from Cloudflare's public list of its data centers with
> their coordinates, with its source and fetch date in `frontend/public/data/README.md`),
> loaded only by the home page. Any failure, or a code missing from the table, gives
> `null`; with `null` the rows that start open are the followed teams' events and followed
> events only. A pure, import-free function `parseTraceColo(text: string): string | null`
> is tested. Event coordinates go in the listing file as section 3.5 says.
>
> **A6. Units do not run** `next build`, `yarn build`, `make ship`, any `make reprocess-*`,
> `gcloud`, `wrangler`, or anything that touches production or Cloudflare. They run the
> backend suite, the frontend `node --test tests/*.mjs`, `yarn tsc --noEmit` and
> `yarn lint` only. The orchestrator builds, merges, ships.

Fixes every name, type and file shape that crosses between the seven build units, so
each unit can build alone. What users see is in the
[spec](../specs/2026-12-07-community-round-1-design.md); how each item is built is in the
[implementation overview](../specs/2026-12-07-community-round-1/implementation-overview.md).
Where this file and those disagree on a name or shape, this file wins; on behavior, they
win. Item 10 (Records) and item 14 (team colors) are not built: nothing here mentions
record files, Records boards or FRC Colors.

"(decided here)" marks a name or shape the spec and notes left open.

## 0. Units and conventions

| Unit | Scope |
|---|---|
| BE-1 | Event data: items 1, 9, 12, 15 backend; event `timezone` (item 4/11) |
| BE-2 | Teams and location: items 5, 7 backend (location tables, `ca_half`, icon files, avatar fetch) |
| BE-3 | Publishing: items 16, 17 backend; item 4 files; item 2 backend; R2; manifest split; Noteworthy per season; refresh every five minutes |
| FE-1 | Data layer and hosting: item 16 frontend, item 2 frontend, item 17 frontend, static export, `_redirects` |
| FE-2 | Event and match pages: items 1, 8, 9, 12 frontend |
| FE-3 | Lists: items 5, 6, 7, 11, 13 frontend |
| FE-4 | Home page and help: items 3, 4 frontend |

- Backend JSON is snake_case. Timestamps in files are `datetime.now(timezone.utc).isoformat()`
  strings ending "+00:00", as `manifest.cycle` is today. Match `time` and `predicted_time`
  stay Unix seconds.
- Dates are `"YYYY-MM-DD"` strings in the event's own calendar, as TBA gives them.
- **New-field presence rule** (decided here). Every new key is always written by new code;
  its value is `null` when it does not apply or is not known. A key that is **absent**
  means the file was written before the round (a past season not yet reprocessed). The
  frontend treats absent and `null` the same way: today's rendering for that part.
- A **prepared file** path below is the logical path (as in `manifest.blobs`), not a URL.
- "Live year" = `CURR_YEAR`, or `manifest.trailing_year` while set. "Past year" = any other.

## 1. BE-1: event data

### 1.1 Event: new stored fields

Stored on `Event` (`backend/src/db/models/event.py`, Parquet columns, snapshot), filled
from TBA's event object that `read_tba.get_events` already fetches. Serialized by
`Event.to_dict()`, so they appear in the event file, in `events/{year}`, in the home
listing file (section 3.5) and in the public API's `/v3/event(s)` as added fields.

| Field | Type | Source / rule |
|---|---|---|
| `timezone` | `string \| null` | TBA `timezone`, an IANA name ("Asia/Jerusalem") |
| `playoff_type` | `int \| null` | TBA `playoff_type` (10, 11, 9, 4, 1, 2, 8, 0) |
| `first_event_code` | `string \| null` | TBA `first_event_code`, as TBA gives it (lower case) |
| `webcasts` | `{"channel": str, "date": str \| null}[]` | TBA webcasts with `type == "youtube"` only, TBA's order; `channel` is the video id (decided here) |
| `city` | `string \| null` | TBA `city` |
| `ca_half` | `"norcal" \| "socal" \| null` | Filled by BE-2 (section 2.2); column defined by BE-1 |
| `display_status_str` | `string` | `status_str` with "Elims Ongoing" replaced by "Playoffs Ongoing" (decided here). `status_str` keeps "Elims Ongoing" for the API |

`video` stays as today. Event coordinates are **not** stored on `Event`: they come from
the location tables into the home listing file only (decided here).

### 1.2 Match: new fields

On `Match` (stored where noted) and in `Match.to_dict()`, so in every file that carries
matches (event file, `team/{n}/{y}`, Noteworthy, upcoming) and as added API fields.
`match_name` keeps today's `get_match_name(key)` output (owner choice 13).

| Field | Type | Values |
|---|---|---|
| `display_name` | `string` | The site's name: "Quals 13", "Playoff Match 4", "Playoff Match 4 (Play 2)", "Finals 2", "Finals 4 (Overtime)", "Semis 1 Match 2", "Quarters 2" (2015), "Round Robin Match 7". Computed at serialization from year, the event's `playoff_type`, level, set, match (decided here: name `display_name`) |
| `playoff_round` | `string \| null` | `null` for quals. Double elimination: `"r1"`…`"r5"`, `"finals"`. Bracket formats: `"eighths"`, `"quarters"`, `"semis"`, `"finals"`. Round robin: `"round_robin"`, then `"finals"` (decided here: string codes, not mixed int/string) |
| `bracket` | `"upper" \| "lower" \| null` | Double elimination only |
| `red_alliance`, `blue_alliance` | `string \| null` | Chip text, stored: `"A3"`; division chips `"DAL"`, lengthened until unique within the event. `null` for quals and when the side matches no alliance |

Order within an event file stays by `time`; the frontend orders a playoff group by
`(set_number, match_number)` (TBA's series order).

### 1.3 Event file additions (`event/{key}`, `backend/src/site/event.py` `_read_event`)

Three new top-level keys beside `event`, `matches`, `team_events`, `team_matches`, `year`.
Not in the public API (decided here); the API gets only `record.elim.alliance` and
`is_captain` filled (1.4).

```json
{
  "event": { "key": "2026cancmp", "...": "...", "timezone": "America/Los_Angeles",
             "playoff_type": 10, "first_event_code": "cancmp",
             "webcasts": [{"channel": "dQw4w9WgXcQ", "date": "2026-04-11"}],
             "city": "Fresno", "ca_half": "norcal",
             "status_str": "Elims Ongoing", "display_status_str": "Playoffs Ongoing" },
  "matches": [{ "key": "2026cancmp_sf4m1", "match_name": "Semis 4 Match 1",
                "display_name": "Playoff Match 4", "playoff_round": "r2",
                "bracket": "lower", "red_alliance": "A3", "blue_alliance": "A6", "...": "..." }],
  "alliances": { "complete": true, "division": false, "list": [
    { "number": 1, "name": "Alliance 1", "chip": "A1", "teams": [254, 1678, 604], "backup": null,
      "win_event": 0.998, "record": { "wins": 4, "losses": 0, "ties": 0 } },
    { "number": 2, "name": null, "chip": "A2", "teams": [9470], "backup": { "in": 7419, "out": 5940 },
      "win_event": null, "record": null } ] },
  "playoff_groups": [
    { "round": "r1", "bracket": "upper", "label": "Round 1 · Upper bracket", "note": "loser moves to the lower bracket" },
    { "round": "finals", "bracket": null, "label": "Finals", "note": "best of three" } ],
  "round_1_predictions": [
    { "set_number": 1, "red": 1, "blue": 8, "red_score": 210.3, "blue_score": 150.1, "red_win_prob": 0.82 } ]
}
```

- `alliances`: `null` when TBA has none (`null` answer, or before 2010). `number` is the
  1-based list position (bracket order), never parsed from `name`. `name` is TBA's name or
  `null` (partial lists carry none). `chip` is always set ("A{number}" when `name` is
  null or "Alliance N"). `teams` is TBA's `picks` in order (captain first; a fourth entry at
  division events). `backup` is TBA's `{in, out}` as team numbers, or `null`. `complete`
  is true when the list holds as many alliances as the bracket (8 for type 10, 4 for 11,
  2 for 9) with at least three teams each; false otherwise and for other types.
  `division` is true when any `name` is not "Alliance N".
- `win_event`: a probability 0–1, set only when `complete`, the year is live, playoffs
  are unfinished and `playoff_type` is 10, 11 or 9; otherwise `null`. The frontend formats
  ">99%" / "<1%".
- `record` per alliance: playoff record from its matches (decided here); `null` before
  its first playoff match.
- `playoff_groups`: every group of the event's format in play order, or `null` when
  `playoff_type` is null. The frontend shows the heading `label + " · " + note` (just
  `label` when `note` is null) for a group that has matches, or for `r1` when
  `round_1_predictions` is set; the match page's round line is `label` (decided here:
  heading text owned by the backend, no naming table in TypeScript).
- `round_1_predictions`: `null` unless `win_event` values are set. `red`/`blue` are
  alliance `number`s; red is the higher seed as TBA routes it.

### 1.4 Team event values that change (no new keys)

- `team_events[].epa.stats.pre_elim`: the last qualification match's post value.
- `team_events[].record.elim.alliance`: the alliance's `name`, or "Alliance {number}"
  when TBA gives none; `record.elim.is_captain` filled.
- Offseason team events (item 15): `record.qual.{wins, losses, ties, count, winrate, rps,
  rps_per_match, rank, num_teams}` and `record.total` now filled; the team-year `record`
  still excludes offseason matches.

### 1.5 What a season not yet reprocessed lacks

| Missing in its files | Frontend behavior |
|---|---|
| Event: `timezone`, `playoff_type`, `first_event_code`, `webcasts`, `city`, `ca_half`, `display_status_str` | Being played by the UTC fallback (5.3); no FIRST link; no after-event webcast link; `status_str` shown |
| Match: `display_name`, `playoff_round`, `bracket`, chips | `matchLabel` legacy name; group by `comp_level` as today; no chips |
| Event file: `alliances`, `playoff_groups`, `round_1_predictions` | Alliances tab from `team_events[].record.elim` if set, else not shown; no Win Event |
| Live seasons, events whose TBA etags have not moved since the ship | Keys present, values `null`, until `make reprocess-curr-year` |

## 2. BE-2: teams and location

### 2.1 Location tables (code)

- Script: `backend/scripts/make_location_tables.py YEAR` (decided here). Writes
  `backend/src/data/locations/{year}.json`; raw answers it read go to
  `backend/src/data/locations/evidence/{year}/` (teams-search.json, events-search.json).
  Fails without writing when an answer's shape changes.
- Weekly workflow: `.github/workflows/location-tables.yml`, opens a pull request when a
  table changes.
- Shape (sorted keys, coordinates with 4 decimals):

```json
{
  "year": 2026,
  "source": "es02.firstinspires.org teams/_search, events/_search; Census ZCTA 2020",
  "teams": { "254": "norcal", "4414": "socal" },
  "events": {
    "2026cafr": { "lat": 36.7378, "lng": -119.7871, "ca_half": "norcal" },
    "2026isios": { "lat": 32.0853, "lng": 34.7818, "ca_half": null }
  }
}
```

- Read API (`backend/src/data/locations.py`):
  `load_locations(year: int) -> Optional[Locations]` (None when no table, i.e. before 2026),
  `team_half(loc, team: int) -> Optional[str]`, `event_place(loc, key: str) -> Optional[Tuple[float, float, Optional[str]]]`,
  `apply_locations(objs: objs_type, year: int) -> None` (sets `ca_half` on `Team`,
  `TeamYear`, `Event` of that year), `location_invariants(objs, year) -> List[InvariantResult]` (3.7).

### 2.2 `ca_half` and half rank (decided here: field name `ca_half`, so "half" is never also the bracket half)

| Where | Field | Type |
|---|---|---|
| `Team` (stored, `to_dict`) | `city`, `postal_code`, `ca_half` | `string \| null` |
| `TeamYear` (stored, `to_dict`) | `ca_half` | `"norcal" \| "socal" \| null` |
| `TeamYear` stored | `ca_half_epa_rank`, `ca_half_epa_percentile`, `ca_half_team_count` | int, float, int, nullable |
| `TeamYear.to_dict()` | `epa.ranks.ca_half` | `{rank, percentile, team_count}` or absent when `ca_half` is null |
| `team/{n}` file, `team_years[]` | `ca_half`, `ca_half_epa_rank`, `ca_half_epa_percentile` | as above |
| `Event` | `ca_half` | see 1.1 |
| `TeamEvent`, `Match` | none | filters join through the event or team-year |

Only years from 2026 carry non-null values. Ranks order by `epa` like the district rank.

**Filter values.** `district=norcal` / `district=socal` means `district == "ca" AND
ca_half == value`. Accepted by the public API's `/v3/teams`, `/v3/team_years`,
`/v3/events`, `/v3/team_events`, `/v3/matches`, and by the site's Matches filter
(`db_duckdb/main.py` `_event_filters`, so the two server exceptions accept it). In the
browser, FE-3's `filterData` case compares `datum.ca_half`.

### 2.3 Icon files

- Logical path `icons/{year}/{start}`, served at `${BUCKET_URL}/icons/{year}/{start}`.
  Fixed names, outside `v2/`, outside the manifest, never under `hist/`; garbage
  collection lists only `v2/`, so never sees them.
- `start` is one of `TEAM_PART_STARTS = [0, 1000, 2000, 3000, 4000, 5000, 6000, 7000, 8000, 9000, 10000]`
  (decided here; shared with the manifest's team parts, 3.3). A part holds teams with
  `start <= (num % 65536) < next start`. The list is a constant in
  `backend/src/google/team_parts.py` and `frontend/src/api/core/teamParts.ts`, both checked
  against `team_part_starts` in the declared list (3.2). The builder may change the values
  once, measured on 2026 data, before the first publish.
- Body: zlib JSON, as every prepared file (decided here):

```json
{
  "year": 2026, "start": 4000,
  "teams": {
    "4414": { "icon": "data:image/webp;base64,UklGR...", "white": true },
    "66140": { "icon": "data:image/webp;base64,UklGR...", "white": false }
  }
}
```

- A team with no icon has no key (placeholder). Fallback year, 2018 for older years,
  and packed B-team ids (the key is the packed id, the part is chosen by `num % 65536`)
  are resolved by the backend at build. `white` = under 8% visible ink on white; the
  frontend draws the dark tile `#4b5563` behind it (decided here: the flag, not a
  composited tile).
- `Cache-Control: public, max-age=86400`; R2's ETag answers revalidation. Written with
  `site_store.put_fixed` (3.1) only when the bytes differ. Live years: the daily avatar job.
  Past years: at reprocess (`render_site_blobs` path, written as fixed files, not hist).

## 3. BE-3: publishing

### 3.1 Where objects go

- Site-read objects go to R2 through `backend/src/google/site_store.py` (decided here):
  `site_bucket()` returns a bucket facade with the GCS calls `storage.py` uses today
  (`blob(name)`, `upload_from_string`, `download_as_bytes`, `get_blob`, `list_blobs`,
  `delete_blobs`, generation preconditions mapped to R2 ETag `If-Match`), and
  `put_fixed(key: str, data: bytes, cache_control: str, content_type: str = "application/octet-stream") -> bool`
  (False when the stored bytes are equal) and `get_fixed(key: str) -> Optional[bytes]`.
  Tests use `tests/fake_gcs.py` behind the same facade.
- Site-read: `manifest.json`, `v2/…`, `hist/…`, `icons/…`, `home/…`. GCS keeps
  `tba-cache/`, `state/`, `backups/`, `trailing/`, snapshots, and the Parquet the API loads.
  Parquet objects keep `v2/parquet/…` keys in GCS; their manifest entries stay in
  `manifest.json` (decided here).

### 3.2 Declared list of prepared files

File `backend/tests/data/prepared_files.json` (decided here), beside
`year_from_path_vectors.json`; read by backend tests and by `frontend/tests/*.mjs`.

```json
{
  "team_part_starts": [0, 1000, 2000, 3000, 4000, 5000, 6000, 7000, 8000, 9000, 10000],
  "season_kinds": ["current", "trailing", "past"],
  "page_kinds": ["any", "home", "teams", "events", "event", "team", "team_year", "match", "matches", "compare"],
  "files": [
    { "path": "event/{event}", "resolve": { "current": "manifest", "trailing": "manifest", "past": "hist" },
      "pages": ["event", "match", "team_year"] }
  ]
}
```

`resolve` values: `"fixed"` (URL is the path), `"manifest"` (`manifest.blobs`),
`"team_part"` (the team part file, 3.3), `"hist"` (epoch rule, 3.4). A season kind left
out means the file does not exist for that kind and no page reads it. A yearless file
uses the key `"yearless"` in `resolve`. The full list:

| Path | current | trailing | past | yearless | Pages |
|---|---|---|---|---|---|
| `manifest.json` | | | | fixed | any |
| `teams/all`, `events/all` | | | | manifest | any (navbar search) |
| `team_to_events` | | | | manifest | team_year (current) |
| `upcoming_matches.limit=20.metric={metric}` (4 metrics) | | | | manifest | matches |
| `home/listing`, `home/live` | | | | fixed | home |
| `icons/{year}/{start}` | fixed | fixed | fixed (2018 on; earlier years read 2018's content, written per year) | | home, teams, event, team, team_year, compare, any (search) |
| `events/{year}` | manifest | manifest | hist | | events |
| `team_years/{year}` | manifest | manifest | hist | | teams, compare, team_year (current) |
| `team_years/{year}.limit=100.metric=epa` | manifest | | | | teams |
| `event/{event}` | manifest | manifest | hist | | event, match, team_year (current) |
| `noteworthy_matches/{year}` | manifest | manifest | hist | | matches |
| `team/{team}` | | | | team_part | team, team_year, compare |
| `team/{team}/{year}` | | team_part | hist | | team_year |

Backend test: current cycle, trailing cycle, past publish and window close on a small
fixed year, then every listed path resolves. Frontend tests build their fake bucket from
the same list.

### 3.3 Manifest split

`manifest.json` (gzip, `Content-Encoding: gzip`, `max-age=60`, written last) keeps every
field it has today and adds `team_parts`; `schema` becomes 2. Every `team/{n}` and
`team/{n}/{y}` entry moves out of `blobs` into a part.

```json
{
  "schema": 2, "cycle": "2027-03-20T17:31:02.412000+00:00",
  "hist_epoch": 2, "hist_epochs": { "2025": 4 }, "trailing_year": 2026,
  "chain_pending": false,
  "blobs": { "events/2027": "v2/events/2027.3f9a0c1b2d4e", "...": "..." },
  "team_parts": { "0": "v2/manifest/teams/0.a1b2c3d4e5f6", "1000": "v2/manifest/teams/1000.0f1e2d3c4b5a" }
}
```

- Part logical path `manifest/teams/{start}`, versioned with `versioned_key`
  (`v2/manifest/teams/{start}.{hash}`), immutable cache, zlib JSON (decided here):
  `{"start": 1000, "end": 2000, "blobs": {"team/1678": "v2/team/1678.<hash>", "team/1678/2026": "v2/team/1678/2026.<hash>"}}`.
  `end` is `null` for the last part.
- In Python, `Manifest.blobs` stays the full map; `read_manifest` merges the parts in,
  `update_manifest` writes changed parts (objects first) then `manifest.json` (decided
  here). Garbage collection's referenced set is `blobs` values plus `team_parts` values.
- `hist_epoch` and `hist_epochs` stay in `manifest.json`.

### 3.4 Resolving a path (frontend rule; backend tests use the same rule)

```
resolve(path):
  y = yearFromPath(path)
  if resolve kind is fixed            -> BUCKET_URL/path
  if y is a past year                 -> BUCKET_URL/hist/{max(hist_epochs[y] ?? 0, hist_epoch)}/path
  if manifest.blobs[path]             -> BUCKET_URL/{blobs[path]}
  if path starts "team/"              -> part = team_parts[partStart(num % 65536)]; part.blobs[path]
  otherwise                           -> missing
```

Past-year paths never read a part file or `blobs` (decided here). Grammar additions to
`year_path.py`, `yearFromPath.ts` and `year_from_path_vectors.json`:

| Vector path | year |
|---|---|
| `icons/2026/4000` | 2026 |
| `home/listing`, `home/live` | null |
| `manifest/teams/1000` | null |
| `noteworthy_matches/2019` | 2019 (exists) |

### 3.5 Home page files

Two fixed keys, built by BE-3 for `CURR_YEAR` from in-memory objects; zlib JSON;
`Cache-Control: public, max-age=60`; the browser re-reads with `cache: "no-cache"` so it
sends `If-None-Match`. Candidate events: `CURR_YEAR` events with
`start_date <= utc_today + 5 days` and `end_date >= utc_today - 1 day`, plus the next
events to start (`next`) when none qualifies. The browser decides being played and
listed (5.3).

**Listing file** `home/listing`, rewritten only when its bytes change:

```json
{
  "year": 2027,
  "changed_at": "2027-03-20T17:31:02.412000+00:00",
  "events": {
    "2027cafr": {
      "name": "Central Valley Regional", "city": "Fresno", "state": "CA", "country": "USA",
      "district": null, "start_date": "2027-03-19", "end_date": "2027-03-21",
      "timezone": "America/Los_Angeles", "type": "regional", "week": 3,
      "lat": 36.7378, "lng": -119.7871, "video": "https://www.twitch.tv/firstinspires",
      "teams": [[254, "The Cheesy Poofs"], [1678, "Citrus Circuits"]]
    }
  },
  "next": ["2027isde1"],
  "next_five": [{ "key": "2027isde1", "name": "...", "start_date": "2027-02-28", "week": 1, "state": null, "country": "Israel" }],
  "strength": { "2027isde1": { "rank": 124, "of": 190, "top_8_epa": 1412.0 } },
  "preseason": {
    "first_start_date": "2027-02-28",
    "counts": { "events": 224, "teams": 3838, "rookies": 298, "countries": 31 },
    "weeks": [{ "week": 1, "first_start": "2027-02-26", "last_start": "2027-02-28", "events": 25,
                "types": { "regional": 10, "district": 15 }, "countries": ["Canada", "Israel", "USA"] }],
    "events_by_type": { "regional": 61, "district": 129, "district_cmp": 25, "cmp_division": 8, "cmp_finals": 1 },
    "teams_by_country": { "USA": 3012, "Canada": 210 },
    "championship": { "key": "2027cmptx", "name": "...", "start_date": "2027-04-28", "end_date": "2027-05-01", "city": "Houston", "state": "TX" },
    "first_events": [{ "key": "2027isde1", "name": "...", "start_date": "2027-02-28", "state": null, "country": "Israel" }],
    "top_projected": [{ "team": 1323, "name": "MadTown Robotics", "norm_epa": 1890.4, "first_event": { "key": "2027cafr", "name": "...", "week": 3 } }],
    "last_champions": { "event": "2026cmptx", "teams": [4065, 4414, 1323, 1538] },
    "last_top": [{ "team": 4414, "name": "HighTide", "norm_epa": 2101.2 }]
  }
}
```

`events` holds every candidate and every key in `next`; the live file holds the same keys.
`lat`/`lng` are `null` when the location table lacks the event. `next`, `next_five`,
`strength` and `preseason` are always present (empty or `null` where nothing applies);
names in `last_champions` come from `teams/all` (decided here).

**Live file** `home/live`, rewritten at every refresh check while any candidate is
within its dates (UTC window), including a check that found nothing new:

```json
{
  "year": 2027,
  "changed_at": "2027-03-20T17:31:02.412000+00:00",
  "checked_at": "2027-03-20T17:35:40.118000+00:00",
  "events": {
    "2027cafr": {
      "stage": "quals", "qual_played": 51, "qual_total": 54, "playoff_played": 0,
      "recent": [{ "key": "2027cafr_qm51", "name": "Quals 51", "red": [254, 1678, 604], "blue": [8, 100, 199],
                   "red_alliance": null, "blue_alliance": null, "red_score": 208, "blue_score": 122,
                   "winner": "red", "pred_winner": "red", "red_win_prob": 0.83, "red_score_pred": 190.1,
                   "blue_score_pred": 130.2, "time": 1774029600, "predicted_time": 1774029780, "status": "Completed" }],
      "upcoming": [], "ranking": [[254, 1, 9, 0, 0, 82.4, 3.4]], "champion": null
    }
  }
}
```

- `stage`: `"not_started" | "quals" | "selection" | "playoffs" | "finished"` (decided
  here; `"finished"` once the final is decided).
- A `recent`/`upcoming` entry is a `MatchRowData` (5.4). `recent` is the last three
  matches with a result, plus any match without a result scheduled before the latest
  result that has fewer than three later results; the frontend shows such a match (null
  scores) as "result not in yet". `upcoming` is the next three by `predicted_time`.
- `ranking` rows `[team, rank, wins, losses, ties, epa, rps_per_match]`, one per
  registered team; ordered by `rank`; before a ranking exists `rank` is `null` and rows are
  ordered by EPA (Normalized EPA in place of `epa` before the season's first match;
  decided here).
- `champion`: `{ "chip": "A1", "name": "Alliance 1", "teams": [254, 1678, 604] }` after
  the final, else `null`.
- `checked_at`: the gate's last successful TBA probe; a probe that raises leaves it
  as it was. On a gate tick with nothing new, BE-3 rewrites only `checked_at` in the
  stored live file.
- **Visitor place (believed, calibration first):** a Cloudflare response-header transform
  rule adds `x-visitor-latitude` and `x-visitor-longitude` to responses for `home/live`
  on the blob hostname, listed in `Access-Control-Expose-Headers` (decided here). No
  Worker. If calibration fails, the headers are absent and FE-4 drops "nearest".

### 3.6 Noteworthy per season

`noteworthy_matches/{year}` for every season: current as today; trailing and past
rendered in `render_site_blobs` from in-memory objects by a new
`backend/src/site/noteworthy.py` (`render_noteworthy(objs) -> Dict[str, List[dict]]`),
with exactly today's keys and `Match.to_dict()` rows (no new boards). Filtered Noteworthy
and filtered Upcoming stay server routes, unchanged.

### 3.7 Health checks

- Invariant interface (`backend/src/data/invariants.py`, BE-3):
  `InvariantResult = NamedTuple(name: str, count: int, examples: List[str])`;
  `Invariant = Callable[[objs_type, int], List[InvariantResult]]` (objs, year). BE-1 and BE-2
  supply functions from their own modules; BE-3 registers and runs them at the end of
  each cycle.
- Names: `live_event_past_end_not_completed`, `played_team_without_record`,
  `playoff_team_without_alliance`, `epa_pre_elim_mismatch` (BE-1); `ca_team_without_half`,
  `listed_event_without_coordinates` (BE-2); `manifest_too_large` (BE-3, limit 1,000 entries
  in `manifest.json`).
- Log line, one per failing invariant per cycle:
  `HEALTH FAIL invariant {name} year={year} count={count} examples={k1},{k2},…` (at most 5).
- `/info` adds `"INVARIANTS": {"{name}": {"year": 2027, "count": 3, "examples": ["2027cafr"]}}`
  for the last cycle, `{}` when all pass, `null` before the first cycle. Removed from
  `/info`: nothing.
- The email alert matches `textPayload =~ "^HEALTH FAIL"`.

## 4. FE-1: data layer

### 4.1 Modules

| File | Import-free | Exports |
|---|---|---|
| `src/api/core/fetched.ts` | yes | `type Fetched<T> = { status: "ok"; data: T } \| { status: "missing"; path: string } \| { status: "not_found" }`; `MISSING_DATA_TEXT = "Could not load this page's data"` |
| `src/api/core/teamParts.ts` | yes | `TEAM_PART_STARTS: number[]`; `teamPartStart(num: number): number` (on `num % 65536`) |
| `src/api/core/resolve.ts` | yes | `type ManifestJson`; `type TeamPart`; `resolvePath(path, manifest, part, deps): {kind: "url"; url: string} \| {kind: "need_part"; start: number} \| {kind: "missing"}` with `deps = {bucketUrl, currYear, yearFromPath}` |
| `src/api/core/reader.ts` | yes | `makeReader(deps: {fetch, bucketUrl, currYear, inflate: (b: ArrayBuffer) => string, yearFromPath, now: () => number})` → `{ read<T>(path): Promise<Fetched<T>>; readFixed<T>(path, opts?: {revalidate?: boolean}): Promise<Fetched<T>>; manifest(): Promise<ManifestJson \| null>; isLiveYear(y): Promise<boolean> }` |
| `src/api/storage.tsx` | no | `readPrepared<T>(path: string, ttlSeconds: number): Promise<Fetched<T>>` (IndexedDB TTL cache, serves a stale copy when the fetch fails); `readFixed<T>(path, opts?)`; `isLiveYear(year): Promise<boolean>`; `decompress(buf)`. `query()` and `checkBucket` are gone |
| `src/api/yearFromPath.ts` | yes | unchanged signatures, grammar per 3.4 |
| `src/api/serverExceptions.ts` | no | exactly two: `getFilteredNoteworthyMatches(year: number, f: {country, state, district, elim, week}): Promise<Fetched<NoteworthyData>>`, `getFilteredUpcomingMatches(f: {country, state, district, elim, minutes}, sort: string): Promise<Fetched<UpcomingRow[]>>`. Same server paths as today |
| `src/components/DataStatus.tsx` | no | `DataStatus({ result }: { result: Fetched<unknown> \| null })`: renders the status line for `missing`, nothing otherwise |

Fetchers (existing names; all now return `Fetched`, none reaches the server):

```ts
getEvent(key: string): Promise<Fetched<EventData>>
getTeamEventTeamMatches(team: number, event: string): Promise<APITeamMatch[]>   // [] unless ok
getTeam(team: number): Promise<Fetched<TeamData>>          // TeamData = { team: APITeam; team_years: TeamYearStat[] }
getTeamYear(team: number, year: number): Promise<Fetched<TeamYearData>>
  // not_found when team/{team} loads and its team_years has no entry for year (replaces TeamYearRedirect)
getYearEvents(year: number): Promise<Fetched<EventsData>>
getYearTeamYears(year: number, limit?: 100): Promise<Fetched<TeamYearsData>>
  // limit honored for CURR_YEAR only; other years read team_years/{year}
getTeamYearTeamMatches(year: number, team: number): Promise<APITeamMatch[]>
getMatch(key: string): Promise<Fetched<MatchData>>         // not_found when absent from the event file
getNoteworthyMatches(year: number): Promise<Fetched<NoteworthyData>>       // unfiltered only
getUpcomingMatches(sort: "predicted_time" | "max_epa" | "sum_epa" | "diff_epa"): Promise<Fetched<UpcomingRow[]>>
getAllTeams(): Promise<APIShortTeam[]>;  getAllEvents(): Promise<APIShortEvent[]>   // [] unless ok
```

Removed: `getTeamYears` (`/team/{n}/years`). `TeamYearStat`, `NoteworthyData`
(`{[board: string]: APIMatch[]}`) and `UpcomingRow` (`{match: APIMatch; event_name: string}`)
go in `src/types/data.tsx`. FE-1 adds the new optional fields of sections 1 and 2 to
`src/types/api.tsx` (`APIEvent`, `APIMatch`, `APITeam`, `APITeamYear`) and the event-file
keys to `EventData` (`alliances?`, `playoff_groups?`, `round_1_predictions?`, types
`EventAlliances`, `AllianceEntry`, `PlayoffGroup`, `Round1Prediction`), and fixes
`epa.total_points` to `number` (no `conf`).

A page shows `<DataStatus result={…} />` where its main data would be; `not_found` uses
the existing `pagesContent/shared/notFound.tsx`.

### 4.2 Tests and guards

- Tested modules are import-free, erasable TypeScript, loaded as `../src/…/x.ts` from
  `frontend/tests/*.test.mjs` and run by `node --test tests/*.mjs`. Dependencies come in as
  arguments (as `buildSearchOptions` takes `formatTeam`). This holds for every unit's pure
  logic.
- `tests/fetchers.test.mjs`: `makeReader` with a fake `fetch` serving fixtures built from
  `prepared_files.json` for the bucket origin and throwing for any other origin.
- `tests/guards.test.mjs`: (a) `BACKEND_URL` is imported only by
  `src/api/serverExceptions.ts`, `src/pages/docs/api.tsx` and `src/pages/docs/rest.tsx`
  (decided here: the Swagger iframe page counts as an API page); (b) `serverExceptions.ts`
  has exactly two `export`s; (c) `fetch(` appears in `src/` only under `src/api/`, in
  `src/utils.tsx` (TBA photos) and in `pagesContent/event/[event_id]/worker.ts`.
- `CURR_YEAR` stays in `src/constants.tsx`; every import-free rule takes `currYear` (and
  `now`) as an argument so the rollover tests pass three dates.

### 4.3 Static export: rules for every frontend unit

- `next.config.js`: `output: "export"`, `images: { unoptimized: true }`, no `redirects`,
  `rewrites`, `headers`. Build with `NODE_ENV=production`.
- No `getServerSideProps`, `getStaticProps`, `getStaticPaths`, API routes, middleware,
  `next/headers`. Dynamic pages read `router.query` on the client and wait for
  `router.isReady`. `next/image` only with plain URLs (no optimizer). No
  `fetch(…, { next: … })` options.
- `frontend/public/_redirects` (FE-1):

```
/apikey               /docs/api               301
/event/:id            /event/[event_id]       200
/match/:id            /match/[match_id]       200
/team/:team/:year     /team/[team]/[year]     200
/team/:team           /team/[team]            200
```

## 5. Shared frontend pieces

Each piece has one owning unit; others import it and do not edit it.

### 5.1 Data status and storage helpers — FE-1

- `src/components/DataStatus.tsx` (4.1).
- `src/utils/safeStorage.ts` (import-free; takes the storage object):
  `readJson<T>(storage: Storage | null, key: string, fallback: T): T`,
  `writeJson(storage: Storage | null, key: string, value: unknown): boolean`. Every read and
  write guarded; callers pass `typeof window === "undefined" ? null : window.localStorage`
  inside a try.

### 5.2 Help — FE-4

- `src/components/Help/HelpButton.tsx`: `HelpButton({ panel }: { panel: HelpPanelKey })`;
  owns its open state and renders `HelpPanel`.
- `src/components/Help/HelpPanel.tsx`: `HelpPanel({ panel, open, onClose })`.
- `src/components/Help/TitleLine.tsx`: `TitleLine({ title, panel, centered? }: { title: React.ReactNode; panel: HelpPanelKey; centered?: boolean })`;
  `title` may be empty for the slim line of untitled tabs.
- `src/help/panels.ts` (import-free): `type HelpPanelKey` (union below);
  `getPanel(key: HelpPanelKey, ctx: { year: number; currYear: number; beforeWeek1: boolean }): PanelContent`.
- Keys: `teams.insights`, `teams.breakdown`, `teams.bubble`, `event.insights`,
  `event.breakdown`, `event.qual_matches`, `event.alliances`, `event.playoff_matches`,
  `event.bubble`, `event.simulation`, `event.sos`, `events.summary`, `events.table`,
  `team.overview`, `team.figures`, `team.summary`, `matches.noteworthy`, `matches.upcoming`,
  `compare.this_year`, `compare.all_time`, `match`, `home` (decided here).
- `InsightsTable` (FE-3) gains `help?: React.ReactNode`, drawn at the right end of the title
  bar after the existing icons.
- Wiring: the unit that owns a tab's file puts `TitleLine` or the `help` prop in it (6).

### 5.3 Being played — FE-1 (lands first)

`src/dates/beingPlayed.ts` (import-free):

```ts
localDate(now: Date, timeZone: string): string            // "YYYY-MM-DD"
isBeingPlayed(e: { start_date: string; end_date: string; timezone?: string | null }, now: Date): boolean
  // with timezone: start_date <= localDate(now, tz) <= end_date
  // without: start_date <= utcDate(now + 14 h) && end_date >= utcDate(now - 12 h)
isListed(e: {…same; year: number}, now: Date, currYear: number): boolean
  // year === currYear && (isBeingPlayed || start within 4 days of localDate)
```

Used by the home page (FE-4), the live webcast link (FE-2) and the Events page's Ongoing
group (FE-3). The event page's freshness ping is removed (FE-1).

### 5.4 Matches — FE-2

- `src/components/matchNames.ts` (import-free):
  `matchLabel(m: { display_name?: string | null; comp_level: string; set_number: number; match_number: number }): string`
  (`display_name`, else today's `formatMatch` output, kept here as `legacyMatchLabel` until
  every season is reprocessed);
  `matchPageTitle(m, eventName: string): string` ("Playoff Match 4 - {event} - Statbotics");
  `chipTitle(chip: string, alliances: EventAlliances | null | undefined): string`
  ("Alliance 3", "Daly"; "Alliance N" from "AN" when the list is absent).
- `src/components/matchRow.ts` (import-free): the row type shared with the home live file:

```ts
type MatchRowData = {
  key: string; name: string; red: number[]; blue: number[];
  red_alliance: string | null; blue_alliance: string | null;
  red_score: number | null; blue_score: number | null;
  winner: "red" | "blue" | "tie" | null; pred_winner: "red" | "blue" | null;
  red_win_prob: number | null; red_score_pred: number | null; blue_score_pred: number | null;
  time: number; predicted_time: number | null; status: string;
};
toMatchRowData(m: APIMatch): MatchRowData
winCell(row: MatchRowData, perspectiveTeam: number | null): { text: string; color: "white" | "green" | "red"; mark: "check" | "cross" | null }
```

- `src/components/PhoneMatchRow.tsx`: `PhoneMatchHeader({ valueHeader?: string })`,
  `PhoneMatchRow({ row, perspectiveTeam?, alliances?, value?, onClickHref? }: { row: MatchRowData; perspectiveTeam?: number | null; alliances?: EventAlliances | null; value?: React.ReactNode; onClickHref?: string })`.
  Used by `MatchTable` under 768 px and by FE-4's event cards at every width.
- `src/components/quickLinks.ts` (import-free): `eventLinks(e: APIEvent, now: Date)`,
  `teamLinks(team: number, year: number)` → `{ kind: "tba" | "first" | "webcast"; href: string; live?: boolean }[]`.
  `src/components/QuickLinks.tsx`: `QuickLinks({ links })`. FE-4 uses `eventLinks` for the
  row's Webcast link.

### 5.5 Team icons — FE-3

- `src/api/icons.ts`: `loadIconPart(year: number, start: number): Promise<IconPart | null>`
  via `readFixed` (FE-1); loaded after the page's own data, kept in memory for the visit,
  never awaited by a table. `type IconPart = { year: number; start: number; teams: Record<string, { icon: string; white: boolean }> }`.
- `src/components/TeamIcon.tsx`: `useTeamIcon(team: number, year: number): { icon: string | null; white: boolean }`
  and `TeamIcon({ team, year, size? }: { team: number; year: number; size?: 16 | 20 | 40 })`
  (placeholder until loaded or when absent). FE-4 (home Top 8) and FE-2 (event tables
  it owns, match page) use `TeamIcon`.
- Show team icons checkbox: `localStorage` key `statbotics.showTeamIcons.v1`, JSON boolean,
  default true, through `safeStorage`.

### 5.6 Follow — FE-4

- `localStorage` key `statbotics.follow.v1` (decided here), JSON
  `{ "v": 1, "events": ["2027cafr"], "teams": [6238], "rows": { "2027cafr": "open" } }`.
- `src/home/follow.ts` (import-free): `readFollow(storage)`, `writeFollow(storage, state)`,
  `toggleEvent(state, key)`, `toggleTeam(state, team)`, `setRow(state, key, open: boolean)`.
- `src/components/FollowButton.tsx`: `FollowButton({ kind, id }: { kind: "event" | "team"; id: string | number })`.
  FE-2 places `<FollowButton kind="team" id={team} />` in the team page header.
- `src/api/home.ts` (FE-4, on FE-1's `readFixed` with `revalidate: true`):
  `getHomeListing(): Promise<Fetched<HomeListing>>`,
  `getHomeLive(): Promise<Fetched<HomeLive> & { visitor?: { lat: number; lng: number } | null }>`;
  types in `src/types/home.ts` per 3.5.

### 5.7 Tab row — FE-4

`pagesContent/shared/tabs.tsx`: tab items become
`{ title: string; content: React.ReactNode; aliases?: string[] }`; a hash in `aliases`
selects that tab (FE-2 passes `aliases: ["elim-matches"]` for "Playoff Matches"). Phone
behavior per item 3. Props `loading` and `error` unchanged.

### 5.8 # column — FE-3

`InsightsTable` prop `rankColumn?: boolean` (default false). Rank logic in
`src/components/Table/rankColumn.ts` (import-free).

## 6. Who edits which existing file

Backend paths under `backend/`, frontend under `frontend/src/` unless written in full.
"Region" means the named functions or lines; nobody else edits them.

| File | Owner(s) and regions |
|---|---|
| `src/db/models/event.py`, `match.py`, `team_event.py` | BE-1 (adds `Event.ca_half` for BE-2) |
| `src/db/models/team.py`, `team_year.py` | BE-2 |
| `src/tba/read_tba.py` | BE-1: `get_events`, matches, `get_event_alliances`, rankings. BE-2: `get_teams` (city, postal code), new media readers |
| `src/data/tba.py` | BE-1 (gate, alliances, partial shortcut, status) |
| `src/data/wins.py` | BE-1 |
| `src/data/epa/agg.py` | BE-1: `epa_pre_elim`. BE-2: district-rank block (half rank) |
| `src/data/main.py` | BE-3; BE-2 adds one call to `apply_locations`; BE-1 one call to its playoffs step |
| `src/data/router.py` | BE-3 (gate, stamp, schedule); BE-2 adds the avatar route |
| new `src/data/playoffs.py`, `invariants_event.py`, `tests/fake_tba.py` | BE-1 |
| new `src/data/locations.py`, `src/data/avatars.py`, `src/google/icons.py`, `scripts/make_location_tables.py`, `.github/workflows/location-tables.yml` | BE-2 |
| `src/api/*.py`, `src/api/query.py` | BE-2 (district filter) |
| `src/db_duckdb/main.py` | BE-2: `_event_filters`. BE-3: `_source` (`union_by_name`) |
| `src/site/event.py` | BE-1 (`_read_event`) |
| `src/site/match.py`, `team.py`, `team_year.py` | BE-3 |
| `src/google/*.py`, new `site_store.py`, `team_parts.py`, `src/site/noteworthy.py`, `src/data/invariants.py` | BE-3 |
| `main.py` | BE-3 (`/info`, OpenAPI text, auth removal) |
| `tests/data/year_from_path_vectors.json`, `tests/data/prepared_files.json` | BE-3 |
| `docs/superpowers/rig/**` (Makefile, deploy.sh, DATA-REFRESH.md, Cloudflare config) | BE-3; BE-2 adds the avatar job line to DATA-REFRESH.md |
| `CLAUDE.md`, `backend/CLAUDE.md` | BE-3; others append their own section |
| `frontend/CLAUDE.md`, `next.config.js`, `package.json`, `public/_redirects`, `Dockerfile` | FE-1 |
| `api/*` (except `home.ts`, `icons.ts`), `types/api.tsx`, `types/data.tsx`, `constants.tsx` | FE-1 |
| `pages/apikey.tsx` (delete), new `pages/docs/api.tsx`, `pages/docs/python.tsx` | FE-1 |
| `pagesContent/navbar.tsx` | FE-1: links and phone menu. FE-3: search `Option` render (icons) |
| `pagesContent/blog/intro/main.tsx` | FE-1: the REST link line. FE-4: heading `id`s, collapsed-section hash |
| `pages/blog/**` | FE-4 |
| `pages/index.tsx`, new `pagesContent/home/**`, `api/home.ts`, `types/home.ts` | FE-4 |
| `pagesContent/shared/tabs.tsx` | FE-4 |
| `pages/event/[event_id].tsx` | FE-1: data load, status line, ping removal. FE-2: header (title, quick links) |
| `pagesContent/event/[event_id]/tabs.tsx`, `matches.tsx`, `alliances.tsx` | FE-2 |
| `pagesContent/event/[event_id]/insightsTable.tsx`, `figures.tsx` | FE-3 (icons, # column, help wiring) |
| `pagesContent/event/[event_id]/simulation.tsx`, `sos.tsx` | FE-3 (icons, # column); FE-4: `TitleLine` line only |
| `pages/match/[match_id].tsx`, `pagesContent/match/**` | FE-2 (FE-1: data load lines) |
| `components/MatchTable.tsx`, `components/utils.tsx` | FE-2 |
| `components/Table/**`, `components/Figures/Bubble.tsx`, `components/filter.tsx`, `components/filterConstants.tsx` | FE-3 (FE-3 also renames "Elims Only" to "Playoffs Only") |
| `components/Figures/EventLine.tsx` | FE-1 (drops the unused `BACKEND_URL` import) |
| `pagesContent/teams/**`, `pagesContent/events/**`, `pages/teams/**`, `pages/events/**` | FE-3 (FE-1: data load lines in `pages/*`) |
| `pagesContent/team/main.tsx` | FE-2: quick links, Follow button. FE-3: icon in the title |
| `pagesContent/team/overview.tsx` | FE-2: match table, EPA Change, Record line. FE-3: rank cards block (`ca_half` card) |
| `pagesContent/team/figures.tsx`, `summaryOverview.tsx` | FE-4 (`TitleLine` only) |
| `pagesContent/compare/**` | FE-3; FE-4: `TitleLine` line only |
| `pagesContent/matches/noteworthy.tsx`, `upcoming.tsx` | FE-1: data calls (exceptions). FE-4: `TitleLine` line |

Label renames ("Norm EPA" → "Normalized EPA", "Elim" wording) are made by each file's
owner. FE-1 lands first (data layer, `beingPlayed`, types); FE-2 to FE-4 rebase onto it.

## 7. Contradictions found, and the reading chosen

| # | Conflict | Reading chosen |
|---|---|---|
| 1 | Matches note: being played = freshness window (start − 1 to end + 1, reader's clock). Overview: dates in the event's time zone | Overview (5.3) |
| 2 | Overview item 4 Frontend bullet keeps the ping on load and each re-read; owner's block and spec item 16 remove all pings | No ping |
| 3 | Overview "Home page file" (one file, separate `no-store` stamp object); home note (file in the manifest); owner's block (two fixed files, stamp in the live file) | Owner's block |
| 4 | Owners table: white-avatar tile made by the backend; item 5 owner's block: entry carries a white-avatar flag | Flag; frontend draws the tile |
| 5 | Item 5 Storage/Past seasons/Frontend bullets and prepared-files table: sprites, indexes, `avatars/{year}/{team}.webp`, week cache, in the manifest | Owner's icon files: fixed paths, day cache, outside the manifest |
| 6 | `/apikey` redirect "in `next.config.js`" (overview item 2, New entities); small note says `/api` | `/docs/api`; redirect in `public/_redirects` (export has no redirects) |
| 7 | Records material in the overview's prepared-files table, Rollout steps 3 and 5, Tests row 10, spec item 12's Records boards | Item 10 deferred: ignored |
| 8 | Item 6 depends on item 14 for the unticked state; icons note's FRC Colors credit line | Item 14 dropped: today's light blue dots |
| 9 | Matches note: `match_name` changes in the API; choice 13 keeps it; overview calls the added field "name" | `match_name` unchanged; `display_name` added |
| 10 | Guard allows `BACKEND_URL` in the exceptions module and "the API page"; `pages/docs/rest.tsx` imports it too | Allowed (4.2) |
| 11 | Silent-degradation C1: publish-time `PREPARED_MISSING` and `HEALTH FAIL prepared`; overview/spec moved C1 to item 16 as tests and the ship check | No publish-time prepared check |
| 12 | Spec summary row 1: alliances within five minutes "while anyone has the event's page open", which needs the removed ping | Five-minute scheduled refresh gives it regardless |
| 13 | Overview item 7 Backend bullets (Census tables in the backend, aliases, warning log); its owner's block (location tables as code, `HEALTH FAIL`) | Owner's block |
| 14 | Owners table: B-team icon mapping is backend; parts are by team number | Frontend takes `num % 65536` only to pick the part; backend keys and fills entries |
| 15 | Overview item 16: part sizes measured in the build; spec: team parts split "as the icon files are" | One shared `TEAM_PART_STARTS`, fixed here, adjustable once before first publish |
