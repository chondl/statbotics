# Common ground for every strand

Read this before your own brief.

## The question

The live site https://statbotics.popcornpenguins.com was rebuilt on Thu 2026-12-10 as a
static export (Next.js 13 Pages Router, `output: "export"`) hosted by Cloudflare as the
assets-only Worker `statbotics-site`. Its pages read prepared files (zlib-compressed JSON,
`*.bin`) from the R2 bucket at https://data-statbotics.popcornpenguins.com. The owner
reports that some pages are faster and some are not, and that the Teams page in particular
is slow.

**The target:** from navigation to the page's content drawn on screen in 250 ms or less,
consistently. The project finds out what each page achieves and why it misses. **It makes
no fixes.** Causes are stated with evidence; a possible remedy may be named in one line
where it makes the cause clearer, never designed.

## Terms (use exactly these, everywhere)

- **page kind**: one of home (`/`), teams (`/teams`), team (`/team/{n}` and
  `/team/{n}/{year}`), events (`/events`), event (`/event/{key}`), matches (`/matches`),
  match (`/match/{key}`), compare (`/compare`), blog (`/blog` and its posts), docs
  (`/docs/api`, `/docs/python`, `/docs/rest`), not-found (the 404 page).
- **scenario**: one page kind with one concrete address and state (for example team,
  current season, team 254; event, a finished 2026 event; event, an event of a past year).
- **load mode**: how the page is reached. `cold` (new browser profile, empty HTTP cache,
  empty IndexedDB, no open connections), `repeat` (same profile, page loaded before, new
  navigation by address), `in-site` (reached by clicking a link from another page of the
  site, a client-side route change).
- **network profile**: `direct` (the container's own connection, no throttling),
  `broadband` (40 ms round trip, 50 Mbit/s down, 10 Mbit/s up, no CPU slowdown), `phone`
  (150 ms round trip, 9 Mbit/s down, 2 Mbit/s up, CPU slowed 4x).
- **content drawn**: the moment the page's main data-bearing content (the table rows, the
  chart, the match breakdown: the thing the visitor came for) is painted. A header, a
  skeleton, a spinner or an empty table frame does not count. **shell drawn** is the
  earlier moment when the first non-data pixels appear (First Contentful Paint).
- **request chain**: the ordered set of requests a scenario makes before content drawn,
  with which request waits for which.
- **the site address**: statbotics.popcornpenguins.com. **the data address**:
  data-statbotics.popcornpenguins.com. **the mirror's server**:
  api-statbotics.popcornpenguins.com.

## Where things are

- Repository: `/repos/popcornpenguins/statbotics` (branch `cph-staging`, the code that is
  live). Frontend source `frontend/src`, the built export `frontend/out` (built
  Fri 2026-12-11 05:22 PT; check it matches what is live before relying on it).
- Read `frontend/CLAUDE.md` sections "Data Flow" and "Static export and hosting", and the
  root `CLAUDE.md` section "Tenet: pages read only static files".
- Project folder:
  `/repos/popcornpenguins/statbotics/docs/superpowers/research/2026-12-11-page-load-performance/`
  with `harness/` (scripts and raw data) and `orchestration/results/` (strand results).

## Standing rules

- Read-only against production. Only GET and HEAD requests to the three addresses above.
  No deploy, no `make` target from the deploy Makefile, no `wrangler`, no `gcloud` command
  that changes anything, no cache purge. Do not edit anything under `frontend/` or
  `backend/`. Do not commit, push or open a pull request.
- Write only inside the project folder (and the scratch folder your tools give you).
- Never print or write a secret (tokens are in the environment; you should not need any).
- Shell: one plain command with absolute paths per call. No `cd … && …` chains, no `rm` on
  a path built from a variable, no `eval`, no `sh -c` with built strings, no indirect
  expansion. Create and change files with the Write and Edit tools, never through a
  heredoc or an interpreter. Put any non-trivial logic in a script file in `harness/` and
  run that.
- Times in anything you write: Pacific time with weekday and date ("Fri 12-11 08:10 PT").
  Never "today".
- Writing: plain words, impersonal (no "we", no author), one name per thing (the terms
  above), every figure with its unit, its sample count and where it came from. Markdown
  links for references to other Markdown files. Diagrams as `mermaid` fences
  (`flowchart TB`, no theme directives, no HTML in labels), never ASCII art.
- Say what was measured and what is only inferred. A cause without a measurement behind it
  is labelled "believed".
- Do the work yourself; you have no sub-agents.
- End with one status line (`DONE`, `DONE_WITH_CONCERNS`, `NEEDS_CONTEXT`, `BLOCKED`) and
  at most 14 more lines. Everything else goes in the deliverable.
