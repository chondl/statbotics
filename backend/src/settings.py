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
"""

import os
import re
import sys
from typing import Dict, Literal, Optional, Tuple


class MissingSetting(Exception):
    """A required setting is unset; ``str(e)`` names it."""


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
}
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
)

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
    if len(argv) == 2 and argv[0] == "--check" and argv[1] in ("server", "job"):
        names = REQUIRED_SERVICE if argv[1] == "server" else REQUIRED_JOB
        missing = _missing(names)
        malformed = () if missing == ("PROD",) else _malformed(names)
        for name in missing:
            print(f"missing setting: {name}")
        for name in malformed:
            print(f"malformed setting: {name}")
        return 1 if missing or malformed else 0
    lists = ("service", "job", "roll", "roll-secrets")
    if len(argv) == 2 and argv[0] == "--list" and argv[1] in lists:
        if argv[1] == "service":
            by_roll = SET_BY_ROLL + SET_BY_ROLL_SECRETS
            names = tuple(n for n in REQUIRED_SERVICE if n not in by_roll)
        elif argv[1] == "job":
            names = REQUIRED_JOB
        elif argv[1] == "roll":
            names = SET_BY_ROLL + ROLL_TUNABLES
        else:
            names = SET_BY_ROLL_SECRETS
        print("\n".join(names))
        return 0
    print(
        "usage: python3 -m src.settings --check server|job"
        " | --list service|job|roll|roll-secrets"
    )
    return 2


if __name__ == "__main__":
    sys.exit(main(tuple(sys.argv[1:])))
