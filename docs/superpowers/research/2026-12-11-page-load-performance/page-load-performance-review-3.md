# Review 3 of the page load performance report

Reviewed: [page-load-performance.md](page-load-performance.md) (the main document, "main"
below) and [page-load-performance-details.md](page-load-performance-details.md) (the details
file, "details" below), by the four lenses, as the site's owner.

## Is the main document ready to hand over?

**Not yet. Three findings block it (B1 to B3 below); each is a gap in the decided design or
in the open choices, and none needs new measuring.** Everything else is non-blocking.

What was checked and holds: every count in the verdict against the section 4 table (9 of 14,
13 of 14, 6 of 14, 126 runs, 294 runs); every sum in the details' section 2.2 against the
table in main 2.2 and the verdict's ranges; the real-latency differences against the details'
table; the record counts (1,548 + 80 = 1,628); the request-stage counts against the diagrams;
all twelve links from the main document into the details file resolve to a heading. The main
document can be followed without the details file, apart from the Lens 2 findings.

## Blocking findings

- B1 (Lens 1) — page-load-performance.md:168 — "Lifetimes as they stack today ... so a
  reload inside 60 s shows the stored copy with no request" — this sits under "What is
  decided", but change 5 (line 137) says a fresh page "waits for current data", and every
  fresh row of the 2.2 table (lines 186 to 190) counts a request on every reload and
  semi-warm load, while change 5 lets a settled page draw from the store whatever the
  expiry of change 3 (line 124: 60 s for a live season, 1 hour otherwise); the page never
  says what the store's expiry does under the decided design, so the builder cannot tell
  whether a fresh page inside 60 s reads the store (and the fresh rows are then too slow) or
  always asks (and the lifetimes paragraph describes only today) — state in change 5 what
  the expiry governs for a fresh page and for a settled page, and make the lifetimes
  paragraph and the fresh rows agree with it.
- B2 (Lens 1) — page-load-performance.md:41 — "a fresh page shows data that can still
  change (an event in progress and its matches ...)" — change 5 (line 140) says "An event is
  settled 48 hours after it concludes", so an event that ended a day ago is neither "in
  progress" nor settled, and "fresh while any event is in progress" for the rankings, home
  and team pages (lines 43, 142) does not say whether the 48 hours count — define fresh once
  (in progress, or concluded less than 48 hours ago) and say which of the two the "any event"
  rule uses.
- B3 (Lens 1) — page-load-performance.md:97 — "the one choice still open (section 3)" —
  section 3.2 (line 321) leaves a second design choice open, how fixed-address files are
  read under the 4-hour Browser Cache TTL, as a two-line bullet with no costs, no
  recommendation and no statement of which option the 2.2 figures assume (they count a
  conditional request every time); changes 7, 8 and 9 cannot be built without it — either
  record the conditional request as the design (it is what the figures assume and what the
  index does today) and drop the bullet, or give it a section like 3.1; then make the
  verdict's count of open choices match.

## Lens 1: the set agrees with itself

- page-load-performance.md:402 — "an added 100 ms raised a cold load by 460 to 741 ms" —
  the details (line 389) say the proxy added 18 and 68 ms to the 32 ms of `direct`, "round
  trips of 50 and 100 ms": 100 ms is the whole round trip, not the addition, and "At 50 ms"
  has the same fault — write "at a 100 ms round trip (68 ms added)" and "at 50 ms (18 ms
  added)".
- page-load-performance.md:158 — "The page asks for its part directly (no index, no team
  part file in front)" — "part" is one of the 11 parts of the season list (change 8), "team
  part file" (line 48) is the index's second level, and 6.2 (line 502) says "the part file"
  for the second: two things share the word within three lines — give change 8's files their
  own name (for example "season part") and use "team part file" in full everywhere.
- page-load-performance.md:362 — "its render phase barely moved (498, 390, 432 against 451,
  362, 377 ms)" — the render phase of `teams-2026` in section 5 (line 423) is 405 ms; 451 is
  the main-thread time from the last data to content drawn (6.3), which the verdict (line
  75) and 3.1 (line 290) also call "renders"/"the render" — name the 362 to 451 figure once
  ("main-thread time after the data") and use that name in the verdict, 3.1 and section 4.
- page-load-performance.md:516 — "the browser's further 15 ms or so (83 ms) is unexplained"
  — the details (line 512) explain it: the browser's figure "includes queuing behind other
  streams on a shared connection" — say that in the main document or mark it believed.
