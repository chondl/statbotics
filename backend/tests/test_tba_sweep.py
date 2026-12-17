"""Daily historical-year revalidation sweep tests (TBA cache design §2.3).

Covers: the round-robin cursor (2021 skip, wraparound, persistence across
processes via the global archive's manifest), serial conditional-GET request
shapes, 304 vs 200 handling, the changed-year reprocess trigger (exactly
once; deferred etag recording so a failed reprocess is retried), and the
cold-year skip. No real TBA or GCS access.
"""

import json
import os
import pickle
from datetime import timedelta
from pathlib import Path

import pytest

import src.data.main as data_main
import src.data.sweep as sweep
import src.tba.cache as tba_cache
import src.tba.main as tba_main
from src import failures
from src.constants import CURR_YEAR
from tests.fake_tba import FakeTBA as RepoFakeTBA

OLD_TS = "2020-01-01T00:00:00Z"


@pytest.fixture
def gcs(monkeypatch, tmp_path):
    """Fake GCS archive store + isolated local cache dir."""
    monkeypatch.setattr(tba_main, "TBA_CACHE_DIR", str(tmp_path / "cache"))
    store = {}
    monkeypatch.setattr(tba_cache, "_download_archive", lambda name: store.get(name))
    monkeypatch.setattr(
        tba_cache, "_upload_archive", lambda name, data: store.__setitem__(name, data)
    )
    return store


@pytest.fixture
def reprocess_calls(monkeypatch):
    calls = []
    monkeypatch.setattr(data_main, "reprocess_year", lambda year: calls.append(year))
    return calls


@pytest.fixture
def no_tba(monkeypatch):
    def boom(url, etag=None):
        raise AssertionError("unexpected TBA request: " + url)

    monkeypatch.setattr(tba_main, "_get_tba", boom)


class FakeTBA:
    """Recording _get_tba double: responses[url] is "304", "error", or a
    (data, etag) tuple for a 200."""

    def __init__(self, monkeypatch, responses=None):
        self.calls = []
        self.responses = responses or {}
        monkeypatch.setattr(tba_main, "_get_tba", self)

    def __call__(self, url, etag=None):
        self.calls.append((url, etag))
        resp = self.responses.get(url, "304")
        if resp == "304":
            return True, etag
        if resp == "error":
            return False, None
        return resp


def _seed_path(url, data=("cached",)):
    path = os.path.join(tba_main.TBA_CACHE_DIR, url)
    os.makedirs(path, exist_ok=True)
    with open(os.path.join(path, "data.p"), "wb") as f:
        pickle.dump(list(data), f)
    tba_cache._manifest[url] = {"etag": 'W/"' + url + '"', "last_validated": OLD_TS}


def _seed_year(year):
    urls = [
        "events/%d" % year,
        "event/%daaa/matches" % year,
        "event/%daaa/rankings" % year,
    ]
    for url in urls:
        _seed_path(url)
    return urls


def _read_pickle(url):
    with open(os.path.join(tba_main.TBA_CACHE_DIR, url, "data.p"), "rb") as f:
        return pickle.load(f)


"""
1. Cursor round-robin: 2021 skip, wraparound, restart on garbage
"""


def test_next_sweep_year_round_robin():
    assert sweep.next_sweep_year(2002) == 2003
    assert sweep.next_sweep_year(2020) == 2022  # 2021 never existed
    assert sweep.next_sweep_year(CURR_YEAR - 2) == CURR_YEAR - 1
    assert sweep.next_sweep_year(CURR_YEAR - 1) == 2002  # wraparound


def test_normalize_cursor():
    assert sweep.normalize_cursor(None) == 2002  # first ever run
    assert sweep.normalize_cursor(1999) == 2002
    assert sweep.normalize_cursor(CURR_YEAR) == 2002  # never the current year
    assert sweep.normalize_cursor(2021) == 2022
    assert sweep.normalize_cursor(2015) == 2015


