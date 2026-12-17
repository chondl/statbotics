"""The server's settings (interfaces 1.1; requirements F5.1, F9.1)."""

import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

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
    # The row store (the server-on-Cloudflare interfaces, section 1).
    "ROW_STORE_URL",
    "ROW_STORE_SEND",
    "ROW_STORE_TOKEN",
)
JOB = tuple(n for n in SERVICE if n not in ("BACKEND_URL", "RELEASE_COMMIT"))
ROLL = ("RELEASE_COMMIT", "SENTRY_DSN", "R2_PRIVATE_BUCKET", "ROW_STORE_URL", "ROW_STORE_SEND")
# Set by the roll's --update-secrets from Google's secret store.
ROLL_SECRETS = ("ROW_STORE_TOKEN",)
ROW_STORE_TUNABLES = {
    "ROW_STORE_BATCH_ROWS": "500",
    "ROW_STORE_PAUSE_S": "0.05",
    "ROW_STORE_RETRY_S": "1",
    "ROW_STORE_TIMEOUT_S": "10",
    "ROW_STORE_SEND_BUDGET_S": "15",
    "ROW_STORE_CHECK_SAMPLE": "50",
}
# Tunables the roll sets from ship.env (the API latency lines design, and the run
# lines' progress ceiling): not required, each with a default.
ROLL_TUNABLES = ("API_SLOW_S", "API_SUMMARY_S", "API_STALL_S", "API_LINES_PER_DAY", "API_STALLS_PER_DAY",
                 "RUN_PROGRESS_LINES_PER_DAY", "ROW_STORE_BATCH_ROWS", "ROW_STORE_PAUSE_S")


def _production(monkeypatch):
    """Production with every setting the service must hold."""
    for name in SERVICE:
        monkeypatch.setenv(name, f"value-of-{name}")
    monkeypatch.setenv("PROD", "True")
    monkeypatch.setenv("ROW_STORE_SEND", "1")


def _settings_cli(*args, env):
    return subprocess.run(
        [sys.executable, "-m", "src.settings", *args],
        cwd=BACKEND,
        env={"PATH": os.environ.get("PATH", "/usr/bin:/bin"), **env},
        capture_output=True,
        text=True,
    )


def test_the_lists_hold_the_interface_names():
    assert settings.REQUIRED_SERVICE == SERVICE
    assert settings.REQUIRED_JOB == JOB
    assert settings.SET_BY_ROLL == ROLL
    assert settings.SET_BY_ROLL_SECRETS == ROLL_SECRETS
    assert not set(ROLL) & set(ROLL_SECRETS)
    assert settings.ROLL_TUNABLES == ROLL_TUNABLES
    assert set(ROLL_TUNABLES) <= set(settings.TUNABLE_DEFAULTS)
    assert not set(ROLL_TUNABLES) & set(SERVICE)


def test_the_api_latency_tunables_have_the_design_s_defaults(monkeypatch):
    for name in ROLL_TUNABLES:
        monkeypatch.delenv(name, raising=False)
    assert [settings.tunable(n) for n in ROLL_TUNABLES] == ["1.0", "300", "5", "5000", "100", "1500", "500", "0.05"]
    monkeypatch.setenv("API_SLOW_S", "0.5")
    assert settings.tunable("API_SLOW_S") == "0.5"


@pytest.mark.parametrize(
    "value", [None, "", "true", "false", "1", "0", "yes", "True ", "FALSE"]
)
def test_prod_unset_or_not_exactly_true_or_false_refuses(monkeypatch, value):
    if value is None:
        monkeypatch.delenv("PROD", raising=False)
    else:
        monkeypatch.setenv("PROD", value)
    with pytest.raises(settings.MissingSetting) as e:
        settings.mode()
    assert str(e.value) == "PROD"
    # required() decides by the mode, so it refuses too.
    with pytest.raises(settings.MissingSetting, match="^PROD$"):
        settings.required("GCS_BUCKET")


def test_prod_exactly_true_or_false_is_the_mode(monkeypatch):
    monkeypatch.setenv("PROD", "True")
    assert settings.mode() == "production"
    monkeypatch.setenv("PROD", "False")
    assert settings.mode() == "local"


