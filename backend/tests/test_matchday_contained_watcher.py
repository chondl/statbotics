"""The rehearsal of a watcher run, contained, on the slice (the watcher plan's unit 5, "Done
when"; `matchday/contained_watcher.py`): the conductor's watcher run, the stand-in's posting
scenario, the setup's empty start and the report's rules 1 to 7, against the stub watcher
that follows the interface between the watcher and the rehearsal, once as a plain process
with no starter (`watcher`) and once with a starter that asks while it is stopped
(`watcher-cloudflare`).

What this shows that no faster test can: the conductor's change watches, controls and file
reads, the watcher's two files copied into the observations, and the report reading them back
agree with each other through a match day on a moved clock. Each rule's bounds are shown in
`test_matchday_report.py`.

Also the two controls' calls to Cloud Run and to the starter, and the watcher's lines'
forms, against fakes.
"""
import json
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List

import pytest

from matchday import contained_watcher as cw
from matchday import watcher_lines
from matchday.conductor import Answer
from matchday.control import JobControl, StarterControl
from src.clock import Plan, Segment
from tests.fake_gcs import FakeBucket

SLICE = Path(__file__).resolve().parent / "data" / "matchday" / "2026-03-21"
DAY = date(2026, 3, 21)


@pytest.fixture(scope="module")
def runs() -> Dict[str, Dict[str, Any]]:
    return {p: cw.run(DAY, f"{SLICE}/", p, fast=True) for p in ("watcher", "watcher-cloudflare")}


def stopped_keys(record: Dict[str, Any]) -> set:
    return {c["key"] for c in record["changes"] if c["stopped"]}


def test_each_run_starts_empty_but_for_the_watcher_s_copy_of_past_seasons(runs):
    for record in runs.values():
        assert record["after_setup"] == ["watcher/parquet/2025/team_years.parquet",
                                         "watcher/parquet/past/team_years.parquet"]


def test_the_conductor_watches_every_change_stops_and_restarts_the_watcher(runs):
    for record in runs.values():
        assert record["conductor"] == 0 and record["copied"] == ["seen.jsonl", "written.jsonl"]
        # The slice's next-week event posts its team list and its schedule, both in the stretch.
        assert [(p["kind"], p["event"], p["stopped"]) for p in record["postings"]] == [
            ("teams", "2026txman", True), ("schedule", "2026txman", True)]
        assert [c["action"] for c in record["controls"]] == ["stop", "start", "restart"]
        # Every watch ended with the change seen, in the API and in its file.
        assert record["changes"] and all(c["api_wall"] and c["file_wall"] for c in record["changes"])
        kinds = {c["kind"] for c in record["changes"]}
        assert {"score", "correction", "teams", "schedule"} <= kinds
        # A posted event is read through the index, an event in play at its live copy.
        assert {(c["kind"] in ("teams", "schedule"), c["file_via"]) for c in record["changes"]} == {
            (True, "index"), (False, "live")}


def test_a_plain_process_run_fails_only_on_the_changes_of_the_stopped_stretch(runs):
    record = runs["watcher"]
    assert record["states"] == {"1": "fail", "2": "fail", "3": "fail", "4": "no verdict", "5": "fail", "6": "fail"}
    assert {c["file_at"] for c in record["changes"]} == {"bucket"}
    # With no starter nothing asks while the job is stopped: every late change is one of the
    # stretch's, which the run judges as late as they are.
    for rule in ("1", "3", "5", "6"):
        assert record["failed"][rule], rule
        for failure in record["failed"][rule]:
            assert any(failure.startswith(k + " ") for k in stopped_keys(record)), failure
    # Rule 2 has too few answers (the change watches alone) and nothing over its targets;
    # rule 4 has no comparison (the stub keeps no tables).
    assert record["failed"]["2"] == [] and all("200 needed" in s for s in record["short"]["2"])
    assert "rule 4 row store and prepared files equal the reference publish: no verdict (missing: comparison" in "\n".join(record["report"])
    assert any(x.startswith("rule 7 a restart, not judged: asked at ") and "first write after it" in x
               for x in record["report"])


def test_with_a_starter_every_change_is_in_time_stopped_or_not(runs):
    record = runs["watcher-cloudflare"]
    assert {r: record["states"][r] for r in ("1", "3", "5", "6")} == {r: "pass" for r in ("1", "3", "5", "6")}
    assert {c["file_at"] for c in record["changes"]} == {"edge"}


def test_the_whole_day_is_compared_at_16_points():
    # 2026-03-21's window, 05:10 to 20:49 PT: every whole hour inside it, and its end.
    start, end = datetime(2026, 3, 21, 12, 10, tzinfo=timezone.utc), datetime(2026, 3, 22, 3, 49, tzinfo=timezone.utc)
    plan = Plan(datetime(2027, 1, 5, 16, tzinfo=timezone.utc), (Segment(start, end, 3),))
    points = cw.comparison_points(plan)
    assert len(points) == 16 and points[0] == datetime(2026, 3, 21, 13, tzinfo=timezone.utc) and points[-1] == end


# -- the controls ------------------------------------------------------------------------------


class Calls:
    def __init__(self, answers: Dict[str, Answer]) -> None:
        self.answers, self.calls = answers, []

    def __call__(self, method: str, url: str, headers: Any, timeout: float) -> Answer:
        self.calls.append((method, url, dict(headers)))
        return self.answers[f"{method} {url}"]


def ok(body: Any = None) -> Answer:
    return Answer(200, {}, json.dumps(body or {}).encode(), 0.1)