def test_sweep_skips_live_trailing_year(trailing_open):
    # While the trailing window is open only trailing cycles write the
    # trailing year: the cursor wraps past it to the oldest year.
    assert sweep.normalize_cursor(CURR_YEAR - 1) == 2002
    assert sweep.next_sweep_year(CURR_YEAR - 2) == 2002
    assert sweep.normalize_cursor(CURR_YEAR - 2) == CURR_YEAR - 2


"""
2. Cold-year skip: no manifest -> no TBA requests, cursor still advances
"""


def test_cold_year_skips_without_tba_traffic(gcs, no_tba, reprocess_calls):
    result = sweep.revalidate_tba()

    assert result["status"] == "skipped"  # nothing to revalidate yet
    assert result["year"] == 2002
    assert result["next_year"] == 2003
    assert result["reprocessed"] is False
    assert reprocess_calls == []


def test_the_sweep_pays_what_the_row_store_is_owed_inside_its_run(gcs, no_tba, reprocess_calls, monkeypatch):
    from src import failures

    paid = []
    monkeypatch.setattr(sweep, "pay_owed", lambda: paid.append(failures.current().source))
    sweep.revalidate_tba()
    assert paid == ["job-tba-sweep"]


def test_cursor_persists_across_processes(gcs, no_tba):
    sweep.revalidate_tba()  # 2002 -> cursor 2003, persisted to GCS
    assert "global" in gcs

    tba_cache.reset_state()  # simulate a process restart

    result = sweep.revalidate_tba()

    assert result["year"] == 2003  # cursor came back from the global archive
    assert result["next_year"] == 2004


def test_cursor_skip_and_wraparound_in_sweep(gcs, no_tba):
    tba_cache.set_sweep_cursor(2020)
    assert sweep.revalidate_tba()["next_year"] == 2022  # 2021 skipped

    tba_cache.reset_state()
    tba_cache.set_sweep_cursor(CURR_YEAR - 1)
    result = sweep.revalidate_tba()
    assert result["year"] == CURR_YEAR - 1
    assert result["next_year"] == 2002  # wraps to the oldest year


"""
3. Serial conditional GETs; 304 -> last_validated only, no reprocess
"""


def test_all_304_refreshes_last_validated_only(gcs, reprocess_calls, monkeypatch):
    urls = _seed_year(2019)
    tba_cache.set_sweep_cursor(2019)
    fake = FakeTBA(monkeypatch)

    result = sweep.revalidate_tba()

    # One conditional GET per manifest-tracked path, serially, each carrying
    # the stored etag as If-None-Match.
    assert fake.calls == [(url, 'W/"' + url + '"') for url in sorted(urls)]
    for url in urls:
        assert tba_cache._manifest[url]["last_validated"] != OLD_TS
        assert tba_cache.stored_etag(url) == 'W/"' + url + '"'  # unchanged
        assert _read_pickle(url) == ["cached"]  # pickle untouched
    assert result["status"] == "success"
    assert result["changed"] == 0
    assert result["reprocessed"] is False
    assert reprocess_calls == []  # unchanged year: no reprocess
    assert "2019" not in tba_cache._dirty  # no content change


"""
4. 200 -> pickle + etag rewritten, year marked changed, reprocess exactly once
"""


def test_200_rewrites_pickle_and_reprocesses_once(gcs, reprocess_calls, monkeypatch):
    _seed_year(2019)
    tba_cache.set_sweep_cursor(2019)
    changed_url = "event/2019aaa/matches"
    fake = FakeTBA(monkeypatch, {changed_url: (["fresh"], 'W/"new"')})

    result = sweep.revalidate_tba()

    assert _read_pickle(changed_url) == ["fresh"]
    assert tba_cache.stored_etag(changed_url) == 'W/"new"'
    assert reprocess_calls == [2019]  # exactly once
    assert result["status"] == "success"
    assert result["changed"] == 1
    assert result["changed_paths"] == [changed_url]
    assert result["reprocessed"] is True
    # The rewritten year archive was persisted with the new pickle + etag.
    assert "2019" in gcs
    out = os.path.join(tba_main.TBA_CACHE_DIR, "unpacked")
    manifest = tba_cache.extract_archive(gcs["2019"], out)
    assert manifest[changed_url]["etag"] == 'W/"new"'
    with open(os.path.join(out, changed_url, "data.p"), "rb") as f:
        assert pickle.load(f) == ["fresh"]
    assert len(fake.calls) == 3  # still one serial GET per path


