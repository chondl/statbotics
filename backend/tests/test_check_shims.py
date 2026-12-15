"""check_shims.py (F8.1, F8.3): the read of every season that licenses the
removal of the change-over shims. Against the fake bucket; the script reads
nothing else."""

import gzip
import importlib.util
import io
import json
import zlib
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

from tests.fake_gcs import FakeBucket

_spec = importlib.util.spec_from_file_location(
    "check_shims", Path(__file__).parents[1] / "scripts" / "check_shims.py"
)
assert _spec is not None and _spec.loader is not None
check_shims = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(check_shims)

ZSTD = b"\x28\xb5\x2f\xfd"


def z(data):
    return zlib.compress(json.dumps(data).encode())


def table(columns):
    out = io.BytesIO()
    pq.write_table(pa.table({c: [1] for c in columns}), out)
    return out.getvalue()


def event_file(key, *, display_name=True, alliances=True, pre_elim=True):
    match = {"key": f"{key}_qm1"}
    if display_name:
        match["display_name"] = "Qual 1"
    stats = {"start": 1.0}
    if pre_elim:
        stats["pre_elim"] = 2.0
    body = {
        "event": {"key": key},
        "matches": [match],
        "team_events": [{"team": 254, "epa": {"stats": stats}}],
    }
    if alliances:
        body["alliances"] = None
    return z(body)


def season(bucket, blobs, year, *, live, event_kwargs=None, columns=("team", "ca_half")):
    """One season: its events list, one event file and its three tables."""
    key = f"{year}casj"
    events = z({"events": [{"key": key}]})
    event = event_file(key, **(event_kwargs or {}))
    if live:
        bucket.put(f"v2/events/{year}.a", events)
        bucket.put(f"v2/event/{key}.b", event)
        blobs[f"events/{year}"] = f"v2/events/{year}.a"
        blobs[f"event/{key}"] = f"v2/event/{key}.b"
        bucket.put(f"state/snapshot.{year}", ZSTD + b"pickle")
    else:
        bucket.put(f"hist/2/events/{year}", events)
        bucket.put(f"hist/2/event/{key}", event)
    for name in ("team_years", "events", "teams"):
        bucket.put(f"v2/parquet/{year}/{name}.parquet.c", table(columns))
        blobs[f"parquet/{year}/{name}.parquet"] = f"v2/parquet/{year}/{name}.parquet.c"


def manifest(bucket, blobs):
    body = {"schema": 1, "cycle": "", "hist_epoch": 2, "hist_epochs": {}, "blobs": blobs}
    bucket.put("manifest.json", gzip.compress(json.dumps(body).encode()))


def test_a_season_missing_a_field_is_named_all_present_prints_ok(capsys):
    bucket = FakeBucket()
    blobs = {}
    season(bucket, blobs, 2027, live=True)
    season(bucket, blobs, 2025, live=False)
    manifest(bucket, blobs)
    assert check_shims.check(bucket) == 0
    out = capsys.readouterr().out.splitlines()
    assert out == ["2025: ok", "2027: ok", "check-shims: ok"]

    bucket = FakeBucket()
    blobs = {}
    season(bucket, blobs, 2027, live=True, event_kwargs={"alliances": False})
    season(bucket, blobs, 2025, live=False, event_kwargs={"display_name": False})
    season(bucket, blobs, 2024, live=False, event_kwargs={"pre_elim": False}, columns=("team",))
    season(bucket, blobs, 2023, live=False)
    manifest(bucket, blobs)
    bucket.put("state/snapshot.2027", b"\x78legacy-json")
    assert check_shims.check(bucket) == 1
    out = capsys.readouterr().out.splitlines()
    assert out == [
        "2023: ok",
        "2024: event files without pre_elim: 2024casj; tables without ca_half: "
        "events, team_years, teams",
        "2025: event files without display_name: 2025casj",
        "2027: event files without alliances: 2027casj; snapshot not in the current format",
        "check-shims: 3 seasons to reprocess: 2024, 2025, 2027",
    ]


def test_an_event_file_the_index_cannot_resolve_is_named(capsys):
    bucket = FakeBucket()
    blobs = {}
    season(bucket, blobs, 2025, live=False)
    manifest(bucket, blobs)
    del bucket.objects["hist/2/event/2025casj"]
    assert check_shims.check(bucket) == 1
    assert capsys.readouterr().out.splitlines() == [
        "2025: event files missing: 2025casj",
        "check-shims: 1 seasons to reprocess: 2025",
    ]
