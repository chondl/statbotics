"""The run lines (docs/superpowers/specs/2026-12-15-pipeline-run-lines-design.md):
one Sentry log line at the start and one at the finish of every run of the
failure record, one for a run skipped because the pipeline lock was held.

Lines are read from the ``run_lines`` fixture (conftest); the run's clock is
``failures._run_clock`` and the date ``failures.now``, both set here. Two
tests start the real Sentry SDK with an in-memory transport to show that a
run's last line leaves the process before the run returns; nothing reaches
outside the container.
"""

import ast
import re
import threading
from datetime import datetime, timezone
from pathlib import Path

import pytest
import requests
import sentry_sdk
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sentry_sdk.transport import HttpTransport, Transport

import src.data.router as dr
import src.data.main as data_main
from src import failures
from src.failures import figures, run_lines as rl, sentry
from src.google import storage
from src.google.publish import Manifest
from src.google.snapshot import Loaded
from tests.fake_gcs import FakeBucket
from tests.test_tba_sweep import FakeTBA, _seed_year
import src.tba.cache as tba_cache
import src.tba.main as tba_main

T0 = datetime(2026, 12, 16, 3, 0, tzinfo=timezone.utc)
BACKEND = Path(__file__).resolve().parents[1]
HANG_S = 10  # bounds only a broken test


class Clock:
    def __init__(self) -> None:
        self.t = 1000.0

    def __call__(self) -> float:
        return self.t


@pytest.fixture
def clock(monkeypatch):
    c = Clock()
    monkeypatch.setattr(failures, "_run_clock", c)
    monkeypatch.setattr(failures, "now", lambda: T0)
    return c


def by_event(lines, event):
    return [line for line in lines if line["attributes"]["event"] == event]


@pytest.fixture
def quiet_gate(monkeypatch):
    """A gate whose probes all succeed and find nothing new (as in
    test_route_failures.py)."""
    snap = Loaded((None, {}, {}, {}, {}, {}), [])
    monkeypatch.setattr(dr, "read_snapshot", lambda year: snap)
    monkeypatch.setattr(dr, "check_year_partial_tba", lambda y, e, t: False)
    monkeypatch.setattr(dr, "trailing_gate_action", lambda: None)
    monkeypatch.setattr(dr, "chain_gate_pending", lambda: False)
    monkeypatch.setattr(dr.home, "stamp_checked", lambda: False)
    monkeypatch.setattr(storage, "read_manifest", lambda bucket=None: Manifest())


@pytest.fixture
def gcs(monkeypatch, tmp_path):
    """The TBA cache's archive store, in memory (as in test_tba_sweep.py)."""
    monkeypatch.setattr(tba_main, "TBA_CACHE_DIR", str(tmp_path / "cache"))
    store: dict = {}
    monkeypatch.setattr(tba_cache, "_download_archive", lambda name: store.get(name))
    monkeypatch.setattr(tba_cache, "_upload_archive", lambda name, data: store.__setitem__(name, data))
    return store


@pytest.fixture
def client(monkeypatch):
    from main import RunTrigger

    monkeypatch.setattr(dr.requests, "get", lambda url, **kw: None)
    app = FastAPI()
    app.add_middleware(RunTrigger)
    app.include_router(dr.data_router, prefix="/v3/data")
    app.include_router(dr.site_router, prefix="/v3/site")
    return TestClient(app, raise_server_exceptions=False)


# --- the two lines of a run ------------------------------------------------------


def test_a_run_sends_a_start_and_a_finish_line_at_level_info(run_lines, clock):
    with failures.run("job-team-refresh", long=True):
        clock.t += 47.26
        failures.gauge("teams_read", 8527)
        failures.gauge("teams_changed", 3)
    start, finish = run_lines
    assert start["type"] == finish["type"] == "log"
    assert start["level"] == finish["level"] == "info"
    assert start["body"] == "job-team-refresh started (job)"
    assert start["attributes"]["event"] == "start"
    assert start["attributes"]["run"] == finish["attributes"]["run"]
    a = finish["attributes"]
    assert finish["body"] == "job-team-refresh finished in 47 s: 3 of 8,527 teams changed"
    assert (a["source"], a["event"], a["outcome"], a["trigger"]) == (
        "job-team-refresh", "finish", "ok", "job"
    )
    assert (a["duration_s"], a["limit_s"], a["limit_share"]) == (47.3, 1800, 0.026)
    assert (a["failures"], a["notes"], a["failure_kinds"], a["note_kinds"]) == (0, 0, "", "")
    assert (a["teams_read"], a["teams_changed"], a["files_written"], a["tba_304"]) == (8527, 3, 0, 0)
    assert len(a["release"]) == 40
    for name in ("gcs_calls", "gcs_faults", "gcs_slowest_s", "r2_calls", "r2_retries",
                 "r2_slowest_s", "rss_peak_mb", "instance_age_s", "cold", "sentry_drops",
                 "run_lines_held", "errors_sent"):
        assert name in a, name


# Every source but ``api``, whose note is recorded outside any run (the API
# latency lines design), and ``writer-switch``, judged from the switch record alone
# (the rig's writer_switch.py writes it; no backend process runs under it), has runs
# and so run lines.
RUN_SOURCES = [s for s in failures.SOURCES if s not in ("api", "writer-switch")]


def test_every_source_with_runs_has_its_figures():
    assert sorted(figures.SOURCE_FIGURES) == sorted(RUN_SOURCES)


