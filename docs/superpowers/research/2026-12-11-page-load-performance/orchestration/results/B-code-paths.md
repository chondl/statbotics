# B: what each page does before it can draw

Strand B of the page load performance assessment of the site address
(statbotics.popcornpenguins.com). It answers, from the source and the built export, what
the code of each page kind does between navigation and content drawn. Terms are those of
[common.md](../briefs/common.md); this result adds five:

- **request stage**: a set of requests that start together; the next stage starts only
  when a request of this one has answered. The depth of a request chain is its number of
  request stages.
- **the index**: `manifest.bin` at the data address, read by
  `src/api/core/reader.ts:59-71`.
- **team part file**: `v2/manifest/teams/{start}.{hash}.bin`, the index's list of the
  versioned names of `team/…` files for one thousand-team range
  (`reader.ts:73-85`).
- **icon file**: `icons/{year}/{start}.bin`, one season's team icons for one
  thousand-team range (`src/api/icons.ts`).
- **the read path**: `readPrepared` (`src/api/storage.tsx:76-96`) and the reader behind
  it, through which every page's data passes.

All paths below are under `/repos/popcornpenguins/statbotics/frontend/` unless they
start with `harness/` (the project's `harness/` folder).

## Sources and checks

- The built export `out/` (build id `8W_i51Wm-UBGJi5uy4APr`, built Fri 12-11 05:22 PT)
  is what is live: `out/teams.html` is byte-identical to the live `/teams` fetched
  Fri 12-11 07:59 PT, and both name the same build id.
- Script and style sizes: `harness/b-bundle-sizes.mjs` (output `b-bundle-sizes.json`,
  summary `b-bundle-summary.txt`). "gz" is gzip level 6 and "br" brotli quality 11 of
  each file, computed locally; what Cloudflare actually sends is strand C's. KiB = 1024
  bytes.
- Chunk contents: `harness/b-chunk-contents.mjs` (signature strings) and
  `harness/b-chunk-modules.mjs` (largest webpack modules per chunk).
- Data file sizes: `harness/b-data-sizes.mjs` (output `b-data-sizes.jsonl`,
  `b-manifest.json`), GET requests to the data address Fri 12-11 08:00-08:06 PT, one
  sample per file. Sizes are transfer bytes of the zlib file (the files carry no
  `Content-Encoding`), and the inflated JSON length.
- Event icon needs: `harness/b-event-icons.mjs` (output `b-event-icons.txt`). Data facts
  (rows, seasons, which teams): `harness/b-peek.mjs` (output `b-peek.txt`).
- Decode cost: `harness/b-inflate-timing.mjs` (output `b-inflate-timing.txt`): the
  frontend's own `pako` and `JSON.parse` and a `structuredClone` in Node 24's V8, on a
  container with a CPU quota of 8 CPUs, no slowdown, median of 5 runs per file. These
  are the costs of this machine, not of a browser or of the `phone` profile.
- Nothing here was measured in a browser. Every render, paint and timing claim that
  needs a browser is labelled "believed" and listed in "For strand A's figures to
  settle".

## The shape every data page shares

Every page is an exported HTML file that holds the header, the footer and, for some
page kinds, a frame (year menu, tab row, "Loading data, please wait..."). No page's
HTML holds data. The scripts are all `defer` in `<head>`; hydration runs after the last
one has arrived and executed. Data reads start in `useEffect`, so after hydration. The
data address is a second origin with no `preconnect` or `dns-prefetch` hint in any page
(`b-bundle-sizes.json`, field `hints`: the only hint on data pages is the stylesheet
`preload`).

```mermaid
flowchart TB
  D["document (site address)"] --> S["scripts and stylesheet"]
  S --> H["execute and hydrate"]
  H --> C["connect to the data address"]
  C --> X["IndexedDB check"]
  X --> I["the index (no-cache)"]
  I --> F["data file(s)"]
  F --> P["inflate, parse, IndexedDB write"]
  P --> R["render all tabs"]
  R --> CD["content drawn"]
```

The home page skips the index (its two files have fixed addresses). Team pages add a
team part file and further reads after the index (see "team").

## home (`/`)

**Exported HTML** (`out/index.html`, 20.5 KiB raw, 3.9 KiB gz): header, the intro
("Modernizing FRC Data Analytics…", `pagesContent/home/parts.tsx:14`) and footer. The
event section is empty until data arrives.

**Scripts:** 9 files, 574.5 KiB raw, 178.0 KiB gz, 153.3 KiB br: the shared set (below)
plus `252f366e` (3.3 KiB raw), `291` (34.2 KiB raw, 11.8 KiB gz; the help panels' text,
`components/Help/HelpPanel.tsx` and `src/help/panels.ts`) and the page chunk `index`
(51.0 KiB raw, 15.0 KiB gz). No chart library. The smallest script set of the data
pages.

**Request chain** (`pagesContent/home/main.tsx:51-67`): on mount, `home/listing` and
`home/live` in parallel through `readFixed(…, { revalidate: true })`
(`src/api/home.ts:11-19`). These go straight to the reader (`storage.tsx:100-102`):
no IndexedDB, no index. Both are fetched `cache: "no-cache"` (`reader.ts:51`), so every
load, `repeat` included, costs one conditional request each. At the same time,
`visitorPlace()` (`home.ts:33-44`) fetches `/cdn-cgi/trace` and `/data/colos.json`
(7.9 KiB) from the site address; a `setInterval` re-reads both files every 60 s
(`main.tsx:36,61`).

Sizes (Fri 12-11 08:0x PT): `home/listing` 1,898 B (6,124 B inflated), `home/live`
351 B (1,020 B inflated).

**What is drawn first:** on Fri 12-11 the season is 2027 before its first event
(`first_start_date` 2027-02-28, `b-peek.txt`), so the state is `preseason`
(`main.tsx:131-136`), which needs only `listing` and `now`. Content drawn waits for both
files (`main.tsx:54`, `Promise.all`), not for the visitor's place. In the `listed`
state (events this week), the event list also waits for the follow state, `live`, and
the visitor's place (`main.tsx:91`), so it adds the `/cdn-cgi/trace` and `colos.json`
requests to the chain (same stage as the two files, both on the site address).

**After content drawn:** `TeamCell` (`parts.tsx:102-114`) draws a `TeamIcon` per team
(15 teams in preseason), each loading its icon file (270-404 KiB each for 2027,
`b-data-sizes.jsonl` and "teams" below). The header's search reads `teams/all` and
`events/all` (see "Common to all pages").

```mermaid
flowchart TB
  D["/ document"] --> S["9 scripts, 178 KiB gz"]
  S --> H["hydrate"]
  H --> L["home/listing (no-cache)"]
  H --> V["home/live (no-cache)"]
  H --> T["/cdn-cgi/trace and colos.json"]
  L --> R["render preseason"]
  V --> R
  R --> CD["content drawn"]
```

**Depth:** 3 request stages (document, scripts, the two files), plus connection setup to
the data address before the third.

## teams (`/teams`)

### Exported HTML

`out/teams.html` (26.3 KiB raw, 4.1 KiB gz): header, the year menu showing 2027, the
title "Teams", the tab row (Insights, Bubble Chart, Figures) and "Loading data, please
wait...". A visitor who arrives with `?year=2026` sees 2027 first: the year comes from
`AppContext` (`layouts/siteLayout.tsx:12`, default `CURR_YEAR` = 2027,
`src/constants.tsx:27`) until the router's query arrives.

### Scripts

20 files, 1,331.0 KiB raw, 417.6 KiB gz, 357.5 KiB br, the largest set after event. The
first view is the Insights table; the chart libraries are there for the hidden tabs:

| chunk | holds | raw KiB | gz KiB | needed for the Insights table |
|---|---|---|---|---|
| `4b358913` | Highcharts core | 293.8 | 98.0 | no (Bubble Chart tab) |
| `666` | highcharts-more, react-csv | 114.6 | 34.2 | react-csv only (a few KiB) |
| `555` | Nivo core and line, react-spring, d3 | 278.0 | 86.2 | no (Figures tab) |
| `324` | TanStack Table core | 50.2 | 12.0 | yes |
| `291` | help panels' text | 34.2 | 11.8 | yes (help buttons) |
| `teams` page chunk | the page | 9.5 | 3.2 | yes |

The three chart chunks are 686.4 KiB raw and 218.4 KiB gz, 52% of the page's gz script
bytes. Nothing in `src/` uses `next/dynamic` or `import()` (grep, no matches), so every
tab's code is in the first load and gates hydration.

### Request chain, current season (scenario: teams, 2027, no query)

`pages/teams/index.tsx:72-100`: an effect reads the season on mount. For the current
season it first reads the top-100 file, then, because `teamYearDataDict` is in the
effect's dependencies, runs again and reads the full season (`index.tsx:79-83`,
`paths.ts:14-18`).

