"""The measurement's settings, applied before any `src` import.

The pipeline runs in local mode over the recorded Saturday: TBA is the match-day stand-in's
timeline over the recording, mounted on the TBA session (no network), and Google's storage is
the suite's in-memory bucket seeded from production's past seasons as `make matchday-fetch`
copied them. Being given `TBA_URL` and `CURRENT_SEASON` makes the process a rehearsal process,
so `site_store.R2Mirror` opens only the rehearsal's two R2 buckets
(`settings.rehearsal_r2_bucket`), and the settings guard holds the row store's address to the
rehearsal's.

Given from outside, each required (a missing one raises KeyError naming it):

- `MEASURE_DATA`: the folder holding `recording/` and `production/` (matchday-fetch's layout).
- `MEASURE_INSTANCE`: the instance's label, written into every figure (e.g. `1vcpu-2gib`).
- `MEASURE_R2`: `r2` (write and read the rehearsal's site bucket under `measure/`) or `none`.
  With `r2`: `MEASURE_R2_ACCOUNT_ID`, `MEASURE_R2_KEY_ID`, `MEASURE_R2_SECRET`, kept under
  their own names so no pipeline code reads them as its R2 settings.
- `MEASURE_ROWS`: `send` (the rehearsal's row store at `ROW_STORE_URL` with `ROW_STORE_TOKEN`)
  or `fake` (the suite's in-memory row store).
- `MEASURE_ASK`: `stand-in` (a cycle's asking is timed over the network against the
  rehearsal's stand-in at `MEASURE_STAND_IN_URL` with `MEASURE_STAND_IN_KEY`) or `none`.
"""
import os
import tempfile
from datetime import datetime, timezone

DAY = "2026-03-21"
SEASON = 2026
STAND_IN = "http://stand-in.measure.invalid/api/v3/"
# The busy stretch of the per-score work (23 scores from 23 events, 12:09 to 12:14 PT): TBA as
# it stood 1 s before the stretch (A) and at its end (B), the calendar clock at B for both;
# the start of the day 30 minutes before its first appearance.
TBA_A = datetime(2026, 3, 21, 19, 8, 55, tzinfo=timezone.utc)
TBA_B = datetime(2026, 3, 21, 19, 13, 55, tzinfo=timezone.utc)
DAY_START = datetime(2026, 3, 21, 12, 10, 21, tzinfo=timezone.utc)
# The week-1 score of the per-score work: one score moves the season's averages, so every
# row and every event file changes.
WEEK1_DAY = "2026-03-07"
WEEK1_MATCH = "2026miche_qm25"
# A moment after the competition season (every season event as recorded) and before
# 2026bc starts on 05-29: the stand-in refuses that event's matches, scored with no
# post_result_time (`timeline.Unposted`), from then on.
SEASON_END = datetime(2026, 5, 28, tzinfo=timezone.utc)
# The rehearsal's site bucket and the prefix every object of the measurement goes under; the
# prefix is removed at the end of each run.
R2_BUCKET = "statbotics-matchday-site"
R2_PREFIX = "measure/"
# The rehearsal's row store (matchday.env's MATCHDAY_ROW_STORE_URL).
ROW_STORE_URL = "https://api-matchday-statbotics.popcornpenguins.com"
# How many objects the pipeline writes at once (storage.UPLOAD_WORKERS).
WRITE_WORKERS = 32
READ_WORKERS = 8


def apply(clean: bool = False) -> None:
    """The fixed settings of the measurement, then the checks of the given ones. `clean`
    (the removal of measure/) needs only the R2 key: `MEASURE_R2=r2` and its three names."""
    if clean:
        os.environ["MEASURE_R2"] = "r2"
        for name in ("MEASURE_R2_ACCOUNT_ID", "MEASURE_R2_KEY_ID", "MEASURE_R2_SECRET"):
            os.environ[name]  # noqa: B018
        os.environ.update({"PROD": "False", "CURRENT_SEASON": str(SEASON), "TBA_URL": STAND_IN,
                           "TBA_AUTH_KEY": "measure-local", "SENTRY_DSN": ""})
        return
    for name in ("MEASURE_DATA", "MEASURE_INSTANCE", "MEASURE_R2", "MEASURE_ROWS", "MEASURE_ASK", "MEASURE_VCPU"):
        os.environ[name]  # noqa: B018 - raises KeyError naming a missing setting
    if os.environ["MEASURE_ASK"] not in ("stand-in", "none"):
        raise ValueError(f"MEASURE_ASK is {os.environ['MEASURE_ASK']!r}, not stand-in or none")
    if os.environ["MEASURE_ASK"] == "stand-in":
        for name in ("MEASURE_STAND_IN_URL", "MEASURE_STAND_IN_KEY"):
            os.environ[name]  # noqa: B018
    if os.environ["MEASURE_R2"] not in ("r2", "none"):
        raise ValueError(f"MEASURE_R2 is {os.environ['MEASURE_R2']!r}, not r2 or none")
    if os.environ["MEASURE_ROWS"] not in ("send", "fake"):
        raise ValueError(f"MEASURE_ROWS is {os.environ['MEASURE_ROWS']!r}, not send or fake")
    if os.environ["MEASURE_R2"] == "r2":
        for name in ("MEASURE_R2_ACCOUNT_ID", "MEASURE_R2_KEY_ID", "MEASURE_R2_SECRET"):
            os.environ[name]  # noqa: B018
    if os.environ["MEASURE_ROWS"] == "send":
        os.environ["ROW_STORE_TOKEN"]  # noqa: B018
    tmp = os.path.join(tempfile.gettempdir(), "watcher-measure")
    os.makedirs(os.path.join(tmp, "tba-cache"), exist_ok=True)
    os.environ.update({
        "PROD": "False",
        "CURRENT_SEASON": str(SEASON),
        "TBA_URL": STAND_IN,
        "TBA_AUTH_KEY": "measure-local",
        "TBA_CACHE_DIR": os.path.join(tmp, "tba-cache"),
        "GCS_BUCKET": "measure-local",
        "SENTRY_DSN": "",
        "DUCKDB_SYNC_TTL": "0",
        "PUBLISH_READ_RETRY_S": "0,0,0",
        "ROW_STORE_URL": ROW_STORE_URL if os.environ["MEASURE_ROWS"] == "send" else "http://row-store.measure.invalid",
        "ROW_STORE_SEND_BUDGET_S": "3600",
    })
    if os.environ["MEASURE_ROWS"] == "fake":
        os.environ["ROW_STORE_TOKEN"] = "measure-fake"
    for name in ("R2_ACCOUNT_ID", "R2_ACCESS_KEY_ID", "R2_SECRET_ACCESS_KEY", "R2_BUCKET", "R2_PRIVATE_BUCKET",
                 "CLOCK_PLAN"):
        os.environ.pop(name, None)
