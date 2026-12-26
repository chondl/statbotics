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
- **The legacy slice** is the `http-legacy` part: the HTTP part's lines asked through the
  legacy API address as test-forwarded requests aimed at the test address
  ([the interfaces](2026-12-17-server-on-cloudflare-interfaces.md), section 16.4), compared
  with the same lines asked of the test address directly. It is the forward a legacy client
  meets after the cutover, run before any client meets it. After the cutover the same part
  compares the legacy and primary API addresses with plain requests.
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
- **A class** is one of the six outcomes of "How results are classified".
- **The limits** are the API Worker's per-client limits (`api-worker/src/limits/index.ts`):
  a client (its address and user agent) has at most 4 requests in flight; a request past
  them waits in **the limits' queue** for up to 30 s and is then refused with a 429; past
  600 requests a minute a request is refused at once. They act since Mon 2026-12-21 14:57
  PT (`LIMITS_ACT=1`). The synthetic test's clients are not exempt.
- **A burst** is one of the bursts part's seven: the five **page bursts**, **the app burst**
  and **the over-limit burst**. A burst's **own clients** are the clients it is made of; the
  second client asks beside every burst.
- **The bursting client** (user agent `statbotics-synthetic-test/1`, the runner's own) is
  the own client of each page burst: 33 bulk pages, at most 4 in flight, within its limits.
- **The app clients** (`statbotics-synthetic-test/1 app-client-1` to `-4`) are the app
  burst's own clients: four clients asking at once, each at most 4 in flight, within its
  limits.
- **The over-limit client** (`statbotics-synthetic-test/1 over-limit-client`) is the
  over-limit burst's own client: its requests all at once, past its limit of 4 in flight.
- **The second client** (`statbotics-synthetic-test/1 second-client`) asks one lookup at a
  time beside every burst, from its start until its own clients have every answer: within
  its limits, so it is never queued.
- **A refusal** is an answer 429 from the limits.
- **An answer from the row store** is one the row store made; at the test address it
  carries the row store's timing headers (`x-row-store-rows-read`, interfaces 16.3), which
  the API Worker's cache takes off every answer it gives. **An answer from the cache** has
  none, and never reached the row store.

## The generator

`api-worker/src/synthetic/index.ts` (signatures fixed at the plan's phase 3 step 0):

```ts
export type PartName = "lookups" | "parameters" | "pairs" | "metrics" | "walks" | "seasons"
  | "entities" | "http" | "http-legacy" | "bursts" | "idle" | "publish";
export type RequestLine = {
  part: PartName; id: string; method: string; path: string; query: string;
  headers: [string, string][]; sides: "both" | "worker";
  walk?: { key: string; page: number; limit: number };
};
export function generate(profile: "production" | "fixture", catalogue: Catalogue, schema: Schema, run?: number): RequestLine[];
export function classify(line: RequestLine, a: Observed, b: Observed, sortValueOf?: (key: string) => unknown): Classification;
export function judgeWalk(lines: RequestLine[], a: Observed[], b: Observed[], sortValueOf?: (key: string) => unknown): Classification;
export type Observed = { status: number; headers: [string, string][]; body: Uint8Array; headersMs: number; endMs: number };
export type Classification = { kind: "equal" | "ties" | "order_undefined" | "server_defect" | "unstable" | "worker_defect";
  signature?: string; evidence?: "publish" | "server_varies"; pointer?: string; detail?: string };
```

- **Deterministic.** Its inputs are the API Worker's route table (`ROUTES` in
  `api-worker/src/routes.ts`: each route's path and query parameters, their kinds and
  bounds), the row store's schema (`backend/src/row_store/schema.json`: every table's
  columns, the `metric` values), the profile, and for the bursts part alone the minute the
  run started (`generate`'s `run`, which the runner reads from its run file's first line, so
  a resume asks what its run asked). It enumerates in a fixed order (route
  table order, parameter order, value class order) and uses no randomness and no clock, so
  the same inputs give the same lines byte for byte. A line's id is its part and its
  position, so a run file's lines can be matched across runs. `ROUTES` is itself held to the
  server's routes and query parameters (`api-worker/test/r1/route_table.test.ts` against
  `backend/tests/data/api_routes.json`, made from the server's app), so a parameter the
  server takes cannot be missing from the generator.
