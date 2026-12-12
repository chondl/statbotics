# Intent reads: start a destination page's data when the visitor is about to follow a link

## Why

A trace of real use (Sat 2026-12-12 07:25 PT, 12 in-site moves between past-season team and
event pages) showed that a first visit to a page makes one data request, and that request is
79% of the time to display (median 261 ms for team pages, 244 ms for event pages, at most
511 ms): the file is a miss at the edge and is read from the bucket. A person takes 100 to
300 ms between pointing at a link and releasing the click. Starting the request then hides
most of the miss.

## The design

**Intent reads.** When a visitor shows intent to follow an in-site link to a team page, an
event page or a match page, the site starts the reads the destination page makes first, so
that on the click the data has arrived or is on its way.

- **Intent** is any of: the pointer (mouse or pen) resting on the link for the dwell of
  80 ms; pointer or touch down on the link; keyboard focus on the link. A link in view is
  not intent. One listener on the document sees every link of every page (`next/link`,
  table cells, the header's search results) without a change to any link component.
- **Which reads.** `src/api/core/pageReads.ts` holds the one function per page kind that
  says what a page reads for an address: `destinationOf(pathname)` turns an address into a
  destination (the team routes take their season from `teamPageYear`, the same function the
  routes use); `readPageFirst(destination)` runs `readTeamPage` (current season: season part,
  `team/{n}`, held event files, then the row's event files; any other season: the team-year
  file) or `readEventFile` (event and match pages). The pages' fetchers `getTeamYear` and
  `getEvent` call the same two functions, so the two can never disagree. What an intent read
  leaves out is only what a page does after a failed first read: the lists `teams/all` and
  `events/all` and the `readNow` of `team/{n}` that tell "not found" from a missing file.
- **Through the one read function.** Intent reads call `readFreshOrSettled` with the page's
  own freshness, so the memo, the store, the hints, live copies, probes and the background
  check behave as they do for the page. The page then opens on the memo entry: in flight it
  is shared, arrived it is drawn. A failed intent read leaves no memo entry, so the page's
  own read sends its request as today.
- **Not counted as the shown page's first reads**: intent reads are not tracked by the
  early-read handover, so they never delay dropping the head script's untaken reads.
- **Requirement 6 (the second stage)** comes with no new mechanism: `readTeamPage` reads the
  row's event files when the season part arrives, so an intent read of a current-season
  team page starts them too.
- **Next's code prefetch** for links is unchanged.

## Decisions

| Decision | Reason |
|---|---|
| Dwell 80 ms | A pointer sweeping a table crosses a 36 px row in well under 50 ms; 80 ms leaves 20 to 220 ms of the 100 to 300 ms point-to-release window. |
| One intent read per destination per 60 s (`FRESH_MS`) | The store lifetime: inside it, a second read would be answered by the memo anyway. |
| At most 2 intent reads in flight; a third intent is dropped, not queued | The pointer rests on one link at a time; 2 covers the previous link's read still landing. |
| None when `navigator.connection.saveData` or `effectiveType` is `2g` or `slow-2g` | The browser asked for less data. |
| None for the page already shown (same destination: `/team/254` and `/team/254/2027`, or a match of the event shown) | Its data is held. |
| Touch down counts | A tap's down-to-up time is the head start a phone gets; a scroll that starts on a link costs one intent read. |

## What a visitor sees

Nothing new on screen. A page opened by a click after a hover or a press draws sooner: the
data request started at the intent, not at the click. With intent reads failing, pages
behave exactly as before.

## Cost

A hovered link that is not followed costs, once per minute at most:

| destination | requests | bytes (fixture files, compressed) |
|---|---|---|
| past-season team page | 1 (team-year file; the index is held) | about 45 KiB (team 254, 2024) |
| event or match page | 1 (event file), 2 when an event of a live year is probed | about 100 to 110 KiB |
| current-season team page | season part, index, team part, `team/{n}`, then each event file | about 6 KiB, then about 100 KiB per event |

On the main thread when an intent read's bytes arrive: the inflate, `JSON.parse` and store
write that the page's own read would run anyway. Measured on an aarch64 Linux machine: an
event file (800 KiB of JSON) 4 to 8 ms to inflate and parse and about 3 ms more to clone
into the store; a team-year file (320 KiB) about 2 ms and 1 ms. A current-season team page
also assembles its season (matches of its events), under 1 ms. Nothing inflates or parses
a full season list on intent.

## What is not known

- How often 80 ms fires on a sweep across real tables on real pointers, and the real
  point-to-click times on this site: not measured.
- How often a phone scroll starts on a link, so how many touch-down intent reads are not
  followed.
- Main-thread times on a slow phone: the figures above are from a desktop-class machine;
  a phone is believed several times slower.

## Verification

Commands: **F** `make test-frontend`; **P** `make test-pages` (both in
`docs/superpowers/rig/deploy`, all four suites `make test`).

| Requirement | Test | Cmd |
|---|---|---|
| 1. Dwell, sweep, down, focus; not in view | `intentReads.test.mjs` "a pointer resting for the dwell starts the intent read", "a sweep across links starts nothing", "pointer down and keyboard focus start at once"; `pages/intent.test.mjs` "hover for the dwell then click: the request starts at the hover, none at the click", "a sweep across links starts no request", "touch down starts the intent read" | F, P |
| 1. Which addresses | `intentReads.test.mjs` "destinationOf: the page each address shows" | F |
| 2. One source of truth | `intentReads.test.mjs` "the page's fetchers and intent reads use the one function per page kind", "an intent read and then the page's own read make each request once" | F |
| 3. Through the store | `intentReads.test.mjs` "an intent read and then the page's own read make each request once", "a failed intent read leaves the page's own read to read again"; `pages/intent.test.mjs` "a failed intent read still leaves a working page"; `pages/intent.test.mjs` request-count table | F, P |
| 4. Bounded | `intentReads.test.mjs` "one intent read per destination per store lifetime", "at most two in flight", "save-data and slow connections start none", "the page already shown starts none"; `pages/intent.test.mjs` "save-data starts no request" | F, P |
| 5. Main thread | the cost section above; the reads are the page's own (requirement 2 tests) | F |
| 6. Second stage | `pages/intent.test.mjs` table row `current-season team page` (event files at the intent) | P |
| 7. Next's code prefetch | no change to `next/link` use | |

The request-count table in `pages/intent.test.mjs` gains three rows: from an event page to
a past-season team page, from a past-season team page to an event page, and from an event
page to a current-season team page; each lists the requests at the intent and asserts none
at the click.

## Differences from the code as built

- No intent reads; `src/pages/_app.tsx` installs no listener.
- `getTeamYear` (`src/api/team.tsx`) chooses between `readCurrentTeamYear` and
  `readPastTeamYear` itself, and `getEvent` (`src/api/event.tsx`) calls
  `readFreshOrSettled` itself; both move to `readTeamPage` and `readEventFile`.
- The route `src/pages/team/[team]/[year].tsx` computes its season inline; it moves to
  `teamPageYear`.
- The page suite's fake data address has no way to fail one request; it gains `fail(key)`.
- `frontend/CLAUDE.md` "Data Flow" and the contract section 4.4 gain intent reads.
