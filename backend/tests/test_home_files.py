"""The home page's listing file and live file (contract 3.5, A5), built from
fixed in-memory objects: a week 3 Saturday, Sat 2027-03-20."""

import zlib
from datetime import date, datetime, timedelta, timezone

import orjson
import pytest

import src.google.storage as storage
from src.db.models import Event, Match, Team, TeamEvent, TeamYear, Year
from src.site import home
from src.types.enums import CompLevel, EventStatus, EventType, MatchStatus, MatchWinner
from tests.fake_gcs import FakeBucket

YEAR = 2027
TODAY = date(2027, 3, 20)
NOW = datetime(2027, 3, 20, 17, 31, 2, tzinfo=timezone.utc)


def event(key, start, end, type_=EventType.REGIONAL, week=3, top_8=None, **kw):
    return Event(
        key=key, year=YEAR, name=key.upper(), time=0, country="USA", state="CA",
        district=None, start_date=start, end_date=end, type=type_, week=week,
        video="https://www.twitch.tv/firstinspires", status=EventStatus.ONGOING,
        epa_top_8=top_8, **kw,
    )


def match(key, t, done=True, red=(254, 1678, 604), blue=(8, 100, 199), level=CompLevel.QUAL,
          winner=MatchWinner.RED, predicted=None, set_number=1, number=1):
    ev = key.split("_")[0]
    return Match(
        key=key, year=YEAR, event=ev, week=3, elim=level != CompLevel.QUAL,
        comp_level=level, set_number=set_number, match_number=number, time=t,
        predicted_time=predicted if predicted is not None else t + 60,
        status=MatchStatus.COMPLETED if done else MatchStatus.UPCOMING,
        red_1=red[0], red_2=red[1], red_3=red[2], blue_1=blue[0], blue_2=blue[1],
        blue_3=blue[2], red_dq="", red_surrogate="", blue_dq="", blue_surrogate="",
        winner=winner if done else None,
        red_score=208 if done else None, blue_score=122 if done else None,
        epa_winner=MatchWinner.RED, epa_win_prob=0.83, epa_red_score_pred=190.1,
        epa_blue_score_pred=130.2,
    )


def team_event(team, ev, rank=None, epa=50.0, norm=1500.0):
    return TeamEvent(
        team=team, year=YEAR, event=ev, team_name=f"Team {team}", time=0,
        event_name=ev, type=EventType.REGIONAL, week=3, status=EventStatus.ONGOING,
        first_event=True, rank=rank, qual_wins=3, qual_losses=1, qual_ties=0,
        epa=epa, norm_epa=norm, rps_per_match=2.5,
    )


def fixture():
    events = {
        e.key: e
        for e in [
            event("2027cafr", "2027-03-19", "2027-03-21", top_8=60.0),
            event("2027wasun", "2027-03-18", "2027-03-19", top_8=55.0),  # ended yesterday: in
            event("2027txaus", "2027-03-25", "2027-03-27", top_8=40.0),  # today + 5: in
            event("2027mitry", "2027-03-26", "2027-03-28", top_8=70.0),  # today + 6: out
            event("2027cafin", "2027-03-12", "2027-03-18"),  # ended two days ago: out
            event("2027cmptx", "2027-04-28", "2027-05-01", EventType.EINSTEIN, week=8),
        ]
    }
    ms = [
        match("2027cafr_qm1", 1000),
        match("2027cafr_qm2", 2000),
        match("2027cafr_qm3", 3000, done=False),  # played, result not in yet
        match("2027cafr_qm4", 4000),
        match("2027cafr_qm5", 5000),
        match("2027cafr_qm6", 6000, done=False, predicted=6500),
        match("2027cafr_qm7", 7000, done=False, predicted=6400),
        match("2027cafr_qm8", 8000, done=False),
        match("2027cafr_qm9", 9000, done=False),
    ]
    tes = [
        team_event(254, "2027cafr", rank=2, epa=80.0),
        team_event(1678, "2027cafr", rank=1, epa=70.0),
        team_event(604, "2027cafr", rank=3, epa=90.0),
        team_event(8, "2027txaus", epa=30.0, norm=1600.0),
        team_event(100, "2027txaus", epa=40.0, norm=1550.0),
    ]
    tys = {
        254: TeamYear(team=254, year=YEAR, name="Team 254", country="USA", rookie_year=1999, norm_epa=1800.0),
        9999: TeamYear(team=9999, year=YEAR, name="Rookies", country="Canada", rookie_year=YEAR, norm_epa=1400.0),
    }
    objs = (
        Year(year=YEAR),
        {f"{t}_{YEAR}": ty for t, ty in tys.items()},
        events,
        {f"{te.team}_{te.event}": te for te in tes},
        {m.key: m for m in ms},
        {},
    )
    teams = [Team(team=t, name=f"The {t}s") for t in (254, 1678, 604, 8, 100)]
    return objs, teams


