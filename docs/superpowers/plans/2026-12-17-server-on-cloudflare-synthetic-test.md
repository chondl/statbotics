# The mirror's server on Cloudflare: the synthetic test

Written Thu 2026-12-17 for phase 3 of [the plan](2026-12-17-server-on-cloudflare-plan.md),
whose cutover ship waits for this test to pass (the owner's condition: the API is switched
to the API Worker only after phase 2 has run on real traffic and after an extensive
synthetic test designed to exercise edge cases). Terms are
[the design's](../specs/2026-12-16-server-on-cloudflare-design.md#terms) and
[the interfaces'](2026-12-17-server-on-cloudflare-interfaces.md) (section 16.1 for the API
addresses, the server's own address and the test address). Built by the plan's unit S1.

## What it is for

Phase 2 compares every real request, and the answer comparison of phase 1 compares a
recorded set and the edge-case set. Both see only what clients and the edge-case generator
happened to ask. The synthetic test asks what neither asks: every parameter of every public
route at each documented value, at its bounds and past them, in malformed forms; every
season from the first to the next; entities at the edges of the data; every sort column in
both directions with its pages walked to the end; HTTP itself (methods, preflight,
encodings, compression, ranges, conditional requests, headers compared whole); and the
API Worker under load, idle and during a publish. Each request goes to the server and to
the API Worker side by side, and every difference is classified.

Two parts:

- **The contained part**, in the suite (`make test-api-worker` and `make test-backend`): the
  generator and the classifier, and a run of the generator's fixture profile against the
  API Worker in Cloudflare's local runtime over the API fixture, classified against the
  server's answers recorded over the same fixture. It reaches nothing outside the machine.
- **The production run**, `make synthetic-test`: the generator's production profile sent to
  the server and to the test address. It is a calibration-style run, made by the coordinator
  before the cutover ship and again after any fix it calls for. It is not part of the suite
  and nothing runs it on a schedule.

## Terms

- **Side A** is the server: its own address for every part but the HTTP part, which asks the
  primary API address (before the cutover the server, through its proxy, as clients meet
  it). **Side B** is the API Worker at the test address.
- **A request line** is one request the generator makes: its part, an id, a method, a path,
  a query string as sent, the headers its part names, and which sides it goes to.
- **A part** is one group of request lines with one purpose (below).
- **A profile** is the generator's input of entities and scopes: `production`, from the
  catalogue; `fixture`, from the API fixture's entities.
- **The catalogue** (`api-worker/scripts/synthetic/catalogue.json`) names the entities and
  scopes the production profile uses, made once read-only from the server's own address by
  `make synthetic-catalogue` and checked in.
- **A walk** is the pages of one list request (`limit=100`, or `limit=1000` for a bulk walk)
  asked at offsets 0, 100, 200, … until a page holds fewer rows than its limit.
- **A class** is one of the five outcomes of "How results are classified".

## The generator

`api-worker/src/synthetic/index.ts` (signatures fixed at the plan's phase 3 step 0):

```ts
export type PartName = "lookups" | "parameters" | "pairs" | "metrics" | "walks" | "seasons"
  | "entities" | "http" | "bursts" | "idle" | "publish";
export type RequestLine = {
  part: PartName; id: string; method: string; path: string; query: string;
  headers: [string, string][]; sides: "both" | "worker";
  walk?: { key: string; page: number; limit: number };
};
export function generate(profile: "production" | "fixture", catalogue: Catalogue, schema: Schema): RequestLine[];
export function classify(line: RequestLine, a: Observed, b: Observed, sortValueOf?: (key: string) => unknown): Classification;
export function judgeWalk(lines: RequestLine[], a: Observed[], b: Observed[], sortValueOf?: (key: string) => unknown): Classification;
export type Observed = { status: number; headers: [string, string][]; body: Uint8Array; headersMs: number; endMs: number };
export type Classification = { kind: "equal" | "ties" | "order_undefined" | "server_defect" | "worker_defect";
  signature?: string; pointer?: string; detail?: string };
```

- **Deterministic.** Its inputs are the API Worker's route table (`ROUTES` in
  `api-worker/src/routes.ts`: each route's path and query parameters, their kinds and
  bounds), the row store's schema (`backend/src/row_store/schema.json`: every table's
  columns, the `metric` values), and the profile. It enumerates in a fixed order (route
  table order, parameter order, value class order) and uses no randomness and no clock, so
  the same inputs give the same lines byte for byte. A line's id is its part and its
  position, so a run file's lines can be matched across runs.
- **Value classes**, by a parameter's kind in `ROUTES`:

  | Kind | Values |
  |---|---|
  | bounded integer (`team`, `year`, `week`, `limit`, `offset`, the site routes' `minutes` and `week`) | the lower bound, one above it, one below it, the upper bound, one below it, one above it; 0 and -1 where they are not already there; `""`; a word (`abc`); a decimal (`1.0`); an exponent (`1e3`); a sign (`+1`); a leading space (`%201`); hexadecimal (`0x10`); 2^31 and 2^63; full-width digits (`%EF%BC%91`); for `limit` also 2, 999 and 1000; for `offset` also 1,000,000,000 and 1,000,000,001 |
  | text (`country`, `state`, `district`, `type`, `event`) | each value the catalogue names for it, in its stored case, upper case and title case; a value no row holds; `""`; a value with a space sent as `%20` and as `+`; a value with a letter outside ASCII, raw UTF-8 percent-encoded (`T%C3%BCrkiye`); `district` also `norcal`, `socal`, `NORCAL` and `Socal`; `type` also each event type of `src/types/enums.py` and `1` |
  | boolean (`active`, `elim`, `ascending`, `no_cache`) | `true`, `false`, `1`, `0`, `yes`, `no`, `on`, `off`, `TRUE`, `False`, `""`, `maybe`, `2` |
  | literal (the site routes' `elim` and `metric`) | each value, upper case, `""`, a value of another route |
  | path integer or key (`{year}`, `{team}`, `{event}`, `{match}`) | the catalogue's entities; a key no row holds; upper case; `""` (a path with an empty segment); a key holding `%2F`; one of 300 characters; one holding `'--`; for integers the bounded-integer list |

- **Which side.** Every line goes to both sides except the bursts, idle and publish parts
  (the test address only) and the pipeline's paths of the HTTP part (`/v3/data/*` other than
  `/v3/data/failures`, `/v3/site/update_curr_year`, `/_row-store/…`), which go to the test
  address only: sent to the server, a `GET /v3/data/reset_all_years` would start a rebuild
  of every season in production. The runner refuses to send such a path to side A, and a
  test holds it (the plan's S1, `runner.test.ts`).

## The parts

| Part | What it holds | Lines (production profile) |
|---|---|---|
| `lookups` | the six one-row routes: `/v3/year/{y}` for 2001 to 2028 and the path-integer list; `/v3/team/{t}`, `/v3/team_year/{t}/{y}`, `/v3/event/{e}`, `/v3/team_event/{t}/{e}`, `/v3/match/{m}` over the catalogue's entities and the path value classes | about 190 |
| `parameters` | every query parameter of every list route and both page exceptions alone, at each value of its class, the other parameters absent (the noteworthy route at the current season) | about 750 |
| `pairs` | every pair of filter parameters of each list route and each page exception, twice: two catalogue values whose rows overlap, and two whose rows do not (an empty list) | about 190 |
| `metrics` | every column of `schema.json` as `metric`, with `ascending` absent, `true` and `false`, `limit=100`, across all seasons (371 columns, 1,113 lines); three columns per table at an offset of 100,000 where the table is that long; per table the `metric` values that must be refused: a name no column has, a real column in other case, another table's column, the row store's own columns (`rid`, `k`, `ord`, `h`, `body`, `cols`), the matches table's extra columns (`order_key`, an `nb_` column, `board_rows`), `""`, `epa;--`, `epa desc`, and `%65pa` | about 1,230 |
| `walks` | for every column and both directions, a walk of the table's walk scope (a filter from the catalogue giving 200 to 400 rows) at `limit=100` (742 walks); per list route three walks with no `metric` (an ordinary scope, a district scope through events where the route has one, and one team across every season); three bulk walks of `/v3/matches?year=2026` (no metric, `metric=time` ascending, `metric=red_score` descending) and two of `/v3/team_years?year=2026` | about 3,500 pages |
| `seasons` | each season from 2002 to 2028 (the first, every one, the current 2027 with no match played, the next): `/v3/events?year=`, `/v3/team_years?year=…&metric=epa&limit=5`, `/v3/team_events?year=…&limit=5`, `/v3/matches?year=…&metric=time&limit=5`, `/v3/site/noteworthy_matches/{y}`, `/v3/years?metric=year&ascending=true&offset=<y-2002>&limit=1`; 2021, which the tables do not hold, among them | about 160 |
| `entities` | list requests about the catalogue's edge entities (below): a team with no events, an event with no matches, offseason events, a season with no ranks, teams with letters in their keys, a championship division and Einstein, a replayed match | about 60 |
| `http` | below | about 270 |
| `bursts` | five bursts of 33 bulk pages at once (`/v3/matches?year=2026&limit=1000&offset=…`, distinct offsets so the cache holds none), each with a second client (another user agent) asking one lookup every 100 ms during the burst; test address only | 265 |
| `idle` | a lookup and a bulk page as the run's first requests, and again after each of two pauses of 10 minutes in which the run sends nothing; test address only | 6 |
| `publish` | armed for the whole run: the runner reads `GET /_row-store/main/meta` every 2 s (the row store's token read from Google's secret store into its own process, as the rig's commands do), and while a publish is open sends 20 lookups and 5 bulk pages; 6 s after its commit it asks again a request it asked before the publish; test address only | 26 a publish |

**The HTTP part**, side A the primary API address:

- methods `POST`, `PUT`, `DELETE`, `PATCH` on a one-row route, a list route, a page exception,
  `/`, `/info` and a path no route has; `HEAD` on ten paths;
- CORS preflights (`OPTIONS` with `Access-Control-Request-Method`) from five origins (none,
  the site's address, `https://example.com`, `null`, `http://localhost:3000`) for `GET`,
  `POST` and `DELETE`, with no request headers, with `content-type`, and with
  `x-custom, authorization`, on a list route and a page exception; a simple `GET` with each
  origin;
- each route template with one slash too many and too few; `//v3/years`; `/v3//years`;
- paths no route has: `/v3/teamz`, `/v3/Team/254`, `/V3/years`, `/v3/years.json`,
  `/v3/team_year/254`, `/v3/team_year/254/2026/x`, `/api/v3/years`, `/favicon.ico`,
  `/robots.txt`, `/v2/team/254`; at the test address only, `/v3/data/`,
  `/v3/data/update_curr_year`, `/v3/site/update_curr_year` and `/_row-store/main/meta`
  without the token;
- encodings: a team and an event key percent-encoded in the path; `+` against `%20`;
  `%26` inside a value; `;` as a separator; `&&`; a leading `&`; a trailing `&`; `%FF`;
  an overlong UTF-8 sequence; `%00`;
- each list route with `limit`, `year`, `metric`, `ascending` and a district filter given
  twice (first and last value different), where the route takes them;
- `Accept-Encoding` absent, `identity`, `gzip`, `br`, `deflate`, `zstd`, `*` and
  `gzip;q=0, identity`, on a small answer, a bulk page and a 404;
- `Range` (`bytes=0-99`, `bytes=100-`, `bytes=-50`, a malformed one) and conditional headers
  (`If-None-Match: *`, an entity tag, `If-Modified-Since` in the past and the future) on a
  lookup and a list;
- a query string of 9,000 characters, and a request with a cookie of 7 KB;
- `/`, `/docs`, `/redoc`, `/docs/oauth2-redirect`, `/openapi.json`, `/info`,
  `/v3/data/failures`, `/v3/data/failures?since=2026-12-01T00:00:00Z` and `?since=bad`.

## The catalogue

Made by `make synthetic-catalogue` from the server's own address, read-only, and checked in;
made again only when the season turns or an entity it names is gone. It holds:

- **Seasons**: 2002 (the first), 2020 (shortened), 2021 (absent from the tables), 2026, 2027
  (current, no match played: no ranks yet), 2028 (one past the bound).
- **Teams**: 254 and 1678; the highest team number the tables hold; a team listed in
  `teams` with no team year in the current season (a team with no events); a team seen only
  at offseason events; two teams with letters in their keys (packed ids such as 604B, 66140);
  a team at an Israeli event; a California team of each half.
- **Events**: an event of each type (regional, district, district championship,
  championship division, Einstein, offseason); 2026isios; an event with no matches (one of
  2027's); an offseason event with no playoffs at TBA (2026catstd); the busiest event of
  2026.
- **Matches**: one of each level (`qm`, `ef`, `qf`, `sf`, `f`), a replayed match, a match of
  an event not yet played.
- **Filters**: the countries, states and districts the tables hold with the most and the
  fewest rows, and every district of 2026; for each table a walk scope of 200 to 400 rows
  that is not a district filter through events.

## Size and length

| | Lines |
|---|---|
| Asked of both sides (`lookups` to `http`) | about 6,350 |
| Asked of the test address only (`bursts`, `idle`, the HTTP part's pipeline paths, and `publish` for each publish seen) | about 300, and 26 a publish |
| Sort values read from the test address to judge ties | one read per differing metric page, at most 100 keys each |

The generator prints its exact counts per part (`--count`); the suite pins them
(`generator.test.ts` "its size per part is the document's table"), so a change of the route
table, the schema or the catalogue that changes them is seen and this table changed with it.

**Length.** Side A is asked one request at a time, side B at the same moment, so a run takes
as long as the server needs: about 1,600 small answers at the server's median of 0.13 s, about
1,230 metric pages of which the ones across every season of matches, team events and team
years cost about 1 to 1.5 s each at the server, about 3,500 walk pages, 85 bulk pages at
about 0.75 s, and the server's stalls (its 99th percentile was 3.8 to 30.7 s by route
family). That is about one to two hours, the `publish` part apart, which waits for publishes
as they come (after Sat 2026-12-19, when no event is live, mainly the daily jobs').

**Transfer.** About 2.5 GB from each side, uncompressed at the server's own address: the
walks of team years (about 17 KB a row) and the bulk walks are most of it.

## How results are classified

Each line asked of both sides gets one class, in this order:

1. **Equal**: the same status, content type and body bytes; for the HTTP part also the same
   headers, but those of the allowed list below.
2. **Equal under ties**: [the interfaces](2026-12-17-server-on-cloudflare-interfaces.md),
   section 9.4, rules (a) and (b), with each row's sort value read from the test address's
   `GET /_compare/sort-values`.
3. **Order undefined at the server**: section 9.4's rule (c) for a page; for a walk, the
   server's pages overlap or drop rows (seen in its own pages), the API Worker's pages are a
   partition of its whole list, every row the server gave is a row of it, both lists have
   one length, and the metric's values come in the same sequence on both.
4. **Server defect**: the difference matches a signature of the list below.
5. **Worker defect**: every other difference, and, whatever the server answered, any 5xx of
   the API Worker, a walk of the API Worker whose pages overlap, drop a row or disagree
   with its whole list's length, and a header outside the allowed list. A Worker defect
   whose cause turns out to be the server's moves to the list below only with its evidence,
   by a change of this document.

A difference is asked again once of both sides before it is classified; when the second
answers agree, a publish fell between the two asks and the line is equal.

**The allowed headers** (HTTP part): `date`, `server`, `cf-ray`, `cf-cache-status`,
`alt-svc`, `nel`, `report-to`; `x-cloud-trace-context` (the server's only);
`x-statbotics-release` (the API Worker's only); `x-row-store-query-ms`, `x-row-store-age-ms`,
`x-row-store-idle-ms` (the test address only, interfaces 16.3). Every other header, the CORS
headers, `content-type`, `content-encoding`, `content-length`, `vary`, `location`, `allow`,
`age`, `last-modified` and `accept-ranges` included, must be equal. Bodies are compared after
the content encoding is undone; outside the HTTP part `content-encoding` and
`content-length` are not compared (the server's own address does not compress).

## Server defects

The list against which class 4 is judged. Each entry has its signature and its evidence.

| Id | Signature | Evidence |
|---|---|---|
| `redirect-origin` | both sides answer 307 to the same path and query; the server's `location` names `http://` and the server's own address, the API Worker's `https://` and the address asked | `GET /v3/years/?limit=1`, Thu 2026-12-17 07:2x PT: at both API addresses the server's `location` was `http://<the server's own address>/v3/years?limit=1`; the test address's was `https://api-test-statbotics.popcornpenguins.com/v3/years?limit=1` |
| `tied-pages` | a metric walk whose server pages overlap or drop rows of equal value | [the live differences](2026-12-17-server-on-cloudflare-live-differences.md), cause A: `/v3/years?metric=foul_mean&ascending=true` ten a page gave 21 distinct seasons of 25 |
| `plan-pages` | a walk with no `metric` of `/v3/matches` with a district, or `/v3/team_events` with `norcal` or `socal`, whose server pages overlap or drop rows | the live differences, cause B: `/v3/matches?district=ont` read 1,000 a page gave 834 rows twice and 834 never |
| `transient-5xx` | the server answers 5xx or does not answer within 60 s, and asked again answers what the API Worker answered | the server's stalls (the design's "What is wrong as of Wed 12-16"); every such line is listed in the run's summary with the server's Sentry issue, if any |

## Latency

Every answer of side B is timed at the runner, to its headers and to its last byte, and its
Cloudflare location read from `cf-ray`. The lines are the owner's: a 99th percentile of 2 s
for ordinary requests and 5 s for bulk pages (a list request with `limit=1000`), time to the
last byte. They are judged over all side B answers of the parts asked of both sides, and
separately for each burst (every bulk page of the 33, and the second client's lookups), for
the `idle` part, and for each publish seen. The runner's own link is part of the time, as in
the design's measurements; the run file keeps both times, so a slow link shows as a gap
between the headers and the last byte.

## The pass condition

A run passes when all of these hold:

1. No line is a Worker defect.
2. Every server defect names a signature of the list.
3. No header outside the allowed list differs in the HTTP part.
4. The latency lines hold: side B's 99th percentile at most 2 s for ordinary requests and
   5 s for bulk pages; in each burst every bulk page within 5 s and the second client's
   lookups within 2 s at the 99th percentile; each `idle` answer within its line.
5. At least one publish was seen opening and committing during the run (or in a run of
   `PART=publish` alone on the same release), with every answer during it a 200 within its
   line, and the request asked again 6 s after the commit answered as a fresh read does
   (equal to side A, or equal under ties).
6. No line of the pipeline's paths was sent to side A (the runner's own count, printed).

## The Makefile target and its output

`make synthetic-test [PART=<part>]` (the plan's unit D3 writes the line; interfaces 16.9)
runs

```
node --import tsx api-worker/scripts/synthetic-test.ts --server <the server's own address> \
  --public https://api-statbotics.popcornpenguins.com \
  --worker https://api-test-statbotics.popcornpenguins.com \
  --catalogue api-worker/scripts/synthetic/catalogue.json [--part <part>]
```

with the user agent `statbotics-synthetic-test/1`, so its requests are kept out of the
latency report's blocks and the limits' reading (interfaces 16.7). It writes one JSON line per
request line to `docs/superpowers/rig/deploy/synthetic-runs/<UTC time>-<release 12>.jsonl`
(ignored by git, as the ship logs are): the line, both sides' status, headers, body digest
and times, and its class. It prints one line per Worker defect and server defect, then

```
synthetic-test: N lines, E equal, T equal under ties, U order undefined at the server, S server defect, W Worker defect; bursts B/5 within; publishes P seen; verdict pass|fail
```

and exits 1 when the verdict is `fail`. `make synthetic-catalogue` makes the catalogue
(`--make-catalogue`).

## The contained part

In the suite, and fast (the plan's S1):

- `api-worker/test/s1/generator.test.ts`: the production profile's lines are the same bytes on
  every run; their counts per part are this document's; every route and parameter of
  `ROUTES` appears with each value of its class; every column of `schema.json` appears as
  `metric` three ways; the pipeline's paths are test-address lines only.
- `api-worker/test/s1/classify.test.ts`: hand-made vectors for each class and each server
  defect's signature; a walk on side B that overlaps, drops or disagrees in length is a Worker
  defect; a header outside the allowed list differs; a side B 5xx is a Worker defect.
- `api-worker/test/s1/fixture_run.test.ts`: the fixture profile's lines (the parts asked of
  both sides, over the API fixture's entities: about 1,500 lines) sent to the API Worker's
  `fetch` in the local runtime over `rows.jsonl`, classified against
  `backend/tests/data/api_fixture/synthetic_answers.jsonl.gz.base64`, the server's app's
  answers over the same fixture with the clock fixed as `answers.jsonl`'s
  (`backend/tests/test_synthetic_answers_recorded.py` holds the file to
  `record_synthetic_answers.py`'s output). No line may be a Worker defect. Latency is not
  judged in the suite.
- `api-worker/test/s1/runner.test.ts`: the runner against three local stand-ins: side A asked
  one request at a time; the bursts, idle and publish parts and the pipeline's paths sent to
  the test address only; the summary line, the run file and the exit status.

## What it cannot show

- Load from many clients in a competition season, and a crowd from one venue's address (the
  design's phase 5 tests the latter).
- The first request after hours of idle at the row store: phase 2's copies keep the row
  store busy, so the `idle` part sees a cold isolate and an empty cache, not a cold object;
  the idle probe of phase 1 answered that question.
- Clients outside the runner's region; the run file names the Cloudflare location of each
  answer.
