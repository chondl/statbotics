from src import settings

# GLOBAL

# PROD must be exactly "True" or "False"; anything else refuses (F5.1).
PROD = settings.mode() == "production"

# Required on the server, not in a reprocess job (settings.REQUIRED_JOB): read
# at call time, so a job imports this module without it. In production a
# missing one raises naming it; 8001 emulates the data server locally.
# The ETL self-trigger (update_curr_year_background, the freshness ping probe)
# HTTP-calls BACKEND_URL to reach the data router. In the original multi-service
# layout the data router was a separate service; on the single-container mirror
# it is the SAME service, so BACKEND_URL must point at the mirror's own backend
# (set the env var to the run.app URL), not upstream api.statbotics.io — else the
# self-trigger hits the wrong host and ingestion never runs.
def backend_url() -> str:
    return settings.required("BACKEND_URL")

# CONFIG

# The current season. The publishing path (src/google/storage.py,
# src/data/main.py, src/data/router.py, src/data/trailing.py, src/site/home.py)
# reads it as `constants.CURR_YEAR` at call time, so the rollover rehearsal
# tests (tests/test_rollover_rehearsal.py) can set it; do not copy it into a
# module-level name there.
# The first line is the code's season, which season prep edits and which the
# rig, the location script and `settings._code_season` read as the text
# `CURR_YEAR = <season>`. The second is the season in force: the setting
# CURRENT_SEASON when it is set (the match-day rehearsal), else the code's;
# a malformed value stops the import naming the setting.
CURR_YEAR = 2027
CURR_YEAR: int = settings.current_season(CURR_YEAR)
# A process given the rehearsal's settings (CURRENT_SEASON, TBA_URL or CLOCK_PLAN) and any
# bucket, row store or Sentry project but the rehearsal's own stops here, naming the setting.
# Every pipeline process imports this module; with no rehearsal setting it does nothing.
settings.refuse_outside_the_rehearsal()
DISABLE_GCS = False
# The GLOBAL hist epoch, stamped into the manifest's hist_epoch. A past year
# resolves under its year epoch, max(manifest hist_epochs[year] ?? 0,
# hist_epoch) (src/google/year_path.py). A data change to a past year no
# longer needs a bump: year_epoch.publish_past_year moves just that year to a
# new year epoch. Bump this only for a renderer change across all years, and
# then to at least /info HIST_EPOCH_NEXT_MIN (above max(hist_epochs)), or the
# years already advanced keep their older render. A bump leaves every past
# season without files under the new epoch: its pages show the status line
# until that season is reprocessed (make reprocess-year YEAR=<year>). The daily
# TBA sweep does NOT refill them (it reprocesses a year only on a TBA 200).
# Bumped to 2 on 2026-07-30: the 2025 hist blobs still held pre-offseason
# renders, then immutable within an epoch.
HIST_EPOCH = 2

# There is no relational database. Serving and persistence are
# DuckDB-over-Parquet + GCS blobs (DB retirement, completed 2026-07-27).
# There is deliberately no DISABLE_DB flag: a flag with exactly one legal
# value is not configuration, it is a trap for whoever sets it the other way.

# MISC

EPS = 1e-6