1. `getYearTeamYears(2027, 100)` (`api/teams.tsx:11-16`): `ttlForYear(2027)` answers at
   once for the current year (`reader.ts:121`).
2. `readPrepared` checks IndexedDB (`storage.tsx:82`): opening the database
   (`idb-keyval` `createStore`, first use on the page) and two `get`s in parallel
   (`storage.tsx:53`). Asynchronous; its cost before the first data request is not
   measured.
3. The reader awaits the index (`reader.ts:88`), shared with the header's reads, then
   requests `v2/team_years/2027.limit=100.metric=epa.{hash}.bin` (10,810 B; 88,602 B
   inflated; 100 rows).
4. Inflate and parse on the main thread (`reader.ts:53`, pako via `storage.tsx:30`):
   3.0 ms and 0.8 ms in Node here.
5. `cachePut` is awaited before the result returns (`storage.tsx:88`): two sequential
   IndexedDB transactions (`storage.tsx:63-64`), each waiting for its commit
   (`idb-keyval` `set` resolves on `transaction.oncomplete`).
6. `setTeamYearDataDict` renders all tabs with 100 rows. **Content drawn** is this
   render's paint.
7. The effect runs again and reads `team_years/2027` (407,487 B; 3,299,241 B inflated;
   3,788 rows; pako 20.4 ms, parse 11.1 ms, clone for IndexedDB 26.6 ms here), then
   renders all tabs again with 3,788 rows.

```mermaid
flowchart TB
  D["/teams document"] --> S["20 scripts, 418 KiB gz"]
  S --> H["hydrate"]
  H --> X["IndexedDB check"]
  X --> I["the index (no-cache)"]
  I --> T["top-100 file, 11 KiB"]
  T --> W["IndexedDB write"]
  W --> R["render all tabs, 100 rows"]
  R --> CD["content drawn"]
  R --> F["full season, 407 KiB"]
  F --> R2["render all tabs, 3,788 rows"]
  R --> IC["5 icon files, 1.7 MB"]
```

**Depth:** 4 request stages (document, scripts, index, top-100 file).

