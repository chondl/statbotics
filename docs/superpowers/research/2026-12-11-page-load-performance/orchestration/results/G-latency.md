# G: what the emulated latency did, and a real one to replace it

Strand G of the page load performance assessment. Terms are those of
[common.md](../briefs/common.md). Part 1 reads strand A's records; part 2 prepares a way to
add real round-trip time in this container; part 3 lists the runs that would replace the
emulated figures. Nothing in this strand started a browser, changed the network or sent a
request to the three addresses.

## Short answer

- **`Network.emulateNetworkConditions` latency is a per-request floor, not an added
  round trip.** Chromium holds each response's headers until `latency` ms after the
  request was sent; a response slower than that is not delayed at all. On `broadband`
  (40 ms) no request from the network waited less than 40 ms, and the medians did not
  move (data address fetch on a reused connection: 83 ms `direct`, 84 ms `broadband`).
  On `phone` (150 ms) waits sit on a 150 ms floor (median 155 ms), which added a median
  74 ms per address over `direct`, not 150 ms.
- **Connection setup was not delayed at all**: TCP connect and TLS handshake to the site
  address and to the data address are the same on all three network profiles (data
  address TCP connect median 48 / 47 / 51 ms).
- **Chromium's caches were not delayed; 304 answers were floored like any network
  request.** CORS preflights were not delayed.
- **The throughput limit did show**, as one budget shared by all concurrent downloads,
  and is what made `broadband` slower than `direct`, not its latency.
- So a `broadband` time to content drawn is `direct` with a 50 Mbit/s shared download
  limit; a `phone` time is `direct` with each request's wait raised to 150 ms, the CPU
  slowed 4x and a 9 Mbit/s limit. For a cold load, a real 150 ms link would add about
  **0.7 to 0.85 s more** to content drawn than the `phone` figure shows (derived, not
  measured; table in section 1.7).
- **Replacement:** `tc netem` and network namespaces are not usable here (no
  capabilities, no `tc` or `ip`, no user-mode network helper). A SOCKS5 proxy that holds
  every byte of every connection for half the added round trip in each direction is
  ready in [delayproxy.py](../../harness/latency/delayproxy.py), with a runner that uses
  strand A's [run.js](../../harness/run.js) unchanged. It was self-tested on loopback only.
- `direct` is about 32 ms from Cloudflare's LAX edge, which is already inside the range of
  a fixed home connection. The runs worth adding are a proxy control, about 50 ms and
  about 100 ms (section 3).
- **Measured (Part 3):** the proxy added the asked round trip to every handshake and
  request (TCP connect +16 / +68 ms for 18 / 68 ms asked; cache hits +1 ms). At a real
  100 ms round trip, median cold content drawn is 1,236 to 2,149 ms and repeat 297 to
  513 ms across the five scenarios; the cold rise over the proxy control is 99% of part
  1's derivation summed over the five. The proxy itself costs 0 to about 300 ms on cold
  loads (believed: HTTP/3 off) and about nothing on repeat.

## 1. What the emulation did (part 1)

### 1.1 Source and method

Strand A's records in `harness/data/`, focus scenarios only (the 14 scenarios measured on
all three network profiles: home, teams-2027, teams-2026, team-254, team-6238, team-10500,
team-254-2024, event-2026casnf, event-2026new, event-2024casj, event-2026cc,
match-2026casnf_qm1, match-2026casnf_sf1m1, match-2024casj_qm1), load modes `cold`,
`repeat` and `repeat-expired`: 378 records on `direct`, 378 on `broadband`, 294 on
`phone`, read Fri 12-11 09:20 PT while strand A's campaign was still running other page
kinds. The script is [emulation.js](../../harness/latency/emulation.js); its full output is
`harness/latency/emulation.txt`. Every figure below is from that output.

The profile is applied in `run.js` `setup()` with `Network.emulateNetworkConditions`
(`latency` 40 or 150 ms, throughput 50/10 or 9/2 Mbit/s) on the page's CDP session, and
`Emulation.setCPUThrottlingRate` 4 on `phone`. Per request, the records hold Chromium's
ResourceTiming: **wait** below means from the request sent (`sendStart`) to the first
byte of the response headers (`receiveHeadersEnd`); TCP connect is `connect` minus `tls`.

### 1.2 Wait for the first byte: a floor from the moment the request is sent

Wait in ms, requests from the network on a reused connection, `cold` load mode:

