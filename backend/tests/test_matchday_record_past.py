"""The past-season recorder (`matchday.record_past`): a recording of a past season made from
production's TBA cache archive `tba-cache/{season}.tar.gz`, in exactly the recording's form,
with nothing invented; the paths a past-season run's ingest asks and the archive lacks asked of
TBA and kept with TBA's own status and bytes; written only to the rehearsal bucket's
`recordings/{season}/`. On the suite's fake buckets and a fake fetch only."""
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


def test_paths_the_archive_lacks_are_completed_with_tba_s_own_answers(tmp_path):
    # The tick asks TBA's team list of an event only where its filters need it, so production's
    # archive of 2025 lacks 217 events' `teams/simple` that a past-season run's ingest asks
    # (and 27 events' four paths): a recording that left them out stopped the run at the first.
    # Each is asked of TBA and kept with TBA's status and bytes, as the main recorder keeps them.
    held = past_archive.answers()
    gone = ["event/2025bbb/alliances", "district/2025xx/teams"]
    raw = past_archive.pack(tmp_path / "cache", held, leave_out=gone)
    got = record_past.convert(raw, 2025, "2026-12-20T09:30:05Z", "rec")
    answers = {"event/2025bbb/alliances": (200, b'[{"picks":["frc1"]}]', 40), "district/2025xx/teams": (404, b'{"Errors":[]}', 30)}
    asked = []

    def fetch(path):
        asked.append(path)
        return answers[path]

    done = record_past.complete(got, fetch, "2026-12-26T13:00:00Z")
    assert sorted(asked) == sorted(gone)
    assert done.lacking == [] and done.fetched == sorted(gone)
    for path, (status, body, _) in answers.items():
        assert done.manifest.paths[path].status == status
        assert done.bodies[path] == body
        assert done.manifest.paths[path].sha256 == sha256(body)
    # The archive's answers are kept as they were, the recording dated by the archive.
    for path in held:
        if path not in gone:
            assert done.bodies[path] == got.bodies[path]
    assert done.manifest.fetched_at == "2026-12-20T09:30:05Z"
    assert done.manifest.recorder == "rec; 2 paths from TBA at 2026-12-26T13:00:00Z"


def test_a_status_the_recording_does_not_keep_stops_the_completion(tmp_path):
    raw = past_archive.pack(tmp_path / "cache", past_archive.answers(), leave_out=["event/2025bbb/alliances"])
    got = record_past.convert(raw, 2025, "2026-12-20T09:30:05Z", "rec")
    with pytest.raises(record_past.Unrecordable, match="TBA answered 500 for event/2025bbb/alliances"):
        record_past.complete(got, lambda path: (500, b"", 10), "2026-12-26T13:00:00Z")


def test_main_writes_the_recording_to_the_rehearsal_bucket_completed_from_tba(tmp_path, capsys, monkeypatch):
    monkeypatch.setenv("RELEASE_COMMIT", "f" * 40)
    raw = past_archive.pack(tmp_path / "cache", past_archive.answers(), leave_out=["event/2025bbb/alliances"])
    prod, rehearsal = production_with(raw), bucket(REHEARSAL)
    opened = {PRODUCTION: prod, REHEARSAL: rehearsal}
    code = record_past.main(["--season", "2025", "--production", PRODUCTION, "--into", INTO, "--project", "p"],
                            open_bucket=lambda name, project: opened[name],
                            fetch=lambda path: (200, b"[]", 12), now=lambda: "2026-12-26T13:00:00Z")
    assert code == 0
    rec = Recording.open(INTO, bucket=rehearsal)
    m = rec.manifest
    assert m.season == 2025 and m.fetched_at == "2026-12-20T09:30:05Z"
    generation = prod.generation_of(ARCHIVE)
    assert m.recorder == f"{'f' * 12} from gs://{PRODUCTION}/{ARCHIVE}#{generation}; 1 paths from TBA at 2026-12-26T13:00:00Z"
    assert "event/2025bbb/alliances" in rec.paths()
    out = capsys.readouterr().out
    assert "record-past: from TBA event/2025bbb/alliances 200" in out
    assert "record-past: 1 path the ingest asks was not in the archive and was asked of TBA" in out
    assert f"into {INTO}" in out
    # Nothing written to production's bucket.
    assert prod.uploads == []


def test_main_without_tba_s_key_names_it_and_writes_nothing(tmp_path, monkeypatch):
    monkeypatch.setenv("RELEASE_COMMIT", "f" * 40)
    monkeypatch.delenv("TBA_AUTH_KEY", raising=False)
    raw = past_archive.pack(tmp_path / "cache", past_archive.answers(), leave_out=["event/2025bbb/alliances"])
    prod, rehearsal = production_with(raw), bucket(REHEARSAL)
    opened = {PRODUCTION: prod, REHEARSAL: rehearsal}
    with pytest.raises(record_past.Refused, match="TBA_AUTH_KEY is not set"):
        record_past.main(["--season", "2025", "--production", PRODUCTION, "--into", INTO, "--project", "p"],
                         open_bucket=lambda name, project: opened[name])
    assert rehearsal.uploads == [] and prod.uploads == []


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
