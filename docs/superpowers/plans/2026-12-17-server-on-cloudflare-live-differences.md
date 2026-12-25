# The live comparison's differences, by cause

The first `make compare-live` after the fill (Thu 2026-12-17 03:42 to 03:56 PT, recorded in
[the progress record](2026-12-17-server-on-cloudflare-progress.md), step 7) reported
`2451 requests, 2356 equal, 25 equal under ties, 70 differ`. A second run of the same
command's script over both request sets (Thu 2026-12-17 04:12 to 04:22 PT, read-only, the
server at `api-statbotics.popcornpenguins.com`) reported `2358 equal, 25 equal under
ties, 68 differ`; both answers of each of the 68 were recorded again at 04:24 PT. The two
of the first run not in the second (one `/v3/years`, one `/v3/matches`) did not recur;
the server's order of rows of equal value changes from minute to minute (cause A below),
so a tie the first run caught can be equal bytes in the second.

No difference is a wrong answer of the API Worker. Every one is an order the server
leaves undefined, which the comparison could not judge. No stored row changes, and the
row store needs no new fill.

| Cause | Count (second run) | Example request | Fix |
|---|---|---|---|
| A. Rows of equal metric value, in an order the server leaves undefined, whose value the answers do not show under the metric's name | 60: `/v3/years` 33, `/v3/matches` 10, `/v3/team_events` 5, `/v3/team_years` 5, `/v3/teams` 4, `/v3/events` 3 | `/v3/teams?district=ca&metric=wins&limit=5`: teams 971 and 399 both have 536 wins; the server keeps 971 at the page's end, the API Worker 399 | The comparison reads every row's sort value from the API Worker's new read `GET /_compare/sort-values` |
| B. A page of a list whose order the server leaves to its plan: `/v3/matches` with any `district`, `/v3/team_events` with `district` `norcal` or `socal`, no `metric`, with `limit` or `offset` | 8: `/v3/team_events` 6, `/v3/matches` 2 | `/v3/team_events?district=norcal&limit=10`: the server's page is ten 2027 rows, the API Worker's ten 2026 rows | The comparison judges such a page against both sides' whole lists |

## A. Rows of equal metric value

**What the server does.** `_query` in `backend/src/db_duckdb/main.py` sorts a list by
`ORDER BY "<metric>" ASC|DESC` and nothing else. SQL leaves the order of rows with equal
values undefined, and DuckDB's sort keeps no order for them: the parallel scan of the
season's files and the LIMIT's top-N choose. The API Worker orders such rows by `ord`
(season, then key), which is one of the orders the server may give.

**Why it is undefined at the server, with evidence** (all read-only, Thu 2026-12-17 PT):

- The same request with and without `limit` puts the tied rows in other orders:
  `/v3/years?metric=comp_3_mean&ascending=true&limit=5` answered seasons
  `2003, 2007, 2002, 2009, 2013`; without `limit` the list began `2007, 2013, 2003, 2011`.
  The seasons before 2016 have no components, and the fixture's 2002 holds `0.0` there.
- Consecutive pages overlap and leave rows out: `/v3/years?metric=foul_mean&ascending=true`
  read ten seasons a page gave 21 distinct seasons of 25;
  `/v3/matches?year=2026&metric=blue_1&ascending=true` read ten a page for four pages gave
  35 distinct matches of 40. A client paging through such a sort can miss rows and see
  others twice. This is a defect of the server (and of upstream Statbotics, whose query is
  the same); the API Worker does not imitate it, and its pages are consistent.
- The server answers the same request differently over minutes: the `comp_3_mean`
  request above answered `2003, 2007, 2002, 2009, 2013` at 04:15 PT and
  `2009, 2012, 2006, 2003, 2015` at 04:24 PT. Asked several times within a minute it
  answered the same.

**Why the fixture did not show it.** On the API fixture's small files DuckDB returns tied
rows in file order, which is `ord`: `ORDER BY blue_1 ASC` over the fixture's 2026 matches
lists the three matches of team 8, then the three of team 16, each in key order (DuckDB
1.5.4). The whole tables of production have many row groups read in parallel.

