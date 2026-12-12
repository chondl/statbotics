# Intent reads: adversarial review before the ship

Reviewed Sat 2026-12-12 08:19 PT: `origin/cph-staging...build/intent-prefetch` (commits
ba6d6eb, 27ebae8, 0e3c9a6) against the design,
[intent reads](2026-12-12-intent-reads-design.md). Both suites pass on the branch
(`make test-frontend` 3 s; `make test-pages` 46 of 46, 80 s). The review changed no file but
this one.

Terms as in the design: an **intent read** is the read started by intent; a **destination**
is the page a link leads to; **the page's own read** is the read the opened page makes.

## Verdict

One defect must be fixed before the ship (defect 1: scrolling starts intent reads). The
rest can follow. The reshaping into `pageReads.ts` changes no page's behaviour, no intent
read can make a page draw data older than the fresh-or-settled rule allows, and no failed
intent read poisons the page's own read.

## The first question: does anything hide a failure?

No page-visible failure is hidden. Every catch and default the diff adds:

| Where | What it does | Does the failure stay visible? |
|---|---|---|
| `src/api/core/intent.ts:58-62`, `try { read = deps.read(d) } catch` | A synchronous throw of the intent read is dropped | On the page, yes: the page's own read runs the same functions itself and fails as before. In the intent path, no: nothing is logged, so a fault only in the intent path (for example in `startIntentRead`) turns the feature off with no trace. Defect 5. |
| `src/api/core/intent.ts:64-65`, `.catch(() => undefined)` | A rejected intent read is dropped | Same as the row above. Inside the stated rule. |
| `src/api/core/pageReads.ts:49-55`, `decode` | A malformed `%` sequence in a link gives no destination, so no intent read | Yes: the page opened by the click handles its own address. |
| `src/api/core/pageReads.ts:95-96`, default `readTeam` | An intent read reads `team/{n}` without the `teams/all` not-found rule | Yes: the result of an intent read is discarded (`intent.ts:64-68`); a page never receives it. Pages share files through the memo, never a result built by an intent read. |
| `src/api/core/pageReads.ts:105-107`, default `teamNow` returns `missing` | An intent read does not ask `team/{n}` after a failed team-year file | Yes, for the same reason: the page runs `readPastTeamYear` itself with its own `teamNow` (`src/api/team.tsx:43-47`). |
| `src/api/core/intent.ts:38-43`, `saving()` with no `navigator.connection` | No connection information counts as "not saving" | It hides a bound, not a failure. Defect 3. |
| `tests/pages/fakeData.mjs:79-85`, `fail(key)` | Test fake only; marked "believed" | Not shipped code. |

There is no second code path for a page: `getTeamYear` and `getEvent` are the same reads as
before in the same order (checked against `origin/cph-staging` for `team.tsx`, `event.tsx`,
both team routes and `pagesContent/team/main.tsx`).

One case differs from the design's sentence "a failed intent read leaves no memo entry, so
the page's own read sends its request": when the click comes while the intent read is still
in flight and that request then fails, the page's own read shares the failed request
(`store.ts:328-331`) and shows the status line without sending a request of its own. The
failure is visible and the page reads again after `RETRY_FAILED_MS`, so this is not a
hidden failure; it is the same request the page would have sent 100 ms later. The design
text should say so (defect 6).

## Defects, most serious first

### 1. Scrolling starts intent reads: one per touch gesture, one per wheel stop. Must fix before the ship.

`src/api/intentReads.ts:53-60` (`pointerdown` presses at once for every pointer type),
`:39-45` (`pointerover` starts the dwell whether or not the pointer moved),
`src/api/core/intent.ts:89-91`.

Measured on the branch's export with the page suite's fakes (script:
`/tmp/claude-1000/s/622706002703/scratchpad/scrollProbe.mjs`, not part of the suite), on
`/event/2024casj`, tab Qual Matches:

- **Phone (390 px wide, touch).** 54% of the sampled points of the match list lie on a link
  (340 of 627), because every team cell of a match row is a link that fills its cell
  (`src/components/PhoneMatchRow.tsx:121-129`, `flex-1`, line height 32 px). Ten scroll
  gestures: all ten began on a link, the page never left the event page, and nine team-year
  files were requested. So on a match list a scroll gesture costs one intent read nearly
  every time, not occasionally as the design's "a scroll that starts on a link costs one
  intent read" suggests.
