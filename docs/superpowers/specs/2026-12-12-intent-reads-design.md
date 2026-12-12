# Intent reads: start a destination page's data when the visitor is about to follow a link

## Why

A trace of real use (Sat 2026-12-12 07:25 PT, 12 in-site moves between past-season team and
event pages) showed a first visit's one data request is 79% of the time to display (median
261 ms for team pages, 244 ms for event pages, at most 511 ms): an edge miss read from the
bucket. A person takes 100 to 300 ms between pointing at a link and releasing the click;
starting the request then hides most of the miss.

## The design

**Intent reads.** When a visitor shows intent to follow an in-site link to a team page, an
event page or a match page, the site starts the reads the destination page makes first.

- **Intent** is any of: a mouse or pen resting on the link for the dwell of 80 ms; a mouse
  or pen press; a touch held on the link for the dwell, or a tap's release; keyboard focus,
  shown as focused (`:focus-visible`), resting on the link for 300 ms. One set of listeners
  on the document (`src/api/intentReads.ts`) sees every link of every page.
- **Scrolling is never intent.** A touch that becomes a scroll is cancelled by the browser
  (`pointercancel`) before its dwell ends; a scroll that takes the link from under the
  pointer ends its dwell; a link that arrives under a pointer at rest (a pointer event at
  unchanged coordinates: the page moved, the pointer did not) starts nothing until the
  pointer moves on it; a quick Tab moves focus on before 300 ms. A link in view is not
  intent. A scroll that leaves the same link under the pointer (the browser keeping content
  in place as the page grows, a page scrolling itself, the end of a smooth scroll) does not
  end the dwell: such a scroll can land in the 80 ms after the pointer comes to rest, most
  often while a page is still drawing, and the visitor's pointing is still intent.
