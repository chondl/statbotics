# Community round 1: build report

What was built and shipped from the
[community round 1 spec](../2026-12-07-community-round-1-design.md) on the night of
Thu 2026-12-10 to Fri 2026-12-11, what was checked, what is left for the owner, and how to
go back. The plan is [the build plan](../../plans/2026-12-11-community-round-1-plan.md)
and the interfaces are in [the contract](../../plans/2026-12-11-community-round-1-interfaces.md).

## Where things stand

The round is live at statbotics.popcornpenguins.com since Fri 12-11 05:30 PT.

| Step | When (PT) | Result |
|---|---|---|
| Ship 1: the new backend, with the old site untouched | Fri 12-11 02:12 | Live; [pull request 81](https://github.com/chondl/statbotics/pull/81) |
| Mirror to Cloudflare's storage switched on | Fri 12-11 02:24 | On (`/info` `R2_MIRROR: r2`) |
| Current season rebuilt; 2026 rebuilt by the server itself | Fri 12-11 02:32 and 02:43 | Clean |
| Faster uploads | Fri 12-11 03:02 | Live; [pull request 82](https://github.com/chondl/statbotics/pull/82) |
| Every season 2025 to 2002 rebuilt | Fri 12-11 02:51 to 05:10 | 23 of 23 succeeded |
| Ship 2: the site as a static site | Fri 12-11 05:23 | Uploaded; [pull request 83](https://github.com/chondl/statbotics/pull/83) |
| The site's address moved to the static site | Fri 12-11 05:30 | Live |
| Check at the end of the ship, on the live address | Fri 12-11 05:35 | Passed: 25 pages across 2027, 2026, 2025 and 2019, no request to the mirror's server |

Built: items 1 to 9, 11 to 13 and 15 to 17. Not built: item 10 (deferred), item 14
(dropped), and the email alert (choice 17 is still open).

## What was checked, and how

- **Tests.** Backend 546 passed; frontend 194 passed; types and lint clean; the static
  export builds. Both suites ran on the merged result before each ship.
- **Independent reviews.** The spec ([review](reviews/review-document-3.md), 23 findings,
  fixed), the backend ([review](reviews/review-build-backend.md), fixed) and the frontend
  ([review](reviews/review-build-frontend.md), no blocking finding, nine fixed).
- **The new backend on real seasons, before it shipped.** 2010, 2019, 2025, 2026 and 2027
  were rebuilt on this machine from The Blue Alliance's real data. Two defects were found
  and fixed there (an empty alliance answer; FIRST's latitude 0, longitude 0). No EPA value
  moved for any match, team event or team year against the live files.
- **Cloudflare, on the real account.** [Calibration run](evidence/cloudflare-calibration.md):
  200 requests to the hosted site billed no Worker run, through a custom domain and again
  through a Worker route; stored files named `.bin` are served from Cloudflare's cache.
- **The live site.** The check at the end of the ship opens one page of each kind in a
  browser and fails on any request to the mirror's server, a missing-data line or a
  not-found page. It passed on the preview address for 2027, 2026, 2025, 2019, 2010 and
  2003, and on the live address for 2027, 2026, 2025 and 2019. The live home page and a
  Playoff Matches tab are exactly 390 pixels wide on a phone.

Measured on the way:

- Cloudflare's storage holds 88,717 files, 1.55 GB, after every season was rebuilt (the
  free allowance is 10 GB).
- A season's rebuild took 3 to 5 minutes for 2002 to 2016 and 8 to 12 minutes for 2017 to
  2025, including the current season's re-render that each one chains.
- A full current-season publish spent 6 min 16 s writing files with six uploads at a time;
  the pool is now 32.

## What differs from the approved spec

Each is also in the spec's list of smaller points.

1. **The prepared files have a new address**, data-statbotics.popcornpenguins.com. The old
   address keeps working from Google's storage, which the rebuild still writes.
2. **Google's storage keeps every file**; Cloudflare's storage is a mirror the rebuild
   writes at the same moment. The new site reads only the mirror.
3. **"Nearest" on the home page** takes the visitor's place from Cloudflare's built-in
   address that names the data center serving them (city precision, no Worker, no prompt).
4. **The site's address moves by a Worker route**, not by a custom domain, so the move and
   the way back are each one command and there is no gap.
5. **The rebuild's key to Cloudflare's storage reaches every storage bucket in the
   account** (see "For the owner").

## For the owner

Decisions and approvals:

1. **Help text not yet approved**, live now: the home page's two panels, the box at the top
   of the EPA blog post, and five changes to approved panels that follow from item 14 being
   dropped, choice 4, and seasons with two bonus ranking points. The exact text is in the
   frontend fix report quoted in [the frontend review](reviews/review-build-frontend.md)
   finding 8 and in `frontend/src/help/panels.ts`.
2. **Choice 17**, the email alert: not built. Health checks show at `/info` only.
3. **Item 10** and choices 9 and 10: deferred.

One-time steps only the owner can do:

4. **Replace the storage key** with one limited to the bucket `statbotics-site`
   ([DEPLOY.md, secrets](../../rig/deploy/DEPLOY.md)). Today's key is derived from the
   mirror's Cloudflare access; it works only for storage but reaches PenguinSlicer's two
   buckets as well.
5. **Switch on the weekly location check** on GitHub: scheduled workflows, "Allow GitHub
   Actions to create and approve pull requests", and the repository secret `TBA_AUTH_KEY`.
6. **Say when the old parts can be deleted**: the old frontend service
   `statbotics-web-pp`, and later the Worker `statbotics-blob-proxy` and its address. They
   are unused by the new site and are what "How to go back" relies on.

## How to go back

- **The site only** (the old site, reading Google's storage and the server as before):
  `make site-route-back` in `docs/superpowers/rig/deploy/`. `make site-route` returns to
  the static site. The old frontend service still runs its last image.
- **The backend**: roll the service back to its previous revision. The data in Google's
  storage was rebuilt by the new backend; the old site read it without trouble between
  02:12 and 05:30.

## Known defects and loose ends

None blocks the site. Ordered by how much a visitor would notice.

1. **Breakdown colors**: three 2026 columns (Total Fuel, Teleop Fuel, Total Tower) are now
   uncolored instead of blue for every team. Coloring them needs their percentiles computed
   in the backend.
2. **The preseason home page's "At a glance" line** shows two raw labels, "champs_div" and
   "einstein".
3. **The nothing-listed card's "events that week" line** shows only before the season's
   first event; the listing file has no weekly counts later in the season.
4. **Eleven 2026 offseason events have no coordinates** (misspelled or unfindable cities),
   and 18 events of 2027 that FIRST lists at latitude 0, longitude 0 are placed by city or
   left unplaced. They are left out of "nearest". Two 2027 California teams (12476, 7335)
   and team 6248 in 2026 have no half yet; the health check reports them.
5. **A full current-season rebuild blanks NorCal/SoCal on team rows for about a minute**,
   until the team refresh that follows it.
6. **Two service instances can run overlapping rebuilds** (the lock is per process). Not
   new, but the five-minute tick makes it likelier during events. Options: one instance, or
   a lock held in storage.
7. **`make reprocess-year` reads `/info` to learn the mirror's mode and fails if the server
   is busy.** Pass `SERVICE_R2_MIRROR=r2` when it does.
8. **Do not run `make mirror-copy` as it stands**: it copies every file in Google's
   storage, including about 236,000 files of superseded epochs. The live seasons' files
   were copied with a one-off script instead. The target should copy only what the index
   names.
9. **The check at the end of a ship** always waits 90 seconds for Cloudflare's Worker
   counts, and its browser session died once late in a 37-page run (a rerun passed).
10. **Stale text** the documentation update found and did not change: `deploy.sh`'s
    `images` and `all` steps still build the old frontend server; `frontend/Dockerfile`;
    the header of [STAGING.md](../../rig/STAGING.md); two comments in the Makefile.
11. **A few thousand files of superseded epochs** were copied into Cloudflare's storage by
    the abandoned full copy. They are unreferenced and harmless.
12. **Branches and worktrees of the build** (`build/cr1-*`, `perf/upload-workers`, the
    agents' worktrees under `.claude/worktrees/`) are merged and can be removed.

## Not yet seen in real use

The season starts on Sun 2027-02-28. Until then these rest on tests, recorded data and the
local run, not on live events:

- The home page in season (events being played, the live file every five minutes).
- Alliances arriving during a real alliance selection at an official event; the spec's
  recording of The Blue Alliance at the first official events is still owed.
- The five-minute refresh under a full weekend's load, and what a weekend of it costs.
- Whether a read answered from Cloudflare's cache counts as a storage read on the bill.