def place(key):
    return {"2027cafr": (36.7378, -119.7871, "norcal")}.get(key)


def no_prev(year):
    return {
        "last_champions": {
            "event": "2026cmptx",
            "teams": [4065, 4414],
            "names": ["Nerds of Prey", "HighTide"],
        },
        "last_top": [(4414, "HighTide", 2101.2)],
    }


def test_candidates_window_and_next():
    objs, _ = fixture()
    events = list(objs[2].values())
    cands, nxt = home.candidates(events, TODAY)
    assert cands == ["2027cafr", "2027txaus", "2027wasun"] and nxt == []
    # Nothing within the window: the events sharing the next start date.
    cands, nxt = home.candidates(events, date(2027, 4, 10))
    assert cands == [] and nxt == ["2027cmptx"]
    assert home.candidates(events, date(2027, 6, 1)) == ([], [])


def test_listing_in_season():
    objs, teams = fixture()
    listing = home.build_listing(objs, teams, TODAY, place, no_prev)
    assert listing["year"] == YEAR
    assert sorted(listing["events"]) == ["2027cafr", "2027txaus", "2027wasun"]
    fr = listing["events"]["2027cafr"]
    assert fr["lat"] == 36.7378 and fr["lng"] == -119.7871
    assert fr["type"] == "regional" and fr["week"] == 3 and fr["start_date"] == "2027-03-19"
    assert fr["video"] == "https://www.twitch.tv/firstinspires"
    assert "timezone" in fr and "city" in fr
    assert fr["teams"] == [[254, "The 254s"], [604, "The 604s"], [1678, "The 1678s"]]
    assert listing["events"]["2027txaus"]["lat"] is None
    assert listing["next"] == [] and listing["strength"] == {}
    assert [e["key"] for e in listing["next_five"]] == ["2027txaus", "2027mitry", "2027cmptx"]
    assert listing["preseason"] is None


def test_the_week_counts_are_in_the_listing_all_season():
    """Leftover 5.4: the nothing-listed card's "events that week" line reads
    the week counts, which the listing carries in and out of the preseason."""
    objs, teams = fixture()
    for today in (date(2027, 2, 1), TODAY, date(2027, 4, 10)):
        listing = home.build_listing(objs, teams, today, place, no_prev)
        assert [w["week"] for w in listing["weeks"]] == [3, 8]
        assert listing["weeks"][0] == {
            "week": 3,
            "first_start": "2027-03-12",
            "last_start": "2027-03-26",
            "events": 5,
            "types": {"regional": 5},
            "countries": ["USA"],
        }
    pre = home.build_listing(objs, teams, date(2027, 2, 1), place, no_prev)
    assert pre["preseason"]["weeks"] == pre["weeks"]


def test_listed_event_takes_its_coordinates_from_the_location_table():
    """No place stub: the listing reads the committed 2027 location table
    through src/data/locations.py (contract 2.1, 3.5)."""
    objs = (
        Year(year=YEAR),
        {},
        {
            "2027arc": event("2027arc", "2027-03-19", "2027-03-21"),
            "2027zzzz": event("2027zzzz", "2027-03-19", "2027-03-21"),
        },
        {},
        {},
        {},
    )
    listing = home.build_listing(objs, [], TODAY, None, no_prev)
    assert listing["events"]["2027arc"]["lat"] == 29.7548
    assert listing["events"]["2027arc"]["lng"] == -95.3613
    assert listing["events"]["2027zzzz"]["lat"] is None


def test_listing_nothing_listed_has_strength():
    objs, teams = fixture()
    listing = home.build_listing(objs, teams, date(2027, 4, 10), place, no_prev)
    assert listing["next"] == ["2027cmptx"]
    assert list(listing["events"]) == ["2027cmptx"]
    assert listing["strength"] == {"2027cmptx": {"rank": None, "of": 4, "top_8_epa": None}}