def test_failed_reprocess_keeps_old_etag_for_retry(gcs, monkeypatch):
    """Revalidation must never update stored etag state while published data
    is stale: if the reprocess fails, the old etag stays so the next visit of
    this year re-detects the change and retries."""
    _seed_year(2019)
    tba_cache.set_sweep_cursor(2019)
    changed_url = "event/2019aaa/matches"
    FakeTBA(monkeypatch, {changed_url: (["fresh"], 'W/"new"')})

    def boom(year):
        raise RuntimeError("reprocess failed")

    monkeypatch.setattr(data_main, "reprocess_year", boom)

    # The failure goes up: the sweep's run records it for the season and the
    # route answers 5xx (test_route_failures.py).
    with pytest.raises(RuntimeError, match="reprocess failed"):
        sweep.revalidate_tba()

    assert tba_cache.stored_etag(changed_url) == 'W/"' + changed_url + '"'
    assert "2019" not in tba_cache._dirty  # stored archive keeps old etags
    # The cursor still advances: one year per day, always.
    assert tba_cache.sweep_cursor() == 2020


def test_a_reprocess_that_published_but_failed_a_health_check_records_its_etags(
    gcs, monkeypatch, failures_seen
):
    """Seeing-ship review, finding 3: a health check failure is recorded and
    the season stays failing, but the reprocess published, so its etags are
    recorded and the next visit does not reprocess the season again."""
    from src import failures

    _seed_year(2019)
    tba_cache.set_sweep_cursor(2019)
    changed_url = "event/2019aaa/matches"
    FakeTBA(monkeypatch, {changed_url: (["fresh"], 'W/"new"')})

    def publishes_and_fails_a_check(year):
        failures.current().fail("health-check-failed", str(year))

    monkeypatch.setattr(data_main, "reprocess_year", publishes_and_fails_a_check)

    result = sweep.revalidate_tba()

    assert result["reprocessed"] is True
    assert tba_cache.stored_etag(changed_url) == 'W/"new"'
    assert "reprocess:2019" not in result.get("errors", [])
    assert result["failed"] is True  # the route answers 500: the check failed
    assert ("job-tba-sweep", "fail", "health-check-failed", "2019") in failures_seen


@pytest.mark.parametrize("kind", ["row-store-failed", "row-store-differs"])
def test_a_sweep_whose_reprocess_records_a_row_store_failure_records_its_etags(gcs, monkeypatch, failures_seen, kind):
    """Phase 1 review, finding 3: the row store's failures are recorded after the
    season's files and snapshot are published, so reprocessing the season again would
    change nothing; its etags are recorded and the failure stands."""
    from src import failures

    _seed_year(2019)
    tba_cache.set_sweep_cursor(2019)
    changed_url = "event/2019aaa/matches"
    FakeTBA(monkeypatch, {changed_url: (["fresh"], 'W/"new"')})

    def publishes_and_the_row_store_fails(year):
        failures.current().fail(kind, f"row_store/matches/{year}")

    monkeypatch.setattr(data_main, "reprocess_year", publishes_and_the_row_store_fails)

    result = sweep.revalidate_tba()

    assert result["reprocessed"] is True
    assert tba_cache.stored_etag(changed_url) == 'W/"new"'
    assert "reprocess:2019" not in result.get("errors", [])
    assert ("job-tba-sweep", "fail", kind, "row_store/matches/2019") in failures_seen


def test_a_reprocess_that_recorded_another_failure_keeps_the_old_etags(gcs, monkeypatch):
    from src import failures

    _seed_year(2019)
    tba_cache.set_sweep_cursor(2019)
    changed_url = "event/2019aaa/matches"
    FakeTBA(monkeypatch, {changed_url: (["fresh"], 'W/"new"')})

    def fails_a_check_and_a_write(year):
        failures.current().fail("health-check-failed", str(year))
        failures.current().fail("write-failed", "2019")

    monkeypatch.setattr(data_main, "reprocess_year", fails_a_check_and_a_write)

    result = sweep.revalidate_tba()

    assert result["reprocessed"] is False
    assert "reprocess:2019" in result["errors"]
    assert tba_cache.stored_etag(changed_url) == 'W/"' + changed_url + '"'


