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
    # The row store (the server-on-Cloudflare interfaces, sections 1 and 16).
    "ROW_STORE_URL",
    "ROW_STORE_TOKEN",
    # The send's budget, set by every roll from the routing switch: no default in production.
    "ROW_STORE_SEND_BUDGET_S",
    # Where the row store's records are kept: google for the tick, set by every roll and job.
    "ROW_STORE_RECORDS",
)
JOB = tuple(n for n in SERVICE if n not in ("BACKEND_URL", "RELEASE_COMMIT"))
# BACKEND_URL joins the roll at phase 3's step 0 (interfaces 16.9): every roll sets it to
# the server's own address.
ROLL = ("RELEASE_COMMIT", "SENTRY_DSN", "R2_PRIVATE_BUCKET", "ROW_STORE_URL", "BACKEND_URL", "ROW_STORE_SEND_BUDGET_S",
        "ROW_STORE_RECORDS")
# Set by the roll's --update-secrets from Google's secret store.
ROLL_SECRETS = ("ROW_STORE_TOKEN",)
ROW_STORE_TUNABLES = {
    "ROW_STORE_BATCH_ROWS": "500",
    "ROW_STORE_PAUSE_S": "0.05",
    "ROW_STORE_RETRY_S": "1",
    "ROW_STORE_TIMEOUT_S": "10",
    "ROW_STORE_CHECK_SAMPLE": "50",
}
# The match-day rehearsal's tunables, unset in production: the wall clock, TBA's address.
TBA = "https://www.thebluealliance.com/api/v3/"
REHEARSAL_TUNABLES = {"CLOCK_PLAN": "", "TBA_URL": TBA}
# The watcher's intervals, the design's values (the match-day watcher's design details,
# "Interfaces between the units"), and its cycle lines' ceiling ("Failures").
WATCHER_TUNABLES = {
    "WATCHER_CYCLE_S": "30",
    "WATCHER_NEAR_DAYS": "7",
    "WATCHER_MID_DAYS": "60",
    "WATCHER_MID_S": "300",
    "WATCHER_FAR_S": "1800",
    "WATCHER_ENDED_S": "300",
    "WATCHER_LEASE_S": "60",
    "WATCHER_RENEW_S": "10",
    "WATCHER_BLIND_S": "145",
    "WATCHER_CYCLE_LINES_PER_DAY": "2880",
    "WATCHER_UPLOAD_WORKERS": "128",
    "WATCHER_ROW_BATCH_ROWS": "500",
    "WATCHER_ROW_PAUSE_S": "0.05",
}
# What a watcher must hold: no Google setting, and the row store's records in R2.
WATCHER = (
    "PROD", "TBA_AUTH_KEY", "R2_ACCOUNT_ID", "R2_ACCESS_KEY_ID", "R2_SECRET_ACCESS_KEY", "R2_BUCKET",
    "R2_PRIVATE_BUCKET", "SENTRY_DSN", "RELEASE_COMMIT", "ROW_STORE_URL", "ROW_STORE_TOKEN",
    "ROW_STORE_SEND_BUDGET_S", "ROW_STORE_RECORDS",
)

# A value every SECONDS setting accepts.
VALID = {"ROW_STORE_SEND_BUDGET_S": "15", "ROW_STORE_RECORDS": "google"}
# Tunables the roll sets from ship.env (the API latency lines design, and the run
# lines' progress ceiling): not required, each with a default.
ROLL_TUNABLES = ("API_SLOW_S", "API_SUMMARY_S", "API_STALL_S", "API_LINES_PER_DAY", "API_STALLS_PER_DAY",
                 "RUN_PROGRESS_LINES_PER_DAY", "ROW_STORE_BATCH_ROWS", "ROW_STORE_PAUSE_S", "WATCHER_RUNS")
# Given to every job beside JOB: where a watcher runs, the Makefile's derivation of DATA_WRITER.
JOB_TUNABLES = ("WATCHER_RUNS",)


