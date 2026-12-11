# Code-grounded review: community round 1

Reviewer: adversarial, code-grounded. Checked Tue 2026-12-08 between 00:00 and 00:35 PT
against branch `spec/community-round-1` (`c314639`), the live API
(`api-statbotics.popcornpenguins.com`), the live bucket
(`blobs-statbotics.popcornpenguins.com`) and the live site. All requests were single,
read-only GETs. Scratch files are in `/tmp/claude-1000/s/692560288724/scratchpad/`.

Documents reviewed: [the spec](../../2026-12-07-community-round-1-design.md),
[the implementation overview](../implementation-overview.md) and the six implementer notes.

## Verdict

1. Most claims about the engine and the data are true. EPA Change, the one-third playoff
   weight, the `pre_elim` off-by-one, the alliance-key bug, offseason 0-0-0 and the stuck
   "Ongoing" events all check out against the code and live data.
2. Four material defects would make the builder build the wrong thing. The API page's
   address `/api` cannot be a page in Next.js 13. Item 16's cause and scope are larger
   than stated, and it needs a frontend change. The win formula is wrong for 2023. The
   icon files do not fit the bucket's manifest and garbage collection.
3. The overview also leaves out work the builder would need: reprocessing every past
   year once, the year-from-path grammar, how fresh the live-now file stays, and a test
   harness for the "component tests". Each is fixable with a short addition to the spec.

## Findings

Material findings come first, most serious at the top, then minor ones. Each gives:
what the spec claims, what I checked, what is true, why it matters, and the fix.

### M1. `/api` cannot be a page in this frontend (material)

- **Claim.** The API page lives at `/api`, as a new file `frontend/src/pages/api.tsx`.
  See spec item 2 (lines 213-216), [small-implementation.md](../notes/small-implementation.md)
  lines 49-50, overview item 2 and the "New entities" rows `/api` and `/apikey → /api`.
- **Checked.** `frontend/package.json` pins `next` `^13.5.5`, and 13.5.5 is installed.
  `node_modules/next/dist/lib/is-api-route.js:11-12` reads
  `return value === "/api" || Boolean(value?.startsWith("/api/"))`.
- **True.** Next.js treats the path `/api` as an API route, not a page. A React component
  in `pages/api.tsx` would be called as a request handler, not rendered. The note's
  "believed; not run" covers the redirect only, not this.
- **Why it matters.** Item 2 cannot ship at the address the spec promises. The
  `/apikey` redirect, the navbar link, the phone menu, the blog "REST" link and the
  Python manual note all point at it.
- **Fix.** Choose another page path, such as `/docs/api` beside `/docs/rest` and
  `/docs/python`, and redirect `/apikey` there. Alternatively, keep `/api` as the
  public address through a `rewrites()` entry to a page at another path, and verify it
  in a production build before relying on it. Update the "New entities" table to match.

### M2. Item 16: the cause is confirmed, but the scope is larger and the frontend must change (material)

- **Claim.** Spec item 16 (lines 1298-1318) and overview item 16 say the cause is not
  proven, the likely cause is that the mirror writes the two files for the current
  season only, the "Frontend: none" line holds, and the 2025 Teams page takes about 30
  seconds.
- **Checked.**
  - `backend/src/google/storage.py:279-430`. `write_objs` renders
    `team_years/{year}.limit=100.metric=epa` (306-311) and `noteworthy_matches/{year}`
    (400-409) with `year = CURR_YEAR` only.
  - `storage.py:533-609`. `render_site_blobs` is used by both the past-year path
    (`year_epoch.publish_past_year`, called from `data/main.py:199`) and the trailing
    path (`trailing_publish.py:49`). It renders only `team_years/{y}`, `events/{y}`,
    `event/*` and `team/*/{y}`.
  - The bucket and the manifest (`hist_epoch` 2, `hist_epochs` 2009-2016 = 3,
    `trailing_year` 2026).
  - `frontend/src/api/matches.tsx:39`.
  - A browser load of `/teams?year=2025`.