def test_listing_preseason():
    objs, teams = fixture()
    listing = home.build_listing(objs, teams, date(2027, 2, 1), place, no_prev)
    pre = listing["preseason"]
    assert pre["first_start_date"] == "2027-03-12"
    assert pre["counts"] == {"events": 6, "teams": 2, "rookies": 1, "countries": 2}
    assert pre["events_by_type"] == {"einstein": 1, "regional": 5}
    assert pre["teams_by_country"] == {"Canada": 1, "USA": 1}
    assert pre["championship"]["key"] == "2027cmptx"
    assert [w["week"] for w in pre["weeks"]] == [3, 8]
    assert pre["weeks"][0]["first_start"] == "2027-03-12"
    assert [e["key"] for e in pre["first_events"]][:2] == ["2027cafin", "2027wasun"]
    assert [t["team"] for t in pre["top_projected"]] == [254, 9999]
    assert pre["top_projected"][0]["name"] == "The 254s"
    # A champion outside every top list still has its name, beside the numbers.
    assert pre["last_champions"] == {
        "event": "2026cmptx",
        "teams": [4065, 4414],
        "names": ["Nerds of Prey", "HighTide"],
    }
    # Countries of a week: most events first, then by name.
    for w in pre["weeks"]:
        assert w["countries"] == home.countries_by_count(
            [e.country for e in objs[2].values() if e.week == w["week"]]
        )
    assert pre["last_top"] == [{"team": 4414, "name": "HighTide", "norm_epa": 2101.2}]


def test_live_recent_upcoming_and_stage():
    objs, _ = fixture()
    live = home.build_live_events(objs, ["2027cafr", "2027txaus"])
    fr = live["2027cafr"]
    assert fr["stage"] == "quals"
    assert (fr["qual_played"], fr["qual_total"], fr["playoff_played"]) == (4, 9, 0)
    assert [r["key"] for r in fr["recent"]] == [
        "2027cafr_qm5", "2027cafr_qm4", "2027cafr_qm3", "2027cafr_qm2",
    ]
    pending = fr["recent"][2]
    assert pending["red_score"] is None and pending["winner"] is None
    assert [r["key"] for r in fr["upcoming"]] == ["2027cafr_qm7", "2027cafr_qm6", "2027cafr_qm8"]
    row = fr["recent"][0]
    assert row == {
        "key": "2027cafr_qm5", "name": row["name"], "red": [254, 1678, 604],
        "blue": [8, 100, 199], "red_alliance": None, "blue_alliance": None,
        "red_score": 208, "blue_score": 122, "winner": "red", "pred_winner": "red",
        "red_win_prob": 0.83, "red_score_pred": 190.1, "blue_score_pred": 130.2,
        "time": 5000, "predicted_time": 5060, "status": "Completed",
    }
    assert row["name"]
    # Ranked: by rank; rows [team, rank, w, l, t, epa, rps_per_match].
    assert fr["ranking"] == [
        [1678, 1, 3, 1, 0, 70.0, 2.5], [254, 2, 3, 1, 0, 80.0, 2.5], [604, 3, 3, 1, 0, 90.0, 2.5],
    ]
    assert fr["champion"] is None
    tx = live["2027txaus"]
    assert tx["stage"] == "not_started" and tx["recent"] == [] and tx["upcoming"] == []
    # No ranking yet: by EPA.
    assert [r[0] for r in tx["ranking"]] == [100, 8]


def test_live_ranking_uses_normalized_epa_before_the_season():
    objs, _ = fixture()
    objs[4].clear()
    tx = home.build_live_events(objs, ["2027txaus"])["2027txaus"]
    assert tx["ranking"] == [[8, None, 3, 1, 0, 1600.0, 2.5], [100, None, 3, 1, 0, 1550.0, 2.5]]


def test_live_stages_through_the_playoffs():
    quals = [match(f"2027cafr_qm{i}", i * 100) for i in range(1, 4)]
    assert home._stage(quals) == "selection"
    sf = match("2027cafr_sf1m1", 1000, level=CompLevel.SEMI)
    assert home._stage(quals + [sf]) == "playoffs"
    f1 = match("2027cafr_f1m1", 2000, level=CompLevel.FINAL, winner=MatchWinner.BLUE,
               blue=(4414, 1323, 4065))
    f2 = match("2027cafr_f1m2", 3000, level=CompLevel.FINAL, winner=MatchWinner.BLUE,
               blue=(4414, 1323, 1538), number=2)
    assert home._stage(quals + [sf, f1]) == "playoffs"
    ms = quals + [sf, f1, f2]
    assert home._stage(ms) == "finished"
    assert home._champion(ms) == {"chip": None, "name": None, "teams": [4414, 1323, 4065, 1538]}


