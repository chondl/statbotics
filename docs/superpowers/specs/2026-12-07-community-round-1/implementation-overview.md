# Community round 1: implementation overview

For the engineer who will plan and build this round. Read the owner's spec first,
[2026-12-07-community-round-1-design.md](../2026-12-07-community-round-1-design.md): it
states what users see and defines every term used here (being played, running event, help
button, event card, phone match row, win prediction cell, alliance chip, division
alliance, # column, board, event group, refresh, prepared file, fallback, past-season
reprocess). This file is an index into the implementer notes and a synthesis of what they
share; follow the links for code locations, measurements and evidence. Revised
Tue 2026-12-08 after the three reviews in [reviews/](reviews/review-code.md).

Implementer notes, all in [notes/](notes/):
[help](notes/help-implementation.md), [home](notes/home-implementation.md),
[records](notes/records-implementation.md), [icons](notes/icons-implementation.md),
[matches](notes/matches-implementation.md), [small](notes/small-implementation.md),
[silent degradation](notes/silent-degradation.md). The help text is
[help-content.md](notes/help-content.md). The finished-page mockups are indexed in
[final.md](notes/final.md).

Every item follows the owner's decisions listed in the spec under "Decided", and assumes
the choices under "Still to decide" resolve as recommended; where an item's work changes
under another option, the item says so.

## Owners: each rule lives in one place

The code review (M9) found rules the draft would have written twice, once in Python and
once in TypeScript. Each now has one owner. With these owners no rule needs shared test
vectors in both languages, except the prepared-file list of item 16, which both sides
read from one file.

