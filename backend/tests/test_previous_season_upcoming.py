"""Leftover 5.2: while the previous season is still live (its trailing window
is open), a previous-season event being played has its upcoming matches in
the four Upcoming files, whichever season's publish wrote them last. Made-up
dates and matches: the live data no longer shows a case after the window
closes.

Both writers of the Upcoming files (the current season's ``write_objs`` and
the trailing publish) build them from their own season's objects and the
other live season's published event files; a week with no event of the
other season being played reads none of them."""

import gzip
import json
import zlib
from copy import deepcopy

import pytest

import src.constants as constants
from src import failures
from src.data import trailing
from src.db.models import Event, Match, Team, Year
from src.google import storage
from src.google import trailing_publish as tp
from src.google.publish import MANIFEST_OBJECT, Manifest
from src.types.enums import CompLevel, EventStatus, EventType, MatchStatus
from tests.fake_gcs import FakeBucket

CURR = 2027
PREV = 2026
NOW = 1_796_000_000  # Mon 2026-11-30 00:53 UTC: the previous season's window is open
DAY = 24 * 3600
PATHS = [f"upcoming_matches.limit=20.metric={m}" for m in
         ("predicted_time", "max_epa", "sum_epa", "diff_epa")]


def match(key, event, year, predicted, red=50.0, blue=40.0,
          status=MatchStatus.UPCOMING):
    return Match(
        key=key, year=year, event=event, comp_level=CompLevel.QUAL, set_number=1,
        match_number=1, status=status, red_1=1, red_2=2, blue_1=3, blue_2=4,
        red_dq="", red_surrogate="", blue_dq="", blue_surrogate="",
        red_score=None, blue_score=None, time=predicted, predicted_time=predicted,
        epa_red_score_pred=red, epa_blue_score_pred=blue,
    )


def event(key, year, name, start, end, status, type_=EventType.OFFSEASON):
    return Event(
        key=key, year=year, name=name, status=status, week=9, time=0,
        type=type_, start_date=start, end_date=end,
    )


def prev_objs(played=True):
    """The previous season: an offseason event being played (two matches
    ahead) and one that ended weeks ago."""
    events = {
        f"{PREV}isios": event(f"{PREV}isios", PREV, "Israel Off Season",
                              "2026-11-30", "2026-12-01",
                              EventStatus.ONGOING if played else EventStatus.COMPLETED),
        f"{PREV}cc": event(f"{PREV}cc", PREV, "Chezy Champs", "2026-09-26",
                           "2026-09-27", EventStatus.COMPLETED),
    }
    matches = {}
    if played:
        for i, offset in ((1, 600), (2, 1800)):
            k = f"{PREV}isios_qm{i}"
            matches[k] = match(k, f"{PREV}isios", PREV, NOW + offset, red=60.0 + i)
    return (Year(year=PREV), {}, events, {}, matches, {})


def curr_objs():
    """The current season before its first event: nothing upcoming."""
    events = {
        f"{CURR}casj": event(f"{CURR}casj", CURR, "Silicon Valley", "2027-03-20",
                             "2027-03-22", EventStatus.UPCOMING, EventType.REGIONAL),
    }
    return (Year(year=CURR), {}, events, {}, {}, {})


@pytest.fixture
def bucket(monkeypatch):
    b = FakeBucket()
    monkeypatch.setattr(storage, "_bucket", lambda: b)
    b.put(MANIFEST_OBJECT, gzip.compress(Manifest().to_json().encode("utf-8")),
          cache_control=storage.MANIFEST_CACHE, content_encoding="gzip")
    monkeypatch.setattr(constants, "CURR_YEAR", CURR)
    monkeypatch.setattr(storage.time, "time", lambda: NOW)
    monkeypatch.setattr(storage, "get_events_db", lambda: [])
    monkeypatch.setattr(storage, "get_team_years_db", lambda: [])
    return b


def manifest(bucket):
    return Manifest.from_json(gzip.decompress(bucket.objects[MANIFEST_OBJECT]))


def published(bucket, path):
    return json.loads(zlib.decompress(bucket.objects[manifest(bucket).blobs[path]]))


def keys(bucket, path):
    return [r["match"]["key"] for r in published(bucket, path)]


TEAMS = [Team(team=1, name="one")]


def test_the_trailing_publish_writes_the_upcoming_files_with_its_matches(
    bucket, trailing_open
):
    tp.trailing_publish(PREV, prev_objs(), deepcopy(TEAMS))
    assert keys(bucket, PATHS[0]) == [f"{PREV}isios_qm1", f"{PREV}isios_qm2"]
    assert keys(bucket, PATHS[1]) == [f"{PREV}isios_qm2", f"{PREV}isios_qm1"]
    rows = published(bucket, PATHS[0])
    assert rows[0]["event_name"] == "Israel Off Season"
    assert rows[0]["match"]["year"] == PREV


