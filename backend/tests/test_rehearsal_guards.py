"""The match-day rehearsal's isolation guards (src/settings.py: `rehearsal_problems`,
`refuse_outside_the_rehearsal`, `rehearsal_r2_bucket`; `site_store.R2Mirror`).

The rehearsal's R2 key is the account's and reaches every R2 bucket (the owner's decision of Tue
2026-12-22: no new key), so these guards, not the credential, keep a rehearsal process out of
production's buckets. Each is tested here with the inputs that must be refused: production's
names, the inputs bucket, an empty name, the rehearsal's two names swapped, a name one character
off. And with no rehearsal setting, production's behaviour is unchanged: nothing is refused and
the rehearsal's names file is not even read.
"""

import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from src import settings
from src.google import site_store

BACKEND = Path(__file__).resolve().parent.parent

PRODUCTION = {
    "GCS_BUCKET": "statbotics-staging-site",
    "R2_BUCKET": "statbotics-site",
    "R2_PRIVATE_BUCKET": "statbotics-private",
    "ROW_STORE_URL": "https://api-test-statbotics.popcornpenguins.com",
    "SENTRY_DSN": "https://key@o4512602502463488.ingest.us.sentry.io/4512604901081088",
}
PLAN = ('{"start_wall": "2027-01-05T16:00:00Z", "segments": '
        '[{"from": "2026-03-21T13:30:00Z", "to": "2026-03-21T16:00:00Z", "rate": 3}]}')
TRIGGERS = {"CLOCK_PLAN": PLAN, "CURRENT_SEASON": "2026", "TBA_URL": "https://stand-in.example/api/v3/"}
ENV_NAMES = ("PROD", *settings.REHEARSAL_SETTINGS, *settings.REHEARSAL_OWN)


def names():
    from matchday.names import env_values

    return env_values()


def own():
    """The rehearsal's own value of each setting the guard checks."""
    n = names()
    return {"GCS_BUCKET": n["MATCHDAY_GCS_BUCKET"], "R2_BUCKET": n["MATCHDAY_R2_BUCKET"],
            "R2_PRIVATE_BUCKET": n["MATCHDAY_R2_PRIVATE_BUCKET"], "ROW_STORE_URL": n["MATCHDAY_ROW_STORE_URL"],
            "SENTRY_DSN": f"https://key@o1.ingest.us.sentry.io/{n['MATCHDAY_SENTRY_PROJECT_ID']}"}


def refused_values(setting):
    """Every value of `setting` the guard must refuse in a rehearsal process."""
    n, mine = names(), own()
    if setting == "SENTRY_DSN":
        project = n["MATCHDAY_SENTRY_PROJECT_ID"]
        one_off = project[:-1] + str((int(project[-1]) + 1) % 10)
        return [PRODUCTION["SENTRY_DSN"], "", "https://key@o1.ingest.us.sentry.io/" + one_off,
                "https://key@o1.ingest.us.sentry.io/4512604901277696"]
    values = [PRODUCTION[setting], "", mine[setting][:-1] + chr(ord(mine[setting][-1]) + 1), mine[setting] + " "]
    if setting != "ROW_STORE_URL":
        swapped = {"GCS_BUCKET": n["MATCHDAY_R2_BUCKET"], "R2_BUCKET": n["MATCHDAY_R2_PRIVATE_BUCKET"],
                   "R2_PRIVATE_BUCKET": n["MATCHDAY_R2_BUCKET"]}[setting]
        values += [n["MATCHDAY_INPUTS_BUCKET"], swapped]
    else:
        values += ["https://" + n["MATCHDAY_R2_BUCKET"]]
    return values


@pytest.fixture
def rehearsal(monkeypatch):
    """A rehearsal process in production mode with every setting the rehearsal's own."""
    for name in ENV_NAMES:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("PROD", "True")
    for name, value in {**TRIGGERS, **own()}.items():
        monkeypatch.setenv(name, value)
    return monkeypatch


@pytest.fixture
def production(monkeypatch):
    """Production's process: production's names, no rehearsal setting."""
    for name in ENV_NAMES:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("PROD", "True")
    for name, value in PRODUCTION.items():
        monkeypatch.setenv(name, value)
    return monkeypatch


# --- (a) the settings guard -------------------------------------------------------------

def test_the_rehearsal_s_own_settings_pass(rehearsal):
    assert settings.rehearsal_problems() == ()
    settings.refuse_outside_the_rehearsal()


