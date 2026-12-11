# Brief: C, how the files are delivered

Read [common.md](common.md) first.

- **Deliverable (REQUIRED):** `orchestration/results/C-delivery.md`: how Cloudflare
  delivers the site's files and the prepared files, measured without a browser, and where
  delivery itself costs time against the 250 ms target. Scripts and raw output go in
  `harness/delivery/`.
- **Stop condition (REQUIRED):** each question below has a measured answer (or a stated
  reason it could not be measured), with sample counts.
- **Budget (REQUIRED):** no cloud spend. Request volume modest: a few hundred requests in
  all, spaced, not a load test.
- **Where this fits:** strand A measures whole page loads in a browser and strand B reads
  the code, at the same time; this strand isolates the delivery layer so the report can
  say how much of each request's time is the CDN's.

## A first observation to explain

From the container (which reaches Cloudflare's LAX edge, TCP connect about 25 ms, TLS done
by about 60 ms), single `curl` requests for the 4 KB HTML of `/`, `/teams`, `/team/6238`
and `/event/2026casj` took 130 to 285 ms to first byte with `cf-cache-status: HIT`. That
leaves 70 to 160 ms after the TLS handshake for a small cached file. Establish whether
that is typical, and where it goes.

## Questions

Use `curl` (with `-w` timings, `--http2`, `--http3` if the build supports it, connection
reuse versus new connections) or a small script. Read-only cloud inspection is allowed if
it helps and the credentials in the environment permit it (`gcloud … describe/list`,
Cloudflare API GET requests for the zone's settings, the Worker's configuration, the R2
bucket's custom domain and cache rules); never a changing call, and never print a token.

1. **Time to first byte, by kind of file and origin**, on a new connection and on a
   reused one, as a distribution (at least 30 samples each, spaced over several minutes):
   the HTML of a fixed page (`/teams`), the HTML of a rewritten dynamic page
   (`/team/254`, served from `/_shell/team` through `_redirects`), a script chunk under
   `/_next/static/`, the index `manifest.bin` at the data address, a large and a small
   data file at the data address. Separate DNS, TCP, TLS, server wait and transfer.
   How much server wait remains on a warm connection for a cache hit? Does a rewritten
   address cost more than a fixed one? Does the assets Worker add time over a plainly
   cached file (compare with any other static file on the same zone if one exists)?
2. **Cache behaviour.** For each kind of file: `cache-control`, `etag`, `age`,
   `cf-cache-status` over repeated requests (HIT, MISS, REVALIDATED, DYNAMIC, EXPIRED),
   how often a request is not a HIT, and what a conditional request (`If-None-Match`)
   costs. The HTML is `max-age=0, must-revalidate`: what does that cost a repeat visit?
   What are the headers on the data address's files, on the index (the page fetches it
   `no-cache`) and on `home/live`? Is the data address cached at the edge at all, or does
   every request go to R2 storage (R2 through a custom domain caches only by rule and by
   file type)? How long do edge copies last, and what is the cost of a miss (time to
   first byte for a file not requested recently: pick rarely requested files such as an
   old season's event)?
3. **Compression and size.** Which responses are compressed in transit (brotli, gzip,
   zstd), for HTML, scripts, styles and the `*.bin` files (already zlib inside, served as
   `application/octet-stream`). The transfer size of every file a visitor needs for each
   focus page kind: take the script list from the exported HTML in
   `/repos/popcornpenguins/statbotics/frontend/out` (verify it matches the live HTML) and
   the data files from the fetcher paths in `frontend/src/api/core/` (the list of
   prepared files is `backend/tests/data/prepared_files.json`). Total bytes before
   content can be drawn, per focus page kind. Sizes of the largest data files (Teams for
   a season, a team part file, a large event).
4. **Protocol and connections.** HTTP/2 or HTTP/3 offered and used; whether the site
   address and the data address can share one connection (same IP and a certificate
   covering both allows HTTP/2 connection coalescing: check the certificate's names and
   the resolved addresses) or whether the data address costs a second DNS lookup, TCP and
   TLS handshake; whether TLS 1.3 and session resumption or 0-RTT are on; whether Early
   Hints (103) are sent; CORS on the data address (`access-control-allow-origin`, and
   whether any page request would need a preflight `OPTIONS`: check
   `access-control-max-age` and the request headers the reader sends, in
   `frontend/src/api/core/reader.ts` and `frontend/src/api/storage.tsx`).
5. **Other requests.** Anything a page loads from a third party or from the mirror's
   server (fonts, analytics, images from The Blue Alliance, Cloudflare's own injected
   scripts such as Rocket Loader, email obfuscation or Web Analytics beacons): find them
   in the live HTML and note which could delay the first draw.
6. **Consistency.** The owner's word is "consistently": report the spread and the
   outliers for each measurement in question 1, and what distinguishes the slow samples
   (a cache miss, a new connection, a different edge).

## The result's shape

One section per question, each beginning with the measured answer in a sentence or two,
then the table. A closing section "What delivery costs against 250 ms": for a cold load
and a repeat load, the least time delivery alone takes for each focus page kind's
necessary files from this vantage point, and what would differ for a visitor at home
(stated as reasoning from round trips, labelled as such).