- **True.**
  1. **The hypothesis holds.** Neither publish path for a non-current year renders
     either file.
  2. **The missing data is much larger.** Whole seasons are missing under the current
     epoch, not just two files. `hist/2/events/{y}` and `hist/2/team_years/{y}` answer
     404 for 2017, 2018, 2019, 2020, 2022, 2023 and 2024, and so does
     `hist/2/event/2019casj`. They exist only under `hist/1`. 2002, 2008 and 2025 answer
     200 under `hist/2`. This is the "global bump invalidates every year; the sweep does
     not refill the new epoch" case in `backend/CLAUDE.md` ("Past-year pages"). Every
     Teams, Events, event and team page for 2017 to 2024 is served by the site API
     today. The spec attributes the 2019 and 2024 404s to the top-100 file only.
  3. **The frontend never reads a past year's noteworthy file from the bucket.**
     `getNoteworthyMatches` calls `query(storageKey, suffix, live, …)`, and the third
     argument is `checkBucket`. For a past year it goes straight to the API, so
     publishing `noteworthy_matches/2025` changes nothing until this line changes.
     "Frontend: none" is wrong.
  4. **The 30-second figure did not reproduce.** The live 2025 Teams page made these
     requests:

     | Request | Started (ms after load) | Answer | Took (ms) |
     |---|---|---|---|
     | `hist/2/team_years/2025.limit=100.metric=epa` | 1,035 | 404 | 144 |
     | API `team_years/2025?limit=100` | 1,180 | 200 | 283 |
     | `hist/2/team_years/2025` (all teams) | 1,614 | 200 | 190 |

     That is about 1.8 s in all. Two more curl requests to the limit-100 endpoint for
     2019 and 2015 took 0.86 s and 0.54 s. The 3.8 MB, 29.5 s request in
     [small-implementation.md](../notes/small-implementation.md) lines 229-233 is the
     unlimited `/v3/site/team_years/2025`, which the page does not request while the
     full hist file exists. The 30 s was most likely a cold backend.
  5. **Publishing changes the whole year at once.** Adding paths to
     `render_site_blobs` makes `publish_past_year` see "missing" paths. That is an
     `advanced` outcome: the whole year is rewritten under `e + 1`
     (`year_epoch.py:94-99`). The daily sweep reprocesses a year only when TBA returns
     200 (`backend/CLAUDE.md`), so the new files appear only after someone runs
     `make reprocess-year` for each year. See M3.
  6. **The noteworthy file would lag a cycle.** `get_noteworthy_matches` queries DuckDB
     over the published Parquet, read through the manifest (`db_duckdb/main.py:36-100`).
     Inside `render_site_blobs` or `write_objs` it would read the previous cycle's
     Parquet, because the new Parquet is folded into the same manifest write afterwards
     (`storage.py:432-438`, `trailing_publish.py:50-56`). The current-year noteworthy
     file lags one cycle today for the same reason.
- **Why it matters.** The owner is told item 16 is about two files and 30 seconds.
  Really it is about whole past seasons served from the API, a one-line frontend change
  and an operator step. The builder would publish noteworthy files that no page reads.
- **Fix.** In spec item 16:
  - replace "The cause is not proven" with the confirmed cause;
  - add "2017 to 2024 have no prepared files under the current epoch";
  - replace the 30-second figure with the measured 1.8 s, or drop the speed claim.

  In overview item 16:
  - add the frontend change (`checkBucket` true for past years in `api/matches.tsx`);
  - add "rendered in `render_site_blobs`, computed from the in-memory objects, not
    DuckDB";
  - add "needs a one-time reprocess of every past year" (M3).

### M3. Reprocessing every past year once is unplanned and unpriced (material; lens 9 operator cost)

- **Claim.** Several items deliver new stored fields or files: items 7, 9, 12, 15 and 16,
  and item 5 for past-year sprites. Matches Risks says "New fields … reach past years
  only when each year is reprocessed", and overview item 12 says the same. No item,
  rollout step or cost names the reprocess. Item 15 says "Depends on: nothing".
- **Checked.** `backend/CLAUDE.md` ("Past-year pages") and the deploy
  [Makefile](../../../rig/deploy/Makefile) targets `reprocess-year` (line 250, one year,
  pauses cron, chains a current-year re-render) and `tba-sweep` (one round-robin year,
  only when TBA changed).