def _production(monkeypatch):
    """Production with every setting the service must hold."""
    for name in SERVICE:
        monkeypatch.setenv(name, VALID.get(name, f"value-of-{name}"))
    monkeypatch.setenv("PROD", "True")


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
    assert [settings.tunable(n) for n in ROLL_TUNABLES] == ["1.0", "300", "5", "5000", "100", "1500", "500", "0.05",
                                                            "none"]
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
    assert settings.required(name) == VALID.get(name, f"value-of-{name}")
    monkeypatch.delenv(name)
    with pytest.raises(settings.MissingSetting) as e:
        settings.required(name)
    assert str(e.value) == name
    monkeypatch.setenv(name, "")
    with pytest.raises(settings.MissingSetting, match=f"^{name}$"):
        settings.required(name)


def test_the_check_names_each_missing_setting():
    full = {n: VALID.get(n, f"value-of-{n}") for n in SERVICE}
    full["PROD"] = "True"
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
        **REHEARSAL_TUNABLES,
        **WATCHER_TUNABLES,
        # Where a watcher runs, for the failure check: none in production until the writer switch.
        "WATCHER_RUNS": "none",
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
        "ROW_STORE_TOKEN": "",
        "ROW_STORE_SEND_BUDGET_S": "15",
        "ROW_STORE_RECORDS": "google",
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
    assert _settings_cli("--list", "job", env=env).stdout.splitlines() == list(JOB + JOB_TUNABLES)
    assert _settings_cli("--list", "roll", env=env).stdout.splitlines() == list(ROLL + ROLL_TUNABLES)
    assert _settings_cli("--list", "roll-secrets", env=env).stdout.splitlines() == list(ROLL_SECRETS)
    # The lists are names, not a check: they print whatever PROD holds.
    assert _settings_cli("--list", "roll", env={}).stdout.splitlines() == list(ROLL + ROLL_TUNABLES)


def test_the_row_store_s_settings_are_required_for_the_service_and_the_jobs():
    for name in ("ROW_STORE_URL", "ROW_STORE_TOKEN"):
        assert name in settings.REQUIRED_SERVICE
        assert name in settings.REQUIRED_JOB


def test_the_send_budget_has_no_default_in_production_and_refuses_a_malformed_value(monkeypatch):
    """ROW_STORE_SEND_BUDGET_S reaches the server only from the roll (the routing switch's
    budget, DEPLOY.md §3): missing in production it stops the send naming it, as a value
    that is not a number of seconds above 0 does in either mode; no default stands in."""
    assert "ROW_STORE_SEND_BUDGET_S" not in settings.TUNABLE_DEFAULTS
    assert "ROW_STORE_SEND_BUDGET_S" in settings.SET_BY_ROLL
    _production(monkeypatch)
    monkeypatch.setenv("ROW_STORE_SEND_BUDGET_S", "60")
    assert settings.send_budget_s() == 60.0
    monkeypatch.delenv("ROW_STORE_SEND_BUDGET_S")
    with pytest.raises(settings.MissingSetting, match="^ROW_STORE_SEND_BUDGET_S$"):
        settings.send_budget_s()
    for prod in ("True", "False"):
        monkeypatch.setenv("PROD", prod)
        for value in ("fifteen", "0", "-1", "nan", "inf", "15 s"):
            monkeypatch.setenv("ROW_STORE_SEND_BUDGET_S", value)
            with pytest.raises(settings.MissingSetting, match="^ROW_STORE_SEND_BUDGET_S: not a number"):
                settings.send_budget_s()
    full = {n: VALID.get(n, f"value-of-{n}") for n in SERVICE}
    full.update(PROD="True", ROW_STORE_SEND_BUDGET_S="fifteen")
    for kind in ("server", "job"):
        checked = _settings_cli("--check", kind, env=full)
        assert checked.returncode == 1
        assert checked.stdout.splitlines() == ["malformed setting: ROW_STORE_SEND_BUDGET_S"]
    local = _settings_cli("--check", "server", env={"PROD": "False", "ROW_STORE_SEND_BUDGET_S": "0"})
    assert local.stdout.splitlines() == ["malformed setting: ROW_STORE_SEND_BUDGET_S"]


