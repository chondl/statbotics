"""The server's settings, read from the environment (interfaces 1.1).

Standard library only: the image's start command runs
``python3 -m src.settings --check server`` before gunicorn.

- ``mode()``: ``PROD == "True"`` is production, ``"False"`` local; unset or
  anything else raises ``MissingSetting("PROD")`` (F5.1). Tests set
  ``PROD=False`` in ``tests/conftest.py`` before any ``src`` import.
- ``required(name)``: a setting the service or a job must hold. In production
  an unset or empty one raises ``MissingSetting(name)``; in local mode it takes
  its ``LOCAL_DEFAULTS`` entry (``""`` when it has none). A ``SECONDS`` setting
  that is not a number of seconds above 0 raises too (``send_budget_s``), and
  ``--check`` prints it ``malformed setting: <name>``.
- ``tunable(name)``: a setting with a default that holds everywhere. The
  roll sets ``ROLL_TUNABLES`` from the rig's ship.env (``--list roll``).
- ``SET_BY_ROLL`` are set by the roll's ``--update-env-vars`` and
  ``SET_BY_ROLL_SECRETS`` by its ``--update-secrets``; ``--list service``,
  what the live service must hold before a roll, leaves out both.
- The match-day rehearsal's three settings, each unset in production, where
  each is the value it replaces: ``CURRENT_SEASON`` (``current_season``),
  ``TBA_URL`` (``tba_url``) and ``CLOCK_PLAN`` (``src/clock.py``). A value
  that is set and malformed raises ``BadSetting`` naming the setting where it
  is read, and ``--check`` refuses it before the server starts.
- The rehearsal's isolation guards (the rehearsal's design, "How isolation is
  proven"). A process given any of the three rehearsal settings is a rehearsal
  process. Its R2 key reaches every R2 bucket of the account, so the
  credential does not keep it from production's buckets; these do:
  ``rehearsal_problems`` (in production mode, each bucket, the row store's
  address and the Sentry project it is given must be the rehearsal's own, as
  ``backend/matchday/matchday.env`` names them; ``--check`` and the import of
  ``src.constants`` refuse otherwise) and ``rehearsal_r2_bucket`` (the one
  place an R2 bucket is opened, ``site_store.R2Mirror``, refuses any bucket
  but the rehearsal's two). With no rehearsal setting neither reads anything,
  and production behaves as before.
- The match-day watcher's settings: ``ROW_STORE_RECORDS`` (``records_store``:
  where the row store's last-sent records and ledger are kept, ``google`` or
  ``r2``; required with no default in production: every roll and job sets
  ``google``, the watcher's settings ``r2``), the
  ``WATCHER_TUNABLES`` (``watcher_setting``), and ``REQUIRED_WATCHER``, which
  ``--check watcher`` checks (with ``ROW_STORE_RECORDS=r2``); ``WATCHER_PASSED``,
  which ``--list watcher`` prints and the rig gives: what the grant passes at each start.
- The refusal (the watcher-in-production plan, interface 2): ``refuse_when_watcher_writes(entry)``
  raises ``WatcherWrites`` under ``WATCHER_RUNS=starter``, which the Makefile derives from
  ``DATA_WRITER=watcher`` and gives the roll (``ROLL_TUNABLES``) and every job (``JOB_TUNABLES``).
- ``SEASON_WIDE_FIELDS`` (``season_wide_left_out``): ``embedded`` by default, ``left_out``
  only in a rehearsal process (``rehearsal_problems`` refuses it elsewhere), from ship 1 of
  the season-file design to ship 3.
"""

import os
import re
import sys
from pathlib import Path
from typing import Dict, Literal, Optional, Tuple


class MissingSetting(Exception):
    """A required setting is unset; ``str(e)`` names it."""


class BadSetting(Exception):
    """A setting holds a value it cannot have (a malformed ``CLOCK_PLAN``, a
    ``CURRENT_SEASON`` out of range); ``str(e)`` names the setting and what is wrong."""


