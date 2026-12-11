# Brief: G, is the emulated latency to be trusted, and what replaces it

Read [common.md](common.md) first.

- **Deliverable (REQUIRED):** `orchestration/results/G-latency.md`. Scripts and raw
  output in `harness/latency/`.
- **Stop condition (REQUIRED):** part 1 and part 2 below are answered with evidence and
  written; then you stop and report. Part 3 (new runs) is NOT yours to start: it is run
  after strand A's campaign has ended, on a separate dispatch.
- **Budget (REQUIRED):** no cloud spend. Until told otherwise: **no browser, no request
  to the live site beyond a handful of single `curl` requests, nothing CPU-heavy, and no
  change to the machine's network (no `tc`, no `iptables`, no proxy on a port that
  strand A uses)**, because strand A's measurement campaign is running on this machine
  and its timings must not be disturbed. Do not touch `harness/campaign.sh`, its process,
  `harness/data/` (read only) or any of strand A's files.
- **Where this fits:** strand A measured page loads in Chromium under three network
  profiles. `direct` is the real connection. `broadband` (40 ms, 50 Mbit/s) and `phone`
  (150 ms, 9 Mbit/s, CPU 4x) add latency with the Chrome DevTools Protocol's
  `Network.emulateNetworkConditions`. The report's writer noticed that `broadband` adds
  little over `direct` and believes the emulated latency acts as a per-request minimum.
  The owner does not want to rely on a simulation that is not understood.

## Part 1: what did the emulation actually do?

From the existing records in `harness/data/*.json` (see `harness/README.md`,
`harness/run.js` for how the profile is applied and what each record holds): compare the
same scenario and load mode across `direct`, `broadband` and `phone`, request by request.
Establish, with figures and sample counts:

- what was added to each request's wait for its first byte, and whether it is added on
  top of the real round trip or only raises it to a floor;
- whether connection setup (DNS, TCP, TLS) to the site address and to the data address
  was delayed at all;
- whether requests served from the browser's HTTP cache or answered 304 were delayed;
- whether the throughput limit showed on the large files;
- whether cross-origin `fetch` requests, the document and the scripts were all treated
  alike; whether requests made from a web worker were;
- from that, what a `broadband` or `phone` figure for time to content drawn does and
  does not represent, and by how much it understates a real connection of that round
  trip for a cold load (count the round trips the emulation did not delay: handshakes
  per origin, and so on, per focus scenario).

Check the reading against what Chromium's own documentation or source says about
DevTools network throttling (request-level, not packet-level); cite what you rely on, and
mark as "believed" anything taken from memory and not seen in the data.

## Part 2: a trustworthy way to add latency here

Find a method that delays real packets or at least every byte of every connection in
both directions, so handshakes and each round trip are slowed as on a real link, and that
works for Chromium loading the live site over HTTPS (HTTP/2 or HTTP/3) from this
container. Candidates: Linux `tc netem` (needs the capability; check with read-only
commands only, such as reading the process's capabilities and `tc qdisc show`), a
network namespace, a local TCP-level delaying proxy that Chromium uses as a SOCKS or
CONNECT proxy (it must delay both directions of the stream and not terminate TLS; note
what it cannot model, such as packet loss, and that QUIC would be bypassed or disabled).
State for each whether the container permits it, what it models faithfully and what it
does not, and how its added delay would be validated (for example the TCP connect and
TLS handshake times and a warm request's wait, against the target round trip).

Write the chosen method as a ready script in `harness/latency/` but do not run anything
that changes the network or starts a browser.

Also state which round trips matter for the owner's question: the profiles worth running
for a visitor at home (give the range of round trips to a CDN edge that home and mobile
connections see, with a source or marked "believed"), and note that `direct` is itself
about 30 ms from the edge.

## Part 3 (for the later dispatch; plan it only)

The smallest set of runs that would replace the emulated figures: the focus scenarios,
cold and repeat, at two or three real round trips, with run counts. List it with the
exact commands, so it can be started when strand A's campaign has ended.