def test_row_store_send_is_gone_and_the_step_always_sends():
    """Phase 3's step 0 removes the switch (interfaces 1 and 16.9)."""
    assert "ROW_STORE_SEND" not in settings.REQUIRED_SERVICE + settings.SET_BY_ROLL
    assert "ROW_STORE_SEND" not in settings.LOCAL_DEFAULTS
    assert not hasattr(settings, "switch")


def test_the_roll_sets_backend_url_the_server_s_own_address():
    """BACKEND_URL is set by every roll (interfaces 16.9), so the live service need not hold
    it before a roll and the pipeline's own calls follow the service's address."""
    assert "BACKEND_URL" in settings.SET_BY_ROLL
    listed = _settings_cli("--list", "roll", env={"PROD": "False"}).stdout.splitlines()
    assert "BACKEND_URL" in listed
    service = _settings_cli("--list", "service", env={"PROD": "False"}).stdout.splitlines()
    assert "BACKEND_URL" not in service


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


# --- The match-day rehearsal's settings: CURRENT_SEASON, TBA_URL, CLOCK_PLAN -------------

CODE_SEASON = 2027
GOOD_PLAN = (
    '{"start_wall": "2027-01-05T16:00:00Z", "segments": '
    '[{"from": "2026-03-21T13:30:00Z", "to": "2026-03-21T16:00:00Z", "rate": 3}]}'
)


def _full_production():
    env = {n: VALID.get(n, f"value-of-{n}") for n in SERVICE}
    env["PROD"] = "True"
    return env


def _rehearsal_production():
    """Production mode with the rehearsal's own buckets, row store and Sentry project, as the
    rehearsal's parts are given them: what the isolation guard (test_rehearsal_guards.py)
    requires of a process given a rehearsal setting."""
    from matchday.names import env_values

    n = env_values()
    return {**_full_production(), "GCS_BUCKET": n["MATCHDAY_GCS_BUCKET"], "R2_BUCKET": n["MATCHDAY_R2_BUCKET"],
            "R2_PRIVATE_BUCKET": n["MATCHDAY_R2_PRIVATE_BUCKET"], "ROW_STORE_URL": n["MATCHDAY_ROW_STORE_URL"],
            "SENTRY_DSN": f"https://key@o1.ingest.us.sentry.io/{n['MATCHDAY_SENTRY_PROJECT_ID']}"}


def _import(code, **env):
    """Run `code` in a new interpreter with production's settings, the rehearsal's own names
    when `env` holds a rehearsal setting, and `env`."""
    base = _rehearsal_production() if set(env) & set(settings.REHEARSAL_SETTINGS) else _full_production()
    return subprocess.run(
        [sys.executable, "-c", code],
        cwd=BACKEND,
        env={"PATH": os.environ.get("PATH", "/usr/bin:/bin"), **base, **env},
        capture_output=True,
        text=True,
    )


def test_no_rehearsal_setting_is_production_as_before():
    """With none of the three set, the season is the code's, TBA's address is TBA's, the
    clock has no plan, and the check passes: production behaves as it did."""
    got = _import(
        "import src.constants as c, src.tba.main as t, src.clock as k; "
        "print(c.CURR_YEAR, t.read_prefix, k.plan_in_force())"
    )
    assert got.returncode == 0, got.stderr
    assert got.stdout.split() == [str(CODE_SEASON), TBA, "None"]
    assert _settings_cli("--check", "server", env=_full_production()).returncode == 0
    assert _settings_cli("--check", "job", env=_full_production()).returncode == 0


def test_the_code_season_is_read_from_the_line_season_prep_edits():
    assert settings._code_season() == CODE_SEASON
    text = (BACKEND / "src" / "constants.py").read_text()
    # The rig, the location script and the check read this line as text.
    assert re.findall(r"^CURR_YEAR = (\d{4})$", text, re.M) == [str(CODE_SEASON)]
    assert "CURR_YEAR: int = settings.current_season(CURR_YEAR)" in text


