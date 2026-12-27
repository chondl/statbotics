# Backlog

Changes and ideas for the mirror that are recorded but not yet designed or built. Each
item states the outcome wanted and what is still open. An item leaves this file when its
design is written or its change ships.

Recorded Wed 2026-12-16.

## Ready to build

### Fewer record boards

The Records page keeps 14 record boards in two groups: the nine match records and five
team records (Best records, Win rate against expectation, Win streaks, Most matches
played, Most improved teams). This item was marked the more urgent one when recorded.

Five record boards are removed:

| Record board | Reason |
|---|---|
| EPA leaders | It repeats the Teams page for the season, and it opens on auto EPA, which misleads |
| Most unpredictable events | Little value |
| Best team of each region | The Teams page gives this with a region filter |
| Strongest countries | Little value |
| Districts against regionals | Little value |

The last four are the whole group "Event and region records", so the group and its
heading go too. EPA leaders is the only record board with a switch between score parts,
so that switch goes with it.

Each removed record board leaves every place it lives: the backend pipeline, the season
record files, the frontend, the help panels and the tests. No code, data field or
address for a removed record board remains.

The record files are prepared files, so the removal follows the rule "Prepared files
change only by adding" in [CLAUDE.md](../../CLAUDE.md): the pages stop reading the
removed record boards first, and the pipeline stops writing them 7 days after that ship.

Open: what a reader sees at the address of a removed record board (for example
`/records/epa-leaders`), since old links may exist.

### Footer

- The "Sponsored by WCP" link and its logo are removed. WCP no longer sponsors the site.
- The footer says that Popcorn Penguins, Team 6238, maintains the site.

Open: the wording of the maintainer note, whether it links anywhere, and how it credits
the original Statbotics.

### Follow

- The event page has a follow button in its title, as the team page has. Today an event
  can be followed only from the home page's event lists.
- One place lists every followed team and event, with a way to unfollow each and a way
  to clear them all. Today there is no such list and no "clear all".

Open: where that list lives (the home page, its own page, or a menu).

### More rows in long tables

A long table, the Teams page's above all, can be read without paging through it 50 or
100 rows at a time. Today a paged table offers 10, 25, 50 or 100 rows a page; the Teams
page opens at 50.

One of two forms:

- a choice of 250 rows a page, added to the present choices;
- infinite scroll: more rows appear as the reader reaches the end of the table.

The Teams page's default view opens from a file that holds only the season's top 100
teams. Rows past 100 need the season's whole file, so either form reads that file once
the reader goes past row 100.

Open: which form; which tables get it besides the Teams page's; and whether the page
still opens from the top-100 file.

### Error reports from outside the site's code kept out of Sentry