The first page of the Insights table shows 10 rows (`components/Table/Table.tsx:49-51`);
each row's `TeamNumberCell` (`components/Table/shared.tsx:38-40`) draws a `TeamIcon`,
which loads that team's icon file (`components/TeamIcon.tsx:18-36`). The first ten 2027
teams (4414, 2056, 1323, 254, 1690, 2910, 1678, 2481, 7769, 27) fall in 5 icon files
(0, 1000, 2000, 4000, 7000): 1,732,200 B. They start after content drawn (the cells
draw a placeholder first) but share the connection with the 407 KiB full-season read.

### Request chain, another season (scenario: teams, `?year=2026`)

- Hydration renders with `year` 2027 (the query is not yet known): the effect reads the
  2027 top-100 file anyway. Next's exported-page query update (`router.replace` with
  `_h: 1` in `next/dist/client/index.js:91-104`) then sets `queryYear`; the filters
  effect sets the year to 2026 (`index.tsx:63-70`) and the data effect reads 2026.
- A non-current season has no top-100 file (`paths.ts:14-18`); the first view waits for
  the full file. `ttlForYear(2026)` awaits the index before IndexedDB is even looked at
  (`storage.tsx:46-49`, `reader.ts:120-124`, `teams.tsx:14`).
- Sizes per season (one sample each, Fri 12-11 08:0x PT):

| season | file | transfer B | inflated B | rows | pako + parse + clone here, ms |
|---|---|---|---|---|---|
| 2027 top 100 | `v2/team_years/2027.limit=100…` | 10,810 | 88,602 | 100 | 3.0 + 0.8 + 1.3 |
| 2027 | `v2/team_years/2027.{hash}` | 407,487 | 3,299,241 | 3,788 | 20.4 + 11.1 + 26.6 |
| 2026 | `v2/team_years/2026.{hash}` | 637,501 | 3,775,696 | 3,666 | 19.4 + 10.7 + 17.4 |
| 2025 | `hist/4/team_years/2025` | 657,742 | 3,903,356 | 3,690 | not run |
| 2024 | `hist/2/team_years/2024` | 555,920 | 3,650,257 | 3,477 | 12.8 + 8.4 + 14.2 |
| 2015 | `hist/4/team_years/2015` | 125,854 | 929,217 | 1,568 | not run |

```mermaid
flowchart TB
  D["/teams?year=2026 document"] --> S["20 scripts, 418 KiB gz"]
  S --> H["hydrate, year 2027"]
  H --> T27["2027 top-100 read, not shown"]
  H --> Q["router query update"]
  Q --> I["the index (no-cache)"]
  I --> X["IndexedDB check"]
  X --> F["team_years/2026, 623 KiB"]
  F --> W["IndexedDB write"]
  W --> R["render all tabs, 3,666 rows"]
  R --> CD["content drawn"]
  R --> IC["11 icon files, 4.3 MB"]
```

**Depth:** 4 request stages, the last carrying 556-658 KiB for seasons 2016-2026.

### What the page computes and draws

Every tab body is mounted at once and hidden with a CSS class
(`pagesContent/shared/tabs.tsx:137-141`), so the first render with data builds:

- **Insights** (`pagesContent/teams/insightsTable.tsx`): sorts the whole season in place
  on every render (`:74-80`, no memo), maps every row to a display row (`:82-108`).
  `components/Table/InsightsTable.tsx` then builds a second TanStack table over every
  row for the sort order and the `#` column (`:92-106`), searches every row (`:108`),
  builds the CSV rows (`:110-114`), and the `Table` builds a third row model with
  paging (`Table.tsx:45-60`). The DOM gets 10 rows (page size 10), about 15 cells each.
- **CSV link** (`InsightsTable.tsx:168`): `react-csv` 2.0.3's `CSVLink` builds the whole
  table as a CSV `Blob` in `componentDidMount` and again in every `componentDidUpdate`
  whose props object changed (always, `node_modules/react-csv/lib/components/Link.js:43-66`),
  then calls `setState`, a further render.
- **Breakdown** (2024-2026 only, `constants.tsx:32`): another `InsightsTable` with its
  own CSV over every row (`pagesContent/teams/breakdownTable.tsx:49-55`).
- **Bubble Chart** (`components/Figures/Bubble.tsx`): filters and maps every row
  (`:185-205`), sorts three copies of the values (`:211-213`), joins a key string of
  every point (`:251`, `:284`), and draws a Highcharts chart of every team that has
  played (`:188-190`, `:398-433`) at an explicit width of 90% of the window
  (`:348`), believed to lay out and draw its SVG even inside the hidden tab. It loads an
  icon file for every thousand-team range among its teams (`:250-253`,
  `TeamIcon.tsx:40-76`). For 2027 before the first event no team has played, so the
  chart is empty and loads no icon files; for 2026 it is 3,666 points and 11 icon files
  (4,335,082 B for 2026, `b-event-icons.txt` row 2026cur; 3,984,742 B for 2027).
- **Figures** (`pagesContent/teams/figures.tsx:7-13`): maps and sorts every row for
  the team menu; `YearLine.tsx:72-73` sorts the season in place again on every render;
  a Nivo `ResponsiveLine` with no data.
- **Re-renders around the first draw:** the filters effect sets a new filters object on
  mount (`index.tsx:69`) and again after the query update; every tab's `useMemo`
  depends on `filters` (`pagesContent/teams/tabs.tsx:27-80`), so each such update
  rebuilds every tab. For 2027 there are two data renders (100 rows, then 3,788).

How long these renders take is not measured here.

## team (`/team/{n}`, `/team/{n}/{year}`)

### Exported HTML