| requests | network profile | n | min | p10 | median | p90 |
|---|---|---|---|---|---|---|
| data address `fetch` | direct | 1,179 | 32 | 52 | 83 | 148 |
| | broadband | 1,174 | 41 | 52 | 84 | 130 |
| | phone | 917 | 150 | 152 | 155 | 168 |
| site scripts, HTTP/2 | direct | 2,115 | 42 | 69 | 113 | 202 |
| | broadband | 2,095 | 47 | 72 | 121 | 209 |
| | phone | 1,598 | 151 | 153 | 165 | 225 |
| site scripts and lazy chunks, HTTP/3 | direct | 2,195 | 39 | 59 | 88 | 150 |
| | broadband | 2,216 | 42 | 59 | 87 | 145 |
| | phone | 1,753 | 151 | 152 | 158 | 191 |
| site images | direct | 322 | 37 | 58 | 87 | 145 |
| | broadband | 319 | 43 | 61 | 90 | 137 |
| | phone | 248 | 151 | 152 | 157 | 183 |
| the document (new connection) | direct | 126 | 52 | 65 | 90 | 136 |
| | broadband | 126 | 51 | 67 | 96 | 160 |
| | phone | 98 | 152 | 152 | 153 | 165 |

Over every request from the network in the focus records (all load modes): on
`broadband`, 0 of 9,547 waits were under 40 ms, against 391 of 9,534 on `direct`; on
`phone`, 97 of 7,673 waits were under 150 ms (all of them CORS preflights to
thebluealliance.com, see 1.5) and 3,370 (44%) sat within 149 to 155 ms, against 8,405 of
9,534 under 150 ms on `direct`.

Same address, same scenario and load mode, median wait per address minus its `direct`
median (addresses with at least 3 runs on each side):

| requests | broadband minus direct: p10 / median / p90 | phone minus direct: p10 / median / p90 |
|---|---|---|
| data address `fetch`, 131 addresses | -21 / -2 / +20 ms | +47 / +74 / +91 ms |
| site scripts HTTP/2, 235 addresses | -18 / +7 / +28 ms | +31 / +51 / +75 ms |

**Reading.** If the latency were added on top of the real round trip, `broadband` would
be about 40 ms above `direct` and `phone` about 150 ms above. Instead `broadband` equals
`direct` (its 40 ms floor sits below almost every real wait, which is a 32 ms round trip
plus 20 to 80 ms of edge time, see [C-delivery.md](C-delivery.md)), and `phone` is
`max(real wait, 150 ms)`. The document's wait floors at 150 ms although its connection
took about 100 ms to set up before it, so the floor counts from the request sent, not from
the start of the request.