@pytest.mark.parametrize("source", RUN_SOURCES)
def test_every_source_carries_its_figures_and_its_limit(run_lines, clock, source):
    with failures.run(source, long=source != "tick", season=2019 if source == "job-reprocess" else None):
        pass
    finish = by_event(run_lines, "finish")[0]["attributes"]
    for name in figures.SOURCE_FIGURES[source]:
        assert finish[name] == 0, name
    limits = {"tick": 1800, "cycle-current": 1200, "cycle-trailing": 1200,
              "job-reprocess": 3600, "job-row-store-fill": 3600, "job-replay": 21600,
              "job-season-figures-fill": 3600,
              "watcher": 86400, "watcher-nightly": 1800, "starter": 60, "past-season-run": 3600}
    assert finish["limit_s"] == limits.get(source, 1800)


def test_each_job_s_limit_is_its_cloud_run_task_timeout():
    """A job's run is judged against the time Cloud Run gives its task, so a long
    replay (six hours) is not read as ``run-slow`` against the reprocess job's hour."""
    makefile = (BACKEND.parent / "docs/superpowers/rig/deploy/Makefile").read_text()
    recipe = makefile.split("\nreprocess-year:", 1)[1].split("\n\n", 1)[0]
    assert f"--task-timeout {rl.JOB_LIMIT_S['job-reprocess']}" in recipe
    fill = makefile.split("\nrow-store-fill:", 1)[1].split("\n\n", 1)[0]
    assert f"$(ROW_STORE_FILL_ARGS),{rl.JOB_LIMIT_S['job-row-store-fill']})" in fill
    replay = makefile.split("\nreplay-match-day:", 1)[1].split("\n\n", 1)[0]
    assert f"$(REPLAY_ARGS),{rl.JOB_LIMIT_S['job-replay']})" in replay
    season_figures = makefile.split("\nfill-season-figures:", 1)[1].split("\n\n", 1)[0]
    assert f"--task-timeout {rl.JOB_LIMIT_S['job-season-figures-fill']}" in season_figures
    without_deadline = {
        s.name for s in failures.SOURCES.values()
        if s.deadline_s is None and s.late.get("rule") != "change-seen" and s.name in RUN_SOURCES
    }
    assert set(rl.JOB_LIMIT_S) == without_deadline


def test_a_reprocess_job_s_events_and_matches_are_its_season_s_not_the_chained_re_render_s(
    run_lines, clock
):
    # The job of 2025 re-renders the current season inside its run (the chain):
    # that season's figures do not replace the job's own.
    with failures.run("job-reprocess", long=True, season=2025):
        failures.gauge("events", 180, season=2025)
        failures.gauge("matches", 17846, season=2025)
        failures.gauge("events", 12, season=2027)
        failures.gauge("matches", 0, season=2027)
    finish = by_event(run_lines, "finish")[0]
    assert (finish["attributes"]["events"], finish["attributes"]["matches"]) == (180, 17846)
    # A run of no season (a cycle) takes the figures of the season it built.
    with failures.run("cycle-current", long=True):
        failures.gauge("matches", 0, season=2027)
    assert by_event(run_lines, "finish")[1]["attributes"]["matches"] == 0


def test_a_joined_run_sends_no_line_of_its_own(run_lines, clock):
    with failures.run("job-tba-sweep", long=True, season=2019):
        with failures.run("job-reprocess", long=True, season=2019):
            failures.count("files_written", 4)
    assert [line["attributes"]["source"] for line in run_lines] == ["job-tba-sweep"] * 2
    assert run_lines[1]["attributes"]["files_written"] == 4
    assert run_lines[0]["body"] == "job-tba-sweep started (job), season 2019"


def test_a_run_that_records_a_failure_finishes_failed(run_lines, clock):
    with failures.run("cycle-current", long=True) as run:
        clock.t += 30
        run.fail("render-failed", "team/254")
        run.fail("render-failed", "team/1678")
        run.note("tba-limited", "2027casf")
    a = run_lines[-1]["attributes"]
    assert a["outcome"] == "failed"
    assert (a["failures"], a["failure_kinds"], a["notes"], a["note_kinds"]) == (
        2, "render-failed:2", 1, "tba-limited:1"
    )
    assert run_lines[-1]["body"] == (
        "cycle-current failed after 30 s: could not build team/254 and 1 more (notes: tba-limited)"
    )


def test_a_run_stopped_by_an_exception_still_sends_its_finish_line(run_lines, clock):
    with pytest.raises(ConnectionError):
        with failures.run("cycle-current", long=True) as run:
            failures.count("files_built", 120)
            clock.t += 212
            run.fail("write-failed", "manifest")
            raise ConnectionError("the store is down")
    finish = run_lines[-1]
    assert finish["body"] == "cycle-current stopped after 212 s: could not write manifest"
    a = finish["attributes"]
    assert (a["outcome"], a["files_built"], a["duration_s"]) == ("stopped", 120, 212.0)
    assert a["failure_kinds"] == "run-failed:1,write-failed:1"


def test_a_run_stopped_with_no_failure_of_its_own_names_the_exception(run_lines, clock):
    with pytest.raises(ValueError):
        with failures.run("job-icon-update", long=True):
            raise ValueError("bad")
    assert run_lines[-1]["body"] == "job-icon-update stopped after 0 s: ValueError"


def test_a_run_whose_record_cannot_be_written_still_sends_its_finish_line(
    run_lines, clock, private
):
    def refuse(key):
        raise ConnectionError("the private bucket is down")

    private.before_put.append(refuse)
    with pytest.raises(failures.RecordUnwritable):
        with failures.run("job-team-refresh", long=True):
            pytest.fail("the run's body ran without its start write")
    assert [line["attributes"]["event"] for line in run_lines] == ["start", "finish"]
    assert run_lines[-1]["attributes"]["outcome"] == "stopped"
    assert run_lines[-1]["body"].endswith("the failure record could not be read or written")