- page-load-performance.md:116 — "the first open waits about 85 ms for it, derived" — 3.1
  (line 316) lists "the wait when a hidden tab is first opened" as not known, and no
  derivation of 85 ms is in the details — say that 85 ms is the code fetch only and the
  render on opening is not known, and put the derivation in the details.
- page-load-performance.md:68 — "on a repeat load a few do at the median, few consistently"
  — the next sentence gives 9 of 14 at the median and 1 of 14 in every run — write "most do
  at the median, almost none in every run".
- page-load-performance.md:144 — "The browser keeps the HTML 4 hours" — 2.3 (line 254)
  reports a zone Browser Cache TTL of 4 hours already rewriting `max-age` on the data
  address; the page does not say whether change 6 is that setting, whether the HTML is
  already sent with it today, or whether the two 4-hour figures only coincide — say what the
  HTML's cache header is today and how change 6 sets it.

## Lens 2: nothing assumed beyond the page

- page-load-performance.md:76 — "(strand H, H-teams-past-season.md)" — "strand H" is a label
  of the work, never defined, and recurs at lines 238, 293, 360, 374 and 513 — define it once
  in Terms (the afternoon measurement of the past-season Teams page on local builds of the
  site and on the live site) or replace the label with those words.
- page-load-performance.md:307 — "a page missing from a past season's epoch makes the next
  publish write every page of that season under a new epoch" — "epoch" is not defined on the
  page, and "page" here means a prepared data file, while everywhere else it is a page of the
  site; this is in the cost of the open choice — say "data file" and define the epoch in one
  sentence (the version number in a past season's addresses).
- page-load-performance.md:582 — "Cloudflare's cache rules (403)" — "(403)" means something
  only to whoever asked — write "could not be read: the token was refused".

## Lens 3: the facts that matter

- page-load-performance.md:159 — "and for `team/{n}` alongside it" — today `team/{n}` is
  reached through the index and the team part file (details line 497), and only the details
  (line 111) say what follows if it cannot be asked for directly (cold about 600 to 650 ms
  in place of 510 to 570); the main document states the figures without the condition — say
  in change 9 that `team/{n}` gets an address the page can build itself, or give the other
  figure.
- page-load-performance.md:305 — "introducing the file rewrites each past season once at new
  addresses" — the size of that rewrite (files per season, seasons) was not counted (details
  line 271) and is missing from 3.1's "Not known"; nor is the alternative "unless the rule is
  changed" weighed — add the count or list it as not known, and say whether changing the
  rule is part of option (b).
- page-load-performance.md:394 — "home → teams 227 / 332 ms; teams → team 411 / 597; team →
  event 330 / 412" — on `direct` only 1 of 7 runs of each move was answered from Los Angeles
  (details line 377), so these medians, quoted in the verdict (line 73), are mostly Dallas,
  about 20 ms slower per request — say so beside the figures, as the other page kinds do.
- page-load-performance.md:576 — "the home page in season (two more requests)" — nothing
  else on the page mentions these requests, and home's fresh row (line 186) counts one — say
  what the two requests are and whether home's row holds in season.
- page-load-performance.md:196 — "The first reader after the 60-second copy expires waits
  about 90 ms more" — the ranges that follow leave out the fresh team page, which has two
  stages and can pay it twice (details line 108) — add the team page's figure or say it is
  excluded.
- page-load-performance.md:94 — "A reload costs about 160 to 260 ms on an open connection" —
  the exception named after it gives the fresh team page's semi-warm, in-site and cold
  figures but not its reload (275 to 320 ms, line 188); likewise line 229 files event and
  match on a new data connection (240 to 290) under "Do not" although the range starts under
  250 — add the reload to the exception and move or reword the 240 to 290 case.
- page-load-performance.md:166 — "gains only cold loads (about 220 ms, not measured)" —
  reads as a gain of 220 ms; the details (line 214) derive a cold load of about 220 ms —
  write "would bring a cold load to about 220 ms".
- page-load-performance.md:567 — "whose waits ran to 30 to 75 s (details)" — the linked
  details section holds no such figure; the "few hundred bytes, derived" of change 2 (line
  120) and the "about 270 icons each" of change 4 (line 131) also have no source there — add
  the sources to the details or drop the figures.

## Lens 4: each thing explained once

Lens 4: pass, with one note. The set has one main document and no front door or document
map; with a single main document nothing can be owned twice, so no map is needed. Within
the page, the 3.1 table repeats the last two rows of the 2.2 table; that is right for a
choice that must be decidable from its own section.

## Counts

Lens 1: 10 (3 blocking). Lens 2: 3. Lens 3: 8. Lens 4: 0 and one note.