- **True.** Nothing reprocesses all past years automatically.
  - Until each of 2002 to 2025 is run with `make reprocess-year`, past seasons show the
    old match names wherever `match_name` is read.
  - They also show no alliance chips, no playoff type, no FIRST code or Webcast list,
    no offseason records (item 15), no top-100 or noteworthy files (item 16), and none
    of the 2017-2024 blobs (M2).
  - Every run advances that year's epoch, so it rewrites thousands of objects.
  - **Believed, not checked:** adding columns to `Match`, `Event`, `Team` and
    `TeamYear` changes the Parquet schema. Cross-year globs such as
    `read_parquet('…/*/matches.parquet')` (`db_duckdb/main.py:105`) then read files of
    two schemas until every year is rewritten. Nothing in `src/db_duckdb` sets
    `union_by_name`. The planned `team_records/all` query is exactly such a glob.
- **Why it matters.**
  - Items 9, 12 and 15 promise behaviour on old seasons, such as "Twitch 2019", "chips
    from 2010" and offseason records, that will not appear.
  - It is an operator step: about 24 runs, each pausing cron. Lens 9 requires naming it
    as a cost.
  - A schema mismatch could break cross-year API queries mid-rollout.
- **Fix.**
  - Add a rollout section to the overview: deploy, then reprocess 2002 to 2025 (or bump
    `HIST_EPOCH` above `max(hist_epochs)` and reprocess), with the order and the expected
    number of runs.
  - Add a builder check that DuckDB reads mixed-schema Parquet. If it does not, add
    `union_by_name=true` to `_source`.
  - Name the reprocess as an owner-visible cost in the spec.

### M4. The win formula does not reproduce stored 2023 predictions (material)

- **Claim.** Spec item 1 (line 168) says Win Event "plays the whole bracket through with
  the same EPA predictions the site makes for every match". It is offered for every 8-
  and 4-alliance double-elimination bracket, that is 2023 on. The matches note
  (lines 104-112) gives `1/(1+10^(k(R−B)/score_sd))` with R and B "the sums of the three
  teams' EPA", verified on 2026cancmp only.
- **Checked.**
  - `backend/src/models/epa/main.py:138-191`: the score comes from
    `get_score_from_breakdown` after `post_process_breakdown`.
  - `breakdown.py:39-55`: in 2023, top, middle and bottom pieces are capped at 9 each,
    with point changes.
  - `breakdown.py:139-146`: the 2023 score is rebuilt from components.
  - A script, `scratchpad/chk.py`, recomputed `red_win_prob` from the summed `pre_epas`
    for every playoff match of three events:

    | Event | Playoff matches | Largest difference |
    |---|---|---|
    | 2026cancmp | 16 | 0.0001 |
    | 2025cmptx | 16 | 0.0001 |
    | 2023cmptx | 15 | 0.118 |

    The worst 2023 case is `2023cmptx_sf6m1`: the formula gives 24.3%, the site stored
    36.1%.
- **True.** The browser formula matches the engine for 2024 to 2026 but not for 2023. In
  2023 strong alliances hit the piece caps, which is exactly where Win Event matters.
- **Why it matters.**
  - In 2023 Win Event, and the Round 1 predictions before the schedule, would disagree
    with the predictions the same page shows once matches are scheduled.
  - The help text says the site predicts every match the same way.
  - The test in overview item 1 checks 2026 only, so it would not catch this.
- **Fix.** Offer Win Event and the Round 1 predictions from 2024 on. Alternatively, port
  the 2023 rule and add a 2023 vector to the test. Record the check in the matches note.

### M5. The new prepared-file families are not in the year-from-path grammar (material)

- **Claim.** The overview's "New entities" table and "Prepared files" ("all go through
  the manifest like existing versioned blobs") add `team_records/{year}`,
  `records/{year}`, `avatars/{year}` and `avatars/event/{key}`. The icons note
  (line 164) says "Past years: sprites and indexes go under `hist/{e}/…` with the year's
  other blobs".
- **Checked.** `backend/src/google/year_path.py:13-22` and
  `frontend/src/api/yearFromPath.ts`, the shared vectors named in `backend/CLAUDE.md`,
  and the users of `year_from_path`:
  - `trailing_publish._unrendered_year_keys`, used by `stamp_trailing_bootstrap`;
  - `year_epoch._shadowing_keys`;
  - `resolveHistEpoch`.
- **True.** The grammar knows only `event/`, `events/`, `team_years/`,
  `noteworthy_matches/`, `parquet/` and `team/{n}/{y}`. A path outside it is treated as
  having no year. That causes three failures:
  - In the frontend it resolves under the global epoch, so a past year on its own epoch
    (2009 to 2016 are at 3 today) would 404.
  - `publish_past_year` and window close never remove its `manifest.blobs` entry, so a
    frozen current-year copy outranks the hist copy forever. That is the `2026mmr` trap
    recorded in `backend/CLAUDE.md`.
  - `stamp_trailing_bootstrap` never prunes it.