This matches Chromium's source (seen, `main` branch, Fri 12-11):
`services/network/throttling/throttling_network_transaction.cc` takes `send_end` from the
transaction's load timing when the response headers arrive and sets
`min_receive_headers_start = load_timing_info->send_end + latency`;
`throttling_network_interceptor.cc` keeps a finished start in `suspended_` until
`now - latency_length_ >= send_end`. A response that arrives later than that is released
at once. Lighthouse's documentation says the same in general terms: DevTools throttling
is request-level, "in real mobile connectivity, latency affects things at the packet
level rather than the request level", which is why DevTools' own Slow 4G preset sets
562.5 ms of request latency to stand for a 150 ms packet round trip
([Lighthouse, throttling.md](https://github.com/GoogleChrome/lighthouse/blob/main/docs/throttling.md)).

### 1.3 Connection setup was not delayed

New connections in `cold` loads, ms, median (p10 / p90):

| connection | measure | direct | broadband | phone |
|---|---|---|---|---|
| site address, the document's (HTTP/2), n 126 / 126 / 98 | TCP connect | 40 (26 / 94) | 47 (32 / 93) | 56 (29 / 97) |
| | TLS | 56 (43 / 107) | 58 (42 / 105) | 67 (43 / 113) |
| data address (HTTP/2), n 126 / 126 / 98 | TCP connect | 48 (31 / 101) | 47 (32 / 88) | 51 (27 / 95) |
| | TLS | 61 (42 / 111) | 59 (44 / 105) | 71 (47 / 125) |
| third parties, n 468 / 468 / 380 | TCP connect | 28 (18 / 43) | 29 (17 / 45) | 27 (17 / 54) |
| | TLS | 43 (32 / 60) | 44 (32 / 63) | 44 (31 / 62) |
| site address DNS | lookup | 0 | 0 | 0 |

The emulated 40 or 150 ms appears in none of them. The small rise on `phone` is believed
to be the 4x CPU slowdown on the TLS work and on the event loop, not latency. The
throttling code above wraps the HTTP transaction after its connection is set up; nothing
in it holds the TCP or TLS handshake. The HTTP/3 connection to the site address (opened
after the `alt-svc` answer) was seen with a handshake only twice in these records (52 ms
and 49 ms TLS on `broadband` and `phone`); later ones reuse it.

The connection to the data address is on the request chain of every focus scenario: the
site has no `preconnect` to it (`frontend/out/index.html`), and the first data request
spends a median 113 ms between its start and its send on `direct`, of which 110 ms is
connect plus TLS (120 cold records).

### 1.4 Caches and revalidation

| requests | measure, ms | direct | broadband | phone |
|---|---|---|---|---|
| from the disk cache (`repeat`, `repeat-expired`), n ~10,400 / 10,400 / 8,000 | start to end, median (p90) | 2 (6) | 2 (6) | 1 (4) |
| from the memory cache, n ~11,400 / 11,400 / 8,800 | start to end, median (p90) | 0 (0) | 0 (0) | 0 (1) |
| answered 304 (all site images on `repeat*`), n 882 / 882 / 686 | wait, min / median | 37 / 67 | 41 / 70 | 150 / 153 |

Chromium's caches answer above the throttled transaction (the HTTP cache wraps the network
transaction), so cache hits were never delayed; a 304 is a network round trip and was
floored like a 200. The document was never answered 304 in these records (0 of 252,
252 and 196 `repeat*` documents).

### 1.5 Kinds of request

The site's document, scripts, stylesheet, images, cross-origin `fetch` to the data
address, HTTP/2 and HTTP/3 were all floored alike (1.2). CORS preflights (`OPTIONS`, type
`Other`, to www.thebluealliance.com, 97 on `phone`) were not floored: their waits run
from 89 ms; Chromium sends preflights through its own loader (believed; seen only as the
data). Requests made from a web worker cannot be judged from these records: the event
page's two worker entry scripts (`268.*.js`, `647.*.js`) appear in 600 records only as a
request start with no response or timing (the worker's network events go to the worker's
own DevTools target, which `run.js` does not attach to), and the `importScripts` of
`102.*.js` never appears. No worker request is a data file, so none is on the request
chain to content drawn (believed, from [B-code-paths.md](B-code-paths.md)).

### 1.6 Throughput limit

Requests from the network of 300 KB or more (the icon files, `team_years`, the larger
data files and scripts), first byte to last byte:

| network profile | n | transfer median (p90), ms | rate median / max, Mbit/s |
|---|---|---|---|
| direct | 663 | 117 (270) | 28 / 804 |
| broadband (50 Mbit/s) | 660 | 482 (666) | 7 / 49 |
| phone (9 Mbit/s) | 274 | 2,722 (3,636) | 1 / 9 |

The limit holds exactly at its maximum (49 and 9 Mbit/s) and is shared by every download
in flight (the interceptor divides each tick's bytes evenly over the active requests, seen
in the source), so a 400 KB file downloading beside others got a median 7 Mbit/s. This is
the part of `broadband` that differs from `direct`: content drawn on team-254 went from
1,160 ms to 1,366 ms median (9 runs each, [D-snapshot-of-A-figures.md](D-snapshot-of-A-figures.md))
with no added wait per request. The emulation has no TCP slow start, so the first
round trips of a new connection are not slowed either; a real link would add them
(believed).

### 1.7 What a `broadband` or `phone` figure represents

- **`broadband`** is `direct` (a 32 ms round trip to the edge) with a 50 Mbit/s shared
  download limit. It is not a 40 ms link with 8 ms more per round trip; that difference
  is small anyway, because `direct` is already about 32 ms.
- **`phone`** is `direct` with every request's wait raised to at least 150 ms, the
  handshakes at `direct` speed, 9 Mbit/s shared, CPU 4x. A real 150 ms link would also
  slow every handshake round trip by 118 ms and every request by 118 ms over its
  `direct` wait, not by `150 - wait`.

Round trips a cold load spends on its request chain that the emulation did not delay:
the site address TCP connect and TLS (2), the data address TCP connect and TLS (2), and
on each serial request level the part of the real wait above the floor. With T the real
round trip, the direct round trip 32 ms, k the serial request levels (the document, the
scripts named in the HTML, then the data levels in A's phase tables) and w the median
`direct` wait (about 85 ms), a real link adds over the emulated figure about
`4 × (T − 32) + k × ((w − 32 + T) − max(w, T))`. This is derived from the measured
medians, not measured:

| scenario | k | understated at 40 ms (`broadband`) | understated at 150 ms (`phone`) |
|---|---|---|---|
| home | 1 + 1 + 2 = 4 | about 60 ms | about 680 ms |
| match (all three) | 1 + 1 + 2 = 4 | about 60 ms | about 680 ms |
| teams-2027, teams-2026 | 1 + 1 + 3 = 5 | about 70 ms | about 740 ms |
| event (all four) | 1 + 1 + 3 = 5 | about 70 ms | about 740 ms |
| team-254-2024 | 1 + 1 + 4 = 6 | about 80 ms | about 790 ms |
| team-254, team-6238, team-10500 | 1 + 1 + 5 = 7 | about 90 ms | about 840 ms |

Not counted, and so further understatement: a DNS lookup on a real link (0 ms here, the
container's resolver has the names), TCP slow start on the large files, and the
third-party connections (off the request chain, believed). In `repeat` load mode the
browser keeps the cold load's open connections (the `repeat` document's start to first
byte equals its wait: 72 / 71 / 154 ms median), so only the per-request term applies:
about 53 ms at 150 ms and 8 ms at 40 ms for each serial request level that goes to the
network rather than to Chromium's caches.

## 2. A way to add real latency here (part 2)

### 2.1 What the container allows

Read-only checks, Fri 12-11 09:20 PT: the process has no capabilities (`CapEff`,
`CapBnd` all zero in `/proc/self/status`), runs as uid 1000 with no `sudo`, and has no
`tc`, `ip`, `slirp4netns` or `pasta`; `/lib/modules` and `/proc/config.gz` are absent, so
whether the kernel has `sch_netem` cannot be read. `unshare -r` and `unshare -rn` succeed
(an unprivileged user and network namespace can be made), and Python 3.12.3 and Node 24
are present. The cgroup gives 8 CPUs (`cpu.max` 800000/100000) and 12 GiB.

| method | allowed here | models faithfully | does not model | validation |
|---|---|---|---|---|
| `tc qdisc add dev eth0 root netem delay` | **no**: no `CAP_NET_ADMIN`, no `tc`; would also delay strand A and every other process | every packet both ways: handshakes, slow start, loss, jitter, QUIC | nothing material | ping and Chromium's TCP connect against the target |
| new network namespace (`unshare -rn`) with netem inside | **no**: the namespace gets only loopback; reaching the internet needs a veth to the host namespace (privileged) or a user-mode stack (`slirp4netns`, `pasta`), neither installed; `tc` absent | as netem, for the browser alone | as netem | as netem |
| local TCP-level delaying proxy (SOCKS5), Chromium with `--proxy-server` and `--disable-quic` | **yes**: an ordinary process on 127.0.0.1, changes nothing for other processes | the added round trip on every byte both ways, so TCP connect, TLS, every request and every response wait each cost it; a shared bandwidth limit per direction; HTTP/2 multiplexing and TLS end to end (not terminated) | packet loss and retransmission; slow start and congestion control at the longer round trip (the proxy's connection to the edge runs at the real 32 ms and it buffers); jitter; HTTP/3 (UDP is refused, so QUIC is off and the site loads over HTTP/2 only, as the data address already does); the DNS round trip | Chromium's own timings in the records: TCP connect, TLS and a warm request's wait should each rise by the added round trip over `direct`, and cache hits not at all |
| DevTools emulation with a larger `latency` (Lighthouse-style multiplier, 3.75x) | yes | an average | the shape: still a floor per request, handshakes free | none that checks the shape |

**Chosen: the delaying proxy.** It is the only method the container permits that slows
handshakes and each round trip as a longer link does. The loss of HTTP/3 to the site
address is a real difference from a visitor's Chrome (which uses it after the first
answer); the proxy control run (`proxy-0`) shows its cost against `direct`.

### 2.2 The scripts (prepared, not run against the site)

All in `harness/latency/`:

- [delayproxy.py](../../harness/latency/delayproxy.py): SOCKS5 CONNECT proxy on
  127.0.0.1 (port 18950, outside the 6230-6249 range and every port strand A uses). Holds
  each chunk for half the added round trip in each direction, in order, without stopping
  reading (pipelined data flows as on a real link); delays the CONNECT answer by one
  added round trip (the TCP handshake); answers the SOCKS greeting at once (proxy
  overhead with no counterpart on a real link); optional shared bandwidth limit per
  direction; `TCP_NODELAY` on both sides; refuses UDP. `--status` writes its settings,
  `--log` one JSON line per connection (host, port, upstream connect time, bytes).
  `--self-test` checks it on loopback only. Run Fri 12-11 09:24 PT (loopback, an echo
  server and a 1 MB sender, no outside traffic): CONNECT answer 3.2 / 52.2 / 109.2 ms and
  echo round trip 0.1 / 54.3 / 103.7 ms for 0 / 50 / 100 ms added; 1 MB at 8.14 Mbit/s
  against an 8 Mbit/s limit. The 2 to 9 ms over target is event-loop wake-up on a busy
  machine (strand A was running); validation in Chromium measures it for real.
- [run-real.js](../../harness/latency/run-real.js): runs strand A's `run.js` unchanged
  with Chromium launched through the proxy and with `--disable-quic`, no DevTools
  network emulation (CPU slowdown kept for the phone profile), and records written to
  `harness/latency/data/` instead of `harness/data/`. Refuses to start unless the proxy
  listens and its status file matches the profile. Profiles: `proxy-0` (0 ms added),
  `real-50` (18 ms added, 50/10 Mbit/s), `real-100` (68 ms, 50/10 Mbit/s),
  `real-150-phone` (118 ms, 9/2 Mbit/s, CPU 4x). Added amounts assume the 32 ms median
  `direct` round trip from [C-delivery.md](C-delivery.md).
- [validate.js](../../harness/latency/validate.js): the validation gate. Baseline: the
  proxy control `proxy-0` from the same session (for `proxy-0` itself, strand A's
  `direct`). Gated, each expected at baseline plus the added round trip: TCP connect and
  TLS of every new connection, all hosts pooled, and the `repeat` document's wait (one
  request alone on a warm connection). Fails when a median is off by more than 35% of
  the added amount, or 10 ms. Shown but not gated: per-address handshakes, multiplexed
  waits, disk cache hits.
- [part3.sh](../../harness/latency/part3.sh): the part 3 runs (section 3), with a smoke
  check per profile before its runs.
- `direct-now` in [run-real.js](../../harness/latency/run-real.js): strand A's `direct`
  repeated in the same session (no proxy, QUIC on), added during part 3 (see there).

### 2.3 Which round trips matter

- **Fixed home connections**: FCC Measuring Broadband America (2012) measured peak
  average latency to its test servers of 17 ms on fibre, 28 ms on cable and 44 ms on DSL
  ([FCC MBA reports](https://www.fcc.gov/reports-research/reports/measuring-broadband-america/measuring-fixed-broadband-twelfth-report)
  is the series; the 2012 figures are from its archive, seen only as a search summary).
  Cloudflare has edges in most large metros, so a home connection's round trip to the
  edge is believed to be about 10 to 45 ms idle, more on busy Wi-Fi.
- **Mobile**: Lighthouse's Slow 4G profile, 150 ms, stands for "roughly the bottom 25% of
  4G connections and top 25% of 3G connections" (Lighthouse throttling.md, above). A
  typical 4G or 5G round trip is believed to be 40 to 100 ms idle and higher under load.
- **`direct` is about 32 ms from the LAX edge** (median TCP connect over 224 new
  connections, [C-delivery.md](C-delivery.md)): already a typical cable home for round
  trips. A visitor at home therefore sees roughly the `direct` request chain, plus their
  own CPU and bandwidth; the round trips worth adding are about 50 ms (the slower fixed
  connections) and about 100 ms (mobile and poor Wi-Fi), with 150 ms and CPU 4x as the
  phone case.

## 3. The smallest set of runs to replace the emulated figures (part 3, plan only)

Start only after strand A's campaign has ended; `part3.sh` refuses while a `run.js` runs
or port 18950 answers.

- **Scenarios:** one per focus page kind: home, teams-2027, team-254, event-2026casnf,
  match-2026casnf_qm1.
- **Load modes:** `cold` and `repeat` (`repeat-expired` adds nothing new about latency).
- **Network profiles, in order:** `proxy-0` (the proxy's own cost against `direct`),
  `real-50`, `real-100`; optionally `real-150-phone`.
- **Runs:** 7 per cell, interleaved across scenarios by `run.js`. Per profile, a smoke
  check first: home, teams-2027 and team-254, 3 runs, `cold` and `repeat` (run numbers
  from 90), then `validate.js`; the profile stops if the added round trip is not what was
  asked. Then the 7 runs and `validate.js` again.
- **Totals:** 3 profiles × 5 scenarios × 7 runs = 105 browser launches, 210 records, plus
  smoke records; 70 launches more with the phone profile.

Exact commands, from the project folder
`/repos/popcornpenguins/statbotics/docs/superpowers/research/2026-12-11-page-load-performance`:

```
python3 -I harness/latency/delayproxy.py --self-test
sh harness/latency/part3.sh > harness/latency/part3.log 2>&1
node harness/latency/run-real.js direct-now loads home,teams-2027,team-254,event-2026casnf,match-2026casnf_qm1 7 cold,repeat
node harness/latency/validate.js proxy-0 real-50 real-100
node harness/latency/part3-report.js > harness/latency/part3-report.txt
node harness/latency/proxy-cost.js > harness/latency/proxy-cost.txt
```

or one profile by hand:

```
python3 -I harness/latency/delayproxy.py --port 18950 --add-rtt-ms 68 --down-mbit 50 --up-mbit 10 --status harness/latency/proxy-status.json --log harness/latency/proxy-real-100.jsonl
START_RUN=90 node harness/latency/run-real.js real-100 loads home,teams-2027,team-254 3 cold,repeat
node harness/latency/validate.js real-100
node harness/latency/run-real.js real-100 loads home,teams-2027,team-254,event-2026casnf,match-2026casnf_qm1 7 cold,repeat
node harness/latency/validate.js real-100
```

(the proxy in the first line runs in the background of the session; stop it by its pid
after the runs). Strand A's `report.js` does not read `harness/latency/data/`; summarising
these records against A's `direct` cells is work for that later dispatch.

## Part 3: measured

### 4.1 What was run

Fri 12-11 09:59 to 10:15 PT, after strand A's campaign had ended (its last record
09:55 PT; no `run.js` or `campaign.sh` process was alive at 09:59 PT). One harness
browser at a time, GET only. Two other browsers on this
machine (Chromium 151, one started about 1 hour before and with renderers created
during it) were open throughout; their load, if any, was not measured and is a possible
source of noise in every profile alike. Records in `harness/latency/data/` (strand A's files
untouched): 70 per profile, the five scenarios × `cold` and `repeat` × 7 runs, for
`proxy-0` (0 ms added), `real-50` (18 ms added, 50/10 Mbit/s), `real-100` (68 ms added,
50/10 Mbit/s) and `direct-now`. Smoke records (run numbers 90 and up) are in the
validation counts and left out of every other figure. Every figure below is printed by
[part3-report.js](../../harness/latency/part3-report.js) (output
`harness/latency/part3-report.txt`), [validate.js](../../harness/latency/validate.js)
(`validate.txt`, `part3.log`) or [proxy-cost.js](../../harness/latency/proxy-cost.js)
(`proxy-cost.txt`). With 7 runs, the 90th percentile (nearest rank) is the slowest run.

**`direct-now` was added during part 3.** Strand A's `direct` cold records of these
scenarios were taken Fri 12-11 08:19 to 08:33 PT, 1.5 hours earlier, and 6 of their 45
cold documents came from BOS. To separate the proxy's own cost from the hour and the
edge, the same 70 loads were run with no proxy and QUIC on, right after `real-100`.

**The first validation gate failed, and the gate was changed before any figure was
kept.** The first `real-50` smoke check (Fri 12-11 10:02 PT) compared 2 loads against
strand A's `direct` and failed on one row: the HTTP/2 site scripts' wait, 99 ms against
an expected 129 ms (`part3-first-attempt.log`). Two faults in the gate, not in the proxy:
2 loads give one handshake sample per address, and those scatter by about ±30 ms between
loads in every profile (site TCP connect 64 and 34 ms in the two `proxy-0` smoke loads);
and a script's wait on a connection carrying about 20 parallel streams includes queuing
behind other streams' bytes, so it is not a round-trip measure. The gate became: the
same-session `proxy-0` as baseline, handshakes of all hosts pooled, and the `repeat`
document's wait (one request alone on a warm connection), with 9 smoke loads instead of
2. `real-50` was then run again from the start; the failed attempt's 2 smoke records were
overwritten and none of its figures is used.

### 4.2 Validation: asked against measured

Gated rows, median ms (samples), smoke and main runs together (`validate.txt`):

| network profile | baseline | asked | TCP connect, all hosts | TLS, all hosts | `repeat` document wait | verdict |
|---|---|---|---|---|---|---|
| proxy-0 | strand A `direct` | +0 | 32 (210) vs 31 (252): +1 | 44 vs 46: -2 | 67 (35) vs 68 (45): -1 | ok |
| real-50 | proxy-0 | +18 | 48 (245) vs 32 (199): +16 | 65 vs 44: +21 | 86 (44) vs 67 (35): +18 | ok |
| real-100 | proxy-0 | +68 | 99 (244) vs 32 (199): +68 | 115 vs 44: +71 | 141 (44) vs 67 (35): +73 | ok |

Per address, main runs only, measured minus `proxy-0` (`part3-report.txt`): site TCP
connect +23 / +72, site TLS +22 / +74, data address TCP connect +16 / +62, data address
TLS +23 / +65, warm data fetch wait +20 / +66 ms, for `real-50` / `real-100`. Requests
from the disk cache: 4 to 5 ms median in every profile (+1 ms). So the proxy adds the
round trip it is asked for to every handshake and every request, and nothing to cache
hits. `real-50` is a 50 ms round trip to the edge and `real-100` a 99 to 100 ms one,
by the pooled TCP connect.

### 4.3 Time to content drawn and shell drawn

Median / 90th percentile in ms, 7 runs per cell (9 for strand A's `direct`); every run
drew content (0 of 70 failed per profile, 0 failed requests to the site and data
addresses in 4,739 per profile).

| scenario | load mode | measure | direct-now | proxy-0 | real-50 | real-100 |
|---|---|---|---|---|---|---|
| home | cold | content drawn | 751 / 971 | 681 / 934 | 863 / 1424 | 1236 / 1469 |
| | | shell drawn | 328 / 460 | 348 / 488 | 488 / 960 | 708 / 848 |
| home | repeat | content drawn | 211 / 297 | 240 / 304 | 243 / 331 | 379 / 476 |
| | | shell drawn | 108 / 124 | 96 / 124 | 120 / 140 | 192 / 316 |
| teams-2027 | cold | content drawn | 863 / 1041 | 933 / 1022 | 1058 / 1185 | 1530 / 1688 |
| | | shell drawn | 388 / 496 | 388 / 460 | 432 / 584 | 788 / 856 |
| teams-2027 | repeat | content drawn | 245 / 345 | 241 / 368 | 276 / 384 | 314 / 464 |
| | | shell drawn | 116 / 240 | 140 / 192 | 140 / 176 | 208 / 220 |
| team-254 | cold | content drawn | 1084 / 1723 | 1409 / 1447 | 1429 / 1607 | 2149 / 2491 |
| | | shell drawn | 352 / 416 | 448 / 612 | 436 / 480 | 800 / 888 |
| team-254 | repeat | content drawn | 196 / 308 | 218 / 297 | 234 / 762 | 297 / 437 |
| | | shell drawn | 112 / 208 | 120 / 224 | 148 / 676 | 188 / 328 |
| event-2026casnf | cold | content drawn | 1035 / 1355 | 1250 / 1621 | 1333 / 1555 | 1710 / 1872 |
| | | shell drawn | 340 / 548 | 392 / 788 | 492 / 564 | 768 / 936 |
| event-2026casnf | repeat | content drawn | 413 / 776 | 417 / 639 | 391 / 558 | 513 / 674 |
| | | shell drawn | 120 / 504 | 140 / 156 | 136 / 180 | 204 / 228 |
| match-2026casnf_qm1 | cold | content drawn | 808 / 952 | 876 / 1000 | 968 / 1699 | 1547 / 1823 |
| | | shell drawn | 296 / 480 | 408 / 552 | 476 / 1140 | 724 / 996 |
| match-2026casnf_qm1 | repeat | content drawn | 220 / 347 | 244 / 929 | 271 / 299 | 383 / 495 |
| | | shell drawn | 112 / 236 | 120 / 144 | 140 / 156 | 196 / 228 |

Strand A's `direct`, `broadband` and `phone` for the same cells are in
`part3-report.txt` beside these.

### 4.4 The proxy's own cost

Median content drawn, `proxy-0` minus `direct-now` (same session), ms: cold home -70,
teams-2027 +70, team-254 +324, event-2026casnf +215, match-2026casnf_qm1 +68; repeat
+29, -3, +22, +5, +24. Shell drawn: cold +20, 0, +96, +52, +112; repeat -12 to +24.
Against strand A's `direct` the cold differences are +41 to +295 ms, but `direct-now`
itself differs from strand A's `direct` by -76 to +112 ms per scenario (+178 ms summed
over the five), which is the spread of a 7- or 9-run median here.

Where the cold difference sits (`proxy-cost.txt`, medians): on team-254 the scripts named
in the HTML end at 532 ms through `proxy-0` against 389 ms on `direct-now`, and on
event-2026casnf at 486 against 402 ms; the document ends 11 to 63 ms later than on
`direct-now`. Per request nothing differs: the handshakes, warm waits and the large
files' rate (27.7 Mbit/s through `proxy-0`, 30.1 Mbit/s on `direct-now`, responses of
300 KB or more) match. On `direct-now`, 1,063 of the 2,078 responses to the two addresses
came over HTTP/3 (all of them from the site address); through the proxy every response
was HTTP/2. That the cold cost comes from losing the second (QUIC) connection, so
that images and lazy chunks share one HTTP/2 connection with the parser's scripts, is
believed, not measured. **Reading:** on `repeat` the proxy costs about nothing (-3 to
+29 ms); on `cold` it costs 0 to about 300 ms, largest on team-254 and event-2026casnf,
and is not separable from run-to-run spread on home, teams-2027 and match. The real
figures above therefore carry this cost too; comparing `real-50` and `real-100` with
`proxy-0` removes it, comparing them with `direct-now` does not.

### 4.5 Measured against part 1's derivation

Part 1 (section 1.7) derived that a real round trip T costs, over a zero-added
baseline, about `(4 + k) × added` on a cold load (4 handshakes, k serial request levels)
and at most `k × added` on a repeat load. Rise of median content drawn, summed over the
five scenarios, ms:

| load mode | baseline | real-50: measured / derived | real-100: measured / derived |
|---|---|---|---|
| cold | proxy-0 | +503 / +810 (62%) | +3,023 / +3,060 (99%) |
| cold | direct-now | +1,109 / +810 (137%) | +3,629 / +3,060 (119%) |
| repeat | proxy-0 | +54 / +450 (12%) | +525 / +1,700 (31%) |
| repeat | direct-now | +130 / +450 (29%) | +601 / +1,700 (35%) |

Per scenario, cold, over `proxy-0`, `real-100` measured / derived: home +555 / +544,
teams-2027 +597 / +612, team-254 +741 / +748, event-2026casnf +460 / +612,
match-2026casnf_qm1 +671 / +544.

- **Cold: the derivation holds.** At 68 ms added, the rise over `proxy-0` is 99% of the
  derived figure in sum and within -152 to +127 ms per scenario. At 18 ms added the
  derived rise (144 to 198 ms per scenario) is the size of the spread between 7-run
  medians, so `real-50` brackets it (62% over `proxy-0`, 137% over `direct-now`) without
  confirming it. Part 1's table of what `phone` understates (about 680 to 840 ms at
  150 ms) rests on the same structure; it was not run at 150 ms, so it stays derived.