REQUIRED_SERVICE: Tuple[str, ...] = (
    "PROD",
    "GCS_BUCKET",
    "TBA_AUTH_KEY",
    "R2_ACCOUNT_ID",
    "R2_ACCESS_KEY_ID",
    "R2_SECRET_ACCESS_KEY",
    "R2_BUCKET",
    "R2_PRIVATE_BUCKET",
    "SENTRY_DSN",
    "BACKEND_URL",
    "RELEASE_COMMIT",
    # The row store (docs/superpowers/plans/2026-12-17-server-on-cloudflare-interfaces.md,
    # sections 1 and 16): where the pipeline sends a publish's changed rows, and the bearer
    # token the API Worker checks. The step always sends from phase 3 on.
    "ROW_STORE_URL",
    "ROW_STORE_TOKEN",
    # The most one send to the row store may take (send_budget_s), set by every roll from
    # the routing switch (DEPLOY.md §3, "The row store"): no default in production.
    "ROW_STORE_SEND_BUDGET_S",
    # Where the row store's last-sent records and ledger are kept (records_store): `google`
    # for the tick and its jobs, set by every roll and every job's settings; no default in
    # production.
    "ROW_STORE_RECORDS",
)
REQUIRED_JOB: Tuple[str, ...] = tuple(
    n for n in REQUIRED_SERVICE if n not in ("BACKEND_URL", "RELEASE_COMMIT")
)
SET_BY_ROLL: Tuple[str, ...] = (
    "RELEASE_COMMIT",
    "SENTRY_DSN",
    "R2_PRIVATE_BUCKET",
    "ROW_STORE_URL",
    # The server's own address (interfaces 16.9): the pipeline's own calls go there, never
    # through an API address, whichever Worker answers the API addresses.
    "BACKEND_URL",
    "ROW_STORE_SEND_BUDGET_S",
    "ROW_STORE_RECORDS",
)
# Attached by the roll's --update-secrets from Google's secret store.
SET_BY_ROLL_SECRETS: Tuple[str, ...] = ("ROW_STORE_TOKEN",)

