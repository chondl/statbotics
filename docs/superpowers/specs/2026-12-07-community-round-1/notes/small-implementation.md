# Implementer note: the API page, longer event lists, NorCal and SoCal

Companion to [the design note](small.md), which defines the terms used here (the API
page, group, the jump list, the District filter, NorCal, SoCal, the halves, rank card).
Written Mon 2026-12-07 (Pacific). Line numbers are for branch `spec/community-round-1`.
"Verified" means I ran it or read it; "believed" means I did not.

Mockups: `mockups/small/api.html`, `events.html`, `teams.html`, `team.html`. They load
`site.css` (the live site's stylesheet with its Google Fonts import removed) and three
images from the same folder, and make no outside request.

## 1. The API page

### What the code does today

- `frontend/src/pages/apikey.tsx:5` sets the key server to `https://api.statbotics.io`
  in production; `:34` fetches `/generate_key/{counter}`. Verified in the browser: that
  request answers 403, so `apiKey` stays null and the page shows "Loading..." (`:71`).
  The 403 comes from the origin check in `backend/main.py:121-126`, which allows only
  localhost and statbotics.io origins.
- Nothing links to /apikey (verified by search of `frontend/src`).
- `frontend/src/pagesContent/navbar.tsx:130`: desktop "API" links to `/docs/rest`. The
  phone menu (`:176-188`) has Teams, Events, Matches, Blog and no API item.
- `frontend/src/pages/docs/rest.tsx`: an iframe of the backend's Swagger page. The
  OpenAPI document has no `securitySchemes` (verified on `/openapi.json`), so Swagger
  shows no Authorize button.
- `frontend/src/pages/docs/python.tsx`: an iframe of statbotics.readthedocs.io. The
  package it documents, `statbotics` 3.0.0 on PyPI, sets `self.BASE_URL =
  "https://api.statbotics.io/v3"` in `Statbotics.__init__` (read from the wheel). Setting
  `sb.BASE_URL = "https://api-statbotics.popcornpenguins.com/v3"` works: verified,
  `get_team_events(event="2026cascmp", limit=1000)` returned 60 records and
  `get_matches(...)` 135.
- `frontend/src/pagesContent/blog/intro/main.tsx:273` links "REST" to `/docs/rest`.
- `backend/src/auth.py`: key generation, key validation and a 100-a-minute in-memory
  limit. Unused: the dependency at `backend/main.py:31` is commented out. Still imported
  at `backend/main.py:15`; `/generate_key` route at `:121-126`; `AUTH_KEY_BLACKLIST` in
  `backend/src/constants.py`. Verified live: no header 200, header
  `X-API-Key: 00000000-…` 200, 120 sequential requests to `/v3/team/254` all 200, no
  rate-limit headers.
- `backend/main.py:29`: the OpenAPI description quoted in the design note. The CSV
  exports it names are the `csvs` submodule pointing at `avgupta456/statbotics-csvs`,
  last pushed Sun 2025-02-02 18:46 PT (verified with `gh api`); the fork's `csvs/` is
  empty.

### Changes

| Place | Change |
|---|---|
| `frontend/src/pages/api.tsx` (new) | The page text from the design note, in the blog's `PageLayout` style (`w-4/5 mx-auto`, `prose prose-slate max-w-none`). Request boxes wrap on a phone (`white-space: pre-wrap; overflow-wrap: anywhere`); JSON and Python examples scroll inside their boxes. Static: no fetch. Title "API - Statbotics" |
| `frontend/next.config.js` | `redirects()`: `/apikey` to `/api`, `permanent: true`. The site is a Next server, not a static export (no `output: "export"` in the config), so this works (believed; not run) |
| `frontend/src/pages/apikey.tsx` | Delete |
| `navbar.tsx:130` | `href="/api"` |
| `navbar.tsx:176-188` | Add `<Link href="/api">API</Link>` between Matches and Blog |
| `pages/docs/python.tsx` | One paragraph above the iframe, wording in the design note |
| `blog/intro/main.tsx:273` | `href="/api"` |
| `backend/main.py:29` | New description, wording in the design note |
| `backend/main.py:15, 31-32, 121-126`, `backend/src/auth.py`, `AUTH_KEY_BLACKLIST` | Delete |

Out of scope but seen: `frontend/src/constants.tsx:17` ships a TBA read key in the
browser bundle (`TBA_API_KEY`, used by `utils.tsx:68`). It is The Blue Alliance's key, not
a Statbotics key, and the page text does not mention it.

### Figures on the page, all measured Mon 2026-12-07 against the live API

| Request | Records | Bytes | Compressed |
|---|---|---|---|
| `/v3/team_events?event=2026cascmp&limit=1000` | 60 | 70,719 | 10,163 |
| `/v3/matches?event=2026cascmp&limit=1000` | 135 | 776,327 | 95,331 |

`limit` is capped at 1000 (`backend/src/api/query.py:30-33`, `match.py:55`,
`team_event.py:61`). Responses carry no `Cache-Control`; Cloudflare reports
`cf-cache-status: DYNAMIC`. The 4414 example is the real record, shortened; `record` is
nested as `qual`, `elim`, `total` (verified on `/v3/team_event/4414/2026cascmp`).

The freshness text rests on `docs/superpowers/rig/DATA-REFRESH.md` §1 and §3: hourly
Cloud Scheduler, a read-triggered ping from event pages with a 300-second cooldown, both
live years, trailing window until Dec 28 00:00 PT. The text says nothing about how long a
recompute takes, because that is not measured. If the owner's planned continuous replay
during event weekends ships, the five-minute figure on the page must change with it.

The field changes named on the page are from `backend/CLAUDE.md`, "this replaced a
`SkewNormal` distribution in upstream #412".

## 2. Events page: up to 50 per group

### What the code does today

- `frontend/src/pagesContent/events/summary.tsx:59` `cutoffN = 8`; `:58` a single
  `expanded` string, so one group open at a time; `:74-80` the button; `:36` card
  `h-40`.
- `frontend/src/pagesContent/events/shared.tsx:42-44` sorts by `start_date` ascending,
  ties by EPA. Upcoming and Completed keep that order (`:69-75`), so Completed is oldest
  first. Ongoing re-sorts (`:60-66`).
- Data: `frontend/src/api/events.tsx` loads the whole year once (`/events/{year}`), with
  a 60-second cache for live years. Measured through the site API: 2027 142,865 bytes,
  10,692 compressed; 2026 250,848 bytes.
- `frontend/src/pagesContent/shared/tabs.tsx` renders every tab and hides the inactive
  ones, and keeps the active tab in the URL hash (`#summary`, `#table`).

### Changes

- `cutoffN` to 50; `expanded` becomes a set of group names.
- Completed sorted by `end_date` descending, then `start_date` descending.
- Button text `Show all {count}` / `Show first 50`; a second button and the line
  `Showing 50 of {count} {group} events` after the 50th card when collapsed. Collapsing
  from the bottom button should scroll the group heading into view.
- The jump list: one item per non-empty group, rendered only when two or more groups are
  present, each at least 40 px tall. **Scroll with `scrollIntoView`, not with `#ongoing`
  links**: the tab code reads the URL hash to choose the tab, and a group hash would
  fight it.
- Card height: `h-auto md:h-40` instead of `h-40` (this class combination may not be in
  the compiled CSS yet; Tailwind generates it at build).

### Counts

From `/v3/events?year=2026&limit=1000` (340 events) and `year=2027` (224), grouped by
dates the way `shared.tsx` does, for every day from Feb 20 to Dec 31 (315 days):

| | Ongoing max | Days Upcoming > 50 | Days Completed > 50 |
|---|---|---|---|
| 2026 | 38 (Fri 2026-03-20) | 232 | 291 |
| 2027 (events published so far) | 41 (Fri 2027-03-19) | 46 | 292 |

Events per week, 2026: 29, 33, 39, 36, 21, 25, 20, 9 for weeks 1 to 8; 128 offseason.
2027: 25, 35, 42, 23, 41, 25, 24, 9. The week numbers in the mirror start at 1 (the
`weekOptions` entry for week 0 is commented out in `filterConstants.tsx:128`).

### Cost, measured

- Requests and bytes: no change.
- Rendering: on the live site at 390 px wide, opening the 2026 Completed group (339
  cards) took 73 ms from click to the second animation frame, on an aarch64 Linux
  machine; the page then had 2,370 elements and was 60,369 px tall. A phone is believed
  to be 3 to 5 times slower, so about 100 to 200 ms for 150 cards (believed).
- Page length in the mockup, Sat 2026-03-21 data, 138 cards: 7,091 px at 1280 px wide;
  20,391 px at 390 px wide with content-height cards. No horizontal scroll at 390 px
  (`scrollWidth === clientWidth`, verified).

The mockup's status lines on Ongoing cards ("Qual 31", "Elims Ongoing") are invented for
the picture; names, weeks and dates are real.

## 3. NorCal and SoCal

### The rule and its source

FIRST, "2025 California District Details", Rev. Feb 5, 2025
(info.firstinspires.org/hubfs/blog/frc/2025-california-district-details.pdf), read with
pypdf: the northern borders of San Luis Obispo, Kern and San Bernardino counties are the
line; those three plus Santa Barbara, Ventura, Los Angeles, Orange, Riverside, San Diego
and Imperial are Southern; the other 48 counties Northern; "teams are sorted according to
the county in which their team is located and registered". The same document says
California moves to districts "for the 2026 season". TBA `/districts/2025` has no `ca`;
`/districts/2026` and `/districts/2027` do (verified). That the rule is unchanged for 2027
is believed, not verified.

### Data and how I measured

TBA `/district/2026ca/teams` (296 teams): `city` present for all, `postal_code` missing
for 63, `lat`/`lng` null for all (verified). Lookup tables, both from the Census Bureau:

- ZIP code to county: `tab20_zcta520_county20_natl.txt` (2020 ZCTA relationship file).
- Place to county: `national_place_by_county2020.txt` (cities and census-designated
  places).

Method: postal code first; if its ZCTA lies on one side only, that side. Otherwise the
city's place record, if all its counties are on one side. Results: 231 by postal code,
62 by city, 0 conflicts between the two, 3 unresolved (11024 "North Hollywood" no postal
code; 9772 "Winnetka" no postal code; 2035 "Carmel" postal code 93922, a PO-box code
with no ZCTA). No ZCTA used straddled the line. Check: TBA `/event/2026cancmp/teams/keys`
and `/event/2026cascmp/teams/keys`, 61 each; 121 placed automatically, all on the right
side; 11024 is at the Southern championship, as its alias gives.

Totals: TBA 145 NorCal, 151 SoCal. Mirror (`/v3/site/team_years/2026`, `district ==
"ca"`, 291 teams): 141 NorCal, 150 SoCal, 0 unplaced. Team 254: NorCal rank 1 of 141;
4414: SoCal 1 of 150 (by `epa.total_points`, the order the mirror's ranks follow).

Events (`/district/2026ca/events/simple`, `city`): 18 events, 9 per side; "Ventura"
(2026caven) needs an alias to Ventura County. 2027 California events were not checked.

The scripts are in the scratch folder of this design session and are not part of the
deliverable; the method above is complete enough to rewrite them.

### What the mirror holds today

Nothing it needs. `backend/src/tba/read_tba.py:46-51` builds a team from TBA's team record
and keeps `country` and `state` only; `city` and `postal_code` are in the same response
and dropped. Events keep `state` (`:318`) and drop `city`. `Team`, `TeamYear` and `Event`
(`backend/src/db/models/`) have no field for a half.

### Changes

- **Backend data.** Keep TBA's `city` and `postal_code` for teams and `city` for events
  at ingest, and compute a half (`norcal` / `socal`, null outside the California
  district) for `Team`, `TeamYear` and `Event` of 2026 and later. The lookup is a static
  table of California ZCTAs and places to a side (1,809 ZCTAs and 1,615 place-county
  rows, counted in the Census files; tens of KB in the code, believed) plus an alias table (North Hollywood, Winnetka,
  Carmel, Ventura). Log a warning for a California district team or event the rule cannot
  place, as `WARNING: unknown district` is logged today.
- **Ranks.** `backend/src/data/epa/agg.py:147-150` computes the district rank; add the
  same for the half (rank, percentile, count) on `TeamYear`, serialised in
  `backend/src/db/models/team_year.py:150` beside `district`. Cost: one rank object per
  California team-year, about 290 a season.
- **Matches filter.** `backend/src/db_duckdb/main.py:433-449` `_event_filters`: map
  `district=norcal|socal` to `e.district = 'ca' AND e.<half> = ?`.
- **Frontend filter.** `frontend/src/components/filterConstants.tsx:79-96`: add
  `{ value: "norcal", label: "NorCal" }` and `{ value: "socal", label: "SoCal" }` after
  `ca`. `validateFilters` (`filter.tsx:64-70`) accepts them with no change.
  `filterData` (`filter.tsx:157-158`) compares `datum[key] === value`; add a case for the
  two values that tests the half field. The Teams and Events pages filter in the browser
  from the year's file, so those files gain one short field per California row.
- **Empty state.** For `district` in `ca`, `norcal`, `socal` and year < 2026, the line
  in the design note under the empty table.
- **Team page.** `frontend/src/pagesContent/team/overview.tsx:170-193`: a fifth
  `rankCard` after the state card, label `NorCal`/`SoCal`, link
  `/teams?district=norcal`. The district card stays hidden for California (`:110-124`).
  Four cards measured at 390 px wide on the live page of team 1218: 77 to 87 px each, no
  overflow.

### Assumptions about The Blue Alliance

- City and postal code reflect the registered address FIRST uses (believed; FIRST says it
  uses the registered address, TBA takes team data from FIRST). The 121-of-121 agreement
  with the championship rosters supports it for 2026.
- New teams arrive with a city that is a Census place most of the time (believed; 3 of
  296 were not).

## Found in passing

- `/teams?year=2025` took about 30 seconds to fill in the browser: the hist blob
  `hist/2/team_years/2025.limit=100.metric=epa` answered 404, so the page fell back to the
  site API, whose `/v3/site/team_years/2025` answer is 3,848,381 bytes and took 29.5 s
  with curl. `hist/2/team_years/2026.limit=100.metric=epa` also answered 404. Not
  investigated further.