@pytest.mark.parametrize("setting", list(settings.REHEARSAL_OWN))
def test_each_setting_not_the_rehearsal_s_is_refused_naming_it(rehearsal, setting):
    for value in refused_values(setting):
        rehearsal.setenv(setting, value)
        problems = settings.rehearsal_problems()
        assert len(problems) == 1 and problems[0].startswith(setting + ": "), (value, problems)
        with pytest.raises(settings.BadSetting, match=f"^{setting}: "):
            settings.refuse_outside_the_rehearsal()


def test_the_dsn_s_key_is_never_printed(rehearsal):
    rehearsal.setenv("SENTRY_DSN", PRODUCTION["SENTRY_DSN"])
    assert "key@" not in "".join(settings.rehearsal_problems())


@pytest.mark.parametrize("trigger", list(TRIGGERS))
def test_each_rehearsal_setting_alone_makes_a_rehearsal_process(production, trigger):
    production.setenv(trigger, TRIGGERS[trigger])
    assert [p.split(":")[0] for p in settings.rehearsal_problems()] == list(settings.REHEARSAL_OWN)


def test_a_setting_not_given_is_left_to_required(rehearsal):
    # The setup job is given no R2 bucket setting, row store or DSN: not given, not refused;
    # `required` raises in production where one is read.
    for name in ("R2_BUCKET", "R2_PRIVATE_BUCKET", "ROW_STORE_URL", "SENTRY_DSN", "CLOCK_PLAN", "TBA_URL"):
        rehearsal.delenv(name)
    assert settings.rehearsal_problems() == ()
    with pytest.raises(settings.MissingSetting, match="R2_BUCKET"):
        settings.required("R2_BUCKET")


def test_local_mode_is_not_checked(rehearsal):
    # The contained rehearsal (PROD=False) runs on fakes with its own local addresses.
    rehearsal.setenv("PROD", "False")
    rehearsal.setenv("ROW_STORE_URL", "http://row-store.matchday.invalid")
    assert settings.rehearsal_problems() == ()


def test_a_wrong_names_file_widens_nothing(rehearsal, tmp_path):
    text = (BACKEND / "matchday" / "matchday.env").read_text()
    for broken, says in ((text.replace("MATCHDAY_R2_BUCKET=statbotics-matchday-site", "MATCHDAY_R2_BUCKET=statbotics-site"),
                          "not a statbotics-matchday name"),
                         (text.replace("MATCHDAY_ROW_STORE_URL=", "MATCHDAY_ROW_STORE=", 1), "MATCHDAY_ROW_STORE_URL is absent"),
                         (None, "are absent")):
        path = tmp_path / "matchday.env"
        if broken is None:
            path = tmp_path / "nowhere.env"
        else:
            path.write_text(broken)
        rehearsal.setattr(settings, "REHEARSAL_NAMES_FILE", path)
        with pytest.raises(settings.BadSetting, match=says):
            settings.rehearsal_problems()
        with pytest.raises(settings.BadSetting, match=says):
            settings.rehearsal_r2_bucket("statbotics-matchday-site")


def _cli(*args, env):
    return subprocess.run([sys.executable, *args], cwd=BACKEND, capture_output=True, text=True,
                          env={"PATH": "/usr/bin:/bin", **env})


def _full(**extra):
    env = {n: f"value-of-{n}" for n in settings.REQUIRED_SERVICE}
    env.update(PROD="True", ROW_STORE_SEND_BUDGET_S="15", ROW_STORE_RECORDS="google", **extra)
    return env


def test_a_rehearsal_process_given_production_s_bucket_does_not_start():
    """The server's start (`--check server`) and every job's import of `src.constants` refuse,
    naming the setting; the rehearsal's own settings start."""
    mine = {**TRIGGERS, **own()}
    started = _cli("-m", "src.settings", "--check", "server", env=_full(**mine))
    assert started.returncode == 0, started.stdout + started.stderr
    assert _cli("-c", "import src.constants", env=_full(**mine)).returncode == 0
    bad = {**mine, "R2_BUCKET": "statbotics-site"}
    checked = _cli("-m", "src.settings", "--check", "server", env=_full(**bad))
    assert checked.returncode == 1
    assert checked.stdout.splitlines() == [
        "bad setting: R2_BUCKET: 'statbotics-site' is not the rehearsal's 'statbotics-matchday-site'"
        " (MATCHDAY_R2_BUCKET in matchday.env), and CLOCK_PLAN, CURRENT_SEASON, TBA_URL is set"]
    imported = _cli("-c", "import src.constants", env=_full(**bad))
    assert imported.returncode != 0
    assert "BadSetting: R2_BUCKET: 'statbotics-site'" in imported.stderr