- **Repeat: far below `k × added`,** as part 1 said it would be for levels served from
  Chromium's caches. At 68 ms added the repeat rise is 73 to 139 ms per scenario (from
  `part3-report.txt`), about one to two round trips: the document, and on some pages one
  more request; the scripts and data come from the disk cache and IndexedDB.
- **Emulated `broadband` against `real-50`** (similar round trips, 40 against 50 ms, same
  50 Mbit/s): `real-50` is +605 ms over `broadband` summed over the five cold medians
  (+35 to +261 per scenario), across sessions 1.5 hours apart; `direct-now` and strand
  A's `direct` differ by +178 ms summed in the same comparison. That leaves roughly
  400 ms over five scenarios, about 85 ms per scenario, in line with part 1's 60 to 90 ms
  for `broadband` (derived; the two figures share the noise above).

### 4.6 Limits

- **HTTP/3 off** through the proxy (UDP refused, `--disable-quic`): every response to
  the site and data addresses was HTTP/2 (2,079 of 2,079 in `proxy-0`), against about
  half HTTP/3 to the site address with no proxy. Its cost is in 4.4.
- **No packet loss, no jitter.** Every byte is held exactly half the added round trip
  each way.
- **No slow-start model:** the proxy's own connection to the edge runs at the real 32 ms
  round trip and the proxy buffers what arrives, so a new connection's first round trips
  of congestion window growth are not slowed by the added delay. Responses of 300 KB or
  more took a median 245 ms (11.8 Mbit/s) on `real-50` and 271 ms (11.4 Mbit/s) on
  `real-100`, against 112 ms through `proxy-0`; most of that is the 50 Mbit/s limit
  shared by parallel downloads. A real 100 ms link would add some more on the largest
  files (believed).
