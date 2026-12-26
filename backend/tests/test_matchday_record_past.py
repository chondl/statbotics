"""The past-season recorder (`matchday.record_past`): a recording of a past season made from
production's TBA cache archive `tba-cache/{season}.tar.gz`, in exactly the recording's form,
with nothing invented; the paths a past-season run's ingest asks and the archive lacks printed,
never filled in; written only to the rehearsal bucket's `recordings/{season}/`. On the suite's
fake buckets only."""
import io
import json
import pickle
import tarfile
from datetime import datetime, timezone

import pytest

from matchday import record_past
from matchday.recording import Recording, sha256
from tests import past_archive
from tests.fake_gcs import FakeBucket

PRODUCTION = "statbotics-staging-site"
REHEARSAL = "statbotics-matchday"
INPUTS = "statbotics-matchday-inputs"
ARCHIVE = "tba-cache/2025.tar.gz"
WRITTEN_AT = datetime(2026, 12, 20, 9, 30, 5, tzinfo=timezone.utc)
INTO = "gs://statbotics-matchday/recordings/2025/"


def bucket(name):
    b = FakeBucket()
    b.name = name
    return b


def production_with(raw):
    b = bucket(PRODUCTION)
    b.put(ARCHIVE, raw)
    b.created[ARCHIVE] = WRITTEN_AT
    return b


def test_the_archive_becomes_a_recording_with_each_answer_as_the_cache_holds_it(tmp_path):
    held = past_archive.answers()
    raw = past_archive.pack(tmp_path / "cache", held)
    got = record_past.convert(raw, 2025, "2026-12-20T09:30:05Z", "rec")
    m = got.manifest
    assert (m.season, m.fetched_at, m.recorder) == (2025, "2026-12-20T09:30:05Z", "rec")
    # The archive holds no answer time: none is invented (the stand-in draws every wait from
    # the main recording's measured times).
    assert m.answer_ms == ()
    assert set(m.paths) == set(held)
    for path, data in held.items():
        # The cache keeps only TBA's 200 answers, parsed: the status is 200 and the body the
        # parsed answer written again, equal as JSON.
        assert m.paths[path].status == 200
        assert json.loads(got.bodies[path]) == data
        assert m.paths[path].sha256 == sha256(got.bodies[path])
    assert got.lacking == []
    assert got.validated == (past_archive.LAST_VALIDATED, past_archive.LAST_VALIDATED)


def test_paths_the_ingest_asks_and_the_archive_lacks_are_listed_not_filled(tmp_path):
    held = past_archive.answers()
    gone = ["event/2025bbb/alliances", "district/2025xx/teams"]
    raw = past_archive.pack(tmp_path / "cache", held, leave_out=gone)
    got = record_past.convert(raw, 2025, "2026-12-20T09:30:05Z", "rec")
    assert got.lacking == sorted(gone)
    assert not set(gone) & set(got.manifest.paths)


def test_without_the_events_list_the_event_paths_cannot_be_named(tmp_path):
    raw = past_archive.pack(tmp_path / "cache", past_archive.answers(), leave_out=["events/2025"])
    assert "events/2025" in record_past.convert(raw, 2025, "2026-12-20T09:30:05Z", "rec").lacking


def tar_of(members):
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tar:
        for name, data in members.items():
            info = tarfile.TarInfo(name)
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
    return buf.getvalue()


def test_a_path_of_another_season_in_the_archive_is_refused():
    raw = tar_of({"events/2024/data.p": pickle.dumps([]), "manifest.json": b"{}"})
    with pytest.raises(record_past.Unreadable, match="events/2024 is not a path of 2025"):
        record_past.convert(raw, 2025, "2026-12-20T09:30:05Z", "rec")


def test_a_pickle_naming_any_class_is_refused_unread():
    # The cache pickles parsed JSON: lists, dicts, text, numbers. Anything that names a class
    # is not one of its answers, and unpickling it could run code.
    raw = tar_of({"events/2025/data.p": pickle.dumps(WRITTEN_AT), "manifest.json": b"{}"})
    with pytest.raises(record_past.Unreadable, match="events/2025"):
        record_past.convert(raw, 2025, "2026-12-20T09:30:05Z", "rec")


def test_the_archive_is_read_by_generation_and_dated_by_it(tmp_path):
    raw = past_archive.pack(tmp_path / "cache", past_archive.answers())
    prod = production_with(raw)
    got_raw, generation, written = record_past.read_archive(prod, 2025)
    assert got_raw == raw and written == WRITTEN_AT
    assert prod.downloads == [(ARCHIVE, generation)]


def test_main_writes_the_recording_to_the_rehearsal_bucket_and_prints_what_it_lacks(tmp_path, capsys, monkeypatch):
    monkeypatch.setenv("RELEASE_COMMIT", "f" * 40)
    raw = past_archive.pack(tmp_path / "cache", past_archive.answers(), leave_out=["event/2025bbb/alliances"])
    prod, rehearsal = production_with(raw), bucket(REHEARSAL)
    opened = {PRODUCTION: prod, REHEARSAL: rehearsal}
    code = record_past.main(["--season", "2025", "--production", PRODUCTION, "--into", INTO, "--project", "p"],
                            open_bucket=lambda name, project: opened[name])
    assert code == 0
    rec = Recording.open(INTO, bucket=rehearsal)
    m = rec.manifest
    assert m.season == 2025 and m.fetched_at == "2026-12-20T09:30:05Z"
    generation = prod.generation_of(ARCHIVE)
    assert m.recorder == f"{'f' * 12} from gs://{PRODUCTION}/{ARCHIVE}#{generation}"
    assert "event/2025bbb/alliances" not in rec.paths()
    out = capsys.readouterr().out
    assert "record-past: lacking event/2025bbb/alliances" in out
    assert "record-past: 1 path the ingest asks is not in the archive" in out
    assert f"into {INTO}" in out
    # Nothing written to production's bucket.
    assert prod.uploads == []


@pytest.mark.parametrize("into", [
    "gs://statbotics-matchday-inputs/recordings/2025/",  # the inputs bucket: read-only for this
    "gs://statbotics-matchday-inputs/runs/x/",
    "gs://statbotics-staging-site/recordings/2025/",  # production's
    "gs://statbotics-matchday/recordings/2024/",  # another season's place
    "gs://statbotics-matchday/other/2025/",
    "/tmp/recording/",
])
def test_main_refuses_every_destination_but_the_rehearsal_bucket_s_recordings(into, monkeypatch):
    monkeypatch.setenv("RELEASE_COMMIT", "f" * 40)

    def never(name, project):
        raise AssertionError("no bucket is opened for a refused destination")

    with pytest.raises(record_past.Refused, match="writes only to gs://statbotics-matchday/recordings/2025/"):
        record_past.main(["--season", "2025", "--production", PRODUCTION, "--into", into, "--project", "p"],
                         open_bucket=never)


def test_the_destination_is_never_the_inputs_bucket():
    assert not record_past.destination(2025).startswith(f"gs://{INPUTS}/")
    assert record_past.destination(2025) == INTO


def test_main_refuses_a_rehearsal_bucket_as_production(monkeypatch):
    monkeypatch.setenv("RELEASE_COMMIT", "f" * 40)
    with pytest.raises(record_past.Refused, match="not a bucket to read the archive from"):
        record_past.main(["--season", "2025", "--production", REHEARSAL, "--into", INTO, "--project", "p"],
                         open_bucket=lambda name, project: None)