def test_production_is_unchanged_and_reads_no_names_file(production, tmp_path):
    """(c) With no rehearsal setting: no problem, every bucket opens, and the rehearsal's names
    file is never read (pointed at a file that does not exist)."""
    production.setattr(settings, "REHEARSAL_NAMES_FILE", tmp_path / "absent.env")
    assert settings.rehearsal() is False
    assert settings.rehearsal_problems() == ()
    settings.refuse_outside_the_rehearsal()
    for bucket in ("statbotics-site", "statbotics-private", "", "anything"):
        assert settings.rehearsal_r2_bucket(bucket) == bucket
    got = _cli("-c", "import src.constants as c; print(c.CURR_YEAR)", env=_full(**PRODUCTION))
    assert got.returncode == 0, got.stderr
    assert _cli("-m", "src.settings", "--check", "server", env=_full(**PRODUCTION)).returncode == 0


# --- (b) the R2 opener guard ------------------------------------------------------------

def r2_refused():
    n = names()
    return ["statbotics-site", "statbotics-private", n["MATCHDAY_INPUTS_BUCKET"], n["MATCHDAY_GCS_BUCKET"], "",
            "statbotics-matchday-sitf", "statbotics-matchday-private ", "Statbotics-matchday-site"]


@pytest.mark.parametrize("trigger", list(TRIGGERS))
def test_the_r2_guard_opens_only_the_rehearsal_s_two_buckets(production, trigger):
    production.setenv(trigger, TRIGGERS[trigger])
    n = names()
    for bucket in r2_refused():
        with pytest.raises(settings.BadSetting, match="^R2 bucket .* refused"):
            settings.rehearsal_r2_bucket(bucket)
    for bucket in (n["MATCHDAY_R2_BUCKET"], n["MATCHDAY_R2_PRIVATE_BUCKET"]):
        assert settings.rehearsal_r2_bucket(bucket) == bucket


class Boto:
    """boto3's client maker, recording: a refused bucket must never reach it."""

    def __init__(self):
        self.made = 0

    def client(self, service, **kwargs):
        self.made += 1
        return SimpleNamespace(meta=SimpleNamespace(events=SimpleNamespace(register=lambda *a, **k: None)))


@pytest.fixture
def boto(monkeypatch):
    import boto3

    b = Boto()
    monkeypatch.setattr(boto3, "client", b.client)
    return b


def test_r2mirror_refuses_before_its_client_is_made(rehearsal, boto):
    for bucket in r2_refused():
        with pytest.raises(settings.BadSetting):
            site_store.R2Mirror("acct", "key", "secret", bucket)
    assert boto.made == 0
    mirror = site_store.R2Mirror("acct", "key", "secret", names()["MATCHDAY_R2_PRIVATE_BUCKET"])
    assert boto.made == site_store.R2Mirror.CLIENTS
    # Its bucket is fixed once the guard has passed it.
    with pytest.raises(AttributeError):
        mirror.bucket = "statbotics-private"  # type: ignore[misc]


def _real_client_mirror(bucket):
    """An R2Mirror with botocore's real client (no request is sent: the handler and the stubbed
    sender stand between), and every request that reached the sender."""
    from botocore.stub import Stubber

    mirror = site_store.R2Mirror("acct", "key", "secret", bucket)
    return mirror, Stubber(mirror._client)


def test_the_mirror_s_client_refuses_another_bucket_before_any_request(production):
    """Every request through a mirror's client is held to its bucket, in production as in the
    rehearsal: a foreign `Bucket` or `CopySource` is refused before the request is built."""
    mirror = site_store.R2Mirror("acct", "key", "secret", "statbotics-matchday-site")
    sent = []

    def record(request, **kwargs):  # the last step before botocore's network call
        sent.append(request.url)
        raise AssertionError("a request reached the sender")

    mirror._client.meta.events.register("before-send.s3", record)
    calls = (lambda c: c.delete_objects(Bucket="statbotics-site", Delete={"Objects": [{"Key": "k"}]}),
             lambda c: c.put_object(Bucket="statbotics-private", Key="k", Body=b""),
             lambda c: c.get_object(Bucket="statbotics-matchday-sitf", Key="k"),
             lambda c: c.copy_object(Bucket="statbotics-matchday-site", Key="k",
                                     CopySource={"Bucket": "statbotics-site", "Key": "x"}),
             lambda c: c.copy_object(Bucket="statbotics-matchday-site", Key="k", CopySource="statbotics-site/x"))
    for call in calls:
        with pytest.raises(site_store.ForeignBucket):
            call(mirror._client)
    # Setting the mirror's private attribute does not widen what its client may name.
    mirror._bucket = "statbotics-site"
    with pytest.raises(site_store.ForeignBucket):
        mirror.delete(["k"])
    assert sent == []


