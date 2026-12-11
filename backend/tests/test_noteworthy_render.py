"""The unfiltered Noteworthy file rendered from in-memory objects (contract
3.6) follows the DuckDB board rules of db_duckdb.get_noteworthy_matches."""

from src.db.models import Event, Match, Year
from src.site.noteworthy import TOP, noteworthy_matches, render_noteworthy
from src.types.enums import CompLevel, EventStatus, EventType, MatchStatus


def match(key, event, year, red, blue, time, status=MatchStatus.COMPLETED, **kw):
    return Match(
        key=key, year=year, event=event, comp_level=CompLevel.QUAL, set_number=1,
        match_number=1, status=status, red_1=1, red_2=2, blue_1=3, blue_2=4,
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


def test_top_thirty_and_rows_are_match_dicts():
    y = 2015
    ms = [match(f"{y}casj_qm{i}", f"{y}casj", y, i, 0, i) for i in range(40)]
    rendered = render_noteworthy(objs_for(y, ms))
    assert len(rendered["high_score"]) == TOP
    assert rendered["high_score"][0]["key"] == f"{y}casj_qm39"
    assert rendered["high_score"][0] == ms[39].to_dict()
