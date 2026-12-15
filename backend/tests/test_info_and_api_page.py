"""/info health fields (item 17) and the API reference text with no key
code left (item 2)."""

from pathlib import Path

import pytest

import main
from src import failures
from src.google import storage
from tests.fake_gcs import FakeBucket


@pytest.fixture(autouse=True)
def bucket(monkeypatch):
    """/info reads trailing/status.json from the pipeline's store; a read
    that fails raises, so every test here gives it a bucket (empty: no
    trailing status)."""
    b = FakeBucket()
    monkeypatch.setattr(storage, "_bucket", lambda: b)
    return b


OLD_FLAGS = (
    "SEED_INCOMPLETE",
    "PUBLISH_SKIPPED",
    "PARTIAL_SKIPPED",
    "HOME_FILES_ERROR",
    "LIVE_COPIES_ERROR",
    "INVARIANTS",
    "R2_MIRROR",
)


def test_info_has_none_of_the_old_flags(monkeypatch):
    """The failure check and /info FAILURES replace them (interfaces 4)."""
    monkeypatch.setattr(main, "_read_hist_epochs", lambda: {})
    info = main.get_info()
    assert not set(OLD_FLAGS) & set(info)
    from src.data import invariants

    assert not hasattr(invariants, "last_results")


def test_info_shows_release_commit_and_failures(monkeypatch):
    monkeypatch.setattr(main, "_read_hist_epochs", lambda: {})
    monkeypatch.setenv("RELEASE_COMMIT", "c" * 40)
    with failures.run("tick") as run:
        failures.change_seen(2027)
        run.fail("live-copy-behind", "event/2027casf")
    info = main.get_info()
    assert info["RELEASE_COMMIT"] == "c" * 40
    tick = info["FAILURES"]["tick"]
    assert "change_seen" not in tick
    assert [(f["kind"], f["subject"]) for f in tick["failures"]] == [
        ("live-copy-behind", "event/2027casf")
    ]


def test_api_text_says_no_key_and_key_code_is_gone():
    assert "No key is needed" in main.app.description
    assert "statbotics.popcornpenguins.com/docs/api" in main.app.description
    assert "CSV exports" not in main.app.description
    paths = {r.path for r in main.app.routes}
    assert not any("generate_key" in p for p in paths)
    root = Path(main.__file__).parent
    assert not (root / "src" / "auth.py").exists()
    assert "AUTH_KEY_BLACKLIST" not in (root / "src" / "constants.py").read_text()
