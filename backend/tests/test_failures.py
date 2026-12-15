"""The failure record (interfaces 3).

Step 0 wrote the shapes and these tests of what every unit relies on: the
sources table, the test hook ``OBSERVED`` (fixture ``failures_seen``), runs
joining, ``current()`` and the kinds. U1 adds the stored record and its tests."""

import json
from datetime import datetime, timezone
from pathlib import Path

import pytest

from src import failures

SOURCES_FILE = Path(failures.__file__).with_name("sources.json")


def test_the_sources_table_is_loaded_from_sources_json():
    table = json.loads(SOURCES_FILE.read_text())["sources"]
    assert list(failures.SOURCES) == [s["name"] for s in table]
    assert list(failures.SOURCES) == [
        "tick",
        "cycle-current",
        "cycle-trailing",
        "job-blob-collection",
        "job-tba-sweep",
        "job-team-refresh",
        "job-icon-update",
        "job-reprocess",
    ]
    tick = failures.SOURCES["tick"]
    assert tick == failures.Source(
        name="tick",
        job="statbotics-update",
        schedule="*/5 * * * *",
        route="/v3/site/update_curr_year",
        deadline_s=1800,
        late={"rule": "no-finish", "minutes": 15},
        visible={"minutes": 15},
    )
    assert failures.SOURCES["cycle-current"].job is None
    assert failures.SOURCES["job-reprocess"].late == {"rule": "never"}
    jobs = [s for s in failures.SOURCES.values() if s.job]
    assert len(jobs) == 5 and all(s.deadline_s == 1800 for s in jobs)


def test_a_run_feeds_the_test_hook(failures_seen):
    with failures.run("job-team-refresh", long=True) as run:
        run.fail("write-failed", "team/254")
        run.note("tba-limited", "2027casf")
        run.clear("tba-unreadable", "2027casf")
        assert run.failed
    assert failures_seen == [
        ("job-team-refresh", "start", None, None),
        ("job-team-refresh", "fail", "write-failed", "team/254"),
        ("job-team-refresh", "note", "tba-limited", "2027casf"),
        ("job-team-refresh", "clear", "tba-unreadable", "2027casf"),
    ]


def test_notes_never_fail_a_run():
    with failures.run("tick") as run:
        run.note("tba-unavailable", None)
        assert not run.failed


def test_a_nested_run_joins_the_outer_one(failures_seen):
    with failures.run("job-tba-sweep", long=True, season=2025) as outer:
        with failures.run("job-reprocess", long=True, season=2024) as inner:
            assert failures.current() is outer
            inner.fail("read-failed", "2024")
        assert outer.failed
    assert failures_seen == [
        ("job-tba-sweep", "start", None, None),
        ("job-reprocess", "start", None, None),
        ("job-tba-sweep", "fail", "read-failed", "2024"),
    ]


def test_current_is_the_thread_s_run_and_raises_outside_one():
    with pytest.raises(Exception):
        failures.current()
    with failures.run("cycle-current", long=True) as run:
        assert failures.current() is run
        failures.current().fail("render-failed", "event/2027casf")
        assert run.failed
    with pytest.raises(Exception):
        failures.current()


def test_an_escaping_exception_is_re_raised_as_a_run_failure(failures_seen):
    with pytest.raises(KeyError):
        with failures.run("job-reprocess", long=True, season=2024):
            raise KeyError("boom")
    assert ("job-reprocess", "fail", "run-failed", "2024") in failures_seen
    with pytest.raises(Exception):
        failures.current()


def test_kinds_and_subjects_are_checked():
    with failures.run("tick") as run:
        with pytest.raises(ValueError):
            run.fail("tba-limited")  # a note kind
        with pytest.raises(ValueError):
            run.note("write-failed")  # a failure kind
        with pytest.raises(ValueError):
            run.fail("write-failed", "Not A Subject!")
        run.fail("write-failed", "2027")
        run.fail("write-failed", "2027casf")
        run.fail("write-failed", "team_years/2027.part=0")


def test_change_seen_is_taken_inside_the_tick():
    with failures.run("tick"):
        failures.change_seen(2027)


def test_the_verdict_and_the_public_record_answer():
    now = datetime(2026, 12, 16, 3, 10, tzinfo=timezone.utc)
    verdict = failures.verdict(now)
    assert isinstance(verdict, failures.Verdict)
    assert verdict.ok is True and verdict.failing == ()
    assert verdict.checked == "2026-12-16T03:10:00Z"
    assert isinstance(failures.public_record(), dict)


def test_the_failure_check_answers_with_the_interface_shape():
    from src.failures import route

    answer = route.failure_check(since="2026-12-16T02:58:00Z")
    body = json.loads(answer.body)
    assert answer.status_code == 200
    assert set(body) == {
        "ok", "checked", "since", "release", "paused_until", "failing", "standing"
    }
    assert body["since"] == "2026-12-16T02:58:00Z" and len(body["release"]) == 40


def test_the_kinds_lists_are_the_interface_ones():
    assert failures.REASONS == ("late", "failed", "not-finished", "record-unreadable")
    assert "run-failed" in failures.KINDS_FAILURE
    assert "evidence-refused" in failures.KINDS_NOTE
    assert not set(failures.KINDS_FAILURE) & set(failures.KINDS_NOTE)


def test_sentry_s_names_exist_and_init_is_idempotent(sentry_sent):
    from src.failures import sentry

    sentry.init()
    sentry.init()
    assert callable(sentry.error) and callable(sentry.log) and callable(sentry.route_error)
    assert isinstance(sentry_sent, list)
