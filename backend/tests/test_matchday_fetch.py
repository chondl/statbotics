"""The contained rehearsal's inputs copied into a local folder (`matchday.fetch`), on the
suite's fake buckets: the recording whole, production's past seasons' objects and its table
index, nothing written to either bucket, and the folder read back as `matchday.contained`
reads it."""
from datetime import date

import pytest

from matchday import contained, fetch, setup
from matchday.recording import Recording, manifest_of, write
from src.google.publish import Manifest
from tests.fake_gcs import FakeBucket

NO_STORE = {"cache_control": "no-store"}
PAST = {"parquet/2025/team_years.parquet": "v2/parquet/2025/team_years.parquet.aaaaaaaaaaaa"}
LATER = {"parquet/2026/matches.parquet": "v2/parquet/2026/matches.parquet.bbbbbbbbbbbb"}


def gcs(name):
    bucket = FakeBucket()
    bucket.name = name
    return bucket


def inputs_with_recording():
    bucket = gcs("inputs")
    answers = {"events/2026": (200, b"[]"), "teams/0": (200, b"[]"), "event/2026x/matches": (404, b"{}")}
    manifest = manifest_of(2026, "2026-12-21T21:52:51Z", "recorder", (120, 340), answers)
    write("gs://inputs/recordings/2026/", manifest, {p: b for p, (_, b) in answers.items()}, bucket=bucket)
    return bucket, answers


def production():
    bucket = gcs("production")
    manifest = Manifest(hist_epoch=2, trailing_year=None, blobs={**PAST, **LATER, "events/2026": "v2/events/2026.c"})
    bucket.put("manifest.json", manifest.to_json().encode(), **NO_STORE)
    for key in list(PAST.values()) + list(LATER.values()) + ["v2/events/2026.c", "snapshots/2026.pkl.zst"]:
        bucket.put(key, f"bytes of {key}".encode())
    for name in ("state/records/2025", "state/records/2026", "state/records_all_time_started"):
        bucket.put(name, f"bytes of {name}".encode(), **NO_STORE)
    return bucket


def test_fetch_copies_the_recording_and_past_seasons_read_only(tmp_path):
    inputs, answers = inputs_with_recording()
    prod = production()
    written_before = len(inputs.writes)
    got = fetch.fetch(date(2026, 3, 21), "gs://inputs/recordings/", inputs, prod, tmp_path)

    assert got == {"recording": 3, "production": 4}
    rec = Recording.open(f"{tmp_path}/recording/")
    assert {p: rec.answer(p) for p in rec.paths()} == answers
    files = {p.relative_to(tmp_path / "production").as_posix() for p in (tmp_path / "production").rglob("*")
             if p.is_file()}
    assert files == set(PAST.values()) | {"state/records/2025", "state/records_all_time_started", "manifest.json"}
    for name in files:
        assert (tmp_path / "production" / name).read_bytes() == prod.objects[name]
    assert len(inputs.writes) == written_before and prod.writes == []  # read only

    # The folder is production's bucket as the contained rehearsal opens it: its copy list
    # is what the fetch took.
    (tmp_path / "store").mkdir()
    loaded = contained.load_production(tmp_path / "production", contained.ObjectFiles(tmp_path / "store"))
    assert setup.copy_list(loaded, setup.FIRST_SEASON, 2026) == setup.copy_list(prod, setup.FIRST_SEASON, 2026)


ARGS = ["--day", "2026-03-21", "--recordings", "gs://inputs/recordings/", "--production", "gs://production"]


def test_main_gives_google_the_project(monkeypatch, tmp_path):
    """Google's client is given the project named: it is not guessed from the environment."""
    from google.cloud import storage

    seen = []

    class Asked(Exception):
        pass

    def client(*args, **kwargs):
        seen.append((args, kwargs))
        raise Asked()

    monkeypatch.setattr(storage, "Client", client)
    with pytest.raises(Asked):
        fetch.main(ARGS + ["--project", "a-project", "--into", str(tmp_path)])
    assert seen == [((), {"project": "a-project"})]


def test_main_without_a_project_stops_naming_it(capsys):
    with pytest.raises(SystemExit) as stopped:
        fetch.main(ARGS)
    assert stopped.value.code != 0
    assert "--project" in capsys.readouterr().err
