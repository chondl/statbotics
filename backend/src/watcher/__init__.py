"""The match-day watcher (docs/superpowers/specs/2026-12-23-match-day-watcher-design.md).

A package of its own: no module of the tick (`backend/main.py`, `src/data`, `src/site`,
`src/google`, `src/row_store`) imports it (`tests/test_watcher_isolation.py`).
"""