def test_a_current_season_publish_keeps_the_previous_season_s_upcoming_matches(
    bucket, trailing_open
):
    tp.trailing_publish(PREV, prev_objs(), deepcopy(TEAMS))
    storage.write_objs(curr_objs(), None, deepcopy(TEAMS))
    assert keys(bucket, PATHS[0]) == [f"{PREV}isios_qm1", f"{PREV}isios_qm2"]


def test_both_seasons_upcoming_matches_merge_by_the_file_s_order(bucket, trailing_open):
    tp.trailing_publish(PREV, prev_objs(), deepcopy(TEAMS))
    objs = curr_objs()
    k = f"{CURR}casj_qm1"
    objs[4][k] = match(k, f"{CURR}casj", CURR, NOW + 1200, red=99.0)
    # A made-up current-season event being played in the same week.
    objs[2][f"{CURR}casj"].status = EventStatus.ONGOING
    objs[2][f"{CURR}casj"].start_date = "2026-11-29"
    objs[2][f"{CURR}casj"].end_date = "2026-11-30"
    storage.write_objs(objs, None, deepcopy(TEAMS))
    assert keys(bucket, PATHS[0]) == [f"{PREV}isios_qm1", k, f"{PREV}isios_qm2"]
    assert keys(bucket, PATHS[1])[0] == k
    # The trailing season's next publish keeps the current season's match.
    tp.trailing_publish(PREV, prev_objs(), deepcopy(TEAMS))
    assert keys(bucket, PATHS[0]) == [f"{PREV}isios_qm1", k, f"{PREV}isios_qm2"]


def test_a_week_with_no_previous_season_event_being_played_reads_none_of_its_files(
    bucket, trailing_open
):
    tp.trailing_publish(PREV, prev_objs(played=False), deepcopy(TEAMS))
    bucket.downloads.clear()
    storage.write_objs(curr_objs(), None, deepcopy(TEAMS))
    m = manifest(bucket)
    prev_event_files = {m.blobs[f"event/{PREV}isios"], m.blobs[f"event/{PREV}cc"]}
    assert not prev_event_files & {name for name, _ in bucket.downloads}
    assert keys(bucket, PATHS[0]) == []


def test_once_the_window_has_closed_the_previous_season_is_not_read(bucket, monkeypatch):
    monkeypatch.setattr(trailing, "trailing_window_open", lambda now=None: True)
    tp.trailing_publish(PREV, prev_objs(), deepcopy(TEAMS))
    monkeypatch.setattr(trailing, "trailing_window_open", lambda now=None: False)
    bucket.downloads.clear()
    storage.write_objs(curr_objs(), None, deepcopy(TEAMS))
    m = manifest(bucket)
    assert m.blobs[f"events/{PREV}"] not in {name for name, _ in bucket.downloads}
    assert keys(bucket, PATHS[0]) == []


def _site_reads(bucket):
    """Objects read besides the index, in order."""
    return [name for name, _ in bucket.downloads if name != MANIFEST_OBJECT]


@pytest.mark.parametrize("first", ["current", "trailing"])
def test_on_a_fresh_bucket_either_season_publishes_first(bucket, trailing_open, first):
    """No ordering rule: a season whose events list is not published yet has
    published no match, so the other season's publish reads nothing of it and
    goes on. Neither waits on the other."""
    curr = lambda: storage.write_objs(curr_objs(), None, deepcopy(TEAMS))  # noqa: E731
    prev = lambda: tp.trailing_publish(PREV, prev_objs(), deepcopy(TEAMS))  # noqa: E731
    steps = [curr, prev] if first == "current" else [prev, curr]
    steps[0]()
    if first == "current":
        assert keys(bucket, PATHS[0]) == []  # 2026 has no events list yet
    steps[1]()
    assert keys(bucket, PATHS[0]) == [f"{PREV}isios_qm1", f"{PREV}isios_qm2"]


def test_a_stopped_publish_leaves_the_other_season_free_and_succeeds_when_run_again(
    bucket, trailing_open
):
    tp.trailing_publish(PREV, prev_objs(), deepcopy(TEAMS))
    storage.write_objs(curr_objs(), None, deepcopy(TEAMS))
    bad = manifest(bucket).blobs[f"event/{PREV}isios"]
    down = [True]

    def refuse(blob):
        if down[0] and blob.name == bad:
            raise RuntimeError("store down")

    bucket.before_download.append(refuse)
    with pytest.raises(RuntimeError):
        with failures.run("cycle-current"):
            storage.write_objs(curr_objs(), None, deepcopy(TEAMS))
    # The trailing season reads only the current season's files: it publishes.
    changed = prev_objs()
    changed[4][f"{PREV}isios_qm2"].epa_red_score_pred = 99.0
    tp.trailing_publish(PREV, changed, deepcopy(TEAMS))
    assert keys(bucket, PATHS[1])[0] == f"{PREV}isios_qm2"
    # The next run of the current season, with the store back, publishes.
    down[0] = False
    storage.write_objs(curr_objs(), None, deepcopy(TEAMS))
    assert keys(bucket, PATHS[0]) == [f"{PREV}isios_qm1", f"{PREV}isios_qm2"]


