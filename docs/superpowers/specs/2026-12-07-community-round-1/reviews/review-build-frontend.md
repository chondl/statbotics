# Review of the built frontend (community round 1)

Written Fri 2026-12-11 01:36 PT. Reviewed: `git diff origin/cph-staging...HEAD -- frontend`
on branch `build/cr1-site` at commit `05870ea`, against the
[spec](../../2026-12-07-community-round-1-design.md), the
[interface contract](../../../plans/2026-12-11-community-round-1-interfaces.md)
(amendments A1 to A6) and [help-content.md](../notes/help-content.md).

## Result

**No finding is marked "must fix before going live".** Ten findings are marked "can
follow". Findings 1 and 2 concern the home page's in-season state, which no visitor sees
before the week of the season's first event (Mon 2027-02-22); they should be fixed before
then.

No request to the mirror's server was found on any page other than the two exceptions and
the API reference page's embedded documentation.

## How this was checked

- `node --test tests/*.mjs` (182 pass), `yarn tsc --noEmit` (clean), `yarn lint` (clean).
- A dev server (`yarn dev`) with `BUCKET_URL` pointing at a local folder of fixture files
  and `BACKEND_URL` pointing at a local trap that logs every request. The fixture files:
  the recorded home listing and live files of Sat 2026-03-21 moved to the present as the
  2027 season; the recorded 2026cancmp event file (written before the round, so without
  the new keys), with the fields its recording trimmed filled in; a 2027 event whose
  qualification matches are all played and whose new keys are `null`; team 254's files;
  empty 2027 lists; no files for 2019. Pages were loaded at 1280 and 390 pixels wide.
- The existing static export in `frontend/out` (built Fri 2026-12-11 01:00 PT, production
  addresses baked in), served by a local file server that applies the five `_redirects`
  rules and the 404 page, with the browser's requests to the two production hosts
  answered locally so that nothing reached production.
- Side effect: the dev server rewrote the ignored folder `frontend/.next`. `frontend/out`
  was not touched. `git status` is clean apart from this file.