def test_prod_unset_refuses_at_the_import_of_constants_and_at_the_check():
    """constants.py reads PROD through mode(): an import without it fails naming it."""
    imported = subprocess.run(
        [sys.executable, "-c", "import src.constants"],
        cwd=BACKEND,
        env={"PATH": os.environ.get("PATH", "/usr/bin:/bin")},
        capture_output=True,
        text=True,
    )
    assert imported.returncode != 0
    assert "MissingSetting: PROD" in imported.stderr
    for env in ({}, {"PROD": "true"}):
        checked = _settings_cli("--check", "server", env=env)
        assert checked.returncode == 1
        assert "missing setting: PROD" in checked.stdout.splitlines()


@pytest.mark.parametrize("name", [n for n in SERVICE if n != "PROD"])
def test_each_required_setting_missing_in_production_raises_naming_it(
    monkeypatch, name
):
    _production(monkeypatch)
    assert settings.required(name) == ("1" if name == "ROW_STORE_SEND" else f"value-of-{name}")
    monkeypatch.delenv(name)
    with pytest.raises(settings.MissingSetting) as e:
        settings.required(name)
    assert str(e.value) == name
    monkeypatch.setenv(name, "")
    with pytest.raises(settings.MissingSetting, match=f"^{name}$"):
        settings.required(name)


def test_the_check_names_each_missing_setting():
    full = {n: f"value-of-{n}" for n in SERVICE}
    full["PROD"] = "True"
    full["ROW_STORE_SEND"] = "1"
    assert _settings_cli("--check", "server", env=full).returncode == 0
    lacking = {k: v for k, v in full.items() if k not in ("GCS_BUCKET", "SENTRY_DSN")}
    lacking["R2_BUCKET"] = ""
    server = _settings_cli("--check", "server", env=lacking)
    assert server.returncode == 1
    assert server.stdout.splitlines() == [
        "missing setting: GCS_BUCKET",
        "missing setting: R2_BUCKET",
        "missing setting: SENTRY_DSN",
    ]
    job = {k: v for k, v in full.items() if k not in ("BACKEND_URL", "RELEASE_COMMIT")}
    assert _settings_cli("--check", "job", env=job).returncode == 0
    assert _settings_cli("--check", "server", env=job).stdout.splitlines() == [
        "missing setting: BACKEND_URL",
        "missing setting: RELEASE_COMMIT",
    ]
    # Local mode refuses nothing but PROD: required() gives the local defaults.
    assert _settings_cli("--check", "server", env={"PROD": "False"}).returncode == 0


def test_tunables_take_their_listed_defaults(monkeypatch):
    assert settings.TUNABLE_DEFAULTS == {
        "DUCKDB_SYNC_TTL": "30",
        "TBA_CACHE_DIR": "/tmp/tba-cache",
        "REFRESH_TBA": "",
        "PUBLISH_READ_RETRY_S": "5,10,20",
        "SENTRY_ERRORS_PER_DAY": "10",
        "SENTRY_ERRORS_PER_RUN": "20",
        "RUN_PROGRESS_S": "60",
        "RUN_PROGRESS_LINES_PER_DAY": "1500",
        "API_SLOW_S": "1.0",
        "API_SUMMARY_S": "300",
        "API_STALL_S": "5",
        "API_LINES_PER_DAY": "5000",
        "API_STALLS_PER_DAY": "100",
        "K_REVISION": "",
        **ROW_STORE_TUNABLES,
    }
    for prod in ("True", "False"):
        monkeypatch.setenv("PROD", prod)
        for name, default in settings.TUNABLE_DEFAULTS.items():
            monkeypatch.delenv(name, raising=False)
            assert settings.tunable(name) == default
    monkeypatch.setenv("DUCKDB_SYNC_TTL", "7")
    assert settings.tunable("DUCKDB_SYNC_TTL") == "7"