**Why the comparison counted them.** `equalUnderTies` accepts a tie only when it can read
each row's sort value. The live comparison gave it none, so it read the row's field of
the metric's name. Most metrics are not shown under their own name: a team's `wins` is at
`record/wins`, a match's `blue_1` in `alliances/blue/team_keys`, a season's `comp_3_mean`
at `breakdown/<the season's name>_mean`. Some are not shown at all: a season's means and
rate counts before 2016 (`foul_mean`, `rp_count`, `comp_0_mean` …), the percentiles of a
component a season does not have (`comp_9_epa_75p` for 2022), a match's `red_foul`. Of
the 60, 30 show the value somewhere in the answer and 30 do not (29 `/v3/years`, the
`red_foul` sort of `/v3/matches`).

**The fix.**

- The API Worker answers `GET /_compare/sort-values?path=<list route>&metric=<column>&key=<row key>…`
  with `200 {"values": {key: value}}`: each key's value of the metric as the row store
  sorts the list by it (`year`'s metrics from `cols`), a key the route's table does not
  hold left out. At most 100 keys; a path that is not a list route is 404, a metric that is
  no column is the list's own 400, another method 405. It reads the row store `main`,
  is never cached, and changes nothing (`api-worker/src/sort_values.ts`, the read
  `sort_values` in `api-worker/src/queries.ts`). A read counts as a request to the row
  store, so it restarts its idle clock as any read does.
- `compare-live` judges a metric request that still differs after it is asked again with
  `sortValueOf` read from that path at `--b`, for every row either answer holds. An answer
  of the path other than 200 stops the run, naming the request.

**Tests.** `api-worker/test/c1/sort_values.test.ts` (the read);
`api-worker/test/c1/compare_live.test.ts` ("a tie whose values the answers do not show is
judged by the API Worker's sort values", "sort values the test address does not give stop
the comparison, naming the request"); the recorded vector
`api-worker/test/c1/live_vectors.json` (the `wins` example, both answers as recorded) in
`compare.test.ts` ("a tie recorded live is equal under ties through the row store's sort
values, and differs without them") and in `live_differences.test.ts`, which loads rows
reproducing the case into the API Worker, runs `compare-live` against the recorded
server answer and the Worker, and counts it equal under ties.

## B. A page of a list whose order is the server's plan's

**What the server does.** With no `metric` the server writes no `ORDER BY`. For
`/v3/matches` with any `district`, and `/v3/team_events` with `norcal` or `socal`, the
district filter is `"event" IN (SELECT "key" FROM <events> WHERE …)`, a hash semi-join,
and DuckDB does not keep the scan's order through it. `limit` and `offset` then keep rows
of the plan's choosing. Section 9.4 of
[the interfaces](2026-12-17-server-on-cloudflare-interfaces.md) already counts the whole
lists of these requests equal under ties in any order; a page of them was still judged
row by row.

**Why it is undefined at the server, with evidence.** The whole list of
`/v3/team_events?district=norcal` from the server holds the 297 rows of 2027, then the 327
of 2026, and within 2026 starts at team 4990, not in key order; with `year=2026` it also
starts at 4990. Read 1,000 rows a page, `/v3/matches?district=ont` gave 7,030 rows of which
6,196 are distinct: 834 rows came twice and 834 never. The API Worker's 7,030 are all
distinct and are every row the server returned, with the same bodies. Paging through such a
list at the server misses rows; this is a defect of the server, recorded and not imitated.

**The fix.** `equalUnderTies` takes, beside `sortValueOf`, both sides' whole lists
(`whole`). For such a request, two pages of one length are equal
under ties when both pages' rows are rows of the API Worker's whole list, every row of the
server's whole list is too, and the two whole lists have the same length. The server's
whole list is not required to hold every row, because its pages overlap. `compare-live`
and the synthetic test's runner read both whole lists (the request without its own `limit`
and `offset`, 1,000 rows a page) only for such a page that still differs. A request with no
`limit` is a page too: the route's default limit keeps the plan's choice of rows
(`/v3/matches?district=ont` answers its first 1,000 of 7,030; the synthetic test's run of
Sun 2026-12-20, lines `parameters/687` to `696`).

**Tests.** `api-worker/test/c1/compare.test.ts`: "a page of such a list holding other rows
of the whole list is equal under ties, given both whole lists", "the server's whole list
read page by page may hold a row twice and miss another", "a page of such a list differs
when a row is no row of the other side's whole list, or the whole lists differ";
`compare_live.test.ts`: "a page of a list whose order is the server's plan's is judged
against both whole lists".

## C. A path number too large for the server

Found by the synthetic test's production run of Sat 2026-12-19 (line `lookups/41`, its
stop at 23:26 PT), not by the live comparison: no client has asked such a path.

**What the server does.** A one-row route that takes a number in its path reads it into
its query as a 128-bit integer. A number past that answers 500
`{"detail":"Internal Server Error"}`, the same on every ask, where a number it holds and no
row has answers 404 with the route's not-found body, such as
`{"detail":"Team 170141183460469231731687303715884105727 not found"}`.

**Why it is the server's, with evidence.** Read-only GETs at the server's own address, Sat
2026-12-19 23:30 to 23:35 PT:

| Route and number | Last number answered 404 | First answered 500 |
|---|---|---|
| `/v3/team/{team}`, `{team}` of `/v3/team_year/{team}/{year}` | 2^127 − 1 (39 digits) | 2^127 |
| `/v3/year/{year}`, `{year}` of `/v3/team_year`, `{team}` of `/v3/team_event/{team}/{event}` | 2^128 − 1 (39 digits) | 2^128 |
| every one of them, negative | −2^127 | −2^127 − 1 |

`/v3/site/noteworthy_matches/{year}` answers 200 with empty boards at both sizes. The API
Worker answers 404 with the server's not-found body for every such number. A 500 is
an error no client can depend on, so the API Worker's 404 stands.

**The fix.** The synthetic test's server defect `path-integer-too-large` (`classify.ts`)
covers a line whose whole difference is the server's 500 with exactly that body, the API
Worker's 404 with the route's not-found body, one content type, and a path number outside a
signed 128-bit integer. A 500 on any other request does not match. The runner's stop rule
does not count a 5xx this signature explains.

The server's 500 is a defect against the server's own rule that no value a caller can send
is a server error (`backend/tests/test_api_errors.py`), and it opened four Sentry issues at
each synthetic run (STATBOTICS-SERVER-T, -V, -W, -Z). The server's reads now answer a bound
number past a signed 64-bit integer, which no column holds, as naming no row
(`src/db_duckdb/main.py`, `_names_no_row`): 404 with the route's not-found body, the API
Worker's answer, and on such a line the two sides are equal. Upstream's code (`cph-master`)
answers every failed one-row read 500 with `{}`, a not-found entity included, so on these
requests neither side matches upstream byte for byte; the mirror's 404 for a request naming
nothing is its rule since Wed 2026-12-16.

**Tests.** `api-worker/test/s1/classify.test.ts`: "path-integer-too-large: the server's
500 for a path number past a signed 128-bit integer, the Worker's not-found 404";
`runner.test.ts`: "a 5xx a listed server defect explains does not count toward the stop
rule; an unexplained one does".

## Proof against the differing live requests

- Cause B needs nothing deployed: `compare-live` from this branch over the 8 requests
  against both live addresses gave `8 requests, 0 equal, 8 equal under ties, 0 differ`.
- Cause A needs the new read deployed. Over the 60 recorded answer pairs, `equalUnderTies`
  with each row's value read where the server's own serialiser puts the column (found by
  building each table's model with a distinct value in every column and locating each in
  `to_dict()`) judged 26 equal under ties and 4 equal (the server's order had changed
  since the run). The other 30 hold values no answer shows; they are proved only by the
  command below. The live `wins` example also runs end to end through the API Worker in
  `live_differences.test.ts`.

**After the next ship**, the coordinator runs

```
make -C docs/superpowers/rig/deploy compare-live
```

and expects `D` = 0 in `compare-live: N requests, E equal, T equal under ties, D differ`.
`T` rises from 25 by about the 68. A difference left is a wrong answer or a sort value
that differs, named by its first JSON pointer.

## What must change elsewhere

- [The interfaces](2026-12-17-server-on-cloudflare-interfaces.md): section 7 gains the
  read `GET /_compare/sort-values`; section 9.3 says `compare-live` reads it from `--b`
  and reads whole lists for a page of an undefined order; section 9.4's signature gains
  `whole?: { a: unknown[]; b: unknown[] }` and rule (c).
- [DEPLOY.md](../rig/deploy/DEPLOY.md) §3, "Comparing the answers": the same two sentences.
