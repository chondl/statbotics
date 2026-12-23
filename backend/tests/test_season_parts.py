"""The current season's team lists (page-load contract 3.1): the full list,
the top-100 file and 11 season parts, each with the season windows; part rows
carry the team's event keys."""

import zlib

import orjson

import src.google.storage as storage
from src.db.models import Event, TeamEvent, TeamYear, Year
from src.google.team_parts import TEAM_PART_STARTS
from src.site.freshness import event_window
from src.types.enums import EventStatus, EventType

YEAR = 2027
B_TEAM = (1 << 16) | 604  # 604B


def objs():
    team_years = [
        TeamYear(team=t, year=YEAR, name=f"t{t}", count=1, epa=float(e))
        for t, e in [(6238, 30), (254, 50), (10500, 10), (B_TEAM, 20), (604, 40)]
    ]
    events = [
        Event(key="2027casj", year=YEAR, name="a", time=1, start_date="2027-03-05",
              end_date="2027-03-07", type=EventType.REGIONAL, week=1, status=EventStatus.UPCOMING),
        Event(key="2027cc", year=YEAR, name="b", time=2, start_date="2027-10-01",
              end_date="2027-10-03", type=EventType.OFFSEASON, week=9, status=EventStatus.UPCOMING),
        Event(key="2027aaa", year=YEAR, name="c", time=3, start_date="2027-03-06",
              end_date="2027-03-06", type=EventType.REGIONAL, week=1, status=EventStatus.UPCOMING),
    ]
    team_events = [
        TeamEvent(team=254, year=YEAR, event="2027cc"),
        TeamEvent(team=254, year=YEAR, event="2027casj"),
        TeamEvent(team=B_TEAM, year=YEAR, event="2027cc"),
        TeamEvent(team=10500, year=YEAR, event="2027aaa"),
    ]
    return Year(year=YEAR), team_years, events, team_events


def lists():
    return storage.season_lists(YEAR, *objs())


def test_11_parts_by_team_part_starts_packed_ids_in_their_base_part():
    out = lists()
    parts = {s: out[f"team_years/{YEAR}.part={s}"] for s in TEAM_PART_STARTS}
    assert len(parts) == 11
    teams = {s: [r["team"] for r in p["team_years"]] for s, p in parts.items()}
    # Rows in the season list's order.
    assert teams[0] == [254, B_TEAM, 604]
    assert teams[6000] == [6238]
    assert teams[10000] == [10500]
    assert all(teams[s] == [] for s in TEAM_PART_STARTS if s not in (0, 6000, 10000))
    for s, p in parts.items():
        assert p["start"] == s and p["year"] == Year(year=YEAR).to_dict()


def test_event_keys_sorted_from_the_seasons_team_events():
    rows = {r["team"]: r for r in lists()[f"team_years/{YEAR}.part=0"]["team_years"]}
    assert rows[254]["event_keys"] == ["2027casj", "2027cc"]
    assert rows[B_TEAM]["event_keys"] == ["2027cc"]
    assert rows[604]["event_keys"] == []
    # Otherwise the row is the season list's row.
    full = {r["team"]: r for r in lists()[f"team_years/{YEAR}"]["team_years"]}
    assert {k: v for k, v in rows[254].items() if k != "event_keys"} == full[254]


def test_each_part_carries_the_window_of_every_event_its_rows_name():
    # The current-season team page decides per event, with no extra request, whether to
    # read its live copy (unsettled) or read it through the index (settled).
    out = lists()
    part0 = out[f"team_years/{YEAR}.part=0"]
    assert part0["event_windows"] == {
        "2027casj": [1804154400000, 1804680000000],
        "2027cc": [1822298400000, 1822824000000],
    }
    assert out[f"team_years/{YEAR}.part=10000"]["event_windows"] == {
        "2027aaa": list(event_window("2027-03-06", "2027-03-06"))
    }
    assert out[f"team_years/{YEAR}.part=6000"]["event_windows"] == {}
    # The season list and top-100 file do not carry it.
    assert "event_windows" not in out[f"team_years/{YEAR}"]


def test_an_event_without_valid_dates_has_no_window_in_the_part():
    year, team_years, events, team_events = objs()
    events[0].start_date = None  # 2027casj
    part0 = storage.season_lists(YEAR, year, team_years, events, team_events)[f"team_years/{YEAR}.part=0"]
    assert list(part0["event_windows"]) == ["2027cc"]


def test_a_team_with_no_season_entry_has_no_row():
    rows = lists()[f"team_years/{YEAR}.part=1000"]["team_years"]
    assert rows == []
    all_rows = [r["team"] for s in TEAM_PART_STARTS for r in lists()[f"team_years/{YEAR}.part={s}"]["team_years"]]
    assert sorted(all_rows) == sorted([6238, 254, 10500, B_TEAM, 604])


def test_every_part_the_top_100_file_and_the_season_list_carry_the_season_windows():
    # The 11 team figures parts `season_lists` builds beside them carry no windows (the
    # season-file contract; tests/test_season_file_writers.py).
    out = {p: b for p, b in lists().items() if not p.startswith("team_figures/")}
    windows = [
        [1804154400000, 1804680000000],  # 2027casj and 2027aaa merged
        [1822298400000, 1822824000000],  # 2027cc
    ]
    assert len(out) == 13
    for path, body in out.items():
        assert body["unsettled"] == windows, path
    top = out[f"team_years/{YEAR}.limit=100.metric=epa"]["team_years"]
    assert [r["team"] for r in top] == [254, 604, 6238, B_TEAM, 10500]


def test_bytes_unchanged_for_unchanged_data():
    first = {p: storage.compress(d) for p, d in lists().items()}
    second = {p: storage.compress(d) for p, d in lists().items()}
    assert first == second
    assert orjson.loads(zlib.decompress(first[f"team_years/{YEAR}.part=0"]))["start"] == 0
