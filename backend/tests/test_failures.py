"""The failure record (interfaces 3) and the failure check's verdict (4).

The record lives in the private bucket (the ``private`` fixture, a fresh
``FakeMirror`` per test); the clock is ``failures.now``, which each test sets;
``RETRY_WAIT_S`` and ``MIN_WRITE_GAP_S`` are 0 (conftest)."""

import json
import os
import re
import secrets
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from src import failures
from src.google import site_store

SOURCES_FILE = Path(failures.__file__).with_name("sources.json")
T0 = datetime(2026, 12, 16, 3, 0, tzinfo=timezone.utc)
R2_HOST = "0123456789abcdef0123456789abcdef.r2.cloudflarestorage.com"


class Clock:
    def __init__(self, at: datetime) -> None:
        self.at = at

    def __call__(self) -> datetime:
        return self.at

    def move(self, **kw) -> datetime:
        self.at = self.at + timedelta(**kw)
        return self.at


@pytest.fixture
def clock(monkeypatch):
    c = Clock(T0)
    monkeypatch.setattr(failures, "now", c)
    return c


def iso(t: datetime) -> str:
    return t.strftime("%Y-%m-%dT%H:%M:%SZ")


def stored(private, source: str) -> dict:
    return json.loads(private.objects[f"failures/{source}.json"])


def put(private, key: str, obj) -> None:
    raw = obj if isinstance(obj, bytes) else json.dumps(obj).encode()
    private.put(key, raw, site_store.PRIVATE_CACHE, "application/json")


def started(private, at: datetime) -> None:
    put(private, "failures/_started.json", {"schema": 1, "started": iso(at)})


def finish_all(clock) -> None:
    """Every source with a lateness rule finishes now (a quiet record)."""
    for name, src in failures.SOURCES.items():
        if src.late.get("rule") == "no-finish":
            with failures.run(name, long=name != "tick"):
                pass


def reasons(items) -> list:
    return [(i.source, i.reason, i.kind, i.subject) for i in items]


