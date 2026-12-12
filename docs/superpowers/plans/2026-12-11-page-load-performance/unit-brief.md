# Brief for every unit of the page-load performance build

You build one unit of a plan, test-first, in your own git worktree on your own branch.
The coordinator merges your branch; you do not.

## Read first

In your worktree (paths below are relative to it):

- `docs/superpowers/plans/2026-12-11-page-load-performance-plan.md`: Global constraints,
  the decisions section, your unit's section, and the Verification rows that name your
  unit's tests.
- `docs/superpowers/plans/2026-12-11-page-load-performance-interfaces.md`: the contract.
  Section 7 says which files your unit owns. Build to the contract exactly; other units
  are being built against it at the same moment without seeing your code.
- `CLAUDE.md`, and `frontend/CLAUDE.md` or `backend/CLAUDE.md` as your unit needs.

## Rules

- Write only inside your worktree, and only the files your unit owns (interfaces section
  7). If you need a change in a file another unit owns, or the contract is wrong or
  incomplete, do not improvise across the boundary: make the smallest change that keeps
  your unit true to the contract, and report the mismatch in your return so the
  coordinator can rule.
- Test-first: write the failing test, see it fail, make it pass. Tests are fast, never
  wait on a production timer (time is a clock the test moves or a setting the test makes
  small), and reach nothing outside the container: no request to the live site, to
  Cloudflare, to R2 or to Google Cloud. Fakes stand in. A passing run is quiet.
- Security and tenet guards (the declared list, the import and `fetch(` guards, the
  server-exception list, the ship check) are never weakened to make something pass. If
  one is in the way, stop and report.
- The integration branch may move while you work; the coordinator merges. Do not merge,
  rebase, push, open a pull request or deploy. Never run `make ship` or any `make`
  target that reaches the real account. The live site may be read with GET or HEAD only
  if your unit truly needs a fact from it.
- Commit your work on your branch in a few commits, each message ending with the line
  `Co-Authored-By: Claude <noreply@anthropic.com>`.
- Shell: one plain command with absolute paths per call (`git -C <path>`, `npm --prefix
  <path>`); no `cd … && …` chains; no `rm` on paths built from variables; no file edits
  through heredocs or interpreters (use Write and Edit). Never print or write a secret.
- A frontend worktree has no `node_modules`: symlink
  `/repos/popcornpenguins/statbotics/frontend/node_modules` into your worktree's
  `frontend/` (lockfiles are identical; the link is git-ignored). Do not install
  packages. If the plan needs a package that is not installed, report it.
- What cannot be used twice at once: ports 6247 and 6248 and the export build with
  `frontend/out` belong to U6 during the build; other units do not run the export build
  or bind those ports. Other units that need a local port pick a free one above 20000.
- The repository is public: nothing personal in code, comments, tests or documents (no
  town, provider, person, email, machine detail). Comments say what the code does and
  why, in plain words, with no history of how it used to work.
- No time estimates.

## Done means

Your unit's tests named in the Verification section exist and pass by the commands given
there, the whole suite of the side you touched passes (frontend: the plan's command;
backend: the plan's command) except tests the plan says another unit makes pass, lint
is clean without inline disables, and everything is committed.

## Return

A status line (DONE, DONE_WITH_CONCERNS, BLOCKED or NEEDS_CONTEXT), then at most 14
lines: commit hashes, test counts with any failing test names and why, every mismatch
with the contract and what you did about it, and anything the coordinator must do at
merge or at ship.