Not checked, because it needs Cloudflare: how Cloudflare itself matches the `_redirects`
rules against an address with a trailing slash or a query string. The local file server
treated both as matching, and under that assumption the pages worked (see "Checked and
found sound").

## Findings

### 1. Home page: when the live file cannot be read, every event reads "Not started" under a green Updated line

**Can follow** (before Mon 2027-02-22).

- Where: `frontend/src/pagesContent/home/main.tsx` lines 67, 113 and 123 to 144. `V` is
  `null` when `home/live` is missing, the list is drawn with `live={}`, and the Updated
  line falls back to the listing file's `changed_at`.
- What a visitor sees: all 44 rows say "Not started", "No matches yet", "Schedule not
  posted yet", including events in the middle of their qualification matches, and the
  line at the top says "Updated 8:25 AM, 1 h ago" in green. Nothing says data could not
  be loaded, which item 16 requires ("the page says the data could not be loaded").
  The same happens when the live file's `year` differs from the listing file's.
- Verified by: loading the home page with `home/live.bin` removed from the fixture
  folder.
- Smallest fix: in the listed state, when `live` is not `ok` (or its year differs), draw
  `<DataStatus result={live} />` in place of the list, or pass the Updated line an amber
  "Results could not be loaded" state and leave the stage, latest result and next cells
  empty.

### 2. Home page: one `null` EPA in a ranking row blanks the whole page, and it stays blank

**Can follow** (before Mon 2027-02-22).

- Where: `frontend/src/pagesContent/home/eventList.tsx` line 244 and
  `frontend/src/pagesContent/home/nothingListed.tsx` line 111: `r.epa.toFixed(1)`.
- What a visitor sees: a blank page (the framework's client-side exception) as soon as an
  open event card holds a team whose EPA is `null`. Because open rows are remembered, the
  page is blank again on every later visit until the file changes.
- Why it can happen: the contract types the value as a number, but the builder
  (`backend/src/site/home.py` `_ranking`, on `origin/build/community-round-1`) sorts with
  `r[5] is None` in mind, and `TeamEvent.norm_epa`, which it sends before the season's
  first match, is an optional column. No `null` was seen in the recorded fixture (0 of its
  ranking rows).
- Verified by: setting one ranking row's EPA to `null` in the fixture live file, following
  that event and reloading: the page went blank with "The above error occurred in the
  `<Top8>` component".
- Smallest fix: `typeof r.epa === "number" ? r.epa.toFixed(1) : "–"` at both lines.

### 3. The guard tests pass while the rule is broken in six ways

**Can follow.** No page breaks the rule now; this is about the guards alone.

- Where: `frontend/tests/guards.test.mjs`. The guards match three names (`BACKEND_URL`,
  `BUCKET_URL`, `fetch(`) and two literal strings (`storage.googleapis.com`, `/v3/site`),
  and they exempt every file under `src/api/` from the `fetch(` and address checks.
  `PUBLIC_API_URL` (`frontend/src/constants.tsx` line 19, the API's host) is not guarded
  at all.
- Verified by: running the guards' own patterns over six samples; all six pass:
  1. `new XMLHttpRequest()` opened on the API host, in a page file.
  2. `navigator.sendBeacon(PUBLIC_API_URL + "/ping")`, in a page file.
  3. `<img src={"https://api-statbotics.popcornpenguins.com/v3/team/254"} />`.
  4. `const get = window["fetch"]; get(PUBLIC_API_URL + …)`.
  5. A new file `src/api/extra.ts` that calls `fetch("https://api-statbotics…/v3/site/team/254")`.
  6. A host string built from parts, set on `new Image().src`.
- Also: nothing checks how the two exceptions are called.
  `getFilteredNoteworthyMatches(year, {all null})` reaches the server for the unfiltered
  case and passes every test.
- Smallest fix: add to the guards (a) the literal `api-statbotics` and the name
  `PUBLIC_API_URL` allowed only in `constants.tsx`, `pages/docs/api.tsx` and
  `pages/docs/python.tsx`; (b) `XMLHttpRequest`, `sendBeacon`, `EventSource`, `WebSocket`
  allowed nowhere in `src/`; (c) inside `src/api/`, `fetch(` allowed only in `storage.tsx`,
  `home.ts` and `serverExceptions.ts`; (d) in `serverExceptions.ts`, return `missing`
  without a request when no filter is set. The check at the end of a ship (the browser's
  own request log) remains the only guard that sees samples 3 and 6.

### 4. Team page, Summary chosen: The Blue Alliance quick link opens `/team/254/-1`

**Can follow.** Item 9.

- Where: `frontend/src/pagesContent/team/main.tsx` line 117, `teamLinks(team, year)`; the
  year menu's Summary entry is the year `-1`
  (`frontend/src/pagesContent/shared/layout.tsx` line 30).
- What a visitor sees: on a team's Summary view the logo link goes to
  `https://www.thebluealliance.com/team/254/-1`, which is not a page of that site.
- Verified by: `teamLinks(254, -1)` returns that address; the same line already guards the
  icon's year two lines above it.
- Smallest fix: pass `year >= 2002 && year <= CURR_YEAR ? year : CURR_YEAR`, as the icon
  does.

### 5. A failed read is kept for the rest of the page's life, and on the team page it removes the year menu

**Can follow.** Hunt item "keep a failed read forever".

- Where: `frontend/src/pages/teams/index.tsx` line 65 (`missingByYear`),
  `frontend/src/pagesContent/team/main.tsx` lines 43 and 76 (`missingByKey`), and
  `frontend/src/api/icons.ts` lines 29 and 34 (a failed icon file is kept as `null` for
  the visit, across pages).
- What a visitor sees: after one failed read (a dropped connection), the Teams page shows
  "Could not load this page's data" for that season every time it is chosen again, until
  the page is reloaded; the team page shows only the status line, with no year menu to
  move to another season; team icons stay placeholders on every page until a reload.
  The readers underneath (index, team parts, prepared files) do retry: only these three
  page-level stores keep the failure.
- Verified by: reading the code; the Teams page status line was seen for 2019 (no files
  in the fixture folder).
- Smallest fix: drop the stored failure when the visitor chooses the season again (clear
  the entry in `setYear`), draw the team page's status line inside `PageLayout` so the
  year menu stays, and let `loadIconPart` retry a failed file after a minute.

### 6. An address for an event or team that does not exist says "Could not load this page's data"

**Can follow.**

- Where: `frontend/src/pages/event/[event_id].tsx` lines 36 to 42 and
  `frontend/src/pagesContent/team/main.tsx` line 76; the readers return `missing` for a
  key the index does not hold.
- What a visitor sees: `/event/2027nope` and `/team/99999` show the status line where the
  site showed "Event not found" and "Team not found" before the round. The 404 page sends
  any unknown one-word address there (`/foo` becomes `/event/foo`), so a mistyped address
  also ends on the status line. `/match/2026cancmp_qm99` correctly says "Match not found",
  and `/team/abc` says "Team not found".
- Verified by: loading those addresses on the dev server and on the static export.
- Smallest fix: when the index was read and holds no entry for a live-season key (and,
  for a team, the team part was read and lacks it), return `not_found` from the reader
  instead of `missing`. A past-season file that answers 404 cannot be told apart from a
  missing file and can stay as it is.

### 7. Home page, nothing listed: "At a glance" lacks the events-that-week line

**Can follow.** Item 4.

- Where: `frontend/src/pagesContent/home/nothingListed.tsx` lines 60 to 66: the facts are
  Teams, Strength and Schedule.
- Spec: "At a glance (teams; strength, …; events that week; whether the schedule is
  posted)"; the approved mockup draws "Week 1 — 25 events, this one first" and a team
  count beside each of the next five events. Neither is drawn. The listing file's shape
  in the contract carries neither number for this state, so the fix needs one field from
  the backend (the preseason block's `weeks` has the count while it is present).
- Verified by: loading the nothing-listed state from a fixture.

### 8. Help text: every difference from the approved text

**Can follow**, except that the home page's panel has not been approved (the last line).

Compared by a script, sentence by sentence, for the seasons 2015, 2024, 2025, 2026 and
2027 (before and after Week 1). Everything not listed here is word for word.

| Panel | Approved text | Shipped text | Reason |
|---|---|---|---|
| Teams and event Bubble Chart | "or as a dot in its team colors when Show team icons is cleared" | "or as a light blue dot when Show team icons is cleared" | Item 14 dropped |
| Teams and event Breakdown | "Total Fuel, Teleop Fuel and Total Tower show blue for every team; ignore their color." | Sentence removed | Choice 4, fix 1 |
| Event Insights | "It skips matches where a team was disqualified, so it can be higher than the official figure." | Sentence removed | Choice 4, fix 3 |
| Event Simulation | "**The EPA column** is each team's EPA now (or after the event), not the EPA the run used. At the 2026 California Northern State Championship, Before Schedule Release puts Citrus Circuits (1678) first: it arrived with the highest EPA, 358.7, and left with 274.3." | "**The EPA column** is each team's EPA at the starting point, the one the run used." | Choice 4, fix 4 |
| Match | "RP1, RP2 and RP3 are the season's bonus ranking points" | The labels follow the season: "RP1 and RP2 are …" for seasons with two | Seasons from 2016 to 2024 have two |
| Home (both states) | None exists | New text, 2 panels: "Events This Week" and "The Season Ahead" (`frontend/src/help/panels.ts` lines 370 to 398) | Written in the build. The spec says it "comes to you for approval before item 3 ships"; the file's own comment says "not yet approved by the owner" |

The four fixes of choice 4 that justify the removed sentences are in the code
(`colorLevels.ts`, the "RP columns" key line, `rankingScore.ts`, `simEpa.ts`).

### 9. The after-event Webcast link puts a value from the data into an address without encoding it

**Can follow.** Hunt item "links built from data without checks".

- Where: `frontend/src/components/quickLinks.ts` line 35:
  `` `https://www.youtube.com/watch?v=${best.channel}` ``.
- What can happen: a `channel` holding `&` or `#` changes the address's other parts (the
  link still opens youtube.com, so nothing worse than a wrong video).
- Verified by: `eventLinks` with `channel: "abc&list=1#x"` returns
  `https://www.youtube.com/watch?v=abc&list=1#x`.
- Smallest fix: `encodeURIComponent(best.channel)`.

### 10. Home page row: the Webcast link is shown only while the event is being played

**Can follow.** Item 4.

- Where: `frontend/src/pagesContent/home/eventList.tsx` lines 52 to 55 take the link from
  `eventLinks`, which gives a webcast link only for an event being played (or finished
  with a recording). The listing file's `video` field is read by nothing.
- Spec: "a Webcast link when the event has one (with a green dot while it is being
  played)". A listed event that starts within four days shows no link even when the
  listing file has its webcast; an event being played always shows the link to The Blue
  Alliance's viewer, whether or not it has a webcast.
- Verified by: reading the code (`eventLinks` in
  `frontend/src/components/quickLinks.ts` lines 38 to 50 adds a webcast link only inside
  `isBeingPlayed` or after `end_date`); in the in-season fixture every row being played
  carried the link with its green dot.

## Checked and found sound

**The owner's rule (item 16).**

- The request log of the trap standing in for the mirror's server stayed empty across
  the home page (three states), Teams, Events, Matches (both tabs, unfiltered), Compare,
  event, match, team, team season, the API page and the 404 page. The Matches page's
  default view is unfiltered and read `upcoming_matches.limit=20.metric=predicted_time`
  and `noteworthy_matches/2027` from the bucket.
- The static export made no request to the API host on any of 15 addresses.
- `BACKEND_URL` is used by `api/serverExceptions.ts` and `pages/docs/rest.tsx` only. The
  other requests a page makes go to the bucket, to the site's own `/cdn-cgi/trace` and
  `/data/colos.json`, to The Blue Alliance (team photos, as before), to GitHub (the
  simulation's schedules, as before) and to Google's tag script (as before).
- The export in `frontend/out` has `https://api-statbotics.popcornpenguins.com/v3/site`
  and `https://data-statbotics.popcornpenguins.com` baked in. A build without
  `BACKEND_URL` set would bake `http://127.0.0.1:8000/v3/site` (or the original site's
  offline address when `PROD=True`), which breaks the two filtered tabs and the API
  reference: the build command must keep setting it.

**Data handling.**

- A missing file gave the status line, never a spinner: event, match, team, Teams (2019),
  and every page of the static export with the bucket unreachable. A failed read of the
  index is retried at the next read.
- The 2026cancmp file written before the round rendered as before the round: today's
  match names ("Semis 4-1" under "Semifinals"), no chips, no Alliances tab, the Playoff
  Matches tab, and its old `#elim-matches` address opened the Playoff Matches tab.
- New keys present and `null`, qualification matches all played: the Alliances tab showed
  its two-line status line and the Playoff Matches tab "The playoff bracket starts after
  alliance selection."
- An empty 2027 season: Teams (empty table), Events, Matches ("No upcoming matches") and
  the three home states all rendered.
- The index and the two home files are requested with `cache: "no-cache"` (seen as
  `cache-control: max-age=0` on the wire); the home page re-reads both each minute and
  keeps its last good copy when a re-read fails. A page can show files from two refreshes
  for at most about two minutes (the index's 60 seconds plus a prepared file's 60 seconds
  in the browser's store), as before the round.

**Static hosting.**

- No `getServerSideProps`, `getStaticProps`, API route, middleware or config redirect.
- On the static export, with the five rules applied: `/event/2026cancmp#playoff-matches`,
  `/event/2026cancmp?x=1`, `/event/2026cancmp/`, `/team/254`, `/team/254/2026`,
  `/team/254/2026/`, `/match/2026cancmp_qm1` and `/team/254.5` each mounted the right page
  and asked for the index; `/apikey` went to `/docs/api`; `/254`, `/2026cancmp` and
  `/2026cancmp_qm1` were sent on by the 404 page to the team, event and match pages;
  `/nope/deeper` showed "Page not found".

**Text rules.** The sentences the round added to pages are the status lines, the one
California line before 2026, "No more 2027 events are scheduled." and the API page. No
British spelling in added text. No Records link and no team-colors remnant. The help
button is the icon alone (`aria-label` and hover text "Help"); the panel opens with no
transition (computed `transition-duration: 0s`, no animation) and closes with Escape.

**Home page (item 4).** Up to four rows start open in the order followed teams' events,
followed events, nearest; the fifth followed event is pinned closed under them; the
followed team's line is added under the Top 8 with its rank; "Events this week (44)"; the
one-line latest result with the winner's score first and in bold; opening and closing a
row is remembered; with no place and no follows every row starts closed. The visitor's
place is held in page memory only. Storage reads and writes are guarded
(`follow.ts`, `safeStorage.ts`).

**Phone width.** At 390 pixels no page was wider than the screen: home (three states),
event (Insights, Playoff Matches, Alliances), match, team season, Teams, Events, Matches,
Compare, the API page. The tab row scrolled the selected tab into view and faded at both
cut-off edges (event page opened at `#playoff-matches`).
