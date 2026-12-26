"""The starting data and the empty state (the match-day rehearsal's design, "The starting data
and the empty state"): `empty` deletes only in the three rehearsal buckets and refuses any
other, production's above all; `copy` takes past seasons alone; buckets left by an earlier
run equal a first setup's after `empty` and `copy`. On the suite's fake buckets only."""
import json

import pytest

from matchday import setup
from src.google import site_store
from src.google.publish import Manifest
from tests.fake_gcs import FakeBucket

NO_STORE = {"cache_control": "no-store"}

# Production's names (the rig's Makefile and ship.env) and the inputs bucket, which the
# rehearsal never empties.
PRODUCTION = ("statbotics-staging-site", "statbotics-site", "statbotics-private")
INPUTS = "statbotics-matchday-inputs"
REHEARSAL, SITE, PRIVATE = "statbotics-matchday", "statbotics-matchday-site", "statbotics-matchday-private"

PAST_TABLES = {
    "parquet/2024/team_years.parquet": "v2/parquet/2024/team_years.parquet.aaaaaaaaaaaa",
    "parquet/2024/matches.parquet": "v2/parquet/2024/matches.parquet.bbbbbbbbbbbb",
    "parquet/2025/team_years.parquet": "v2/parquet/2025/team_years.parquet.cccccccccccc",
    "parquet/2025/matches.parquet": "v2/parquet/2025/matches.parquet.dddddddddddd",
}
LATER_TABLES = {
    "parquet/2026/matches.parquet": "v2/parquet/2026/matches.parquet.eeeeeeeeeeee",
    "parquet/2027/teams.parquet": "v2/parquet/2027/teams.parquet.ffffffffffff",
}
EXPECTED_COPY = sorted(
    list(PAST_TABLES.values()) + ["state/records/2024", "state/records/2025", "state/records_all_time_started"]
)


def gcs(name):
    bucket = FakeBucket()
    bucket.name = name
    return bucket


def r2(name):
    mirror = site_store.FakeMirror()
    mirror.bucket = name
    return mirror


def production_bucket(name=PRODUCTION[0]):
    """Production's bucket as a 2026 cycle finds it in season 2027: past seasons' tables,
    the trailing and current seasons' tables, prepared files, snapshots, the TBA cache,
    the row store's records, the records' summaries and marker."""
    bucket = gcs(name)
    manifest = Manifest(
        hist_epoch=2,
        cycle="2027-01-05T16:00:00Z",
        trailing_year=2026,
        hist_epochs={"2024": 3},
        chain_pending=True,
        blobs={**PAST_TABLES, **LATER_TABLES, "events/2027": "v2/events/2027.111111111111"},
    )
    bucket.put("manifest.json", manifest.to_json().encode(), **NO_STORE)
    for logical, key in {**PAST_TABLES, **LATER_TABLES}.items():
        bucket.put(key, f"table {logical}".encode())
    for name, data in {
        "v2/events/2027.111111111111": b"events",
        "hist/2/team/254/2024": b"hist",
        "snapshots/2026.pkl.zst": b"snapshot 2026",
        "snapshots/2027.pkl.zst": b"snapshot 2027",
    }.items():
        bucket.put(name, data)
    for name in (
        "state/records/2023",  # before the first season copied
        "state/records/2024",
        "state/records/2025",
        "state/records/2026",
        "state/records/2027",
        "state/records_all_time_started",
        "state/row_store/main/2025/matches.json",
        "state/row_store/main/owed.json",
        "state/blob_collection",
        "tba-cache/2026.tar.gz",
    ):
        bucket.put(name, f"production {name}".encode(), **NO_STORE)
    return bucket


def first_setup_buckets():
    return setup.Buckets(rehearsal=gcs(REHEARSAL), site=r2(SITE), private=r2(PRIVATE))


def left_by_an_earlier_run():
    """The rehearsal buckets as a run leaves them: its snapshot, its 2026 tables, the row
    store's last-sent records and ledger, a TBA cache archive, its manifest, a past season's
    table it rewrote, prepared files and the live copy record in the site bucket, failure
    records and evidence in the private bucket."""
    buckets = first_setup_buckets()
    run = buckets.rehearsal
    for name, data in {
        "snapshots/2026.pkl.zst": b"run snapshot",
        "v2/parquet/2026/matches.parquet.999999999999": b"run 2026 table",
        "v2/events/2026.888888888888": b"run events",
        # A past season's table that differs from production's: copied again.
        "v2/parquet/2025/matches.parquet.dddddddddddd": b"rewritten",
        # A past season's table copied at the first run and unchanged since: kept.
        "v2/parquet/2024/matches.parquet.bbbbbbbbbbbb": b"table parquet/2024/matches.parquet",
    }.items():
        run.put(name, data)
    for name in (
        "manifest.json",
        "state/row_store/main/2026/matches.json",
        "state/row_store/main/owed.json",
        "state/blob_collection",
        "state/records/2026",
        "tba-cache/2026.tar.gz",
    ):
        run.put(name, f"run {name}".encode(), **NO_STORE)
    buckets.site.put("v2/events/2026.888888888888.bin", b"events", "public")
    buckets.site.put("live/_record.bin", b"record", "no-store")
    buckets.site.put("manifest.bin", b"index", "public")
    buckets.private.put("failures/tick.json", b"{}", "no-store")
    buckets.private.put("evidence/tba/2026-03-21/event.abc.json", b"{}", "no-store")
    return buckets


