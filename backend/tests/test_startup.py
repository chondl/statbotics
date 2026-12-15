"""The image's start command checks the settings before gunicorn (F5.2).

It runs the Dockerfile's real ``CMD`` in a shell, with ``python3`` the test's
interpreter and ``gunicorn`` a stand-in on ``PATH`` that only leaves a mark,
so it shows the order of the two steps without starting a server. That a
revision whose container exits before it listens never serves is Cloud Run's
documented behaviour, believed (requirements F5).
"""

import os
import re
import stat
import subprocess
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent
SERVICE = (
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
)


def _cmd() -> str:
    """The Dockerfile's CMD, its continuation lines joined (shell form)."""
    text = (BACKEND / "Dockerfile").read_text()
    m = re.search(r"^CMD (.*?)(?<!\\)$", text, re.M | re.S)
    assert m, "the Dockerfile's CMD"
    return re.sub(r"\\\n\s*", " ", m.group(1))


def _start(tmp_path, env):
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    (bin_dir / "python3").symlink_to(sys.executable)
    mark = tmp_path / "gunicorn-started"
    gunicorn = bin_dir / "gunicorn"
    gunicorn.write_text(f'#!/bin/sh\necho "$@" > "{mark}"\n')
    gunicorn.chmod(gunicorn.stat().st_mode | stat.S_IXUSR)
    done = subprocess.run(
        ["/bin/sh", "-c", _cmd()],
        cwd=BACKEND,
        env={
            "PATH": f"{bin_dir}:{os.environ.get('PATH', '/usr/bin:/bin')}",
            "PORT": "8080",
            **env,
        },
        capture_output=True,
        text=True,
    )
    return done, mark


def _production():
    env = {n: f"value-of-{n}" for n in SERVICE}
    env["PROD"] = "True"
    return env


def test_the_start_command_exits_before_gunicorn_starts(tmp_path):
    env = _production()
    del env["TBA_AUTH_KEY"]
    done, mark = _start(tmp_path, env)
    assert done.returncode == 1
    assert "missing setting: TBA_AUTH_KEY" in done.stdout
    assert not mark.exists()


def test_the_start_command_refuses_without_prod(tmp_path):
    env = _production()
    del env["PROD"]
    done, mark = _start(tmp_path, env)
    assert done.returncode == 1
    assert "missing setting: PROD" in done.stdout
    assert not mark.exists()


def test_a_reprocess_job_starts_with_only_the_job_settings_and_the_release():
    """What a reprocess job does before its work, in production mode: the
    Makefile's driver imports and ``sentry.init`` with exactly the settings
    ``make reprocess-year`` gives it (``--list job`` plus ``RELEASE_COMMIT``,
    which ``sentry.init`` stamps on every event). Only a real process shows
    that no module asks at import for a setting a job does not hold."""
    from src import settings

    env = {n: f"value-of-{n}" for n in settings.REQUIRED_JOB}
    env.update(
        PROD="True",
        RELEASE_COMMIT="0123456789abcdef" * 2 + "01234567",
        # Parses as a DSN; nothing is sent, so nothing reaches it.
        SENTRY_DSN="https://public@127.0.0.1:9/1",
        PATH=os.environ.get("PATH", "/usr/bin:/bin"),
    )
    code = (
        "import src.db.models, src.data.main as dm; "
        "from src.failures import sentry; sentry.init(); print('started')"
    )
    done = subprocess.run(
        [sys.executable, "-c", code], cwd=BACKEND, env=env, capture_output=True, text=True
    )
    assert done.returncode == 0, done.stderr[-2000:]
    assert done.stdout.strip() == "started"


def test_the_start_command_runs_gunicorn_when_every_setting_is_held(tmp_path):
    done, mark = _start(tmp_path, _production())
    assert done.returncode == 0, done.stdout + done.stderr
    assert "main:app" in mark.read_text()
    assert "--bind :8080" in mark.read_text()
