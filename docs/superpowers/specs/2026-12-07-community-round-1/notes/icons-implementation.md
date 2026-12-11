# Team icons, team colours and the # column: implementer note

**Superseded in part on Thu 12-10.** The owner replaced this note's icon delivery (one
image per list with an index, per-event files, single icon files) with one set of icon
files per season read by every page. See
[the implementation overview, section 5](../implementation-overview.md#5-team-icons-in-team-lists).
What a user sees is unchanged and approved.

Companion to the design note [icons.md](icons.md). Terms from the design note (team
icon, placeholder, team colours, # column) keep their meaning here. Added here:

- **Avatar**: the FIRST avatar as The Blue Alliance (TBA) serves it, a 40 x 40 PNG.
- **Season sprite**: one WebP image holding every avatar of one season, in a grid of
  40 x 40 cells.
- **Event sprite**: the same for the teams of one event.
- **Sprite index**: a small blob, in the site's usual zlib JSON format, naming the
  sprite's file and giving each team its cell and its team colours.
- **Single icon file**: one avatar as its own WebP file.
- **Standout teams**: on a crowded bubble chart, the teams drawn as icons (at most 150 on
  a computer, 40 on a phone).
- **Dark tile**: the dark grey (`#4b5563`) square behind an avatar drawn in white.

All measurements were taken Mon 2026-12-07 between 23:40 and 23:59 Pacific and Tue
2026-12-08 before 00:10 Pacific. Raw TBA responses are cached in the designer's scratch
folder (`/tmp/claude-1000/s/692560288724/scratchpad/design/icons/tba/<year>/`), which is
temporary.

## 1. What the code does today

Tables:

- `frontend/src/components/Table/Table.tsx:35-52` holds the TanStack sort state and the
  pagination model; `:116` maps the page's rows. Nothing knows a row's position in the
  sorted list.
- `frontend/src/components/Table/InsightsTable.tsx:44-46` filters rows by the search box
  before they reach `Table`; `:95` hands `filteredData` to `CSVLink`, so the CSV is in
  data order, not sort order, and includes every page.
- `frontend/src/pagesContent/teams/insightsTable.tsx:66-72` rewrites `epa_rank` as the
  index in an EPA sort over all teams; `:104-107` renders Number as
  `formatTeamNumber(...)` text.
- `frontend/src/pagesContent/event/[event_id]/insightsTable.tsx:77-80` same Number
  column; `:85-89` the event's Rank column.
- `frontend/src/components/Table/shared.tsx:10-33` `TeamLink` (the Name cell).
  `BreakdownTable.tsx:204-205`, `sos.tsx:157,195`, `simulation.tsx:171,210` render Number
  the same way; `alliances.tsx:90` onwards renders `team1..team4`.
- InsightsTable is used by: Teams Insights and Breakdown, event Insights, Breakdown,
  SOS, Simulation, Alliances, and the events list (`pagesContent/events/insightsTable.tsx`).

Bubble chart, `frontend/src/components/Figures/Bubble.tsx`:

- `:90-96` builds `{x, y, z, num}` per team; `:136-142` sets `labelInt` for the top 50 on
  any axis (Highcharts hides overlapping labels).
- `:166-176` tooltip shows only `{point.num}` and the axis values.
- `:177-182` width `0.9 * window.innerWidth`, height 56.25 % (16:9). Measured: 1152 x 648
  at 1280 wide, 351 x 197 at 390 wide.
- `:216-219` bubble `minSize`/`maxSize` 10/10 for a Constant Z axis, else 1/15. Markers
  are Highcharts' default series colour, `rgba(124,181,236,0.5)` fill, `#7cb5ec` stroke.
- The Teams page chart draws 3,666 points for 2026 (counted in the live SVG).

Header search: `frontend/src/pagesContent/navbar.tsx:32-59` (`WindowedSelect`,
`windowThreshold` 50, custom `Option` from `components/multiSelect.tsx:7-11`); labels come
from `pagesContent/searchOptions.ts:30-36` as `"254 | The Cheesy Poofs"`. Team page title:
`pagesContent/team/main.tsx:87-94`. Compare: `pagesContent/compare/multiYear.tsx:94-107`.

Data delivery: `frontend/src/api/storage.tsx` resolves a logical path through
`manifest.json` (`resolveBucketUrl`, `:64`) to an immutable `v2/…` or `hist/{e}/…` blob,
caches the decoded JSON in IndexedDB with a TTL (`setWithExpiry`, `:77`; `query`, `:178`).
On the backend, `backend/src/google/storage.py:39` sets
`Cache-Control: public, max-age=31536000, immutable` on versioned blobs; `:187-217`
`_publish` uploads, then writes the manifest last. Measured on the live bucket
(`blobs-statbotics.popcornpenguins.com`, Cloudflare in front): `team_years/2026` 629,795
bytes, `teams/all` 95,041 bytes, `event/2026cascmp` 184,088 bytes, all `immutable`,
`cf-cache-status: HIT` on the first two.

One trap: `frontend/src/utils.tsx:66-93` (`readTBA`, `getMediaUrl`) calls TBA from the
browser, one request per team, sequentially, with a key in the bundle. Team icons must
not reuse it: it is exactly the 100-requests pattern the owner ruled out, and it puts
TBA's availability on the page's critical path.

Phone width: the Teams and event pages are already 6 to 7 pixels wider than a 390 pixel
screen (live: `scrollWidth` 397; cause: the tab row). The mockups keep that and add
nothing: 396 on the table pages, 390 on the bubble chart pages.

## 2. Avatars from TBA: what was measured

Source: `GET /api/v3/team/frc{N}/media/{year}`, item with `type == "avatar"`,
`details.base64Image` (verified on 626 teams for 2026). TBA has no bulk avatar endpoint
in API v3 (believed: none is documented that I know of). FIRST's own FRC Events API has
a paged season avatar list (believed, `/{season}/avatars`; not verified, it needs FIRST
API credentials, which are not in this environment). Using it would replace about 3,800
TBA requests per season refresh with a few dozen.

| Figure | Value | How |
|---|---|---|
| 2026 teams with an avatar | 149 of 200 = 74.5 % (95 % interval about 68-80 %) | random sample of 2026 team numbers, seed 6238 |
| Estimated 2026 avatars | about 2,800 of 3,759 real team numbers (2,560-3,010) | the sample's share |
| 2026cascmp teams with an avatar | 58 of 60 (2659 and 10586 have none) | all 60 fetched |
| Bubble chart standout teams with an avatar | 150 of 150 | all fetched |
| Avatar-less teams with an earlier (2025) avatar | 0 of 51 | the sample's teams without a 2026 avatar |
| Unchanged 2025 to 2026 | 50 of 56 (2026cascmp teams with both) | byte comparison |
| 2027 avatars already served | 57 of 60 2026cascmp teams, all identical to 2026 | fetched Tue 12-08 |
| 2017 avatars | 0 of 5; 2018: 4 of 5 | spot check (254, 1678, 4414, 971, 118) |
| PNG size | mean 2,255 B, median 1,729, p90 4,128, max 32,669 | 497 avatars |
| base64 size | mean 3,009 chars | same |
| Format | all 40 x 40; RGBA 389, RGB 90, palette 18; 51 % use transparency | same |
| Avatars drawn in white (under 8 % visible ink on white) | 17 of 497 = 3.4 %, incl. 4414, 1706, 3256, 4322, 701 | composite on white, count pixels differing from white |
| Lossless WebP, one file each | mean 1,200 B | Pillow, method 6 |
| Lossy WebP q80, one file each | mean 878 B | same |
| Sprite, lossy WebP q80, 40 px cells | 699 B per avatar (497 avatars: 347,442 B) | same |
| Sprite, lossless WebP / PNG | 1,397 / 2,064 B per avatar | same |
| Sprite, q60 / 32 px cells q80 | 575 / 576 B per avatar | same |

Season totals, from the estimate of 2,800 avatars: as PNG about 6.3 MB, as base64 about
8.4 MB, as single lossless WebP files about 3.4 MB, as a q80 season sprite about 1.96 MB
(1.8-2.1 MB). An event sprite for 60 teams is about 41 KB.

Match 13, the owner's reference, serves one WebP file per team and season
(`/avatars/2025/4414.webp`, 306 to 1,392 bytes in the sample),
`Cache-Control: public, max-age=31536000, immutable`, 18 pixels on screen: 60 image
requests on its 2026cascmp page. It shows 2025 avatars on that 2026 page.

## 3. Delivery options compared

Figures for the 2026 season; "10 / 100 rows" is the Teams table at page size 10 / 100.

| Option | Event page, first visit | Teams table, 10 / 100 rows | After a sort or filter | Repeat visit | One avatar changes |
|---|---|---|---|---|---|
| A. Single icon files, immutable | 60 requests, about 70 KB | 10 requests, 12 KB / 100 requests, 120 KB | new rows' icons load late (pop-in) | 0 bytes | 1 file |
| B. Season sprite everywhere | 1 request, 1.96 MB | 1 request, 1.96 MB | instant | 0 bytes | whole sprite again |
| C. Avatars embedded in existing blobs (base64) | event blob +83 KB compressed (measured, 58 PNGs), downloaded again on every event update, that is after each match | `team_years/{year}` +about 8 MB | instant | the blob changes hourly in season, so rarely 0 | every blob holding the team |
| D. IndexedDB store | not a delivery format: it caches whatever A, B or C fetched | | | | |
| **E. Recommended: event sprite + season sprite + single icon files** | 1 sprite (41 KB) + 1 index (under 1 KB) | 1 sprite (1.96 MB) + 1 index (31 KB) | instant | 0 bytes | its sprites, rebuilt at most daily |

Notes:

- C is ruled out by the refresh cadence: the event blob is republished after every match
  during an event, and avatars would ride along each time.
- D adds nothing for images: with immutable `Cache-Control`, the browser's HTTP cache
  already makes a repeat visit free, and decoding a WebP is cheaper than reading base64
  out of IndexedDB. IndexedDB stays the store for the sprite index, like every other
  blob.
- E's season sprite is the owner's choice (design note, "Choice for the owner"); the
  fallback is A on the Teams page only.

### Recommended delivery in detail

- **Pipeline step** (backend, believed to fit beside `refresh_teams`): for each live year
  (current and trailing), fetch avatars for the season's teams. Daily with
  `If-None-Match`, plus an unconditional refetch weekly: the backend notes record that TBA
  ETags are not content fingerprints (2026wvrox roster), so a 304 cannot be trusted
  forever. For a team without an avatar that season, use its latest earlier avatar; for
  seasons before 2018, the 2018 avatar. B-teams (packed ids over 65535) use their base
  team's avatar.
- **Light avatars**: at build time, an avatar with under 8 % visible ink on white is
  composited onto the dark tile `#4b5563` inside its cell, so no runtime check is needed.
- **Season sprite**: `avatars/{year}.{hash}.webp`, cells 40 x 40, 64 per row, lossy WebP
  q80, uploaded with the immutable cache header. **Sprite index**: logical path
  `avatars/{year}`, through the manifest like `team_years/{year}`, content
  `{sprite: "<file>", teams: {"254": [cell, fill, ring], …}}`, cell `null` for no avatar.
  Measured on 3,666 2026 teams with real FRC Colors data: 101,890 bytes raw, 31,073 zlib.
- **Event sprite**: `avatars/event/{key}.{hash}.webp` and index `avatars/event/{key}`
  (60 teams: about 41 KB and 672 bytes zlib). Rebuilt only when the event's roster or one
  of its avatars changes, not on every match.
- **Single icon files**: `avatars/{year}/{team}.webp`, lossy q80 (mean 878 B). These
  cannot carry a hash without one in the data that names them, so use
  `Cache-Control: public, max-age=604800` (a week): a changed avatar can take a week to
  show on the team page and in search, which matches how rarely they change. A team
  without an avatar has no file; the 404 shows the placeholder (risk: each such team costs
  one uncached request per visit; Cloudflare can cache the 404 at the edge).
- **Past years**: sprites and indexes go under `hist/{e}/…` with the year's other blobs.
  The season sprite of a past year never changes after the year closes.
- **Browser**: tables draw each team icon as a CSS background on a fixed 20 x 20 (16 on a
  phone) span, `background-image` the sprite, `background-position` from the cell, so a
  table of any size costs the one sprite and no layout shift. The chart cuts the cells it
  needs into object URLs once per session (canvas, `toBlob`, `URL.createObjectURL`):
  60 for an event, at most 150 for the Teams page.
- **Who uses what**: event page (all tabs) the event sprite; Teams page (both tables, the
  chart) the season sprite, fetched after the table's own data so it never delays the
  table; team page, header search, Compare, home page lists of at most 10 teams the
  single icon files. Search uses the current season (`CURR_YEAR`, 2027 today).

## 4. FRC Colors: what was measured

| Figure | Value | How |
|---|---|---|
| API | `GET https://api.frc-colors.com/v1/team?all`, also `/v1/team?team=…` and `/v1/event/{key}`; OpenAPI at `/openapi.json` | README and OpenAPI document, fetched |
| Whole list | 329,287 bytes, 0.31 s, 3,206 teams, every one with colours, 822 verified | fetched once |
| Response headers | `cf-cache-status: DYNAMIC`, no `Cache-Control`, no rate-limit headers | `curl -I` |
| 2026 coverage | 2,912 of 3,759 teams (77 %); 760 verified (20 %) | joined with the 2026 team list |
| 2026cascmp | 60 of 61 teams in its event answer have colours (61 includes 1622, not in our 60); of our 60, 59 | event endpoint |
| Teams without an avatar | 1 of 51 has colours | the 2026 sample |
| Near-white main colour (contrast under 1.5 against white) | 792 of 3,206 | WCAG luminance |
| Main colour under 3:1 against white | 1,232 of 3,206; both colours under 3:1: 211 | same |
| Licence | repository `jonahsnider/frc-colors` is Apache-2.0 (GitHub API); no terms for the data on the site or in the README | read both |

The README says unverified colours are extracted automatically from FIRST avatars. That
explains why teams without an avatar almost never have colours, and why so many main
colours are white: the extraction picks up white backgrounds.

Fetch it in the pipeline, never from the browser: one `?all` request daily, stored in the
sprite index as two hex strings per team. Nothing reaches FRC Colors at page time, and
the chart still works when FRC Colors is down (the previous index stays).

Dot drawing: fill = main colour, ring = second colour, 0.8 px edge `rgba(0,0,0,0.45)`;
when the main colour is near-white and the second is not, swap them. Highcharts draws one
stroke per marker, so the edge needs a custom marker symbol
(`Highcharts.SVGRenderer.prototype.symbols`) or a second, slightly larger dot underneath
(believed; not tried).

## 5. Bubble chart behaviour to build

- Checkbox "Show team icons" under the chart, default on, remembered in `localStorage`
  for both pages. Credit line "Team colours from FRC Colors" shown while it is off.
- Icons on: a second series of at most 150 (computer) or 40 (phone) standout teams,
  chosen as the union of the top k on X and the top k on Y, with k raised until the union
  reaches the limit; recomputed on zoom (`xAxis.events.afterSetExtremes`) over the points
  in view. Everyone else stays as today's dot. Draw order: ascending X + Y, so the
  strongest are on top.
- Image markers: `marker.symbol: "url(<objectURL>)"` with explicit `width`/`height` per
  point. Bubble series size from Z does not apply to image symbols (believed), so with a
  Z column chosen, compute each icon's size in code: area proportional to Z, 12-32 px
  (computer), 8-20 px (phone).
- Hover: enlarge the hovered icon to 40 px (point `mouseOver`/`mouseOut`, `update` of the
  marker size, believed to work), tooltip header with the icon, number and name. Name
  needs `team_name` / `name` in the point data (both rows already carry it).
- On a phone (window under 768 px) the chart height equals its width.
- Labels: today's `labelInt` rule unchanged; data-label `y` offset grows with the icon
  size so the number sits above the icon.

## 6. The # column to build

- A display column, not a data column. Position comes from the sorted, filtered row model
  before pagination and before the search box: compute it in `InsightsTable` from the
  full `currData` sorted with the table's sorting state, then look rows up after the
  search filter. This needs the sorting state lifted out of `Table.tsx:35` into
  `InsightsTable`, or a callback exposing `table.getSortedRowModel()`.
- Ties: competition ranking on the sorted column's displayed (rounded) value, so rows
  that look equal get equal numbers. Without a sort, the table's own default order.
- CSV: `CSVLink` gets the sorted, search-filtered rows with `#` as the first field.
- Enabled by a prop on `InsightsTable`, on for the six tables named in the design note,
  off for Alliances and the events list.

## 7. Risks

- **Season sprite size on a phone**: about 2 MB the first time; the owner's choice.
- **Sprite rebuild churn**: if any of about 2,800 avatars changes, the whole season
  sprite is downloaded again. Rebuild at most daily; in the measured sample 89 % of
  avatars did not change between seasons, so in-season churn is believed to be low.
- **TBA load**: a full season fetch is about 3,800 requests (at 4 per second, 16 minutes).
  Conditional requests make the daily run cheap; the weekly unconditional run is the
  cost. The FRC Events bulk endpoint would remove it (credentials needed).
- **FRC Colors terms**: unstated; see the design note's "Choice for the owner".
- **Highcharts image markers at scale**: 150 SVG `<image>` elements render fine in the
  mockup; Highcharts' handling of per-point `url()` symbols, hover resizing and zoom
  recount is believed, not tried.
- **A white avatar on a team's own coloured background** may look different from what the
  team expects on the dark tile; the 8 % ink threshold is a starting value.

## 8. What I assumed about TBA, and how I know

- Avatars are 40 x 40 PNG in `details.base64Image`: verified on 497 avatars.
- 2027 avatars exist before kickoff and equal 2026's: of 75 teams fetched for 2027, 66
  had an avatar, and all 65 that also had a 2026 avatar were byte-identical (Tue 12-08).
  Believed: FIRST copies an avatar forward when a team registers.
- Avatars start in 2018: 0 of 5 in 2017 and 4 of 5 in 2018 in a spot check; believed for
  all teams.
- No bulk avatar endpoint in TBA API v3: believed.
- ETags not usable as content fingerprints: recorded in `backend/CLAUDE.md` for other TBA
  paths; assumed to hold for media too.
