# Undecided degradations

Sites found during the no-fallbacks build that keep on in a reduced way when something is
missing or failing, and that neither the audit, the design nor the owner has decided. Each was
in the code before this build and works exactly as it did. None is a shape the fallback guards
flag, so none is on the allowed-fallbacks list
(`backend/tests/data/allowed_fallbacks.json`); they are recorded only here.

For each item there are two options:

- **Keep**: the site becomes a designed degradation, which needs a test that reaches the
  failure and a section of the design document that decides it.
- **Fix**: the failure stops the work (the cycle, the script, the read) and stays visible:
  the failure record and Sentry on the server, or a non-zero exit in a script.

The cost of each option is given for the site. Where the facts favour one option, the item
says so; otherwise both are open.

The items in short:

| Item | Where | What a person loses when it fails, today |
|---|---|---|
| [1](#1-the-previous-seasons-icon-files-absent) | server, team icons | a team's icon |
| [2](#2-a-readable-tba-answer-outside-any-run) | server, TBA reads in a script | nothing |
| [3](#3-an-evidence-set-without-the-tba-team-list) | location tables builder | nothing today |
| [4](#4-a-failing-health-check-outside-any-run) | server, health checks | nothing in production |

### 1. The previous season's icon files absent

- **Site:** `backend/src/data/avatars.py`, `update_icons`, `earlier = earlier or {}`.
- **Today:** a team without an avatar this season takes its latest earlier season's icon,
  read from the previous season's icon files in R2. When the previous season has no icon
  files at all, the code goes on with none: those teams get no icon. A season holding only
  some of its files is already an error (`read-failed`, and the icon update fails).
- **When it fails, a visitor sees:** a team that had an icon last season shows none.
- **Facts:** for 2022 the previous season (2021) is expected to have no icon files, so for
  2022 alone the empty value is correct. For every later season the previous season's files
  are written by the same daily job, so their absence means they were lost or never written.
- **Keep:** a test, and the design records that a missing previous season is not an error.
- **Fix:** an absent previous season fails the icon update (`read-failed`, naming the first
  missing file) for every season after 2022, and 2022 is handled by name. Cost: a season
  whose previous icons are lost stops getting icon updates until they are rewritten
  (`make run-job SOURCE=job-icon-update` for that season, or a reprocess).

### 2. A readable TBA answer outside any run

- **Site:** `backend/src/tba/main.py`, `open_run` (with `clear_unreadable`).
- **Today:** a readable answer for an event clears that event's `tba-unreadable` failure in
  the run in progress. Outside any run (a script such as the location tables builder or the
  offseason isolation check) there is nothing to clear, so nothing is done. The seeing
  ship's review replaced the earlier catch of `RuntimeError` by asking `failures.in_run()`;
  the behaviour is the same.
- **When it fails, a visitor sees:** nothing; every production entry point runs inside a
  run.
- **Keep:** the design records that scripts outside a run record nothing.
- **Fix:** a TBA read outside a run raises; every script that reads TBA must run inside a
  run of its own, and each would need a source in `src/failures/sources.json`.

### 3. An evidence set without the TBA team list

- **Site:** `backend/scripts/make_location_tables.py`, `read_evidence` and `build_table`
  (`TBA_TEAMS_FILE`).
- **Today:** a remake from recorded evidence (`--from-evidence`, and the tests that check
  the committed tables) reads `tba-teams.json` only when it exists. A set recorded before
  the builder read TBA's California team list is remade placing FIRST's teams only, as the
  builder that recorded it did.
- **When it fails, a visitor sees:** nothing today: both evidence sets in the repository
  (2026 and 2027) hold `tba-teams.json`, and every fetch writes it.
- **Keep:** older evidence sets stay remakeable as they were made.
- **Fix:** a set without the file fails the remake, naming it; an old set is then remade
  with `--live`. No set in the repository is affected.

### 4. A failing health check outside any run

- **Site:** `backend/src/data/invariants.py`, `run_invariants`
  (`if failing and failures.in_run():`).
- **Today:** a failing health check prints `HEALTH FAIL …` and, inside a run, records
  `health-check-failed` with the season. Outside any run it only prints. Every production
  entry point runs inside a run (the cycles, the jobs, the sweep, `reset_all_years` through
  `_held_run`, the reprocess job), and `scripts/check_health.py`
  (`make health-check-live`) exits 1 when a check fails. What remains outside a run is a
  direct call of a cycle function, from a test or an ad hoc script.
- **When it fails, a visitor sees:** nothing; no production path reaches the print-only
  branch.
- **Keep:** the design records that a direct call outside a run is its own record.
- **Fix:** `run_invariants` raises outside a run; tests that drive cycle functions directly
  must open a run. Cost: test changes only.
