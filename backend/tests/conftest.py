import pytest

import src.tba.cache as tba_cache
from src.data import trailing
from src.google import site_store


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
    monkeypatch.setattr(site_store, "PROD", False)
    return site_store.reset_fake()


@pytest.fixture(autouse=True)
def _trailing_window_closed(monkeypatch):
    """Pin the trailing window closed so tests do not depend on the date."""
    monkeypatch.setattr(trailing, "trailing_window_open", lambda now=None: False)


@pytest.fixture
def trailing_open(monkeypatch):
    """Opt-in: pin the trailing window open."""
    monkeypatch.setattr(trailing, "trailing_window_open", lambda now=None: True)


@pytest.fixture(autouse=True)
def _clean_tba_cache_state():
    """The TBA cache manifest/dirty/hydrated sets are process-local module
    state written by get_tba; isolate every test from it."""
    tba_cache.reset_state()
    yield
    tba_cache.reset_state()