- **Value classes**, by a parameter's kind in `ROUTES`:

  | Kind | Values |
  |---|---|
  | bounded integer (`team`, `year`, `week`, `limit`, `offset`, the site routes' `minutes` and `week`) | the lower bound, one above it, one below it, the upper bound, one below it, one above it; 0 and -1 where they are not already there; `""`; a word (`abc`); a decimal (`1.0`); an exponent (`1e3`); a sign (`+1`); a leading space (`%201`); hexadecimal (`0x10`); 2^31 and 2^63; full-width digits (`%EF%BC%91`); for `limit` also 2, 999 and 1000; for `offset` also 1,000,000,000 and 1,000,000,001 |
  | text (`country`, `state`, `district`, `type`, `event`) | each value the catalogue names for it, in its stored case, upper case and title case; a value no row holds; `""`; a value with a space sent as `%20` and as `+`; a value with a letter outside ASCII, raw UTF-8 percent-encoded (`T%C3%BCrkiye`); `district` also `norcal`, `socal`, `NORCAL` and `Socal`; `type` also each event type of `src/types/enums.py` and `1` |
  | boolean (`active`, `elim`, `ascending`, `no_cache`) | `true`, `false`, `1`, `0`, `yes`, `no`, `on`, `off`, `TRUE`, `False`, `""`, `maybe`, `2` |
  | literal (the site routes' `elim` and `metric`) | each value, upper case, `""`, a value of another route |
  | path integer or key (`{year}`, `{team}`, `{event}`, `{match}`) | the catalogue's entities; a key no row holds; upper case; `""` (a path with an empty segment); a key holding `%2F`; one of 300 characters; one holding `'--`; for integers the bounded-integer list |

- **Which side.** Every line goes to both sides except the `http-legacy` part (the legacy
  API address and the test address), the bursts, idle and publish parts (the test address
  only) and the pipeline's paths of the HTTP part (`/v3/data/*` other than
  `/v3/data/failures`, `/v3/site/update_curr_year`, `/_row-store/…`), which go to the test
  address only: sent to the server, a `GET /v3/data/reset_all_years` would start a rebuild
  of every season in production. The runner refuses to send such a path to side A, and a
  test holds it (the plan's S1, `runner.test.ts`).

## The parts

| Part | What it holds | Lines (production profile, as generated over the sample catalogue at the phase 3 join) |
|---|---|---|
| `lookups` | the six one-row routes: `/v3/year/{y}` for 2001 to 2028 and the path-integer list; `/v3/team/{t}`, `/v3/team_year/{t}/{y}`, `/v3/event/{e}`, `/v3/team_event/{t}/{e}`, `/v3/match/{m}` over the catalogue's entities and the path value classes | 184 |
| `parameters` | every query parameter of every list route and both page exceptions alone, at each value of its class, the other parameters absent (the noteworthy route at the current season) | 947 |
| `pairs` | every pair of filter parameters of each list route and each page exception, twice: two catalogue values whose rows overlap, and two whose rows do not (an empty list) | 184 |
| `metrics` | every column of `schema.json` as `metric`, with `ascending` absent, `true` and `false`, `limit=100`, across all seasons (371 columns, 1,113 lines); three columns per table at an offset of 100,000 where the table is that long; per table the `metric` values that must be refused: a name no column has, a real column in other case, another table's column, the row store's own columns (`rid`, `k`, `ord`, `h`, `body`, `cols`), the matches table's extra columns (`order_key`, an `nb_` column, `board_rows`), `""`, `epa;--`, `epa desc`, and `%65pa` | 1,215 |
| `walks` | for every column and both directions, a walk of the table's walk scope (a filter from the catalogue giving 200 to 400 rows) at `limit=100` (742 walks); per list route three walks with no `metric` (an ordinary scope, a district scope through events where the route has one, and one team across every season); three bulk walks of `/v3/matches?year=2026` (no metric, `metric=time` ascending, `metric=red_score` descending) and two of `/v3/team_years?year=2026` | 2,127 pages |
| `seasons` | each season from 2002 to 2028 (the first, every one, the current 2027 with no match played, the next): `/v3/events?year=`, `/v3/team_years?year=…&metric=epa&limit=5`, `/v3/team_events?year=…&limit=5`, `/v3/matches?year=…&metric=time&limit=5`, `/v3/site/noteworthy_matches/{y}`, `/v3/years?metric=year&ascending=true&offset=<y-2002>&limit=1`; 2021, which the tables do not hold, among them | 162 |
| `entities` | list requests about the catalogue's edge entities (below): a team with no events, an event with no matches, offseason events, a season with no ranks, teams with letters in their keys, a championship division and Einstein, a replayed match | 46 |
| `http` | below | 268 |
| `http-legacy` | the legacy slice: the HTTP part's lines but the pipeline's paths, through the legacy API address as test-forwarded requests, against the test address asked directly | 264 |
| `bursts` | five page bursts, each 33 bulk pages of the bursting client (`/v3/matches?year=2026&limit=1000&offset=…`) sent at most 4 in flight, then from a supply of 60 more (`…&metric=key&ascending=true&limit=1000&offset=…`) while the second client has fewer than 5 lookups from the row store; the app burst, each of the four app clients' 1 bulk page of team years and 9 of a team's matches (`/v3/matches?team=…&year=2026&metric=time&limit=15`), then from a supply of 100 more teams' matches by the same rule, each client at most 4 in flight; the over-limit burst, 9 whole-table sorts of the matches and 20 bulk pages of the over-limit client sent at once, then whole-table sorts from a supply of 271 (`/v3/matches?metric=…&ascending=…&limit=99&offset=…`) as its answers come, until one is refused, at most 300 in all; beside each burst the second client's supply of a team's matches in a season (`/v3/matches?team=…&year=…`), 300 (800 beside the over-limit burst), asked one every 100 ms after each answer until the burst's own clients have every answer, the rest not asked. No request of the part is asked twice or by another part, and the offsets and teams move with the minute the run started, so no two runs ask the same; test address only | 3,805 |
| `idle` | a lookup and a bulk page as the run's first requests, and again after each of two pauses of 10 minutes in which the run sends nothing; test address only | 6 |
| `publish` | armed for the whole run: the runner reads `GET /_row-store/main/meta` every 2 s, and every 0.25 s while the run only waits in this part, since a publish of few rows is open for under a second (the row store's token read from Google's secret store into its own process, as the rig's commands do), and while a publish is open sends 20 lookups and 5 bulk pages, each line stating the status its answer must have, and asks the test address for the previous publish's answer to a request it asked before the publish (once that publish has been in force for the whole of the cache's bound, `IN_FORCE_MAX_AGE_MS` in `api-worker/src/cache_bound.ts`, 30 s); 6 s after its commit it asks that request again of both sides, and again once the cache's bound has passed since the commit; the lookups, pages and the previous answer at the test address only | 26 a publish |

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
made again only when the season turns or an entity it names is gone. Every invocation that
runs the `publish` part first asks each distinct request of that part once of the server's
own address (paced) and of the test address, with no publish: each must answer the status
its line states at both sides, and the two answers must agree. Otherwise the run refuses to
start, naming each such line, and the catalogue is made again (on Fri 2026-12-25 its team
with no events, team 0, had left the teams table, and a run failed at its end on it after a
recompute had been spent). The other parts need no such check: their lines are compared with
the server, so a gone entity shows as equal answers. It holds:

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
| Asked of both sides (`lookups` to `http`) | 5,129 over the sample catalogue |
| Asked of the test address only (`bursts`, `idle`, the HTTP part's pipeline paths, and `publish` for each publish seen) | 3,805 generated for the bursts, of which about 500 to 1,000 are asked, about 10 more, and 26 a publish |
| Asked of the legacy API address and the test address (`http-legacy`) | about 260 |
| Sort values read from the test address to judge ties | one read per differing metric page, at most 100 keys each |

The generator prints its exact counts per part (`--count`); the suite pins them
(`generator.test.ts` "its size per part is the document's table"), so a change of the route
table, the schema or the catalogue that changes them is seen and this table changed with it.

**Pacing.** Before the cutover the server still answers every client on one thread, so the
run must not crowd them out. Side A is asked one request at a time, and after each answer
the runner waits twice that answer's time, and at least 0.25 s, before the next: the run
holds the server at most a third of the time. At the server's median service time of
0.13 s that is about 2.6 requests a second; a real client arriving meanwhile finds the server
busy with a synthetic request about one time in three and waits at most that request's
remaining time (0.13 s at the median, about 1.5 s for a sort across every season). Side B
is asked at the same moment as side A. The `http-legacy` part asks no server (its requests
are forwarded to the test address), so no client of the server is at risk from it at any
hour, but it is paced the same way after each answer of the legacy API address, so the
runner's client stays well within the API Worker's own limits: two requests a line at the
test address, about 340 a minute as paced, against 600. The legacy zone has no rate
limiting rule since Mon 2026-12-21 12:16 PT, when it was deleted.

**Hours.** Parts that ask the server run only inside **the window**, six Pacific hours in
which real clients ask the server least, so that the run's requests, paced as above, fall
outside their busy hours. The window is a stated setting, `SYNTHETIC_WINDOW` in the rig's
Makefile (`11-17`: 11:00 to 17:00 PT), given to the runner as `--window`. Before each run
`make quiet-hours` checks it against the last 7 days of the server's API latency summary
lines (public requests per Pacific hour; the synthetic test's and the rig's own requests,
user agents `statbotics-synthetic-test/` and `statbotics-rig`, left out, counted from the
server's request logs, which carry the user agent its summary lines do not, so a run, a
catalogue or a check cannot change the reading). **The rule**, over the daily differences
(the window's requests less the quietest six hours', the latest whole day of each paired
with the latest of the other; at least 2 whole days of both, or the window cannot be judged
and does not hold): the window holds unless (a) their mean is over the noise of the mean
(their sample standard deviation over the square root of their number), a difference that
lasts; or (b) the latest whole day's difference is past the earlier days' mean by more than
2 of their standard deviations (with at least 2 earlier days), a shift refused on the first
whole day it shows, which chance gives about 1 day in 40. When it does not hold,
`quiet-hours` exits 1 naming the quieter window, `make synthetic-test` starts nothing, and a
person moves `SYNTHETIC_WINDOW`. The window is not chosen by the reading itself, because
windows within the noise of each other trade places from night to night (on Sun 2026-12-20
the quietest was 21:00 to 03:00 PT, 512 requests a day fewer than 11:00 to 17:00; on Mon
12-21 the order was reversed; the daily differences' standard deviation about 2,288, the
noise of their mean over 7 days about 865), and a run cannot be planned around a window that
moves. The rule is relative only: `quiet-hours` prints the window's public requests an hour
beside the most the run asks the server (about 9,360 an hour at the server's median answer),
but on noisy days a busier window can hold, and the run's protection of real clients is then
its pacing (a third of the server's time) and its stop rule. A run fixes its window at its
start and records it as its run file's first line; a resume keeps to the recorded window,
whatever `--window` says later, so the window cannot move under a run, and `make
synthetic-test RESUME=…` checks that recorded window, not the setting. The runner refuses to
start such a part outside the window, and pauses at the window's end, writing where. Parts
that ask only the test address or the legacy API address run at any hour, as does `publish`
(it asks the server one paced request a publish), and `make synthetic-test PART=` one of
them checks no window. Only the owner overrides the window, for one invocation at a time:
`make synthetic-test WINDOW_OVERRIDE='<who said it and when>'` writes that note to the run
file before any request and runs at any hour, the pacing and the stop rule unchanged.

**The stop rule.** For each part, route (a path's first two segments) and size band the
runner keeps a baseline, the median time of side A's first 20 such answers in that part;
the bands are every answer under 4 KB together, then bands doubling in size. Answers are
compared only with like answers because the server's time grows with its answer's size (on
Sat 2026-12-19 a `team_years` list of 1 MB took 1.5 s where an empty one took 0.2 s) and
differs by route (on Sun 2026-12-20 a first sort of `/v3/years` took about 500 ms, an
`/v3/events` page of the same size about 170 ms, the server answering a lookup in 120 ms).
It stops, writing the last line done, when the median of side A's last 20 answers of the
latest answer's route and band is over three times their baseline, or when three of side A's
last 20 answers are 5xx or no answer. Answer times are read on a clock that never runs
backwards. A 5xx that a server defect explains by the request alone
(`path-integer-too-large`, on every ask of its line) is not counted; a `transient-5xx` is. `make synthetic-test RESUME=<run file>` goes on from the line
after the last one written, inside the run's recorded window (on a later night if need be).

**Length.** The server's busy time is that of about 1,600 small answers at its median of
0.13 s, about 1,230 metric pages of which the ones across every season of matches, team events
and team years cost about 1 to 1.5 s each at the server, about 2,100 walk pages, 85 bulk pages
at about 0.75 s, and its stalls (its 99th percentile was 3.8 to 30.7 s by route family): about
one to two hours. Paced to a third, a run takes about three to six hours of window, so one or
two days' windows, the `publish` part apart, which waits for publishes as they come (after
Sat 2026-12-19, when no event is live, mainly the daily jobs').

**Transfer.** About 2.5 GB from each side, uncompressed at the server's own address: the
walks of team years (about 17 KB a row) and the bulk walks are most of it.

## How results are classified

Each line asked of both sides gets one class, in this order:

1. **Equal**: the same status, content type and body bytes; for the HTTP part also the same
   headers, but those of the allowed list below. `/info` is compared by status, content type
   and its keys only: its figures move with every run. `/v3/data/failures` is compared whole
   (status, content type, every field, headers in the HTTP part) but for the fields that are
   clocks by definition, listed in `classify.ts`'s `CLOCK_FIELDS`: `checked`, the moment the
   server made the answer (`backend/src/failures/route.py`). Both sides are two calls of the
   server, a second or more apart, so `checked` differs whatever the API Worker does; any
   other difference is a Worker defect. Its 503 (a source failing) is its answer, not a 5xx
   of the side. In the legacy slice both sides are the API Worker, which names in a
   redirect's `location` `https://` and the address its client asked: an answer with a
   `location` is equal when both sides answer 307 to the request's path without its trailing
   slash, with the request's query, side A's `location` naming the legacy API address and
   side B's the test address, the bodies the
   same bytes and no other header differing; any other `location` there, the same one at
   both sides included, is a Worker defect.
2. **Equal under ties**: [the interfaces](2026-12-17-server-on-cloudflare-interfaces.md),
   section 9.4, rules (a) and (b), with each row's sort value read from the test address's
   `GET /_compare/sort-values`.
3. **Order undefined at the server**: section 9.4's rule (c) for a page; for a walk, the
   API Worker's pages are a partition of its whole list, every row the server gave is a row
   of it with every field equal (rows are compared whole, never by their keys alone), both
   lists have one length, and either
   - the server's pages overlap or drop rows (seen in its own pages) and the metric's values
     come in the same sequence on both; or
   - the walk has no `metric` and is of a list whose order the server leaves to its plan
     (`/v3/matches` with a `district`, `/v3/team_events` with `norcal` or `socal`: its query
     has no `ORDER BY`, and the join of the rows to the district's events gives them in a
     sequence that depends on the request), its pages hold the same rows, whole, at both
     sides and overlap at neither, and both sides' whole lists (the request without its `limit` and
     `offset`, read 1,000 rows a page, read only for such a walk with a page that differs)
     show the server keeping no order: the server's whole list holds the walk's rows, each
     once and no other, in another sequence than its own pages gave them, and the API
     Worker's whole list is its pages in their sequence.

   A walk whose order the server defines (one with a `metric`, or of any other list) is
   never in this class when its order differs, nor such a walk whose server pages follow its
   own whole list. A walk is not asked again: a row whose value changed between the walk's
   page reads and the whole-list read (a publish in between) is a Worker defect, judged from
   the run file's publish lines and the progress file, never excused by the rule.
4. **Server defect**: the whole difference of the line, every differing header and the
   body, is what a signature of the list below covers. A signature excuses only the fields
   it names; a line with a listed defect and any other difference is a Worker defect.
5. **Unstable**: a difference that does not repeat. Every differing line is asked again
   three times of both sides, 2 s apart, with the row store's publish number in force read
   before each ask. When the later asks agree, the line is unstable and is judged only on
   evidence: `publish` (the publish number in force changed between the first ask and the
   agreeing ones) or `server_varies` (side A's answers differ among themselves while side B's
   do not, and side B's are equal or equal under ties to one of side A's). An unstable line
   with neither is a Worker defect. Never counted equal.
6. **Worker defect**: every other difference, and, whatever the server answered, any 5xx of
   the API Worker, a walk of the API Worker whose pages overlap, drop a row or disagree
   with its whole list's length, and a header outside the allowed list. A Worker defect
   whose cause turns out to be the server's moves to the list below only with its evidence,
   by a change of this document.

**The allowed headers** (HTTP part), each with why it may differ:

| Header | Why |
|---|---|
| `date` | the moment of each answer |
| `server`, `cf-ray`, `alt-svc`, `nel`, `report-to` | Cloudflare's, per request and location |
| `server-timing` | Cloudflare's: the request's durations at its edge, its origin and its Worker (`cfEdge;dur=…,cfOrigin;dur=…,cfWorker;dur=…`), different at every request; on every answer read over HTTP/1.1 through a Worker (seen at the preparatory ship of Thu 2026-12-17) |
| `cf-cache-status` | Cloudflare's: `DYNAMIC` for the proxied server, `HIT` for an answer the API Worker took from its cache (the plan's decision 28) |
| `x-cloud-trace-context` | the server's only: Google's trace of the request, which no client needs |
| `x-statbotics-release` | the API Worker's only, added on purpose: the ship's checks read it |
| `x-row-store-rows-read`, `x-row-store-age-ms`, `x-row-store-idle-ms` | the test address's only (interfaces 16.3): the row store's account of one read |

Every other header, the CORS headers, `content-type`, `content-encoding`, `content-length`,
`vary`, `location`, `allow`, `age`, `last-modified` and `accept-ranges` included, must be
equal, except that two bodies equal under ties may differ in `content-length`, which each
side's then must state as its own body's length, and that the server's `age` beside its
`cf-cache-status: HIT` is not compared when the API Worker's answer has none: Cloudflare's
cache answered for the server at a path it takes by default (`/favicon.ico`, `/robots.txt`;
interfaces 16.3, "The browser cache header") and counts the seconds it has held the
answer, which no answer the API Worker makes carries (`HEAD /favicon.ico` at the primary
API address, Sun 2026-12-20: `age: 107`). Bodies are compared after the content
encoding is undone; outside the HTTP part `content-encoding` and `content-length` are not
compared (the server's own address does not compress).

## Server defects

The list against which class 4 is judged. Each entry has its signature, the fields it
covers (nothing else on the line may differ) and its evidence.

| Id | Signature and the fields it covers | Evidence |
|---|---|---|
| `redirect-origin` | both sides answer 307 to the same path and query; only the value of `location` differs: the server's names `http://` and the server's own address, the API Worker's `https://` and the address asked (the API Worker carries the server's `content-type` and `content-length`, interfaces 16.3, so they must be equal) | `GET /v3/years/?limit=1`, Thu 2026-12-17 07:2x PT: at both API addresses the server's `location` was `http://<the server's own address>/v3/years?limit=1`; the test address's was `https://api-test-statbotics.popcornpenguins.com/v3/years?limit=1` |
| `tied-pages` | a metric walk whose server pages overlap or drop rows of equal value; covers the pages' bodies only, the API Worker's walk a partition of its whole list and every row the server gave one of its rows | [the live differences](2026-12-17-server-on-cloudflare-live-differences.md), cause A: `/v3/years?metric=foul_mean&ascending=true` ten a page gave 21 distinct seasons of 25 |
| `plan-pages` | a walk with no `metric` of `/v3/matches` with a district, or `/v3/team_events` with `norcal` or `socal`, whose server pages overlap or drop rows; covers the pages' bodies only, as `tied-pages` | the live differences, cause B: `/v3/matches?district=ont` read 1,000 a page gave 834 rows twice and 834 never |
| `path-integer-too-large` | the server answers 500 with exactly `{"detail":"Internal Server Error"}` to a one-row route whose path number is outside a signed 128-bit integer; the API Worker answers 404 with the server's not-found body for the route (`Team <n> not found`, `Year <n> not found`, `Team year <team> <year> not found`, `Team event <team> <event> not found`), in the same content type; covers the status and the body | the synthetic test's run of Sat 2026-12-19, line `lookups/41`: `/v3/year/<300 ones>`; the boundaries by route in [the live differences](2026-12-17-server-on-cloudflare-live-differences.md), cause C |
| `transient-5xx` | the server's first answer is a 5xx or none within 60 s; covers that first answer whole, and the later asks of class 5 must answer what the API Worker answered | the server's stalls (the design's "What is wrong as of Wed 12-16"); every such line is listed in the run's summary with the server's Sentry issue, if any |

## Latency

Every answer of side B is timed at the runner, to its headers and to its last byte, and its
Cloudflare location read from `cf-ray`. The lines are the owner's: a 99th percentile of 2 s
for ordinary requests and 5 s for bulk pages (a list request with `limit=1000`), time to the
last byte. They are judged over all side B answers of the parts asked of both sides, for the
`idle` part, for each publish seen, and in the bursts as below. The runner's own link is
part of the time, as in the design's measurements; the run file keeps both times, so a slow
link shows as a gap between the headers and the last byte. A refusal is never within a
line, however fast: every client of these parts is within its limits.

**The bursts and the limits.** The owner's requirements: a heavy client may be queued;
queuing a misbehaving client must not slow other clients' requests; abuse is refused with a
429 in the end; the heaviest burst may sit at the 5 s line, so long as burst latency is
tracked. A page's time at the runner includes any wait in the limits' queue, and the API
Worker does not tell its client that wait (its request line holds it as `queue_ms`; no
answer carries it), so the runner cannot take the wait out of a page's time. The bursts are
therefore built so that each figure judged has no wait in the limits' queue in it, and so
that each answer judged reached the row store:

- **the page bursts**: the bursting client sends its pages at most 4 in flight, its limit,
  so its pages do not wait in the limits' queue and a page's time is the Worker's time for
  it. A request leaves the queue once its answer is made, so a leave that reaches the queue
  after the client's next request could hold that request briefly; such a wait stays in the
  page's time and counts against it, never for it;
- **the app burst**: one client is held to 4 in flight, but there is no limit across
  clients, so the heaviest load on the row store from clients within their limits is
  several clients at once. The app burst is the heaviest such burst the copied traffic
  showed: `Scouty/0.1` from 4 client ids at once on Fri 2026-12-18 10:18 PT, 39 requests,
  4 bulk pages of team years and about 30 of a team's matches in 2026 ([the burst
  findings](2026-12-17-server-on-cloudflare-burst-findings.md), "The bursts"; no other burst
  of the 62 hours read came from more than 4 ids). So 4 app clients, each with 1 bulk page
  and 9 of a team's matches, each at most 4 in flight: 16 requests at the row store at once;
- **the over-limit burst**: the over-limit client sends 9 whole-table sorts (each seconds
  long at the row store, which reads such sorts one at a time) and 20 bulk pages at once.
  Whether the requests behind them wait past 30 s depends on how fast the row store answers
  (17 and 20 were refused on Mon 2026-12-21; on Thu 2026-12-24 every one of the 29 found its
  turn once, the slowest after 31.9 s), so the burst is sized from the limits' own figures as
  it runs: at each answer, until one is a refusal, the client sends more whole-table sorts
  from its supply while fewer of its requests wait than OVER_LIMIT_MARGIN (2) times the
  number the queue lets through in its 30 s at the rate its answers come (the higher of its
  rate over the burst and over its last 5 s): the queue lets one through as each of the 4
  in flight is answered, so the last of those waiting must pass 30 s. It sends at most 300
  in all, half its budget of 600 a minute, so the budget never refuses it and every refusal
  is the queue's; a rate past what 300 can outlast (about 5 answers a second) leaves no
  refusal, which the burst's verdict names with the count sent. Its answered requests' times
  hold their waits and are reported, not judged;
- **the second client**, beside every burst, asks one lookup at a time, 100 ms after each
  answer, from the burst's start until its own clients have every answer, so it is measured
  for the whole burst, the over-limit burst's 30 s of queuing included; it is never past its
  limit and never queued. Each burst lasts long enough for it by its own measure, never by a
  wait: the bursting client and each app client ask every one of their fixed requests, then
  go on from a supply (60 more pages of the season's matches by key ascending; 100 more
  teams' matches per app client) while the second client has fewer than 5 lookups from the
  row store. On Thu 2026-12-24 the app burst's 40 requests ended in 1.5 to 1.7 s, which left
  it 4. A supply covers a page or a lookup of its own client of 50 ms (25 ms for an app
  client's lookup) or more, since that client asks 4 at a time while the second client asks
  one and waits 100 ms. Its lookups are a team's matches in a season, each a request no
  other line asks, so each is read from the row store and waits behind whatever the burst
  has queued there: the figure for harm to other clients.
- **The cache**: an answer is cached for a day under the publish number in force, so a
  request asked twice, or by an earlier run under the same number, is answered from the
  cache and shows nothing of the row store. The part asks nothing twice, and its offsets and
  team numbers move with the minute the run started (a resume asks what its run asked). An
  answer from the cache that still comes is judged by its time like any other (a cached
  answer can itself wait on the publish number), and a burst whose answers from the row
  store are too few, of each kind, does not hold: the times must show the row store's load.
- **The second client's line**: it asks one lookup at a time, so a stall of any length is
  one lookup, and a burst of 30 s holds 100 to 400 of them; a 99th percentile over those
  would leave out the slowest one to four, so one stall of over 10 s could pass. Its
  slowest lookup in each burst is therefore judged against the 2 s line, and the 99th
  percentile printed beside it.
- **What the bursts do not load**: the app burst is the heaviest burst of several clients
  on record (at most 4 bulk pages and 12 ordinary requests at the row store at once, for a
  second or two); load from more clients than the copied traffic showed is not tested.

The runner prints one line per burst: its own clients' requests (count, how many of the
stated status, how many from the row store, the pages' median and max and how many over
5 s; the app burst's ordinary requests' 99th percentile; for the over-limit burst its 200s
with their median and max, its 429s with their earliest and latest time), the second
client's lookups (count, how many from the row store, maximum, 99th percentile, refusals,
when the last ended against the burst's last answer), and whether the burst holds.

## The pass condition

A run passes when all of these hold:

1. No line is a Worker defect, and every unstable line carries its evidence.
2. Every server defect names a signature of the list, and its line differs in nothing the
   signature does not cover.
3. No header outside the allowed list differs in the HTTP part or the legacy slice, and
   every line of the legacy slice is equal to the test address's.
4. The latency lines hold: side B's 99th percentile at most 2 s for ordinary requests and
   5 s for bulk pages; each `idle` answer within its line.
5. All seven bursts hold (`judgeBursts` in the runner). Every answer of its stated status is
   judged by its time, from the cache or not; a refusal of a client within its limits is a
   failure, however fast.
   - Each page burst: every one of the bursting client's 33 pages asked, and every page it
     asked answering 200; at least 90% of them (30 of 33 when no supply page was needed)
     answers from the row store; each page within 5 s. The rule is each page, not the 99th
     percentile: deliberately stricter than the owner's line, so the heaviest burst sitting
     at the 5 s line is seen page by page.
   - The app burst: every one of the app clients' 40 fixed requests asked, and every request
     asked answering 200; at least 90% of the bulk pages (all 4) and of the team's matches
     (33 of the 36 fixed) answers from the row store; each bulk page within 5 s and the
     team's matches within 2 s at the 99th percentile.
   - The over-limit burst: every fixed request of the over-limit client asked, each request
     asked answering 200 or a refusal, at least one a refusal, and each refusal after at
     least 30 s, its time in the limits' queue (a refusal sooner fails); its answers' times
     not judged.
   - In every burst, the second client: every lookup answering 200; at least 5 and at least
     90% of them answers from the row store; every lookup within 2 s (its slowest judged,
     the 99th percentile printed beside it); and its last lookup ending no more than 100 ms
     before the burst's own clients' last answer.
6. At least one publish was seen opening and committing during the run (or in a run of
   `PART=publish` alone on the same release), with every answer during it within its line
   and of the status its line states (404 for a lookup of one of the catalogue's two teams
   with letters in their keys, whose `/v3/team/{t}` answers 404 at both sides, the catalogue
   holding them for that; 200 for every other line), and the request asked again after the
   commit answered as the cache's bound allows. The bound is the API Worker's own
   (`IN_FORCE_MAX_AGE_MS`, 30 s: a cached answer outlasts a publish's commit by at most that,
   [the design](../specs/2026-12-16-server-on-cloudflare-design.md), "The API Worker and the
   row store"). Asked 6 s after the commit, within the bound, the new publish's answer
   (equal to side A, or equal under ties) and the previous publish's answer (the test
   address's answer asked when the publish was seen opening) are both equal by design, the
   latter `unstable` with the evidence of the publish; any other answer is older than the
   previous publish, a Worker defect. Asked once the bound has passed, only the new
   publish's answer holds, judged as a line of any other part asked of both sides: with the
   row store's sort values, and asked again when it still differs; a stale answer then is a
   Worker defect. The previous answer is asked only when the previous publish has been in
   force for the whole bound as the watch saw it (only then is every isolate's number that
   publish's); without it a difference within the bound is not judged and its line says so.
7. No line of the pipeline's paths was sent to side A: the runner refuses one before any
   request (`askServer`), and the run stops there.
8. The run finished every part, across stops and resumes, and no stop was left unexplained
   in the progress file.

## The Makefile target and its output

`make synthetic-test [PART=<part>] [RESUME=<run file>]` (the plan's unit D3 writes the line;
interfaces 16.9) checks the window `SYNTHETIC_WINDOW` with `make quiet-hours` (above,
"Hours"), then runs

```
node --import tsx api-worker/scripts/synthetic-test.ts --server <the server's own address> \
  --public https://api-statbotics.popcornpenguins.com \
  --legacy https://api-statbotics.iterativerefinement.com \
  --worker https://api-test-statbotics.popcornpenguins.com \
  --catalogue api-worker/scripts/synthetic/catalogue.json --window <HH-HH> \
  [--part <part>] [--resume <run file>]
```

with the user agent `statbotics-synthetic-test/1`, so its requests are kept out of the
latency report's blocks (interfaces 16.7); they stay in the limits' lines, so the user agent
lets no client leave the table the owner reads. The HTTP part's requests to the primary API
address are copied while `COPY_REQUESTS` is `1`; a copy whose client user agent is the
synthetic test's writes no `copy-difference` line (interfaces 16.5's R1 change), so the run
does not spend the daily cap `make copy-differences` reads for the cutover's line 3. The
copy token for the legacy slice and the row store's token for the `publish` part are read
from Google's secret store into the runner's process and sent in headers only. It writes one JSON line per
request line to `docs/superpowers/rig/deploy/synthetic-runs/<UTC time>-<release 12>.jsonl`
(ignored by git, as the ship logs are): the line, both sides' status, headers, body digest
and times, and its class. It prints one line per Worker defect and server defect, one line
per burst ("The bursts and the limits"), one line per item of the pass condition not met,
then

```
synthetic-test: N lines, E equal, T equal under ties, U order undefined at the server, S server defect, R unstable (R1 publish, R2 server varies), W Worker defect; A asked again; legacy L/L equal; bursts B/7 hold; publishes P seen; stops K; verdict pass|fail
```

where `B` counts the bursts that hold by item 5.

and exits 1 when the verdict is `fail`. `make synthetic-catalogue` makes the catalogue
(`--make-catalogue`).

## The contained part

In the suite, and fast (the plan's S1):

- `api-worker/test/s1/generator.test.ts`: the production profile's lines are the same bytes on
  every run; their counts per part are this document's; every route and parameter of
  `ROUTES` appears with each value of its class; every column of `schema.json` appears as
  `metric` three ways; the pipeline's paths are test-address lines only; the bursts part's
  lines by burst and client, with the statuses they state, none asked twice or by another
  part, none asked by a run a minute later; its limits equal to the API Worker's.
- `api-worker/test/s1/classify.test.ts`: hand-made vectors for each class, each server
  defect's signature and each kind of unstable evidence; a line with a listed server defect
  and another difference is a Worker defect; an unstable line without evidence is a Worker
  defect; a walk on side B that overlaps, drops or disagrees in length is a Worker defect; a
  header outside the allowed list differs; a side B 5xx is a Worker defect; the legacy
  slice's 14 slash redirects of the production run of Sun 2026-12-20 (cut from its run file
  into `api-worker/test/s1/night-2026-12-20/`) equal, and each wrong `location` a Worker
  defect; a walk with no `metric` judged against both sides' whole lists.
- `api-worker/test/s1/fixture_run.test.ts`: the fixture profile's lines (the parts asked of
  both sides, over the API fixture's entities: 1,922 lines) sent to the API Worker's
  `fetch` in the local runtime over `rows.jsonl`, classified against
  `backend/tests/data/api_fixture/synthetic_answers.jsonl.gz.base64`, the server's app's
  answers over the same fixture with the clock fixed as `answers.jsonl`'s
  (`backend/tests/test_synthetic_answers_recorded.py` holds the file to
  `record_synthetic_answers.py`'s output), taken as a client receives them at the API
  addresses (interfaces 16.3): the app asked each path with a run of leading slashes made
  one, a slash redirect given `content-type: text/html` and no length, and an answer
  Cloudflare's cache takes by default given its browser cache header. No line may be a
  Worker defect. Latency is not judged in the suite.
- `api-worker/test/s1/runner.test.ts`: the runner against four local stand-ins and a clock
  the test moves: side A asked one request at a time with its pause; no part that asks the
  server started outside the window; the stop rule and `--resume`; the bursts, idle and
  publish parts and the pipeline's paths sent to the test address only; the legacy slice
  through the legacy stand-in with the forward-test headers; the publish part's request
  asked again judged with the sort values and asked again; each publish answer held to its
  line's status, over the publish lines of the run of Sun 2026-12-20 too; a walk with no
  `metric` asking both whole lists; the summary line, the run file and the exit status;
  the bursting client and each app client at most 4 in flight (the app clients 16
  together), the over-limit client past its limit and never past 300, the second client one
  at a time; a resume asking its run's bursts and not one written whole; each rule of item 5
  of the pass condition (`judgeBursts`) with passing and failing answers, a run of the part
  passing, and a refused `idle` answer over its line. The bursts part is also run against a
  model of the limits on a clock the test moves (the API Worker's own `ClientLimits`, acting,
  with its budget, and the row store reading whole-table sorts one at a time), at a fast row
  store (pages 150 ms, lookups 60 ms, sorts 400 ms) and a slow one (900 ms, 300 ms, 3 s):
  every burst holds at both, the app burst's second client has its 5 lookups, and the
  over-limit client is refused by the queue alone after 30 s, never by its budget.

## What it cannot show

- Load from many clients in a competition season, and a crowd from one venue's address (the
  design's phase 5 tests the latter).
- The first request after hours of idle at the row store: phase 2's copies keep the row
  store busy, so the `idle` part sees a cold isolate and an empty cache, not a cold object;
  the idle probe of phase 1 answered that question.
- Clients outside the runner's region; the run file names the Cloudflare location of each
  answer.