| Rule | Owner | The other side |
|---|---|---|
| The API's match names (owner choice 13) | Backend: today's `get_match_name`, kept for the public API's `match_name` | Nothing else reads it |
| Alliance list complete | Backend: a `complete` flag in the event file | Frontend shows Win Event and Round 1 only when set |
| Playoff match names, round, bracket half, series order | Backend: `match_name` from year, the event's playoff type, level, set and match, plus `playoff_round` and `bracket` on each playoff match ([matches note](notes/matches-implementation.md#owners-each-rule-lives-in-one-place)) | Frontend renders the strings and groups by the fields; `formatMatch` and `compLevelShortNames` go. Past years without the fields fall back to today's rendering until reprocessed |
| Alliances and chip text | Backend: TBA's alliance list stored on the event; `red_alliance`/`blue_alliance` chip text on each playoff match | Frontend reads the event file; the browser's TBA alliances call goes |
| EPA after qualifications | Backend: `TeamEvent.epa_pre_elim`, fixed to the last qualification match's post value | Alliances tab reads it |
| Match win prediction, Win Event, Round 1 predictions | Backend: the EPA model's own `predict_match`, exact bracket enumeration | Frontend renders; no win formula in TypeScript |
| Record boards | Backend: every board's rule, ranking, minimums and tie order | Browser renders, and narrows a ranked team or event board by region without re-ranking |
| Being played (dates in the event's time zone, any season) and running event (being played, current season) | Frontend: one function in an import-free module, used by the home page, the live Webcast and the Events page's Ongoing group | Backend only selects candidate events for the home page file with a wide window; it never decides "running". The event page's freshness ping keeps its own wider window (start date minus one day to end date plus one day), a separate rule named the freshness window |
| California half placement and half rank | Backend | Frontend filters on the stored field |
| Which prepared files must exist, per kind of season, and which the frontend reads from the bucket | One shared declared list (item 16), read by backend and frontend tests | Both sides test against it |
| Icon fallback year, B-team mapping, white-avatar tile | Backend, at build | Frontend draws cells |

## Items

### 1. Alliances and playoffs before the first playoff match

- **Notes**: [matches note, alliances before the first playoff match](notes/matches-implementation.md#feature-2-alliances-before-the-first-playoff-match); design in [matches.md section 2](notes/matches.md#2-alliances-and-playoffs-before-the-first-playoff-match).
- **Backend**:
  - Fix the alliance key bug (string keys against integer lookups) and store TBA's alliance
    list on the event: name, picks, backup, list position. Derive the alliance number from
    list position, not from the name ([code review m8](reviews/review-code.md#m8-two-api-values-change-without-being-listed-minor)).
  - Close the three pipeline gaps the matches note lists: probe `/alliances` for events
    being played with no qualification matches (division-alliance events); read alliances
    for Upcoming events inside their date window; skip an event in a partial cycle only
    when matches and alliances are both unchanged. Without the third, nothing changes for
    users.
  - Fix `epa_pre_elim` (one match early today).
  - TBA can answer with a partial alliance list during selection, and the partial answer
    carries only `picks` and `declines`, no `name`, `status` or `backup` (observed, see
    "Assumptions about outside systems"). Whether it keeps up pick by pick is not known:
    at the one event recorded it held one captain for 55 minutes and then all eight
    complete alliances at once. The design must hold under both. Store partial lists as
    they come; derive chip text from list position when `name` is absent. Each changed
    list, and a newly posted playoff schedule, counts as a change for the partial-cycle
    rule, so the tab fills in within the refresh interval.
  - Calibration run (owner's decision, Thu 12-10): at the first official events of the
    2027 season, record `/alliances`, `/matches/simple` and `/rankings` every five minutes
    from the last qualification match to the first playoff result, as was done for
    2026isios; compare with that recording; correct the fake and item 1 where they differ.
    Official events run through FIRST's field system and may not behave as the offseason
    event did.
  - Alliances tab, Total EPA: unchanged from the site as built, captain + pick 1 + the
    higher of pick 2 and pick 3 (`alliances.tsx`). A team with no team event at the event
    (never fielded there) shows a dash, not 0, and counts as 0 in the sum.
  - Win Event and Round 1 predictions with `predict_match`, published in the event file,
    only when the list is complete and while a live year's playoffs are unfinished, for
    playoff types 10, 11 and 9. Complete means as many alliances as the bracket (8 for
    type 10, 4 for type 11, 2 for type 9) and three teams each (one owner: backend; the
    event file carries a `complete` flag). The 4-alliance routing is the observed one
    (2026micmp, 2026orwv).
- **Frontend**: tab rule (a playoff match exists; or alliances exist; or the event has
  qualification matches, all completed, and today is not past its end date); Alliances tab
  from the event file ("Alliance" or "Division", Win Event after the teams, ">99%"/"<1%",
  backup as Pick 3, a dash for a fourth robot that did not play and for Pick 3 EPA where
  there is no third pick); while the list is incomplete, "Alliance selection under way"
  and empty cells for picks not yet made; before the first pick, the message naming the
  last qualification match; Playoff Matches tab before the schedule from the published
  Round 1 predictions.
- **Depends on**: item 12 (names, chips, headings).

### 2. The API page

- **Note**: [small note, the API page](notes/small-implementation.md#1-the-api-page).
- **Address**: the page is `frontend/src/pages/docs/api.tsx`, served at `/docs/api`.
  `/api` cannot be a page: Next.js 13 treats `/api` and `/api/*` as API routes
  ([code review M1](reviews/review-code.md#m1-api-cannot-be-a-page-in-this-frontend-material)).
  The small note and the API mockup still say `/api`; every place they name it becomes
  `/docs/api`, including the API reference heading text that points to the page.
- **Frontend**: the page (static, no fetch); permanent redirect `/apikey` → `/docs/api` in
  `next.config.js`; navbar "API" link and a new phone menu item; one paragraph above the
  Python manual; the blog introduction's "REST" link. Delete `apikey.tsx`.
- **Backend**: the OpenAPI description text; delete the unused key code, route and
  `AUTH_KEY_BLACKLIST`.
- **Depends on**: owner choice 2. Choice 1 is decided (Thu 12-10): GitHub issues, named as
  the preferred contact, and no other contact listed.
- **Owner's decisions, Thu 12-10**:
  - The page says nothing specific about how the mirror fetches, caches or how often it
    refreshes. There is no "How long can I cache?" section and no refresh figure anywhere
    on the page; the conduct section keeps general advice only.
  - The API does not change shape. The migration section says the original API changed
    on Thu 2026-06-11 (upstream commit 169330e): `epa.total_points` went from
    `{mean, sd}` to a number and `epa.conf` was removed; the mirror answers as the
    original API does today. Show the before-and-after as a two-line example.
  - GitHub issues were switched on for the repository on Thu 12-10; nothing to do at
    ship time but link them.
  - Keep the repository's address in one constant used by the issues link, the source
    link and the changes list: the repository is expected to move to the 6238
    organization later.

### 3. Help on every page

- **Notes**: [help note, what the design needs](notes/help-implementation.md#what-the-design-needs)
  and [blog anchors](notes/help-implementation.md#blog-anchors-to-add); text in
  [help-content.md](notes/help-content.md), already aligned with items 1, 6, 8, 11, 12 and
  the settled labels.
- **Frontend**: help button and panel; a help slot at the right end of the shared table
  title bar and of headed tabs; the title line for the six untitled tabs; panel text as
  data in an import-free module, with shared sections and season-dependent parts; `id`s on
  blog headings, opening a collapsed section on hash match.
- **To write**: the home page panel, the All records view panel and one panel per board,
  to the standard of help-content.md.
- **Depends on**: owner choices 3 and 4 (fixing the Breakdown colours and key line removes
  two sentences).

### 4. Home page

**Owner's decisions, Thu 12-10. Where the rest of this section or the home note differs,
these win; the spec's item 4 is the statement of the design.**

- **Layout.** In season, one list of listed events (being played, or starting within four
  days; current season). Each is an event row that opens into an event card. No separate
  "one to three" and "four or more" layouts, no "Your events" block, no filters, no "Show
  more". Reference: `mockups/final/home-collapsible.html` (`.js`, `.css`, `-data.js`).
  Preseason and "nothing listed" stay as in `mockups/final/home.html`, with a Top 8.
- **Row**: chevron, name (link to the event page) and place with the Webcast quick link,
  stage and progress bar, latest result on one line (match name, winning alliance's three
  team numbers on its color, "**W**–L", prediction check or cross), next, Follow.
- **Card**: three recent, three upcoming (phone match row at every width), Top 8 by rank
  (by EPA before a ranking exists); no foot line. A followed team in the Top 8 is marked;
  one outside it gets its own line under the table.
- **Rows open at first**: up to four. Listed events of followed teams, then followed
  events, then nearest; events being played before events not started within each step.
  More than four followed: the rest are rows pinned to the top. A reader's own open or
  close of a row overrides this for that event. Following a team takes effect on the
  order at the next page load.
- **Kept in guarded `localStorage`, one key**: followed events, followed teams, and the
  open or closed state of rows the reader has toggled. A Follow button also goes on the
  team page (same store).
- **No call to the server from the home page.** No ping. Two static prepared files, both
  fixed keys outside the manifest, re-read once a minute with `If-None-Match`:
  - *Listing file*: per listed event its name, place, dates, type, week, coordinates,
    webcast, and `[team, name]` for each registered team. Rewritten only when one of those
    changes. Measured for 44 events and 1,623 team entries: 48 KB raw, 19 KB gzip, 16 KB
    Brotli.
  - *Live file*: per listed event its stage, three recent and three upcoming matches,
    ranking rows `[team, rank, w, l, t, epa]`, by team number, no names; plus two stamps,
    last change and last check. Rewritten at each refresh check while events are being
    played. Measured: 22 KB raw, 8.4 to 8.7 KB gzip, 7.2 to 7.4 KB Brotli; the shipped
    file adds predicted scores, ranking score and alliance chips.
  - The script and method: [live_size.py](evidence/home-file-sizes/live_size.py). The
    principle for every new prepared file in the round: keep small data that changes often
    apart from large data that changes rarely, and prefer one request for a page's live
    data over many small ones. The last-check stamp is in the live file, not a file of its
    own.
- **Refresh while events are being played** runs on the server's schedule (owner choice
  5; recommended every five minutes), not because a page asked. The event page's existing
  ping is unchanged.
- **Nearest.** TBA publishes no `lat`/`lng` for events (all 44 checked, and 2019casj).
  Store coordinates per event from a city table built into the backend (for example
  GeoNames), looked up from TBA's city, state or province and country when the event is
  read. The reader's approximate place comes from Cloudflare with no code on the mirror's
  server and no browser permission prompt. **Believed, not checked:** which Cloudflare
  feature delivers it to the page on the mirror's plan (candidates: a response-header
  transform rule using the visitor-location fields, or a small Worker returning
  `request.cf`). Check this first; if none is available, drop the nearest step. The place
  is used in the browser only and is never stored or sent.

- **Note**: [home note](notes/home-implementation.md), all sections. The note predates the
  code and outside reviews; where it differs, this section wins.
- **Home page file** (owner choice 5):
  - Built for `CURR_YEAR` from the in-memory objects at the end of a cycle that changed
    something. It carries every candidate event (local dates could include today, by a
    wide UTC window, plus the next events to start), each with start date, end date and
    TBA's time zone, and its card content; the preseason summary; and `changed_at`.
  - The browser decides the state (preseason, running, next, finished) from those dates
    and the reader's clock, so a file not rewritten overnight never shows a finished event
    as running ([code review M7](reviews/review-code.md#m7-the-live-now-file-is-not-rewritten-when-tba-has-nothing-new-and-reading-it-each-minute-costs-the-manifest-material)).
  - Served at a fixed key outside `v2/` and outside the manifest, `Cache-Control:
    public, max-age=60`, so the one-minute re-read does not also fetch the 128 KB manifest.
    The frontend fetches it by its fixed URL and decodes it with the usual zlib JSON path.
  - The Updated line tells "checked, nothing new" from "not checked"
    ([outside review F3](reviews/review-outside.md#f3-material-the-updated-line-cannot-tell-tba-quiet-from-tba-down-from-mirror-stuck),
    option b, which the owner's lead chose). It needs a **last-check stamp**: the gate
    writes the time of its last successful TBA probe, on a skipped gate too, into a small
    `no-store` object at a fixed key, as `trailing/status.json` is written today; a probe
    that raises leaves the stamp as it was. The home page reads it with each re-read. This
    is a new write on the hot path of every probe; it does not exist today and is a
    dependency of item 4. States: green while `changed_at` is under 20 minutes old;
    "Checked N min ago. No new results for M min." when the stamp is under 15 minutes old,
    no result for 20 minutes and a match was due; "Not checked since T. Results may be
    behind." when the stamp is 15 minutes old or more.
- **Backend**: store each event's `timezone` from TBA's event object (all 2026 and 2027
  events have one). Add `timezone` to the season event list file too (item 11 needs it).
- **"Result not in yet"**: an unplayed match scheduled before the latest completed match
  shows as "Quals 41, result not in yet" in Recent matches until three later matches have
  results ([outside review F11](reviews/review-outside.md#f11-minor-score-not-posted-yet-can-be-false-and-can-stay-for-hours)).
- **Frontend**: states; event cards using the phone match row at every width; event rows;
  Follow and the filters in `localStorage`, every read and write guarded, since blocked
  storage throws ([F13](reviews/review-outside.md#f13-minor-browser-storage-failures-are-described-only-as-clears-it));
  a followed key no longer in the season is dropped ([F15](reviews/review-outside.md#f15-minor-a-cancelled-or-deleted-event-and-a-followed-key-that-no-longer-exists));
  the freshness ping on load and with each one-minute re-read while any event is running.
  The server's global five-minute cooldown bounds the probes. Today's event page pings only
  on load (`pages/event/[event_id].tsx`), so a page left open alone does not keep the
  refresh going; the home page does, by design.
- **Depends on**: items 5, 9, 12, 15; the being-played rule; the last-check stamp.

### 5. Team icons in team lists

**Owner's decisions, Thu 12-10. Where the rest of this section, section 6, the
prepared-files table or the icons note differs (sprites, sprite indexes, per-event files,
`avatars/{year}/{team}.webp`), these win.**

- **One set of icon files per season, read by every page.** About ten files, split by
  team number so the parts hold similar numbers of teams. No sprite images, no sprite
  indexes, no file per event, no file per team.
- **Each file** is JSON mapping team number to its entry: the icon as a data URI
  (`data:image/webp;base64,…`) and the white-avatar flag. No team colors: item 14 is
  dropped (owner, Thu 12-10). Pages and the bubble chart use the data URI
  directly as an image source.
- **Each icon** is decoded, checked to be 40 x 40, and re-saved as lossless WebP with no
  metadata. Measured on the 59 avatars of 2026cancmp: 143 KB as TBA sends them (one icon
  is 27.6 KB, of which 27 KB is an embedded ICC profile and 495 bytes are picture); as
  lossless WebP inline in one JSON, 65 KB gzip, 1.1 KB a team; a season of about 2,750
  avatars about 3 MB. The size cap in the validation step applies to the decoded picture,
  not to TBA's bytes, or icons with large profiles would be refused.
- **Change and caching.** The daily avatar fetch rewrites only a file whose content
  changed. Files are served so that a browser keeps one for a day without asking
  (`Cache-Control: max-age=86400`) and then revalidates with `If-None-Match`. Fixed names
  per season and part, so no manifest lookup is needed to find them; state in the
  prepared-files rules how they are kept from garbage collection. A closed season's files
  are written at its reprocess and never change.
- **Frontend.** One small module loads a season's icon files after the page's own data,
  keeps them in memory for the visit, and gives any component a team's icon or the
  placeholder. Nothing waits on it. A failed or slow load leaves placeholders (owner: "if
  the icons don't load or take a while to load that is fine").
- **Not to add** without the owner: a per-event or per-team icon file.

- **Note**: [icons note, sections 1 to 3](notes/icons-implementation.md#3-delivery-options-compared),
  revised here for the two reviews.
- **Fetch**: TBA's `/event/{key}/team_media` returns every avatar of an event in one answer
  (observed for 2026cascmp: 59 avatars). Fetch per event for each live year, daily with
  `If-None-Match` and weekly unconditionally (ETags are not content fingerprints); teams in
  no event's answer fall back to `/team/{key}/media/{year}`. About 590 requests a day while
  two years are live, instead of about 3,800 per team
  ([outside review F7](reviews/review-outside.md#f7-material-the-avatar-fetch-is-a-new-scheduled-job-of-unstated-trigger-and-size-and-a-bulk-form-exists)).
- **Trigger**: beside the existing daily TBA sweep, outside `PIPELINE_LOCK` for the
  fetching; it takes the lock only for its manifest write, so it never holds the refresh
  back. Add it to [DATA-REFRESH.md](../../rig/DATA-REFRESH.md)'s list of scheduled work and
  correct its "no second scheduler" statement.
- **Validation**: refuse an avatar that is not 40 x 40 or is over a size cap before
  decoding ([code review m15](reviews/review-code.md#m15-outside-data-reaches-the-page-unchecked-minor-lens-8)).
- **Storage** ([code review M6](reviews/review-code.md#m6-icon-delivery-does-not-fit-the-bucket-and-past-year-sprites-have-no-producer-material)):
  - Season and event sprites are versioned blobs registered in `manifest.blobs`, so
    garbage collection keeps the live one and removes superseded ones after 48 hours.
    Upload them as `image/webp`, bypassing the legacy unversioned copy.
  - Sprite indexes (cell, fill colour, ring colour per team) are ordinary zlib JSON blobs
    through the manifest; the browser resolves the sprite's URL from the manifest and loads
    it as an image, not through the JSON fetch path.
  - Single icon files `avatars/{year}/{team}.webp` sit at fixed names outside `v2/`,
    `image/webp`, `max-age=604800`, overwritten in place; garbage collection never sees
    them.
- **Past seasons**: sprites and indexes for a past year are built in `render_site_blobs`
  during the past-season reprocess, from that year's avatars (2018 on; earlier years use
  2018's), and live under `hist/{e}/`.
- **Takedown**: rerun the avatar step (live years) or reprocess the year (past)
  ([F12](reviews/review-outside.md#f12-minor-avatars-removed-by-first-have-no-takedown-path)).
- **Frontend**: icon cell (CSS background from the sprite) in every team list named in the
  spec; single icon files for the team page, search, Compare and home tables. The
  browser's per-team TBA media calls are not reused.
- **Depends on**: owner choice 6; item 14 shares the index; items 16 and 17 for the path
  grammar.

### 6. Team icons on the bubble chart

- **Note**: [icons note, section 5](notes/icons-implementation.md#5-bubble-chart-behaviour-to-build).
- **Frontend only**: checkbox (guarded `localStorage`, shared by both charts); standout
  selection (150 on a computer, 40 on a phone, recounted on zoom) as a pure function;
  image markers; hover enlargement and tooltip header; square chart under 768 px.
- **Depends on**: item 5; item 14 for the unticked state.

### 7. NorCal and SoCal

**Owner's decisions, Thu 12-10. Where the rest of this section, the small note or the
home page section differs (Census tables in the backend, lookup by postal code and city at
run time, hand-written aliases, a built-in city coordinates table), these win.**

- **Location tables are code.** One script, run by a developer or by CI, writes per
  season: (a) California team → half and California district event → half; (b) every
  event's latitude and longitude. The tables are checked in and read by the backend when
  it builds its files; the running mirror computes no half and fetches no address.
- **Source**: the Elasticsearch service behind FIRST's team and event search
  (`es02.firstinspires.org/teams/_search` and `/events/_search`; no key). Observed
  Thu 12-10: 341 California FRC teams for `profile_year:2026`, every one with
  `team_postalcode` and `location` (lat, lon); 376 FRC events for 2026, of which the 197
  that match the mirror's regional and district events by `event_code` all have
  `location`. Not in FIRST's data: offseason events (125 in 2026) and championship or
  district-championship divisions (18), which the script places by TBA's city (offseason)
  or by the parent event (divisions). Undocumented interface: record its answers beside
  the tables as the evidence for the fake, and make the script fail loudly, not write a
  shorter table, when the answer's shape changes.
- **Half**: postal code → county through the Census ZCTA table, used by the script only;
  where a postal code spans the line, the coordinates decide. The line is the northern
  border of San Luis Obispo, Kern and San Bernardino counties. Confirm against both 2026
  championship rosters (122 teams) when the script is written.
- **Stable output**: sorted keys, fixed number formatting, so an unchanged week gives no
  diff.
- **Weekly check**: a scheduled GitHub Actions workflow runs the script and opens a pull
  request when a table changed; no secrets. Scheduled workflows are disabled by default on
  a fork: enable them once for the repository. The workflow moves with the repository to
  the 6238 organization.
- **Season preparation**: add "make the new season's location tables" to the backend and
  frontend season preparation checklists in the repository's instructions.
- **Health checks (item 17)**: a California district team with no half, and a listed
  event with no coordinates, are reported.

- **Note**: [small note, NorCal and SoCal](notes/small-implementation.md#3-norcal-and-socal).
- **Backend**: keep `city` and `postal_code` from TBA's full team record
  (`/teams/simple` omits `postal_code`) and `city` for events; a static California table of
  ZCTAs and places to a side, built once from the 2020 Census files, with the source and
  vintage recorded beside it; aliases North Hollywood, Winnetka, Carmel and Ventura; a half
  on team, team-year and event from 2026; half rank on team-year; `district=norcal|socal`
  in the site's Matches filter and in the public API's team, team-year, event, team-event
  and match filters ([code review m14](reviews/review-code.md#m14-the-public-apis-district-filter-ignores-norcal-and-socal-minor)).
  An unplaced California team or event logs a `HEALTH FAIL` line (item 17), not only a
  warning.
- **Frontend**: two District entries; a filter case for the half field; the empty-state
  line for 2025 and earlier; the fifth rank card.
- **Depends on**: owner choice 7.

### 8. EPA Change

- **Note**: [matches note, EPA Change](notes/matches-implementation.md#feature-3-epa-change).
- **Frontend only**: column on team page match tables (the value column of the phone match
  row on a phone); "EPA: start → end" line; match page section; offseason sentence.
- **Depends on**: item 12 (phone match row, playoff heading); item 15 (offseason Record
  line).

### 9. Event quick links

- **Note**: [matches note, quick links](notes/matches-implementation.md#feature-4-quick-links).
- **Backend**: store `first_event_code` and the dated YouTube webcasts from the event object
  already fetched.
- **Frontend**: link set as a pure function of the event's fields and the being-played rule
  (any season, so a trailing-year event keeps its live link,
  [outside review F5](reviews/review-outside.md#f5-material-the-live-webcast-link-disappears-for-previous-season-events-still-being-played));
  team FIRST link from 2015 ([F10](reviews/review-outside.md#f10-minor-first-team-pages-do-not-exist-before-2015));
  none for packed second-robot ids. No link checker: FIRST answers 404 for an unknown code
  ([F9](reviews/review-outside.md#f9-minor-first-answers-404-not-200-for-a-code-it-does-not-know)).
- **Depends on**: owner choice 8.

### 10. Records page

> **Owner's decision, Thu 12-10: deferred.** Nothing in this section is built in this
> round, nor anything another section says about Records boards, record files or the
> Records link.

- **Notes**: [records note](notes/records-implementation.md); board rules in
  [records.md, the boards one by one](notes/records.md#the-boards-one-by-one).
- **Backend owns every board** ([code review M9](reviews/review-code.md#m9-the-same-rule-would-live-in-two-places-in-five-cases-material-lens-2)):
  - `noteworthy_matches/{year}` gains `upsets`, `blowouts` and `closest_playoff`, 30 rows
    each, with slim match rows. Highest losing scores counts only matches with a winner
    ([m12](reviews/review-code.md#m12-highest-losing-scores-includes-tied-matches-minor)).
  - `records/{year}`: every team and event board, fully ranked for the season's default
    scope, with the region fields each row needs, so the browser can narrow by region
    without re-ranking. Offseason variants of Best records and Most matches played are
    separate lists. This replaces the note's `team_records/{year}`.
  - `records_holders/{year}`: the first row of every board, for the All records view,
    computed in the same pass.
  - `records/all`: the All time boards (owner choice 10), recomputed when the current
    year's results change.
  - Filtered match boards go to the site API, as Noteworthy does today.
- **Frontend**: `/records` and `/records/<board>` with the 18 slugs listed in the spec's
  "New entities and identifiers"; tabs and board buttons; board list on a phone; per-board
  filters; match boards with the phone match row; team rows on a phone. Bump the
  IndexedDB key for noteworthy files, or tolerate missing keys
  ([m10](reviews/review-code.md#m10-browser-caches-can-hold-the-old-noteworthy-file-minor)).
  If the Noteworthy tab moves (owner choice 9), redirect `/matches#noteworthy` and past-year
  Matches links in the client, since the hash never reaches the server
  ([m11](reviews/review-code.md#m11-noteworthy-links-that-use-the-hash-cannot-be-redirected-by-the-server-minor)).
- **Depends on**: items 12, 5, 3 and 16; the path grammar (below).

### 11. Events page up to 50

- **Note**: [small note, Events page](notes/small-implementation.md#2-events-page-up-to-50-per-group).
- **Frontend**: cut-off 50; event groups open independently; Completed by end date
  descending; Show all N and the second button; jump list that scrolls without changing
  the URL hash; content-height cards on a phone. Ongoing follows the being-played rule,
  replacing today's UTC date test ([code review m16](reviews/review-code.md#m16-ongoing-on-the-events-page-and-running-event-on-the-home-page-disagree-minor-lens-7)).
- **Backend**: `timezone` in the season event list file (shared with item 4).

### 12. Playoff names and grouping

- **Notes**: [matches note, names, grouping, alliance chips](notes/matches-implementation.md#feature-1-names-grouping-alliance-chips);
  formats and the corrected 4-alliance routing in
  [double-elimination rounds](notes/matches-implementation.md#double-elimination-rounds).
- **Backend**: store `playoff_type`; the naming rules above, with the playoff type taken
  from the event when a match is serialised ([m9](reviews/review-code.md#m9-match_name-cannot-produce-the-new-names-from-the-match-key-alone-minor));
  chips including division chips; series order; the site's event status "Playoffs
  Ongoing".
- **API match names** (owner choice 13, recommended: the API keeps today's values): the
  site's names go to the site's files and to added API fields (name, `playoff_round`,
  `bracket`); the public API's `match_name` keeps today's `get_match_name` output and its
  `status_str` keeps "Elims Ongoing". That keeps two naming rules, both owned by the backend:
  the site's names and the API's match names. The API page's dated "What changes" list
  records the added fields and the filled alliance field. Under the other option the API
  takes the site's values on a date announced there.
- **Frontend**: render names and round headings; phone match row for every match table
  under 768 px (owner choice 11; its reference drawing is
  [mockups/matches/mock.css](mockups/matches/mock.css)); tab rename with `#elim-matches`
  kept; match page round line and playoff arrows; browser tab title; "Playoffs Only"; the
  win prediction mark if owner choice 12 adds it.
- **Public values that change**: under owner choice 13's recommended option, only
  `record.elim.alliance`, from null to TBA's alliance name (or the alliance's number from
  list position where TBA gives no name), plus added fields. Level, set and match number
  never change.

### 13. The # column

- **Note**: [icons note, section 6](notes/icons-implementation.md#6-the--column-to-build).
- **Frontend only**: position from the sorted, filtered rows before paging and before the
  search box; competition ranking on the displayed value; CSV with `#` first in sort order;
  a prop on the shared table, on for six tables. The event Insights table's width follows
  owner choice 14.

### 14. Team colours on the bubble chart

**Dropped by the owner on Thu 12-10. Nothing in this section is built:** no FRC Colors
fetch, no stored colors, no credit line. With Show team icons cleared the charts draw
today's light blue dots.

- **Note**: [icons note, section 4](notes/icons-implementation.md#4-frc-colors-what-was-measured).
- **Backend**: daily fetch of `?all` in the same scheduled step as avatars; keep the
  previous colours unless the answer parses, has at least 2,000 teams, and every colour is
  `#rrggbb` ([F14](reviews/review-outside.md#f14-minor-frc-colors-no-fail-closed-rule-and-the-values-reach-svg-unchecked)).
  The repository is now `jonahsnider/frc-colors.com`.
- **Frontend**: fill, ring, dark edge, near-white swap; credit line.
- **Depends on**: items 5 and 6; owner choice 15.

### 15. Win-loss records at offseason events

- **Notes**: [matches note, EPA Change, offseason bullet](notes/matches-implementation.md#feature-3-epa-change);
  [home note, data the design needs](notes/home-implementation.md#data-the-design-needs-and-whether-the-mirror-holds-it).
- **Backend**: `wins.py` counts offseason matches for the team event's own record and the
  figures computed from it (Ranking Score, RPs), keeping the season record without them.
  The test that asserts 0-0-0 today changes to assert the real record, checked against
  TBA's recorded rankings
  ([rankings-20261208T012324.json](evidence/tba-2026isios/rankings-20261208T012324.json),
  01:23 Tue 12-08, 36 teams; the spec's picture was filled from TBA at 00:50, which was not
  recorded). If owner choice 16 includes ranks, find why the mirror's ranks at 2026isios
  differed from TBA's and fix it here.
- **Frontend**: the Record line in the team page's offseason block.

### 16. Pages read only static files

> **Owner's decision, Thu 12-10.** Pages read only static files served by Cloudflare; the
> fallback is removed everywhere except the filtered Noteworthy and Upcoming Matches
> boards, which keep working unchanged; guards keep the fallback from coming back, with a
> test-enforced cap of two exceptions; the manifest is split by change rate; the public
> API is untouched. Later the same evening: "let's move the static files to cloudflare and
> ensure we do not have workers running on requests"; the Google server stays for rebuilds
> and the API; "This may need some design to get right". Where the text below or
> [silent degradation](notes/silent-degradation.md) disagrees, this block wins.

- **Evidence**: [page-requests](evidence/page-requests/) holds the capture of 20 live pages
  (Thu 12-10 22:46 PT), the script that took it and the script that probes each request's
  cache headers. Notes: [silent degradation](notes/silent-degradation.md#how-the-past-year-files-went-missing);
  [code review M2 and M3](reviews/review-code.md#m2-item-16-the-cause-is-confirmed-but-the-scope-is-larger-and-the-frontend-must-change-material).
- **The tenet in the instructions**: add the rule to the repository's `CLAUDE.md` and to
  `frontend/CLAUDE.md`, with the two exceptions named and a pointer to the guards.
- **Fallback removal (frontend)**:
  - `query()` in `frontend/src/api/storage.tsx` loses its `checkBucket` flag and its
    `BACKEND_URL` branch: it reads the bucket or returns a typed "missing" result that pages
    show as the status line. The unversioned `?t=` URL branch of `resolveBucketUrl` goes.
  - `getYearEvents` and `getNoteworthyMatches` (no filter) read the bucket for every year.
  - `getYearTeamYears(year, 100)` is called for the current year only; past and trailing
    years read `team_years/{year}` directly.
  - `getMatch` returns "not found" when the match is absent from the event file.
  - `getTeamYears` (`/team/{n}/years`, never bucket-backed) is unused by any page; delete it.
  - The two exceptions live in one module, `frontend/src/api/serverExceptions.ts`, which is
    the only importer of `BACKEND_URL` besides the API page. They
    call the server exactly as today (`/noteworthy_matches/{year}?…`, `/upcoming_matches?…`).
- **Files (backend)**: 2017 to 2024 reprocessed (see "Rollout"); render the Noteworthy file
  (and the new record and icon files) in `render_site_blobs` for past and trailing years,
  computed from the in-memory objects, not DuckDB, which would read the previous cycle's
  Parquet. The top-100 file stays current-year only.
- **Static files at Cloudflare, no Worker on a page's requests**:
  - **Today** ([BILLING.md](../../rig/BILLING.md#cloudflare-workers-the-second-meter-and-it-does-scale-with-requests),
    `deploy.sh` `deploy_cf_target`): Worker `statbotics-proxy` on the site and API
    hostnames rewrites Host to Cloud Run; Worker `statbotics-blob-proxy` on the blob
    hostname path-rewrites onto GCS with `cacheEverything`. A Worker runs on cache hits;
    one page view is about 55 runs; paid Workers plan since Sun 2026-09-20.
  - **Site**: `next build` with `output: "export"` and `images: { unoptimized: true }`.
    Seen Thu 12-10 ([static-export](evidence/static-export/)): the export succeeds with
    `NODE_ENV=production` (it fails under `NODE_ENV=development`, which is what the agent
    container's shell sets, with "invariant expected app router to be mounted"); output
    8.6 MB, 19 HTML files including `event/[event_id].html`, `match/[match_id].html`,
    `team/[team].html`, `team/[team]/[year].html`; served by a plain file server with four
    rewrites, `/`, `/teams?year=2026`, `/event/2026cancmp`, `/team/6238`,
    `/team/6238/2026` and `/match/2026cancmp_qm10` rendered their data. The Dockerfile's
    "next export fails upstream" is therefore out of date for this code, cause not traced.
  - **Site hosting** (believed, from Cloudflare's documentation, not seen on this account):
    Cloudflare Pages, or Workers static assets, serves the export on the site's hostname;
    static asset requests do not run or bill a Worker; four rewrites (status 200) map
    `/event/*`, `/match/*`, `/team/*` and `/team/*/*` to their files. The builder's first
    step is a calibration run on the real account with the export under a throwaway
    hostname: the rewrites, clean URLs for `teams.html`, a 404 page, and the Workers
    invocation count staying flat over 200 requests (the method BILLING.md used).
  - **Prepared files** (believed likewise): an R2 bucket with the blob hostname as its
    custom domain, a cache rule making every path on that hostname eligible (the files have
    no extension), object `Cache-Control` as today (`immutable` for versioned files, 60 s
    for the index), and a CORS policy for the site's origins. Calibration run: 200 requests
    for one object, `cf-cache-status: HIT`, no Worker invocations, and the R2 read count.
  - **Pipeline**: `backend/src/google/storage.py` and `year_epoch.py` publish site-read
    objects (`manifest.json`, `v2/…`, `hist/…`, the manifest's part files) through an
    S3-compatible client to R2; DEPLOY.md's porting notes already list the five call sites.
    The pipeline's own state stays in GCS: `tba-cache/`, `state/`, `backups/`, `trailing/`,
    snapshots and the Parquet files the API's DuckDB loads. The publish order keeps today's
    rule: objects first, the index last. The fake for R2 in tests is the existing fake
    bucket behind the same storage interface; what is seen and what is believed about R2
    (consistency after write, overwrite of the index, `Cache-Control` handling) is marked
    in it after the calibration run.
  - **One-time copy**: `hist/` and the current `v2/` objects are copied from GCS to R2
    before the cutover; sizes and counts not measured.
  - **Cutover**: (1) R2 filled and written by the pipeline alongside GCS, (2) site export
    live on a second hostname and checked by the ship check, (3) the blob hostname moves
    to R2 and the site hostname to the hosted export, Workers removed from those two
    routes, (4) the frontend Cloud Run services and the GCS copies of site-read objects
    removed. Each step is reversible until (4).
  - **`make ship`** builds the export and uploads it; it no longer builds or rolls a
    frontend service per mirror domain. The backend's `BACKEND_URL` self-trigger stays.
  - **Removed**: the event page's `/ping/event/{id}` call; `statbotics-blob-proxy`; the
    site route of `statbotics-proxy` (its API route stays).
  - **Legacy zone** (iterativerefinement.com, the other Cloudflare account): its redirect
    and API Workers stay; its blob Worker proxies the new blob hostname instead of GCS.
  - **Operator steps**: the PRIMARY Cloudflare token gains the permission to manage hosted
    sites (it answers "Authentication error" for Pages today, and succeeds for R2 and
    Workers); an R2 access key for the pipeline, stored as a secret under a new name.
  - **Visitor location (item 4)**: no Worker may supply it. Believed: a response-header
    transform rule can add the visitor's latitude and longitude to a response on the site's
    hostname. Calibration run in the build; without it item 4 has no "nearest".
  - All Cloudflare settings are kept as code beside `deploy.sh`, not set by hand.
- **Manifest split**:
  - Measured Thu 12-10: 9,252 entries, 441 KB, 128 KB gzip; 4,691 are `team/{num}` and
    3,803 `team/{num}/2026`. Without them: 727 entries, 42 KB, 10.8 KB gzip (340 are
    `event/2026…`, 224 `event/2027…`, 150 Parquet files).
  - Design: `manifest.json` keeps the small part and stays the commit point of a cycle.
    Per-team entries move to part files split by team-number range, each versioned and
    named in `manifest.json`, read only by team pages. Part sizes and the split are to be
    measured against in-season data in the build; the Parquet entries can move out too.
- **Guards**:
  - Lint or test: `BACKEND_URL` is imported only by the exceptions module and the API
    page; the exceptions module exports exactly two functions.
  - The frontend has no browser harness (see "Tests"), so the guard is at the data layer:
    every fetcher in `frontend/src/api/`, in import-free form, runs under `node --test`
    with a fake `fetch` that serves fixture files for the bucket origin and throws on any
    other. A second test fails if `fetch(` appears in site code outside `src/api/`, the
    TBA photo helper and the simulation worker's schedule download.
  - **Declared list**: one shared file beside `year_from_path_vectors.json` listing, per kind
    of year, every prepared file each kind of page reads. Backend tests run a current-year
    cycle, a trailing cycle, a past-year publish and a window close on a small fixed year
    against `fake_gcs.py`, then resolve every listed path through the manifest and epoch
    rule. The fetcher tests build their fixtures from the same list.
  - **Check at the end of `make ship`**: a browser opens one page of each kind for the
    current, trailing and three past years and fails on any request to the API hostname
    (the two exceptions are not exercised), and on a rise in the Workers invocation count
    of the site or blob routes across the run. It reports; it does not roll back.
- **Order**: reprocess 2017 to 2024 and ship the files first; remove the fallback in the
  next ship.

### 17. Knowing when the data is wrong

- **Note**: [silent degradation, what to change](notes/silent-degradation.md#what-to-change),
  of which C2, C3 and C5 remain; C1 and C6 moved to item 16 as guards and C4 is dropped.
  - **Rollover rehearsal**: `CURR_YEAR` becomes a setting the tests control in both code
    bases; the list, invariant and "default events list" tests run at three dates.
  - **Invariants**: pure functions over the in-memory objects at the end of each cycle;
    `/info` `INVARIANTS`; `HEALTH FAIL invariant …`. The record invariant now agrees with
    item 15.
  - **Email alert** (owner choice 17): one log-based Cloud Monitoring policy and one
    email channel, kept as code beside `deploy.sh`.

## Shared pieces

- **Phone match row.** Defined in the spec, item 12; reference drawing
  [mockups/matches/mock.css](mockups/matches/mock.css). One component, used by every match
  table on a phone (owner choice 11), home event cards at every width (item 4) and Records
  match boards (item 10, with a value column and a group heading per record).
- **Win prediction cell colour.** Unchanged rule ([matches note](notes/matches-implementation.md#win-prediction-cell-colour)):
  Team perspective green when the team's alliance won; everywhere else green when the
  predicted winner won; ties red; white before play.
- **Help slot in title lines.** Every table title bar and first heading has a right-end
  slot for the help button; new pages (home, Records) leave the same slot.
- **Blog anchors.** `id`s on blog headings, listed in [help-content.md, link targets](notes/help-content.md#link-targets).
- **Season-dependent labels.** Bonus RP names per year, Unitless against Normalized EPA by
  season, sections hidden before 2016; used by help panels, EPA leaders and table columns.

## Prepared files

New families, and the rules every prepared file must satisfy
([code review M5](reviews/review-code.md#m5-the-new-prepared-file-families-are-not-in-the-year-from-path-grammar-material),
[M6](reviews/review-code.md#m6-icon-delivery-does-not-fit-the-bucket-and-past-year-sprites-have-no-producer-material)):

| Family | Year from path | Registered in the manifest | Past years | Rewritten |
|---|---|---|---|---|
| Home page file | Current year only; fixed key | No; fixed key, 60 s cache | None | Each cycle that changed something |
| `avatars/{year}` index and season sprite | Yes | Yes (sprite as `image/webp`, no legacy copy) | `hist/{e}/` at reprocess | At most daily |
| `avatars/event/{key}` index and event sprite | Year from the event key | Yes | `hist/{e}/` at reprocess | When roster or an avatar changes |
| `avatars/{year}/{team}.webp` | Not resolved through the manifest | No; fixed names, week cache | Written at reprocess | When the avatar changes |
| `records/{year}`, `records_holders/{year}` | Yes | Yes | `hist/{e}/` at reprocess | Each cycle with new results |
| `records/all` | None: always live | Yes | Never under `hist/` | Each cycle with current-year results |
| `team_years/{year}.limit=100.metric=epa`, `noteworthy_matches/{year}` | Yes (existing) | Yes | `hist/{e}/` at reprocess | As today for live years |

- Add every new family to the year-from-path grammar in both copies
  (`backend/src/google/year_path.py`, `frontend/src/api/yearFromPath.ts`) and to
  `tests/data/year_from_path_vectors.json`. Outside the grammar a path is yearless: the
  frontend resolves it under the global epoch (past years on their own epoch would 404),
  `publish_past_year` and window close never remove its manifest entry (the `2026mmr` trap),
  and `stamp_trailing_bootstrap` never prunes it.
- Every versioned file a page reads must be in `manifest.blobs`, or daily garbage
  collection deletes it after 48 hours.
- Add the new families to `render_site_blobs` for trailing and past years.

## Rollout

The past-year reprocess is an owner-visible cost; the spec lists it in "What this round
adds to run" ([code review M3](reviews/review-code.md#m3-reprocessing-every-past-year-once-is-unplanned-and-unpriced-material-lens-9-operator-cost),
[outside review F8](reviews/review-outside.md#f8-material-new-operator-steps-and-moving-parts-are-not-put-to-the-owner)).

1. `make ship`.
2. `make reprocess-curr-year`, so new event fields (time zone, playoff type, FIRST code,
   webcasts, city) reach events whose etags have not moved; the trailing year too while its
   window is open.
3. `make reprocess-year YEAR=…` for every year from 2002 to 2025 (about 24 runs). Each run
   pauses the hourly update, daily garbage collection, the TBA sweep and team refresh
   (`pause-cron` in the [Makefile](../../rig/deploy/Makefile)), holds the pipeline lock so a
   read-triggered ping answers busy, and chains a current-year re-render; avoid event days.
   Recorded length: one production run on Tue 2026-07-21 took about 5 min 9 s for the year
   (3 min 0 s of it a cold TBA fetch) plus the chained render
   ([RIG.md, measured production timings](../../rig/RIG.md)); chained current-year renders
   took 85 to 89 s each on Tue 12-08 ([silent degradation](notes/silent-degradation.md#30-s-versus-18-s)).
   Per-year lengths, and the request count of the 2017 to 2024 runs, are not measured;
   record them during the rollout. 2017 to 2024 have no TBA cache
   archive and need `REFRESH_TBA=1`, which fetches those years from TBA again. Each run
   advances that year's epoch and writes the icon sprites, record files, top-100 and
   Noteworthy files, alliance lists, chips, names and offseason records.
4. Before step 3: check that DuckDB's cross-year reads (`read_parquet('…/*/matches.parquet')`
   in `db_duckdb/main.py`) accept Parquet files of two schemas; if not, set
   `union_by_name=true` in `_source`. Believed needed: new columns on `Match`, `Event`,
   `Team` and `TeamYear` change the schema.
5. After step 3: recompute `records/all`.

## New entities and identifiers

The owner's table is in the spec, "New entities and identifiers". Builder detail:

| Name | Form | Created by | Read by |
|---|---|---|---|
| `/docs/api`; `/apikey` → `/docs/api` | Page; permanent redirect in `next.config.js` | Frontend | Users, app authors |
| `/records`, `/records/<board>` (18 slugs in the spec) | Pages | Frontend | Users |
| `year` (number or `all`), `week`, `country`, `state`, `district`, `playoff`, `side`, `part` | Query string on board pages | Frontend | Records page |
| `#playoff-matches`, `#elim-matches` alias | Tab hash | Frontend | Event page |
| `district=norcal`, `district=socal` | Query values | Frontend, public API | Teams, Events, Matches pages; API clients |
| Event `timezone`, `playoff_type`, `first_event_code`, dated YouTube webcasts, `city` | Stored from TBA | Backend ingest | Items 4, 9, 11, 12 |
| Event alliance list (TBA name, picks, backup, position) | Stored | Backend | Alliances tab, chips |
| Match `red_alliance`, `blue_alliance`, `playoff_round`, `bracket` | Stored on playoff matches | Backend | Every match table |
| `win_event` per alliance; Round 1 predicted scores and win chance | Event file | Backend | Alliances and Playoff Matches tabs |
| `TeamEvent.elim_alliance`, `is_captain` | Existing, filled once the key bug is fixed | Backend | API clients |
| `TeamEvent.epa_pre_elim` | Existing, corrected | Backend | Alliances tab |
| Team `city`, `postal_code`; half on team, team-year, event; half rank | Stored from 2026 | Backend | Filters, rank card, API |
| Offseason team-event record, Ranking Score, RPs | Existing fields, now filled | Backend | Event and team pages |
| Prepared files | See "Prepared files" | Backend | Pages |
| Followed events; home filters; Show team icons | Guarded `localStorage` | Frontend | Home page, bubble charts |
| Shared prepared-file list | Test data file, both suites | Item 16 | Tests |

## Assumptions about outside systems

For each system: what was observed and when (Pacific), what is believed and from what, what
stands in for it in tests, and which real responses keep that stand-in true. Tests reach
nothing outside the container.

The designers' and reviewers' raw responses are in scratch folders that will be cleared:
`/tmp/claude-1000/s/692560288724/scratchpad/design/` (icons `tba/<year>/`, matches
`extract.py`), `…/scratchpad/review-outside/` (`tba/`, `tbaweb/`, `first/`, `frccolors/`)
and `…/scratchpad/chk.py`. The responses listed under "Record" below must be captured into
the repository as fixtures during the build, with their fetch date: TBA answers under
`backend/tests/data/tba/`, frontend fixtures beside the frontend tests. Where a scratch copy
is gone, fetch again and record the new date. The first fixture is already in the repo:
[evidence/tba-2026isios/](evidence/tba-2026isios/).

### The Blue Alliance (backend ingest)

- **Observed**:
  - `timezone` on every event of 2026 (361) and 2027 (227); `playoff_type` counts for 2026
    (318 type 10, 16 type 11, 3 type 9, …), Tue 12-08 00:25 to 00:50.
  - Alliances answer `null` with `max-age=61` during qualifications: 2026isios at 00:35
    Tue 12-08 (`alliances-20261208T003558.json`).
  - **A partial alliance list is published during selection, but it was not seen to keep
    up pick by pick** (one captain from 01:16 to 02:11, then all eight complete alliances
    with the 16-match playoff schedule at 02:11; first playoff result 03:16; one offseason
    event, so believed and not seen for official events). At 01:16 Tue 12-08, with
    alliance selection under way and no playoff match in the data, the answer was one
    alliance holding only its captain: `[{"picks":["frc1690"],"declines":[]}]`
    (`alliances-20261208T011601.json`). The partial answer has no `name`, `status` or
    `backup`. The match recordings from 00:35 to 01:11 (`matches-simple-20261208T003558`
    to `…T011101.json`) hold the 54 qualification matches only, the last one still unscored
    at 01:11.
  - Rankings at 01:23 Tue 12-08, 36 teams with record, `sort_orders` and `extra_stats`
    (`rankings-20261208T012324.json`): the recorded source for item 15.
  - After an event: `picks`, `declines`, `backup`, `name`, `status` (2026cancmp). Division
    alliance names in bracket order (2026cmptx, 2026micmp, 2026necmp); Einstein lists a
    fourth robot.
  - 4-alliance routing set 3 W1vW2, set 4 L1vL2, set 5 L3vW4 (2026micmp, 2026orwv, Tue 12-08).
  - Division-alliance events have no qualification matches (2026cmptx, 2026micmp, 2026necmp).
  - `/event/{key}/team_media` carries base64 avatars (2026cascmp, 182 items, 59 avatars,
    Tue 12-08); avatars are 40 x 40 PNG (497 checked); 65 of 65 2027 avatars identical to
    2026 (Tue 12-08).
  - A played match can carry `actual_time` and score -1 for hours (2026isios qm41, played
    Mon 12-07 10:43 PM, still -1 at Tue 12-08 00:26).
  - `predicted_time` moved later as an event ran late (2026isios qm47, once).
  - `first_event_code`: every 2026 regional, district and championship event; 108 of 134
    offseason events; differs from the key for Einstein divisions and some offseason events.
  - YouTube webcasts are dated for 296 of 306 2026 events with one; 770 of 772 entries are
    single video ids.
  - Rankings give record and ranking score for offseason events (2026isios); `sort_orders`
    and `dq` on 2026cancmp.
  - `/teams/simple` omits `postal_code`; full team records carry it. 2026 and 2027
    California district team lists (296 and 301 teams).
  - Placeholder teams 9991 to 9999 in 2026txmca playoff records.
- **Believed**:
  - The finished list before the first playoff match: eight (or four) alliances, with
    `name` ("Alliance N") and `status` arriving at some point; not observed, and whether TBA
    marks the list complete is not known, so the backend's `complete` flag counts
    alliances and teams.
  - Whether division alliances are posted one by one (not observed).
  - ETags are not content fingerprints for media (recorded for other paths in
    `backend/CLAUDE.md`).
  - Avatars start in 2018 (5 teams spot-checked).
  - FIRST calls finals 4 to 6 "overtime" (a TBA code comment).
  - `dq_team_keys` filled for every event (three matches checked).
- **Stand-in**: today TBA is faked per test (`monkeypatch` of `get_*_tba`, a fake session in
  `test_tba_fetch.py`). This round adds one fake that replays recorded answers by path, and
  marks each behaviour it serves as observed or believed. The partial list is replayed from
  the recording; the finished-list answer is synthesised and marked believed.
- **Record**: 2026isios matches, alliances and rankings (in the repo), and its alliances
  and rankings again after the event (fetch now; the finished list was not recorded); 2026cancmp event, matches, alliances and rankings; alliances and
  simple matches for 2026cmptx, 2026micmp, 2026necmp, 2026orwv, 2022cmptx, 2019casj, 2015casj,
  2026cc and 2026nhmm; `/events/2026` and `/events/2027` full records;
  `/event/2026cascmp/team_media` and per-team media for 4414 (white avatar) and 2659 (none);
  `/district/2026ca/teams`, `/district/2027ca/teams`, `/district/2026ca/events/simple` and the
  two championship team key lists; 2026txmca playoff matches.

### The Blue Alliance (from the browser)

- The browser's alliances call (with the TBA key bundled in the frontend) goes in item 1.
  The per-team media calls for team photos stay; this round does not reuse them for icons.
  No new browser call to TBA.

### The mirror's own API (calibration data for tests)

- **Record**: the 2026cancmp event file (EPA before and after each match), matches
  2026cancmp_qm25 and _sf4m1; every 2023cmptx playoff match with its stored win probability
  (the 2023 capped-scoring case, sf6m1 stored 0.361); `/v3/events?year=2026` (340 events,
  for the Sat 03-21 grouping 38/239/63); the busy-week reconstruction of Sat 2026-03-21
  (home note); the 2026 records inputs needed for board checks, reduced to a fixture with
  known answers. The full-season board figures (win streaks 3467, 118, 4414; expectation
  leaders 5584, 4795) are a one-off calibration for the builder, not suite tests.

### FIRST

- **Observed** (Tue 12-08): event pages at `frc-events.firstinspires.org/{year}/{code}`
  answer 200 for known codes and **404** for unknown ones (OMB, AZRL, zzzzqq, cc, arc,
  wavan); team pages answer 200 from 2015 and 302 to a search page for 2002 to 2014; the
  California rule document (Rev. Wed 2025-02-05) exists, no later edition found.
- **Believed**: the California rule is unchanged for 2027; FIRST's brand rules restrict its
  logo; the FRC Events API has a season avatar list (needs credentials).
- **Stand-in**: none. FIRST is linked, never fetched; tests check link construction only.
- **Record**: nothing; the observations stay in the matches note.

### FRC Colors

- **Observed** (Mon 12-07 and Tue 12-08): `GET /v1/team?all` returns 3,206 teams in
  329,287 bytes, no cache or rate-limit headers; 77% of 2026 teams covered; the repository is
  `jonahsnider/frc-colors.com`, Apache-2.0, pushed Mon 12-07, no terms for the data.
- **Believed**: unverified colours are extracted from avatars (README).
- **Stand-in**: a fake serving the recorded answer, plus synthesised empty, reshaped and
  malformed answers marked as synthesised.
- **Record**: the `?all` answer.

### Census tables

- **Observed**: the 2020 ZCTA-to-county and place-by-county files place every 2026 and 2027
  California district team but three; no ZCTA used straddles the line.
- **Stand-in**: none needed; the derived California table is committed code data with its
  source and vintage, and tests use it.
- **Record**: the California rows of both files, for rebuilding the table.

### YouTube, Twitch and GameDay

- **Observed** (Tue 12-08): 15 of 16 sampled last-day 2026 YouTube recordings public; GameDay
  `/gameday/{key}` redirects to its layout URL.
- **Believed**: Twitch deletes past broadcasts after 7 to 60 days.
- **Stand-in**: none; links only, never fetched.

### Google Cloud Monitoring (item 17)

- **Observed**: no alert policy or channel exists (Tue 12-08 00:55).
- **Believed**: one log-based policy fits the free tier.
- **Stand-in**: none in the suite; the policies are code. A calibration run once after
  creating them: write one `HEALTH FAIL` line in production and see the email arrive.

## Tests

The frontend has no component or browser test harness today: its suite is
`node --test tests/*.mjs` over import-free, erasable TypeScript modules, with no jsdom,
Testing Library or Playwright runner ([code review M8](reviews/review-code.md#m8-the-test-plan-assumes-a-test-harness-the-frontend-does-not-have-material)).
So every behaviour below that can be a pure function moves into an import-free module and is
tested there. Rendering behaviours (a panel opening and closing with focus return, image
markers drawing, no sideways scroll at 390 pixels) are not in the suite; the builder checks
them once in a browser while building. Adding a component harness would be a new dependency
and CI step, an owner decision not proposed here. No test reaches TBA, FIRST, FRC Colors or
the live mirror.

| Item | Lowest level that shows the behaviour |
|---|---|
| 1 | Backend: alliance reader and merge over recorded answers (numbered, division, backup, 2026isios `null`, and the 2026isios partial list of 01:16, which is stored, takes chip text from list position and leaves `complete` false); `epa_pre_elim` equals the EPA before the first playoff match (5940: 216.0); Win Event enumeration over fixed predictions (2026cancmp A1 99.8%) and the 4-alliance and type 9 brackets; predictions from `predict_match` reproduce the stored 2023cmptx values; the partial-cycle and gate rules over recorded etag sequences. Frontend: tab visibility by moment, including no-playoff and no-match events (2026catstd) |
| 2 | Frontend: the redirect list contains `/apikey` → `/docs/api`, permanent; the page module has no fetch |
| 3 | Frontend: section selection by year and kind of season; every panel link target is a declared blog anchor |
| 4 | Frontend: state from date and events (Sun 2027-02-21 preseason, Mon 2027-02-22 in season); being played with time zones (2026isios in Asia/Jerusalem); "result not in yet" over the recorded 2026isios matches. Backend: home page file built from fixed in-memory objects (the week 3 fixture) |
| 5 | Backend: fallback year, B-team mapping, white-avatar detection, validation and sprite cells over recorded media answers; sprites registered in the manifest survive garbage collection in the fake bucket. Frontend: sprite cell position |
| 6 | Frontend: standout selection over recorded 2026 team data (limits 150 and 40) |
| 7 | Backend: placement over the recorded 2026 and 2027 team lists: 121 of 122 roster teams by rule plus the alias, mirror totals 141 and 150; public API filters accept `norcal` and `socal`. Frontend: the filter case and the empty-state rule |
| 8 | Frontend: EPA Change from `epa` and `post_epa` over the recorded event file, including the dash cases |
| 9 | Frontend: link set for the five mockup cases, team FIRST link cut at 2015 |
| 10 | Backend: each board function over a reduced fixture with known answers (disqualification rule, ties excluded from losing scores, top-quarter limit, streaks across events); the three new noteworthy keys on a DuckDB fixture. Frontend: narrowing a ranked board by region keeps order |
| 11 | Frontend: grouping, order and counts over the recorded 2026 events list at Sat 03-21 (38, 239, 63), and Ongoing by event time zone on an evening of a last day |
| 12 | Backend: one table of (year, playoff type, level, set, match) to name, round and half over the recorded events; chip text including the letter-extension rule |
| 13 | Frontend: position with competition ranking across pages, unaffected by search; CSV order |
| 14 | Backend: colour validation and keep-previous rule. Frontend: colour pair to fill, ring and swap |
| 15 | Backend: offseason record, Ranking Score and RPs from the recorded 2026isios matches, compared with its recorded rankings; season record unchanged |
| 16 | Backend: a past-year publish against the fake bucket writes every listed file and resolves each through the manifest and epoch rule. Frontend: fetcher tests against a fake bucket built from the declared list, failing on any other origin; the import guard and the cap of two exceptions |
| 17 | The declared-list tests above at three controlled dates; each invariant function over fixed objects |

## Not known, bearing on no owner decision

Moved from the spec. The spec's "What is not known" keeps only what bears on a decision.

- Whether TBA's estimated start times reach the home page a refresh late (seen once).
- Whether a replayed match listed out of order is mislabelled "result not in yet".
- Whether the chart library draws 150 picture markers, hover enlargement and zoom recount
  as the mockups do, and whether drag-to-zoom works under a finger.
- Whether the Records boards' predictions match what the site showed live; predictions are
  recomputed when results change.
- Whether 2027 avatars stay identical to 2026's for most teams (65 of 65 checked were).
- How long Twitch keeps recordings (believed 7 to 60 days); whether FIRST calls finals 4 to
  6 "overtime"; whether FIRST's brand rules allow its logo.
- How long 138 Events cards take to draw on a real phone.
- What rewrote 2002 to 2016 under the current epoch on Mon 08-03, and how many readers met a
  slow fallback.
- Whether two alert policies stay in the free tier.
- Whether DuckDB's cross-year reads accept two Parquet schemas during the rollout (see
  "Rollout", step 4).
