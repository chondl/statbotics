"""The recorded slice run once a test run under each value of ``SEASON_WIDE_FIELDS`` (the
season-file plan's shared contract, "Suite cost"): the watcher through the busiest stretch
of the recorded Saturday with the stand-in's corrections on, and at every cycle the tick's
whole-season publish of the same answers. The slice equality, the volume, joined-values,
part-row and base-bytes tests read the run instead of running the slice again.

Use: request ``slice_embedded`` or ``slice_left_out`` (function-scoped, so the first test
that asks runs the slice inside its own fakes), or ``slice_run`` and call it with the value.
Import the fixtures into a test module (``from tests.season_file_fixture import
slice_embedded  # noqa: F401``). A run is kept for the rest of the session in plain data
and pickled season objects, so no test can change what another reads.

The run happens inside the asking test, in a ``monkeypatch.context()`` of its own with its
own buckets, row store and failure record, all put back after it: the asking test starts
from its own fakes, unchanged. The setting is set as every reader reads it, the module
attribute ``src.settings.SEASON_WIDE_FIELDS`` (read at call time, never copied at import).
``embedded`` is what every writer does without the setting; under ``left_out`` the
attribute must exist (Unit 2 adds it), so a run before it does fails naming it, never runs
as ``embedded``.
"""

import pickle
import zlib
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any, Callable, Dict, List, Tuple

import pytest

from src import failures, settings
from src.data.utils import objs_type
from src.db.models import Team
from src.google import site_store
from tests.watcher_harness import SEASON, Slice, with_corrections

SETTING_VALUES = ("embedded", "left_out")
CYCLES = 4
CYCLE_GAP_S = 600


@dataclass
class Cycle:
    """One cycle of the run and the tick's publish of the same answers."""

    at: datetime
    scores_seen: int
    # What the watcher published (``Slice.published``): row key -> hash, file -> digest
    # (``matchday.reference.prepared``: every file the index names, fixed-name file and live
    # copy).
    watcher_rows: Dict[str, str]
    watcher_files: Dict[str, str]
    # The tick's whole-season publish of the same answers (``Slice.tick_publish``).
    tick_rows: Dict[str, str]
    tick_files: Dict[str, str]
    # Each file the watcher's index names (the tables left out), inflated: logical path -> JSON
    # bytes as written.
    watcher_bodies: Dict[str, bytes]
    # What the cycle wrote, from the watcher's own counters.
    rows_upserted: int
    files_written: int
    class_a: int
    # Files the cycle's render built (compressed), whether or not their content changed: every
    # file ``Files.changed`` was handed.
    files_built: int
    # The watcher's season objects and published teams after the cycle, pickled.
    season_pickle: bytes = field(repr=False)

    def season(self) -> Tuple[objs_type, List[Team]]:
        """A fresh copy of the cycle's season objects and teams, for the caller alone."""
        return pickle.loads(self.season_pickle)


@dataclass
class SliceRun:
    value: str
    cycles: List[Cycle]
    # Every failure-record observation the run made (``failures.OBSERVED``'s form).
    failures: List[Tuple[str, str, str, str]]


_RUNS: Dict[str, SliceRun] = {}


def _run(value: str, monkeypatch: Any, tmp_path_factory: Any) -> SliceRun:
    from src.google import state_objects
    from src.row_store import rows as row_store_rows
    from src.tba import cache as tba_cache
    from tests.fake_row_store import FakeRowStore

    seen: List[Tuple[str, str, str, str]] = []
    with monkeypatch.context() as mp:
        # `embedded` is what every writer does without the setting, so it is set whether or
        # not the attribute exists yet; `left_out` needs it.
        mp.setattr(settings, "SEASON_WIDE_FIELDS", value, raising=value != "embedded")
        mp.setattr(failures, "OBSERVED", seen)
        mp.setattr(site_store, "FAKE", site_store.FakeMirror())
        mp.setattr(site_store, "PRIVATE_FAKE", site_store.FakeMirror())
        mp.setattr(site_store, "last_index_entries", None)
        failures.reset_for_tests()
        row_store = FakeRowStore("row-store-token-for-tests")  # the token Slice sends
        sl = Slice(mp, tmp_path_factory.mktemp(f"slice-{value}"), row_store, dist=with_corrections())
        start, _ = sl.day_window()
        sl.at(start + timedelta(hours=3))
        w = sl.watcher()
        cycles: List[Cycle] = []
        built = [0]
        handed = w.files.changed

        def counted(out: Any) -> Any:
            built[0] += len(out.files)
            return handed(out)

        w.files.changed = counted
        with sl.running(w):
            w.rebuild()
            for _ in range(CYCLES):
                rows0, files0, class_a0 = w.rows.upserted, w.files.files_written, w.files.class_a
                built[0] = 0
                figures = w.cycle()
                w.drain()
                watcher_rows, watcher_files = sl.published()
                bodies = _bodies(sl)
                cycle_at = sl.now
                counts = (w.rows.upserted - rows0, w.files.files_written - files0, w.files.class_a - class_a0)
                season = pickle.dumps((w.objs[SEASON], w.teams), protocol=5)
                tick_rows, tick_files = sl.tick_publish(w.answers, w.past)
                cycles.append(Cycle(
                    at=cycle_at, scores_seen=figures["scores_seen"],
                    watcher_rows=watcher_rows, watcher_files=watcher_files,
                    tick_rows=tick_rows, tick_files=tick_files, watcher_bodies=bodies,
                    rows_upserted=counts[0], files_written=counts[1], class_a=counts[2],
                    files_built=built[0], season_pickle=season,
                ))
                sl.move(CYCLE_GAP_S)
    # What the run left in process-wide state, cleared as the suite clears it between tests.
    failures.reset_for_tests()
    state_objects.reset_for_tests()
    row_store_rows.reset_for_tests()
    tba_cache.reset_state()
    return SliceRun(value=value, cycles=cycles, failures=seen)


def _bodies(sl: Slice) -> Dict[str, bytes]:
    from src.google.publish import Manifest
    from src.watcher import files as files_mod, store

    got = store.read(files_mod.manifest_key(sl.season))
    assert got is not None, "the watcher published no index"
    manifest = Manifest.from_json(got.body)
    out: Dict[str, bytes] = {}
    for logical, key in manifest.blobs.items():
        if logical.startswith("parquet/"):
            continue
        data = site_store.FAKE.get(site_store.r2_key(key))
        assert data is not None, f"the index names {key}, which the bucket does not hold"
        out[logical] = zlib.decompress(data)
    return out


def slice_run_for(value: str, monkeypatch: Any, tmp_path_factory: Any) -> SliceRun:
    if value not in SETTING_VALUES:
        raise ValueError(f"SEASON_WIDE_FIELDS has no value {value!r}")
    if value not in _RUNS:
        _RUNS[value] = _run(value, monkeypatch, tmp_path_factory)
    return _RUNS[value]


@pytest.fixture
def slice_run(monkeypatch: Any, tmp_path_factory: Any) -> Callable[[str], SliceRun]:
    """``slice_run(value)``: the session's run under ``value``, made on first use."""
    return lambda value: slice_run_for(value, monkeypatch, tmp_path_factory)


@pytest.fixture
def slice_embedded(monkeypatch: Any, tmp_path_factory: Any) -> SliceRun:
    return slice_run_for("embedded", monkeypatch, tmp_path_factory)


@pytest.fixture
def slice_left_out(monkeypatch: Any, tmp_path_factory: Any) -> SliceRun:
    return slice_run_for("left_out", monkeypatch, tmp_path_factory)