`/team/254` is served from `out/_shell/team.html` through `public/_redirects`
(`/team/:team /_shell/team 200`); `/team/254/2025` from `_shell/team-year.html`. 20.3
KiB raw, 3.7 KiB gz: header and footer only. The page renders `null` until the router
is ready (`pages/team/[team]/index.tsx:21`, `[year].tsx:21`), and then, until a season
has loaded, `NotFound`, which draws an empty block for 1.5 s and then "Team not found"
(`pagesContent/team/main.tsx:85-87`, `pagesContent/shared/notFound.tsx:11-15`). The
team's name, year menu and tab row appear only with the data. A load slower than 1.5 s
after hydration shows "Team not found" before the content.

### Scripts

18 files, 941.6 KiB raw, 290.0 KiB gz, 248.6 KiB br. Includes Nivo (`555`, 278.0 KiB
raw, 86.2 KiB gz), used only by the Figures tab (`pagesContent/team/tabs.tsx:30-39`,
shown when the season has completed matches) and the Summary view's line chart
(`summaryOverview.tsx:7`): 30% of the gz script bytes. `350` (34.3 KiB raw) holds the
team page's own code and react-csv.

### Request chain

`main.tsx:43-79` calls `getTeamYear(team, year)` once the router is ready.
`getTeamYear` (`api/team.tsx:89-99`) first reads `team/{n}` (`getTeam`, `:12-16`),
checks the season is listed (`hasTeamYear`), and only then reads the season. Every
`team/…` name sits in a team part file, so `team/{n}` needs the index, then the part
file, then the file (`reader.ts:87-97`, `resolve.ts:83-89`).

**Scenario: team, current season, team 254 (`/team/254`).** The current season has no
`team/{n}/{year}` file; the page builds it (`team.tsx:20-86`): the whole
`team_years/2027` (407,487 B, 3,788 rows) to find one row (`:31`), `team_to_events`
(19,611 B; 3,788 teams), then every event file the team is entered in (254: 2027caetb,
3,292 B; 2027casnf, 3,428 B), then filters and sorts their matches.

```mermaid
flowchart TB
  D["/team/254 document (shell)"] --> S["18 scripts, 290 KiB gz"]
  S --> H["hydrate"]
  H --> Q["router query update"]
  Q --> X["IndexedDB check"]
  X --> I["the index (no-cache)"]
  I --> P["team part file 0, 10 KiB"]
  P --> T["team/254, 1 KiB"]
  T --> Y["team_years/2027, 398 KiB"]
  T --> E["team_to_events, 19 KiB"]
  Y --> EV["event files, 2 x 3 KiB"]
  E --> EV
  EV --> W["IndexedDB writes"]
  W --> R["render Overview"]
  R --> CD["content drawn"]
```

**Depth:** 7 request stages (document, scripts, index, part, `team/254`, season list and
`team_to_events`, event files). Every IndexedDB write on the way is awaited
(`storage.tsx:88`): `team/254`, `team_years/2027`, `team_to_events` and each event file.

**Scenario: team, a past season, team 254 (`/team/254/2025`), and the trailing season
(`/team/254/2026`).**

```mermaid
flowchart TB
  D["/team/254/2025 document (shell)"] --> S["18 scripts, 290 KiB gz"]
  S --> H["hydrate"]
  H --> Q["router query update"]
  Q --> X["IndexedDB check"]
  X --> I["the index (no-cache)"]
  I --> P["team part file 0, 10 KiB"]
  P --> T["team/254, 1 KiB"]
  T --> Y["team/254/2025, 74 KiB"]
  Y --> R["render Overview"]
  R --> CD["content drawn"]
```

**Depth:** 6 request stages. `team/254/2025` is `hist/4/team/254/2025.bin` (75,766 B;
523,005 B inflated; 81 matches); `team/254/2026` resolves through the same part file
(already held, `reader.ts:77-84`) to `v2/team/254/2026.{hash}.bin` (104,380 B; 747,311
B inflated; 116 matches; pako 2.2 ms, parse 1.6 ms here). The season read waits for
`team/254` only because `getTeamYear` checks `hasTeamYear` first (`team.tsx:90-94`).

**What is drawn:** both tabs (Overview; Figures when there are completed matches) mount
at once (`tabs.tsx:37-42`, `shared/tabs.tsx:137-141`). Overview renders the season's
match table and, in an effect, asks The Blue Alliance's API for the team's photo
(`overview.tsx:71-75`, `utils.tsx:66-91`), a third-party request with a custom header
(believed to need a CORS preflight); it does not hold content drawn. A season with no
entry for the team (before its rookie year) reads `team/{n}` a second time and moves to
the last active season (`main.tsx:62-70`), one more request stage.

## event (`/event/{key}`)

### Exported HTML

`out/_shell/event.html` (20.6 KiB raw, 3.8 KiB gz): header and footer only. The page
draws `NotFound` (empty for 1.5 s, then "Event not found") until the event file arrives
(`pages/event/[event_id].tsx:40-42`); the event's name and tab row come with the data.

### Scripts

21 files, 1,451.8 KiB raw, 452.2 KiB gz, 387.8 KiB br, the largest set of any page kind.
Highcharts (`4b358913`, `666`), Nivo (`555`) and Nivo bar and scatter plot with
react-range (`929`, 73.9 KiB raw, 22.1 KiB gz) are 760.3 KiB raw, 240.5 KiB gz: 53% of
the gz script bytes, for the Bubble Chart, Figures and Simulation tabs. The Simulation
and SOS tabs each start a web worker (`simulation.tsx:62`, `sos.tsx:71`) whose script is
fetched at that moment: one entry chunk per call site (`268.6b873ef896d5b37e.js` and
`647.a62299f89582572f.js`, 2.3 KiB raw each), each loading the simulation code
`102.0c120888021c3b24.js` (11.2 KiB raw) with `importScripts` (read from the chunks'
webpack runtime).

