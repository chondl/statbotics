# Page load performance of statbotics.popcornpenguins.com

What the live site achieves to content drawn, why it misses 250 ms, and the design the
owner decided on Fri 2026-12-11 with the load times it allows. The static site went live
at about 05:22 PT that morning, the end of the rebuild of Mon 12-07 to Fri 12-11. Three
builds were measured that day; section 4 says which figures come from which. Arithmetic, code
references and longer tables are in the [details](page-load-performance-details.md),
sectioned like this page and not needed to follow it.

## Terms

- **the site address** is statbotics.popcornpenguins.com (HTML, scripts, styles); **the
  data address** is data-statbotics.popcornpenguins.com (the prepared data files, `*.bin`,
  zlib-compressed JSON in Cloudflare's R2 storage, one bucket). **The mirror's server** is
  the API server at api-statbotics.popcornpenguins.com, which pages no longer read.
- **the vantage point**: a Docker container inside a Linux virtual machine on a laptop,
  on Wi-Fi to a home cable connection in the San Francisco Bay Area; the browser is
  headless Chromium in the container. Its own connection, the network profile
  **`direct`**, is about a 32 ms round trip to Cloudflare's Los Angeles location.
  **`phone`** is `direct` with the CPU slowed four times, downloads limited to 9 Mbit/s
  and each request held to at least 150 ms; it stands for a **slow phone**, one whose CPU
  is about four times slower than this laptop. **`broadband`** is `direct` limited to
  50 Mbit/s with each request held to at least 40 ms. An **edge
  location** is the Cloudflare data centre that answers a request; the nearest is San Jose.
- **page kind**: home, teams, team, events, event, matches, match, compare, blog, docs,
  not-found; the **focus page kinds** are home, teams, team, event, match. A **scenario**
  is one page kind at one address (`teams-2026` is `/teams?year=2026`). **content
  drawn**: the moment the page's data-bearing content (table rows, match breakdown) is
  painted.
- **load mode**: `cold` is a new browser with empty caches and no open connection.
  `repeat` is the same browser loading the page again seconds later, with its HTTP cache,
  open connections and the site's data store in the browser (IndexedDB, "the store")
  warm and nothing changed. `repeat-expired` is the same with the store emptied first.
  `in-site` is a click on a link from another page of the site.
- **semi-warm load**: a visit with the site's scripts, styles and shell already in the
  browser and an earlier copy of the page's data in the store, where the data may have
  changed since. Under the decided design the browser also keeps the HTML (change 6, 2.1).
  A **reload** is the visitor reloading a page already on screen; the `repeat` load mode
  measures it, and it should cost little when nothing changed.
- **unsettled event**: from its start until 48 hours after it concludes (decided by the
  owner). A **fresh page** shows data of an unsettled event (the event,
  its matches) or is a season-wide view (the rankings, home, a current-season team page)
  while any event is unsettled; every other page is a **settled page** (change 5).
- **strand H**: the afternoon measurement (Fri 12-11 13:58 to 14:45 PT) of the past-season
  Teams page on local builds of the site and on the live site
  ([H-teams-past-season.md](orchestration/results/H-teams-past-season.md)).
- **request stage**: a set of requests that start together; the next starts only when one
  of these has answered. A **phase** is a timed interval of a load (section 5).
- **the index**: `manifest.bin` at the data address, mapping each data file's name to its
  current versioned address. A **team part file** is its second level for team pages.
  A **fixed address** does not change between refreshes (home's two files have one). A
  **season part** is one of the 11 files change 8 splits the current season's list into.
- **edge wait**: from a request sent to Cloudflare's first byte back, on an open
  connection. A **cache hit** is answered from Cloudflare's copy; **revalidated**,
  Cloudflare first asked the bucket; a **miss**, it had no copy. A **bucket read** reaches
  the R2 bucket. **execute and hydrate**: the browser running the page's scripts and React
  attaching them to the HTML; only then does the page ask for data today.
- **kind of cause**: *architecture* (static shell, client-side reads, the index, as the
  rebuild decided), *gap* (how the site was built within it), *Cloudflare* (its
  delivery), *physics* (round trips).

## 1. Verdict

**The owner's visit pattern frames this report:** a semi-warm load on arrival, then many
in-site navigations, and reloads made whether or not anything is new (the owner's
statement; the site's traffic was not examined).

**Today no page reaches 250 ms on a cold load; on a repeat load most do at the median,
almost none in every run.** On `direct` all 126 cold runs of the focus scenarios were over
250 ms (medians 640 to 1,264 ms). On `repeat`, 9 of 14 focus scenarios are under 250 ms at
the median, but the slowest run is over 250 ms in 13 of 14; on `repeat-expired`, the
closest measured load mode to the semi-warm load, 6 of 14 at the median and none in every
run (section 4). In-site, event to match takes 69 ms; teams to team 411 ms (mostly
Dallas). The slowest focus scenario is a past season on the Teams page (1,264 ms cold,
535 ms repeat): its **main-thread time after the data**, rendering every tab over 3,666
teams, is 362 to 451 ms, about 70% of it the hidden tabs (strand H).

**What costs the most time today, largest first** (cold, `direct`; the causes overlap;
[section 6](#6-causes)): everything before the first data request, 390 to 520 ms
(architecture); rendering every tab at once, up to 362 to 451 ms on `teams-2026` and 104
to 205 ms on event pages (gap); the team page's request chain, about 250 to 320 ms (gap);
Cloudflare's time, about 36 ms beyond the round trip per request stage (Cloudflare); the
data address's connection opened late, 110 to 120 ms (gap); the index in front of the
data, 66 to 68 ms (architecture).

**Under the decided design** (section 2.2, derived, Los Angeles figures; two pages
excepted, below): within the 4 hours the browser keeps the HTML, a semi-warm load of a
settled page draws from the store with no request in about 90 to 150 ms, and a fresh page
in about 120 to 190 ms when the data connection is still open and the edge location's copy
is current (230 to 310 ms on a new connection; about 90 ms more for the first reader after
the copy expires). After 4 hours a settled page takes about 290 to 345 ms and a fresh page
about 430 to 500 ms. A reload costs about 160 to 260 ms on an open connection; in-site
moves about 50 to 220 ms (2.2 gives the owner's common paths); cold loads about 430 to
680 ms; a slow phone reaches 250 ms in no load mode. The exceptions: the current-season
team page (200 to 250 ms semi-warm, 275 to 320 ms on a reload after its data's minute,
235 to 290 ms on a first in-site visit, 510 to 570 ms cold), and the past-season Teams
page with change 10 (90 to 135 ms semi-warm, 530 to 585 ms cold).

## 2. The decided design

The design keeps the architecture (a static shell, data read in the browser from files
Cloudflare serves, the index) and removes gaps of section 6. It holds to the owner's
three requirements: **pages read only static files served by Cloudflare, and no Worker
runs on a page's request** (the tenet); **cost to serve a request is, to a first
approximation, bandwidth only**; **script and rendering work on a slow phone is kept
small**. The owner accepts the complexity of the set. No code is changed in this project;
the changes start as their own feature.

### 2.1 What is decided

Ten changes, each decided by the owner on Fri 12-11
([ledger](orchestration/progress.md), entries from 11:20 to 16:10 PT).

1. **Render and load only the first view.** Hidden tabs render when opened and load their
   chart code then (fetching it takes about 85 ms, derived; the render on opening is not
   known); the Teams table
   builds its CSV on click; the simulation workers start with their tab; the header's
   lists load when search is used. Removes 6.3, 6.8 and part of 6.12.
2. **Start the data reads from the HTML.** A connection hint for the data address, and a
   short script in the HTML's head (a few hundred bytes, derived) that requests the page's
   first data while its scripts load. Removes 6.5 and overlaps 6.6 with the script phase.
3. **Look in the store before asking the index.** The store is the browser's own database
   where the site keeps each data file it has read, with an expiry (60 s for a live
   season, 1 hour otherwise). Today a page asks "how long may this file be kept?" before
   it looks in the store, and for any season but the current one (2027) the answer needs
   the index, to learn whether that season is still live: one request (66 to 68 ms) before
   the store is opened, on every 2026 event and match page. In the decided order the page
   looks in the store first, draws a settled page from it, and asks the index afterwards.
   This is what makes a reload of a settled page cheap.
4. **Icons as images.** The season's icon files keep today's cut: one file per thousand
   team numbers, 11 per season, about 270 icons each on average. They become images the
   browser decodes, never decompressed in script; the cut is looked at again once real
   image sizes exist, and removing icons stays the fallback. Sizes and decode on a slow
   phone are not measured. Today icon files load after content drawn (1.7 MB for the first
   ten Teams rows, 4.3 MB via the hidden chart), decompressed in script on every visit
   ([details](page-load-performance-details.md#21-sources-of-the-decisions)).
5. **The fresh-or-settled rule** (Terms). A copy in the store or in memory inside its
   lifetime (60 s for a fresh page's data) counts as current: a fresh page uses it with no
   request, so a reload or in-site move inside the minute asks for no data. Once it has
   expired, a fresh page waits for current data and draws once. A settled page draws from
   the store at once, whatever the copy's age, then checks the file's version in the
   background and updates the store for the next load without redrawing (a default the
   owner accepted). No numbers change after a page appears. A page tells which it is from
   event dates it holds. In season, with events most weeks, the season-wide views are
   fresh most of the week, and a late correction shows on the next load after its minute.
6. **The browser keeps the HTML 4 hours, and a deploy keeps the previous build's script
   files served.** Today the HTML is sent `max-age=0, must-revalidate`; change 6 gives it a
   4-hour lifetime of its own (the zone's 4-hour Browser Cache TTL of 2.3 is a separate
   setting). The HTML changes only on a deploy (15 merges in 90 days, on 7 days). A
   semi-warm load within 4 hours sends no request for the document; a reload still asks
   for it (believed: browsers revalidate the page itself on a reload).
7. **Fixed addresses with a validator for the first-view files of fresh pages.** One
   conditional request replaces the index then the data file; the head script of change 2
   sends it at once, the address being known from the page's own. It always asks Cloudflare
   whether the browser's copy is current (`cache: "no-cache"`, as the index and home's
   files are read today), so the zone's 4-hour Browser Cache TTL never applies to it.
   Settled data stays on versioned addresses behind the index. The owner accepts the
   bucket reads (about one re-check a minute per live file per edge location while read).
8. **The current season's list split into 11 season parts** by thousand team numbers, at
   fixed addresses while events are on: about 36 KB read (derived) in place of about
   400 KB. Not one file per team, because a team's record holds its ranks, so most of
   about 3,800 files would change on every refresh.
9. **The current-season team page's chain shortened to two data request stages.** The
   page asks for its season part directly (no index, no team part file) and for `team/{n}`
   alongside, at an address it can build itself (if not, cold is about 600 to 650 ms); a
   team missing from its season part has no entry for the season; each row carries the
   keys of the team's events (about 2 KiB more per season part, derived), so
   `team_to_events` is not read. Then the event files, in parallel. Bucket reads and writes
   unchanged.
10. **A top-100 first file for each past season on the Teams page**, as the current season
   has: the first view renders from 100 rows in 23 to 43 ms (strand H) instead of the
   whole season (624 KiB for 2026), and the reload and the in-site choice of a season come
   under 250 ms. Cost: one small file per past season (about 18 KB for 2026), one more
   request on a cold load, and, by the publishing rule as it stands
   ([backend/CLAUDE.md](../../../../backend/CLAUDE.md), "Past-year pages": a data file
   missing under a season's epoch, the version number in its addresses, makes the next
   publish write the whole season under a new one), a one-time rewrite of each past season.

**Not done, by the owner's decision:** the first view in the HTML at publish time, which
would bring a cold load to about 220 ms (not measured) for HTML uploads every five minutes.

**Lifetimes as they stack**, which the owner may adjust later: the store's 60 s for a
fresh page's data (change 5) on the edge's 60 s for fixed-address files and the index, so
data can be up to about two minutes older than the bucket's (derived). Shortening either
makes more reloads and in-site moves ask for data, and raises bucket reads.

### 2.2 Load times under the decided design

Derived from inputs measured at Los Angeles (document first byte 200 ms new, 72 ms open;
edge wait 83 ms plus 10 to 30 ms transfer; 110 to 120 ms to open the data connection;
page code ready about 70 to 110 ms cached, 394 to 432 ms cold; render from section 5);
sums in the [details](page-load-performance-details.md#22-the-arithmetic-behind-the-load-times).
"Within 4 h" is a return while the browser keeps the HTML (change 6), data connection open /
new; "after 4 h" asks for the document on a new connection. Fresh rows: the copy of the
data expired or absent / inside its minute (change 5). The event page assumes its visible
tab renders like the match page (not measured). Today: morning medians, `direct`.

| page kind | today: cold / repeat | semi-warm, within 4 h: open / new | semi-warm, after 4 h | reload: expired / inside the minute | in-site: expired or first / inside the minute | cold |
|---|---|---|---|---|---|---|
| home, fresh | 640 / 206 | 120 to 145 / 230 to 265 | 430 to 460 | 195 to 220 / 165 to 205 | 155 to 180 / 55 to 80 | 430 to 460 |
| teams, current season, fresh | 840 / 200 | 160 to 190 / 270 to 310 | 470 to 500 | 235 to 260 / 210 to 250 | 195 to 220 / 105 to 125 | 470 to 500 |
| team, current season, fresh | 1,160 to 1,185 / 158 to 179 | 200 to 250 / 310 to 370 | 510 to 570 | 275 to 320 / 160 to 200 | 235 to 290 / 50 to 65 | 510 to 570 |
| event, fresh | 955 to 1,088 / 293 to 353 | 130 to 170 / 240 to 290 | 440 to 480 | 205 to 240 / 170 to 220 | 165 to 200 / 65 to 75 | 440 to 480 |
| match, fresh | 769 to 834 / 180 to 207 | 130 to 170 / 240 to 290 | 440 to 480 | 205 to 240 / 170 to 220 | 165 to 200 / 65 to 75 (from its event, 69 measured) | 440 to 480 |
| event or match, settled | as above | 95 to 150, either | 300 to 345 | 170 to 220 | about 70 to 90 | 530 to 595 |
| team, current season, settled | as above | 90 to 130, either | 290 to 330 | 160 to 200 | 235 to 290 on a first visit | 600 to 680 |
| teams, past season, settled (change 10) | 1,264 / 535 | 90 to 135, either | 290 to 335 | 160 to 210 | 135 to 155 | 530 to 585 |

**Fresh rows assume the edge location's copy is current**, as for a reader after whom
another reader at the same location asked within the last minute. The first reader after
the 60-second copy expires waits about 90 ms more (revalidated 151 against 62 ms for a hit,
6.10): semi-warm within 4 h 210 to 280 ms open and 320 to 400 new, reload 285 to 350,
in-site 245 to 310, cold and after 4 h 520 to 590; the fresh team page, with two stages,
up to about 180 ms more. Under the owner's assumption of usage clustered by edge location
(2.4), the current copy is the usual case during an event.

A settled page makes no request before content drawn within 4 hours. A reload after the
connection has closed costs about 128 ms more (settled pages about 290 to 350 ms). A team
with no event entered needs only the first stage (about 110 to 135 ms). 0-RTT may take
about 32 ms off any new connection (not measured). From San Jose a data request waited
about 25 ms less (section 4).

**Why event to match in-site takes 69 ms:** the move fetches no document, runs no new page
scripts (the match page's code was fetched ahead) and finds the event file in memory, so
it is a route change and one render of about 33 ms; a semi-warm load still parses the
HTML, runs and hydrates every script, makes one data request and renders.

**The owner's common paths within a visit** (in-site, open connection, copies current at
the edge; sums in the details). The table's general in-site figure for the team page
(235 to 290 ms) is a first visit to a team whose event files are not in memory.

| step | data requests before content drawn | ms |
|---|---|---|
| event → one of its teams | one round: the team's season part and `team/{n}` (the event file in memory) | 145 to 175 |
| that team → back to the same event | none | 65 to 75 |
| → back to the same team inside the minute | none | 50 to 65 |
| event → a different team | one round: `team/{n}`, and its season part unless in memory | 145 to 175 |
| any of these after the minute | one round of conditional requests for the expired copies | 145 to 200 |

A season part holds every team of its thousand-number range, so browsing an event's teams
warms them in at most 11 requests; `team/{n}` is still one request per team under change 9.
A team whose other events' files are not held needs a second round (235 to 290 ms). After
the minute, the team page knows which event files to re-check only from its season part,
unless it re-checks those it holds at once: a point for the design stage (two rounds,
235 to 290 ms, if not).

**Which cases reach 250 ms.**

- **Reach it:** a settled page's semi-warm load within 4 hours; a fresh page's semi-warm
  load within 4 hours with the data connection open and the edge copy current; reloads of
  settled pages on an open connection and of any page inside the minute; the common paths
  above; in-site moves, except a first visit to a team page.
- **At the edge:** a fresh page's reload after the minute (195 to 260 ms); the fresh team
  page's semi-warm load (200 to 250 ms) and first in-site visit (235 to 290 ms); semi-warm
  loads on a new data connection for home, event and match (230 to 290 ms); the first
  reader after an edge copy expires (210 to 280 ms).
- **Do not:** every semi-warm load after 4 hours (settled about 290 to 345 ms, fresh about
  430 to 570 ms); teams and team pages' semi-warm loads on a new data connection (270 to
  370 ms); settled reloads on a closed connection (290 to 350 ms); the fresh team page's
  reload after the minute (275 to 320 ms); every cold load (430 to 680 ms); every load on
  a slow phone.

**A slow phone.** On `phone` today's repeat loads take 511 to 2,059 ms, most of it the
browser's own work. The current-season team page's repeat load, one view from the store
with no data request, takes 511 to 588 ms; under the decided design every focus page kind
comes to about that or more (derived). With the CPU slowed 4x and no site network time,
the past-season Teams page drew in 373 ms with change 10 (594 ms without it; strand H). A
slow phone stays over 250 ms in every load mode.

### 2.3 Zone settings

From the owner's Cloudflare dashboard, Fri 12-11 about 14:55 to 15:00 PT, checked from
the container at about 15:00 PT.

- **Smart Tiered Cache** was off during every measurement, turned on by the owner at about
  14:55 PT (Regional Tiered Cache, Cache Reserve, Argo are paid and stay off). **0-RTT**
  was turned on the same afternoon; believed to save one round trip on a resumed connection.
- **HTTP/3** is on for the zone, but the data address sends no `alt-svc`, so it is not
  offered there. **Early Hints, Rocket Loader, Speed Brain and Cloudflare Fonts** stay off.
- **Always Use HTTPS** was turned on at about 15:02 PT: plain `http://` on the site
  address now answers 301 to https (before: 200 over HTTP/1.1).
- **Browser Cache TTL** is 4 hours: the index and `home/live` reach the browser with
  `max-age=14400`, the bucket's 60 s rewritten. A plain read would reuse such a file for
  4 hours without asking; change 7's conditional request is why it never does.
- **The Web Analytics beacon** is kept, by the owner's choice: about 10 KB and a third
  origin per cold load, nothing waits for it. It reports page views and paint timings
  (believed); it cannot report content drawn or time an in-site move.

### 2.4 Cost to serve and bucket reads

- **The site's own files** (Workers static assets, no script) bill no invocation (seen).
  **The data address** is R2 behind Cloudflare's cache: a bucket read is believed billed
  as an R2 read; whether a cache hit is billed is not known; no R2 price is recorded
  ([details](page-load-performance-details.md#24-cost-to-serve-sources)).
- **Bucket reads** grow with distinct files, edge locations and expiries, not visitors: a
  versioned file once per edge location per version, a fixed-address file about once a
  minute per edge location while read (changes 7 and 8; the owner accepts the cost).
- **Usage clustered by edge location** is the owner's assumption (traffic not examined):
  heavy use from few places, especially an ongoing event's venue, so few re-checks, mostly
  cache hits and few bucket reads. Venue readers are mostly phones on a crowded network,
  the case of the `phone` and real-latency figures, where no page reaches 250 ms.

## 3. Not decided

- **Two options for the team page's in-site time**, mentioned and not decided: draw the
  team's summary when its season part arrives and the match tables when the event files do
  (two steps; nothing on screen changes); fetch a team's season part ahead of the click
  (more requests).
- The zone-wide Browser Cache TTL stays at 4 hours; it was not changed.
- A cross-check from a desktop Chrome on the same connection is optional (section 8).

The raw records (128 MB in `harness/data`, 25 MB in `harness/latency`) are not in the
repository, by decision; the scripts in `harness/` write them again.

## 4. Observed performance

Medians from all 1,628 records of the measurement harness (Fri 12-11 08:19 to 09:55 PT,
[harness summary](orchestration/results/D-snapshot-of-A-figures.md)). Each `direct` cell
gives the median over all 9 runs · over the 7 or 8 answered wholly from Los Angeles · the
slowest run. `phone` medians are over 7 runs, about half partly off Los Angeles.

### Focus page kinds, content drawn in ms

| scenario | cold `direct` | repeat `direct` | repeat-expired `direct` | `phone` cold / repeat / repeat-expired |
|---|---|---|---|---|
| `home` (`/`) | 640 · 633 · 1,520 | 206 · 205 · 364 | 202 · 198 · 364 | 1,196 / 548 / 590 |
| `teams-2027` (`/teams`) | 840 · 823 · 1,492 | 200 · 195 · 432 | 248 · 248 · 362 | 2,121 / 907 / 814 |
| `teams-2026` | 1,264 · 1,263 · 2,024 | 535 · 534 · 685 | 550 · 528 · 757 | 4,507 / 2,059 / 2,186 |
| `team-254` | 1,160 · 1,128 · 2,182 | 179 · 177 · 237 | 271 · 268 · 521 | 2,813 / 511 / 785 |
| `team-6238` | 1,185 · 1,126 · 2,039 | 178 · 177 · 314 | 267 · 264 · 348 | 2,942 / 588 / 823 |
| `team-10500` | 1,163 · 1,065 · 2,836 | 158 · 153 · 320 | 267 · 265 · 435 | 2,835 / 532 / 855 |
| `team-254-2024` | 1,046 · 948 · 1,654 | 247 · 209 · 326 | 242 · 236 · 448 | 2,268 / 699 / 703 |
| `event-2026casnf` | 955 · 904 · 1,780 | 315 · 313 · 435 | 305 · 294 · 436 | 2,689 / 1,060 / 1,068 |
| `event-2026new` | 1,088 · 1,014 · 1,688 | 353 · 345 · 505 | 351 · 342 · 635 | 2,871 / 1,158 / 1,329 |
| `event-2024casj` | 1,079 · 1,054 · 2,062 | 293 · 286 · 376 | 363 · 341 · 455 | 2,673 / 1,106 / 1,146 |
| `event-2026cc` | 1,007 · 996 · 2,017 | 320 · 294 · 453 | 331 · 306 · 413 | 2,580 / 1,009 / 1,045 |
| `match-2026casnf_qm1` | 769 · 746 · 1,614 | 180 · 180 · 433 | 220 · 211 · 345 | 2,012 / 645 / 632 |
| `match-2026casnf_sf1m1` | 834 · 797 · 1,436 | 207 · 204 · 280 | 200 · 193 · 396 | 1,985 / 610 / 622 |
| `match-2024casj_qm1` | 817 · 792 · 1,982 | 192 · 191 · 369 | 230 · 227 · 401 | 2,004 / 577 / 636 |

Every `phone` run, all 294, was over 250 ms.

**Three builds.** The records name their build: one in every page load of the main
campaign (08:19 to 09:55 PT; this section's tables and sections 5 and 6), a second in the
real-latency runs (09:59 to 10:15 PT; their comparisons are all within that build), a
third in strand H's live runs (13:58 to 14:27 PT): `teams-2026` 1,350 / 700 / 610 ms
cold / repeat / `repeat-expired`, 57 to 163 ms slower than the morning, its main-thread
time after the data about the same (498, 390, 432 against 451, 362, 377 ms); cause not known.

**Spread ("consistently").** The slowest cold `direct` run of every cell was answered
partly from Boston (08:30 to 08:34 PT). Counting Los Angeles runs only, every run is under
250 ms in 3 of 14 scenarios on `repeat` and 2 of 14 on `repeat-expired`. Wi-Fi and a laptop
CPU shared with the laptop's other work add spread to network and main-thread figures.

**Edge location.** 823 of the 1,628 morning records were answered partly from a location
other than Los Angeles: on `direct` 23 of 126 focus runs per load mode, almost all Boston;
none from San Jose. On an open connection a request waited a median 75 to 84 ms from Los
Angeles, 93 to 104 from Dallas, 127 to 135 from Boston. In strand H's afternoon runs a
data request waited 53 to 54 ms from San Jose against 77 to 81 from Los Angeles
([details](page-load-performance-details.md#edge-location-of-the-runs)).

### The main thread

From Chromium traces (3 runs per cell, in separate runs, since tracing slowed them), the
main thread is busy for 18 to 51% of a cold load on `direct`, but 42 to 84% of a cold
load and 76 to 94% of a repeat load on `phone`: on a slow phone the browser's own work,
not the network, is most of the time. Script with its compilation is three fifths to four
fifths of the busy time on cold loads; style and layout about a tenth. Painting in the
virtual machine is believed done in software with no GPU, so paint and raster may take
longer than in Chrome on the laptop itself; script time is believed about native. The table
is in the [details](page-load-performance-details.md#the-main-thread).

### Other page kinds and in-site moves

The pages with their text in the HTML are the fastest cold loads: `blog` 388 ms, `docs-api`
444 ms (medians of 5, mostly Dallas). The not-found pages wait 1.5 s by design (1.6 to
2.1 s). In-site moves on `direct`, median / slowest of 7, 6 of 7 runs from Dallas (about
20 ms slower per request): home → teams 227 / 332 ms; teams → team 411 / 597; team →
event 330 / 412; event → match 69 / 76 (65 / 69 on `broadband`, all Los Angeles); match →
event 130 / 390. The moves to team and event miss 250 ms for the reasons their loads do
(6.2, 6.3). [Tables](page-load-performance-details.md#other-page-kinds-medians-of-5-runs-direct-mostly-dallas).

### Real added round trips

Through a proxy (Fri 12-11 09:59 to 10:15 PT, 7 runs per cell, all Los Angeles), a
100 ms round trip (68 ms added to `direct`'s 32) raised a cold load by 460 to 741 ms and a
repeat load by 73 to 139 ms against the proxy adding nothing; no focus page was under
250 ms even on a repeat load. At a 50 ms round trip (18 ms added) the rise was within
spread. The first check that the proxy added what it should failed and was redesigned
before any figure was kept. A real 150 ms link would add about 680 to 840 ms more to a
cold load than `phone` shows (derived). [Details](page-load-performance-details.md#real-added-round-trips).

## 5. Where the time goes, per focus page kind

Phases of each cold run: **document** (to the end of the HTML), **scripts** (to the end of
the last script the HTML names), **execute and hydrate**, **index** (on home, its first
data file), **data files** (to the last file read before content drawn), **inflate and
parse**, **render**. Medians over 9 cold runs on `direct` (7 or 8 from Los Angeles), ms;
each phase is a separate median, so a row need not add up. One scenario per page kind;
all 14 are in the [details](page-load-performance-details.md#5-where-the-time-goes).

| scenario | document | scripts | execute and hydrate | index | data files | inflate and parse | render | content drawn | largest phase |
|---|---|---|---|---|---|---|---|---|---|
| `home` | 200 | 176 | 33 | 183 | 61 | 7 | 21 | 640 | document |
| `teams-2027` | 199 | 220 | 46 | 160 | 106 | 1 | 68 | 840 | scripts |
| `teams-2026` | 169 | 193 | 51 | 162 | 201 | 39 | 405 | 1,264 | render |
| `team-254` | 199 | 191 | 48 | 199 | 499 | 1 | 22 | 1,160 | data files |
| `event-2026casnf` | 185 | 193 | 46 | 200 | 187 | 7 | 147 | 955 | index |
| `match-2026casnf_qm1` | 203 | 154 | 43 | 193 | 173 | 14 | 33 | 769 | document |

The diagrams are today's request chains read from the code, checked against the median
measured run of each scenario; the causes they show are explained once, in section 6.
Home has three request stages: its two files have fixed addresses and skip the index, and
their 60-second edge copies make them the files most often revalidated (6.10). Match has
four, no chart code and a render of about 33 ms. Event has four, the largest script set,
and renders all 9 tabs (6.3). Their diagrams are in the
[details](page-load-performance-details.md#5-where-the-time-goes).

### teams

```mermaid
flowchart TB
  D["document"] --> S["scripts and styles, 457 KiB"]
  S --> H["execute and hydrate"]
  H --> I["the index"]
  I --> F["team_years/2026, 624 KiB"]
  I --> T["2027 top-100 file, unused"]
  F --> P["inflate, parse, store"]
  P --> R["render every tab, 3,666 rows"]
  R --> CD["content drawn"]
  R --> IC["11 icon files, 4.3 MB"]
```

`teams-2026`: four request stages; the first data is the whole season (6.9), then every
tab is rendered (6.3). `teams-2027` reads an 11 KiB top-100 file and renders 100 rows.

### team

```mermaid
flowchart TB
  D["document"] --> S["scripts and styles, 324 KiB"]
  S --> H["execute and hydrate"]
  H --> I["the index"]
  I --> P["team part file, 10 KiB"]
  P --> T["team/254, 1 KiB"]
  T --> Y["team_years/2027, 399 KiB"]
  T --> E["team_to_events, 20 KiB"]
  Y --> EV["2 event files, 4 KiB each"]
  E --> EV
  EV --> R["render"]
  R --> CD["content drawn"]
```

`team-254`: seven request stages, five on the data address, each waiting for the one
before (6.2).

## 6. Causes

Each cause once, `direct` figures, with its kind (Terms) and the decided change of 2.1
that addresses it, if any. Code references are in the
[details](page-load-performance-details.md#6-causes-code-references-and-supporting-detail).

**6.1 Everything before the first data request.** The HTML holds no data; the page asks
for data only after every script has arrived, run and hydrated: 390 to 520 ms cold.
*Architecture*; each request's cost is *physics* and *Cloudflare*. Changes 2 and 6.

**6.2 The team page's request chain.** Seven request stages: the team part file before
`team/{n}`, `team/{n}` before the season, the season built from the whole season list,
`team_to_events` and each event file. Data files 474 to 545 ms against 221 ms for a past
season: about 250 to 320 ms cold. *Gap*, except the team part file (*architecture*).
Changes 8 and 9 shorten it to two data request stages.

**6.3 Rendering every tab at once**, the inactive ones hidden (on teams whole-season
sorting, three table models, a CSV and a bubble chart; on event charts, the full schedule
and two workers). Main-thread time after the data: `teams-2026` 362 to 451 ms (1,553 ms on
`phone` repeat), 67 to 70% of it hidden tabs (strand H); event 104 to 205 ms. *Gap*;
change 1.

**6.4 Cloudflare's time on each request.** By `curl`, a cache hit on an open connection
waits 68 ms against a 32 ms round trip: about 36 ms at Cloudflare; the browser's further
15 ms or so (83 ms) is believed queuing behind other requests on the shared connection.
This zone was about 20 to 25 ms slower than a busy file on the same CDN in a small check;
cause not established. *Cloudflare.*

**6.5 The data address's connection opened late**, with the first data request: 117 of
126 cold index requests opened one, 110 to 120 ms. *Gap*; change 2.

**6.6 The index in front of the data** on every load: 66 to 68 ms on an open connection.
*Architecture*; change 7 removes it for fresh pages' first views.

**6.7 The index read before the store** for any season but 2027: 66 to 68 ms on repeat
loads of event, match and past seasons. *Gap*; change 3.

**6.8 Code for hidden tabs in the first load.** Chart code is about half the compressed
script bytes on teams and event, 30% on team: up to about 65 ms of script phase cold
(inferred). *Gap*; change 1.

**6.9 Past-season teams reads the full season first:** data files 201 ms against 106 ms
for 2027, inflate and parse 39 against 1 ms, and 3,666 rows for 6.3. *Gap*; change 10.

**6.10 Edge copies that last 60 seconds, and misses.** The index and home's files are
revalidated when no one asked in the last minute (151 ms against 62 ms for a hit, 17 of
24 requests spaced 70 s); a miss costs 243 ms against 64 ms (tiered caching off).
*Cloudflare*, with the 60-second lifetime a choice of the rebuild's design.

**6.11 Not answered from the nearest edge location.** San Jose answered no `direct` run
in the morning and about half in the afternoon, about 25 ms faster per data request than
Los Angeles; Dallas, Boston or Portland answered parts of about half the morning's runs,
20 to 55 ms slower per request. *Cloudflare* (believed: its network's routing).

**6.12 Smaller causes.** The header's lists (about 115 KiB) on every page (*gap*; change
1); the awaited store write, 2 to 18 ms (*gap*); the 1.5 s "not found" timer (*gap*); on
`phone` Google Analytics in main-thread tasks of 50 ms or more before content drawn (*gap*); the Web Analytics
beacon in every page, nothing waiting for it (*Cloudflare*).

## 7. Against the rebuild's decisions

The rebuild ([design](../../specs/2026-12-07-community-round-1-design.md), item 16) chose
static files served by Cloudflare for speed ("a file from Cloudflare arrives in about a
tenth of a second") and cost. That holds per file (68 ms by `curl`); not counted was that
a page needs two to five in a row after its scripts. Data and site files are equally fast
(69 ms); nothing but Cloudflare stands in a page's path. No document states a load-time
target. On first byte the new site is not faster than before (92 to 142 ms); its gain is
that no page waits on the mirror's server, whose waits ran to 30 to 75 s
([details](page-load-performance-details.md#7-against-the-rebuilds-decisions)).

## 8. Not known

- Whether most visits follow the owner's visit pattern (traffic not examined); whether a
  returning visitor's data connection is still open after minutes; how much data changes
  between reads during events; a real 150 ms phone link (derived only).
- The home page in season: today's runs also request `/cdn-cgi/trace` and `colos.json`
  for the visitor's place; whether they come before the rows in season was not examined.
- The virtual machine's limits: the delay its network translation adds (small, not
  measured); software painting with no GPU (believed); a CPU shared with the laptop.
- The time the browser takes to draw a page once its data is present (65 to 69 ms for
  event to match in-site; larger with long tables), not examined by component and out of
  scope here; the owner will record page loads in Chrome on the laptop after the changes ship.
- The owner's view, not assessed here: React may be more than this application needs,
  since its pages have little interactivity and could render HTML directly from the data.
- The effect of the settings changed that afternoon: 0-RTT, Smart Tiered Cache, the https
  redirect.
- Cloudflare's cache rules (could not be read: the token was refused); whether a cache hit
  is a billed bucket read; the R2 price; icon image sizes and their decode on a slow phone.
- Why 2027 has no per-team season file when 2026 has one (`v2/team/254/2026.{hash}.bin`):
  deliberate, or only because the season has not begun.
- For change 10: how often past seasons are read; the size of the one-time rewrite (files
  per season, seasons); the work after content drawn on a slow phone, when the whole
  season is still read; the render when a hidden tab is first opened.

## 9. Method

Chromium 159, headless in the virtual machine of Terms, driven by Playwright, one browser
at a time (focus scenarios 9 runs per cell on `direct` and `broadband`, 7 on `phone`; other
page kinds 5; in-site moves 7; traces 3); content drawn timed by a page-specific test of
the main column. Sources: [A-measurements.md](orchestration/results/A-measurements.md),
[G-latency.md](orchestration/results/G-latency.md),
[H-teams-past-season.md](orchestration/results/H-teams-past-season.md),
[B-code-paths.md](orchestration/results/B-code-paths.md),
[C-delivery.md](orchestration/results/C-delivery.md), [d2-edge-waits.txt](harness/d2-edge-waits.txt).
Only GET and HEAD requests (and the page's own analytics beacons) reached production.
