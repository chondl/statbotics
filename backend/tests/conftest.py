import os

# Before any `src` import: tests run in local mode (interfaces 1.1), so the
# local defaults apply and nothing is sent to Sentry (SENTRY_DSN is empty).
os.environ.setdefault("PROD", "False")
# A table read in the publish path is tried again after these waits (F1.10);
# tests never wait out the production 5, 10 and 20 s.
os.environ.setdefault("PUBLISH_READ_RETRY_S", "0,0,0")

import pytest  # noqa: E402

import src.tba.cache as tba_cache  # noqa: E402
from src import failures  # noqa: E402
from src.data import trailing  # noqa: E402
from src.failures import sentry  # noqa: E402
from src.google import site_store  # noqa: E402


@pytest.fixture(autouse=True)
def private():
    """A fresh in-memory private bucket for every test (interfaces 2)."""
    return site_store.reset_private_fake()


@pytest.fixture(autouse=True)
def failures_seen(monkeypatch):
    """The failure record's test hook (interfaces 3.3), emptied per test:
    ``(source, "start" | "fail" | "note" | "clear", kind, subject)``.
    The hook is off (None) outside tests. The record's waits (between tries,
    between two writes of one object) are 0, so no test waits out a
    production interval."""
    monkeypatch.setattr(failures, "RETRY_WAIT_S", 0)
    monkeypatch.setattr(failures, "MIN_WRITE_GAP_S", 0)
    seen: list = []
    monkeypatch.setattr(failures, "OBSERVED", seen)
    failures.reset_for_tests()
    return seen


@pytest.fixture(autouse=True)
def sentry_sent(monkeypatch):
    """Every event the server would send to Sentry, as dicts (interfaces 5.1)."""
    sent: list = []
    monkeypatch.setattr(sentry, "SENDER", sent.append)
    sentry.reset_route_cap()
    return sent


@pytest.fixture(autouse=True)
def run_lines(monkeypatch):
    """Every run line the server would send to Sentry, as dicts (the run
    lines design), apart from ``sentry_sent``; the day's ceiling is reset."""
    sent: list = []
    monkeypatch.setattr(sentry, "RUN_LINE_SENDER", sent.append)
    sentry.reset_run_lines()
    return sent


@pytest.fixture(autouse=True)
def api_lines(monkeypatch):
    """Every API latency line the server would send to Sentry, as dicts (the
    API latency lines design), apart from ``sentry_sent``; a fresh count of
    requests and intervals, and no open run, per test."""
    sent: list = []
    monkeypatch.setattr(sentry, "API_LINE_SENDER", sent.append)
    from src.failures import api_lines as al, open_runs

    open_runs.reset_for_tests()
    al.reset_for_tests()
    return sent


@pytest.fixture(autouse=True)
def _gate_always_probes(request, monkeypatch):
    """Gate tests probe on every call unless they test the five-minute
    cadence itself (marker ``cadence``)."""
    if request.node.get_closest_marker("cadence"):
        return
    import src.data.router as data_router

    monkeypatch.setattr(data_router, "_probe_due_now", lambda: True)


@pytest.fixture(autouse=True)
def _no_real_gcs(monkeypatch):
    """Tests reach nothing outside the container: a test that did not put a
    fake bucket in place gets an error at once instead of a real Google
    client (which probes the environment and the metadata server)."""
    import src.google.storage as gcs_storage

    def refuse(*args, **kwargs):
        raise RuntimeError("tests use tests/fake_gcs.py, never Google's storage")

    monkeypatch.setattr(gcs_storage.storage, "Client", refuse)


@pytest.fixture(autouse=True)
def mirror(monkeypatch):
    """A fresh in-memory R2 mirror for every test; the R2 variables are
    cleared so no test can reach Cloudflare."""
    for var in site_store.R2_VARS:
        monkeypatch.delenv(var, raising=False)
    return site_store.reset_fake()


@pytest.fixture(autouse=True)
def _trailing_window_closed(monkeypatch):
    """Pin the trailing window closed so tests do not depend on the date."""
    monkeypatch.setattr(trailing, "trailing_window_open", lambda now=None: False)


@pytest.fixture
def trailing_open(monkeypatch):
    """Opt-in: pin the trailing window open."""
    monkeypatch.setattr(trailing, "trailing_window_open", lambda now=None: True)


class _NoNetworkSession:
    headers: dict = {}

    def get(self, url, *args, **kwargs):
        raise AssertionError(f"test reached The Blue Alliance: {url}")


@pytest.fixture(autouse=True)
def _no_tba_network(monkeypatch):
    """Tests reach nothing outside the container: a TBA request that no fake
    answers fails the test. Use tests/fake_tba.py to replay recorded answers."""
    import src.tba.main as tba_main

    monkeypatch.setattr(tba_main, "session", _NoNetworkSession())


@pytest.fixture(autouse=True)
def _read_back_objects_no_store():
    """Every write the suite makes to an object the pipeline reads back
    (``state_objects.READ_BACK``: the snapshots, all of ``state/``, the TBA
    cache archives, ``trailing/status.json``, ``manifest.json``) carries
    ``Cache-Control: no-store``, so Google's storage never serves a cached
    older copy. Checked on the fake bucket's record of writes, after every
    test, so a new writer of such an object cannot forget the header.
    The generations this process wrote are forgotten between tests."""
    from src.google import state_objects
    from tests import fake_gcs

    state_objects.reset_for_tests()
    fake_gcs.MADE.clear()
    yield
    missing = sorted(
        {
            (name, cache_control)
            for bucket in fake_gcs.MADE
            for name, cache_control in bucket.writes
            if state_objects.reads_back(name) and cache_control != state_objects.NO_STORE
        }
    )
    fake_gcs.MADE.clear()
    assert not missing, f"written without Cache-Control: no-store: {missing}"


@pytest.fixture(autouse=True)
def _clean_tba_cache_state():
    """The TBA cache manifest/dirty/hydrated sets are process-local module
    state written by get_tba; isolate every test from it."""
    tba_cache.reset_state()
    yield
    tba_cache.reset_state()