def test_the_window_opening_adds_the_previous_season_to_the_current_publish(
    bucket, monkeypatch
):
    monkeypatch.setattr(trailing, "trailing_window_open", lambda now=None: False)
    storage.write_objs(curr_objs(), None, deepcopy(TEAMS))
    assert keys(bucket, PATHS[0]) == []
    monkeypatch.setattr(trailing, "trailing_window_open", lambda now=None: True)
    tp.trailing_publish(PREV, prev_objs(), deepcopy(TEAMS))
    storage.write_objs(curr_objs(), None, deepcopy(TEAMS))
    assert keys(bucket, PATHS[0]) == [f"{PREV}isios_qm1", f"{PREV}isios_qm2"]


def test_the_merge_adds_one_read_and_one_per_previous_season_event_in_play(
    bucket, trailing_open
):
    """Point 5: with the window open, a current-season publish reads the
    previous season's events list and the event file of each of its events
    that can have upcoming matches; here one, so two reads. The trailing
    publish reads the current season's events list and, outside its season,
    no event file."""
    tp.trailing_publish(PREV, prev_objs(), deepcopy(TEAMS))
    storage.write_objs(curr_objs(), None, deepcopy(TEAMS))
    m = manifest(bucket)
    bucket.downloads.clear()
    storage.write_objs(curr_objs(), None, deepcopy(TEAMS))
    merge = [m.blobs[f"events/{PREV}"], m.blobs[f"event/{PREV}isios"]]
    # After the index write, the live copies' sync reads both live seasons'
    # events lists, as it did before the merge (site_store._live_events).
    live_copies = [m.blobs[f"events/{CURR}"], m.blobs[f"events/{PREV}"]]
    assert _site_reads(bucket) == merge + live_copies
    bucket.downloads.clear()
    # Unchanged: no index write, so no live-copy sync; the merge's one read.
    tp.trailing_publish(PREV, prev_objs(), deepcopy(TEAMS))
    assert _site_reads(bucket) == [m.blobs[f"events/{CURR}"]]


def test_the_index_names_the_previous_season_s_events_not_yet_settled(bucket, trailing_open):
    """The Events page's hint (leftover 5.2): the index every page reads names
    the previous season's events whose window has not ended, with their
    windows, so a page reads ``events/{previous}`` only while one is open."""
    from src.google.team_parts import build_r2_index
    from src.site.freshness import event_window

    tp.trailing_publish(PREV, prev_objs(), deepcopy(TEAMS))
    m = manifest(bucket)
    isios = list(event_window("2026-11-30", "2026-12-01"))
    assert m.trailing_windows == {f"{PREV}isios": isios}  # 2026cc settled in October
    index = json.loads(zlib.decompress(build_r2_index(m)[0]))
    assert index["trailing_windows"] == {f"{PREV}isios": isios}


def test_the_index_hint_follows_the_publish_once_the_event_settles(
    bucket, trailing_open, monkeypatch
):
    tp.trailing_publish(PREV, prev_objs(), deepcopy(TEAMS))
    later = NOW + 10 * DAY
    monkeypatch.setattr(storage.time, "time", lambda: later)
    tp.trailing_publish(PREV, prev_objs(), deepcopy(TEAMS))
    assert manifest(bucket).trailing_windows == {}


def test_an_unreadable_event_file_of_the_other_season_stops_the_publish(
    bucket, trailing_open, failures_seen
):
    tp.trailing_publish(PREV, prev_objs(), deepcopy(TEAMS))
    bad = manifest(bucket).blobs[f"event/{PREV}isios"]

    def refuse(blob):
        if blob.name == bad:
            raise RuntimeError("store down")

    bucket.before_download.append(refuse)
    before = manifest(bucket).blobs[PATHS[0]]
    with pytest.raises(RuntimeError, match="store down"):
        with failures.run("cycle-current"):
            storage.write_objs(curr_objs(), None, deepcopy(TEAMS))
    assert manifest(bucket).blobs[PATHS[0]] == before
    assert ("cycle-current", "fail", "read-failed", f"event/{PREV}isios") in failures_seen
