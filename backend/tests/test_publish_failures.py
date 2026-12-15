"""A cycle stops when a store or a table read fails (F1.1, F1.2, F1.7, F1.10).

The table reads of the publish path are retried at ``PUBLISH_READ_RETRY_S``
(production: 5, 10 and 20 s, because the tables re-sync for up to 30 s after
a write); the tests set the waits and watch them, and never wait."""

from types import SimpleNamespace

import pytest

import src.constants as constants
import src.data.main as data_main
import src.google.storage as storage
from src import failures
from src.data.utils import create_objs
from src.db.models import Team, Year
from src.google import store_calls
from src.google.publish import Manifest


class Flaky:
    """A read that fails ``times`` times, then answers."""

    def __init__(self, times: int, answer=None):
        self.left = times
        self.calls = 0
        self.answer = [] if answer is None else answer

    def __call__(self, *args, **kwargs):
        self.calls += 1
        if self.left > 0:
            self.left -= 1
            raise OSError("tables re-syncing")
        return self.answer


def test_a_table_read_that_fails_for_under_35_s_costs_nothing_one_that_keeps_failing_stops_the_cycle(
    monkeypatch, failures_seen
):
    slept = []
    monkeypatch.setattr(store_calls.time, "sleep", slept.append)
    monkeypatch.setenv("PUBLISH_READ_RETRY_S", "5,10,20")

    with failures.run("cycle-current", long=True) as run:
        assert store_calls.read_tables("events/all", Flaky(3, ["rows"])) == ["rows"]
    assert slept == [5.0, 10.0, 20.0] and sum(slept) == 35
    assert not run.failed

    slept.clear()
    read = Flaky(4)
    with pytest.raises(OSError, match="re-syncing"):
        with failures.run("cycle-current", long=True):
            store_calls.read_tables("events/all", read)
    assert read.calls == 4 and slept == [5.0, 10.0, 20.0]
    assert ("cycle-current", "fail", "read-failed", "events/all") in failures_seen

    # In a publish: nothing is written when the read keeps failing.
    monkeypatch.setenv("PUBLISH_READ_RETRY_S", "0,0,0")
    published = []
    monkeypatch.setattr(storage, "read_manifest", lambda: Manifest())
    monkeypatch.setattr(storage, "get_events_db", Flaky(99))
    monkeypatch.setattr(storage, "_publish", lambda plan, mutate=None: published.append(plan))
    objs = (Year(year=constants.CURR_YEAR), {}, {}, {}, {}, {})
    with pytest.raises(OSError):
        with failures.run("cycle-current", long=True):
            storage.write_objs(objs, None, [Team(team=254, name="x")])
    assert published == []


def test_a_publish_without_the_teams_list_is_an_error(monkeypatch):
    published = []
    monkeypatch.setattr(storage, "read_manifest", lambda: Manifest())
    monkeypatch.setattr(storage, "_publish", lambda plan, mutate=None: published.append(plan))
    objs = (Year(year=constants.CURR_YEAR), {}, {}, {}, {}, {})
    with pytest.raises(ValueError, match="teams list"):
        storage.write_objs(objs, None, None)
    with pytest.raises(TypeError):
        storage.write_objs(objs)  # the teams list has no default
    assert published == []


def test_a_partial_seed_read_fails_the_cycle(monkeypatch, failures_seen):
    """F1.7: one prior season's team years that cannot be read stop the
    cycle before EPA runs; the seasons read before it are not used."""
    year = 2026
    epa_runs = []

    def team_years(year=None, **kw):
        if year == 2024:
            raise OSError("parquet/2024 unreadable")
        return [SimpleNamespace(team=254, year=year)]

    monkeypatch.setattr(data_main, "DISABLE_GCS", True)
    monkeypatch.setattr(data_main, "get_team_years_db", team_years)
    monkeypatch.setattr(data_main.tba_cache, "hydrate", lambda year=None: None)
    monkeypatch.setattr(data_main, "process_year_tba", lambda *a: ([], a[2]))
    monkeypatch.setattr(data_main, "process_year_epa", lambda objs, aty: epa_runs.append(aty))
    with pytest.raises(OSError, match="2024"):
        with failures.run("cycle-current", long=True):
            data_main.process_year(
                year, False, False, True, [Team(team=254, name="x")], create_objs(year), None
            )
    assert epa_runs == []
    assert (
        "cycle-current", "fail", "read-failed", "parquet/2024/team_years.parquet"
    ) in failures_seen