- **Which reads.** `src/api/core/pageReads.ts` holds the one function per page kind:
  `destinationOf(pathname)` (the team routes take their season from the same
  `teamPageYear`); `readPageFirst(destination)` runs `readTeamPage` (current season: season
  part, `team/{n}`, held event files, then the row's event files; any other season: the
  team-year file) or `readEventFile` (event and match pages). A team with no entry for the
  current season is followed, as the page follows it, to its last season (`team/{n}`, then
  that season's file; the step `lastSeasonOf` is shared with `pagesContent/team/main.tsx`).
  The fetchers `getTeamYear` and `getEvent` call the same functions. An intent read leaves
  out what a page does after a failed first read: `teams/all`, `events/all`, and the
  `readNow` of `team/{n}` (with the move to the last season that may follow it) when a past
  season's team-year file cannot be read.
- **Through the one read function**, with the page's own freshness: memo, store, hints,
  live copies, probes and the background check behave as for the page, which then opens on
  the memo entry (in flight: shared; arrived: drawn). A failed intent read leaves no memo
  entry. A page read that shares an intent read still in flight does not inherit its
  failure: the store marks the entry as an intent read's, and when it fails the page reads
  again at once; only that read's failure shows the status line.
- **Faults.** A failed network read stays silent. Anything else that goes wrong in the
  intent path (a throw, a rejected read, an error in a listener) is reported once per visit
  with `console.warn`, so a fault that turns the feature off leaves a trace.
- Intent reads are not tracked by the early-read handover: they never delay dropping the
  head script's untaken reads.
- **Requirement 6 (the second stage)** needs no new mechanism: `readTeamPage` reads the
  row's event files when the season part arrives, for an intent read as for the page. Its
  cost is below.
- **Next's code prefetch** for links is unchanged.

## Decisions

| Decision | Reason |
|---|---|
| Pointer dwell 80 ms | A pointer sweeping a table crosses a 36 px row in well under 50 ms; 80 ms leaves 20 to 220 ms of the 100 to 300 ms point-to-release window. |
| Focus dwell 300 ms, only for focus shown | Tab presses through a list come 150 to 250 ms apart and a held Tab repeats every 30 to 50 ms; a mouse click's focus is not keyboard intent. |
| A touch goes through the dwell; a tap counts at its release | A scroll gesture begins with a touch down on whatever lies under the finger. |
| At most 6 requests in flight, each file read counted as the most requests its address can send (`maxRequests`); a file read that does not fit waits; a new destination starts only when nothing waits and fewer than 6 are in flight | Bounds requests, not destinations; fits a current-season team page's first stage and one event file, or two past-season links. |
| One intent read per destination per 60 s (`FRESH_MS`) | The store lifetime: inside it, a second read would be answered by the memo anyway. |
| None when `navigator.connection.saveData` or `effectiveType` is `2g` or `slow-2g` | The browser asked for less data. |
| None for the page already shown (same destination: `/team/254` and `/team/254/2027`, or a match of the event shown) | Its data is held. |

## What a visitor sees

Nothing new on screen. A page opened after a hover, a press, a tap or a rested focus draws
sooner; with intent reads failing, pages behave exactly as before.

## Cost

The worst case of one link that is not followed, once per minute at most (`maxRequests`
counts the index and a team part file in each read, though the reader shares them):

| destination | requests | bytes (fixture files, compressed) |
|---|---|---|
| past-season team page | the team-year file, and the index when not held: at most 2 (the bound counts 3, as for every team file) | about 45 KiB (team 254, 2024) |
| event or match page, settled or of a past season | the event file, and the index when not held: at most 2 | about 100 to 110 KiB |
| event or match page of a live year the page knows nothing of (a probe; every 2026 event until Mon 2026-12-28 00:00 PT) | the live copy, the index and the versioned file: 3 | one event file; up to two if the versioned body is sent before the live copy answers |
| current-season team page | season part; index, team part file and `team/{n}`; then one per event file of the team not held: 4 plus one per event | about 6 KiB, then about 100 KiB per event: a team with 6 events about 600 KiB |
| `/team/{n}` of a team with no current-season row | the season part and `team/{n}` as above, then its last season's team-year file | about 6 KiB plus about 45 KiB |

The second stage is the largest cost: each of a current-season team's event files is about
100 KiB compressed and 800 KiB of JSON, and each one arriving is inflated, parsed and cloned
into the store on the main thread, the work the page's own read would do. Measured on an
aarch64 Linux machine: an event file 4 to 8 ms to inflate and parse and about 3 ms to clone;
a team-year file (320 KiB of JSON) about 2 ms and 1 ms. A current-season team page also
assembles its season from its events (believed small, not measured). Nothing inflates or
parses a full season list on intent.

## What is not known

- How often 80 ms fires on a sweep across real tables, and real point-to-click times here.
- A slow drag that stays under the browser's scroll threshold for 80 ms, or a long press,
  starts one intent read; how often that happens on a phone.
- A held Tab rests on its first link for the key's repeat delay (about 500 ms), which starts
  that link's intent read.
- The save-data bound holds only where the browser exposes `navigator.connection`: Chrome,
  Edge, Opera and Samsung Internet do; Safari (every browser on iOS) and Firefox do not, so
  there an iPhone in Low Data Mode gets intent reads.
- Main-thread times on a slow phone: believed several times the figures above.

## Verification

Commands in `docs/superpowers/rig/deploy`: **F** `make test-frontend`; **P** `make test-pages`.
Unit tests are in `intentReads.test.mjs`, page tests in `pages/intent.test.mjs`.

| Requirement | Test | Cmd |
|---|---|---|
| 1. Hover, press, touch, focus | unit "a pointer resting for the dwell starts the intent read", "a press starts at once; …", "keyboard focus starts the read after the focus dwell; …"; page "intent requests: hover for the dwell then click, …", "a tap on a link starts the intent read at its release", "a touch held on a link for the dwell starts the intent read", "keyboard focus resting on a link starts the intent read; …" | F, P |
| 1. Scrolling and sweeping start none | unit "a sweep across links starts nothing", "tabbing quickly through links starts nothing"; page "a sweep across links starts no request", "a wheel scroll with the pointer at rest over links starts no request", "a touch scroll over a list of links starts no request", "keyboard focus resting …; tabbing quickly through links starts none" | F, P |
| 1. A scroll the visitor did not cause | page "a scroll that leaves the same link under a resting pointer does not end its dwell", "a link scrolled under a resting pointer starts its read once the pointer moves on it" | P |
| 1. Which links | unit "destinationOf: the page each address shows", "addresses that show no data page start nothing", "inSiteLinkPath: …"; page "links to another origin, opening elsewhere or downloading start no request" | F, P |
| 2. One source of truth | unit "the page's fetchers and intent reads use the one function per page kind", "an intent read and then the page's own read make each request once" (the move to a team's last season included), "lastSeasonOf: …" | F |
| 3. Through the store | unit "an intent read still in flight is shared by the page's own read", "a page read sharing an intent read that fails makes its own request at once", "a failed intent read leaves the page's own read to read again"; page "a click while its intent read is in flight does not inherit that read's failure", "a failed intent read still leaves a working page", the rows below | F, P |
| 4. Bounded | unit "maxRequests: …", "the bound counts requests: …", "a current-season team page's event files wait for room; …", "one intent read per destination per store lifetime", "save-data and slow connections start none", "the page already shown starts none"; page "save-data starts no request", "a link to the page shown starts no request, also after its data's minute" | F, P |
| 4. Faults | unit "a failed network read is silent and frees its place", "an unexpected error in the intent path is reported once per visit" | F |
| 5. Main thread | the cost section above; the reads are the page's own (requirement 2 tests) | F |
| 6. Second stage | page row "current-season team page" (event files at the intent) | P |
| 7. Next's code prefetch | no change to `next/link` use | |

The request-count table's intent cases, at the test clock `T0` in fixture state A, each
listing the requests at the hover and asserting no data request at the click, before
content drawn or after it:

| from | link | at the hover |
|---|---|---|
| `/event/2024casj` | past-season team page `/team/6918/2024` | `hist/{e}/team/6918/2024` |
| `/team/6918/2024` | event page `/event/2024casj` | `hist/{e}/event/2024casj` |
| `/event/2027aaa` | current-season team page `/team/254/2027` | `live/team_years/2027.part=0`, `v2/manifest/teams/0.{h}`, `v2/team/254.{h}`, `v2/event/2027bbb.{h}` |

The index and `live/event/2027aaa` are held by the page shown, so they are not asked. Team
6918 is entered in 2024casj; the fixtures give it a 2024 team-year file linking to that
event.

## Differences from the code as built

- No intent reads; `src/pages/_app.tsx` installs no listener.
- `getTeamYear` (`src/api/team.tsx`) chooses between `readCurrentTeamYear` and
  `readPastTeamYear` itself, and `getEvent` (`src/api/event.tsx`) calls
  `readFreshOrSettled` itself; both move to `readTeamPage` and `readEventFile`.
- The team routes compute their season inline and `pagesContent/team/main.tsx` its move to
  a team's last season inline; they move to `teamPageYear` and `lastSeasonOf`.
- `readFreshOrSettled` in `src/api/core/store.ts` takes no options; it gains `{ intent }`.
- The page suite's fake data address has no way to fail one request; it gains `fail(key)`.
  Its page helper has no real click nor phone; it gains `click(link, path)` and `PHONE`.
  Its fixtures gain team 6918's 2024 team-year file.
- `frontend/CLAUDE.md` "Data Flow" and the contract section 4.4 gain intent reads.