def test_production_s_own_calls_pass_the_client_s_handler(production):
    """(c) A production mirror's own calls (put, get, copy within its bucket, delete, list) name
    only its bucket and reach the sender unchanged."""
    mirror, stubber = _real_client_mirror("statbotics-site")
    expect = {"Bucket": "statbotics-site"}
    stubber.add_response("put_object", {}, dict(expect, Key="a.bin", Body=b"x", ContentType="application/octet-stream",
                                                CacheControl="c"))
    import io

    from botocore.response import StreamingBody

    stubber.add_response("get_object", {"Body": StreamingBody(io.BytesIO(b"x"), 1), "ETag": '"e"'},
                         dict(expect, Key="a.bin"))
    stubber.add_response("copy_object", {}, dict(expect, Key="b.bin", CopySource={"Bucket": "statbotics-site",
                                                                                   "Key": "a.bin"},
                                                 MetadataDirective="REPLACE", ContentType="application/octet-stream",
                                                 CacheControl="c"))
    stubber.add_response("delete_objects", {}, dict(expect, Delete={"Objects": [{"Key": "a.bin"}], "Quiet": True}))
    stubber.add_response("list_objects_v2", {"Contents": []}, dict(expect, Prefix="p"))
    with stubber:
        mirror.put("a.bin", b"x", "c")
        assert mirror.get_tagged("a.bin")[1] == '"e"'
        mirror.copy("a.bin", "b.bin", "c")
        mirror.delete(["a.bin"])
        assert mirror.list("p") == []
        stubber.assert_no_pending_responses()


def test_the_inputs_bucket_named_as_an_r2_bucket_widens_nothing(rehearsal, tmp_path):
    text = (BACKEND / "matchday" / "matchday.env").read_text()
    path = tmp_path / "matchday.env"
    path.write_text(text.replace("MATCHDAY_R2_BUCKET=statbotics-matchday-site",
                                 "MATCHDAY_R2_BUCKET=statbotics-matchday-inputs"))
    rehearsal.setattr(settings, "REHEARSAL_NAMES_FILE", path)
    with pytest.raises(settings.BadSetting, match="names the inputs bucket"):
        settings.rehearsal_r2_bucket("statbotics-matchday-inputs")


def test_every_opener_is_refused_production_s_buckets(rehearsal, boto, monkeypatch):
    """Each place that opens an R2 bucket (tests/test_r2_openers.py lists them) meets the guard:
    site_store's site and private buckets, the setup job's two."""
    from google.cloud import storage as gcs

    from matchday import setup

    monkeypatch.setattr(gcs, "Client", lambda *a, **k: SimpleNamespace(bucket=lambda name: SimpleNamespace(name=name)))
    for var in site_store.R2_VARS[:3]:
        rehearsal.setenv(var, "placeholder")
    n = names()
    for bucket in ("statbotics-site", "statbotics-private"):
        rehearsal.setenv("R2_BUCKET", bucket)
        monkeypatch.setattr(site_store, "_r2", None)
        with pytest.raises(settings.BadSetting):
            site_store._backend()
        rehearsal.setenv("R2_BUCKET", n["MATCHDAY_R2_BUCKET"])
        rehearsal.setenv("R2_PRIVATE_BUCKET", bucket)
        monkeypatch.setattr(site_store, "_private_r2", None)
        with pytest.raises(settings.BadSetting):
            site_store.private()
        rehearsal.setenv("R2_PRIVATE_BUCKET", n["MATCHDAY_R2_PRIVATE_BUCKET"])
        with pytest.raises(settings.BadSetting):
            setup._open("p", n["MATCHDAY_GCS_BUCKET"], bucket, n["MATCHDAY_R2_PRIVATE_BUCKET"])
    assert boto.made == 0
    # The setup job opens its site bucket first: with the rehearsal's site bucket and
    # production's as its private one, only the rehearsal's gets a client.
    with pytest.raises(settings.BadSetting):
        setup._open("p", n["MATCHDAY_GCS_BUCKET"], n["MATCHDAY_R2_BUCKET"], "statbotics-private")
    assert boto.made == site_store.R2Mirror.CLIENTS
    monkeypatch.setattr(site_store, "_r2", None)
    monkeypatch.setattr(site_store, "_private_r2", None)
    assert site_store._backend().bucket == n["MATCHDAY_R2_BUCKET"]
    assert site_store.private().bucket == n["MATCHDAY_R2_PRIVATE_BUCKET"]
