# Review of the feedback release before it ships

Reviewed Tue 2026-12-15, about 09:45 PT: branch `release/feedback-1` at `b9283aa`, the change
`git diff origin/cph-staging...HEAD`, against production's release `d7201830387f`.

**Verdict: it can ship.** No finding blocks the ship. Two findings should be fixed soon
after (the first before the trailing window closes on Mon 2026-12-28), six are minor.
The season-figures commit (`8af6dbc`, built as `43427dd`) can ship as built, and it can
also be left out cleanly; which of the two is the owner's decision on scope.

Every finding below was verified by reading the code, and where it says "experiment", by a
contained test run against this tree (scripts kept outside the repository, in
`/tmp/claude-1000/s/048246113061/scratchpad/review3/`). Nothing was run against production.

## Findings

### 1. A `tba-gone` failure cannot be cleared once its source stops reading the path (fix soon after, before Mon 2026-12-28)

`tba-gone` stands until cleared (`UNTIL_CLEARED`, `backend/src/failures/__init__.py:204`),
and a failure is stored per source. It clears in two ways only: the same source reads the
path again and TBA answers (`answered_again`, `backend/src/tba/main.py:233`), or the path
is in `settled_paths.json` and either the same source reads it again and gets the 404
(`gone`, `main.py:227`) or the sweep runs (`clear_settled`, called only at
`backend/src/data/sweep.py:126`, so only in the record of `job-tba-sweep`).

The tick and both cycles record `tba-gone` too, because their reads go through `get_tba`
(`main.py:312-318`; the tick's probes call it at `backend/src/tba/read_tba.py:465`, `630`,
`723`). Each of them stops reading a path by design:

- the tick probes an event only while it is not Completed and within three days of its end
  (`backend/src/data/tba.py:191-201`), and this release completes events once settled;
- `cycle-trailing` reads no 2026 path after the trailing window closes on Mon 2026-12-28;
- `cycle-current` reads no path of a season after the next rollover.

From then on the failure in `tick.json` or `cycle-trailing.json` has no code path that
clears it, settled or not, and the failure check answers 503 for that source until someone
edits the record in the private bucket by hand.

Experiment (`test_exp_gone.py`): `tba-gone` recorded in a `tick` run and a `cycle-trailing`
run; the path then added to `SETTLED`, a sweep run with `clear_settled`, and both sources
run again without reading the path. The failure check still lists both, also 30 days later.