def test_the_last_run_is_kept_in_the_public_record(clock):
    with failures.run("job-icon-update", long=True):
        clock.t += 135
    assert failures.public_record()["job-icon-update"]["last_run"] == {
        "at": "2026-12-16T03:00:00Z", "outcome": "ok", "duration_s": 135.0
    }


# --- the figures -----------------------------------------------------------------


def test_an_undeclared_figure_or_the_wrong_kind_raises():
    with pytest.raises(ValueError, match="undeclared figure: probez"):
        failures.count("probez")
    with pytest.raises(ValueError, match="gauge, not a count"):
        failures.count("idle")
    with pytest.raises(ValueError, match="count, not a gauge"):
        failures.gauge("probes", 1)


def test_counting_outside_a_run_does_nothing(run_lines):
    failures.count("probes")
    failures.gauge("idle", 1)
    assert run_lines == []


def _figure_calls():
    """Every failures.count / failures.gauge call in the backend's code."""
    for path in sorted((BACKEND / "src").rglob("*.py")):
        tree = ast.parse(path.read_text())
        for node in ast.walk(tree):
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Attribute)
                and node.func.attr in ("count", "gauge")
                and isinstance(node.func.value, ast.Name)
                and node.func.value.id == "failures"
            ):
                yield path.relative_to(BACKEND), node


def test_every_figure_the_code_counts_is_a_declared_literal_and_every_declared_one_is_counted():
    used = {}
    for path, node in _figure_calls():
        first = node.args[0] if node.args else None
        assert isinstance(first, ast.Constant) and isinstance(first.value, str), (
            f"{path}:{node.lineno}: a figure's name is a literal"
        )
        name = first.value
        assert name in figures.FIGURES, f"{path}:{node.lineno}: undeclared figure {name}"
        assert figures.FIGURES[name].kind == node.func.attr, f"{path}:{node.lineno}: {name}"
        used[name] = path
    assert sorted(set(figures.FIGURES) - set(used)) == []
    for source, names in figures.SOURCE_FIGURES.items():
        assert source in failures.SOURCES and set(names) <= set(figures.FIGURES), source


def test_store_calls_are_counted_for_every_run_open_meanwhile(run_lines, clock):
    with failures.run("job-blob-collection", long=True):
        figures.store_call("gcs", 0.4, 0)
        with failures.run("tick"):  # joined: same run
            pass
        done = threading.Event()
        threading.Thread(target=lambda: (figures.store_call("r2", 2.25, 2), done.set())).start()
        assert done.wait(HANG_S)
        figures.store_call("gcs", 1.5, 1)
    figures.store_call("gcs", 9.0, 0)  # after the run: not its
    a = run_lines[-1]["attributes"]
    # The run's own record writes go through the fake private bucket, not a client.
    assert (a["gcs_calls"], a["gcs_faults"], a["gcs_slowest_s"]) == (2, 1, 1.5)
    assert (a["r2_calls"], a["r2_retries"], a["r2_slowest_s"]) == (1, 2, 2.2)


class _Answer(requests.adapters.BaseAdapter):
    """Answers every request in the process, with no network."""

    def __init__(self, status):
        super().__init__()
        self.status = status

    def send(self, request, **kwargs):
        r = requests.Response()
        r.status_code = self.status
        r.request = request
        r._content = b"{}"
        return r

    def close(self):
        pass


def test_google_s_answers_are_counted_on_its_client_s_session(run_lines, clock):
    session = requests.Session()
    figures.count_gcs(session)
    figures.count_gcs(session)  # once only
    with failures.run("cycle-current", long=True):
        session.mount("https://", _Answer(200))
        session.get("https://storage.example/o/a")
        session.mount("https://", _Answer(503))
        session.get("https://storage.example/o/b")
    a = run_lines[-1]["attributes"]
    assert (a["gcs_calls"], a["gcs_faults"]) == (2, 1)


def test_r2_calls_are_timed_and_their_retries_counted(run_lines, clock):
    with failures.run("cycle-current", long=True):
        context = {}
        figures._r2_before(context=context)
        figures._r2_after(context=context, parsed={"ResponseMetadata": {"RetryAttempts": 3}})
        figures._r2_error(context={})
    a = run_lines[-1]["attributes"]
    assert (a["r2_calls"], a["r2_retries"]) == (2, 3)


def test_the_memory_limit_is_read_from_the_cgroup(tmp_path, monkeypatch):
    v2 = tmp_path / "memory.max"
    v2.write_text("8589934592\n")
    monkeypatch.setattr(rl, "_limit", [])
    monkeypatch.setattr(rl, "_CGROUP_FILES", (str(tmp_path / "absent"), str(v2)))
    assert rl.mem_limit_mb() == 8192
    v2.write_text("max\n")
    monkeypatch.setattr(rl, "_limit", [])
    assert rl.mem_limit_mb() is None


def _memory_file(monkeypatch, path):
    monkeypatch.setattr(rl, "_limit", [])
    monkeypatch.setattr(rl, "_CGROUP_FILES", (str(path),))


def _closed_run(source):
    """A run through the real ``run`` and ``_close``: it must finish as it
    did, its record written, whatever its figures."""
    with failures.run(source, long=True) as run:
        pass
    assert run.outcome == "ok" and not run.failed
    assert failures.public_record()[source]["last_finished"] == "2026-12-16T03:00:00Z"
    assert failures.public_record()[source]["last_run"]["outcome"] == "ok"