def test_a_path_tba_does_not_answer_is_a_note_and_keeps_its_etag(
    gcs, reprocess_calls, monkeypatch, failures_seen
):
    """F2.1: TBA not answering a path is a note of the sweep's run; the
    path's etag stays, so the next visit of the season asks again."""
    _seed_year(2019)
    tba_cache.set_sweep_cursor(2019)
    bad_url = "event/2019aaa/rankings"
    fake = FakeTBA(monkeypatch)

    def no_answer(url, etag=None):
        if url == bad_url:
            raise tba_main.TBAUnavailable(url, None)
        return fake(url, etag)

    monkeypatch.setattr(tba_main, "_get_tba", no_answer)
    result = sweep.revalidate_tba()
    assert result["unanswered"] == [bad_url]
    assert result["status"] == "success" and "failed" not in result
    assert ("job-tba-sweep", "note", "tba-unavailable", "2019") in failures_seen
    assert not any(what == "fail" for _, what, _, _ in failures_seen)
    assert tba_cache.stored_etag(bad_url) == 'W/"' + bad_url + '"'
    assert reprocess_calls == []


"""
7. Every answer read through the shared reader (requirements F2), with the
   repository's fake TBA, which answers through tba_main.read_answer
"""

HELD = "event/2019aaa/matches"


@pytest.fixture
def held(gcs, monkeypatch, tmp_path):
    """Season 2019 held: three paths with pickles and stored etags; TBA
    answers each with a 304 until a test says otherwise."""
    urls = _seed_year(2019)
    fake = RepoFakeTBA.install(monkeypatch, tba_main.TBA_CACHE_DIR)
    for url in urls:
        fake.answer(url, ["cached"])
        fake.etag(url, tba_cache.stored_etag(url))
    tba_cache.set_sweep_cursor(2019)
    return fake


def _visit(year=2019):
    """The sweep's visit of a season (the cursor set back to it)."""
    tba_cache.set_sweep_cursor(year)
    return sweep.revalidate_tba()


def _stored(private):
    return json.loads(private.objects["failures/job-tba-sweep.json"])


def _untouched(url):
    assert tba_cache.stored_etag(url) == 'W/"' + url + '"'
    assert _read_pickle(url) == ["cached"]


@pytest.mark.parametrize(
    "answer, what, kind, subject",
    [
        (503, "note", "tba-unavailable", "2019"),
        ("timeout", "note", "tba-unavailable", "2019"),
        (429, "note", "tba-limited", "2019"),
        (401, "fail", "tba-rejected", "2019"),
        (403, "fail", "tba-rejected", "2019"),
        (418, "fail", "tba-unreadable", "2019aaa"),
    ],
)
def test_each_fault_is_read_as_the_reader_reads_it_and_keeps_what_is_stored(
    held, reprocess_calls, failures_seen, private, answer, what, kind, subject
):
    if answer == "timeout":
        held.timeout(HELD)
    else:
        held.status(HELD, answer, b'{"x": 1}')

    result = sweep.revalidate_tba()

    assert ("job-tba-sweep", what, kind, subject) in failures_seen
    assert [(k, s) for _, w, k, s in failures_seen if w in ("fail", "note")] == [(kind, subject)]
    assert result.get("failed", False) is (what == "fail")
    assert result["unanswered"] == [HELD]
    _untouched(HELD)
    assert reprocess_calls == []
    if kind == "tba-unreadable":
        assert [k for k, _ in private.list("evidence/tba/") if "/event/2019aaa/matches." in k]

    # The next visit of the season asks the path again, with the stored etag.
    held.calls.clear()
    _visit()
    assert (HELD, 'W/"' + HELD + '"') in held.calls