### Request chain

`pages/event/[event_id].tsx:24-28`: after `router.isReady`, `getEvent(key)`
(`api/event.tsx:10-15`). `ttlForYear(year)` (`:12`) awaits the index first for any year
other than 2027 (`reader.ts:120-124`); then IndexedDB; then the reader awaits the index
again (the same promise) and requests the file. A live-season event (2026, 2027) is a
versioned name from the index's `blobs` (578 names, `b-manifest.json`); a past season's
is `hist/{epoch}/event/{key}.bin`, whose epoch also comes from the index
(`resolve.ts:70-78`).

**Scenario: event, a finished 2026 event (`/event/2026cur`).**

```mermaid
flowchart TB
  D["/event/2026cur document (shell)"] --> S["21 scripts, 452 KiB gz"]
  S --> H["hydrate"]
  H --> Q["router query update"]
  Q --> I["the index (no-cache)"]
  I --> X["IndexedDB check"]
  X --> E["event/2026cur, 195 KiB"]
  E --> W["IndexedDB write"]
  W --> R["render all 9 tabs"]
  R --> CD["content drawn"]
  R --> WK["2 workers, 1000 runs each"]
  R --> IC["11 icon files, 4.3 MB"]
```

**Depth:** 4 request stages. `event/2026cur`: 199,221 B; 1,300,532 B inflated; 74 teams,
139 matches, 834 team matches; pako 5.3 ms, parse 3.2 ms here. A smaller finished
event, `2026cmptx`: 23,223 B.

**Scenario: event, an event of a past year (`/event/2024casj`).** The same chain: the
index, then `hist/2/event/2024casj.bin` (109,190 B; 858,199 B inflated; 42 teams, 93
matches). **Depth:** 4 request stages.

**What is drawn with the first data:** all tabs mount in the commit that draws the
Insights rows (`pagesContent/event/[event_id]/tabs.tsx:138-156`,
`shared/tabs.tsx:137-141`): Insights (paged, 10 rows), Breakdown (2024-2026), Bubble
Chart (Highcharts with every team that has played, and an icon file for every
thousand-team range among them: 11 files, 4,335,082 B for 2026cur; 10 files,
3,145,888 B for 2024casj; `b-event-icons.txt`), Qual Matches (the whole qualification
schedule, unpaged, `matches.tsx:107`), Alliances (a `TeamIcon` per team), Playoff
Matches, Figures (Nivo bar, line and scatter charts, `figures.tsx:1-3`), Simulation and
SOS. Simulation and SOS each create a worker and post the whole event object to it on
mount (`simulation.tsx:56-90`, `sos.tsx:65-85`; 1,000 simulated events each), which
costs a structured clone of the event on the main thread per worker (4.3 ms for
2026cur here) and a re-render of each tab when its results arrive. Nivo's `Responsive*`
charts are believed to draw nothing while their tab is hidden (they measure a zero
width); the Highcharts chart is given an explicit width (`Bubble.tsx:348`) and is
believed to draw.

## match (`/match/{key}`)

**Exported HTML** (`out/_shell/match.html`, 19.6 KiB raw): header and footer; `NotFound`
until data (`pages/match/[match_id].tsx:49-51`).

**Scripts:** 10 files, 611.1 KiB raw, 185.3 KiB gz, 159.5 KiB br. No chart library.

**Request chain** (`[match_id].tsx:28-32`): after `router.isReady`, `getMatch`
(`api/match.tsx`) reads the whole event file and picks the match
(`paths.ts:39-60`). `useEventFile` (`pagesContent/match/[match_id]/eventContext.ts:10-23`)
reads the same file again after the first render; `readPrepared`'s memo answers it
without a request (`storage.tsx:74-78`), but its `setEventData` causes a second render
of the page.

**Scenario: match, a 2026 qualification match (`/match/2026cur_qm1`).**

```mermaid
flowchart TB
  D["/match/2026cur_qm1 document (shell)"] --> S["10 scripts, 185 KiB gz"]
  S --> H["hydrate"]
  H --> Q["router query update"]
  Q --> I["the index (no-cache)"]
  I --> X["IndexedDB check"]
  X --> E["event/2026cur, 195 KiB"]
  E --> W["IndexedDB write"]
  W --> R["render match"]
  R --> CD["content drawn"]
  R --> TBA["6 TBA photo requests, one after another"]
```

**Depth:** 4 request stages. A match page downloads its whole event file: 199,221 B for
one match of 2026cur. After content drawn, `ImageRow` asks The Blue Alliance for each of
the six teams' photos one after another (`imageRow.tsx:19-25`, `utils.tsx:93-100`).

## events (`/events`)

**Exported HTML** (`out/events.html`, 25.5 KiB raw): year menu (2027), title, tab row,
"Loading data, please wait...".

**Scripts:** 14 files, 628.3 KiB raw, 193.4 KiB gz. No chart library.

**Request chain** (`pages/events/index.tsx:61-74`): on mount, `getYearEvents(year)`
(`api/events.tsx:7-9`): the index, then `events/{year}` (2027: 13,244 B, 224 events;
2026: 54,324 B, 340 events). **Depth:** 4 request stages. A `?year=` query reads the
current season first, as on teams. Both tabs (Summary, Table) mount at once; Summary
draws every event of the season as a card with a link (`pagesContent/events/summary.tsx`),
unpaged; Table carries a CSV link over every event.

## matches (`/matches`)

**Exported HTML** (`out/matches.html`, 78.9 KiB raw, 5.6 KiB gz, the largest HTML):
both tabs' filter bars and "Loading data, please wait...".