@pytest.mark.parametrize(
    "shape",
    ["missing", "unreadable", "not-a-number", "not-text", "digits-that-are-not-ascii"],
)
def test_a_memory_file_that_cannot_be_read_leaves_the_limit_out_and_the_line_says_so(
    run_lines, clock, monkeypatch, tmp_path, shape
):
    path = tmp_path / "memory.max"
    if shape == "unreadable":
        path.mkdir()  # open() raises IsADirectoryError, an OSError
    elif shape == "not-a-number":
        path.write_text("lots\n")
    elif shape == "not-text":
        path.write_bytes(b"\xff\xfe\n")
    elif shape == "digits-that-are-not-ascii":
        path.write_text("²\n")  # str.isdigit() is true, int() refuses it
    _memory_file(monkeypatch, path)
    _closed_run("cycle-current")
    finish = run_lines[-1]
    a = finish["attributes"]
    assert "mem_limit_mb" not in a and "mem_share" not in a
    assert a["unread"] == "mem_limit_mb"
    assert finish["body"].endswith("(figures not read: mem_limit_mb)")
    assert isinstance(a["rss_peak_mb"], int)


def test_a_memory_file_saying_no_limit_is_read_and_carries_no_limit(run_lines, clock, monkeypatch, tmp_path):
    path = tmp_path / "memory.max"
    path.write_text("max\n")
    _memory_file(monkeypatch, path)
    _closed_run("tick")
    a = run_lines[-1]["attributes"]
    assert "mem_limit_mb" not in a and "unread" not in a


def test_peak_memory_the_system_does_not_give_leaves_it_out_and_the_line_says_so(
    run_lines, clock, monkeypatch, tmp_path
):
    path = tmp_path / "memory.max"
    path.write_text("8589934592\n")
    _memory_file(monkeypatch, path)

    def refuse(who):
        raise OSError("getrusage refused")

    monkeypatch.setattr(rl.resource, "getrusage", refuse)
    _closed_run("tick")
    a = run_lines[-1]["attributes"]
    assert "rss_peak_mb" not in a and "mem_share" not in a
    assert a["mem_limit_mb"] == 8192
    assert a["unread"] == "rss_peak_mb"


# --- the pipeline's figures, source by source --------------------------------------


def test_a_quiet_tick_counts_its_probe(client, quiet_gate, run_lines, clock):
    assert client.get("/v3/site/update_curr_year").status_code == 200
    start, finish = run_lines
    assert start["attributes"]["trigger"] == "hand"
    a = finish["attributes"]
    assert (a["probes"], a["probes_changed"], a["scheduled"], a["idle"]) == (1, 0, 0, 0)
    assert finish["body"] == "tick finished in 0 s: 1 probe, nothing changed"


def test_a_tick_that_sees_new_data_counts_what_it_started(
    client, quiet_gate, run_lines, clock, monkeypatch
):
    monkeypatch.setattr(dr, "check_year_partial_tba", lambda y, e, t: True)
    resp = client.get("/v3/site/update_curr_year", headers={"User-Agent": "Google-Cloud-Scheduler"})
    assert resp.status_code == 200
    start, finish = run_lines[:2]
    assert start["attributes"]["trigger"] == "scheduler"
    a = finish["attributes"]
    assert (a["probes"], a["probes_changed"], a["scheduled"]) == (1, 1, 1)
    assert finish["body"] == "tick finished in 0 s: 1 probe, 1 changed, 1 started"


def test_an_idle_tick_says_so(client, quiet_gate, run_lines, clock, monkeypatch):
    monkeypatch.setattr(dr, "_probe_due_now", lambda: False)
    assert client.get("/v3/site/update_curr_year").status_code == 200
    assert run_lines[-1]["attributes"]["idle"] == 1
    assert run_lines[-1]["body"] == "tick finished in 0 s: idle, nothing probed"


def test_the_trigger_comes_from_the_request():
    assert failures.trigger_of({"x-statbotics-trigger": "tick"}) == "tick"
    assert failures.trigger_of({"x-statbotics-trigger": "chain"}) == "chain"
    assert failures.trigger_of({"x-statbotics-trigger": "<b>"}) == "hand"
    assert failures.trigger_of({"user-agent": "Google-Cloud-Scheduler"}) == "scheduler"
    assert failures.trigger_of({"user-agent": "curl/8.5.0"}) == "hand"


def test_a_cycle_the_tick_started_says_so(client, run_lines, clock, monkeypatch):
    monkeypatch.setattr(data_main, "_update_curr_year_held", lambda p, t: failures.gauge("full", 0))
    resp = client.get("/v3/data/update_curr_year", headers={"X-Statbotics-Trigger": "tick"})
    assert resp.status_code == 200
    assert [line["attributes"]["trigger"] for line in run_lines] == ["tick", "tick"]
    assert run_lines[-1]["body"] == "cycle-current finished in 0 s: partial, 0 files written of 0 built"


def test_the_sweep_counts_the_paths_it_revalidated(client, gcs, run_lines, clock, monkeypatch):
    _seed_year(2019)
    tba_cache.set_sweep_cursor(2019)
    FakeTBA(monkeypatch, {"event/2019aaa/matches": (["fresh"], 'W/"new"')})
    monkeypatch.setattr(data_main, "reprocess_year", lambda year: None)
    assert client.get("/v3/data/revalidate_tba").status_code == 200
    a = run_lines[-1]["attributes"]
    assert a["season"] == 2019
    assert (a["paths_changed"], a["paths_unanswered"], a["paths_gone"]) == (1, 0, 0)
    assert a["paths_checked"] == len(tba_cache.manifest_paths("2019"))
    assert run_lines[-1]["body"].startswith("job-tba-sweep finished in 0 s: season 2019: ")