# --- the shapes every unit relies on (step 0) --------------------------------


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
        "job-row-store-fill",
        "job-replay",
        "job-season-figures-fill",
        "api",
        "watcher",
        "watcher-nightly",
        "starter",
        "writer-switch",
        "past-season-run",
        "writer-switch-jobs",
    ]
    # The API's leading indicator's source: no run, no schedule, never late or counted.
    api = failures.SOURCES["api"]
    assert (api.job, api.schedule, api.late, api.visible) == (None, None, {"rule": "never"}, {"counted": False})
    # The row store's two jobs and the season figures fill run only when started by hand:
    # never late, never counted.
    for name in ("job-row-store-fill", "job-replay", "job-season-figures-fill"):
        s = failures.SOURCES[name]
        assert (s.job, s.schedule, s.late, s.visible) == (None, None, {"rule": "never"}, {"counted": False})
    tick = failures.SOURCES["tick"]
    assert tick == failures.Source(
        name="tick",
        job="statbotics-update",
        schedule="*/5 * * * *",
        route="/v3/site/update_curr_year",
        deadline_s=1800,
        late={"rule": "no-finish", "minutes": 15},
        visible={"minutes": 15},
        open_s=3600,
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


def test_a_nested_run_joins_the_outer_one(failures_seen, private, clock):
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
    # The joined run wrote nothing of its own; the outer one holds its failure.
    assert "failures/job-reprocess.json" not in private.objects
    sweep = stored(private, "job-tba-sweep")
    assert [(f["kind"], f["subject"]) for f in sweep["failures"]] == [("read-failed", "2024")]
    # The outer run failed, so its season is not marked ok; the inner season is ignored.
    assert sweep.get("last_ok_by_season", {}) == {}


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


def test_the_kinds_lists_are_the_interface_ones():
    assert failures.REASONS == ("late", "failed", "not-finished", "record-unreadable")
    assert "run-failed" in failures.KINDS_FAILURE
    assert "evidence-refused" in failures.KINDS_NOTE
    assert not set(failures.KINDS_FAILURE) & set(failures.KINDS_NOTE)


def test_the_design_s_kinds_table_holds_every_kind_and_says_failure_or_note():
    """The kinds table of the design details and the code's two lists name the same
    kinds, each a failure or a note in both."""
    details = (
        Path(__file__).resolve().parents[2]
        / "docs/superpowers/specs/2026-12-11-no-fallbacks-design-details.md"
    ).read_text(encoding="utf-8")
    table = details.split("### Kinds", 1)[1].split("\n### ", 1)[0]
    found = {}
    for row in table.splitlines():
        cells = [c.strip() for c in row.strip().strip("|").split("|")]
        if not row.startswith("| `") or len(cells) < 3:
            continue
        what = "failure" if cells[-1].startswith("failure") else "note"
        for kind in re.findall(r"`([a-z-]+)`", cells[0]):
            found[kind] = what
    expected = {k: "failure" for k in failures.KINDS_FAILURE}
    expected.update({k: "note" for k in failures.KINDS_NOTE})
    assert found == expected


# --- what a run writes -------------------------------------------------------


def test_a_run_writes_its_start_and_its_end(private, clock):
    with failures.run("job-team-refresh", long=True):
        assert stored(private, "job-team-refresh")["last_started"] == iso(T0)
        assert stored(private, "job-team-refresh")["last_finished"] is None
        clock.move(seconds=40)
    obj = stored(private, "job-team-refresh")
    assert obj["schema"] == 1 and obj["source"] == "job-team-refresh"
    assert obj["last_finished"] == iso(T0 + timedelta(seconds=40))
    assert obj["failures"] == [] and obj["notes"] == []
    assert private.metadata["failures/job-team-refresh.json"]["cache_control"] == (
        site_store.PRIVATE_CACHE
    )


def test_a_short_run_writes_only_its_end(private, clock):
    writes = []
    private.before_put.append(writes.append)
    with failures.run("tick"):
        assert writes == []
    assert writes == ["failures/tick.json"]


def test_a_season_run_marks_its_season_ok_only_without_failures(private, clock):
    with failures.run("job-reprocess", long=True, season=2024):
        pass
    assert stored(private, "job-reprocess")["last_ok_by_season"] == {"2024": iso(T0)}
    clock.move(minutes=1)
    with failures.run("job-reprocess", long=True, season=2025) as run:
        run.fail("write-failed", "2025")
    assert stored(private, "job-reprocess")["last_ok_by_season"] == {"2024": iso(T0)}


def test_a_run_that_raises_writes_its_failures_run_failed_and_no_finish(private, clock):
    with pytest.raises(RuntimeError):
        with failures.run("job-icon-update", long=True) as run:
            run.fail("write-failed", "icons/2027/0")
            run.note("tba-limited", "2027casf")
            raise RuntimeError("the icon job broke")
    obj = stored(private, "job-icon-update")
    assert obj["last_started"] == iso(T0) and obj["last_finished"] is None
    assert [(f["kind"], f["subject"]) for f in obj["failures"]] == [
        ("write-failed", "icons/2027/0"),
        ("run-failed", None),
    ]
    assert [(n["kind"], n["subject"]) for n in obj["notes"]] == [("tba-limited", "2027casf")]


def test_a_failure_repeated_keeps_its_first_time_and_counts(private, clock):
    for _ in range(3):
        with failures.run("tick") as run:
            run.fail("live-copy-behind", "event/2027casf")
        clock.move(minutes=5)
    [entry] = stored(private, "tick")["failures"]
    assert entry == {
        "kind": "live-copy-behind",
        "subject": "event/2027casf",
        "first": iso(T0),
        "last": iso(T0 + timedelta(minutes=10)),
        "count": 3,
    }


def test_a_readable_answer_clears_its_failure(private, clock):
    with failures.run("cycle-current", long=True) as run:
        run.fail("tba-unreadable", "2027casf")
    clock.move(minutes=5)
    with failures.run("cycle-current", long=True) as run:
        run.clear("tba-unreadable", "2027casf")
    assert stored(private, "cycle-current")["failures"] == []


def test_change_seen_is_written_with_the_tick_s_end(private, clock):
    with failures.run("tick"):
        failures.change_seen(2027)
        clock.move(seconds=3)
    assert stored(private, "tick")["change_seen"] == {"2027": iso(T0)}
    with pytest.raises(ValueError):
        with failures.run("cycle-current", long=True):
            failures.change_seen(2027)


def test_a_record_write_that_fails_fails_the_run(private, clock):
    def refuse(key):
        raise ConnectionError("R2 is down")

    # A normal exit whose write fails raises RecordUnwritable, so the route
    # answers 5xx and the source turns late.
    with pytest.raises(failures.RecordUnwritable):
        with failures.run("job-team-refresh", long=True):
            private.before_put.append(refuse)
    private.before_put.clear()
    # A long run whose start cannot be written does not start.
    private.before_put.append(refuse)
    ran = []
    with pytest.raises(failures.RecordUnwritable):
        with failures.run("job-team-refresh", long=True):
            ran.append(True)
    assert ran == []


def test_when_the_record_write_fails_after_an_error_the_run_s_error_stays(private, clock):
    def refuse(key):
        raise ConnectionError("R2 is down")

    with pytest.raises(KeyError):
        with failures.run("tick"):
            private.before_put.append(refuse)
            raise KeyError("the tick's own error")


def test_a_lost_race_re_applies_the_run_s_own_change_then_fails(private, clock):
    other = {"n": 0}

    def another_writer(key):
        # Another instance writes the object between this run's read and put,
        # once: this run re-reads and re-applies only its own change.
        if other["n"]:
            return
        other["n"] += 1
        obj = stored(private, "job-blob-collection")
        obj["failures"].append(
            {"kind": "write-failed", "subject": "hist/1", "first": iso(T0),
             "last": iso(T0), "count": 1}
        )
        private.objects["failures/job-blob-collection.json"] = json.dumps(obj).encode()

    with failures.run("job-blob-collection", long=True) as run:
        private.before_put.append(another_writer)
        run.fail("read-failed", "teams/all")
    obj = stored(private, "job-blob-collection")
    assert {(f["kind"], f["subject"]) for f in obj["failures"]} == {
        ("write-failed", "hist/1"),
        ("read-failed", "teams/all"),
    }
    assert obj["last_finished"] == iso(T0)

    # A writer that loses every one of its five tries fails.
    private.before_put.clear()
    tries = []

    def always_another(key):
        tries.append(key)
        private.objects[key] = private.objects[key] + b" "

    with pytest.raises(failures.RecordUnwritable):
        with failures.run("job-blob-collection", long=True):
            private.before_put.append(always_another)
    assert len(tries) == failures.TRIES == 5


def test_two_instances_writing_one_source_keep_both_changes(private, clock):
    """Review focus 1: two instances finish one source's run in the same second."""
    with failures.run("tick"):
        pass
    entered = threading.Event()
    release = threading.Event()
    errors = []

    def first_put_waits(key):
        # The first instance has read the object and is about to put; the
        # second instance finishes its whole run meanwhile.
        if threading.current_thread().name == "a" and not entered.is_set():
            entered.set()
            release.wait(5)

    def instance(name: str, kind: str, subject: str) -> None:
        try:
            with failures.run("tick") as run:
                run.fail(kind, subject)
        except Exception as e:  # noqa: BLE001 - the test reports it below
            errors.append(e)

    private.before_put.append(first_put_waits)
    a = threading.Thread(target=instance, name="a", args=("a", "live-copy-behind", "event/2027casf"))
    b = threading.Thread(target=instance, name="b", args=("b", "write-failed", "team/254"))
    a.start()
    assert entered.wait(5)
    b.start()
    b.join(5)
    release.set()
    a.join(5)
    assert errors == []
    obj = stored(private, "tick")
    assert {(f["kind"], f["subject"]) for f in obj["failures"]} == {
        ("live-copy-behind", "event/2027casf"),
        ("write-failed", "team/254"),
    }


def test_no_object_is_written_twice_in_one_second_by_one_process(private, clock, monkeypatch):
    waits = []
    ticks = iter([100.0, 100.2])
    monkeypatch.setattr(failures, "MIN_WRITE_GAP_S", 1.0)
    monkeypatch.setattr(failures, "_monotonic", lambda: next(ticks))
    monkeypatch.setattr(failures, "_sleep", waits.append)
    with failures.run("job-team-refresh", long=True):  # start write at 100.0
        pass  # end write at 100.2: waits 0.8 s
    assert waits == [pytest.approx(0.8)]


# --- the verdict -------------------------------------------------------------


def test_a_quiet_record_is_ok(private, clock):
    started(private, T0)
    finish_all(clock)
    v = failures.verdict(clock.move(minutes=1))
    assert v.ok and v.failing == () and v.standing == ()
    assert v.checked == iso(T0 + timedelta(minutes=1)) and v.paused_until is None


def test_a_killed_run_reads_as_not_finished(private, clock):
    started(private, T0)
    finish_all(clock)
    clock.move(minutes=1)
    # A cycle on another thread writes its start and never ends (a killed or
    # stalled instance): no code catches anything.
    entered, release = threading.Event(), threading.Event()

    def stalled():
        with failures.run("cycle-current", long=True):
            entered.set()
            release.wait(5)

    t = threading.Thread(target=stalled, daemon=True)
    t.start()
    assert entered.wait(5)
    try:
        clock.at = T0 + timedelta(minutes=20)
        finish_all(clock)  # the tick and the jobs keep finishing
        assert failures.verdict(T0 + timedelta(minutes=21)).ok
        v = failures.verdict(T0 + timedelta(minutes=21, seconds=1))
        assert reasons(v.failing) == [("cycle-current", "not-finished", None, None)]
        assert v.failing[0].at == iso(T0 + timedelta(minutes=21))
    finally:
        release.set()
        t.join(5)


def test_a_change_seen_with_no_finished_cycle_is_late(private, clock):
    started(private, T0)
    finish_all(clock)
    with failures.run("tick"):
        failures.change_seen(2027)
        failures.change_seen(2026)
    clock.move(minutes=21)
    finish_all(clock)  # the tick keeps ticking; no cycle ran
    v = failures.verdict(failures.now())
    assert reasons(v.failing) == [
        ("cycle-current", "late", None, None),
        ("cycle-trailing", "late", None, None),
    ]
    assert v.failing[0].at == iso(T0 + timedelta(minutes=20))
    with failures.run("cycle-current", long=True):
        pass
    assert reasons(failures.verdict(failures.now()).failing) == [
        ("cycle-trailing", "late", None, None)
    ]


def test_an_unreadable_record_or_an_absent_started_is_failing(private, clock, capsys):
    finish_all(clock)
    v = failures.verdict(failures.now())
    assert reasons(v.failing) == [("_started", "record-unreadable", None, None)]
    started(private, T0)
    put(private, "failures/tick.json", b"{not json")
    put(private, "failures/job-icon-update.json", {"schema": 2, "source": "job-icon-update"})
    v = failures.verdict(failures.now())
    assert reasons(v.failing) == [
        ("tick", "record-unreadable", None, None),
        ("job-icon-update", "record-unreadable", None, None),
    ]
    put(private, "failures/_started.json", b"[]")
    assert ("_started", "record-unreadable", None, None) in reasons(
        failures.verdict(failures.now()).failing
    )


def test_an_unreadable_bucket_is_failing_and_the_verdict_never_raises(private, clock, monkeypatch):
    class Down:
        def get_tagged(self, key):
            raise ConnectionError(f"https://{R2_HOST}/statbotics-private")

    monkeypatch.setattr(site_store, "private", lambda: Down())
    v = failures.verdict(failures.now())
    assert not v.ok
    assert {i.reason for i in v.failing} == {"record-unreadable"}
    assert R2_HOST not in json.dumps([i.__dict__ for i in v.failing])


def test_a_source_with_no_object_is_late_by_its_rule_from_started(private, clock):
    started(private, T0)
    with failures.run("tick"):
        pass
    assert failures.verdict(clock.move(minutes=14)).ok
    # The daily jobs have no object yet: late 26 h after _started.json.
    v = failures.verdict(T0 + timedelta(hours=25))
    assert "job-blob-collection" not in {i.source for i in v.failing}
    v = failures.verdict(T0 + timedelta(hours=26, seconds=1))
    late = {i.source for i in v.failing if i.reason == "late"}
    assert {"job-blob-collection", "job-tba-sweep", "job-team-refresh", "job-icon-update"} <= late
    assert "job-reprocess" not in {i.source for i in v.failing}


def test_the_tick_is_late_after_fifteen_minutes(private, clock):
    started(private, T0)
    finish_all(clock)
    assert failures.verdict(T0 + timedelta(minutes=15)).ok
    v = failures.verdict(T0 + timedelta(minutes=15, seconds=1))
    assert reasons(v.failing) == [("tick", "late", None, None)]
    assert v.failing[0].at == iso(T0 + timedelta(minutes=15))


def test_a_failure_stays_visible_for_its_window_after_a_success(private, clock):
    started(private, T0)
    finish_all(clock)
    with failures.run("job-team-refresh", long=True) as run:
        run.fail("write-failed", "team/254")
    clock.move(hours=1)
    finish_all(clock)  # a later run succeeds
    v = failures.verdict(failures.now())
    assert reasons(v.failing) == [("job-team-refresh", "failed", "write-failed", "team/254")]
    assert v.failing[0].at == iso(T0)
    v = failures.verdict(T0 + timedelta(minutes=1560, seconds=1))
    assert "failed" not in {i.reason for i in v.failing}


def test_a_render_failure_stays_until_its_file_builds(private, clock):
    started(private, T0)
    with failures.run("cycle-current", long=True) as run:
        run.fail("render-failed", "event/2027casf")
    clock.move(hours=30)
    finish_all(clock)
    with failures.run("cycle-current", long=True):
        pass
    v = failures.verdict(failures.now())
    assert reasons(v.failing) == [("cycle-current", "failed", "render-failed", "event/2027casf")]
    with failures.run("cycle-current", long=True) as run:
        run.clear("render-failed", "event/2027casf")
    assert failures.verdict(failures.now()).ok


def test_a_swept_season_stays_failing_until_a_reprocess_of_that_season_succeeds(private, clock):
    started(private, T0)
    with failures.run("job-tba-sweep", long=True, season=2024) as run:
        run.fail("read-failed", "2024")
    clock.move(hours=48)
    finish_all(clock)
    with failures.run("job-reprocess", long=True, season=2023):
        pass
    v = failures.verdict(failures.now())
    assert reasons(v.failing) == [("job-tba-sweep", "failed", "read-failed", "2024")]
    clock.move(minutes=1)
    with failures.run("job-reprocess", long=True, season=2024):
        pass
    assert failures.verdict(failures.now()).ok


def test_a_failure_or_lateness_before_since_is_standing(private, clock):
    """Review focus 5: the first ship after a long stay back."""
    started(private, T0)
    finish_all(clock)
    with failures.run("job-icon-update", long=True) as run:
        run.fail("write-failed", "icons/2027/0")
    ship = T0 + timedelta(hours=30)
    clock.at = ship
    with failures.run("tick"):
        pass
    v = failures.verdict(ship + timedelta(minutes=1), since=ship)
    assert v.ok and v.failing == ()
    standing = reasons(v.standing)
    assert ("job-blob-collection", "late", None, None) in standing
    assert ("job-icon-update", "late", None, None) in standing
    # Without since nothing is standing.
    v = failures.verdict(ship + timedelta(minutes=1))
    assert v.standing == () and not v.ok
    # A failure first recorded after since fails.
    clock.move(minutes=2)
    with failures.run("job-team-refresh", long=True) as run:
        run.fail("write-failed", "team/254")
    v = failures.verdict(failures.now(), since=ship)
    assert reasons(v.failing) == [("job-team-refresh", "failed", "write-failed", "team/254")]


def test_a_pause_window_holds_lateness_until_its_end_and_an_expired_one_is_ignored(private, clock):
    started(private, T0)
    finish_all(clock)
    until = T0 + timedelta(hours=6)
    put(private, "failures/pause.json",
        {"schema": 1, "until": iso(until), "by": "pause-cron", "written": iso(T0)})
    v = failures.verdict(T0 + timedelta(hours=1))
    assert v.ok and v.paused_until == iso(until)
    v = failures.verdict(until + timedelta(seconds=1))
    assert v.paused_until is None
    assert ("tick", "late", None, None) in reasons(v.failing)
    put(private, "failures/pause.json", b"nope")
    assert ("pause", "record-unreadable", None, None) in reasons(
        failures.verdict(T0 + timedelta(minutes=1)).failing
    )


def test_a_trailing_cycle_s_health_check_results_leave_the_current_season_s_in_place(private, clock):
    """F4.2: health check results are kept per season."""
    from src.data import invariants
    from src.data.invariants import InvariantResult

    def bad(objs, year):
        return [InvariantResult("event_without_valid_dates", 1, [f"{year}casf"])]

    def good(objs, year):
        return []

    objs = (None, {}, {}, {}, {}, {})
    started(private, T0)
    finish_all(clock)
    with failures.run("cycle-current", long=True):
        invariants.run_invariants(objs, 2027, [bad])
    clock.move(minutes=2)
    with failures.run("cycle-trailing", long=True):
        invariants.run_invariants(objs, 2026, [good])
    v = failures.verdict(failures.now())
    assert reasons(v.failing) == [("cycle-current", "failed", "health-check-failed", "2027")]
    assert stored(private, "cycle-trailing")["failures"] == []


def test_the_failure_check_answers_with_the_interface_shape(private, clock):
    from src.failures import route

    started(private, T0)
    finish_all(clock)
    answer = route.failure_check(since="2026-12-16T02:58:00Z")
    body = json.loads(answer.body)
    assert answer.status_code == 200
    assert set(body) == {
        "ok", "checked", "since", "release", "paused_until", "failing", "standing"
    }
    assert body["since"] == "2026-12-16T02:58:00Z" and len(body["release"]) == 40


def test_the_public_record_is_each_source_s_record_without_change_seen(private, clock):
    with failures.run("tick") as run:
        failures.change_seen(2027)
        run.note("tba-limited", "2027casf")
    with failures.run("job-reprocess", long=True, season=2024):
        pass
    put(private, "failures/job-icon-update.json", b"garbage")
    record = failures.public_record()
    assert set(record) == {"tick", "job-reprocess", "job-icon-update"}
    assert set(record["tick"]) == {"last_started", "last_finished", "last_run", "failures", "notes"}
    assert record["tick"]["last_run"]["outcome"] == "ok"
    assert record["job-reprocess"]["last_ok_by_season"] == {"2024": iso(T0)}
    assert record["job-icon-update"] == {"unreadable": True}


# --- Sentry (F13.1 to F13.3) -------------------------------------------------


def test_a_failure_first_recorded_is_one_sentry_error_with_its_traceback_release_source_kind_and_subject(
    private, clock, sentry_sent
):
    def upload():
        raise OSError("upload refused")

    with failures.run("cycle-current", long=True) as run:
        try:
            upload()
        except OSError:
            run.fail("write-failed", "event/2027casf")
    [event] = sentry_sent
    assert event["level"] == "error"
    assert event["release"] == "0" * 40
    assert event["tags"] == {
        "part": "pipeline", "source": "cycle-current", "kind": "write-failed", "subject": "event/2027casf"
    }
    [exc] = event["exception"]["values"]
    assert exc["type"] == "OSError"
    assert [f["function"] for f in exc["stacktrace"]["frames"]][-1] == "upload"
    # Sentry titles an issue with an error "<type>: <value>": the title leads the value, and
    # the error's own text follows. Grouping stays Sentry's, by the stack trace and the type
    # (no fingerprint), so rewording a title never splits an issue.
    title = "Update stopped: could not write event/2027casf (cycle-current)"
    assert exc["value"] == f"{title} — upload refused"
    assert event["message"] == title
    assert "fingerprint" not in event


def test_a_failure_with_no_error_is_titled_by_its_message_and_grouped_by_its_fault(
    private, clock, sentry_sent
):
    with failures.run("cycle-trailing", long=True) as run:
        run.fail("health-check-failed", "2026")
    [event] = sentry_sent
    assert "exception" not in event
    assert event["message"] == (
        "Health check failed: season 2026 (cycle-trailing)\n"
        "First step: run `make health-check-live`."
    )
    assert event["fingerprint"] == ["pipeline", "cycle-trailing", "health-check-failed", "2026"]
    assert event["tags"] == {
        "part": "pipeline", "source": "cycle-trailing", "kind": "health-check-failed", "subject": "2026"
    }


def test_every_failure_kind_has_a_title_in_plain_words():
    assert set(failures.TITLES) == set(failures.KINDS_FAILURE)
    assert failures.title("cycle-current", "write-failed", "manifest.json") == (
        "Update stopped: could not write manifest.json (cycle-current)"
    )
    assert failures.title("tick", "tba-unreadable", "2027casf") == (
        "TBA answer not readable: event 2027casf (tick)"
    )
    for kind in failures.KINDS_FAILURE:
        for subject in (None, "2027", "team/254"):
            text = failures.title("tick", kind, subject)
            assert kind not in text and "{" not in text and len(text) <= 100, text


def test_a_failure_check_alert_says_what_is_late_and_for_how_long():
    Item = failures.Item
    assert failures.check_title(Item("job-icon-update", "late", None, None, None)) == (
        "Job late: job-icon-update has not finished for 26 h"
    )
    assert failures.check_title(Item("tick", "late", None, None, None)) == (
        "Job late: tick has not finished for 15 min"
    )
    assert failures.check_title(Item("cycle-current", "late", None, None, None)) == (
        "Cycle late: cycle-current has not finished 20 min after a change at TBA was seen"
    )
    assert failures.check_title(Item("tick", "not-finished", None, None, None)) == (
        "Run not finished: tick started and has not finished within 15 min"
    )
    assert failures.check_title(Item("_started", "record-unreadable", None, None, None)) == (
        "Failure record unreadable: failures/_started.json"
    )
    assert failures.check_title(Item("tick", "record-unreadable", None, None, None)) == (
        "Failure record unreadable: failures/tick.json"
    )


def test_the_same_failure_at_the_next_run_is_a_sentry_log_line(private, clock, sentry_sent):
    for _ in range(2):
        with failures.run("tick") as run:
            run.fail("live-copy-behind", "event/2027casf")
            run.fail("live-copy-behind", "event/2027casf")
        clock.move(minutes=5)
    assert [e.get("type", "error") for e in sentry_sent] == ["error", "log", "log", "log"]
    log = sentry_sent[1]
    assert log["attributes"]["source"] == "tick"
    assert log["attributes"]["kind"] == "live-copy-behind"


def test_a_note_is_a_sentry_log_line(private, clock, sentry_sent):
    with failures.run("tick") as run:
        run.note("tba-unavailable")
    [event] = sentry_sent
    assert event["type"] == "log" and event["attributes"]["kind"] == "tba-unavailable"


def test_an_escaping_exception_is_one_sentry_error(private, clock, sentry_sent):
    with pytest.raises(ValueError):
        with failures.run("job-reprocess", long=True, season=2024):
            raise ValueError("bad season")
    [event] = sentry_sent
    assert event["level"] == "error"
    assert event["tags"] == {
        "part": "pipeline", "source": "job-reprocess", "kind": "run-failed", "subject": "2024"
    }
    assert event["exception"]["values"][-1]["type"] == "ValueError"
    assert event["exception"]["values"][-1]["value"] == (
        "Update stopped: an error no code caught, season 2024 (job-reprocess) — bad season"
    )


def _render_every_team(teams, broken):
    """A publish's renders through ``storage.Rendered``: the builder raises
    for each team in ``broken`` (one fault, the same line)."""
    from src.google.storage import Rendered

    def build(n):
        if n in broken:
            raise KeyError("team_years")
        return {"team": n}

    rendered = Rendered(None)
    for n in teams:
        rendered.one(f"team/{n}", lambda n=n: build(n))
    return rendered


def test_one_renderer_fault_met_by_every_team_is_one_sentry_error_with_its_count_and_a_sample(
    private, clock, sentry_sent, failures_seen
):
    """Failing-ship review, finding 2: each file stays recorded (so each is
    built again and visible), but the fault is one Sentry error a cycle; each
    file is a log line."""
    teams = list(range(1, 3001))
    with failures.run("cycle-current", long=True):
        rendered = _render_every_team(teams, set(teams))
    assert len(rendered.failed) == 3000
    assert sum(1 for s, w, k, _ in failures_seen if w == "fail" and k == "render-failed") == 3000
    assert len(stored(private, "cycle-current")["failures"]) == 3000
    errors = [e for e in sentry_sent if e.get("type") != "log"]
    [error] = errors
    assert error["tags"] == {"part": "pipeline", "source": "cycle-current", "kind": "render-failed"}
    assert error["extra"] == {"count": 3000, "sample": [f"team/{n}" for n in range(1, 6)]}
    assert error["message"] == (
        "File not rebuilt: could not build 3000 files, team/1 among them (cycle-current)"
    )
    assert error["exception"]["values"][-1]["type"] == "KeyError"
    assert len(sentry_sent) - 1 == 3000  # one log line per file

    # The next cycle meets the same fault: every file is standing, log lines only.
    sentry_sent.clear()
    clock.move(minutes=5)
    with failures.run("cycle-current", long=True):
        _render_every_team(teams, set(teams))
    assert all(e.get("type") == "log" for e in sentry_sent)


def test_one_file_that_cannot_be_built_is_one_sentry_error_naming_it(private, clock, sentry_sent):
    with failures.run("cycle-current", long=True):
        _render_every_team([1, 2], {2})
    [error] = [e for e in sentry_sent if e.get("type") != "log"]
    assert error["tags"] == {
        "part": "pipeline", "source": "cycle-current", "kind": "render-failed", "subject": "team/2"
    }
    assert error["message"] == "File not rebuilt: could not build team/2 (cycle-current)"


def test_a_run_sends_at_most_sentry_errors_per_run_errors_then_one_saying_how_many_were_held(
    private, clock, sentry_sent, monkeypatch
):
    monkeypatch.setenv("SENTRY_ERRORS_PER_RUN", "3")
    with pytest.raises(ValueError):
        with failures.run("cycle-current", long=True) as run:
            for n in range(6):
                run.fail("write-failed", f"event/2027ca{n}")
            raise ValueError("stopped")
    errors = [e for e in sentry_sent if e.get("type") != "log"]
    assert [e["tags"].get("subject") for e in errors] == [
        "event/2027ca0", "event/2027ca1", "event/2027ca2", None
    ]
    assert errors[-1]["message"] == (
        "Errors held back: 4 more from cycle-current not sent (SENTRY_ERRORS_PER_RUN); "
        "see the log lines"
    )
    # One issue however many were held back.
    assert errors[-1]["fingerprint"] == ["pipeline", "cycle-current", "held-back"]
    # The three held write failures and the run's own error are log lines.
    assert len([e for e in sentry_sent if e.get("type") == "log"]) == 4


def test_a_record_unreadable_when_a_file_cannot_be_built_stops_the_cycle_before_its_publish(
    private, clock, monkeypatch, sentry_sent
):
    """Stop / carry-on A16: the first render-failed of a run reads the stored
    record to tell a new failure from a standing one. When the private
    bucket cannot be read, that read raises out of Rendered.many, so the
    cycle stops before its publish (a store failed) and is retried whole."""
    from src.google.storage import Rendered

    def unreadable(key):
        raise ConnectionError("private bucket did not answer")

    rendered = Rendered(None)
    with pytest.raises(ConnectionError):
        with failures.run("cycle-current", long=True):
            monkeypatch.setattr(private, "get_tagged", unreadable)
            rendered.one("team/1", lambda: {"team": 1})
            rendered.one("team/2", lambda: {}[2])
            raise AssertionError("the publish after the renders is reached")
    assert set(rendered.files) == {"team/1"}
    errors = [e for e in sentry_sent if e.get("type") != "log"]
    assert [e["exception"]["values"][-1]["type"] for e in errors] == ["ConnectionError"]


def test_a_source_found_newly_late_is_one_sentry_error_and_none_the_next_time_it_is_asked(
    private, clock, sentry_sent
):
    from src.failures import route

    started(private, T0)
    finish_all(clock)
    sentry_sent.clear()
    clock.move(minutes=16)
    assert route.failure_check().status_code == 503
    [event] = sentry_sent
    assert event["level"] == "error"
    assert event["tags"] == {"part": "pipeline", "source": "tick", "reason": "late"}
    assert event["message"] == (
        "Job late: tick has not finished for 15 min\nFirst step: run `make failure-check`."
    )
    assert event["fingerprint"] == ["failure-check", "tick", "late"]
    assert route.failure_check().status_code == 503
    assert len(sentry_sent) == 1
    alerted = json.loads(private.objects["failures/_alerted.json"])
    assert alerted == {"schema": 1, "alerted": {"tick:late": iso(T0 + timedelta(minutes=16))}}
    # The item leaves failing; its entry stays for RETAIN after it was last seen
    # failing, so a lateness that comes back within that time is no new error.
    with failures.run("tick"):
        pass
    assert route.failure_check().status_code == 200
    assert "tick:late" in json.loads(private.objects["failures/_alerted.json"])["alerted"]
    clock.move(minutes=16)
    assert route.failure_check().status_code == 503
    assert len(sentry_sent) == 1
    # Past RETAIN with the item out of failing, the entry leaves, and a new
    # lateness is new again.
    with failures.run("tick"):
        pass
    clock.move(minutes=1)
    route.failure_check()
    clock.move(days=7, minutes=1)
    finish_all(clock)
    assert route.failure_check().status_code == 200
    assert json.loads(private.objects["failures/_alerted.json"])["alerted"] == {}
    clock.move(minutes=16)
    route.failure_check()
    assert len(sentry_sent) == 2


def test_a_failing_fake_whose_error_holds_an_r2_host_and_the_tba_key_sends_neither(
    private, clock, sentry_sent, monkeypatch
):
    """F4.3 and F13.3 (review focus 4): the key in the message and in a frame's
    local variable reaches neither Sentry, the failure check nor /info."""
    import main
    from src.failures import route

    key = secrets.token_hex(32)  # built at run time: no source line holds it
    monkeypatch.setenv("TBA_AUTH_KEY", key)
    monkeypatch.setattr(main, "_read_hist_epochs", lambda: {})
    started(private, T0)

    def fetch(path):
        tba_key = os.environ["TBA_AUTH_KEY"]  # noqa: F841 - a frame variable
        raise ConnectionError(f"https://{R2_HOST}/statbotics-private/{path}?key={tba_key}")

    with failures.run("job-team-refresh", long=True) as run:
        try:
            fetch("x")
        except ConnectionError:
            run.fail("read-failed", "teams/all")
    with pytest.raises(ConnectionError):
        with failures.run("cycle-current", long=True):
            fetch("y")
    answers = json.dumps(sentry_sent) + route.failure_check().body.decode()
    from src.google import storage
    from tests.fake_gcs import FakeBucket

    empty = FakeBucket()  # /info reads trailing/status.json; none here
    monkeypatch.setattr(storage, "_bucket", lambda: empty)
    answers += json.dumps(main.get_info(), default=str)
    assert sentry_sent and "[removed]" in json.dumps(sentry_sent)
    assert key not in answers
    assert "r2.cloudflarestorage.com" not in answers


# --- what a recurring failure costs in Sentry (F13.2) --------------------------


def errors(sent) -> list:
    return [e["message"].split("\n")[0] for e in sent if e.get("type") != "log"]


def test_a_failure_met_only_at_the_hourly_probe_for_a_day_is_one_sentry_error(private, clock, sentry_sent):
    """Seeing-ship review, finding 2: the tick is visible for 15 minutes, but
    outside event dates it probes once an hour; a fault met at every probe is
    still one Sentry error, and the failure check still judges by visibility."""
    started(private, T0)
    for _ in range(24):
        with failures.run("tick") as run:
            run.fail("snapshot-unreadable", "2027")
        clock.move(minutes=20)
        assert "failed" not in {i.reason for i in failures.verdict(failures.now()).failing}
        clock.move(minutes=40)
    assert errors(sentry_sent) == ["Snapshot unreadable: could not read the snapshot of season 2027 (tick)"]
    assert len(sentry_sent) == 24


def test_a_trailing_health_check_failing_every_two_hours_with_the_check_asked_every_five_minutes_is_two_errors(
    private, clock, sentry_sent
):
    """One for the failure, one for the failure check's alert, for the whole day."""
    from src.failures import route

    started(private, T0)
    for hour in range(24):
        if hour % 2 == 0:
            with failures.run("cycle-trailing", long=True) as run:
                run.fail("health-check-failed", "2026")
        for _ in range(12):
            with failures.run("tick"):
                pass
            route.failure_check()
            clock.move(minutes=5)
    assert sorted(errors(sentry_sent)) == [
        "Failure check failing: Health check failed: season 2026 (cycle-trailing)",
        "Health check failed: season 2026 (cycle-trailing)",
    ]


def test_an_exception_escaping_at_every_hourly_probe_is_one_sentry_error(private, clock, sentry_sent):
    for _ in range(24):
        with pytest.raises(RuntimeError):
            with failures.run("tick"):
                raise RuntimeError("the probe broke")
        clock.move(hours=1)
    assert len(errors(sentry_sent)) == 1
    assert len(sentry_sent) == 24


def test_a_failure_not_met_for_seven_days_is_forgotten_and_new_again(private, clock, sentry_sent):
    with failures.run("job-icon-update", long=True) as run:
        run.fail("write-failed", "icons/2027/0")
    clock.move(days=6, hours=23)
    with failures.run("job-icon-update", long=True) as run:
        run.fail("write-failed", "icons/2027/0")
    assert len(errors(sentry_sent)) == 1
    clock.move(days=7, minutes=1)
    with failures.run("job-icon-update", long=True):
        pass
    assert stored(private, "job-icon-update")["failures"] == []
    with failures.run("job-icon-update", long=True) as run:
        run.fail("write-failed", "icons/2027/0")
    assert len(errors(sentry_sent)) == 2


def test_the_public_record_shows_only_failures_still_visible(private, clock):
    with failures.run("tick") as run:
        run.fail("live-copy-behind", "event/2027casf")
    assert len(failures.public_record()["tick"]["failures"]) == 1
    clock.move(minutes=16)
    with failures.run("tick"):
        pass
    assert failures.public_record()["tick"]["failures"] == []
    assert len(stored(private, "tick")["failures"]) == 1  # kept, to judge a repeat


def test_outside_tests_the_hook_is_off_and_a_run_keeps_nothing_in_memory(private, clock, monkeypatch):
    """Seeing-ship review, finding 6: the hook grew for as long as the server ran."""
    monkeypatch.setattr(failures, "OBSERVED", None)
    with failures.run("cycle-current", long=True) as run:
        run.fail("write-failed", "event/2027casf")
        run.note("tba-limited", "2027casf")
        run.clear("tba-unreadable", "2027casf")
    with pytest.raises(KeyError):
        with failures.run("tick"):
            raise KeyError("boom")
    assert failures.OBSERVED is None


# --- judging by the switch record (the watcher-in-production plan, unit 1) ----------------
#
# In production (not a rehearsal process) the group of sources judged follows the switch record
# ``watcher/writer_state.json``; each source's lateness counts from the later of its last finish
# (the calendar's time for ``calendar-age``) and its own judging start in ``_started.json``'s
# ``sources``; a judged source without one is the item ``no-start``. The suite runs in local
# mode, so these tests turn production's judging on through ``failures.judged_by_record``.

import writer_fakes  # noqa: E402
from src import writer_state  # noqa: E402

CONTRACT = json.loads((Path(__file__).parent / "data" / "writer_state_contract.json").read_text())
GROUPS = CONTRACT["judged"]["groups"]


@pytest.fixture
def by_record(monkeypatch):
    monkeypatch.setattr(failures, "judged_by_record", lambda: True)


def entries(at: datetime, group: str) -> dict:
    return {name: iso(at) for name in GROUPS[group]}


def calendar(private, written: datetime, windows=()) -> None:
    put(private, failures.CALENDAR_KEY,
        {"schema": 1, "watch_windows": [list(w) for w in windows], "written_ms": int(written.timestamp() * 1000)})


def ms(t: datetime) -> int:
    return int(t.timestamp() * 1000)


def test_production_judges_by_the_record_and_a_rehearsal_or_local_process_by_where(monkeypatch):
    """Production is the server and its jobs given PROD=True and none of the rehearsal's
    settings; a rehearsal process and a local run judge by ``sources.json``'s ``where``."""
    for name in ("CLOCK_PLAN", "CURRENT_SEASON", "TBA_URL"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("PROD", "True")
    assert failures.judged_by_record() is True
    monkeypatch.setenv("CURRENT_SEASON", "2026")
    assert failures.judged_by_record() is False
    monkeypatch.delenv("CURRENT_SEASON")
    monkeypatch.setenv("PROD", "False")
    assert failures.judged_by_record() is False


def test_the_two_new_sources_are_the_contract_s():
    table = {s["name"]: s for s in json.loads(SOURCES_FILE.read_text())["sources"]}
    for name, entry in CONTRACT["judged"]["new_sources"].items():
        assert table[name] == entry
    assert set(writer_state.GROUPS) == set(writer_state.BY_WRITER.values())
    for group in writer_state.GROUPS.values():
        assert set(group) <= set(failures.SOURCES)


def test_judged_group_follows_switch_record(private, clock, by_record):
    """With no source's record at all, every judging start at T0 and 30 hours gone, what is late
    is exactly the late-capable sources of the group the record names: an absent record is a
    settled tick."""
    writer_fakes.seed_started(iso(T0 - timedelta(days=30)), {n: iso(T0) for n in failures.SOURCES})
    at = T0 + timedelta(hours=30)

    def late():
        return sorted(i.source for i in failures.verdict(at).failing if i.reason == "late")

    tick_late = ["job-blob-collection", "job-icon-update", "job-tba-sweep", "job-team-refresh", "tick"]
    assert late() == tick_late  # absent
    writer_fakes.seed_record("tick")
    assert late() == tick_late
    writer_fakes.seed_record("watcher")
    # No calendar: no watch day for the watcher, and the starter late from its judging start.
    assert late() == ["starter", "watcher-nightly"]
    writer_fakes.seed_record("switching", "drained", bound_at=iso(at - timedelta(seconds=1)))
    assert late() == ["writer-switch"]
    writer_fakes.seed_record("returning", "begun", bound_at=iso(at - timedelta(seconds=1)))
    assert late() == ["writer-switch"]
    # /info shows the judged group's records only.
    with failures.run("tick"):
        pass
    assert "tick" not in failures.public_record()
    writer_fakes.seed_record("tick")
    assert "tick" in failures.public_record()


def test_a_past_season_s_failure_ends_when_the_watcher_s_run_of_that_season_succeeds(private, clock, by_record):
    """Found Mon 2026-12-28: 2002's failed run stayed failing after its next run passed."""
    writer_fakes.seed_started(iso(T0), {n: iso(T0) for n in failures.SOURCES})
    writer_fakes.seed_record("watcher")

    def failing():
        return [i.subject for i in failures.verdict(failures.now()).failing if i.source == "past-season-run"]

    with failures.run("past-season-run", long=True, season=2002) as run:
        run.fail("health-check-failed", "2002")
    clock.move(minutes=1)
    with failures.run("past-season-run", long=True, season=2003):
        pass
    assert failing() == ["2002"]
    clock.move(minutes=1)
    with failures.run("past-season-run", long=True, season=2002):
        pass
    assert failing() == []


def test_switching_past_bound_is_late(private, clock, by_record):
    """Under ``switching`` (and ``returning``) the source ``writer-switch`` alone is judged: late
    once the record's ``bound_at`` passes, so a ship that died mid-switch makes the check 503; a
    record moved past its step clears it. A pause window does not hold it."""
    writer_fakes.seed_started(iso(T0))
    bound = T0 + timedelta(minutes=10)
    writer_fakes.seed_record("switching", "paused", bound_at=iso(bound))
    put(private, failures.PAUSE_KEY, {"schema": 1, "until": iso(T0 + timedelta(hours=6))})
    assert failures.verdict(bound).ok
    v = failures.verdict(bound + timedelta(seconds=1))
    assert reasons(v.failing) == [("writer-switch", "late", None, None)]
    assert v.failing[0].at == iso(bound)
    assert failures.check_title(v.failing[0]) == (
        "Writer switch late: the switch record has not moved past its step by its bound"
    )
    writer_fakes.seed_record("switching", "drained", bound_at=iso(bound + timedelta(hours=1)))
    assert failures.verdict(bound + timedelta(seconds=1)).ok


def test_no_record_value_judges_nothing(private, clock, by_record):
    """Every value of the record judges a group with a source that can be late, so no state of
    the switch leaves the check answering 200 while no writer runs; a record that does not parse
    is ``record-unreadable`` and judges nothing else."""
    for writer in writer_state.STEPS:
        group = writer_state.GROUPS[writer_state.judged_group({"writer": writer})]
        assert any(
            failures.SOURCES[n].late["rule"] != "never" and failures.SOURCES[n].visible.get("counted") is not False
            for n in group
        ), writer
    writer_fakes.seed_started(iso(T0), {n: iso(T0) for n in failures.SOURCES})
    put(private, writer_state.KEY, b'{"schema": 1,')
    v = failures.verdict(T0 + timedelta(minutes=1))
    assert reasons(v.failing) == [("writer_state", "record-unreadable", None, None)]
    assert failures.check_title(v.failing[0]) == f"Failure record unreadable: {writer_state.KEY}"
    assert failures.public_record() == {"writer_state": {"unreadable": True}}


def test_source_late_from_own_start(private, clock, by_record):
    """A source that has never finished is late from its own judging start, not the global
    one: a new source is not late at birth."""
    writer_fakes.seed_started(iso(T0 - timedelta(days=30)), entries(T0, "tick"))
    assert failures.verdict(T0 + timedelta(minutes=15)).ok
    v = failures.verdict(T0 + timedelta(minutes=15, seconds=1))
    assert reasons(v.failing) == [("tick", "late", None, None)]
    assert v.failing[0].at == iso(T0 + timedelta(minutes=15))


def test_way_back_with_old_finishes_not_late(private, clock, by_record):
    """The tick judged again after weeks (the way back): finishes a week old, judging starts
    now. Nothing is late at once; the tick is late 15 minutes after its start and a daily job
    26 h after."""
    clock.at = T0 - timedelta(days=7)
    finish_all(clock)
    clock.at = T0
    writer_fakes.seed_started(iso(T0 - timedelta(days=30)), entries(T0, "tick"))
    assert failures.verdict(T0).ok
    assert failures.verdict(T0 + timedelta(minutes=15)).ok
    assert reasons(failures.verdict(T0 + timedelta(minutes=15, seconds=1)).failing) == [("tick", "late", None, None)]
    v = failures.verdict(T0 + timedelta(hours=26, seconds=1))
    assert {i.source for i in v.failing if i.reason == "late"} >= {"job-blob-collection", "job-icon-update"}


def test_first_ship_keeps_a_source_already_going_late_on_its_clock(private, clock, by_record):
    """The first ship of the judging starts (failure-init writes each missing start as the
    file's own ``started``, 30 days old): every source last finished 25 h before the ship, so a
    daily job is late 1 h after the ship, as before the ship, not 26 h after it."""
    ship = T0
    clock.at = ship - timedelta(hours=25)
    finish_all(clock)
    clock.at = ship
    started_at = iso(ship - timedelta(days=30))
    writer_fakes.seed_started(started_at, {n: started_at for n in GROUPS["tick"]})
    late = {i.source for i in failures.verdict(ship + timedelta(hours=1, seconds=1)).failing if i.reason == "late"}
    assert {"job-icon-update", "job-blob-collection", "tick"} <= late


def test_a_run_left_open_counts_from_the_later_of_its_start_and_the_judging_start(private, clock, by_record):
    put(private, "failures/cycle-current.json", {
        "schema": 1, "source": "cycle-current", "last_started": iso(T0 - timedelta(days=7)),
        "last_finished": iso(T0 - timedelta(days=8)), "failures": [], "notes": [],
    })
    writer_fakes.seed_started(iso(T0 - timedelta(days=30)), entries(T0, "tick"))
    for name in ("tick", "job-blob-collection", "job-tba-sweep", "job-team-refresh", "job-icon-update"):
        with failures.run(name, long=name != "tick"):
            pass
    assert failures.verdict(T0 + timedelta(minutes=14)).ok
    v = failures.verdict(T0 + timedelta(minutes=20, seconds=1))
    open_ = [i for i in v.failing if i.source == "cycle-current"]
    assert reasons(open_) == [("cycle-current", "not-finished", None, None)]
    assert open_[0].at == iso(T0 + timedelta(minutes=20))


def test_calendar_age_from_judging_start(private, clock, by_record):
    """The starter's calendar age counts from the later of the calendar's time and the
    starter's judging start: a calendar a week old is not late at once after a switch, and with
    no calendar at all the starter is late 150 s after its start (no starter running)."""
    writer_fakes.seed_record("watcher")
    writer_fakes.seed_started(iso(T0), entries(T0, "watcher"))

    def starter_late(at):
        return [i.at for i in failures.verdict(at).failing if i.source == "starter"]

    assert starter_late(T0 + timedelta(seconds=150)) == []
    assert starter_late(T0 + timedelta(seconds=151)) == [iso(T0 + timedelta(seconds=150))]
    calendar(private, T0 - timedelta(days=7))
    assert starter_late(T0 + timedelta(seconds=150)) == []
    assert starter_late(T0 + timedelta(seconds=151)) == [iso(T0 + timedelta(seconds=150))]
    calendar(private, T0 + timedelta(seconds=100))
    assert starter_late(T0 + timedelta(seconds=250)) == []
    assert starter_late(T0 + timedelta(seconds=251)) == [iso(T0 + timedelta(seconds=250))]


def test_judged_source_without_start_fails(private, clock, by_record):
    """A judged source with no judging start is the failing item ``no-start``, whatever its
    record; a source outside the judged group needs none, and neither does ``writer-switch``."""
    writer_fakes.seed_started(iso(T0), {n: iso(T0) for n in GROUPS["tick"] if n != "job-icon-update"})
    finish_all(clock)
    v = failures.verdict(T0 + timedelta(minutes=1))
    assert reasons(v.failing) == [("job-icon-update", "no-start", None, None)]
    assert failures.check_title(v.failing[0]) == (
        "Judging not started: job-icon-update has no judging start in failures/_started.json"
    )
    writer_fakes.seed_record("switching", "prepared", bound_at=iso(T0 + timedelta(hours=1)))
    assert failures.verdict(T0 + timedelta(minutes=1)).ok
    writer_fakes.seed_started(iso(T0))
    writer_fakes.seed_record("tick")
    assert {i.reason for i in failures.verdict(T0 + timedelta(minutes=1)).failing} == {"no-start"}


def test_watcher_late_without_any_cycle(private, clock, by_record):
    """On a watch day a watcher that has never finished a cycle is late 145 s after its judging
    start (as built, the rule needed a finish)."""
    writer_fakes.seed_record("watcher")
    writer_fakes.seed_started(iso(T0), entries(T0, "watcher"))
    calendar(private, T0 + timedelta(seconds=120), [(ms(T0 - timedelta(hours=1)), ms(T0 + timedelta(hours=1)))])

    def watcher_late(at):
        return [i.at for i in failures.verdict(at).failing if i.source == "watcher"]

    assert watcher_late(T0 + timedelta(seconds=145)) == []
    assert watcher_late(T0 + timedelta(seconds=146)) == [iso(T0 + timedelta(seconds=145))]


def test_the_started_file_s_sources_are_read_and_a_malformed_one_is_unreadable(private, clock, by_record):
    put(private, failures.STARTED_KEY, {"schema": 1, "started": iso(T0), "sources": {"tick": "yesterday"}})
    assert ("_started", "record-unreadable", None, None) in reasons(failures.verdict(T0).failing)
    put(private, failures.STARTED_KEY, {"schema": 1, "started": iso(T0), "sources": []})
    assert ("_started", "record-unreadable", None, None) in reasons(failures.verdict(T0).failing)