def test_current_season_unset_is_the_code_value(monkeypatch):
    monkeypatch.delenv("CURRENT_SEASON", raising=False)
    assert settings.current_season(CODE_SEASON) == CODE_SEASON
    monkeypatch.setenv("CURRENT_SEASON", "2026")
    assert settings.current_season(CODE_SEASON) == 2026
    monkeypatch.setenv("CURRENT_SEASON", "2002")
    assert settings.current_season(CODE_SEASON) == 2002
    got = _import("import src.constants as c; print(c.CURR_YEAR)", CURRENT_SEASON="2026")
    assert got.stdout.split() == ["2026"], got.stderr


@pytest.mark.parametrize("value", ["", " 2026", "2026 ", "26", "02026", "2001", "2028", "twenty", "2026.0"])
def test_current_season_refuses_bad_values(monkeypatch, value):
    monkeypatch.setenv("CURRENT_SEASON", value)
    with pytest.raises(settings.BadSetting, match="^CURRENT_SEASON: "):
        settings.current_season(CODE_SEASON)


def test_a_bad_current_season_stops_the_import_and_the_check():
    got = _import("import src.constants", CURRENT_SEASON="2O26")
    assert got.returncode != 0
    assert "BadSetting: CURRENT_SEASON: '2O26'" in got.stderr
    for kind in ("server", "job"):
        checked = _settings_cli("--check", kind, env={**_rehearsal_production(), "CURRENT_SEASON": "2028"})
        assert checked.returncode == 1
        assert checked.stdout.splitlines() == [
            "bad setting: CURRENT_SEASON: '2028' is not a season from 2002 to 2027"
        ]


@pytest.mark.parametrize("value", [
    "https://statbotics-matchday-tba-abc.a.run.app/api/v3/",
    "http://localhost:8080/api/v3/",
    TBA,
])
def test_tba_url_takes_an_address_ending_in_api_v3(monkeypatch, value):
    monkeypatch.setenv("TBA_URL", value)
    assert settings.tba_url() == value


@pytest.mark.parametrize("value", [
    "",
    "https://statbotics-matchday-tba-abc.a.run.app/api/v3",
    "https://statbotics-matchday-tba-abc.a.run.app/",
    "statbotics-matchday-tba-abc.a.run.app/api/v3/",
    "ftp://example.org/api/v3/",
    "https://exa mple.org/api/v3/",
])
def test_tba_url_refuses_a_malformed_address(monkeypatch, value):
    monkeypatch.setenv("TBA_URL", value)
    with pytest.raises(settings.BadSetting, match="^TBA_URL: "):
        settings.tba_url()


def test_a_bad_tba_url_stops_the_import_and_the_check():
    bad = "https://example.org/api/v3"
    got = _import("import src.tba.main", TBA_URL=bad)
    assert got.returncode != 0
    assert f"BadSetting: TBA_URL: '{bad}'" in got.stderr
    checked = _settings_cli("--check", "server", env={**_rehearsal_production(), "TBA_URL": bad})
    assert checked.returncode == 1
    assert checked.stdout.splitlines() == [
        f"bad setting: TBA_URL: '{bad}' is not an http or https address ending in /api/v3/"
    ]


def test_a_good_clock_plan_passes_the_check():
    env = {**_rehearsal_production(), "CLOCK_PLAN": GOOD_PLAN, "CURRENT_SEASON": "2026",
           "TBA_URL": "https://stand-in.example/api/v3/"}
    assert _settings_cli("--check", "server", env=env).returncode == 0