TUNABLE_DEFAULTS: Dict[str, str] = {
    "DUCKDB_SYNC_TTL": "30",
    "TBA_CACHE_DIR": "/tmp/tba-cache",
    "REFRESH_TBA": "",
    "PUBLISH_READ_RETRY_S": "5,10,20",
    "SENTRY_ERRORS_PER_DAY": "10",
    "SENTRY_ERRORS_PER_RUN": "20",
    # Seconds between the progress lines of an open run (the run lines design).
    "RUN_PROGRESS_S": "60",
    # Progress lines one process sends in a UTC day at most, apart from the
    # start, finish and skip lines' RUN_LINES_PER_DAY (one run open all day
    # sends 1,440).
    "RUN_PROGRESS_LINES_PER_DAY": "1500",
    # The API latency lines (docs/superpowers/specs/2026-12-15-api-latency-lines-design.md;
    # the evidence for each default is in DEPLOY.md §7). Set by the roll from ship.env.
    "API_SLOW_S": "1.0",
    "API_SUMMARY_S": "300",
    "API_STALL_S": "5",
    "API_LINES_PER_DAY": "5000",
    "API_STALLS_PER_DAY": "100",
    # The Cloud Run revision, which Cloud Run sets in every instance; empty in
    # local runs and tests.
    "K_REVISION": "",
    # The row store's send (interfaces 5): rows per batch, the pause after each, the
    # waits before each retry, and each call's time-out.
    "ROW_STORE_BATCH_ROWS": "500",
    "ROW_STORE_PAUSE_S": "0.05",
    "ROW_STORE_RETRY_S": "1",
    "ROW_STORE_TIMEOUT_S": "10",
    # Rows a publish did not build, built after its check and compared with the record
    # (send.check_sample): about 50 ms of building on the 2026 season.
    "ROW_STORE_CHECK_SAMPLE": "50",
    # The calendar clock's plan (src/clock.py; the match-day rehearsal's design, "The
    # clock plan"): empty is the wall clock, as in production; a malformed plan is
    # BadSetting, refused by --check.
    "CLOCK_PLAN": "",
    # The address every TBA read starts with (src/tba/main.py, read through tba_url()).
    "TBA_URL": "https://www.thebluealliance.com/api/v3/",
    # The watcher's intervals (the match-day watcher's design details, "Interfaces between
    # the units"), read through watcher_setting(); tests set them small.
    "WATCHER_CYCLE_S": "30",
    "WATCHER_NEAR_DAYS": "7",
    "WATCHER_MID_DAYS": "60",
    "WATCHER_MID_S": "300",
    "WATCHER_FAR_S": "1800",
    "WATCHER_ENDED_S": "300",
    # The write right lasts WATCHER_LEASE_S from its last renewal, renewed every
    # WATCHER_RENEW_S from a thread of its own (src/watcher/grant.py): at most a third of
    # the lease, so two renewals may go unanswered while writes go on.
    "WATCHER_LEASE_S": "60",
    "WATCHER_RENEW_S": "10",
    "WATCHER_BLIND_S": "145",
    # Where the match-day watcher is configured to run, for the failure check and /info
    # (watcher_runs): `none` (production while the tick writes: no watcher source is judged
    # or shown), `plain` (the plain process: the source watcher), `starter` (the watcher
    # in Cloudflare's containers: the sources watcher, watcher-nightly and starter; in
    # production every writing entry point then refuses, refuse_when_watcher_writes). In
    # production the roll and every job are given it, derived by the Makefile from DATA_WRITER.
    "WATCHER_RUNS": "none",
    # The cycle lines one watcher process sends in a UTC day at most (a day of 30 s
    # cycles), apart from RUN_LINES_PER_DAY.
    "WATCHER_CYCLE_LINES_PER_DAY": "2880",
    # The files writer's uploads run in a process of their own, this many puts at a time
    # (src/watcher/uploads.py): an upload is bound by R2's put time, not by the processor,
    # so many at once; 128 to start, set from the measurement of 32, 64 and 128.
    "WATCHER_UPLOAD_WORKERS": "128",
    # The watcher's own row batches and the pause after each (the tick keeps
    # ROW_STORE_BATCH_ROWS and ROW_STORE_PAUSE_S): at most the row store's 1,000 rows a
    # batch (api-worker/src/row_store.ts, MAX_BATCH_ROWS); the tick's values until the timed
    # sends of 500 and 1,000 rows a batch to the rehearsal's row store set them.
    "WATCHER_ROW_BATCH_ROWS": "500",
    "WATCHER_ROW_PAUSE_S": "0.05",
}
# The watcher's tunables, each passed by the grant at every start (`--list watcher`).
WATCHER_TUNABLES: Tuple[str, ...] = (
    "WATCHER_CYCLE_S",
    "WATCHER_NEAR_DAYS",
    "WATCHER_MID_DAYS",
    "WATCHER_MID_S",
    "WATCHER_FAR_S",
    "WATCHER_ENDED_S",
    "WATCHER_LEASE_S",
    "WATCHER_RENEW_S",
    "WATCHER_BLIND_S",
    "WATCHER_CYCLE_LINES_PER_DAY",
    "WATCHER_UPLOAD_WORKERS",
    "WATCHER_ROW_BATCH_ROWS",
    "WATCHER_ROW_PAUSE_S",
)
# Those that count whole days, lines, puts or rows; the rest are seconds above 0.
WATCHER_WHOLE: Tuple[str, ...] = (
    "WATCHER_NEAR_DAYS",
    "WATCHER_MID_DAYS",
    "WATCHER_CYCLE_LINES_PER_DAY",
    "WATCHER_UPLOAD_WORKERS",
    "WATCHER_ROW_BATCH_ROWS",
)
# The most a whole-number watcher setting may be: the row store refuses a batch of more
# than 1,000 rows.
WATCHER_MOST: Dict[str, int] = {"WATCHER_ROW_BATCH_ROWS": 1000}