def test_a_refused_key_stops_the_visit_at_the_first_refusal(held, failures_seen):
    """Every path answers 401 while TBA refuses the key: the sweep asks no
    more of them, and the season's failure is one tba-rejected."""
    for url in list(held.sequences):
        held.status(url, 401)
    result = sweep.revalidate_tba()
    assert len(held.calls) == 1
    assert result["failed"] is True
    assert [k for _, w, k, _ in failures_seen if w == "fail"] == ["tba-rejected"]
    for url in held.sequences:
        _untouched(url)


def test_a_404_for_a_held_path_keeps_it_and_is_one_standing_failure_naming_it(
    held, reprocess_calls, failures_seen, sentry_sent, private, monkeypatch
):
    """The owner's decision (Tue 2026-12-15): keep the event and record a
    failure naming it, until someone decides. Nothing changes for visitors;
    one Sentry error, then log lines at every later visit."""
    held.status(HELD, 404)

    result = sweep.revalidate_tba()

    assert ("job-tba-sweep", "fail", "tba-gone", HELD) in failures_seen
    assert result["gone"] == [HELD] and result["failed"] is True
    _untouched(HELD)
    assert reprocess_calls == []
    errors = [e for e in sentry_sent if e.get("level") == "error"]
    assert len(errors) == 1
    # Titled by the report rule, as every failure is.
    assert errors[0]["message"] == f"TBA no longer has it: 404 for {HELD}; the stored answer stays (job-tba-sweep)"
    assert errors[0]["tags"] == {"part": "pipeline", "source": "job-tba-sweep", "kind": "tba-gone", "subject": HELD}

    # A visit 30 days later: still standing, a log line, not a new error.
    later = failures.now() + timedelta(days=30)
    monkeypatch.setattr(failures, "now", lambda: later)
    _visit()
    assert len([e for e in sentry_sent if e.get("level") == "error"]) == 1
    record = _stored(private)
    assert [(f["kind"], f["subject"]) for f in record["failures"]] == [("tba-gone", HELD)]
    # The season itself is not failing: its visit counts as successful.
    assert "2019" in record["last_ok_by_season"]
    # The failure check answers failing while it stands, whatever the time.
    v = failures.verdict(later + timedelta(days=90))
    assert ("job-tba-sweep", "failed", "tba-gone", HELD) in [
        (i.source, i.reason, i.kind, i.subject) for i in v.failing
    ]


def test_a_gone_path_clears_when_tba_answers_it_again(held, private):
    held.status(HELD, 404)
    sweep.revalidate_tba()
    assert _stored(private)["failures"]

    held.answer(HELD, ["cached"])
    held.etag(HELD, 'W/"' + HELD + '"')
    _visit()
    assert _stored(private)["failures"] == []
    _untouched(HELD)


def test_a_settled_path_is_not_asked_and_its_failure_clears(held, private, monkeypatch):
    held.status(HELD, 404)
    sweep.revalidate_tba()
    assert _stored(private)["failures"]

    monkeypatch.setattr(tba_main, "SETTLED", frozenset({HELD}))
    held.calls.clear()
    # The settled path's failure clears at the sweep's next run, whichever
    # season it visits; the path is not asked again and its answer stays.
    result = _visit(2020)
    assert result["year"] == 2020
    assert _stored(private)["failures"] == []
    _visit()
    assert HELD not in [u for u, _ in held.calls]
    _untouched(HELD)


def _gone_in(source, private):
    """The paths a source's stored record holds ``tba-gone`` for."""
    raw = private.objects.get(f"failures/{source}.json")
    record = {"failures": []} if raw is None else json.loads(raw)
    return [f["subject"] for f in record["failures"] if f["kind"] == "tba-gone"]


def _gone_failing(at):
    return [(i.source, i.subject) for i in failures.verdict(at).failing if i.kind == "tba-gone"]


def test_a_settled_path_recorded_by_a_cycle_clears_at_the_next_tick_with_no_sweep(
    private, monkeypatch
):
    """The tick and both cycles record ``tba-gone`` too, and stop reading a
    path by design (a completed event, a closed trailing window, a rollover).
    Settling the path clears it in every source's record at the next run of
    any source, here a tick that reads no path."""
    path = "event/2027aaa/matches"
    with failures.run("cycle-current", long=True):
        tba_main.gone(path)
    assert _gone_in("cycle-current", private) == [path]

    monkeypatch.setattr(tba_main, "SETTLED", frozenset({path}))
    with failures.run("tick"):
        pass
    assert _gone_in("cycle-current", private) == []
    assert _gone_failing(failures.now() + timedelta(days=30)) == []