def test_the_blob_collection_counts_what_it_listed_deleted_and_left(
    client, run_lines, clock, monkeypatch
):
    bucket = FakeBucket()
    monkeypatch.setattr(storage, "_bucket", lambda: bucket)
    monkeypatch.setattr(
        storage, "read_manifest", lambda b=None: Manifest(blobs={"event/2027aaa": "v2/event/2027aaa.new"})
    )
    for name in ("v2/event/2027aaa.new", "v2/event/2027aaa.old", "v2/event/2027bbb.old"):
        bucket.put(name, b"xy")
    t0 = datetime(2027, 3, 1, tzinfo=timezone.utc)
    monkeypatch.setattr(storage, "_now", lambda: t0)
    # The first run sees the two unnamed objects for the first time: both in their grace.
    assert client.get("/v3/data/gc_blobs").status_code == 200
    a = run_lines[-1]["attributes"]
    assert (a["objects_listed"], a["objects_referenced"], a["objects_in_grace"]) == (3, 1, 2)
    assert (a["objects_stale"], a["objects_deleted"], a["backlog_left"]) == (0, 0, 0)
    # A run once the grace has passed since then deletes them.
    monkeypatch.setattr(storage, "_now", lambda: t0 + storage.BLOB_GRACE)
    assert client.get("/v3/data/gc_blobs").status_code == 200
    a = run_lines[-1]["attributes"]
    assert (a["objects_listed"], a["objects_referenced"], a["objects_in_grace"]) == (3, 1, 0)
    assert (a["objects_stale"], a["objects_deleted"], a["backlog_left"], a["bytes_freed"]) == (2, 2, 0, 4)
    assert run_lines[-1]["body"] == "job-blob-collection finished in 0 s: 2 of 3 objects deleted, 0 left"


def test_tba_answers_are_counted_by_kind(run_lines, clock):
    from src.tba import main as tba_main

    class R:
        def __init__(self, status):
            self.status_code, self.headers, self.content = status, {}, b"[]"

        def json(self):
            return []

    with failures.run("job-icon-update", long=True):
        tba_main.read_answer("teams/1", R(200))
        tba_main.read_answer("teams/2", R(304), etag='W/"x"')
        tba_main.read_answer("teams/3", R(404))
        for status in (429, 503):
            with pytest.raises(tba_main.TBAFault):
                tba_main.read_answer("teams/4", R(status))
    a = run_lines[-1]["attributes"]
    assert (a["tba_200"], a["tba_304"], a["tba_404"], a["tba_429"], a["tba_fault"]) == (1, 1, 1, 1, 1)


# --- a busy skip --------------------------------------------------------------------


def test_a_busy_skip_sends_one_line_and_writes_nothing_to_the_record(
    client, run_lines, clock, private, failures_seen
):
    with dr.PIPELINE_LOCK:
        assert client.get("/v3/site/update_curr_year").json()["reason"] == "pipeline-busy"
        assert client.get("/v3/data/refresh_teams").json() == {"status": "busy"}
        assert client.get("/v3/data/revalidate_tba").json() == {"status": "busy"}
    assert [line["body"] for line in run_lines] == [
        "tick skipped (hand): pipeline busy",
        "job-team-refresh skipped (hand): pipeline busy",
        "job-tba-sweep skipped (hand): pipeline busy",
    ]
    assert {line["attributes"]["event"] for line in run_lines} == {"skipped"}
    assert failures_seen == [] and private.objects == {}


# --- the leading indicators ---------------------------------------------------------


def test_a_slow_run_records_a_note_sent_once_while_it_stands(run_lines, sentry_sent, clock):
    for _ in range(2):
        with failures.run("tick"):
            clock.t += 0.15 * 1800  # 270 s: the tick's threshold
    assert [a["attributes"]["note_kinds"] for a in by_event(run_lines, "finish")] == ["run-slow:1"] * 2
    # One Sentry log line for the note, titled by the report rule: the second run found it
    # standing.
    assert [e["body"] for e in sentry_sent] == ["Run slow: it used 15% of its time limit or more (tick)"]
    assert sentry_sent[0]["attributes"]["part"] == "pipeline"
    assert failures.public_record()["tick"]["notes"][0]["count"] == 2
    with failures.run("tick"):
        clock.t += 269
    assert by_event(run_lines, "finish")[-1]["attributes"]["note_kinds"] == ""


def test_every_early_warning_note_has_a_title_in_plain_words():
    assert set(failures.NOTE_TITLES) == set(rl.TRENDS) | set(failures.API_TRENDS)
    assert failures.note_title("job-blob-collection", "run-slow") == (
        "Run slow: it used 50% of its time limit or more (job-blob-collection)"
    )
    assert failures.note_title("job-blob-collection", "collection-backlog") == (
        "Collection backlog: 20,000 objects or more were found to delete (job-blob-collection)"
    )
    for kind in rl.TRENDS:
        text = failures.note_title("tick", kind)
        assert kind not in text and "{" not in text and len(text) <= 100, text