def test_local_mode_gives_the_local_defaults(monkeypatch):
    monkeypatch.setenv("PROD", "False")
    assert settings.LOCAL_DEFAULTS == {
        "GCS_BUCKET": "site_dev_v1",
        "BACKEND_URL": "http://localhost:8001",
        "R2_PRIVATE_BUCKET": "statbotics-private-local",
        "SENTRY_DSN": "",
        "RELEASE_COMMIT": "0" * 40,
        "TBA_AUTH_KEY": "",
        "ROW_STORE_URL": "http://localhost:8787",
        "ROW_STORE_SEND": "0",
        "ROW_STORE_TOKEN": "",
    }
    for name, default in settings.LOCAL_DEFAULTS.items():
        monkeypatch.delenv(name, raising=False)
        assert settings.required(name) == default
    monkeypatch.setenv("GCS_BUCKET", "statbotics-staging-site")
    assert settings.required("GCS_BUCKET") == "statbotics-staging-site"


def test_missing_setting_names_it():
    assert str(settings.MissingSetting("R2_BUCKET")) == "R2_BUCKET"


def test_list_service_job_and_roll_print_exactly_the_interface_names():
    env = {"PROD": "False"}
    service = _settings_cli("--list", "service", env=env)
    assert service.returncode == 0
    # What the live service must already hold before a roll: neither what the roll
    # sets as plain values nor what it attaches as secrets, so the first ship that
    # adds a secret is not stopped by settings-check.
    assert service.stdout.splitlines() == [n for n in SERVICE if n not in ROLL + ROLL_SECRETS]
    assert _settings_cli("--list", "job", env=env).stdout.splitlines() == list(JOB)
    assert _settings_cli("--list", "roll", env=env).stdout.splitlines() == list(ROLL + ROLL_TUNABLES)
    assert _settings_cli("--list", "roll-secrets", env=env).stdout.splitlines() == list(ROLL_SECRETS)
    # The lists are names, not a check: they print whatever PROD holds.
    assert _settings_cli("--list", "roll", env={}).stdout.splitlines() == list(ROLL + ROLL_TUNABLES)


def test_the_row_store_s_settings_are_required_for_the_service_and_the_jobs():
    for name in ("ROW_STORE_URL", "ROW_STORE_SEND", "ROW_STORE_TOKEN"):
        assert name in settings.REQUIRED_SERVICE
        assert name in settings.REQUIRED_JOB


@pytest.mark.parametrize("value,expected", [("1", True), ("0", False)])
def test_a_switch_is_exactly_0_or_1(monkeypatch, value, expected):
    monkeypatch.setenv("ROW_STORE_SEND", value)
    assert settings.switch("ROW_STORE_SEND") is expected


@pytest.mark.parametrize("value", ["true", "yes", "2", " 1", "on"])
def test_row_store_send_other_than_0_or_1_is_refused_naming_it(monkeypatch, value):
    monkeypatch.setenv("ROW_STORE_SEND", value)
    with pytest.raises(settings.BadSetting, match="^ROW_STORE_SEND$"):
        settings.switch("ROW_STORE_SEND")
    full = {n: f"value-of-{n}" for n in SERVICE}
    full.update(PROD="True", ROW_STORE_SEND=value)
    check = _settings_cli("--check", "server", env=full)
    assert check.returncode == 1
    assert check.stdout.splitlines() == ["bad setting: ROW_STORE_SEND (0 or 1)"]


def test_the_check_accepts_row_store_send_0_and_1():
    for value in ("0", "1"):
        full = {n: f"value-of-{n}" for n in SERVICE}
        full.update(PROD="True", ROW_STORE_SEND=value)
        assert _settings_cli("--check", "server", env=full).returncode == 0


def _hist_epoch_comment() -> str:
    lines = (BACKEND / "src" / "constants.py").read_text().splitlines()
    end = next(i for i, line in enumerate(lines) if line.startswith("HIST_EPOCH ="))
    start = end
    while start > 0 and lines[start - 1].startswith("#"):
        start -= 1
    assert start < end, "a comment above HIST_EPOCH"
    return " ".join(line.lstrip("# ") for line in lines[start:end])


def test_the_hist_epoch_comment_promises_no_fallback_to_the_site_api():
    comment = _hist_epoch_comment()
    assert not re.search(
        r"site API|fall(s|ing)?\s*back|fallback", comment, re.I
    ), comment
    # What a global bump does instead: the status line until a reprocess.
    assert "status line" in comment
    assert "reprocess" in comment