@pytest.mark.parametrize("plan", [
    "not json",
    GOOD_PLAN[:-2],  # cut short: a partial value
    GOOD_PLAN.replace('"rate": 3', '"rate": 9'),
    GOOD_PLAN.replace("16:00:00Z\", \"segments", "16:00:00\", \"segments"),
])
def test_bad_clock_plan_refused_by_check_server(plan):
    """A malformed plan stops the server before it starts (the start command runs the
    check before gunicorn), with a line naming the setting."""
    checked = _settings_cli("--check", "server", env={**_rehearsal_production(), "CLOCK_PLAN": plan})
    assert checked.returncode == 1
    assert checked.stdout == ""
    assert checked.stderr.startswith("bad setting: CLOCK_PLAN: ")
    assert len(checked.stderr.splitlines()) == 1


def test_the_check_names_every_bad_setting_and_every_missing_one():
    env = {k: v for k, v in _rehearsal_production().items() if k != "GCS_BUCKET"}
    env.update(CURRENT_SEASON="1999", TBA_URL="nowhere", CLOCK_PLAN="{}")
    checked = _settings_cli("--check", "server", env=env)
    assert checked.returncode == 1
    assert checked.stdout.splitlines() == [
        "missing setting: GCS_BUCKET",
        "bad setting: CURRENT_SEASON: '1999' is not a season from 2002 to 2027",
        "bad setting: TBA_URL: 'nowhere' is not an http or https address ending in /api/v3/",
    ]
    assert checked.stderr.startswith("bad setting: CLOCK_PLAN: ")


# --- the match-day watcher's settings ------------------------------------------------


def _full_watcher():
    env = {n: VALID.get(n, f"value-of-{n}") for n in WATCHER}
    env.update(PROD="True", ROW_STORE_RECORDS="r2")
    return env


def test_check_watcher_names_what_a_watcher_must_hold():
    assert settings.REQUIRED_WATCHER == WATCHER
    assert settings.WATCHER_TUNABLES == tuple(WATCHER_TUNABLES)
    # No Google setting: the watcher holds no Google credential.
    assert "GCS_BUCKET" not in WATCHER
    assert _settings_cli("--check", "watcher", env=_full_watcher()).returncode == 0
    lacking = {k: v for k, v in _full_watcher().items() if k not in ("ROW_STORE_RECORDS", "R2_PRIVATE_BUCKET")}
    checked = _settings_cli("--check", "watcher", env=lacking)
    assert checked.returncode == 1
    assert checked.stdout.splitlines() == [
        "missing setting: R2_PRIVATE_BUCKET",
        "missing setting: ROW_STORE_RECORDS",
    ]


def test_list_watcher_is_what_the_grant_passes():
    # SEASON_WIDE_FIELDS last: the rehearsal's value reaches the watcher's container.
    # One definition, which the rig reads too (matchday_watcher.watcher_settings).
    listed = _settings_cli("--list", "watcher", env={}).stdout.splitlines()
    assert listed == list(settings.WATCHER_PASSED)
    assert listed == list(WATCHER) + list(WATCHER_TUNABLES) + ["SEASON_WIDE_FIELDS"]


# --- SEASON_WIDE_FIELDS (the season-file design, "Steps to production and to the rehearsal")


def test_season_wide_fields_is_embedded_unless_set(monkeypatch):
    """The module attribute every writer reads at call time: ``embedded`` (production as
    before) unless the environment names ``left_out``; another value is ``BadSetting``."""
    got = _import("import src.settings as s; print(s.SEASON_WIDE_FIELDS, s.season_wide_left_out())")
    assert got.returncode == 0, got.stderr
    assert got.stdout.split() == ["embedded", "False"]
    monkeypatch.setattr(settings, "SEASON_WIDE_FIELDS", "left_out")
    assert settings.season_wide_left_out() is True
    monkeypatch.setattr(settings, "SEASON_WIDE_FIELDS", "embedded")
    assert settings.season_wide_left_out() is False
    for bad in ("", "Left_out", "leftout", "none"):
        monkeypatch.setattr(settings, "SEASON_WIDE_FIELDS", bad)
        with pytest.raises(settings.BadSetting, match="^SEASON_WIDE_FIELDS: "):
            settings.season_wide_left_out()