- **No DNS round trip:** the container's resolver had the names (0 ms).
- **One edge.** Every document and every data address response in all four part 3
  profiles came from LAX (70 of 70 documents, 581 of 581 data responses, by `cf-ray`).
  Strand A's `direct` records of these scenarios include BOS (12 of 90 documents, 115 of
  747 data responses); strand A's whole campaign also saw DFW and PDX. A visitor whose
  edge is far from where the content is cached in Cloudflare's tiers may see more edge
  time per request than these LAX figures; that is not modelled by adding round trip.
- **Seven runs per cell**, one session (16 minutes): a cold median moves by about
  ±100 ms between sessions (4.4), more than the 18 ms of `real-50` adds per round trip.
- The CPU is the container's, not a phone's; `real-150-phone` (CPU 4x) was not run.
- The proxy prints asyncio "Task was destroyed but it is pending" messages when Chromium
  closes connections at the end of a run; no request failed (0 of 4,739 per profile) and
  the proxy's connection logs hold 7 `IncompleteReadError` in 2,032 connections
  (`proxy-0` 2 of 602, `real-50` 3 of 712, `real-100` 2 of 718): a client closing during
  the SOCKS greeting.

### 4.7 For the report

Median time to content drawn, ms, 7 runs per cell, live site from LAX, real added round
trip (`direct-now` 32 ms, `real-50` 50 ms, `real-100` 100 ms); * = over the 250 ms target:

| scenario | cold: direct-now / real-50 / real-100 | repeat: direct-now / real-50 / real-100 |
|---|---|---|
| home | 751* / 863* / 1236* | 211 / 243 / 379* |
| teams-2027 | 863* / 1058* / 1530* | 245 / 276* / 314* |
| team-254 | 1084* / 1429* / 2149* | 196 / 234 / 297* |
| event-2026casnf | 1035* / 1333* / 1710* | 413* / 391* / 513* |
| match-2026casnf_qm1 | 808* / 968* / 1547* | 220 / 271* / 383* |

## Open points

- Whether requests made from a web worker are throttled by DevTools emulation was not
  established (1.5); it does not affect content drawn in any focus scenario (believed).
- The proxy's cold-load cost (0 to about 300 ms, 4.4) is believed to be the loss of
  HTTP/3 and was not isolated; a `direct-now` run with `--disable-quic` and no proxy
  would separate the two.