- **Desktop (mouse wheel, pointer never moved).** Eight wheel steps with the pointer at rest
  over the team columns: after six of them a different team link lay under the pointer and
  six team-year files were requested. Chromium sends `pointerover` for the element that
  scrolls under a resting pointer; 80 ms later the dwell fires. This contradicts the
  design's "a link in view is not intent".

Bytes, by the design's own cost table:

- A past-season match list: about 45 KiB per gesture or wheel stop, at most two in flight.
- A current-season match list (every team link is `/team/{n}/{CURR_YEAR}`,
  `PhoneMatchRow.tsx:123`, `MatchTable.tsx:138`): each intent read is the season part,
  `team/{n}` and then every event file of that team not already held, about 100 KiB
  compressed and 800 KiB of JSON each. The bound "at most 2 in flight"
  (`intent.ts:54`) counts destinations, not requests: two current-season team destinations
  can have their season part, `team/{n}` and all their event files in flight together.
  Scrolling the match list of a division whose 75 teams came from many earlier events
  reads up to every one of those event files: on the order of 100 files, 10 MiB compressed,
  on a phone connection that reports `4g`. A live event's file is current for only 60 s, so
  a minute later the same scroll reads them again.
- Main thread: each arriving event file is inflated, parsed and cloned into the store on
  the main thread (the design measured 7 to 11 ms on an aarch64 Linux machine, believed
  several times that on a phone), repeatedly, while the visitor scrolls. A current-season
  team intent read also runs `buildTeamYear` (`teamYear.ts:89`) and throws the result away.

Keyboard: `focusin` starts a read at once with no dwell (`intentReads.ts:61-68`,
`intent.ts:93-95`). Holding Tab through a match list starts an intent read for as many
team links as the two-in-flight bound lets through.

Smallest fix, in `intentReads.ts` only (the core module needs no change):

1. Touch: `pointerdown` with `pointerType === "touch"` calls `intent.hover(path)` (the dwell)
   instead of `intent.press(path)`; add a `pointercancel` listener that calls
   `intent.hover(null)` (the browser sends `pointercancel` when a touch becomes a scroll);
   `pointerup` with touch on a link calls `intent.press(path)` so a tap shorter than the
   dwell still gets its head start. A slow drag that stays under the scroll threshold for
   80 ms still starts one read: say so in the design.
2. Wheel: in the `pointerover` handler ignore an event whose `clientX` and `clientY` equal
   those of the previous `pointerover` (the pointer did not move; the page moved under it),
   calling `intent.hover(null)` instead.
3. Focus: route keyboard focus through the dwell (`intent.hover`-style timer), and only when
   the link matches `:focus-visible`, so a mouse click's focus and a held Tab start nothing.
4. Add page tests that fail today: a real touch scroll gesture over the match list sends no
   data request; a wheel scroll with the pointer at rest sends none.

Whether a current-season team intent read should bring the team's event files at all
(requirement 6) is the owner's trade-off; with the fix above the cost per false intent
remains "about 6 KiB, then about 100 KiB per event".

### 2. The design's cost and bound statements are wrong in three places. Can follow (with defect 1).

- [The design](2026-12-12-intent-reads-design.md), Decisions: "At most 2 intent reads in
  flight" reads as a bound on requests; it bounds destinations (`intent.ts:54-56`). State
  the request bound or count requests.
- Cost table: "event or match page … 2 when an event of a live year is probed". A probe can
  send three: the live copy, the index, and the versioned file as soon as the index is in
  hand (`reader.ts:163-184`). Until the trailing close (Mon 2026-12-28 00:00 PT) every 2026
  event link from a page that holds nothing about that event is such a probe.
- "A link in view is not intent" and "a scroll that starts on a link costs one intent
  read": see defect 1.

### 3. "None under save-data or a slow connection" holds only where `navigator.connection` exists. Can follow.

`src/api/core/intent.ts:38-43`, `src/api/intentReads.ts:31-34`. Safari and Firefox have no
`navigator.connection`, so `saving()` is always false there: an iPhone in Low Data Mode
gets every intent read. Nothing in the design's "What is not known" says so. Smallest fix:
state it in the design as a known limit; with defect 1 fixed the exposure is small.

### 4. An intent read for a `/team/{n}` link of a team with no current-season row reads the wrong files. Can follow.

