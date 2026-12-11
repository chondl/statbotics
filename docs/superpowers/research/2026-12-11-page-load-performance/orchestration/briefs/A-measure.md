# Brief: A, browser measurements

Read [common.md](common.md) first.

- **Deliverable (REQUIRED):**
  `orchestration/results/A-measurements.md`: the observed timings for every scenario, load
  mode and network profile, and for each focus scenario its request chain as measured.
  Beside it the harness in `harness/` (scripts, a short `harness/README.md` saying how to
  run it again) and the raw data it wrote (`harness/data/*.json`, one record per run).
- **Stop condition (REQUIRED):** every scenario in the matrix below has its figures in the
  result (or a stated reason it could not be measured), the figures in the result were
  produced by a script from the raw data (not typed by hand), and the result names the
  slowest phase of each focus scenario.
- **Budget (REQUIRED):** no cloud spend. Request volume against the live site stays modest:
  no more than about 15 runs per cell of the matrix, one browser at a time.
- **Where this fits:** this is the "what is observed" half of the report; strands B (code)
  and C (delivery) explain it and run at the same time, without your result.

## What to measure

Use a real Chromium, driven so that both the network and the main thread are recorded:
the Chrome DevTools Protocol (network events with timing, `Emulation.setCPUThrottlingRate`,
`Network.emulateNetworkConditions`, tracing or the Performance timeline for long tasks and
script time). `playwright-cli` is installed (`/usr/local/bin/playwright-cli`, session name
in `$PLAYWRIGHT_CLI_SESSION`); a Node script using the Playwright library that
`playwright-cli` ships with, or its Chromium directly, is likely the better tool for
repeated scripted runs. Find what is installed before installing anything; if something
must be installed, install it under `harness/` or the scratch folder, never into
`frontend/`.

For each run record at least: time to first byte of the document; shell drawn (First
Contentful Paint); Largest Contentful Paint; **content drawn** (define, per page kind, the
selector or condition that means the data is on screen, record the definition in the
result, and time it with an observer installed before any page script runs, confirmed
against the next paint, not by polling at a coarse interval); every request with its
start, its wait, its size over the wire and decoded, protocol, whether it came from cache,
and `cf-cache-status`; total script time and the long tasks on the main thread between
navigation and content drawn; time spent inflating and parsing the `*.bin` files if it can
be separated; connection setup (DNS, TCP, TLS) per origin.

From these, split each focus scenario's time to content drawn into phases that add up:
document, scripts (download, then evaluate and hydrate), index (`manifest.bin`) and data
files (per level of the request chain), inflate and parse, render. Name the largest.

Run each cell enough times to give a median and a spread (minimum, median, 90th
percentile, maximum); the owner's word is "consistently", so the spread matters as much as
the median. Note the container's CPU limit from `/sys/fs/cgroup/cpu.max` and the round
trip to the Cloudflare edge it reaches (`cf-ray` suffix), since `direct` is a
datacenter-grade connection and says little about a home.

## The matrix

Page kinds and scenarios (choose concrete addresses that exist on the live site; list them
in the result):

- **home**: `/` as it is now (off-season, December 2026). Note what the page shows in
  this state and that an in-season state cannot be observed live.
- **teams**: `/teams` default (current season); switched to a past season; and each of its
  tabs or views that loads more data (insights, figures, whatever exists).
- **team**: a strong long-lived team (for example 254), the owner's team 6238, a team with
  little history; default address and a `/team/{n}/{year}` address for a past year; any
  tab that loads more data.
- **event**: a finished 2026 event of ordinary size, a championship division or other
  large event, an event of a past year (served from the `hist/` files), an offseason
  event; each tab that loads more data (the simulation tab runs a worker: time it
  separately).
- **match**: a qualification match and a playoff match of a 2026 event, and a match of a
  past year.
- **events**, **matches**, **compare** (empty and with teams chosen), **blog** (index and
  one post), **docs** (each of the three), **not-found** (an address that does not exist,
  and a team-shaped address for a team that does not exist): one scenario each is enough
  unless the page plainly has more.

Load modes: `cold`, `repeat`, `in-site` (for in-site, start from a page a visitor would
really come from: home to teams, teams to team, team to event, event to match, and back).

Network profiles: all three for the focus page kinds (home, teams, team, event, match) in
`cold` and `repeat`; `direct` and `broadband` are enough for the rest and for `in-site`.

Also record once, for the result: the same focus scenarios with JavaScript's work removed
from the picture as far as possible (for instance the time at which all data needed had
arrived versus content drawn), so the report can say how much is network and how much is
script and rendering.

## The result's shape

1. A summary table: one row per scenario, columns for each load mode and network profile,
   the median time to content drawn (and the 90th percentile), with the cells over 250 ms
   evident from the figures.
2. Per focus scenario: the measured request chain (a table: request, size, start, end,
   what it waited for, cache state), the phase split, the long tasks.
3. Method: tool versions, definitions of content drawn per page kind, run counts, date and
   Pacific time of the runs, known limits of the measurement.
4. Anything odd met on the way (a request to the mirror's server, a failed read, a
   redirect, a file fetched twice, a request that blocks for no evident reason), stated as
   an observation.