Recorded Fri 2026-12-25, after STATBOTICS-PAGES-A and -B (one event each, both resolved
as not the site's defect). The page collector (`frontend/src/api/errorReports.ts`) sends a
value that plainly comes from outside the mirror's code as one issue per kind, by design
([frontend/CLAUDE.md](../../frontend/CLAUDE.md), "Error reports"), and each such issue
then needs resolving by hand. The outcome wanted: an error a visitor's browser extension
raised, and a script error of another origin, reach no issue, while every error of the
site's own scripts still does. The filter the collector would need, in `uncaughtOf`: an
Error kept from an `error` event with no stack frames and no file, whose message names an
extension's call (`runtime.sendMessage`, `runtime.connect`), or any error whose stack or
file names `chrome-extension://`, `moz-extension://` or `safari-web-extension://`; and the
browser's `Script error.` with no file. Each would become a log line of the pages project
(as the notes are), so a count that grows stays visible.

Open: whether the owner wants these out of the issues at all (the design sends them on
purpose, so the count shows whether one grows), and whether a script error of another
origin should stay an issue while Cloudflare's Web Analytics beacon, which Cloudflare
writes into every page, is one of the scripts that can raise it.

## Needs research first

### Match videos cut from the live stream

Match videos reach the site only when The Blue Alliance lists one, which takes a long
time and is often wrong. The idea is for the mirror to get each match's video from the
event's live stream by its own process.

Research questions, in order:

1. Where The Blue Alliance's match videos come from, and whether The Blue Alliance cuts
   any itself. Its code is open source on GitHub. Believed but not checked: the videos
   are uploaded to YouTube by each event's video volunteers, some with a separate
   uploader tool, and others arrive as user suggestions.
2. Whether the start of a match can be detected reliably from the stream itself. The
   posted match time is not usable for this: events run off schedule.
3. Whether the site links to a moment in the stream's archive or cuts and hosts its own
   clips, and what each needs from Twitch and YouTube.

### Week 1: move the season's score average on a timer

Recorded Thu 2026-12-17, from the replay of 2026-03-07 (the
[server-on-Cloudflare plan](plans/2026-12-17-server-on-cloudflare-plan.md), "Differences
from the approved design", item 12). In week 1 a scored match changes about 20,000 rows
of the row store, nearly all of them only because the season's score average moved, from
which every team's starting rating is made; a match day replayed by the minute is about
550 publishes. The idea: move the average about every 15 minutes, not at every publish.

- **What a client sees**: in week 1, a team that did not just play can lag its exact
  rating by up to 15 minutes; after week 1, every answer is exact as now.
- **To prove first**: that the final values are identical to moving it at every publish
  (the average at the end of each day is the same); how fast the average settles in week
  1, since a threshold on its change may serve as well as a timer.

### Week 1: store ratings relative to the season's average

Recorded Thu 2026-12-17, from the same replay. The row store would hold each team's
rating relative to the season's score average and apply the average when a row is read,
so a scored match changes the rows of that match and its teams, and the one row of the
average, instead of about 20,000 rows.

- **What a client sees**: nothing; answers stay exact and on time.
- **What it costs**: a larger change than the timer above, because the API Worker then
  computes part of an answer instead of serving the row as stored, and the row store's
  schema and the publish step change with it.

## The match-day watcher: open items

Recorded Wed 2026-12-23, left open by the build of the match-day watcher
([the design](specs/2026-12-23-match-day-watcher-design.md),
[the plan](plans/2026-12-23-match-day-watcher-plan.md)). Each is small and has its own test
when built; none changes production before the cutover.

### Pages keep the index and files 30 s instead of 60 s

Left out of [the watcher in production](specs/2026-12-24-watcher-in-production-design.md)
on Thu 2026-12-24, which meets its 5-minute bound with today's 60 s. Wanted: once the
watcher writes every 30 s, a page sees a change up to 30 s sooner
(`frontend/src/api/core/reader.ts`, `freshness.ts`). Open: whether the gain is worth the
added index reads, and the blob collection's grace (`BLOB_GRACE`), which is derived from
the index's lifetime and must still cover it.

### Retention of the journal's parts

Each cycle with lines writes a part of its own under `watcher/{year}/seen/` and
`watcher/{year}/written/` in the private bucket (`backend/src/watcher/journal.py`), and
nothing deletes them, so they grow by up to two objects a cycle all season. Wanted: a rule
that removes parts no reader needs any more. Open: how long a part is kept, and whether a
day's parts are joined into one object first.

### A watcher that never finished a cycle judged late

The failure check's rule `watch-day` judges the watcher late only from its record's
`last_finished` (`backend/src/failures/__init__.py`): a watcher that started and never
finished a cycle has none, and is not judged late however long it runs. Wanted: such a
watcher is late inside a watch window. Open: what the lateness counts from (the run's start,
the window's start).

### `home/live`'s `checked_at`

The live home file carries `checked_at`, the time of the publish that wrote it, so it
differs at every publish and the watcher writes and purges it every cycle
(`backend/src/watcher/files.py`, `home_files`). Wanted: the file written only when what a
page shows changes. Open: what pages read `checked_at` for, and whether that need can be
met another way under the rule that prepared files change only by adding.

### The rebuild's request order

The rebuild asks every path the ingest reads before the watcher is ready. Open: whether
asking the events in play first, and the rest after, brings the watcher to its first cycle
sooner after a start or a restart; to be measured before it is changed.

### The cycle line's `class_a` count

The cycle line's `class_a` counts the files writer's puts, the index and the live copies
(`backend/src/watcher/files.py`). The journal's parts, the row store's records, the ledger,
the private manifest and the lists are R2 Class A operations too and are not counted, so the
figure is below R2's own count. Wanted: `class_a` counts every Class A operation of the
cycle, so the volume figures can be checked against it.

### Row batch size and pause tuned from a real run

`WATCHER_ROW_BATCH_ROWS` (500) and `WATCHER_ROW_PAUSE_S` (0.05 s) are the tick's values
(`backend/src/settings.py`). Wanted: both set from a timed send to the rehearsal's row store
at 500 and 1,000 rows a batch (the row store refuses more than 1,000), recorded in the
[measurements](research/2026-12-23-match-day-watcher/measurements.md).

### The measuring tool measuring through the upload process

`make watcher-measure` times uploads with a thread pool of its own
(`backend/watcher_measure/steps.py`, `write_objects`), not through the watcher's upload
process (`backend/src/watcher/uploads.py`) with `WATCHER_UPLOAD_WORKERS`. Wanted: the
measurement uses the upload process, so its figures are the watcher's.

### The starter asking rankings only on match changes

When no watcher runs, the starter asks each event's matches and team list
(`watcher-starter/src/asking.ts`). Open: asking an event's rankings only when its matches
change, so a change in the rankings alone is followed without asking them every cycle.

### The saved point

A later improvement: the watcher resumes the season's rating from a point saved before the
first unplayed match instead of rating the whole season every cycle, which saves about 7.5 s
of the chain. The work stands at a clean stopping point in draft pull request 152, with its
equivalence tests ([the design details](specs/2026-12-23-match-day-watcher-design-details.md),
"The later improvement").

### The starter recording a clean exit as unclean

`watcher-starter/src/instance.ts` `status()` (lines 86-93) records a watcher's end as unclean,
"the container was found stopped", whenever no end is recorded and the container is not
running, though the monitor's callback (lines 42-57), which records the container's own exit,
may still be pending. A grant alarm (`grant.ts` 301-306, every 30 s) landing between a clean
exit and that callback writes the note `instance-ended` and queues a resynchronisation
(`grant.ts` 329, 334). Wanted: `status()` leaves the end to the monitor while it is pending, so
a clean exit is never noted. The writer switch already tolerates the note once the watcher held
the right and wrote the index (`writer_switch.py` `_observe`; the third review of pull request
214, M-A). Not measured: the time between a container's exit and `monitor()` resolving.

### What the reviews of pull request 214 left for after the writer switch

The second review's M-2 (a lost watcher's successors have no limit: each exit 3 queues a
resync and a successor at once), L-1 (a cycle that waits the whole 120 s read-again bound can
pass the rule `watch-day`'s 145 s once), L-2 (a stand-down meeting that wait), L-4 (a resync
arriving in the cycle that makes the watcher done is dropped), L-5, L-6, L-7 (`drain_within`
reads `time.monotonic` itself, not the watcher's injected clock), L-8 (each resync's forced
index write writes every team part again and purges the index address). The third review's
L-A (a calendar older than the switch) is fixed. Also: the pages test `team-254-settled
inside the minute` failed once and passed on rerun (Sun 2026-12-27, no frontend change), a test
whose outcome depends on the wall clock.

## Ideas to revisit

### Season-wide figures derived by the row store when an answer is built

Filed by the owner Wed 2026-12-23, from the investigation of that day; not to be done now.
The API's row store would keep each team year's and team event's own values and derive its
ranks, percentiles and normalised EPA when an answer is built, from a small table per season
and a stored tie order, instead of storing them in every row.

- **What it gains**: a busy cycle writes about 1,600 rows instead of 5,772, and a score
  reaches the API about 18 s sooner. It saves time, not money.
- **What is known**: the derivation was exact on all 15,305 team-year and team-event values
  of 2025 once ties were ordered as the pipeline orders them.
- **What it does not fix**: week 1, when every score changes every rating and so every row.
- Its counterpart for the prepared files, season-wide figures in files of their own, is
  [the season-file design](specs/2026-12-23-season-file-design.md).

### Multi-event live cast

To be looked at again in February 2027 if there is time. Its practicality is unknown.

One linear stream strung together from the live streams of every event that is running,
like a golf broadcast that moves between players. When a match ends, the live cast picks
the next match to show, favouring close matchups and top teams.

- The choice is not greedy. The live cast may pass over a match that starts in
  10 seconds for a much better one that starts in 2 minutes.
- The live cast may run up to 3 minutes behind live, and no further. It uses that time
  to see what is happening before it chooses.
- Watching the streams shows which match is on the field at each event, and so whether
  the event is running ahead of or behind its schedule.
- This is not strictly a Statbotics feature.

A page showing Twitch's player, or reading anything new from an outside service, needs
the owner to add it to the exceptions of the tenet "pages read only static files" in
[CLAUDE.md](../../CLAUDE.md). The same holds for the match videos above if they bring a
new outside service.

Unknown: whether Twitch and YouTube streams can be switched and delayed inside a page in
any reasonable way. YouTube live streams can usually be rewound; Twitch live streams
generally cannot. Detecting what is on the field from the stream is the same problem as
research question 2 of the match videos.
