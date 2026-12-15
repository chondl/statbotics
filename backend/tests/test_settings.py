"""The server's settings (interfaces 1.1).

Step 0 wrote these as the shapes every unit builds against; U4 adds the
production refusal and its tests."""

import subprocess
import sys
from pathlib import Path

from src import settings

BACKEND = Path(__file__).resolve().parent.parent

SERVICE = (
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
)


def test_the_lists_hold_the_interface_names():
    assert settings.REQUIRED_SERVICE == SERVICE
    assert settings.REQUIRED_JOB == tuple(
        n for n in SERVICE if n not in ("BACKEND_URL", "RELEASE_COMMIT")
    )
    assert settings.SET_BY_ROLL == ("RELEASE_COMMIT", "SENTRY_DSN", "R2_PRIVATE_BUCKET")


def test_mode_reads_prod(monkeypatch):
    monkeypatch.setenv("PROD", "True")
    assert settings.mode() == "production"
    monkeypatch.setenv("PROD", "False")
    assert settings.mode() == "local"


def test_tunables_take_their_listed_defaults(monkeypatch):
    for name, default in settings.TUNABLE_DEFAULTS.items():
        monkeypatch.delenv(name, raising=False)
        assert settings.tunable(name) == default
    assert settings.TUNABLE_DEFAULTS["PUBLISH_READ_RETRY_S"] == "5,10,20"
    assert settings.TUNABLE_DEFAULTS["SENTRY_ERRORS_PER_DAY"] == "10"
    monkeypatch.setenv("DUCKDB_SYNC_TTL", "7")
    assert settings.tunable("DUCKDB_SYNC_TTL") == "7"


def test_local_mode_gives_the_local_defaults(monkeypatch):
    monkeypatch.setenv("PROD", "False")
    for name, default in settings.LOCAL_DEFAULTS.items():
        monkeypatch.delenv(name, raising=False)
        assert settings.required(name) == default
    assert settings.required("GCS_BUCKET") == "site_dev_v1"
    assert settings.required("SENTRY_DSN") == ""
    assert settings.required("RELEASE_COMMIT") == "0" * 40
    monkeypatch.setenv("GCS_BUCKET", "statbotics-staging-site")
    assert settings.required("GCS_BUCKET") == "statbotics-staging-site"


def test_missing_setting_names_it():
    assert str(settings.MissingSetting("R2_BUCKET")) == "R2_BUCKET"


def _settings_cli(*args, env):
    return subprocess.run(
        [sys.executable, "-m", "src.settings", *args],
        cwd=BACKEND,
        env=env,
        capture_output=True,
        text=True,
    )


def test_list_prints_one_name_per_line():
    env = {"PROD": "False", "PATH": "/usr/bin:/bin"}
    service = _settings_cli("--list", "service", env=env)
    assert service.returncode == 0
    assert tuple(service.stdout.split()) == tuple(
        n for n in SERVICE if n not in settings.SET_BY_ROLL
    )
    assert tuple(_settings_cli("--list", "roll", env=env).stdout.split()) == settings.SET_BY_ROLL
    assert tuple(_settings_cli("--list", "job", env=env).stdout.split()) == settings.REQUIRED_JOB
