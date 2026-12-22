"""The unfiltered Noteworthy file rendered from in-memory objects (contract
3.6) keeps its shape and its six boards' rules (R4.3), now the Records
page's match boards (src/site/records.py)."""

from src import clock
from src.db.models import Event, Match, Year
from src.site.noteworthy import TOP, noteworthy_matches, render_noteworthy
from src.types.enums import CompLevel, EventStatus, EventType, MatchStatus


def match(key, event, year, red, blue, time, status=MatchStatus.COMPLETED, **kw):
    # The match number follows the time, as a schedule's does: ties on a board
    # go to the earlier match in the season's order (src/data/match_order.py).
    return Match(
        key=key, year=year, event=event, comp_level=CompLevel.QUAL, set_number=1,
        match_number=time, status=status, red_1=1, red_2=2, blue_1=3, blue_2=4,
        red_dq="", red_surrogate="", blue_dq="", blue_surrogate="",
        red_score=red, blue_score=blue, time=time, **kw,
    )


def objs_for(year, matches, offseason=("cc",)):
    events = {
        f"{year}{code}": Event(
            key=f"{year}{code}", year=year, name=code, status=EventStatus.COMPLETED,
            week=9 if code in offseason else 1, time=0,
            type=EventType.OFFSEASON if code in offseason else EventType.REGIONAL,
        )
        for code in ("casj", "cc")
    }
    return (Year(year=year), {}, events, {}, {m.key: m for m in matches}, {})


def keys(board):
    return [m.key for m in board]


def test_pre_2016_boards_use_total_score_and_skip_offseason_and_upcoming():
    y = 2015
    ms = [
        match("a", f"{y}casj", y, 100, 50, 3),
        match("b", f"{y}casj", y, 80, 90, 2),
        match("c", f"{y}casj", y, 100, 20, 1),  # ties a on high score, earlier
        match("d", f"{y}cc", y, 500, 500, 4),  # offseason: off every board
        match("e", f"{y}casj", y, 999, 999, 5, status=MatchStatus.UPCOMING),
        match("f", f"{y}casj", y, None, 60, 6),  # null sorts last
    ]
    boards = noteworthy_matches(objs_for(y, ms))
    assert list(boards) == ["high_score", "combined_score", "losing_score"]
    assert keys(boards["high_score"]) == ["c", "a", "b", "f"]
    assert keys(boards["combined_score"]) == ["b", "a", "c", "f"]
    assert keys(boards["losing_score"]) == ["b", "f", "a", "c"]


def test_from_2016_boards_use_no_foul_and_add_part_boards():
    y = 2019
    ms = [
        match("a", f"{y}casj", y, 200, 10, 1, red_no_foul=150, blue_no_foul=10,
              red_auto=5, blue_auto=30, red_teleop=1, blue_teleop=2,
              red_endgame=None, blue_endgame=None),
        match("b", f"{y}casj", y, 180, 170, 2, red_no_foul=170, blue_no_foul=160,
              red_auto=10, blue_auto=10, red_teleop=9, blue_teleop=8,
              red_endgame=4, blue_endgame=1),
    ]
    boards = noteworthy_matches(objs_for(y, ms))
    assert set(boards) == {
        "high_score", "combined_score", "losing_score",
        "high_auto_score", "high_teleop_score", "high_endgame_score",
    }
    assert keys(boards["high_score"]) == ["b", "a"]
    assert keys(boards["high_auto_score"]) == ["a", "b"]
    assert keys(boards["high_endgame_score"]) == ["b", "a"]
    # losing score is red_score/blue_score in every year
    assert keys(boards["losing_score"]) == ["b", "a"]