# What a watcher process must hold (`python3 -m src.settings --check watcher`): no Google
# setting (the watcher keeps its state in the private R2 bucket and holds no Google
# credential), and ROW_STORE_RECORDS, which must be r2.
REQUIRED_WATCHER: Tuple[str, ...] = (
    "PROD",
    "TBA_AUTH_KEY",
    "R2_ACCOUNT_ID",
    "R2_ACCESS_KEY_ID",
    "R2_SECRET_ACCESS_KEY",
    "R2_BUCKET",
    "R2_PRIVATE_BUCKET",
    "SENTRY_DSN",
    "RELEASE_COMMIT",
    "ROW_STORE_URL",
    "ROW_STORE_TOKEN",
    "ROW_STORE_SEND_BUDGET_S",
    "ROW_STORE_RECORDS",
)
# What the grant passes a watcher at every start (`--list watcher`), the one definition the
# rig reads too (matchday_watcher.watcher_settings): the required settings, the tunables, and
# SEASON_WIDE_FIELDS last, so the rehearsal's value reaches the watcher's container.
WATCHER_PASSED: Tuple[str, ...] = REQUIRED_WATCHER + WATCHER_TUNABLES + ("SEASON_WIDE_FIELDS",)
# The tunables the roll sets from ship.env (`--list roll`), so changing one is
# a one-line change to ship.env and a ship.
ROLL_TUNABLES: Tuple[str, ...] = (
    "API_SLOW_S",
    "API_SUMMARY_S",
    "API_STALL_S",
    "API_LINES_PER_DAY",
    "API_STALLS_PER_DAY",
    "RUN_PROGRESS_LINES_PER_DAY",
    # The row store's batch and pause (the plan's decision 19): the timing rule may
    # change them, by ship.env and a ship.
    "ROW_STORE_BATCH_ROWS",
    "ROW_STORE_PAUSE_S",
    # Where a watcher runs, derived by the Makefile from DATA_WRITER (the watcher-in-production
    # plan, interface 1): none under tick, starter under watcher, which turns the refusal on.
    "WATCHER_RUNS",
)
# The tunables every Cloud Run job of the server is given beside REQUIRED_JOB (`--list job`):
# WATCHER_RUNS, so a job refuses to write under DATA_WRITER=watcher as the server does.
JOB_TUNABLES: Tuple[str, ...] = ("WATCHER_RUNS",)

LOCAL_DEFAULTS: Dict[str, str] = {
    "GCS_BUCKET": "site_dev_v1",
    "BACKEND_URL": "http://localhost:8001",
    "R2_PRIVATE_BUCKET": "statbotics-private-local",
    "SENTRY_DSN": "",
    "RELEASE_COMMIT": "0" * 40,
    "TBA_AUTH_KEY": "",
    "ROW_STORE_URL": "http://localhost:8787",
    "ROW_STORE_TOKEN": "",
    "ROW_STORE_SEND_BUDGET_S": "15",
    "ROW_STORE_RECORDS": "google",
}
# Settings that must be a number of seconds above 0 wherever they are set.
SECONDS: Tuple[str, ...] = ("ROW_STORE_SEND_BUDGET_S",)


def mode() -> Literal["production", "local"]:
    value = os.environ.get("PROD")
    if value == "True":
        return "production"
    if value == "False":
        return "local"
    raise MissingSetting("PROD")


def required(name: str) -> str:
    production = mode() == "production"
    value = os.environ.get(name)
    if value:
        return value
    if production:
        raise MissingSetting(name)
    return LOCAL_DEFAULTS.get(name, "")


def tunable(name: str) -> str:
    value = os.environ.get(name)
    return TUNABLE_DEFAULTS[name] if value is None else value


FIRST_SEASON = 2002
_SEASON = re.compile(r"[0-9]{4}")
_TBA_URL = re.compile(r"https?://[A-Za-z0-9.-]+(:[0-9]+)?/(.+/)?api/v3/")


def _season_problem(code_value: int) -> Optional[str]:
    value = os.environ.get("CURRENT_SEASON")
    if value is None:
        return None
    if _SEASON.fullmatch(value) and FIRST_SEASON <= int(value) <= code_value:
        return None
    return f"CURRENT_SEASON: {value!r} is not a season from {FIRST_SEASON} to {code_value}"


def current_season(code_value: int) -> int:
    """The current season: the setting ``CURRENT_SEASON`` when it is set, else
    ``code_value`` (the season ``constants.py`` names, which season prep edits). A set
    value must be four digits from 2002 to ``code_value``; anything else (empty
    included) raises ``BadSetting`` naming the setting."""
    problem = _season_problem(code_value)
    if problem is not None:
        raise BadSetting(problem)
    value = os.environ.get("CURRENT_SEASON")
    return code_value if value is None else int(value)


def _tba_url_problem() -> Optional[str]:
    value = tunable("TBA_URL")
    if _TBA_URL.fullmatch(value):
        return None
    return f"TBA_URL: {value!r} is not an http or https address ending in /api/v3/"


def tba_url() -> str:
    """The address every TBA read starts with: the tunable ``TBA_URL``. It must be an
    http or https address of a host whose path ends ``/api/v3/``; anything else raises
    ``BadSetting`` naming the setting."""
    problem = _tba_url_problem()
    if problem is not None:
        raise BadSetting(problem)
    return tunable("TBA_URL")