Smallest fix: call `tba_main.clear_settled()` at the start of every run that can record
`tba-gone` (the tick's gate and both cycles), as the sweep does. That makes "a person
settles the path and ships" work for every source. A path TBA answers again that no source
asks any more still needs settling; say so in DATA-REFRESH.md §9.

### 2. A fault while a run's figures are gathered fails the run after its work is done (fix soon after)

The run lines design says a line never changes what a run does, and `_emit` protects the
building and sending of a line (`backend/src/failures/__init__.py:960-973`). The figures
are gathered outside it: on the normal path `run()` calls
`_unwritable_on_error(lambda: r._close(None))` (`__init__.py:948`), and `_close`
(`__init__.py:725-752`) reads the clock, `getrusage`, the cgroup memory file and the
figure tables. Any exception there becomes `RecordUnwritable`, raised before the record's
end write, so the route answers 500 and the record keeps `last_started` with no
`last_finished`.

`_read_limit` (`backend/src/failures/run_lines.py:74-82`) catches `FileNotFoundError`
only, and `_limit` is filled only on success, so a cgroup file that exists and cannot be
read (any other `OSError`) would fail every run of every source in that process. Whether
Cloud Run's sandbox can answer that way was not verifiable from the container; on this
container the file reads.

Experiment (`test_exp_close.py`): with the memory file replaced by one whose `open`
raises `IsADirectoryError`, a `cycle-current` run does its work and then raises
`RecordUnwritable: … IsADirectoryError`; `/info`'s record shows `last_finished: None`,
`last_run: None`. With `rss_peak_mb` raising, a `tick` run raises `RecordUnwritable` too.

Smallest fix: `except OSError` in `_read_limit`, and gather the process figures of `_close`
(memory, instance age) inside a guard that leaves them out of the line when they cannot be
read, so only the record's own read and write can fail a run. After the deploy, read the
first tick's answer: a 500 naming `RecordUnwritable` with the record otherwise healthy is
this finding.

### 3. Season figures: a team seen only offseason keeps its old ranks until a full cycle (minor)

`agg.process_year` skips a team outside the season population without clearing its rank
fields (`backend/src/data/epa/agg.py:150-155`); only `set_ca_half_ranks` resets its own.
A partial cycle resumes the team years from the snapshot, which the previous release wrote
with ranks for those teams.

Experiment (`test_exp_misc.py`): an offseason-only team year carrying rank 2 of 6, as the
old snapshot holds it, comes out of the EPA step still ranked 2 of 6 beside season teams
ranked 1 to 4 of 4.

Effect: between the deploy and `make reprocess-year YEAR=2026`, a partial trailing cycle
publishes `team/{n}/2026` for those teams with a stale rank. The full cycle the
coordinator plans clears it (new objects). Smallest fix: set the rank, count and percentile
fields to `None` in that `continue` branch. Until then the reprocess of 2026 is required,
not optional.

### 4. Pages learn the trailing season's narrower windows (minor)

`learn()` takes the windows of any `team_years/{year}…` file that has `unsettled`
(`frontend/src/api/core/store.ts:137-145`), the trailing season's included. With the
season-figures commit that file's windows are those of season events only
(`backend/src/google/storage.py:951-958`), so `knownFresh` (`store.ts:184-192`) answers
"settled" for an ongoing trailing offseason event the page holds nothing about, and the
event is read through the index, not at its live copy. The data stays current within the
index's minute; the comment at `store.ts:180-182` ("none containing now means every event
of the season is settled") is no longer true for the trailing season. Smallest fix: learn
season windows for the current season only, or correct the comment and
[frontend/CLAUDE.md](../../../../frontend/CLAUDE.md). Leaving the season-figures commit
out removes this finding.

### 5. A team part file named again without being written again can be deleted at once (minor)

The blob collection restarts a file's grace when it was written again after its entry
(`unnamed_since`, `storage.py:752-756`). A versioned file named again is uploaded again,
so that holds. A team part file named again by the same process is not: `publish_index`
skips a part in `written_parts` (`backend/src/google/site_store.py:381`). If the index
names part A, then B (a collection run sees A unnamed), then A again and then C, with no
run while A was named, the next run finds A's entry a day old and deletes it minutes after
the index stopped naming it, while Cloudflare's or a browser's copy of the index may still
name it.

Experiment (`test_exp_misc.py`): `unnamed_since` with the same creation time at two runs a
day apart returns the part as due at the second run.

It needs a team part's content to return to exactly an earlier one within a day; the page
reads the index with `no-cache`, so the exposure is about two minutes. Smallest fix: put a
part the index names again even when `written_parts` holds it (11 puts a publish), or drop
a named part from the record at `publish_index`.

### 6. Server route errors carry no request, so no query string (minor)

The comment at `backend/main.py:166-167` and
[backend/CLAUDE.md](../../../../backend/CLAUDE.md) say a route error's event keeps the
query string. `sentry.error` builds the event from the exception alone
(`backend/src/failures/sentry.py:279-294`) and the SDK runs without integrations
(`sentry.py:243-245`), so no event from the server has a `request`; the branch of
`before_send` that keeps the query (`sentry.py:79-81`) never runs there. A sub-agent's
experiment (a failing route called with a query string through the test client) captured
an event with the keys `exception, level, message, release, tags` only. No secret is
exposed; the documents claim evidence that is not sent. Smallest fix: correct the comment
and the documents, or pass the request's path and query string into `route_error`.

### 7. A Google storage address keeps its query string in a report (minor, partly not verified)

`URL_QUERY`, which removed every address's query string, became `R2_QUERY`, which removes
only an R2 address's (`sentry.py:44`, `53`). Google's storage client puts the request's
address in its error text, and a resumable upload's address carries `upload_id`, which
stands in for authorisation to that one object for up to a week. Not verified: whether any
upload of the pipeline is large enough to be resumable. The report goes to the private
Sentry project only. Smallest fix: remove the query string of `storage.googleapis.com`
addresses as for R2.

### 8. One new test depends on thread timing (minor)

`backend/tests/test_run_lines.py:630-639` sets `RUN_FLUSH_S` to 0.05 s and asserts that the
SDK's worker thread has entered the stuck send as soon as the run returns. On a throttled
machine the worker may not have got there. Read, not reproduced. Smallest fix: assert
`_Stuck.entered.wait(HANG_S)`.

## The season-figures commit

What changes for a team's row: `epa.ranks.*` (rank, percentile and team count, in every
population including the California half) count season teams only, and `norm_epa` is
placed on a scale built from season teams only; EPA itself, the record and everything else
are unchanged. A team seen only offseason keeps `norm_epa` and has no rank, as the
placeholder and second robots already have in production, so pages, the API and sorting
already meet rows without a rank. The season's accuracy counts season events' matches and
its percentiles season teams.