def test_memory_near_the_limit_records_a_note(run_lines, clock, monkeypatch):
    monkeypatch.setattr(rl, "rss_peak_mb", lambda: 6200)
    monkeypatch.setattr(rl, "mem_limit_mb", lambda: 8192)
    with failures.run("cycle-current", long=True):
        pass
    a = run_lines[-1]["attributes"]
    assert (a["rss_peak_mb"], a["mem_limit_mb"], a["mem_share"]) == (6200, 8192, 0.757)
    assert a["note_kinds"] == "memory-high:1"


def test_store_retries_above_the_floor_record_a_note(run_lines, clock):
    with failures.run("cycle-current", long=True):
        figures.store_call("r2", 0.1, 4)
    assert run_lines[-1]["attributes"]["note_kinds"] == ""
    with failures.run("cycle-current", long=True):
        figures.store_call("r2", 0.1, 3)
        figures.store_call("gcs", 0.1, 1)
        figures.store_call("gcs", 0.1, 1)
    assert run_lines[-1]["attributes"]["note_kinds"] == "store-retrying:1"


def test_a_collection_backlog_records_a_note(run_lines, clock):
    with failures.run("job-blob-collection", long=True):
        failures.gauge("objects_stale", rl.COLLECTION_BACKLOG)
    assert run_lines[-1]["attributes"]["note_kinds"] == "collection-backlog:1"


# --- what a line never does ---------------------------------------------------------


def test_lines_past_the_day_s_ceiling_are_held_counted_and_printed_once(
    run_lines, clock, monkeypatch, capsys
):
    monkeypatch.setattr(sentry, "RUN_LINES_PER_DAY", 3)
    for _ in range(3):
        with failures.run("tick"):
            pass
    assert len(run_lines) == 3 and sentry.RUN_LINES_HELD == 3
    assert capsys.readouterr().out.count("past RUN_LINES_PER_DAY (3) on 2026-12-16") == 1
    monkeypatch.setattr(failures, "now", lambda: T0.replace(day=17))
    with failures.run("tick"):
        pass
    assert len(run_lines) == 5 and run_lines[-1]["attributes"]["run_lines_held"] == 3


def test_a_line_is_scrubbed_like_every_report(run_lines, clock, monkeypatch):
    monkeypatch.setattr(sentry, "_secrets", lambda: ("sekrit",))
    with failures.run("cycle-current", long=True) as run:
        run.fail("write-failed", "teams/sekrit")
    assert "sekrit" not in str(run_lines)
    assert run_lines[-1]["body"].endswith("could not write teams/[removed]")


def test_a_line_sentry_refuses_is_counted_and_the_run_is_unchanged(clock, monkeypatch, capsys):
    def refuse(event):
        raise ConnectionError("sentry is down")

    monkeypatch.setattr(sentry, "RUN_LINE_SENDER", refuse)
    before = sentry.DROPS
    with failures.run("job-icon-update", long=True) as run:
        pass
    assert sentry.DROPS == before + 2 and not run.failed
    assert capsys.readouterr().out.count("sentry: not sent: ConnectionError") == 2


def test_a_line_that_cannot_be_built_changes_nothing_the_run_does(
    run_lines, clock, monkeypatch, private
):
    def broken(*args):
        raise KeyError("a bug in the summary")

    monkeypatch.setattr(rl, "summary", broken)
    before = sentry.DROPS
    with failures.run("job-icon-update", long=True) as run:
        pass
    assert sentry.DROPS == before + 1 and not run.failed
    assert [line["attributes"]["event"] for line in run_lines] == ["start"]
    assert failures.public_record()["job-icon-update"]["last_finished"] == "2026-12-16T03:00:00Z"


# --- progress lines -------------------------------------------------------------------


class Ticker:
    """The interval between progress lines, driven by the test: a progress
    thread waits in ``wait`` until ``tick`` lets one interval pass, and
    ``tick`` returns once that thread is back waiting (its line sent) or has
    ended. No test waits a real interval."""

    def __init__(self) -> None:
        self.cond = threading.Condition()
        self.allowed = 0
        self.waits = 0
        self.seconds = None

    def wait(self, stop, seconds):
        with self.cond:
            self.seconds = seconds
            self.waits += 1
            self.cond.notify_all()
            while self.allowed == 0 and not stop.is_set():
                self.cond.wait(0.005)
            if stop.is_set():
                return True
            self.allowed -= 1
            return False

    def started(self) -> None:
        """Returns once a progress thread waits for its first interval."""
        with self.cond:
            assert self.cond.wait_for(lambda: self.waits >= 1, HANG_S)

    def tick(self) -> None:
        with self.cond:
            before = self.waits
            self.allowed += 1
            self.cond.notify_all()
            assert self.cond.wait_for(lambda: self.waits > before, HANG_S), "no progress line came back"


@pytest.fixture
def ticker(monkeypatch):
    t = Ticker()
    monkeypatch.setattr(failures, "_progress_wait", t.wait)
    return t


def test_a_long_run_sends_a_progress_line_each_interval_with_its_figures_so_far(
    run_lines, clock, ticker
):
    with failures.run("cycle-current", long=True) as run:
        ticker.started()
        assert ticker.seconds == 60.0, "the interval is the setting RUN_PROGRESS_S"
        failures.gauge("full", 1)
        failures.count("files_built", 300)
        failures.count("files_written", 120)
        clock.t += 60
        ticker.tick()
        failures.count("files_built", 600)
        failures.count("files_written", 180)
        run.note("tba-limited", "2027casf")
        clock.t += 60
        ticker.tick()
    events = [line["attributes"]["event"] for line in run_lines]
    assert events == ["start", "progress", "progress", "finish"]
    first, second = by_event(run_lines, "progress")
    assert first["body"] == "cycle-current running for 60 s: full, 120 files written of 300 built"
    assert second["body"] == "cycle-current running for 120 s: full, 300 files written of 900 built"
    a = second["attributes"]
    assert (a["outcome"], a["duration_s"], a["limit_share"], a["files_built"]) == (
        "running", 120.0, 0.1, 900
    )
    assert (a["notes"], a["note_kinds"], a["run"]) == (1, "tba-limited:1", run_lines[0]["attributes"]["run"])
    # The progress line carries every attribute of the finish line, with its own marker.
    finish = run_lines[-1]["attributes"]
    assert set(finish) - set(a) == set()
    assert first["level"] == "info"