# --- The rehearsal's isolation guards ----------------------------------------------------
# The settings that make a process a rehearsal process, each unset in production.
REHEARSAL_SETTINGS: Tuple[str, ...] = ("CLOCK_PLAN", "CURRENT_SEASON", "TBA_URL")
# The rehearsal's names, a data file the image holds with the rest of backend/ (read, never
# imported: nothing in src imports the rehearsal's code).
REHEARSAL_NAMES_FILE = Path(__file__).resolve().parent.parent / "matchday" / "matchday.env"
# Each setting a rehearsal process may be given only as the rehearsal's own value, and the
# name in matchday.env that holds that value. SENTRY_DSN is compared by its project (the
# address's last part), so the DSN's key is never printed.
REHEARSAL_OWN: Dict[str, str] = {
    "GCS_BUCKET": "MATCHDAY_GCS_BUCKET",
    "R2_BUCKET": "MATCHDAY_R2_BUCKET",
    "R2_PRIVATE_BUCKET": "MATCHDAY_R2_PRIVATE_BUCKET",
    "ROW_STORE_URL": "MATCHDAY_ROW_STORE_URL",
    "SENTRY_DSN": "MATCHDAY_SENTRY_PROJECT_ID",
}
# Every bucket name the rehearsal owns starts so (deploy.sh's matchday_name applies the same
# rule), so a wrong line in matchday.env cannot open a production bucket either.
REHEARSAL_PREFIX = "statbotics-matchday"


def rehearsal() -> bool:
    """Whether this process was given any of the rehearsal's settings."""
    return any(name in os.environ for name in REHEARSAL_SETTINGS)


def _rehearsal_given() -> str:
    return ", ".join(n for n in REHEARSAL_SETTINGS if n in os.environ)


def rehearsal_names() -> Dict[str, str]:
    """The ``NAME=value`` lines of ``matchday.env``, each value ``REHEARSAL_OWN`` reads
    checked present, each bucket checked to be a ``statbotics-matchday`` name. A file or a
    name that is absent raises ``BadSetting`` naming it."""
    if not REHEARSAL_NAMES_FILE.is_file():
        raise BadSetting(f"{_rehearsal_given()}: set, but the rehearsal's names {REHEARSAL_NAMES_FILE} are absent")
    names: Dict[str, str] = {}
    for line in REHEARSAL_NAMES_FILE.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            name, sep, value = line.partition("=")
            if not sep:
                raise BadSetting(f"{REHEARSAL_NAMES_FILE}: not NAME=value: {line!r}")
            names[name] = value
    for own in REHEARSAL_OWN.values():
        if not names.get(own):
            raise BadSetting(f"{REHEARSAL_NAMES_FILE}: {own} is absent or empty")
    if not names.get("MATCHDAY_INPUTS_BUCKET"):
        raise BadSetting(f"{REHEARSAL_NAMES_FILE}: MATCHDAY_INPUTS_BUCKET is absent or empty")
    for own in ("MATCHDAY_GCS_BUCKET", "MATCHDAY_R2_BUCKET", "MATCHDAY_R2_PRIVATE_BUCKET"):
        if not names[own].startswith(REHEARSAL_PREFIX):
            raise BadSetting(f"{REHEARSAL_NAMES_FILE}: {own}={names[own]!r} is not a {REHEARSAL_PREFIX} name")
        # The inputs bucket shares the prefix and is never emptied or written but runs/.
        if names[own] == names["MATCHDAY_INPUTS_BUCKET"]:
            raise BadSetting(f"{REHEARSAL_NAMES_FILE}: {own} names the inputs bucket {names[own]!r}")
    return names


def _dsn_project(dsn: str) -> str:
    return dsn.rstrip("/").rsplit("/", 1)[-1]


def rehearsal_problems() -> Tuple[str, ...]:
    """``SEASON_WIDE_FIELDS`` set to a value it cannot have, or to ``left_out`` in a process
    that is not a rehearsal process (in either mode); then, in production mode, for a
    rehearsal process: each of ``REHEARSAL_OWN`` that is set (empty included) and is not the
    rehearsal's own value, one line naming the setting. A setting that is unset is not
    given; ``required`` refuses it where it is read. Empty for a process with no rehearsal
    setting and no ``SEASON_WIDE_FIELDS``, which reads no names file here."""
    season_wide = _season_wide_problem()
    problems = [] if season_wide is None else [season_wide]
    if not rehearsal() or os.environ.get("PROD") != "True":
        return tuple(problems)
    names = rehearsal_names()
    for setting, own in REHEARSAL_OWN.items():
        if setting not in os.environ:
            continue
        value = os.environ[setting]
        if setting == "SENTRY_DSN":
            if _dsn_project(value) != names[own]:
                problems.append(f"SENTRY_DSN: its project {_dsn_project(value)!r} is not the rehearsal's"
                                f" {names[own]!r} ({own} in matchday.env), and {_rehearsal_given()} is set")
        elif value != names[own]:
            problems.append(f"{setting}: {value!r} is not the rehearsal's {names[own]!r} ({own} in matchday.env),"
                            f" and {_rehearsal_given()} is set")
    return tuple(problems)