- **Why it matters.** Past-season Records and icons would silently serve stale or
  missing files.
- **Fix.** Add these families to the grammar in both copies and to
  `tests/data/year_from_path_vectors.json`. Add them to `render_site_blobs` for the
  trailing and past years. List this in the overview under "Prepared files".

### M6. Icon delivery does not fit the bucket, and past-year sprites have no producer (material)

- **Claim.** The icons note, "Recommended delivery in detail", proposes:
  - a season sprite `avatars/{year}.{hash}.webp` "uploaded with the immutable cache
    header";
  - an index through the manifest that names the sprite file;
  - "Past years: sprites … go under `hist/{e}/…`".

  The spec (lines 659-662) says "a page about a season shows that season's icons …
  pages before 2018 show the 2018 icon". The overview says the pipeline fetches
  avatars "for the current and trailing year".
- **Checked.** `backend/src/google/publish.py`, `storage.py` and
  `frontend/src/api/storage.tsx`:
  - `publish.versioned_key` (`v2/{logical}.{digest}`) is the only naming the manifest
    machinery produces.
  - `storage._upload_bytes` (62-67) always uploads `application/octet-stream`.
  - `storage._publish` (187-217) also writes an unversioned "legacy" copy when
    `legacy=True`, which is the current-year path.
  - `storage.gc_versioned_blobs` (486-530) deletes every `v2/` object not referenced
    in `manifest.blobs` after 48 hours.
  - `frontend/src/api/storage.tsx` `fetchBucketDataImpl` and `fetchAndStore`
    pako-inflate and JSON-parse everything they fetch.
- **True.**
  1. A sprite referenced only from inside its index is not in `manifest.blobs`. If it
     lives under `v2/`, the daily garbage collection deletes it after 48 hours. If it
     lives outside `v2/`, nothing ever deletes old sprites.
  2. The existing upload path would serve the image with the wrong content type and
     write a second, unversioned 2 MB copy each time it changes.
  3. The browser data path cannot load an image: the sprite needs its URL only, which
     has to come from the index or the manifest.
  4. No step builds sprites for 2018 to 2025 or for past events. Every past season's
     tables and charts would show placeholders, contrary to the spec's edge case.
- **Why it matters.** The builder would discover all of this during implementation. The
  owner is shown past-season icons that the plan does not produce.
- **Fix.** Add to the icons note:
  - the sprite's storage key and content type (`image/webp`);
  - that it bypasses the legacy copy;
  - that it is registered in `manifest.blobs`, so garbage collection keeps it and the
    browser resolves it like any blob;
  - a producer for past years, either a one-time job per year inside the M3 reprocess
    or "past seasons show the current season's icon".

  Then change the spec's "Which season's icon" edge case to match.

### M7. The live-now file is not rewritten when TBA has nothing new, and reading it each minute costs the manifest (material)

- **Claim.** Spec item 4 says the page "reads new data every minute". It says the event
  "leaves the page when its last day ends in its own time zone", and the in-season page
  "starts on Mon 2027-02-22". The Updated line is green under 20 minutes and amber after.
  The data choice (lines 1385-1388) says "one small file, about 13 KB … re-read each
  minute". The home note (lines 169-179) builds the file in `write_objs` "once per
  cycle", with `checked_at`.
- **Checked.**
  - [DATA-REFRESH.md](../../../rig/DATA-REFRESH.md), "The shared gate": if nothing
    changed, the gate returns `skipped` and no recompute happens. `write_objs` runs only
    in an escalated cycle.
  - `storage.update_manifest` (145-184) stamps `cycle` on every manifest write by any
    writer.
  - `frontend/src/api/storage.tsx:10,36-50` refetches the manifest after 60 s.
  - The live manifest: 127,828 bytes gzip, `cache-control: public, max-age=60`.
- **True.**
  1. On a quiet stretch no cycle runs, so a file built in `write_objs` is not rewritten:
     overnight, a morning before matches, or the Monday 2027-02-22 switch. Any state
     computed when the file was built goes stale: running events, "Finished",
     "Starts in 6 days", preseason. `checked_at` cannot be written on a skipped gate.
  2. A versioned file is found through the manifest. An open home page that re-reads
     every minute therefore downloads the 128 KB manifest every minute as well. That is
     about 141 KB a minute, roughly ten times the file it is after.