def test_left_out_refused_outside_a_rehearsal_process(monkeypatch):
    """``left_out`` only in a process given CLOCK_PLAN, CURRENT_SEASON or TBA_URL, whatever
    the mode; ``embedded`` everywhere; another value nowhere."""
    for name in settings.REHEARSAL_SETTINGS:
        monkeypatch.delenv(name, raising=False)
    for prod in ("True", "False"):
        monkeypatch.setenv("PROD", prod)
        monkeypatch.setenv("SEASON_WIDE_FIELDS", "left_out")
        assert settings.rehearsal_problems() == (
            "SEASON_WIDE_FIELDS: 'left_out' leaves the season-wide figures out of the live seasons'"
            " files, which only a rehearsal process may do, and none of CLOCK_PLAN, CURRENT_SEASON,"
            " TBA_URL is set",
        )
        with pytest.raises(settings.BadSetting, match="^SEASON_WIDE_FIELDS: 'left_out'"):
            settings.refuse_outside_the_rehearsal()
        monkeypatch.setenv("SEASON_WIDE_FIELDS", "embedded")
        assert settings.rehearsal_problems() == ()
        monkeypatch.setenv("SEASON_WIDE_FIELDS", "nope")
        assert settings.rehearsal_problems() == ("SEASON_WIDE_FIELDS: 'nope' is not one of embedded, left_out",)
    # A rehearsal process in local mode (the contained run) may leave them out.
    monkeypatch.setenv("PROD", "False")
    monkeypatch.setenv("CURRENT_SEASON", "2026")
    monkeypatch.setenv("SEASON_WIDE_FIELDS", "left_out")
    assert settings.rehearsal_problems() == ()


def test_check_server_and_job_refuse_left_out():
    """Production's server, its jobs and a watcher not in the rehearsal do not start with the
    old fields left out: the check refuses, and so does the import of ``src.constants``,
    which every pipeline process makes. The rehearsal's own process starts."""
    line = ("bad setting: SEASON_WIDE_FIELDS: 'left_out' leaves the season-wide figures out of the live"
            " seasons' files, which only a rehearsal process may do, and none of CLOCK_PLAN,"
            " CURRENT_SEASON, TBA_URL is set")
    left_out = {**_full_production(), "SEASON_WIDE_FIELDS": "left_out"}
    for kind in ("server", "job"):
        checked = _settings_cli("--check", kind, env=left_out)
        assert checked.returncode == 1
        assert checked.stdout.splitlines() == [line]
    checked = _settings_cli("--check", "watcher", env={**_full_watcher(), "SEASON_WIDE_FIELDS": "left_out"})
    assert checked.stdout.splitlines() == [line]
    imported = _import("import src.constants", SEASON_WIDE_FIELDS="left_out")
    assert imported.returncode != 0
    assert "BadSetting: SEASON_WIDE_FIELDS: 'left_out'" in imported.stderr
    rehearsal = {**_rehearsal_production(), "CURRENT_SEASON": "2026", "SEASON_WIDE_FIELDS": "left_out"}
    assert _settings_cli("--check", "server", env=rehearsal).returncode == 0
    got = _import("import src.constants, src.settings as s; print(s.SEASON_WIDE_FIELDS)",
                  CURRENT_SEASON="2026", SEASON_WIDE_FIELDS="left_out")
    assert got.returncode == 0, got.stderr
    assert got.stdout.split() == ["left_out"]
    for kind in ("server", "job"):
        checked = _settings_cli("--check", kind, env={**_full_production(), "SEASON_WIDE_FIELDS": "embedded"})
        assert checked.returncode == 0, checked.stdout


