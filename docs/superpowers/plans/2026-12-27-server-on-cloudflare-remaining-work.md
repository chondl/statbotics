# The server on Cloudflare: what remains

Written Sun 2026-12-27 09:00 PT. Read after
[the one page on the writer switch](2026-12-26-watcher-switch-one-page.md); the history
is in [the progress record](2026-12-17-server-on-cloudflare-progress.md).

## Where production stands

Release `8034838a` on `cph-staging`, `DATA_WRITER=watcher`.

- **The watcher** (a Cloudflare container, started by the Worker `watcher-starter`) has
  written production's data since Sun 2026-12-27 06:23 PT. On a day without play it runs
  only when something changes at The Blue Alliance.
- **The API Worker** has answered both API addresses from the row store since
  Fri 2026-12-25 17:03 PT.
- **Google's server** no longer writes: its writing routes answer 409 and its five
  scheduler jobs are paused. It still answers `/info` and the failure check, passed
  through by the API Worker.

The owner's decisions that bound the remaining work: the API's cached answers may be up
to 30 s behind a publish for the initial release; a starter that does not confirm it
stood down is removed after 5 minutes and the tick put back; a normalised EPA may
occasionally differ from upstream's in its last shown digit; lateness across a host
restart during play is accepted; the Google project is deleted only on the owner's yes.

## Dated work, in order

| When | What | How it is checked |
|---|---|---|
| Sun 2026-12-27 evening | The first nightly pass under the watcher | The failure check stays ok, no `watcher-differs` note |
| Mon 2026-12-28 00:00 PT | 2026's window close, a past-season run queued by the starter; estimate about 1,850 s and 2.5 GB | The failure check's `past-season-run` source, the files installed, `make check-prepared` |
| Sun 12-27 and Mon 12-28 about 17:45 PT | The last two daily readings after the API cutover | `make cutover-report`, `make compare-live`, `make sentry-open` |
| No earlier than Fri 2027-01-01 20:14 PT | Season-file ship 3: the old values leave the files. Under the watcher it is an ordinary hand-over that rewrites about 8,820 files once. Only when `make check-prepared` shows no file waiting for `event_digests` | DEPLOY.md, "The season-file ships" |
| Before kickoff, Sat 2027-01-09 | The API Worker answers `/info` and the failure check itself (pull request 192; its test vectors must be remade against the current branch) | The failure check from the API Worker with Google's server stopped |
| Before the first event with scores, Sat 2027-02-20 | The whole-day real rehearsal, and a calibration of the stand-in for The Blue Alliance | [The match-day rehearsal plan](2026-12-21-match-day-rehearsal-plan.md) |
| After week 2 of events | Google's server is no longer deployed | DEPLOY.md, "The writer switch", the way back |
| On the owner's yes only | The Google project is deleted | |

## Open findings

None blocks the work above. Each needs its cause named before a fix.

- **Slow API requests without a named cause.** In the first 24 hours after the cutover,
  336 real-client requests took 1 s or more and 155 went past their line; `make
  slow-requests` files 335 under "other". The worst was 3.9 s on
  `/v3/matches?year=2026&metric=epa_win_prob&limit=1000`.
- **Rows sent by a first cycle on a day without play.** The first production attempt
  (Sat 2026-12-26) sent 352, the switch that settled sent 15 (7 built), the rehearsals
  0. Which rows differed, and whether the tick's or the watcher's bytes were right, was
  not examined.
- **The starter records a clean exit as unclean** when its status call lands between the
  container's exit and the monitor's callback (`watcher-starter/src/instance.ts`, lines
  86 to 93). The switch tolerates it; the cause stands.
- **A watcher that lost its lease restarts without pause or cap** while the cause
  stands (the second review's M-2). The other small review findings are in
  [the backlog](../backlog.md).
- **The ship's time.** A ship takes 445 to 672 s to go live, over the 5-minute mark; the
  ship with the switch inside took 1,427 s.
- **The suite's time.** The six suites take about 590 s together.
- **One timing-dependent page test,** `team-254-settled inside the minute`: an
  unexpected manifest request once under load, passing on rerun.
- **Never seen at real pace:** week 1 end to end, a freeze dropped by a result arriving
  in its 30 s window, requests in flight across a roll, the rate The Blue Alliance
  allows. The whole-day real rehearsal is where these are seen.
- **The gap without a writer at the switch** was 588 s against the design's 545 to
  570 s.

## Documents to bring up to date

- [The architecture page](2026-12-24-match-day-architecture.md) and
  [the overview](2026-12-17-server-on-cloudflare-overview.md) still describe the switch
  as ahead; the overview's status text is as of Fri 2026-12-25.
- The design of the watcher in production
  (`docs/superpowers/specs/2026-12-24-watcher-in-production-design.md` on `cph-staging`)
  is the builders' reference and is long; the owner reads the one page instead.
- Pull request 138 carries these pages and is 57 commits ahead of `cph-staging`.
- Lessons to put where the next change will meet them (root `CLAUDE.md` or DEPLOY.md):
  run `make matchday-switch-rehearsal` (with `WITHOUT_PLAY_AT` for a day without play)
  before any writer switch; Cloudflare's v4 object interface ignores write conditions
  and gives weak ETags, and R2's analytics do not show writes; an object rewritten with
  equal bytes keeps its ETag, so judge a write by its time; a whole-season reprocess
  stalls Google's server and can raise the owed alert; the synthetic test's publish part
  needs a publish, which the offseason does not give by itself.

## For the owner

- Rotate the old Cloudflare token.