A season with no season team has no figure. Experiment (`test_exp_season.py`, the real
average, record and EPA steps, then `season_lists` and `render_site_blobs`):

| Season's rosters | Result |
|---|---|
| season events have rosters, no match (2027 today) | ranks 1 to 3 of 3, `norm_epa` and percentiles set, files render: as before the change |
| only offseason rosters | `norm_epa`, ranks and percentiles `None`; the files and `Year.to_dict` render |
| no roster at all | no team year; percentiles `None`; the files render |

Team years exist only for teams on a roster (`backend/src/data/tba.py:638-660`), so `None`
figures need a season whose only rosters are offseason events', which does not occur for a
current season. Next season's start EPAs read `norm_epa` and already use the initial value
when it is absent (`backend/src/models/epa/init.py:33-37`); 2027's seeds shift slightly
once 2026 is republished, and 2025's files are rewritten the next time 2025 is
reprocessed, the daily sweep included.

It can ship as built, with finding 3 in mind. It can also be left out: reverting `8af6dbc`
alone merges cleanly on the branch head (`git merge-tree --merge-base 8af6dbc HEAD
8af6dbc^`, no conflict) and the backend suite passes on the resulting tree (exit 0);
nothing else in the release depends on it, and the trailing files' windows return to every
event's (findings 3 and 4 go with it). The open-items document's mention of the decision
would need its sentence changed.

## What was checked, by hunt area

1. **Production breaks or stops updating.** Read the run lines, figures and Sentry sending end to end, the tick and every scheduled route, the blob collection, the sweep and `get_tba`, settled events, and the archive check with the `ship` recipe; findings 1, 2 and 5. Sound: a flush is bounded at 2 s and guarded, counting is a dictionary add (store calls one lock each), the collection deletes nothing on its first run, with an unreadable record or when it loses the conditional write, and deletes Google's files by the generation listed; a first 404 for a path never held stays ordinary; `settle` changes only an Ongoing event whose window has ended; `archive-check` reads only each archive's `builds.json`.
2. **Season figures.** The three experiments above, the stale-rank experiment, every reader of `norm_epa`, ranks and percentiles in `backend/src`, and the simulated revert with its suite; findings 3 and 4.
3. **Going back.** The previous release keeps unknown record keys (`last_run`) and unknown kinds, ignores `state/blob_collection`, and reads prepared files by field name, so the added `unsettled` fields and the season figures are data to it; a completed offseason event returns to Ongoing at its next ingest there. No defect.
4. **Sentry cost and secrets.** Sub-agent, spot-checked in `sentry.py` and `__init__.py`: the per-run cap of 20, the route cap, the run-line ceiling (per process, reset by day, under a lock), `tba-gone` and the leading-indicator notes sending once while they stand, no key in any query string, the TBA key in a header only, `last_run` holding a time, an outcome and a duration; findings 6 and 7.
5. **Pages.** Sub-agent, finding 4 spot-checked in `store.ts`: the nine kept sites' tests reach their handlers, `localStorageOrNull` has one caller and unchanged behaviour, `pageshow` resets the leaving flag, no page requires the new windows. Not verified in a browser: the `pagehide` listener exists only once the collector has started, so a read abandoned before then is not classed as leaving.
6. **Guards and tests.** Sub-agent: pins match the list, no assertion loosened, no network, no sleep on a production timer; finding 8 spot-checked.
