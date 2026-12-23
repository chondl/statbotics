"""Every rehearsal step the rig runs that reaches Google's storage gives Google's client the
project the rig names (`--project`, the rig's PROJECT_ID), and stops naming the setting
without it: the project is never guessed from the machine's environment. (The first launch of
`make matchday` stopped at its plan step for want of it.) No network: the client is replaced
by one that records what it was given and stops."""
from typing import Any, List

import pytest

from matchday import calibrate, plan, record, recording, report

GS = "gs://inputs/recordings/2026/"
# Each step's arguments without --project.
STEPS = {
    "plan": (plan.main, ["--recording", GS, "--day", "2026-03-21", "--start", "2027-01-05T16:00:00Z"]),
    "report": (report.main, ["--run", "r", "--inputs", "gs://inputs", "--sentry-project", "statbotics-matchday"]),
    "calibrate": (calibrate.main, ["--day", "2026-03-21", "--recordings", "gs://inputs/recordings/"]),
    "record": (record.main, ["--trim", "--from", GS, "--events", "2026txhou", "--into", "gs://inputs/trimmed/"]),
}


class Asked(Exception):
    pass


@pytest.fixture
def client(monkeypatch: Any) -> List[Any]:
    from google.cloud import storage

    seen: List[Any] = []

    def make(*args: Any, **kwargs: Any) -> Any:
        seen.append((args, kwargs))
        raise Asked()

    monkeypatch.setattr(storage, "Client", make)
    monkeypatch.setenv("TBA_AUTH_KEY", "k")
    return seen


@pytest.mark.parametrize("name", sorted(STEPS))
def test_each_step_gives_google_the_project(name: str, client: List[Any]) -> None:
    main, args = STEPS[name]
    with pytest.raises(Asked):
        main(args + ["--project", "a-project"])
    assert client == [((), {"project": "a-project"})]


@pytest.mark.parametrize("name", sorted(STEPS))
def test_each_step_without_a_project_stops_naming_it(name: str, client: List[Any], capsys: Any) -> None:
    main, args = STEPS[name]
    with pytest.raises(SystemExit) as stopped:
        main(args)
    assert stopped.value.code != 0
    assert "--project" in capsys.readouterr().err
    assert client == []


def test_a_recording_is_written_in_the_project_named(client: List[Any]) -> None:
    manifest = recording.manifest_of(2026, "2026-03-21T00:00:00Z", "abc", (), {})
    with pytest.raises(Asked):
        recording.write("gs://inputs/recordings/2026/", manifest, {}, project="a-project")
    assert client == [((), {"project": "a-project"})]


def test_a_local_trim_needs_no_project(tmp_path: Any) -> None:
    with pytest.raises(FileNotFoundError):
        record.main(["--trim", "--from", str(tmp_path / "none"), "--events", "x", "--into", str(tmp_path / "out")])
