# Review: a publish builds only the rows that changed

Reviewed Thu 2026-12-17 03:55 PT. The change is commit `4d423378` on `soc/changed-rows`
(`backend/src/row_store/`), described in
[the plan](2026-12-17-server-on-cloudflare-plan.md), "Differences from the approved
design", item 4, and in [the interfaces](2026-12-17-server-on-cloudflare-interfaces.md),
sections 5 and 6.

The claim under review: what the changed-only publish sends is always exactly what a
whole-season build diffed against the last-sent record would send.

Terms used below, as the code uses them: the **input digest** is
`rows.input_digests`' value for a row; the **inputs version** is `rows.inputs_version()`;
a **candidate** is a row the publish builds (its input digest differs from the
last-sent record's); the **check** is `send.check_season` after a complete send.

## Result

| Severity | Count |
|---|---|
| High (fix before sending is switched on) | 1 |
| Medium | 2 |
| Low | 2 |

The claim holds whenever a publish completes inside its budget. It does not hold for a
publish the budget stops (finding 1), and the check can no longer show a case where it
fails for another reason (finding 2).

## How it was checked

- Read the commit's diff of `backend/src` and its tests, the parent's `send.py`, and
  every function the row builders call (`answer.answer_json`, each model's `to_dict`,
  `boards.board_columns`, `records.match_record_row`, `records.board_value`,
  `home.match_row`, `match_order.placement`).
- Three throwaway tests on the recorded 2026 season of the suite (414 rows), run
  outside the worktree and removed afterwards. Their figures are quoted in the
  findings.
- The whole backend suite was not run for this review.

## Findings

### 1. High: after a release, a publish the budget stops leaves real changes unsent, and for a past season nothing sends them later

Where: `backend/src/row_store/send.py` lines 220 to 223 (the budget stops building),
364 to 367 (candidates in key order), 445 to 448 (the note);
`backend/src/row_store/record.py` lines 98 and 99 (input digests kept under another
inputs version are dropped); `backend/src/data/sweep.py` lines 53 and 206 to 217.

What happens. A release that changes any `.py` file under `backend/src` changes the
inputs version, so every row of every season is a candidate at that season's next
publish. Candidates are built table by table in key order. Rows whose content really
changed have no precedence over rows that are only being built again, so a changed row
late in the order (the `matches` table is last) waits behind the rebuild. By the plan's
figures a whole 2026 season is 21.8 s of CPU to build against a budget of 15 s that now
also holds the record's reads, the digests, the calls and the pauses.

- A live season publishes again and catches up after two or three publishes. Until
  then the row store lacks changes a whole-season build diffed against the last-sent
  record would have sent. Before this commit the build was outside the budget, and
  only the sending could be stopped.
- A past season publishes once, at its reprocess. The stopped publish records the note
  `row-store-behind`, which is not a failure, so the daily sweep counts the reprocess
  as done and records the season's etags (`sweep.py` line 206: only failures count).
  Nothing publishes that season again until TBA changes it again or the fill is run.
  The row store keeps the old rows, no check runs (the check follows only a complete
  send), and no failure is recorded.

Evidence. Throwaway test: a complete publish, then another inputs version, one real
change (a `video` on the last match by key) and building at 0.05 s a row. One publish
built 80 of 197 matches and stopped; the run did not fail and recorded only
`('job-reprocess', 'note', 'row-store-behind', 'row_store/matches/2026')`; the
whole-season reference held the changed row and the publish step's row store did not.

Lens: the note makes the stopped build visible once, as a log line, but the state it
names ("the next publish builds the rest") has no next publish for a past season. The
symptom is recorded and the cause (owed rows) stays.

Smallest fix. Two parts, either of which closes the past-season case:

1. Build first the rows that really changed. The input digest is a function of the
   field values only, so the last-sent record's input digests can be compared whatever
   inputs version they were kept under: candidates whose input digest differs from the
   record's (under any version) go first, the rows built again only because the inputs
   version changed go after. A real change then waits behind nothing.
2. A publish of a season that is not live and that the budget stopped must be followed
   by another: either that publish runs with no budget on building (it runs once, after
   the season's files are written), or the sweep does not record the season's etags
   while its last publish noted `row-store-behind`.

### 2. Medium: the check no longer compares the row store with rows built from the run, so a wrong skip is invisible

Where: `backend/src/row_store/send.py` lines 373 to 379 (`expected_hashes`) and 456.

Before this commit the check compared the row store's count and checksum with every
row built from the run's objects. Now the expected hash of a row that was not built is
the last-sent record's own hash. The check therefore shows that the row store equals
the last-sent record plus what was built; it cannot show that a skipped row is still
what a whole-season build would make. If an input digest ever fails to cover an input
(a builder later reads another object's field, a package outside the five named in
`rows._code_digest` changes a row's bytes), the row store, the last-sent record and the
check all agree on the stale row, and `row-store-differs` is never recorded. Only the
fill's `--check-only`, which builds every row from the tables, would show it, and
nothing runs it.

The check still detects a difference between the row store and the last-sent record (a
lost batch, a row changed in the row store).

Smallest fix: state in `backend/CLAUDE.md` and DEPLOY.md what the check now proves and
does not, and give the whole-season comparison a place where it runs: the fill's
`--check-only` as a step of `make ship` or of the daily jobs for the live seasons, its
`equal=no` recorded as `row-store-differs`.

### 3. Medium: `row-store-behind` is now an expected state after every release, with nothing that tells a season catching up from one that stays behind

Where: `backend/src/row_store/send.py` lines 445 to 455;
`backend/src/failures/__init__.py` lines 70 to 72 (the kind's comment still says "with
rows still to send; the next publish of the season sends them");
`docs/superpowers/rig/deploy/DEPLOY.md` line 605; the repository's `CLAUDE.md`,
"Checking that the mirror runs well", which does not name the note.

The plan states that a release costs each season two publishes that note
`row-store-behind`. With one season table per subject and some 25 seasons, the note
will stand routinely after each ship. It is a note (a log line, `/info`'s failure
record, the run line's `note_kinds`), sends no mail by the owner's decision, and has
no count or age: a season behind for one publish and a season behind for a month
(finding 1) read the same. A send that left no time for the check uses the same note
with the first table's name, so the two cases cannot be told apart either.

Smallest fix: carry the number of candidates left unbuilt as a run figure (beside
`row_store_built`), and make a season that notes `row-store-behind` at more than a
stated number of publishes in a row, or whose publish has no successor, a failure.
Update the kind's comment, DEPLOY.md and the "Checking that the mirror runs well" list
to say what the note now means.

### 4. Low: the input digest depends on object identity, not only on values

Where: `backend/src/row_store/rows.py` lines 229 and 230 (`pickle.dumps` of the field
tuple).

Pickle writes a second reference to the same object as a back-reference, so two
objects with equal field values can have different input digests. Throwaway test: the
season's objects against the same objects read back from a snapshot-style
`pickle.loads(pickle.dumps(...))` differ in 15 of 197 match input digests and in no
other table; rating the season again restores the original digests. The cost is only
rows built again and not sent (equal digests still mean equal values), but it recurs
whenever a publish holds some matches as the snapshot gave them and the next holds
them as the rating made them, and it adds to the build that finding 1 is short of time
for. The code comment at lines 196 to 198 states this in general terms; the plan
names only the fill's type differences.

Smallest fix: digest without the memo (a `pickle.Pickler` with `fast = True`, or the
fields digested one by one), then measure the partial cycle again.

### 5. Low: no test holds `boards.board_inputs` to what `boards.board_columns` reads

Where: `backend/src/row_store/boards.py` lines 125 to 132 and 141 to 170;
`backend/tests/test_row_store_changed_rows.py`.

The equality test runs partial runs that score matches of one event. It does not
change an event's name or week, an event's dates (which move the season's order), or
any other object a match row could come to read. As written the coverage is complete:
a throwaway test changed, one at a time, 295 fields of one object of each table (the
year, an event with completed matches, a team year, a team event, a completed match),
built the whole season each time, and found no row whose hash moved while its input
digest stayed (56 fields skipped: `None` values and values the builders refuse). The
inputs version rebuilds every row once when the builders change, but it does not make
the input digest cover a field a builder starts to read from another object; with
finding 2 such a gap would not be seen.

Smallest fix: keep that field-by-field test in the suite, on a small fake season (it
needs no rating: mutate a field, build whole, compare hashes with input digests).

## Checked and found sound

- **Inputs traced.** Every model's `to_dict` reads only its own fields and code tables
  (`key_to_name`, `derived_breakdown`); `TeamYear.to_dict` reads `CURR_YEAR`, which the
  inputs version holds. A match's board columns read the match, its event's `name` and
  `week`, the season's order entry, the season, and `has_breakdown(year)` (code). No
  row reads a setting, the clock or a data file. Ranks, percentiles, team names,
  district, country and state are fields of the row's own object.
- **Code changes.** The inputs version digests every `.py` under `src`, `schema.json`,
  Python's version and five packages, so no manual bump exists to forget. A table
  gaining a column changes a model file and the schema, so every row is built again.
- **Deleted rows** are sent from the last-sent record's keys whatever the candidates,
  and the record drops their input digests (`record.py` lines 144 to 149).
- **A refused send, a budget stop.** An input digest is kept only for a row whose hash
  the last-sent record holds after the publish (`send.py` lines 197 to 200 and 231 to
  234); a row built and not acknowledged keeps its old hash and old input digest, so it
  is a candidate again. The equality test covers the refusal.
- **A failed record write** leaves the row store ahead of the last-sent record, as
  before this commit: the rows are candidates again and are sent again.
- **The fill** writes each row's input digest from the same objects it built the row
  from, after a complete send.
- **Floating point.** Rating the same season twice gave identical input digests in
  every table.
- **Processor and memory.** The digest pass replaces a whole-season build that ran in
  the same process before; it pickles one object at a time, so the interpreter lock is
  released between objects. Not measured in this review beyond the plan's figures.

## Disposition

Thu 2026-12-17, on `soc/changed-rows`; the decisions are in
[the plan](2026-12-17-server-on-cloudflare-plan.md), "Differences from the approved
design", item 4, and [the interfaces](2026-12-17-server-on-cloudflare-interfaces.md),
sections 1, 5 and 6.3 to 6.5.

| # | Severity | Disposition |
|---|---|---|
| 1 | High | Fixed. Each row's input digest is kept with the code version it was built under (`"d:v"`), so a publish builds first the rows whose inputs changed, with the deletes, and the rows built again only because the code changed after them. What a publish planned and did not bring to the record is written to the ledger of what is owed (`state/row_store/main/owed.json`), paid by the season's next publish and by the daily sweep (`send.pay_owed`, at the end of `revalidate_tba`'s run, with no budget, from the pipeline tables), so a past season ends caught up within a day; the fill clears its seasons' entries. The ship does not run the fill: every release changes the version, so it would pause the scheduled jobs at every ship. Tests: "after a release the rows whose inputs changed go first and the sweep pays what the budget left", "the sweep pays what the row store is owed inside its run". Left: a step that fails before its plan (a last-sent record that cannot be read) writes no ledger entry; it stays the failure `row-store-failed`. |
| 2 | Medium | Fixed. After a complete send and the table check, `send.check_sample` builds `ROW_STORE_CHECK_SAMPLE` (50) rows the publish did not build, drawn by the publish's number, and compares them with the record; a difference is `row-store-differs`. The fill's check compares every row. Test: "the check's sample finds a row a wrong digest skipped" (a digest that leaves out a match's video). |
| 3 | Medium | Fixed. The note's log line gives the rows owed and how many changed; the run figures `row_store_owed` and `row_store_owed_age_s` carry the ledger's rows and its oldest debt's age; a debt older than 26 h (the sweep's day and 2 h of slack) is the new failure `row-store-owed`, subject `row_store/{year}` or `row_store/teams`. The kind's comment, the kinds table of the no-fallbacks details, DEPLOY.md §3 and the root CLAUDE.md's checking list say what the note now means. Test: "a debt older than 26 hours is the failure row-store-owed". |
| 4 | Low | Fixed. The digest pickles with no memo (`rows._canonical`), so it depends on the values alone. Test: "the input digest depends on the values alone, not on which objects share them" (the season against its pickle round trip). Not measured again on the 2026 season. |
| 5 | Low | Fixed. "Every field a row reads moves its input digest": each scalar field of a year, an event, a team year, a team event and a completed match changed in turn on a two-match season built whole, no row's hash moving while its digest stays (over 200 fields). |
