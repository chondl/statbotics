"""The match-day watcher's size and speed, measured with the existing pipeline code (the
watcher plan's unit 1). `python -m watcher_measure serve` is the container's entry: it
rebuilds at once, answers `/status`, and runs the measurement on `POST /run`.
`python -m watcher_measure run` does the same in one process, with no server.

What it measures and why is in
docs/superpowers/research/2026-12-23-match-day-watcher/measurements.md."""