def setup_once(production, buckets):
    keep = setup.copy_list(production, 2024, 2026)
    setup.empty(buckets, keep)
    return setup.copy(production, buckets.rehearsal)


@pytest.fixture(autouse=True)
def _season(monkeypatch):
    # The rehearsal's season: CURRENT_SEASON=2026 makes constants.CURR_YEAR 2026.
    from src import constants

    monkeypatch.setattr(constants, "CURR_YEAR", 2026)
    monkeypatch.setattr(setup, "FIRST_SEASON", 2024)


def test_names_are_read_from_matchday_env_and_are_no_production_bucket():
    # Read from the file inside backend/, which the image holds, never a copy.
    assert setup.NAMES == {"rehearsal": REHEARSAL, "site": SITE, "private": PRIVATE}
    assert not set(setup.NAMES.values()) & set(PRODUCTION + (INPUTS,))


def test_copy_list_is_past_seasons_tables_summaries_and_marker():
    assert setup.copy_list(production_bucket(), 2024, 2026) == EXPECTED_COPY


def test_empty_deletes_all_but_the_copy_list():
    buckets = left_by_an_earlier_run()
    keep = setup.copy_list(production_bucket(), 2024, 2026)
    setup.empty(buckets, keep)
    assert sorted(buckets.rehearsal.objects) == [
        "v2/parquet/2024/matches.parquet.bbbbbbbbbbbb",
        "v2/parquet/2025/matches.parquet.dddddddddddd",
    ]
    assert buckets.site.objects == {} and buckets.private.objects == {}


@pytest.mark.parametrize("google_only", [False, True])
def test_empty_keeps_the_past_season_recordings_in_the_rehearsal_bucket(google_only):
    """A past season's recording (`matchday.record_past`) lives in the rehearsal bucket's
    `recordings/`, which the stand-in reads at every run: the setup's emptying, the start's and
    the reference's alike, keeps it, and nothing else outside the copy list."""
    from matchday import record_past

    buckets = left_by_an_earlier_run()
    recording = ["recordings/2025/manifest.json", "recordings/2025/events/2025.json",
                 "recordings/2025/event/2025aaa/matches.json"]
    for name in recording:
        buckets.rehearsal.put(name, b"{}")
    buckets.rehearsal.put("recordingsX/2025/manifest.json", b"{}")  # not under the prefix
    assert record_past.destination(2025) == f"gs://{REHEARSAL}/{setup.RECORDINGS}2025/"
    setup.empty(buckets, [], google_only=google_only)
    assert sorted(buckets.rehearsal.objects) == sorted(recording)


def test_empty_deletes_the_google_buckets_objects_in_parallel():
    """Google deletes one object per request; deleted one after another, a whole day's run
    left more than the job's hour of deletes (Wed 2026-12-23). Each delete here waits at a
    barrier for a second delete in flight, so deletes sent one after another break it."""
    import threading

    barrier = threading.Barrier(2, timeout=10)
    deleted = []

    class Blob:
        def __init__(self, name):
            self.name = name

        def delete(self):
            barrier.wait()
            deleted.append(self.name)

    class Bucket:
        name = REHEARSAL

        def list_blobs(self):
            return [Blob(f"v2/events/2026.{i:012d}") for i in range(4)]

    buckets = setup.Buckets(rehearsal=Bucket(), site=r2(SITE), private=r2(PRIVATE))
    setup.empty(buckets, [])
    assert sorted(deleted) == [f"v2/events/2026.{i:012d}" for i in range(4)]