`src/api/core/pageReads.ts:114-117`; links without a season:
`src/pagesContent/home/parts.tsx:106`, `PhoneMatchRow.tsx:123` (no year). The intent read
reads the current season part and `team/{n}` and ends at "not found". The page then moves
to the team's last season (`pagesContent/team/main.tsx:68-80`) and reads
`team/{n}/{last season}`, the large file, only after the click. No failure is hidden and no
page changed; the head start is simply missing for these links, and the design's "an intent
read leaves out only what a page does after a failed first read" does not list it. Smallest
fix: name the redirect among what an intent read leaves out; following it on intent is a
later feature.

### 5. A fault in the intent path is silent everywhere. Can follow.

`src/api/core/intent.ts:58-65`. Both catches drop the error without a log line, and no
test would notice: the page still works. Smallest fix: pass `log` in `IntentDeps` and log
the dropped error once per destination; a dropped `missing` result needs no log.

### 6. Design text: a failed intent read shared in flight. Can follow.

As described under the first question. Add one sentence to the design's "Through the one
read function": a page opened while the intent read is in flight shares that request, and
its failure too.

### 7. Tests: requirements a test would not catch. Can follow.

- **The `focusin` listener** (`intentReads.ts:61-68`): no page test fails when it is
  removed. The only page test that focuses a link is "save-data starts no request", which
  expects nothing.
- **`linkPath`'s filters** (`intentReads.ts:10-16`: another origin, `target`, `download`):
  no test of any kind. Removing all three passes both suites; an outside link whose path
  looks like `/team/254` would then start an intent read.
- **"None for the page shown" in the browser** (`shownPath: window.location.pathname`): unit
  test only, with a fake `shownPath`.
- **The hover rows' check after content drawn** (`tests/pages/intent.test.mjs:91`) filters
  the requests to the destination's own files; any other request after the click passes.
  The design says why; it is still a weaker row than the request-count table's others.
- **`tests/intentReads.test.mjs:362`**, `assert.match(text("api/intentReads.ts"),
  /destinationOf|makeIntentReads/)`, passes on an import alone.
- `tests/pages/intent.test.mjs:199`: the assertion's message says "the status line was
  shown" for a check that it was not.

The two page tests that pass with the listener off ("a sweep across links starts no
request", "save-data starts no request") are worth keeping: each is the only check in the
real browser that the wiring stops a read (`pointerover` on a non-link cancelling the
dwell; the real `navigator.connection` reaching `saving()`), and each requirement's positive
side is covered by a test that fails without the feature (the three hover rows, "touch down
starts the intent read", "a failed intent read still leaves a working page"). No test waits
out a production timer, none reaches outside the two fakes, and no existing guard or
request-count row was weakened (the changes to `fakeData.mjs`, `makeFixtures.mjs` and
`suite.mjs` only add).

## Checked and found sound

1. **The reshaping (`pageReads.ts`).** For each page kind the requests, their order, the
   not-found rule, the status line, the redirect to a team's last season, the
   current-season team page's two stages, live and settled events and the match page are
   as on `origin/cph-staging`: `getTeamYear` passes the same `read`, `peek`, `rehint`,
   `readTeam` and `teamNow`; `getEvent` reads the same path under the same freshness;
   `getMatch` is untouched; `teamPageYear` and `teamPageReadable` are the moved expressions.
2. **The owner's rules.** An intent read stamps its copy with the time its request began
   (`store.ts:292, 308-310`). A click at second 59 draws a copy 59 s old, inside the rule; a
   read at second 61 finds the memo and the record expired and waits for the network. A
   settled copy's background check is not skipped: it runs at the intent read
   (`store.ts:300`) instead of after the draw, and writes the store, never the memo. A
   failed intent read leaves no memo entry (`store.ts:337`), no store promise rejects, and
   the page's failed-reads memory is written only by the page's own read.
3. **The listeners.** Installed once per visit, never removed, no per-route state; the only
   growing state is one map entry per destination (`intent.ts:33`). No `pointermove`
   listener: the handlers run on element boundaries only, one `closest` each. Links to other
   origins, with `target` or `download`, hash links (the page shown) and SVG anchors start
   nothing. A press with a modifier or the right button does start a read; its copy reaches
   a new tab through the store.
4. **The head script and Next.** Intent reads are untracked, so they never delay the drop of
   untaken early reads. An intent read can take an untaken early read of the same address
   (the index) before the drop; that answer is as old as the page's own first reads may
   take, so no rule is broken. The header search moves with `router.push` on a list that
   holds no anchors, so it starts no intent read. `next/link` use is unchanged.
