# The data writer moves to Cloudflare: one page

State as of Sun 2026-12-27 07:00 PT. All times are Pacific.

## What changes

Today a job on Google's server, **the tick**, runs every five minutes: it asks The Blue
Alliance what changed, computes the ratings and publishes the API's data and the site's
files. After **the writer switch**, a program in a Cloudflare container, **the watcher**,
does that work, every 30 seconds on match days, and Google's server stops writing. The API
is already answered at Cloudflare; the switch moves the last thing Google does for visitors.

## Where it stands

| When | What |
|---|---|
| Fri 2026-12-25 about 17:03 | Live: the API answered at Cloudflare |
| Fri 2026-12-25 18:46 to Sat 2026-12-26 11:01 | Shipped: the preparation for the switch, switched off, then three releases of fixes found by short trial runs on separate test resources |
| Sat 2026-12-26 17:23 to 17:59 | The writer switch tried twice, and the tick put back both times: once on a fault before anything changed, once after the watcher's first round, when the switch could not read that round's figures and the watcher lost its right to write. Visitors and API clients saw no change; the tick has written since 17:58 |
| Sun 2026-12-27 06:01 to 06:26 | The writer switch made: the watcher writes production's data since 06:23. Nothing wrote for 9 minutes 48 seconds; visitors and API clients saw no change. Both faults are fixed, reviewed three times, and the switch was rehearsed on separate test resources on a day without play first |
| Sun 2026-12-27 night | The watcher's first nightly check of what it published |
| Mon 2026-12-28 00:00 | 2026 written as a past season, by the watcher |
| Fri 2027-01-01 20:14 at the earliest | The old values leave the files: the season-wide figures still copied into each event and team file |
| Sat 2027-02-20 | The first 2027 matches with scores |
| About the end of February 2027, before week 1 | The whole-day real rehearsal: a recorded Saturday replayed through the watcher |
| After week 2 of 2027's events | Google no longer built or deployed, then left idle for 7 days |
| Then, only on the owner's yes | The Google project deleted |

## What the owner noticed at the switch

Nothing, by design. For about 9 minutes nothing writes: the copy from Google's storage (production's data copied
to Cloudflare for the watcher) takes two thirds of that, and the watcher's start the rest.
Visitors and API clients see nothing: the API keeps its answers, and a change at The Blue
Alliance in those minutes appears with the watcher's first round. Mail comes only if a step
of the switch runs over its time limit, if the copy from Google's storage fails, or, once
the watcher writes, if a check on the watcher's side newly fails. A step that fails and puts
the tick back sends no mail by itself.

## How it goes back

If a step of the switch fails, the tick becomes the writer again in that same step. Later,
setting the writer back to the tick and shipping returns production to Google. Both work
only while the Google project exists; once Google is no longer deployed, going back first
means deploying it again.

## What was measured

In a trial run on recorded match days, with the watcher in a Cloudflare container:

- A score reaches the API about 151 seconds after The Blue Alliance has it, and a page
  211 seconds (opened afresh) to 271 seconds (already open), at the median. The owner's
  requirement is 5 minutes (300 seconds). Most of the time is fixed waiting: The Blue
  Alliance's own cache, the next round, and the copies kept near visitors. Cloudflare runs
  containers on two kinds of machine (host); these figures come from the slower kind.
- A host restart during play makes the scores of those minutes about 3 minutes later, once.
- Cost of everything at Cloudflare, over a year like 2026: $27 to $40 a month, against the
  $50 limit.

## Decisions already made by the owner

- Thu 2026-12-24: move the writer in the offseason, before the whole-day real rehearsal.
- Fri 2026-12-25: switch before the old values leave the files.
- Fri 2026-12-25: the lateness after a host restart is accepted.
- The API's cached answers may be up to 30 seconds behind a publish, for the initial release.
- When going back, the starter (the small Cloudflare program that runs the watcher) is
  removed after 5 minutes even if it does not confirm it stopped, and the tick is put back.
- A normalised EPA may now and then differ from upstream Statbotics' in its last shown digit,
  in exchange for identical values on every machine.

## What is still open

- The first two hours under the watcher are being watched; the first night's check and
  2026's close as a past season follow.
- The whole-day real rehearsal, not yet run.
- Week 1 measured end to end: so far its figures are worked out from parts, not watched.
- The legacy account's Cloudflare token (the account of the mirror's former domain), due to
  be replaced: the owner's step. Nothing waits on it.

Detail for anyone who wants it: [the overview](2026-12-17-server-on-cloudflare-overview.md)
(the front door to every document), [the match-day architecture](2026-12-24-match-day-architecture.md)
and [the watcher-in-production design](https://github.com/chondl/statbotics/blob/cph-staging/docs/superpowers/specs/2026-12-24-watcher-in-production-design.md).