def test_empty_deletes_the_r2_buckets_objects_in_small_batches_in_parallel():
    """R2 answered a 1,000-key delete in over 20 s, the client's read time-out, five tries
    running, so the setup failed twice on Fri 2026-12-25, while 100-key deletes took about
    4 s each and 16 in parallel emptied 62,433 keys in 24 s. Each delete here waits at a
    barrier for a second in flight, and none names more than `R2_DELETE_BATCH` keys."""
    import threading

    barrier = threading.Barrier(2, timeout=10)
    batches = []
    site = r2(SITE)
    for i in range(setup.R2_DELETE_BATCH * 2 + 1):
        site.put(f"v2/team/{i}.bin", b"x", "no-store")
    original = site.delete

    def delete(keys):
        assert len(keys) <= setup.R2_DELETE_BATCH
        if len(keys) == setup.R2_DELETE_BATCH:
            barrier.wait()
        batches.append(len(keys))
        original(keys)

    site.delete = delete

    class Bucket:
        name = REHEARSAL

        def list_blobs(self):
            return []

    setup.empty(setup.Buckets(rehearsal=Bucket(), site=site, private=r2(PRIVATE)), [])
    assert sorted(batches) == [1, setup.R2_DELETE_BATCH, setup.R2_DELETE_BATCH] and site.objects == {}


def test_a_watcher_run_keeps_every_key_of_the_past_seasons_copy():
    """Everything the reprocess job's copy writes for the watcher (`src.watcher.seed_copy`:
    the team years, the past events, the teams with a team event, the record summaries, the
    All time marker, the previous season's home figures) survives a watcher run's empty
    start; the watcher's own state does not."""
    from src.watcher import past, seed_copy

    copy = [seed_copy.PAST_KEY, seed_copy.PAST_EVENTS_KEY, seed_copy.TEAM_EVENT_TEAMS_KEY,
            seed_copy.seed_key(2024), seed_copy.records_key(2024), seed_copy.ALL_TIME_STARTED_KEY,
            seed_copy.PREV_SEASON_KEY, seed_copy.INDEX_HEADER_KEY]
    assert past.KEY in copy
    own = ["watcher/2026/saved_point.pkl.zst", "watcher/manifest.json", "watcher/parquet/2026/matches.parquet",
           "state/row_store/main/owed.json"]
    buckets = left_by_an_earlier_run()
    for key in copy + own:
        buckets.private.put(key, b"x", "no-store")
    setup.empty(buckets, [], setup.watcher_kept(2026))
    assert sorted(buckets.private.objects) == sorted(copy)


def wrong_names():
    """Each place given each name but its own: production's buckets, the inputs bucket,
    another place's rehearsal bucket, no name."""
    for place in ("rehearsal", "site", "private"):
        for name in PRODUCTION + (INPUTS,) + tuple(setup.NAMES.values()) + ("",):
            if name != setup.NAMES[place]:
                yield place, name


@pytest.mark.parametrize("place,name", list(wrong_names()))
def test_empty_refuses_other_buckets(place, name):
    buckets = left_by_an_earlier_run()
    getattr(buckets, place).name = name  # a google bucket's name
    getattr(buckets, place).bucket = name  # an R2 mirror's name
    before = {p: dict(getattr(buckets, p).objects) for p in ("rehearsal", "site", "private")}
    with pytest.raises(setup.Refused) as refused:
        setup.empty(buckets, [])
    message = str(refused.value)
    assert repr(name) in message and repr(setup.NAMES[place]) in message and "matchday.env" in message
    # Refused before anything was deleted, in any of the three.
    assert {p: dict(getattr(buckets, p).objects) for p in ("rehearsal", "site", "private")} == before


def test_empty_never_empties_production():
    """Production's three buckets passed as the rehearsal's: refused, each kept whole."""
    buckets = setup.Buckets(rehearsal=production_bucket(), site=r2(PRODUCTION[1]), private=r2(PRODUCTION[2]))
    buckets.site.put("manifest.bin", b"index", "public")
    buckets.private.put("failures/tick.json", b"{}", "no-store")
    held = (dict(buckets.rehearsal.objects), dict(buckets.site.objects), dict(buckets.private.objects))
    with pytest.raises(setup.Refused):
        setup.empty(buckets, [])
    assert (dict(buckets.rehearsal.objects), dict(buckets.site.objects), dict(buckets.private.objects)) == held


def test_copy_refuses_a_bucket_not_the_rehearsals():
    production = production_bucket()
    for into in (gcs(PRODUCTION[0]), gcs(INPUTS), gcs(SITE)):
        with pytest.raises(setup.Refused):
            setup.copy(production, into)
        assert into.objects == {}
    # Production's place named as a rehearsal bucket: refused, nothing written.
    rehearsal = gcs(REHEARSAL)
    with pytest.raises(setup.Refused):
        setup.copy(gcs(REHEARSAL), rehearsal)
    assert rehearsal.objects == {}