# --- SEASON_WIDE_FIELDS (the season-file design, "Steps to production and to the rehearsal")
# Whether a live season's event and team files carry the old fields, the season-wide
# figures that make one score rewrite files about other events and teams: ``embedded``
# (production, as before: no production process is given the setting, the tick's and a
# production watcher's alike, so the release alone decides what they write, byte-equal) or
# ``left_out`` (the rehearsal until ship 3; the writers then
# leave them out and render no event or team file for a season-wide change alone). Every
# writer reads the module attribute at call time (``season_wide_left_out``), so a test sets
# it with ``monkeypatch.setattr``; the environment sets it at import. ``left_out`` is
# refused in any process that is not a rehearsal process (``rehearsal_problems``: the
# check, and the import of ``src.constants``), so production cannot run with it. Removed at
# ship 3, when every process writes as ``left_out`` does.
SEASON_WIDE_VALUES: Tuple[str, ...] = ("embedded", "left_out")
SEASON_WIDE_FIELDS: str = os.environ.get("SEASON_WIDE_FIELDS", "embedded")


def _season_wide_problem() -> Optional[str]:
    value = os.environ.get("SEASON_WIDE_FIELDS")
    if value is None:
        return None
    if value not in SEASON_WIDE_VALUES:
        return f"SEASON_WIDE_FIELDS: {value!r} is not one of {', '.join(SEASON_WIDE_VALUES)}"
    if value == "left_out" and not rehearsal():
        return (
            "SEASON_WIDE_FIELDS: 'left_out' leaves the season-wide figures out of the live seasons' files,"
            f" which only a rehearsal process may do, and none of {', '.join(REHEARSAL_SETTINGS)} is set"
        )
    return None


def season_wide_left_out() -> bool:
    """Whether the writers leave the old fields out of the live seasons' files: the module
    attribute ``SEASON_WIDE_FIELDS``, read now. Another value raises ``BadSetting`` naming
    the setting."""
    if SEASON_WIDE_FIELDS == "embedded":
        return False
    if SEASON_WIDE_FIELDS == "left_out":
        return True
    raise BadSetting(f"SEASON_WIDE_FIELDS: {SEASON_WIDE_FIELDS!r} is not one of {', '.join(SEASON_WIDE_VALUES)}")


def refuse_outside_the_rehearsal() -> None:
    """Raises ``BadSetting`` naming each of ``rehearsal_problems``: a rehearsal process given
    anything but the rehearsal's own buckets, row store and Sentry project does not start.
    Called at the import of ``src.constants``, which every pipeline process makes."""
    problems = rehearsal_problems()
    if problems:
        raise BadSetting("; ".join(problems))


def rehearsal_r2_bucket(bucket: str) -> str:
    """``bucket``, unless this is a rehearsal process and it is not one of the rehearsal's two
    R2 buckets (``MATCHDAY_R2_BUCKET``, ``MATCHDAY_R2_PRIVATE_BUCKET``): then ``BadSetting``
    naming it. Called by ``site_store.R2Mirror`` before its client is made, so a refused
    bucket meets no network call. With no rehearsal setting it reads nothing."""
    if not rehearsal():
        return bucket
    names = rehearsal_names()
    own = (names["MATCHDAY_R2_BUCKET"], names["MATCHDAY_R2_PRIVATE_BUCKET"])
    if bucket not in own:
        raise BadSetting(f"R2 bucket {bucket!r} refused: a process given {_rehearsal_given()} opens only the"
                         f" rehearsal's R2 buckets {own[0]!r} and {own[1]!r} (matchday.env)")
    return bucket


def _check_plan() -> None:
    """Parse ``CLOCK_PLAN`` when it is set: a malformed plan raises ``BadSetting``."""
    from src import clock  # clock imports this module

    text = tunable("CLOCK_PLAN")
    if text:
        clock.parse_plan(text)