TRAILING_PATH = "event/2026aaa/matches"


@pytest.fixture
def trailing_held(gcs, monkeypatch):
    """Season 2026 held, the trailing season whose window has closed (the
    conftest pins it closed): the sweep visits it like any past season."""
    urls = _seed_year(2026)
    fake = RepoFakeTBA.install(monkeypatch, tba_main.TBA_CACHE_DIR)
    for url in urls:
        fake.answer(url, ["cached"])
        fake.etag(url, tba_cache.stored_etag(url))
    return fake


def test_a_trailing_paths_failure_clears_when_tba_answers_it_after_the_window_closed(
    trailing_held, private
):
    """Recorded by a trailing cycle, which never reads 2026 again once the
    window closed: TBA answering the path to the sweep clears it there too."""
    with failures.run("cycle-trailing", long=True):
        tba_main.gone(TRAILING_PATH)
    assert _gone_in("cycle-trailing", private) == [TRAILING_PATH]

    result = _visit(2026)
    assert result["year"] == 2026 and result["gone"] == []
    assert _gone_in("cycle-trailing", private) == []
    assert _gone_failing(failures.now() + timedelta(days=30)) == []


def test_a_trailing_paths_failure_clears_when_settled_after_the_window_closed(
    trailing_held, private, monkeypatch
):
    with failures.run("cycle-trailing", long=True):
        tba_main.gone(TRAILING_PATH)
    monkeypatch.setattr(tba_main, "SETTLED", frozenset({TRAILING_PATH}))
    with failures.run("job-team-refresh", long=True):
        pass
    assert _gone_in("cycle-trailing", private) == []
    assert _gone_failing(failures.now() + timedelta(days=30)) == []


def test_a_settled_path_is_cleared_in_other_records_once_per_process(private, monkeypatch):
    """SETTLED is code, fixed for the process, and no run records a settled
    path, so other sources' records are read for it once, not at every run."""
    path = "event/2027aaa/matches"
    with failures.run("cycle-current", long=True):
        tba_main.gone(path)
    monkeypatch.setattr(tba_main, "SETTLED", frozenset({path}))
    with failures.run("tick"):
        pass
    reads = []
    real = private.get_tagged
    monkeypatch.setattr(private, "get_tagged", lambda key: reads.append(key) or real(key))
    with failures.run("tick"):
        pass
    assert set(reads) == {"failures/tick.json"}


def test_the_settled_paths_file_is_a_list_of_paths_with_their_decision():
    raw = json.loads(
        (Path(tba_main.__file__).parent / "settled_paths.json").read_text()
    )
    for entry in raw["settled"]:
        assert set(entry) == {"path", "decided", "why"}
        failures._check("tba-gone", failures.KINDS_FAILURE, entry["path"])
    assert tba_main.SETTLED == frozenset(e["path"] for e in raw["settled"])


"""
5. Cursor storage plumbing (reserved __sweep__ manifest key)
"""


def test_sweep_cursor_round_trips_through_global_archive(gcs, tmp_path):
    tba_cache.set_sweep_cursor(2013)
    raw = tba_cache.pack_archive("global", tba_main.TBA_CACHE_DIR)
    tba_cache.reset_state()
    assert tba_cache.sweep_cursor() is None

    gcs["global"] = raw
    tba_cache.hydrate()

    assert tba_cache.sweep_cursor() == 2013
    assert "__sweep__" not in tba_cache._manifest  # reserved key stripped


def test_set_sweep_cursor_marks_global_dirty(gcs):
    tba_cache.set_sweep_cursor(2013)
    assert "global" in tba_cache._dirty  # persist() will upload it


"""
6. Endpoint wiring
"""


def test_router_exposes_revalidate_tba():
    from src.data.router import data_router

    assert any(
        getattr(route, "path", None) == "/revalidate_tba"
        for route in data_router.routes
    )