**Scripts:** 13 files, 581.4 KiB raw, 181.0 KiB gz.

**Request chain:** both tabs mount (`pagesContent/matches/tabs.tsx:41-46`) and read at
once: Upcoming `upcoming_matches.limit=20.metric=predicted_time` (10 B, an empty list on
Fri 12-11) and Noteworthy `noteworthy_matches/2027` (70 B), each after the index
(`upcoming.tsx:106-129`, `noteworthy.tsx:138-158`). Without a filter in the address
neither calls the mirror's server: `validateFilters` drops the page's `filterMatches: 15`
default (`components/filter.tsx:12-70`; `pages/matches/index.tsx` sets it), so
`filtered` is false. **Depth:** 4 request stages.

## compare (`/compare`)

**Scripts:** 12 files, 824.8 KiB raw, 257.3 KiB gz; Nivo (`555`) is its content.
**Request chain:** `teams/all` (`pagesContent/compare/tabs.tsx:16`, shared with the
header's read) and the full `team_years/2027` (407,487 B) for the This Year chart
(`singleYear.tsx:15-19`), both after the index. The chart is empty until the visitor
picks teams. **Depth:** 4 request stages.

## blog (`/blog` and its posts)

The text is in the exported HTML (`/blog` 1,055 characters of body text,
`/blog/epa` 16,312), so content drawn can come with shell drawn: after the document and
the stylesheet, before any script. `/blog/epa` and `/blog/sos` add a second stylesheet
(KaTeX, 24 KiB raw) and KaTeX and markdown chunks (`175675d1` 271.5 KiB raw, `311`
334.2 KiB raw; 1,128.8 and 1,102.8 KiB raw of scripts), which do not hold the first
draw because scripts are `defer`. KaTeX fonts (`out/_next/static/media/KaTeX_*`) load
when formulas are drawn. **Depth:** 2 request stages.

## docs (`/docs/api`, `/docs/python`, `/docs/rest`)

`/docs/api` is text in the exported HTML (2 request stages). `/docs/python` and
`/docs/rest` are iframes in the exported HTML (`out/docs/python.html`,
`out/docs/rest.html`): readthedocs.io and `https://api-statbotics.popcornpenguins.com/docs`
(the mirror's server). Their content drawn is the third party's or the mirror's
server's, not this site's.

## not-found (the 404 page)

`pages/404.tsx:9-18`: tries a one-word redirect (`oneWordTarget`), else draws
`NotFound`, which waits 1,500 ms after hydration before drawing "Page not found"
(`notFound.tsx:11-15`). Content drawn is at least 1.5 s after hydration by design.

## Common to all pages

### The shared scripts

Every page loads `webpack` (3.0 KiB raw), `framework` (React DOM, 137.8 KiB raw, 44.4
KiB gz), `main` (Next's runtime and router, 112.9 KiB raw, 32.3 KiB gz), `pages/_app`
(229.4 KiB raw, 71.0 KiB gz) and `_buildManifest`: 486 KiB raw, about 150 KiB gz before
any page code. `pages/_app` holds the header (`pagesContent/navbar.tsx`) with
`react-windowed-select` (react-select, react-window, emotion), the read path (pako,
idb-keyval, the reader; one 52.6 KiB module) and the icons used by the header. The
`polyfills` chunk (89.3 KiB raw) is `nomodule` and is not loaded by current browsers.
All scripts are `defer` (no `async`, no `preload` of scripts).

### The stylesheet and fonts

One render-blocking stylesheet, `46b2637bef86eafc.css` (78.2 KiB raw, 13.8 KiB gz,
Tailwind and DaisyUI), preloaded and linked in `<head>`. It contains
`@import url("https://fonts.googleapis.com/css?family=Roboto")` at byte 899, after other
rules (from `src/styles/base.css:28`, imported after the Tailwind layers in
`globals.css`). An `@import` after other rules is invalid CSS and is ignored, so Roboto
is believed never to load and the body falls back to `sans-serif`
(`base.css:31`); if a browser did honour it, it would be a third-party request in front
of shell drawn. No other web font except KaTeX on two blog posts. The header logo has
a fixed size (`navbar.tsx:95-102`); the footer images are `fill` in sized boxes
(`_app.tsx:69-81`).

### The app wrapper and the header

- `pages/_app.tsx:34-50`: Google Analytics (`gtag/js`) with `strategy="afterInteractive"`:
  a third-party script requested right after hydration, at the same moment as the
  page's first data reads.
- The header (`navbar.tsx:70-76`) reads `teams/all` (95,082 B; 444,983 B inflated;
  8,527 teams) and `events/all` (22,383 B; 182,274 B inflated; 3,090 events) on mount,
  on every page, through the read path (fifteen-minute lifetime,
  `api/header.tsx:9-19`). Its effects run in the same commit as the page's, so after
  the index these two files start together with the page's data file and share the
  data address connection. On the `phone` profile's 9 Mbit/s, 117 KiB is about 0.1 s of
  transfer (arithmetic, not measured). The header then builds the search options for
  11,617 entries (`navbar.tsx:78-81`).
- `SiteLayout` (`layouts/siteLayout.tsx`), which holds the teams and events pages'
  season data and the chosen year, is inside each page component, not in `_app`, so it
  is new on every page change.

### The read path, step by step

1. `readPrepared(path, ttl)` (`storage.tsx:76-78`): the in-memory memo (`api/core/memo.ts`),
   kept for the visit across in-site page changes, answers a read made within the
   file's lifetime.
2. Callers compute `ttl` with `ttlForYear` first (`event.tsx:12`, `events.tsx:8`,
   `teams.tsx:14`, `team.tsx:98`, `matches.tsx:9`). For any year other than 2027 it
   awaits the index (`storage.tsx:46-49`, `reader.ts:120-124`), **before** IndexedDB is
   looked at.
3. `cacheGet` (`storage.tsx:51-59`) reads the expiry and the data together, so an
   expired copy is read out of IndexedDB in full (a structured deserialisation of up to
   about 3.8 MB of JSON's objects for a season list) before the network read starts.
4. The reader (`reader.ts:87-97`) awaits the index (`cache: "no-cache"`, kept 60 s in
   memory, `reader.ts:8-9,59-71`), then a team part file for `team/…`, then the
   file. Inflate (`pako.inflate`, `storage.tsx:30`) and `JSON.parse` run on the main
   thread.
5. `cachePut` (`storage.tsx:61-68`) is awaited before the data reaches the page
   (`:88`): two IndexedDB transactions one after the other, each including a structured
   clone of the value on the main thread (26.6 ms for `team_years/2027` here) and the
   wait for its commit.
6. A failed read falls back to a stale IndexedDB copy (`storage.tsx:91-94`).

Index size: 8,931 B (30,801 B inflated, 578 versioned names), `cache-control: public,
max-age=14400`, fetched `no-cache` so always revalidated.

### Lifetimes, by layer

| layer | what | lifetime | source |
|---|---|---|---|
| HTTP cache | HTML | `max-age=0, must-revalidate` | live `/teams` headers |
| HTTP cache | `/_next/static/*` | 1 year, immutable | `out/_headers` |
| HTTP cache | versioned data files, `hist/…` | 1 year, immutable | `b-data-sizes.jsonl` |
| HTTP cache | the index, `home/…` | 4 h, but fetched `no-cache` | `reader.ts:51,62` |
| HTTP cache | icon files | 1 day, not revalidated by the code | `icons.ts:12-20` |
| IndexedDB | live-season files | 60 s | `storage.tsx:45-49` |
| IndexedDB | past-season files | 1 h | `storage.tsx:48` |
| IndexedDB | `team/{n}`, `team_to_events`, upcoming | 60 s | `team.tsx:13,27`, `matches.tsx:16` |
| IndexedDB | `teams/all`, `events/all` | 15 min | `header.tsx:9` |
| memory | memo of read results | the same lifetimes, for the visit | `storage.tsx:74` |
| memory | the index | 60 s | `reader.ts:9` |
| memory | team part files, icon files | the visit | `reader.ts:45-46`, `icons.ts:17` |

### Repeat loads

A `repeat` load revalidates the document (one request stage) and takes the scripts from
the HTTP cache. Then:

- **Within the file's IndexedDB lifetime** (60 s live, 1 h past): a current-year read
  (teams 2027, events 2027) needs no network after hydration. Any other year still
  waits for the index first (`ttlForYear`, step 2 above), one request stage, even
  though the copy in IndexedDB is fresh. Team pages wait for nothing from the network
  only if `team/{n}` (60 s) and the season are both fresh.
- **After it:** the index is revalidated (one request stage, a 304 when unchanged), the
  expired copy is read out of IndexedDB and discarded, the file comes from the HTTP
  cache when its versioned name is unchanged, and it is inflated, parsed and written to
  IndexedDB again.
- Home revalidates both files every time (one request stage).

### In-site loads

- `next/link` prefetches a linked page's chunks when the link enters the viewport (Next
  13.5.5 pages router, production). Dynamic pages (`/team/[team]`, `/event/[event_id]`)
  are resolved through `_buildManifest`'s route list, so their chunks prefetch; the
  `_shell` rewrites apply only to document requests and are not involved. Static pages
  have no data files (`_ssgManifest` is empty), so only scripts are prefetched. The
  header's search navigates with `router.push` (`navbar.tsx:84-86`), which has no
  prefetch: the target page's scripts are fetched on choice when not already held.
- The header stays mounted, so `teams/all` and `events/all` are not read again.
- Data: the memo answers within the file's lifetime; after it, the read path runs as on
  a repeat load. Season data held in `SiteLayout` is lost on every page change (see
  above); the memo is what saves the request.
- The dynamic page's query is known at once on a client-side change, so there is no
  query update step.

## What delays content drawn, by reference

Each item: what it is, where, and which page kinds it affects. "Measured" means a
figure in this document comes from a harness file; the rest is read from the code.

1. **Data reads start only after all scripts have arrived, executed and hydrated**:
   every page kind with data (reads in `useEffect`; scripts `defer`). Measured script
   bytes: 178-452 KiB gz per page kind.
2. **Code for hidden tabs is in the first load**: teams (52% of gz script bytes), event
   (53%), team (30%). No `next/dynamic` anywhere. Measured sizes.
3. **No connection hint for the data address**: every page; connection setup to a second
   origin happens after hydration (`out/*.html`, `hints`).
4. **The index before every data file** (`reader.ts:88`): every data page kind except
   home; one request stage.
5. **`ttlForYear` awaits the index before IndexedDB** (`storage.tsx:46-49`): event,
   match, events, teams and team for any year but 2027; on `repeat` loads it puts a
   request stage in front of a fresh IndexedDB copy.
6. **A team part file before `team/{n}`** (`reader.ts:90-93`): team; one request
   stage.
7. **`team/{n}` before the season** (`team.tsx:90-98`): team; one request stage.
8. **The current season's team page is built from the whole season list**
   (`team.tsx:20-86`): team; 407,487 B for one team's row, plus `team_to_events` and an
   extra request stage for the event files. Measured sizes.
9. **The first view of a non-current season on teams is the full season file**
   (`paths.ts:14-18`): teams; 556-658 KiB for 2016-2026. Measured.
10. **A `?year=` address reads the current season first** (`teams/index.tsx:63-100`,
    `events/index.tsx:52-74`): teams, events.
11. **IndexedDB write awaited before render** (`storage.tsx:88`): every read through the
    read path; two sequential transactions with a structured clone each (up to 26.6 ms
    of clone here for one file).
12. **An expired IndexedDB copy is read in full before the network read**
    (`storage.tsx:53`): every read through the read path on `repeat` loads past the
    lifetime.
13. **Inflate and parse on the main thread** (`storage.tsx:30`, `reader.ts:53`): up to
    31.5 ms here for one season list (pako 20.4 ms + parse 11.1 ms). Measured on this
    machine only.
14. **Every tab rendered at once** (`shared/tabs.tsx:137-141`): teams, team, event,
    events, matches. The commit that paints the first rows also builds the hidden
    tabs: Highcharts bubble charts, the event's unpaged match tables, two workers.
15. **Whole-set work on every render** (teams `insightsTable.tsx:74-108`,
    `InsightsTable.tsx:92-114`, `Bubble.tsx:185-284`, `YearLine.tsx:72-73`) and the
    **CSV built for every table on mount and update** (`react-csv`
    `Link.js:43-66`): teams, event, events, team summary.
16. **Extra renders around the first draw**: filters reset on mount and on the query
    update (`teams/index.tsx:63-70`); the top-100 then full-season renders on teams;
    `CSVLink`'s `setState`; the match page's second render from `useEventFile`.
17. **The header's two lists compete for bandwidth** (`navbar.tsx:70-76`): every page;
    117 KiB with the page's data file. Measured sizes.
18. **Icon files of 270-413 KiB each**, started right after the first rows draw: teams
    (5 files, 1.7 MB for the 2027 first page; 11 files, 4.3 MB for the 2026 bubble
    chart), event (10-11 files, 3.1-4.3 MB), home. They do not hold content drawn but
    share the connection with reads that follow it (the full 2027 list on teams).
    Measured sizes.
19. **Google Analytics after hydration** (`_app.tsx:34-50`): every page; a third-party
    script at the moment the data reads start.
20. **Deliberate 1.5 s wait** (`notFound.tsx:11-15`): not-found always; team, event and
    match show "not found" when their data takes longer than 1.5 s after hydration.
21. **Only header and footer in the HTML of team, event and match**: shell drawn has no
    title, year menu or tab row for these page kinds (`team/main.tsx:85-87`,
    `event/[event_id].tsx:40-42`, `match/[match_id].tsx:49-51`).

## Bounds

The smallest number of sequential request stages before content drawn on a `cold` load,
as the code stands, and which of them a client-rendered page needs by its nature. A
client-rendered page that reads its data from another file needs at least three stages:
the document, its scripts, its data. Every stage on the data address also pays for
connection setup the first time (item 3).

| page kind and scenario | stages as written | inherent | incidental stages, and why |
|---|---|---|---|
| home | 3 | 3 | none; the two files have fixed addresses |
| teams, 2027 | 4 | 3 | the index (versioned name of the top-100 file) |
| teams, other season | 4 | 3 | the index; the stage also carries 556-658 KiB because no smaller first file exists |
| team, 2027 (`/team/254`) | 7 | 3 | the index, the team part file, `team/254` before the season, the event files after `team_to_events` |
| team, past or trailing season | 6 | 3 | the index, the team part file, `team/254` before the season |
| event, 2026 or past year | 4 | 3 | the index (versioned or epoch name) |
| match | 4 | 3 | the index; the stage carries the whole event file |
| events, matches, compare | 4 | 3 | the index |
| blog, `/docs/api` | 2 | 2 | none; text is in the HTML |
| not-found | 2 + 1.5 s | 2 | the 1.5 s timer |

Beyond request stages, three costs sit on the critical path of every data page as
written and are not inherent to client rendering: the bytes of hidden tabs' code in
front of hydration (item 2), the awaited IndexedDB write (item 11), and rendering every
tab in the commit that paints the first rows (item 14). The scripts' transfer alone, at
the `phone` profile's 9 Mbit/s, is about 0.16 s for home (178 KiB gz) and 0.41 s for
event (452 KiB gz) before the 150 ms round trips and the 4x slower CPU (arithmetic, not
measured), so on that profile the 250 ms target is out of reach for any data page with
at least three request stages of 150 ms each; on `broadband` (40 ms round trip) three
stages are 120 ms before any transfer or execution.

## For strand A's figures to settle

- The time from hydration to the first data request on a `cold` load: IndexedDB open and
  the two `get`s (`storage.tsx:53`), and the connection setup to the data address.
- The time of the awaited IndexedDB write (`storage.tsx:88`) for `team_years/2027` and
  `event/2026cur`, and of reading an expired copy (`storage.tsx:53`) on a `repeat` load.
- The render time of the commit that paints the first rows on teams (2027 and 2026) and
  event (2026cur), and how much of it is hidden tabs.
- Whether the hidden Highcharts bubble chart draws its SVG inside `display: none`
  (believed yes) and whether Nivo's responsive charts draw nothing there (believed).
- Whether any browser loads the Roboto `@import` (believed no).
- Whether "Team not found" or "Event not found" shows before content on the `phone`
  profile (the 1.5 s timer).
- pako inflate and `JSON.parse` time in Chrome with the 4x CPU slowdown, against the
  Node figures here.
- Whether the icon files and the header's lists measurably delay content drawn on the
  `phone` profile, or only what follows it.
- Whether `next/link` prefetch fetches the team and event chunks before an in-site
  click in practice.