def _code_season() -> int:
    """The season ``constants.py`` names, read from its source: importing it would
    raise at the first bad setting instead of listing each."""
    text = (Path(__file__).parent / "constants.py").read_text(encoding="utf-8")
    match = re.search(r"^CURR_YEAR = ([0-9]{4})$", text, re.M)
    if match is None:
        raise AssertionError("src/constants.py holds no line CURR_YEAR = <season>")
    return int(match.group(1))


def _seconds(value: str) -> Optional[float]:
    """A number of seconds above 0 written in plain decimals (``15``, ``0.5``), or None."""
    if not re.fullmatch(r"[0-9]+(\.[0-9]+)?", value):
        return None
    seconds = float(value)
    return seconds if seconds > 0 else None


def send_budget_s() -> float:
    """``ROW_STORE_SEND_BUDGET_S``, the most one send to the row store may take, by
    ``required``; a value that is not a number of seconds above 0 raises
    ``MissingSetting`` naming it."""
    value = required("ROW_STORE_SEND_BUDGET_S")
    seconds = _seconds(value)
    if seconds is None:
        raise MissingSetting(f"ROW_STORE_SEND_BUDGET_S: not a number of seconds above 0 in decimals: {value!r}")
    return seconds


RECORDS_STORES: Tuple[str, ...] = ("google", "r2")


def _records_problem(kind: str) -> Optional[str]:
    """What is wrong with ``ROW_STORE_RECORDS`` for a process of ``kind``: a value that is
    neither store; for the watcher, anything but ``r2`` (it holds no Google credential); for
    the server and its jobs, ``r2`` (the tick keeps Google's storage). Unset or empty is
    ``--check``'s ``missing setting`` line in production, not this one."""
    value = os.environ.get("ROW_STORE_RECORDS")
    if not value:
        return None
    if value not in RECORDS_STORES:
        return f"ROW_STORE_RECORDS: {value!r} is not one of {', '.join(RECORDS_STORES)}"
    if kind == "watcher" and value != "r2":
        return f"ROW_STORE_RECORDS: {value!r}, but the watcher keeps the row store's records in R2 (r2)"
    if kind != "watcher" and value == "r2":
        return f"ROW_STORE_RECORDS: 'r2', but the {kind} keeps the row store's records in Google's storage"
    return None


def records_store() -> Literal["google", "r2"]:
    """Where this process keeps the row store's last-sent records and ledger: the required
    setting ``ROW_STORE_RECORDS``, ``google`` (the tick and its jobs, set by every roll and
    job) or ``r2`` (the watcher, ``--check watcher``). Unset in production raises
    ``MissingSetting``; in local mode (tests, local runs) it is ``google``. Any other value
    raises ``BadSetting`` naming the setting."""
    value = required("ROW_STORE_RECORDS")
    if value == "google":
        return "google"
    if value == "r2":
        return "r2"
    raise BadSetting(f"ROW_STORE_RECORDS: {value!r} is not one of {', '.join(RECORDS_STORES)}")


def _watcher_problem(name: str) -> Optional[str]:
    value = tunable(name)
    if name in WATCHER_WHOLE:
        if not re.fullmatch(r"[1-9][0-9]*", value):
            return f"{name}: {value!r} is not a whole number above 0"
        most = WATCHER_MOST.get(name)
        if most is not None and int(value) > most:
            return f"{name}: {value} is more than {most}"
        return None
    if _seconds(value) is not None:
        return None
    return f"{name}: {value!r} is not a number of seconds above 0 in decimals"


WATCHER_RUNS: Tuple[str, ...] = ("none", "plain", "starter")


def _watcher_runs_problem() -> Optional[str]:
    value = tunable("WATCHER_RUNS")
    if value in WATCHER_RUNS:
        return None
    return f"WATCHER_RUNS: {value!r} is not one of {', '.join(WATCHER_RUNS)}"


def watcher_runs() -> str:
    """Where a watcher is configured to run (the tunable ``WATCHER_RUNS``): ``none``,
    ``plain`` or ``starter``. Any other value raises ``BadSetting`` naming it (``--check``
    refuses it before the server starts)."""
    problem = _watcher_runs_problem()
    if problem is not None:
        raise BadSetting(problem)
    return tunable("WATCHER_RUNS")