def test_the_watcher_keeps_the_records_in_r2_and_the_tick_in_google():
    checked = _settings_cli("--check", "watcher", env={**_full_watcher(), "ROW_STORE_RECORDS": "google"})
    assert checked.stdout.splitlines() == [
        "bad setting: ROW_STORE_RECORDS: 'google', but the watcher keeps the row store's records in R2 (r2)"
    ]
    for kind in ("server", "job"):
        checked = _settings_cli("--check", kind, env={**_full_production(), "ROW_STORE_RECORDS": "r2"})
        assert checked.returncode == 1
        assert checked.stdout.splitlines() == [
            f"bad setting: ROW_STORE_RECORDS: 'r2', but the {kind} keeps the row store's records in Google's storage"
        ]
    checked = _settings_cli("--check", "server", env={**_full_production(), "ROW_STORE_RECORDS": "gcs"})
    assert checked.stdout.splitlines() == ["bad setting: ROW_STORE_RECORDS: 'gcs' is not one of google, r2"]


def test_records_store_is_required_in_production(monkeypatch):
    # Production: required with no default (every roll and job sets google); local mode
    # (tests, local runs) keeps the records in Google's storage.
    monkeypatch.setenv("PROD", "True")
    for unset in (None, ""):
        if unset is None:
            monkeypatch.delenv("ROW_STORE_RECORDS", raising=False)
        else:
            monkeypatch.setenv("ROW_STORE_RECORDS", unset)
        with pytest.raises(settings.MissingSetting, match="ROW_STORE_RECORDS"):
            settings.records_store()
    checked = _settings_cli("--check", "server", env={k: v for k, v in _full_production().items()
                                                      if k != "ROW_STORE_RECORDS"})
    assert checked.stdout.splitlines() == ["missing setting: ROW_STORE_RECORDS"]
    monkeypatch.setenv("PROD", "False")
    monkeypatch.delenv("ROW_STORE_RECORDS", raising=False)
    assert settings.records_store() == "google"
    for prod in ("True", "False"):
        monkeypatch.setenv("PROD", prod)
        monkeypatch.setenv("ROW_STORE_RECORDS", "google")
        assert settings.records_store() == "google"
        monkeypatch.setenv("ROW_STORE_RECORDS", "r2")
        assert settings.records_store() == "r2"
        for bad in ("R2", "gcs"):
            monkeypatch.setenv("ROW_STORE_RECORDS", bad)
            with pytest.raises(settings.BadSetting, match="^ROW_STORE_RECORDS: "):
                settings.records_store()


def test_watcher_settings_are_read_and_checked(monkeypatch):
    for name, default in WATCHER_TUNABLES.items():
        monkeypatch.delenv(name, raising=False)
        assert settings.watcher_setting(name) == float(default)
    monkeypatch.setenv("WATCHER_CYCLE_S", "0.05")
    assert settings.watcher_setting("WATCHER_CYCLE_S") == 0.05
    monkeypatch.setenv("WATCHER_UPLOAD_WORKERS", "64")
    assert settings.watcher_setting("WATCHER_UPLOAD_WORKERS") == 64
    monkeypatch.setenv("WATCHER_ROW_BATCH_ROWS", "1000")  # the row store's most a batch
    assert settings.watcher_setting("WATCHER_ROW_BATCH_ROWS") == 1000
    for name, bad in (
        ("WATCHER_CYCLE_S", "0"),
        ("WATCHER_LEASE_S", "thirty"),
        ("WATCHER_NEAR_DAYS", "1.5"),
        ("WATCHER_UPLOAD_WORKERS", "0"),
        ("WATCHER_ROW_BATCH_ROWS", "1001"),
        ("WATCHER_ROW_PAUSE_S", "0"),
    ):
        monkeypatch.setenv(name, bad)
        with pytest.raises(settings.BadSetting, match=f"^{name}: "):
            settings.watcher_setting(name)
    with pytest.raises(KeyError):
        settings.watcher_setting("RUN_PROGRESS_S")
    checked = _settings_cli("--check", "watcher", env={**_full_watcher(), "WATCHER_RENEW_S": "-1"})
    assert checked.returncode == 1
    assert checked.stdout.splitlines() == [
        "bad setting: WATCHER_RENEW_S: '-1' is not a number of seconds above 0 in decimals"
    ]