@pytest.fixture
def bucket(monkeypatch):
    b = FakeBucket()
    monkeypatch.setattr(storage, "_bucket", lambda: b)
    return b


def stored(bucket, key):
    return orjson.loads(zlib.decompress(bucket.objects[key]))


def test_publish_rewrites_listing_only_on_change_and_keeps_changed_at(bucket, mirror):
    objs, teams = fixture()
    first = home.publish_home(objs, teams, NOW, place, no_prev)
    assert first == {"listing": True, "live": True}
    assert mirror.objects["home/listing.bin"] == bucket.objects["home/listing"]
    assert bucket.metadata["home/live"]["cache_control"] == "public, max-age=60"
    live1 = stored(bucket, "home/live")
    assert live1["changed_at"] == live1["checked_at"] == NOW.isoformat()
    listing1 = stored(bucket, "home/listing")
    assert listing1["changed_at"] == NOW.isoformat()
    assert set(listing1["events"]) == set(live1["events"])

    later = NOW + timedelta(minutes=5)
    second = home.publish_home(objs, teams, later, place, no_prev)
    assert second == {"listing": False, "live": True}
    live2 = stored(bucket, "home/live")
    assert live2["changed_at"] == NOW.isoformat() and live2["checked_at"] == later.isoformat()

    objs[4]["2027cafr_qm6"] = match("2027cafr_qm6", 6000)
    third = home.publish_home(objs, teams, later + timedelta(minutes=5), place, no_prev)
    assert third["listing"] is False
    assert stored(bucket, "home/live")["changed_at"] == (later + timedelta(minutes=5)).isoformat()


def test_a_failed_home_write_stops_the_cycle_and_the_next_cycle_writes_the_home_files(
    bucket, mirror, monkeypatch, failures_seen
):
    """F1.4: the home files are follow-on files written before the
    snapshot. A write that fails is recorded with its path and raised, so
    the cycle stops before its snapshot (test_team_lifecycle.py pins the
    order); the next cycle writes both files."""
    import src.data.main as data_main
    from src import failures

    def fail(key):
        if key == "home/live.bin":
            raise RuntimeError("R2 unavailable")

    mirror.before_put.append(fail)
    objs, teams = fixture()
    snapshots = []
    monkeypatch.setattr(data_main, "write_snapshot", lambda *a: snapshots.append(a))
    monkeypatch.setattr(home, "prev_season", no_prev)
    monkeypatch.setattr(home, "_now", lambda now: now or NOW)
    monkeypatch.setattr(home, "_places", lambda year: place)
    with pytest.raises(home.site_store.MirrorWriteError):
        with failures.run("cycle-current", long=True):
            data_main.publish_home(objs, teams, run=failures.current())
            data_main.write_snapshot(2027, objs, teams)
    assert snapshots == []
    assert ("cycle-current", "fail", "write-failed", "home/live") in failures_seen
    assert "home/live" not in bucket.objects

    mirror.before_put.remove(fail)
    with failures.run("cycle-current", long=True) as run:
        assert home.publish_home(objs, teams, run=failures.current())["live"] is True
    assert not run.failed
    assert stored(bucket, "home/live")["events"]
    assert "home/listing" in bucket.objects