class WatcherWrites(Exception):
    """A writing entry point of the server refused because the watcher writes production's
    data (the watcher-in-production plan, interface 2; ``tests/data/watcher_writes_contract.json``).
    ``str(e)`` is the job's line ``WATCHER WRITES: <entry> refused``; a route answers 409
    (``main.refuse_watcher_writes``)."""

    def __init__(self, entry: str) -> None:
        super().__init__(f"WATCHER WRITES: {entry} refused")
        self.entry = entry


def refuse_when_watcher_writes(entry: str) -> None:
    """Called first by every writing entry point of the server (each route that writes, the
    reprocess job and the fills' entry functions), before any lock or store call: raises
    ``WatcherWrites(entry)`` when ``watcher_runs()`` is ``starter``, the value the Makefile
    derives from ``DATA_WRITER=watcher``. Under ``none`` (the tick writes) and ``plain`` it
    does nothing; a malformed ``WATCHER_RUNS`` raises ``BadSetting``."""
    if watcher_runs() == "starter":
        raise WatcherWrites(entry)


def watcher_setting(name: str) -> float:
    """One of ``WATCHER_TUNABLES``: seconds above 0, or a whole number above 0 for
    ``WATCHER_WHOLE``. A malformed value raises ``BadSetting`` naming it."""
    if name not in WATCHER_TUNABLES:
        raise KeyError(f"not a watcher setting: {name}")
    problem = _watcher_problem(name)
    if problem is not None:
        raise BadSetting(problem)
    return float(tunable(name))


def _malformed(names: Tuple[str, ...]) -> Tuple[str, ...]:
    """The ``SECONDS`` settings among these that are set and not a number of seconds above 0."""
    return tuple(n for n in names if n in SECONDS and os.environ.get(n) and _seconds(os.environ[n]) is None)


def _missing(names: Tuple[str, ...]) -> Tuple[str, ...]:
    """What ``required`` would refuse: ``PROD`` when it is not exactly True or
    False; in production also every other name unset or empty."""
    prod = os.environ.get("PROD")
    if prod not in ("True", "False"):
        return ("PROD",)
    if prod == "False":
        return ()
    return tuple(n for n in names if not os.environ.get(n))


def main(argv: Tuple[str, ...]) -> int:
    if len(argv) == 2 and argv[0] == "--check" and argv[1] in ("server", "job", "watcher"):
        names = {"server": REQUIRED_SERVICE, "job": REQUIRED_JOB, "watcher": REQUIRED_WATCHER}[argv[1]]
        missing = _missing(names)
        malformed = () if missing == ("PROD",) else _malformed(names)
        for name in missing:
            print(f"missing setting: {name}")
        bad = [
            p
            for p in (_season_problem(_code_season()), _tba_url_problem(), _records_problem(argv[1]), _watcher_runs_problem())
            if p
        ]
        if argv[1] == "watcher":
            bad += [p for p in (_watcher_problem(n) for n in WATCHER_TUNABLES) if p]
        try:
            bad += rehearsal_problems()
        except BadSetting as e:
            sys.stdout.flush()
            sys.exit(f"bad setting: {e}")
        for name in malformed:
            print(f"malformed setting: {name}")
        for problem in bad:
            print(f"bad setting: {problem}")
        from src import clock  # clock imports this module

        try:
            _check_plan()
        except clock.BadSetting as e:  # src.settings's class: this module runs as __main__
            sys.stdout.flush()
            sys.exit(f"bad setting: {e}")
        return 1 if missing or malformed or bad else 0
    lists = ("service", "job", "roll", "roll-secrets", "watcher")
    if len(argv) == 2 and argv[0] == "--list" and argv[1] in lists:
        if argv[1] == "service":
            by_roll = SET_BY_ROLL + SET_BY_ROLL_SECRETS
            names = tuple(n for n in REQUIRED_SERVICE if n not in by_roll)
        elif argv[1] == "job":
            names = REQUIRED_JOB + JOB_TUNABLES
        elif argv[1] == "roll":
            names = SET_BY_ROLL + ROLL_TUNABLES
        elif argv[1] == "watcher":
            names = WATCHER_PASSED
        else:
            names = SET_BY_ROLL_SECRETS
        print("\n".join(names))
        return 0
    print(
        "usage: python3 -m src.settings --check server|job|watcher"
        " | --list service|job|roll|roll-secrets|watcher"
    )
    return 2


if __name__ == "__main__":
    sys.exit(main(tuple(sys.argv[1:])))
