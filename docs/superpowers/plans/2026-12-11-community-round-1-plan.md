# Community round 1: build plan

Builds the approved spec
[community round 1](../specs/2026-12-07-community-round-1-design.md) (items 1 to 9, 11 to 13
and 15 to 17; item 10 deferred, item 14 dropped). The builder's detail is in the
[implementation overview](../specs/2026-12-07-community-round-1/implementation-overview.md)
and its notes. Every name and JSON shape that crosses between units is fixed in the
[interface contract](2026-12-11-community-round-1-interfaces.md), whose amendments at the
top win over everything else.

## Units

Seven units, cut by independence. Each is built by one agent in its own git worktree on
its own branch `build/cr1-<unit>`, pushed to origin. The orchestrator merges.

| Unit | Scope | Starts |
|---|---|---|
| BE-1 | Event data: items 1, 9, 12, 15 backend; event time zone | Now |
| BE-2 | Teams and location: items 5, 7 backend | Now |
| BE-3 | Publishing: items 16, 17 backend; item 4 files; item 2 backend; R2 mirror; manifest split; Noteworthy per season; five-minute refresh | Now |
| FE-1 | Data layer and hosting: item 16 frontend, item 2 frontend, static export | Now; commits its skeleton (types and signatures) first |
| FE-2 | Event and match pages: items 1, 8, 9, 12 frontend | From FE-1's skeleton |
| FE-3 | Lists: items 5, 6, 7, 11, 13 frontend | From FE-1's skeleton |
| FE-4 | Home page and help: items 3, 4 frontend | From FE-1's skeleton |

## Rules for every unit

1. Read the spec sections for your items, the overview sections for your items, the notes
   they link, and the whole interface contract. Where they disagree: contract amendments,
   then contract, then spec's decided choices, then overview "Owner's decision" blocks,
   then the rest.
2. Build test-first. Every behavior in your rows of the overview's "Tests" table gets a
   test at the level that table names. Record real outside answers as fixtures in the
   repository where the overview's "Record" lists ask for them (`TBA_AUTH_KEY` is in the
   environment for fetching from The Blue Alliance; never print it or write it to a file).
   Tests reach nothing outside the container and no test waits on a timer.
3. Stay inside the files the contract's section 6 gives your unit. If you must touch
   another unit's file, make the smallest edit and list it in your report.
4. Do not change the shapes or names in the contract. If one is unworkable, choose the
   nearest workable shape, and put it first in your report under "Contract deviations".
5. Commands (run from your worktree root; use your own uv cache dir):
   - Backend suite: `UV_CACHE_DIR=/tmp/claude-1000/uv-<unit> uv run --no-project --python 3.11 --with-requirements backend/requirements.txt --with pytest --with httpx==0.24.1 python -m pytest backend/tests/ -q` run with `backend` as the working directory (see DEPLOY.md lines 91 to 97 for the exact form).
   - Backend lint: `flake8 src/` in `backend/`.
   - Frontend: link `frontend/node_modules` to `/repos/popcornpenguins/statbotics/frontend/node_modules` (a symlink; do not install), then `node --test tests/*.mjs`, `yarn tsc --noEmit`, `yarn lint` in `frontend/`.
6. Never run `next build`, `yarn build`, `make ship`, `make reprocess-*`, `gcloud`,
   `wrangler`, or anything that reaches production or Cloudflare. Never merge
   `cph-staging` or another unit's branch: the orchestrator merges.
7. Shell rules: no `rm` on paths built from variables; no `cd … && …` chains; no file
   writes through heredocs or interpreters (use the Edit and Write tools); absolute paths;
   no `eval`; no `pkill -f`.
8. UI text: US spelling; no explanatory sentences on pages (explanation lives in help
   panels); the help button is the icon alone.
9. Commit in small commits on your branch and push it. Finish with all your tests, the
   whole backend or frontend suite, and lint passing; say so with the command output's
   last lines. Report: branch name, last commit, what is done, what is not done and why,
   contract deviations, files touched outside your ownership, and anything the orchestrator
   must do at deploy (new environment variables, one-time commands).

## Verification

Every guarantee the spec states maps to a test named in the overview's
[Tests table](../specs/2026-12-07-community-round-1/implementation-overview.md#tests), one
row per item. The commands that run them:

| What | Command |
|---|---|
| Backend suite (all backend rows; item 16's declared-list and publish tests; item 17's invariants and rollover dates) | the backend suite command above |
| Frontend suite (all frontend rows; item 16's fetcher tests against a fake bucket that throws on any other origin, the import guard, the cap of two exceptions) | `node --test tests/*.mjs` in `frontend/` |
| Types and lint | `yarn tsc --noEmit`, `yarn lint` in `frontend/`; `flake8 src/` in `backend/` |
| The static export builds | `yarn export` in `frontend/` (orchestrator) |
| Check at the end of a ship (item 16's last guard): one page of each kind for the live seasons and three past ones, failing on any request to the mirror's server and on a rise in Worker invocations | `make ship-check` in `docs/superpowers/rig/deploy/` (orchestrator adds the target) |

Outside systems and their stand-ins: The Blue Alliance (a fake replaying recorded answers,
BE-1); Cloudflare R2 (the in-memory mirror fake behind `site_store`, BE-3; calibrated on
the real account, see the
[calibration run](../specs/2026-12-07-community-round-1/evidence/cloudflare-calibration.md));
Cloudflare static hosting (no fake; calibrated likewise, and checked by `make ship-check`).

## Shipping

1. **Ship 1, backend.** Merge BE-1, BE-2, BE-3 into `build/community-round-1`, full
   backend suite, merge to `cph-staging`, `make ship`. The present frontend stays deployed.
2. **Rebuild.** `make reprocess-curr-year`, then `make reprocess-year YEAR=…` for 2002 to
   2026, with the R2 mirror on; `copy_gcs_to_r2.py` for anything not rewritten.
3. **Preview.** Merge FE-1 to FE-4, both suites, `yarn export`, deploy to the test address,
   run the ship check against it.
4. **Ship 2, site.** Move the site's address to the static site; the Workers come off the
   site's address. The old frontend service, the Google copies and the Workers are kept,
   unused, until the owner confirms deletion.
