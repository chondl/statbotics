# Page load harness

Browser measurements of the live site for the page load performance assessment. The
result they feed is [A-measurements.md](../orchestration/results/A-measurements.md).

## What it uses

- Chromium from the Playwright install of `playwright-cli`
  (`~/.cache/ms-playwright/chromium-1255/chrome-linux-arm64/chrome`, Chrome for Testing
  159.0.8154.6), driven by the Playwright library that ships with `playwright-cli`
  (`/usr/local/lib/node_modules/@playwright/cli/node_modules/playwright-core`). Nothing is
  installed.
- Node 24.

## Files

- `scenarios.js`: the scenarios, the in-site moves, the in-page actions, the network
  profiles, and the predicate that defines content drawn for each page kind.
- `initscript.js`: injected before any page script. Times content drawn with a
  MutationObserver and the end of the next frame, and records paint entries, LCP, long
  tasks, long animation frames, each `*.bin` body and the `JSON.parse` that consumed it,
  IndexedDB `put` calls and Web Worker messages.
- `run.js`: the runner. One browser at a time; one JSON record per navigation, move or
  action in `data/`.
- `trace.js`: turns a Chromium trace into main-thread time by kind of work.
- `report.js`: computes every figure in the result from `data/*.json` and writes it
  between the `<!-- gen:… -->` markers of the result file.
- `campaign.sh`: the full campaign, in the order it was run. Its log is `campaign.log`.
- `explore.js`, `links.js`, `peek.js`, `colo.js`, `progress.js`: helpers to choose
  addresses, read one record, list Cloudflare data centres over time, and count
  progress. They are not part of the measurement.

## Running it again

```
node harness/run.js loads team-254 broadband 3          # one scenario, 3 runs
node harness/run.js loads focus phone 7 cold,repeat     # chosen load modes
node harness/run.js insite all direct 7
node harness/run.js actions all direct 5
node harness/run.js trace focus phone 3
sh harness/campaign.sh > harness/campaign.log 2>&1      # everything
node harness/report.js                                  # refresh the result's figures
```

(paths relative to the project folder). A new run overwrites the record of the same
scenario, load mode, profile and run number; move `data/` aside first to keep an older
campaign. `START_RUN=10` numbers runs from 10 to add runs beside existing ones.
`peek.js data/<record>.json` prints one record's timeline.

The runner sends only the page's own traffic (GET requests, plus the analytics beacons
the page itself sends). Keep one runner at a time: two browsers at once disturb each
other's timings.