def test_the_current_season_s_noteworthy_and_upcoming_files_come_from_the_cycle_s_objects(
    monkeypatch,
):
    """F1.8: the current season's Noteworthy file and its four Upcoming
    files are built from the cycle's own objects, with no read of the API's
    tables that could fail (the DuckDB readers raise here)."""
    import json
    import zlib
    from copy import deepcopy

    import src.constants as constants
    import src.google.storage as storage
    from src.db.models import Team
    from src.google.publish import Manifest

    y = 2027
    now = 1_900_000_000
    ms = [
        match(f"{y}casj_qm1", f"{y}casj", y, 100, 50, 1),
        # Upcoming within the week, predicted to start 10 and 60 minutes on.
        match(f"{y}casj_qm2", f"{y}casj", y, None, None, 2, status=MatchStatus.UPCOMING,
              predicted_time=now + 600, epa_red_score_pred=50.0, epa_blue_score_pred=40.0),
        match(f"{y}casj_qm3", f"{y}casj", y, None, None, 3, status=MatchStatus.UPCOMING,
              predicted_time=now + 3600, epa_red_score_pred=90.0, epa_blue_score_pred=89.0),
        # More than a week on, and already past: in no Upcoming file.
        match(f"{y}casj_qm4", f"{y}casj", y, None, None, 4, status=MatchStatus.UPCOMING,
              predicted_time=now + 8 * 24 * 3600, epa_red_score_pred=1.0, epa_blue_score_pred=1.0),
        match(f"{y}casj_qm5", f"{y}casj", y, None, None, 5, status=MatchStatus.UPCOMING,
              predicted_time=now - 600, epa_red_score_pred=1.0, epa_blue_score_pred=1.0),
    ]
    objs = objs_for(y, ms)
    rendered = {}

    def no_read(*a, **kw):
        raise AssertionError("no table read for Noteworthy or Upcoming")

    def keep(plan, mutate=None):
        rendered.update({p: plan.uploads[k] for p, k in plan.blob_updates.items()})

    monkeypatch.setattr(constants, "CURR_YEAR", y)
    monkeypatch.setattr(clock, "_wall_s", lambda: now)
    monkeypatch.setattr(storage, "read_manifest", lambda: Manifest())
    monkeypatch.setattr(storage, "get_events_db", lambda: [])
    monkeypatch.setattr(storage, "get_team_years_db", lambda: [])
    monkeypatch.setattr(storage, "_publish", keep)
    import src.db_duckdb.main as duck

    monkeypatch.setattr(duck, "get_completed_matches", no_read)
    monkeypatch.setattr(duck, "get_upcoming_matches", no_read)
    storage.write_objs(objs, None, [Team(team=1, name="one")])

    def read(path):
        return json.loads(zlib.decompress(rendered[path]))

    # The current season is live: its Noteworthy file carries its windows (F6.3).
    assert read(f"noteworthy_matches/{y}") == json.loads(
        json.dumps(render_noteworthy(deepcopy(objs), live=True))
    )
    assert "unsettled" in read(f"noteworthy_matches/{y}")
    done, soon, later = f"{y}casj_qm1", f"{y}casj_qm2", f"{y}casj_qm3"
    assert [r["key"] for r in read(f"noteworthy_matches/{y}")["high_score"]] == [done]

    def upcoming(metric):
        rows = read(f"upcoming_matches.limit=20.metric={metric}")
        assert all(r["event_name"] == "casj" for r in rows)
        return [r["match"]["key"] for r in rows]

    assert upcoming("predicted_time") == [soon, later]
    assert upcoming("max_epa") == [later, soon]
    assert upcoming("sum_epa") == [later, soon]
    assert upcoming("diff_epa") == [later, soon]


def test_top_thirty_and_rows_are_match_dicts():
    y = 2015
    ms = [match(f"{y}casj_qm{i}", f"{y}casj", y, i, 0, i) for i in range(40)]
    rendered = render_noteworthy(objs_for(y, ms))
    assert len(rendered["high_score"]) == TOP
    assert rendered["high_score"][0]["key"] == f"{y}casj_qm39"
    assert rendered["high_score"][0] == ms[39].to_dict()