def test_a_run_shorter_than_the_interval_sends_no_progress_line(run_lines, clock, ticker):
    with failures.run("job-team-refresh", long=True):
        ticker.started()
        clock.t += 59
    assert [line["attributes"]["event"] for line in run_lines] == ["start", "finish"]


def test_a_run_that_raises_stops_its_progress_and_still_sends_its_finish_line(
    run_lines, clock, ticker
):
    thread = {}
    with pytest.raises(ConnectionError):
        with failures.run("job-icon-update", long=True):
            ticker.started()
            thread["t"] = next(t for t in threading.enumerate() if t.name == "run-progress-job-icon-update")
            clock.t += 60
            ticker.tick()
            raise ConnectionError("the store is down")
    thread["t"].join(HANG_S)
    assert not thread["t"].is_alive(), "the progress thread outlived its run"
    assert [line["attributes"]["event"] for line in run_lines] == ["start", "progress", "finish"]
    assert run_lines[-1]["attributes"]["outcome"] == "stopped"


def test_a_progress_line_sentry_does_not_take_never_holds_a_run_nor_piles_up_threads(
    run_lines, clock, ticker, monkeypatch, capsys
):
    release = threading.Event()
    hung = []

    def sender(event):
        if event["attributes"]["event"] == "progress":
            hung.append(threading.current_thread())
            release.wait(HANG_S)
        run_lines.append(event)

    monkeypatch.setattr(sentry, "RUN_LINE_SENDER", sender)
    monkeypatch.setattr(failures, "LINES_WAIT_S", 0.05)
    try:
        with failures.run("job-team-refresh", long=True):
            ticker.started()
            clock.t += 60
            with ticker.cond:
                ticker.allowed += 1
                ticker.cond.notify_all()
            # The run goes on and ends while its progress line hangs in the send.
            deadline = threading.Event()
            for _ in range(int(HANG_S / 0.005)):
                if hung:
                    break
                deadline.wait(0.005)
            assert hung
        before = sentry.DROPS
        # A second run meanwhile: its progress line is dropped, not a second hung thread.
        ticker.waits = 0
        with failures.run("job-icon-update", long=True):
            ticker.started()
            clock.t += 60
            ticker.tick()
        assert len(hung) == 1
        assert sentry.DROPS == before + 1
        assert "not sent: progress line" in capsys.readouterr().out
        assert [line["attributes"]["event"] for line in run_lines] == ["start", "finish", "start", "finish"]
    finally:
        release.set()
        # The hung send ends and lets go of the process's progress send before the next test.
        for t in hung:
            t.join(HANG_S)


def test_progress_lines_have_their_own_ceiling_and_never_silence_a_finish_line(
    run_lines, clock, ticker, monkeypatch, capsys
):
    """A run open all day sends 1,440 progress lines; they count against
    RUN_PROGRESS_LINES_PER_DAY alone, so the start and finish lines'
    RUN_LINES_PER_DAY is left whole."""
    monkeypatch.setattr(sentry, "RUN_LINES_PER_DAY", 2)
    monkeypatch.setenv("RUN_PROGRESS_LINES_PER_DAY", "2")
    with failures.run("cycle-current", long=True):
        ticker.started()
        for _ in range(4):
            clock.t += 60
            ticker.tick()
    events = [line["attributes"]["event"] for line in run_lines]
    assert events == ["start", "progress", "progress", "finish"]
    assert sentry.RUN_LINES_HELD == 2 and run_lines[-1]["attributes"]["run_lines_held"] == 2
    assert capsys.readouterr().out.count("progress lines past RUN_PROGRESS_LINES_PER_DAY (2) on 2026-12-16") == 1
    with failures.run("tick"):
        pass
    assert len(run_lines) == 4  # the start and finish lines' own ceiling still holds


def test_the_progress_ceiling_default_lets_a_run_open_all_day_send_every_line():
    from src import settings

    assert int(settings.tunable("RUN_PROGRESS_LINES_PER_DAY")) >= 24 * 3600 // int(settings.tunable("RUN_PROGRESS_S"))


def test_no_progress_line_is_sent_once_the_run_s_outcome_is_set(run_lines, clock, ticker):
    """Review finding 8: a progress line built after ``_close`` would say
    ``running`` of a closed run and follow its finish line."""
    with failures.run("job-team-refresh", long=True) as run:
        ticker.started()
    assert run.outcome == "ok"
    run._progress_line()
    assert [line["attributes"]["event"] for line in run_lines] == ["start", "finish"]


def test_figures_read_by_a_progress_line_are_never_half_of_one_change(run_lines, clock, ticker):
    # The run's thread counts two figures together under the run's lock while
    # progress lines are built from another thread: each line sees both or neither.
    with failures.run("cycle-current", long=True) as run:
        ticker.started()
        for i in range(200):
            with run._lock:
                run.figures["files_built"] = run.figures.get("files_built", 0) + 1
                run.figures["files_written"] = run.figures.get("files_written", 0) + 1
            if i % 20 == 0:
                ticker.tick()
    for line in by_event(run_lines, "progress"):
        a = line["attributes"]
        assert a["files_built"] == a["files_written"]