def test_the_job_control_cancels_running_executions_and_runs_the_job():
    base = "https://run.googleapis.com/v2/projects/p/locations/r/jobs/statbotics-matchday-watcher"
    running = "projects/p/locations/r/jobs/statbotics-matchday-watcher/executions/e2"
    http = Calls({
        "GET http://metadata.google.internal/computeMetadata/v1/instance/service-account/token":
            ok({"access_token": "t0k"}),
        f"GET {base}/executions": ok({"executions": [
            {"name": "projects/p/locations/r/jobs/statbotics-matchday-watcher/executions/e1", "completionTime": "x"},
            {"name": running}]}),
        f"POST https://run.googleapis.com/v2/{running}:cancel": ok(),
        f"POST {base}:run": ok(),
    })
    control = JobControl("p", "r", "statbotics-matchday-watcher", http, "agent")
    assert control("restart") == (200, "cancelled 1 running execution(s) of statbotics-matchday-watcher;"
                                       " ran statbotics-matchday-watcher")
    sent = [(m, u) for m, u, _ in http.calls if "metadata" not in u]
    assert sent == [("GET", f"{base}/executions"), ("POST", f"https://run.googleapis.com/v2/{running}:cancel"),
                    ("POST", f"{base}:run")]
    assert all(h["authorization"] == "Bearer t0k" for _, u, h in http.calls if "metadata" not in u)
    with pytest.raises(ValueError, match="not a rehearsal job"):
        JobControl("p", "r", "statbotics-api", http, "agent")


def test_the_starter_control_calls_the_starter_for_each_action():
    http = Calls({f"POST https://starter.example/rehearsal/{a}": ok() for a in ("stop", "start", "restart")})
    control = StarterControl("https://starter.example/", "tok", http, "agent")
    assert control("restart") == (200, "the starter asked to stop the running instance")
    assert control("stop")[0] == 200 and control("start")[0] == 200
    assert [u for _, u, _ in http.calls] == [f"https://starter.example/rehearsal/{a}" for a in ("restart", "stop", "start")]
    assert all(h["authorization"] == "Bearer tok" for _, _, h in http.calls)


def test_a_control_sent_before_the_starter_s_calendar_passed_the_edge_is_sent_again_after_it():
    """The conductor's clock a little ahead of Cloudflare's: the starter answers 409 naming its
    calendar's time; the control waits until that calendar has certainly passed the edge and
    asks again, a bounded number of times, then raises. The test moves the clock."""
    from datetime import datetime, timedelta, timezone

    import matchday.control as ctl

    edge = datetime(2026, 3, 21, 18, 0, tzinfo=timezone.utc)
    lag = [7.0]  # how far the starter's calendar is behind the edge, in seconds
    waits: List[float] = []

    def http(method: str, url: str, headers: Any, timeout: float) -> Answer:
        if lag[0] > 0:
            when = (edge - timedelta(seconds=lag[0])).strftime("%Y-%m-%dT%H:%M:%S.000Z")
            return Answer(409, {}, json.dumps({"detail": f"the calendar ({when}) is not a watch day"}).encode(), 0.1)
        return ok({"started": "w2"})

    def sleep(s: float) -> None:
        waits.append(s)
        lag[0] -= s

    control = StarterControl("https://starter.example", "tok", http, "agent",
                             edges={"stop": edge - timedelta(hours=1), "start": edge}, sleep=sleep)
    assert control("start") == (200, StarterControl.SAID["start"])
    assert waits == [7.0 + ctl.EDGE_MARGIN_S]
    # A calendar that never passes: refused after the last try, naming the calendar's time.
    lag[0], waits[:] = 10_000.0, []
    with pytest.raises(ctl.ControlRefused, match="409 at every one of 4 tries"):
        StarterControl("https://starter.example", "tok", lambda *a: http(*a), "agent",
                       edges={"stop": edge, "start": edge}, sleep=lambda s: waits.append(s))("start")
    assert len(waits) == ctl.TRIES - 1
    # The conductor sends stop and start a margin after the edges, by its own clock.
    assert ctl.EDGE_MARGIN_S > 0


# -- the watcher's lines ----------------------------------------------------------------------


def test_the_watcher_s_lines_are_read_in_their_one_form_and_copied_whole():
    seen = b'{"path": "event/2026arli/matches", "seen_ms": 5}\n'
    written = b'{"row": "matches/2026arli_qm1", "committed_ms": 7}\n{"path": "event/2026arli", "purged_ms": 9}\n'
    assert watcher_lines.parse_written(written.decode()) == [
        watcher_lines.Written("matches/2026arli_qm1", True, 7), watcher_lines.Written("event/2026arli", False, 9)]
    for bad in ('{"row": "x", "purged_ms": 1}', '{"path": "x", "committed_ms": 1}', '{"path": "x", "purged_ms": -1}'):
        with pytest.raises(ValueError):
            watcher_lines.parse_written(bad)
    with pytest.raises(ValueError):
        watcher_lines.parse_seen('{"path": "x"}')

    from src.google.site_store import FakeMirror
    from src.watcher import journal

    # The watcher writes each cycle's lines as a part of its own; the copy joins them in
    # the order written, whatever order they are listed in.
    private, inputs = FakeMirror(), FakeBucket()
    later = b'{"path": "event/2026arli/rankings", "seen_ms": 8}\n'
    private.put(journal.part_key(2026, journal.SEEN, 8, 2), later, "no-store")
    private.put(journal.part_key(2026, journal.SEEN, 5, 1), seen, "no-store")
    assert watcher_lines.copy(private, inputs, "r", 2026) == ["seen.jsonl"]
    assert inputs.objects["runs/r/seen.jsonl"] == seen + later and "runs/r/written.jsonl" not in inputs.objects
    private.put(journal.part_key(2026, journal.WRITTEN, 7, 1), b'{"row": 1}\n', "no-store")
    with pytest.raises(ValueError):
        watcher_lines.copy(private, inputs, "r", 2026)