- **Why it matters.** The page could show yesterday's events, or an event card for an
  event that has ended, until TBA next changes. The phone cost in a venue is understated
  in the choice the owner is asked to make.
- **Fix.**
  - Make the browser decide the state from dates and time zones carried in the file
    (events whose local dates could include today, plus the next ones).
  - Have the gate write `checked_at` on a skip into a small `no-store` object, as
    `trailing/status.json` is written today.
  - Serve the live-now file at a fixed name with a short cache, outside the manifest.
    Otherwise shrink the manifest first, and say so in the choice section.

### M8. The test plan assumes a test harness the frontend does not have (material)

- **Claim.** The overview's Tests table calls for "component tests" for items 1 to 6,
  8 and 11, and "one browser check" for items 4 and 6.
- **Checked.** [frontend/CLAUDE.md](../../../../../../frontend/CLAUDE.md), Commands:
  `node --test tests/*.mjs`, and "modules they import must be import-free, erasable
  TS". `frontend/tests/` holds two files. `package.json` has no jsdom, React Testing
  Library or Playwright test runner.
- **True.** No component or browser test can run today. Every pure function the table
  names must also live in an import-free module to be testable.
- **Why it matters.** The builder either adds a new test dependency and CI step (a cost
  the owner has not seen), or the tests are skipped.
- **Fix.** Restate each "component test" as a pure function in an import-free module:
  visibility rules, the number column's numbering, panel selection, link sets. If
  component tests are wanted, name the harness, its dependencies and its run time as an
  owner-visible cost.

### M9. The same rule would live in two places in five cases (material; lens 2)

- **Claim.** The overview's "Shared pieces" says each piece is "named once". In five
  cases the same rule would still be written twice:
  - **Record boards.** The records note puts the boards that need only season files in
    the browser. The new `records/{year}` file holds "the first row of every board", so
    the backend must also implement every board.
  - **Playoff naming.** One function is "used everywhere … including the backend's
    `match_name`". The frontend is TypeScript and the backend is Python, so that is two
    copies of the naming rules.
  - **Win formula.** It is re-implemented in TypeScript, and M4 shows that copy already
    differs from the engine.
  - **EPA after qualifications.** The Alliances tab computes it in the browser while
    the backend keeps a stored field for the same idea, `pre_elim`, that is wrong
    (Problem 5).
  - **Running event rule.** The live-now builder and the frontend would each implement
    it.
- **Checked.** `backend/src/utils/utils.py:9-29`, `frontend/src/components/utils.tsx:3-26`,
  `backend/src/data/epa/agg.py:209-214`, and the existing shared-vector precedent
  (`backend/tests/data/year_from_path_vectors.json`).