def test_copy_takes_past_seasons_only():
    production = production_bucket()
    buckets = first_setup_buckets()
    copied = setup_once(production, buckets)
    assert copied == EXPECTED_COPY
    assert sorted(buckets.rehearsal.objects) == sorted(EXPECTED_COPY + ["manifest.json"])
    for name in EXPECTED_COPY:
        assert buckets.rehearsal.objects[name] == production.objects[name]
    written = json.loads(buckets.rehearsal.objects["manifest.json"])
    assert written["blobs"] == PAST_TABLES
    assert written["trailing_year"] is None
    assert written["hist_epoch"] == 2
    assert written["hist_epochs"] == {} and written["chain_pending"] is False
    assert written["render_failed"] == [] and written["trailing_windows"] == {}
    # Nothing of 2026 or 2027, no snapshot, TBA cache, prepared file or row store record.
    assert not [n for n in buckets.rehearsal.objects if "2026" in n or "2027" in n]
    assert not [n for n in buckets.rehearsal.objects
                if n.startswith(("snapshots/", "tba-cache/", "hist/", "state/row_store/", "state/blob_collection"))]
    assert not [n for n in buckets.rehearsal.objects if n.startswith("v2/") and "/parquet/" not in n]
    assert buckets.site.objects == {} and buckets.private.objects == {}
    # A second copy copies nothing.
    assert setup.copy(production, buckets.rehearsal) == []


def test_copy_stops_on_a_table_production_lacks():
    production = production_bucket()
    del production.objects["v2/parquet/2025/matches.parquet.dddddddddddd"]
    rehearsal = gcs(REHEARSAL)
    with pytest.raises(setup.Missing, match="v2/parquet/2025/matches.parquet.dddddddddddd"):
        setup.copy(production, rehearsal)
    assert "manifest.json" not in rehearsal.objects


def test_second_setup_equals_the_first():
    production = production_bucket()
    first = first_setup_buckets()
    setup_once(production, first)
    again = left_by_an_earlier_run()
    copied = setup_once(production, again)
    # Only what differed was copied: the rewritten table and what the earlier run lacked.
    assert "v2/parquet/2024/matches.parquet.bbbbbbbbbbbb" not in copied
    assert "v2/parquet/2025/matches.parquet.dddddddddddd" in copied
    assert again.rehearsal.objects == first.rehearsal.objects
    assert again.site.objects == first.site.objects == {}
    assert again.private.objects == first.private.objects == {}


def test_job_refuses_a_name_on_its_command_line(monkeypatch):
    """The job's entry checks the names it is given before opening anything that deletes."""
    opened = []

    def open_buckets(production, rehearsal, site, private):
        opened.append((production, rehearsal, site, private))
        return production_bucket(production), setup.Buckets(rehearsal=gcs(rehearsal), site=r2(site), private=r2(private))

    monkeypatch.setattr(setup, "_open", open_buckets)
    args = ["--production", PRODUCTION[0], "--rehearsal", REHEARSAL, "--site", PRODUCTION[1], "--private", PRIVATE]
    with pytest.raises(setup.Refused, match="statbotics-site"):
        setup.main(args)
    assert opened == []
    args = ["--production", REHEARSAL, "--rehearsal", REHEARSAL, "--site", SITE, "--private", PRIVATE]
    with pytest.raises(setup.Refused):
        setup.main(args)
    assert opened == []


def test_job_empties_and_copies(monkeypatch, capsys):
    made = {}

    def open_buckets(production, rehearsal, site, private):
        made["production"] = production_bucket(production)
        made["buckets"] = left_by_an_earlier_run()
        return made["production"], made["buckets"]

    monkeypatch.setattr(setup, "_open", open_buckets)
    setup.main(["--production", PRODUCTION[0], "--rehearsal", REHEARSAL, "--site", SITE, "--private", PRIVATE])
    assert sorted(made["buckets"].rehearsal.objects) == sorted(EXPECTED_COPY + ["manifest.json"])
    out = capsys.readouterr().out
    assert "matchday-setup emptied statbotics-matchday=" in out
    assert "matchday-setup seasons=2024-2025 copied=" in out


def test_google_only_puts_back_the_morning_and_leaves_what_the_watcher_wrote(monkeypatch, capsys):
    """A watcher run's end, before its reference publish (`matchday.reference`): the Google
    bucket holds the past seasons' copy and the morning's index alone again, and both R2
    buckets keep every object the watcher wrote."""
    made = {}

    def open_buckets(production, rehearsal, site, private):
        made["production"] = production_bucket(production)
        made["buckets"] = left_by_an_earlier_run()
        made["site"] = dict(made["buckets"].site.objects)
        made["private"] = dict(made["buckets"].private.objects)
        return made["production"], made["buckets"]

    monkeypatch.setattr(setup, "_open", open_buckets)
    setup.main(["--production", PRODUCTION[0], "--rehearsal", REHEARSAL, "--site", SITE, "--private", PRIVATE,
                "--pipeline", "watcher-cloudflare", "--google-only"])
    buckets = made["buckets"]
    assert sorted(buckets.rehearsal.objects) == sorted(EXPECTED_COPY + ["manifest.json"])
    assert buckets.site.objects == made["site"] and buckets.private.objects == made["private"]
    assert "left as they are" in capsys.readouterr().out
