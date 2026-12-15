"""Windows in a live season's per-team and Noteworthy files (F6.3): while a
season is live, ``team/{n}/{year}`` carries the windows of the team's own
events and ``noteworthy_matches/{year}`` the windows of the events its boards
are drawn from (every event but offseason ones), each as ``unsettled``. A page
reads such a file fresh while one of them is open and draws its stored copy at
once otherwise. A past season's files carry none, so their bytes, and the year
epoch, do not move."""

import zlib

import orjson

from src.db.models import Event, Match, Team, TeamEvent, TeamYear, Year
from src.google import storage
from src.site.freshness import event_window, season_windows
from src.site.noteworthy import render_noteworthy
from src.types.enums import CompLevel, EventStatus, EventType, MatchStatus, MatchWinner

Y = 2026


def decode(data: bytes):
    return orjson.loads(zlib.decompress(data))


def season():
    """A week 1 regional (254 and 1678) and a December offseason event (254
    only): 1678 has no offseason event."""
    events = {
        f"{Y}casj": Event(
            key=f"{Y}casj", year=Y, name="Silicon Valley", time=100, country="USA",
            state="CA", start_date=f"{Y}-03-20", end_date=f"{Y}-03-22",
            type=EventType.REGIONAL, week=1, status=EventStatus.COMPLETED,
        ),
        f"{Y}orbb": Event(
            key=f"{Y}orbb", year=Y, name="Bunny Bots", time=200, country="USA",
            state="OR", start_date=f"{Y}-12-19", end_date=f"{Y}-12-19",
            type=EventType.OFFSEASON, week=9, status=EventStatus.UPCOMING,
        ),
    }
    played = {254: [f"{Y}casj", f"{Y}orbb"], 1678: [f"{Y}casj"]}
    team_years = {f"{t}_{Y}": TeamYear(team=t, year=Y, name=str(t), count=1) for t in played}
    team_events = {
        f"{t}_{ev}": TeamEvent(
            team=t, year=Y, event=ev, team_name=str(t), event_name=ev, time=0,
            type=events[ev].type, week=events[ev].week, status=events[ev].status,
            first_event=True, count=1,
        )
        for t, evs in played.items()
        for ev in evs
    }
    matches = {
        f"{Y}casj_qm1": Match(
            key=f"{Y}casj_qm1", year=Y, event=f"{Y}casj", week=1, elim=False,
            comp_level=CompLevel.QUAL, set_number=1, match_number=1,
            status=MatchStatus.COMPLETED, winner=MatchWinner.RED,
            red_1=254, red_2=1678, blue_1=118, blue_2=604, red_dq="",
            red_surrogate="", blue_dq="", blue_surrogate="", red_score=100,
            blue_score=90, red_no_foul=95, blue_no_foul=85, time=110,
        )
    }
    return (Year(year=Y), team_years, events, team_events, matches, {})


TEAMS = [Team(team=254, name="The Cheesy Poofs"), Team(team=1678, name="Citrus Circuits")]


def window(objs, key):
    e = objs[2][key]
    return list(event_window(e.start_date, e.end_date))


def test_a_live_season_s_team_year_files_carry_the_windows_of_the_team_s_own_events():
    objs = season()
    rendered = storage.render_site_blobs(Y, objs, TEAMS, live=True)
    with_offseason = decode(rendered[f"team/254/{Y}"])
    without = decode(rendered[f"team/1678/{Y}"])
    assert with_offseason["unsettled"] == [window(objs, f"{Y}casj"), window(objs, f"{Y}orbb")]
    # 1678 played no offseason event: its file's only window closed in March.
    assert without["unsettled"] == [window(objs, f"{Y}casj")]


def test_a_live_season_s_noteworthy_file_carries_the_windows_of_the_events_it_is_drawn_from():
    objs = season()
    rendered = storage.render_site_blobs(Y, objs, TEAMS, live=True)
    noteworthy = decode(rendered[f"noteworthy_matches/{Y}"])
    # Offseason matches are on no board, so an offseason event opens no window.
    assert noteworthy["unsettled"] == [window(objs, f"{Y}casj")]
    assert render_noteworthy(objs, live=True)["unsettled"] == noteworthy["unsettled"]
    assert noteworthy["unsettled"] == season_windows(
        [e for e in objs[2].values() if e.type != EventType.OFFSEASON]
    )


def test_a_past_season_s_files_carry_no_windows():
    rendered = storage.render_site_blobs(Y, season(), TEAMS)
    for path in (f"team/254/{Y}", f"team/1678/{Y}", f"noteworthy_matches/{Y}"):
        assert "unsettled" not in decode(rendered[path]), path
    assert "unsettled" not in render_noteworthy(season())