- **Why it matters.** Each pair will drift, and one pair (the win formula) already has.
- **Fix.** One owner each:
  - The backend publishes the record boards, and the browser only renders them. Or
    `records/{year}` is dropped and the All records view reads the same board files.
  - Match names come from one table of test vectors that both languages check, like
    `year_from_path_vectors.json`.
  - Fix `pre_elim` (Problem 5, a one-line change at `agg.py:209-214` to the
    last qualification match's post value) and have the Alliances tab read it.
  - Either the running rule runs in the browser only, or both copies share vectors.

  Win Event either takes the M4 fix plus shared prediction vectors, or moves to the
  backend.

### m1. The new tab rule shows "Alliance selection is next" forever on events that never had playoffs (minor)

- **Claim.** Overview item 1 and the matches note (lines 82-84) show both tabs when
  every qualification match is completed, or when `current_match >= qual_matches`.
- **Checked.** `backend/src/data/wins.py:132-138`. `current_match` counts completed
  matches of any level, and `qual_matches` counts the non-playoff matches.
  `/v3/events?year=2026` and `hist/2/events/2005` show which events never had
  playoffs.
- **True.** Three groups of events go wrong:
  - Six finished 2026 events, such as `2026catstd`, have every qualification match
    played and no playoff matches ("Quals Over"), so the rule shows both tabs.
  - Older events in the same state, such as `2005pit`, do too.
  - An event with no matches yet gives `0 >= 0`.
- **Fix.** Require `qual_matches > 0`, and that today is not past the event's end date,
  or a playoff match exists. After the end date with no playoffs, hide the tabs.

### m2. "The Alliances tab appears only where alliances exist, as today" is not today's behaviour (minor)

- **Claim.** Spec lines 190-191.
- **Checked.** `frontend/src/pagesContent/event/[event_id]/tabs.tsx:114`. The tab
  appears whenever a playoff match exists, including for 2002-2009 events, where TBA
  answers with no alliances.
- **Fix.** Either say the tab stays as today, or note that gating on alliances needs the
  browser's TBA answer before the tab row is drawn.

### m3. A backup robot is not listed today (minor)

- **Claim.** Spec line 192: "listed as Pick 3 of its alliance, as today".
- **Checked.** `alliances.tsx:11-20` reads `alliance.picks` only. `backup` is ignored.
- **Fix.** Make it a change, adding `backup.in`, or drop "as today".

### m4. The mirror stores no time a match was actually played (minor)

- **Claim.** The selection message (spec lines 157-160) reads "ended with Quals 120 at
  11:54 AM".
- **Checked.** `backend/src/tba/read_tba.py:419-474` stores only `time` (scheduled) and
  `predicted_time`.
- **Fix.** Store TBA's `actual_time`, or word the message with the scheduled time.

### m5. Item 9's "running event" rule would drop the live Webcast for previous-year events (minor)

- **Claim.** The overview's "Running event rule" covers `CURR_YEAR` events only, and
  item 9 reuses it.
- **Checked.** `frontend/src/pages/event/[event_id].tsx:89-99`. Today `2026isios`,
  being played on Tue 12-08, shows the GameDay link (status "Ongoing", trailing year
  live).
- **Fix.** Item 9 uses the dates part only, for any year.

### m6. Problem 2 is fixed at window close (minor)

- **Claim.** Spec line 1576: "the status itself stays wrong".
- **Checked.** [DATA-REFRESH.md](../../../rig/DATA-REFRESH.md), "Window close": the final
  cycle runs with past-year semantics, and `tba.get_event_status` (lines 91-101) returns
  `COMPLETED` for a year that is not live. Live check: ten finished events read
  "Ongoing", plus `2026isios`, which is really running.
- **True.** The status corrects itself at window close, Mon 2026-12-28 00:00 PT. It is
  wrong only inside the window.
- **Fix.** Say so in Problem 2.

### m7. The winning alliance is not in the event data today (minor)

- **Claim.** Home note line 112 and spec "What is not known": "believed yes".
- **Checked.** `backend/src/site/event.py:84-97`: the event file has no alliances, and
  `record.elim.alliance` is null for every team (the alliance-key bug).
- **True.** The three winners can be derived from the last final match. The fourth
  member, such as 1538 in the preseason champions line, appears only after the
  alliance-key fix.
- **Fix.** Replace "believed yes" with "derivable after item 12's fix".

### m8. Two API values change without being listed (minor)

- **Claim.** The spec's "Values outside programs read" (lines 1652-1664).
- **Checked.** `backend/src/data/tba.py:480` and `backend/src/tba/read_tba.py:528-531`;
  `backend/src/db/models/event.py:113`; the frontend's Events Summary and Table tabs.
- **True.**
  - Once the key bug is fixed, `TeamEvent.elim_alliance` stores TBA's alliance `name`,
    a string such as "Alliance 1" that can be null at some events. The public API's
    `record.elim.alliance` changes from null to that string.
  - `status_str` "Elims Ongoing" is a public API value shown on the Events Summary and
    Table tabs, and it is missing from the renames.
- **Fix.** List both changes. Derive the alliance number from the alliance's position in
  TBA's list, not its name.

### m9. `match_name` cannot produce the new names from the match key alone (minor)

- **Checked.** `backend/src/db/models/match.py:230` calls `get_match_name(self.key)`,
  which reads only the key. `write_objs` re-renders a current-year event file only when
  that event changed (`storage.py:338-358`).
- **True.** The new names need the event's playoff type (round robin, 2015) inside
  `Match.to_dict`. Without a re-render, unchanged events keep their old names in their
  files.
- **Fix.** The frontend names matches from level, set, match and playoff type, and never
  reads `match_name`. The backend takes `playoff_type` from the event when serialising.

### m10. Browser caches can hold the old noteworthy file (minor)

- **Checked.** `frontend/src/api/matches.tsx:12` caches under
  `noteworthy_matches_{year}_v5`, and `storage.tsx` `getStale` serves expired copies
  when a fetch fails.
- **True.** A cached file without the new keys (`upsets` and the others) reaches the
  Records page.
- **Fix.** Bump the key, or have the boards tolerate missing keys.

### m11. Noteworthy links that use the hash cannot be redirected by the server (minor)

- **Checked.** Today's links use `/matches#noteworthy`. Browsers never send the part
  after `#` to the server, so `next.config.js` `redirects()` cannot see it.
- **Fix.** Do the redirect in the client.

### m12. "Highest losing scores" includes tied matches (minor)

- **Checked.** `backend/src/db_duckdb/main.py:525` orders by
  `least(red_score, blue_score)` with no filter on the winner.
- **True.** A tied match counts there, which contradicts both "the loser's full score"
  and the "Ties" edge case.
- **Fix.** Add `winner in (red, blue)`, or state that ties count.

### m13. Board addresses are new public identifiers that are not yet defined (minor; lens 1)

- **Checked.** The "New entities" table says `/records/<board>` slugs are "to be
  defined".
- **True.** They are shareable addresses: once links circulate, they cannot change.
- **Fix.** List all 18 slugs in the spec now.

### m14. The public API's district filter ignores NorCal and SoCal (minor)

- **Checked.** `backend/src/api/{team,team_year,event,team_event}.py` pass `district`
  through as plain equality, and `_event_filters` (`db_duckdb/main.py:433-449`) maps
  only `regionals`.
- **True.** `district=norcal` on the public `/v3/*` endpoints returns an empty list
  without an error.
- **Fix.** Support it there as well, or document it on the API page.

### m15. Outside data reaches the page unchecked (minor; lens 8)

- **True.** FRC Colors values are copied into SVG and CSS colours. TBA avatars are
  decoded on the server.
- **Fix.** Accept only `#rrggbb` from FRC Colors. Refuse any avatar that is not 40 by 40
  pixels or is over a size cap before decoding.

### m16. "Ongoing" on the Events page and "running event" on the home page disagree (minor; lens 7)

- **Checked.** `frontend/src/pagesContent/events/shared.tsx:49` takes today's date in
  UTC.
- **True.** In the evening of an event's last day in the Americas, the Events page lists
  it as Completed while the home page shows it as running.
- **Fix.** Bring Problem 4 into scope with item 4, or name the disagreement.

## Verified true

| Claim | How checked |
|---|---|
| The Alliances and Elim Matches tabs need at least one playoff match | `event/[event_id]/tabs.tsx:107-115` (`elimsN > 0`) |
| `pre_elim` is one match early | `agg.py:209-214` reads `pre_epas` of the last qualification match. 5940 at 2026cancmp: stored 223.96. `2026cancmp_sf4m1` `pre_epas` shows 216.0 |
| Alliance numbers are never saved | `read_tba.py:528-531` keys by the string `team[3:]`, while `tba.py:480` looks up by the integer team |
| Every page already has each team's EPA before and after each match | `site/event.py:56-80` (`post_epa`). `/v3/match/2026cancmp_qm25`: red −14.20 each (254: 347.68 → 333.48), blue +6.72 (6238: 121.33 → 128.05). `sf4m1`: all six fell (for example 5940 216.0 → 214.69) |
| Playoff matches count one third; ranking-point parts are not updated | `constants.py` `ELIM_WEIGHT = 1/3`; `main.py:219-224`; `breakdown.py:190-200`; match count not incremented. "One third as much" holds at equal match count |
| No EPA update after a whole-alliance disqualification or all-foul matches | `template.py:101-116` |
| Only three robots per side are rated | `main.py:143-144` |
| Offseason events get their own EPA, which never reaches the season EPA | `template.py:64-75`, `main.py:26-72`. 254 at 2026cc: start 327.82, end 301.02 |
| Offseason event records read 0-0-0 | `wins.py:35-40`. Live: 254 at 2026cc reads 0-0-0, with rank 4 from TBA |
| Ten finished 2026 events still say "Ongoing" | `/v3/events?year=2026`: ten offseason events with past end dates, plus `2026isios` running |
| Predictions reproduced to four decimals in 2025 and 2026 | `scratchpad/chk.py` over 2025cmptx and 2026cancmp (2023 differs: M4) |
| `foul_rate` is not in the year object | `/v3/year/2025` keys; `Year.get_foul_rate` exists |
| The top-100 and noteworthy files are missing for past years | Bucket 404s for 2015 (`hist/3`), 2024, 2025 and 2026; the manifest lists them for 2027 only; publish paths read in `storage.py` and `trailing_publish.py` |
| The manifest is 128 KB and cached 60 s | 127,828 bytes gzip; `max-age=60`; client 60 s (`storage.tsx:10`) |
| The CSV download ignores the sort and includes every page | `InsightsTable.tsx:44-46, 95` |
| The bubble chart is Highcharts 10 with 10-pixel dots | `Bubble.tsx:3-5, 216-219`; `package.json` `highcharts ^10.3.2` |
| NorCal and SoCal need code in a few known places | `db_duckdb/main.py:433-449`, `filter.tsx`, `team/overview.tsx:109-124` (California district card hidden). A pseudo-district needs no other change on the site's pages; the public API is m14 |
| The Events page decides "Ongoing" by the UTC date | `events/shared.tsx:49` |
| The purple live icon follows the event's status | `pages/event/[event_id].tsx:89-99` |
| Second robots are handled in the browser | `utils.tsx:46-58` `parseTeamKey` |
| The 2027 season so far | 224 events; first `2027isde1` on Sun 2027-02-28 |
| The help panels' numbers | 30-point gap 61%, 100-point gap 81% (2026 `score_sd` 93.78, foul scaling removed) |

## Per-lens disposition

1. **Identity and entities: findings.**
   - Board slugs are not defined (m13).
   - Alliance number is stored twice: the name string on the team event and a number on
     the match (m8, M9).
   - The sprite file's naming is outside the manifest grammar (M6).
   - The overview's "New entities" table is present and otherwise complete.
2. **Single source of knowledge: findings.** M9: record boards, playoff naming, the win
   formula, EPA after qualifications, and the running rule. The help text also describes
   code constants by hand. The help note's "review help text" checklist item is a "keep
   in sync" fix. Accepted under lens 9 because the text quotes 2026 examples by name.
3. **State layer and caching: findings.**
   - The live-now file is not rewritten on a skipped gate, and `checked_at` is missing
     (M7).
   - Garbage collection deletes sprites the manifest does not list (M6).
   - The noteworthy file lags one cycle (M2, point 6).
   - Stale IndexedDB copies (m10).
   - `team_records/all` has no trigger to recompute after a past-year reprocess.

   All of this new state is tolerant of eventual consistency except year resolution
   (M5).
4. **Config, secrets and environment: pass, with one note.** The design adds no secret
   and no environment variable. The California lookup and alias tables are code data,
   correctly in the backend. The FRC Colors address is a constant. Removing `auth.py`
   and `AUTH_KEY_BLACKLIST` takes away dead configuration.
5. **Layering and placement: findings.**
   - The page at `/api` collides with the framework's reserved API path (M1).
   - Win Event leans further on the browser's direct TBA call with the bundled key, an
     existing posture that the spec records as Problem 11.
   - The live-now builder sits in `write_objs` with the other current-year files,
     which is the right module, but see M7.
6. **Succession: findings.**
   - `status_str` "Elims Ongoing" (m8) and the `match_name` producer (m9) are missed in
     the rename sweep.
   - The Noteworthy redirect must run in the client (m11).
   - `pre_elim` stays wrong while a second figure is computed (M9).
   - `apikey.tsx` and `auth.py` deletion is correctly scoped.
7. **Vocabulary and naming: findings.** "Ongoing" (Events page) and "running" (home
   page) use different rules for one idea (m16). "Playoff" in the interface against
   `elim` in the code is a documented mapping: pass.
8. **Security invariants: minor finding.** Validate FRC Colors values and avatars
   (m15). Otherwise security-neutral: no new secret, no new privileged action, no
   serialised outside data. Removing the unused key code is neutral.
9. **Proportionality: findings, as costs to name.**
   - The one-time reprocess of all past years (M3).
   - A frontend test harness if component tests are kept (M8).
   - A daily conditional and weekly full avatar fetch for two live years, about 7,600
     TBA requests a week. Proportionate only if the season sprite is chosen. The event
     sprite plus single icon files would avoid the 2 MB season download, and that
     choice is already the owner's.

   I recommend no new safeguard. Each fix above is the cheapest sufficient one.