# --- the last line leaves the process -------------------------------------------------


class _Recorder(Transport):
    def __init__(self, options=None):
        super().__init__(options)
        self.envelopes = []

    def capture_envelope(self, envelope):
        self.envelopes.append(envelope)


class _Stuck(HttpTransport):
    """Sentry not answering: every send waits until the test lets it go."""

    release = threading.Event()
    entered = threading.Event()

    def _send_envelope(self, envelope):
        _Stuck.entered.set()
        _Stuck.release.wait(HANG_S)


@pytest.fixture
def real_sdk(monkeypatch):
    monkeypatch.setattr(sentry, "RUN_LINE_SENDER", sentry._sdk_send)

    def start(transport):
        sentry_sdk.init(
            dsn="https://key@sentry.invalid/1",
            transport=transport,
            enable_logs=True,
            default_integrations=False,
            before_send_log=sentry._before_send_log,
        )
        return sentry_sdk.get_client()

    yield start
    sentry_sdk.get_client().close(timeout=0)
    sentry_sdk.get_global_scope().set_client(None)


def _log_bodies(envelopes):
    return [
        item["body"]
        for env in envelopes
        for it in env.items
        if it.type == "log"
        for item in it.payload.json["items"]
    ]


def test_the_finish_line_is_handed_to_the_transport_before_the_run_returns(real_sdk, clock):
    client = real_sdk(_Recorder)
    with failures.run("tick"):
        pass
    # No five-second wait of the SDK's batcher: both lines are already out.
    assert _log_bodies(client.transport.envelopes) == [
        "tick started (job)", "tick finished in 0 s: 0 probes, nothing changed"
    ]


def test_sentry_not_answering_does_not_hold_the_run(real_sdk, clock, monkeypatch):
    monkeypatch.setattr(sentry, "RUN_FLUSH_S", 0.05)
    _Stuck.release.clear()
    _Stuck.entered.clear()
    real_sdk(_Stuck)
    try:
        with failures.run("job-icon-update", long=True) as run:
            pass
        # The run returned while its send is still waiting on Sentry: the SDK's
        # worker enters the stuck send (waited for, however slow the machine)
        # and is let go only below.
        assert _Stuck.entered.wait(HANG_S) and not _Stuck.release.is_set()
        assert not run.failed
    finally:
        _Stuck.release.set()


def test_a_flush_waiting_on_sentry_does_not_make_the_next_flusher_wait_beyond_its_own_bound(
    monkeypatch, capsys
):
    # The run lines and the API latency lines flush from different threads, and
    # the SDK's flush holds its worker's lock for all of its wait. Here one flush
    # hangs (as against a Sentry that does not answer, held until the test lets
    # it go); a second flusher returns within its own RUN_FLUSH_S while the first
    # is still inside, never queuing behind it.
    monkeypatch.setattr(sentry, "RUN_FLUSH_S", 0.05)
    inside = threading.Event()
    release = threading.Event()
    calls = []

    def hung_flush(timeout=None):
        calls.append(timeout)
        inside.set()
        release.wait(HANG_S)

    monkeypatch.setattr(sentry.sentry_sdk, "flush", hung_flush)
    first = threading.Thread(target=sentry.flush_run_lines, daemon=True)
    first.start()
    try:
        assert inside.wait(HANG_S)
        sentry.flush_run_lines()
        assert not release.is_set() and first.is_alive(), "the second flusher returned only after the first"
        assert len(calls) == 1, "the second flusher queued in the SDK behind the first"
        assert "flush not started in RUN_FLUSH_S" in capsys.readouterr().out
    finally:
        release.set()
        first.join(HANG_S)
    # Each flush is given what is left of its own bound (0 on a machine slow
    # enough to spend the bound before the lock is taken).
    assert 0 <= calls[0] <= 0.05


def test_drops_counted_from_many_threads_are_all_counted():
    before = sentry.DROPS
    threads = [threading.Thread(target=lambda: [sentry._dropped() for _ in range(2000)]) for _ in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(HANG_S)
    assert sentry.DROPS == before + 16000


def test_the_message_names_the_work_of_each_source():
    f = {"objects_deleted": 76702, "objects_listed": 89875, "backlog_left": 0}
    assert rl.summary("job-blob-collection", f, None) == "76,702 of 89,875 objects deleted, 0 left"
    assert rl.summary("job-reprocess", {"files_written": 9}, 2019) == "season 2019: 9 files written"
    assert rl.summary("cycle-trailing", {"full": 1, "files_written": 2, "files_built": 5}, None) == (
        "full, 2 files written of 5 built"
    )
    assert re.fullmatch(r"\d+ icon files and \d+ sheets written", rl.summary("job-icon-update", {}, None))
    assert rl.phrase("snapshot-unreadable", "2027") == "could not read the 2027 snapshot"


def test_every_failure_kind_has_its_phrase():
    # A run that records a kind with no phrase would lose its finish line.
    for kind in failures.KINDS_FAILURE:
        assert rl.phrase(kind, "row_store/matches/2026"), kind
    assert rl.phrase("row-store-failed", "row_store/matches/2026") == (
        "the row store did not take row_store/matches/2026"
    )
    assert rl.phrase("row-store-differs", "row_store/teams") == "the row store differs for row_store/teams"