def test_the_preseason_read_of_last_season_is_retried_and_one_that_keeps_failing_stops_the_cycle(
    bucket, mirror, monkeypatch, failures_seen
):
    """Before the season's first event the listing's preseason summary reads
    last season from the API's tables (``home.prev_season``). A read that
    fails is tried again after each wait of ``PUBLISH_READ_RETRY_S``; one
    still failing stops the cycle, recorded ``read-failed home/listing``,
    before either home file is written (F1.1, F1.10). In season last
    season is not read."""
    import src.data.backend as backend
    from src import failures
    from src.google import store_calls

    slept = []
    monkeypatch.setattr(store_calls.time, "sleep", slept.append)
    monkeypatch.setenv("PUBLISH_READ_RETRY_S", "0,0,0")
    calls = []
    answers = []

    def team_years(**kw):
        calls.append(kw)
        if answers:
            return answers.pop()
        raise OSError("tables re-syncing")

    monkeypatch.setattr(backend, "get_team_years", team_years)
    monkeypatch.setattr(backend, "get_events", lambda **kw: [])
    objs, teams = fixture()
    preseason = datetime(2027, 2, 1, tzinfo=timezone.utc)

    with pytest.raises(OSError, match="re-syncing"):
        with failures.run("cycle-current", long=True):
            home.publish_home(objs, teams, preseason, place, run=failures.current())
    assert len(calls) == 4 and {c["year"] for c in calls} == {YEAR - 1}
    assert slept == [0.0, 0.0, 0.0]
    assert ("cycle-current", "fail", "read-failed", "home/listing") in failures_seen
    assert "home/listing" not in bucket.objects and "home/live" not in bucket.objects

    # A read that answers on a later try costs nothing: the files are written.
    calls.clear()
    answers.append([TeamYear(team=4414, year=YEAR - 1, name="HighTide", norm_epa=2101.2)])

    def flaky(**kw):
        if not calls:
            calls.append(kw)
            raise OSError("tables re-syncing")
        return team_years(**kw)

    monkeypatch.setattr(backend, "get_team_years", flaky)
    with failures.run("cycle-current", long=True) as run:
        assert home.publish_home(objs, teams, preseason, place, run=run) == {"listing": True, "live": True}
    assert not run.failed
    assert stored(bucket, "home/listing")["preseason"]["last_top"] == [
        {"team": 4414, "name": "HighTide", "norm_epa": 2101.2}
    ]

    # In season (NOW is after the first event's start) last season is not read.
    calls.clear()
    monkeypatch.setattr(backend, "get_team_years", team_years)
    with failures.run("cycle-current", long=True) as run:
        home.publish_home(objs, teams, NOW, place, run=run)
    assert calls == [] and not run.failed


def test_home_files_that_cannot_be_built_keep_their_last_copies(bucket, mirror, monkeypatch, failures_seen):
    """F1.9: in a cycle's run, a home file that cannot be built from the
    data read keeps its last copy, is recorded as ``render-failed``, and the
    cycle goes on; the next build that succeeds clears it."""
    from src import failures

    objs, teams = fixture()
    home.publish_home(objs, teams, NOW, place, no_prev)
    before = dict(bucket.objects)

    def broken(*args, **kwargs):
        raise KeyError("start_date")

    with monkeypatch.context() as m:
        m.setattr(home, "build_live_events", broken)
        with failures.run("cycle-current", long=True) as run:
            assert home.publish_home(objs, teams, NOW, place, no_prev, run=run) == {
                "listing": False,
                "live": False,
            }
    assert bucket.objects == before
    assert ("cycle-current", "fail", "render-failed", "home/live") in failures_seen
    with failures.run("cycle-current", long=True) as run:
        home.publish_home(objs, teams, NOW, place, no_prev, run=run)
    assert ("cycle-current", "clear", "render-failed", "home/live") in failures_seen


def test_stamp_checked_only_while_an_event_is_within_its_dates(bucket, mirror):
    objs, teams = fixture()
    home.publish_home(objs, teams, NOW, place, no_prev)
    before = stored(bucket, "home/live")

    later = NOW + timedelta(minutes=5)
    assert home.stamp_checked(later) is True
    after = stored(bucket, "home/live")
    assert after["checked_at"] == later.isoformat()
    assert after["changed_at"] == before["changed_at"] and after["events"] == before["events"]
    assert mirror.objects["home/live.bin"] == bucket.objects["home/live"]

    # A month later no listed event is within its dates.
    assert home.stamp_checked(NOW + timedelta(days=30)) is False


def test_both_home_files_carry_the_season_windows_the_probe_only_rewrite_keeps_them(bucket, mirror):
    from src.site.freshness import season_windows

    objs, teams = fixture()
    windows = season_windows(list(objs[2].values()))
    assert windows
    home.publish_home(objs, teams, NOW, place, no_prev)
    assert stored(bucket, "home/listing")["unsettled"] == windows
    assert stored(bucket, "home/live")["unsettled"] == windows
    assert home.stamp_checked(NOW + timedelta(minutes=5)) is True
    assert stored(bucket, "home/live")["unsettled"] == windows


def test_stamp_checked_without_files_writes_nothing(bucket):
    assert home.stamp_checked(NOW) is False
    assert bucket.objects == {}


def test_countries_by_count_then_name():
    got = home.countries_by_count(["Israel", "USA", "Brazil", "USA", None, "Israel", "USA", "Mexico"])
    assert got == ["USA", "Israel", "Brazil", "Mexico"]


def test_champion_names_come_from_last_seasons_records():
    names = home.champion_names([4065, 4414, 99999], 2026, lambda t, y: {4065: "Nerds of Prey", 4414: "HighTide"}.get(t))
    assert names == ["Nerds of Prey", "HighTide", None]
