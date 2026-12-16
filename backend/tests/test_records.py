"""The Records boards' rules on small made-up seasons (R4.0, R4.1, R4.2).

Each rule is shown at the lowest level that holds it: the match boards on
``match_boards``, the team boards on ``team_boards``, the region boards on
their functions, All time on ``all_time``, and the shapes of the files on
``season_files``.
"""

import pytest

import src.constants as constants
from records_data import earlier_for, event, match, objs, team_year, teams_rows
from src.site import records_files as rf
from src.site.records import (
    DEFAULT_SCOPE,
    OFFSEASON_WEEK,
    Scope,
    has_breakdown,
    match_boards,
    record_boards,
)
from src.site.records_regions import (
    best_team_by_region,
    districts_vs_regionals,
    strongest_countries,
    unpredictable_events,
)
from src.site.records_teams import (
    MIN_MATCHES,
    all_time,
    season_summary,
    season_team_records,
    team_boards,
)
from src.types.enums import MatchStatus

Y = 2019


def keys(ms):
    return [m.display_name for m in ms]


@pytest.fixture(autouse=True)
def _year(monkeypatch):
    monkeypatch.setattr(constants, "CURR_YEAR", 2027)


def season(year, events, ms, tys=None):
    return objs(year, events, ms, tys)


def season_files(o, live):
    """The record files with every team's start from an earlier season."""
    return rf.season_files(o, live, earlier_for(o))


def boards_of(o, scope=DEFAULT_SCOPE):
    return match_boards(list(o[4].values()), o[2], o[0].year, scope)


def team_orders(o):
    year = o[0].year
    tys = {ty.team: ty for ty in o[1].values()}
    records = season_team_records(year, o[2], o[4].values())
    return team_boards(year, tys, records, lambda team: True)


def played_matches(prefix, event_key, year, teams, n, start, won=True, blue=(91, 92, 93), **kw):
    """``n`` matches of ``teams`` (red) against ``blue``, red winning (or
    losing), one a minute from ``start``."""
    return [
        match(f"{prefix}{i}", event_key, year, teams, list(blue),
              100 if won else 10, 10 if won else 100, start + i, **kw)
        for i in range(n)
    ]


# ------------------------------------------------------------------ R4.0


def test_offseason_events_enter_no_board_but_the_offseason_views():
    """R4.0: one board of each group and All time see season events only;
    the Offseason views see offseason events alone."""
    y = 2026
    official, off = event(f"{y}casj", y), event(f"{y}off", y, offseason=True)
    ms = played_matches("a", official.key, y, [1, 2, 3], 12, 0)
    # Offseason: a bigger score, 60 matches (an event for the unpredictable
    # board) and wins enough to lead every team board.
    ms += [
        match(f"o{i}", off.key, y, [4, 5, 6], [7, 8, 9], 500, 0, 1000 + i, red_prob=0.01)
        for i in range(60)
    ]
    o = season(y, [official, off], ms)

    high = boards_of(o)["high_score"]
    assert {m.event for m in high} == {official.key}
    assert {m.event for m in boards_of(o, Scope(week=OFFSEASON_WEEK))["high_score"]} == {off.key}

    orders, rows, _ = team_orders(o)
    assert orders["best_records"]["all"] == [1, 2, 3, 91, 92, 93]
    assert orders["best_records"]["offseason"] == [4, 5, 6, 7, 8, 9]
    assert set(orders["most_matches"]["offseason"]) == {4, 5, 6, 7, 8, 9}
    assert not {4, 5, 6, 7, 8, 9} & set(orders["most_matches"]["all"])
    assert not {4, 5, 6, 7, 8, 9} & set(orders["win_streaks"]["all"])

    events_board, _ = unpredictable_events(o[2], list(o[3].values()), ms)
    assert [r["event"] for r in events_board["all"]] == []
    assert [r["event"] for r in events_board["offseason"]] == [off.key]

    records = season_team_records(y, o[2], ms)
    summary = season_summary(y, o[2], records)
    assert set(summary["teams"]) == {"1", "2", "3", "91", "92", "93"}
    at_orders, _, _ = all_time([summary], {t.team: t for t in teams_rows(list(range(1, 100)))})
    assert set(at_orders["most_matches"]["all"]) == {1, 2, 3, 91, 92, 93}


def test_offseason_best_records_rank_offseason_records_alone():
    y = 2026
    official, off = event(f"{y}casj", y), event(f"{y}off", y, offseason=True)
    ms = played_matches("a", official.key, y, [1, 2, 3], 12, 0, won=False)
    ms += played_matches("b", off.key, y, [1, 2, 3], 12, 100)
    orders, rows, _ = team_orders(season(y, [official, off], ms))
    row = {r["team"]: r for r in rows}[1]
    assert orders["best_records"]["offseason"] == [1, 2, 3, 91, 92, 93]
    assert (row["w"], row["off"]["w"], row["off"]["win_rate"]) == (0, 12, 100.0)


# ----------------------------------------------------------- match boards


def test_score_boards_order_ties_by_the_earlier_match():
    o = season(Y, [event(f"{Y}casj", Y)], [
        match("late", f"{Y}casj", Y, [1, 2, 3], [4, 5, 6], 100, 0, 20),
        match("early", f"{Y}casj", Y, [1, 2, 3], [4, 5, 6], 0, 100, 10),
        match("low", f"{Y}casj", Y, [1, 2, 3], [4, 5, 6], 50, 40, 5),
    ])
    assert keys(boards_of(o)["high_score"]) == ["early", "late", "low"]
    assert keys(boards_of(o)["losing_score"]) == ["low", "early", "late"]


def test_result_boards_leave_out_disqualified_and_placeholder_teams():
    e = event(f"{Y}casj", Y)
    o = season(Y, [e], [
        match("upset", e.key, Y, [1, 2, 3], [4, 5, 6], 10, 50, 1, red_prob=0.9),
        match("dq", e.key, Y, [1, 2, 3], [4, 5, 6], 0, 90, 2, red_prob=0.99, red_dq="1,2,3"),
        match("ph", e.key, Y, [9991, 2, 3], [4, 5, 6], 0, 90, 3, red_prob=0.99),
        match("tie", e.key, Y, [1, 2, 3], [4, 5, 6], 50, 50, 4, red_prob=0.99),
    ])
    b = boards_of(o)
    assert keys(b["upsets"]) == ["upset"]
    assert keys(b["blowouts"]) == ["upset"]
    # The score boards keep them.
    assert set(keys(b["high_score"])) == {"upset", "dq", "ph", "tie"}


def test_closest_playoff_finishes_hold_playoffs_whatever_the_comp_level():
    e = event(f"{Y}casj", Y)
    o = season(Y, [e], [
        match("q", e.key, Y, [1, 2, 3], [4, 5, 6], 50, 49, 1),
        match("tb", e.key, Y, [1, 2, 3], [4, 5, 6], 80, 80, 2, elim=True, winner="red"),
        match("one_low", e.key, Y, [1, 2, 3], [4, 5, 6], 30, 29, 3, elim=True),
        match("one_high", e.key, Y, [1, 2, 3], [4, 5, 6], 90, 89, 4, elim=True),
    ])
    expected = ["tb", "one_high", "one_low"]
    assert keys(boards_of(o)["closest_playoff"]) == expected
    assert keys(boards_of(o, Scope(elim=False))["closest_playoff"]) == expected
    rows = record_boards(boards_of(o), o[2], Y)["closest_playoff"]
    assert [(r["value"], r["value_side"]) for r in rows] == [(0, "red"), (1, "red"), (1, "red")]


def test_upsets_value_is_the_winner_s_chance_in_percent():
    e = event(f"{Y}casj", Y)
    o = season(Y, [e], [
        match("a", e.key, Y, [1, 2, 3], [4, 5, 6], 10, 50, 1, red_prob=0.987),
        match("b", e.key, Y, [1, 2, 3], [4, 5, 6], 50, 10, 2, red_prob=0.2),
    ])
    rows = record_boards(boards_of(o), o[2], Y)["upsets"]
    assert [(r["name"], r["value"], r["value_side"]) for r in rows] == [
        ("a", 1.3, "blue"), ("b", 20.0, "red")]
    assert rows[0]["event_name"] == e.name and rows[0]["week"] == 1


def test_a_side_that_scored_0_counts_0_without_fouls_and_in_each_part():
    """From 2016 the pipeline keeps no breakdown for a side that scored 0
    (seen 24 times in 2026's season matches); its 0 comes from the full
    score, so the boards' values are numbers. A side that scored with no
    breakdown stays unknown and sorts last."""
    e = event(f"{Y}casj", Y)
    zero = dict(red_no_foul=None, red_auto=None, blue_auto=12)
    o = season(Y, [e], [
        match("zero", e.key, Y, [1, 2, 3], [4, 5, 6], 0, 50, 1, **zero),
        match("unknown", e.key, Y, [1, 2, 3], [4, 5, 6], 40, None, 2, blue_no_foul=None,
              winner="red"),
    ])
    rows = record_boards(boards_of(o), o[2], Y)
    combined = {r["name"]: r for r in rows["combined_score"]}
    assert (combined["zero"]["value"], combined["zero"]["red_value"]) == (50, 0)
    assert [r["name"] for r in rows["combined_score"]] == ["zero", "unknown"]
    assert combined["unknown"]["value"] is None
    auto = rows["high_auto_score"][0]
    assert (auto["name"], auto["value"], auto["red_value"], auto["value_side"]) == ("zero", 12, 0, "blue")


def test_a_season_before_2016_uses_full_scores_and_has_no_part_boards():
    y = 2015
    e = event(f"{y}casj", y)
    o = season(y, [e], [
        match("a", e.key, y, [1, 2, 3], [4, 5, 6], 100, 0, 1, red_no_foul=None, blue_no_foul=None)
    ])
    b = boards_of(o)
    assert "high_auto_score" not in b
    row = record_boards(b, o[2], y)["high_score"][0]
    assert (row["value"], row["value_side"], row["red_value"]) == (100, "red", 100)


def test_a_season_without_a_breakdown_offers_no_part_boards():
    """2027 before kickoff: the part boards stay in the Noteworthy shape but
    leave the record files, and EPA leaders ranks total EPA alone."""
    y = 2027
    assert not has_breakdown(y) and has_breakdown(2026) and not has_breakdown(2015)
    e = event(f"{y}casj", y)
    ms = played_matches("a", e.key, y, [1, 2, 3], 12, 0)
    o = season(y, [e], ms)
    assert "high_auto_score" in boards_of(o)
    files = season_files(o, live=False)
    assert "high_auto_score" not in files[f"records/{y}/matches"]["boards"]
    assert "high_auto_score" not in files[f"records/{y}/holders"]["holders"]
    teams = files[f"records/{y}/teams"]
    assert list(teams["orders"]["epa_leaders"]) == ["total"]
    assert all(r["parts"] == {} for r in teams["teams"])
    assert files[f"records/{y}/holders"]["holders"]["epa_leaders"]["variant"] == "total"


def test_the_week_and_region_scope():
    e1 = event(f"{Y}casj", Y, week=1, district="ca", ca_half="norcal")
    e2 = event(f"{Y}miket", Y, week=2, state="MI", district="fim")
    o = season(Y, [e1, e2], [
        match("ca", e1.key, Y, [1, 2, 3], [4, 5, 6], 10, 0, 1),
        match("mi", e2.key, Y, [1, 2, 3], [4, 5, 6], 20, 0, 2, elim=True),
    ])
    assert keys(boards_of(o, Scope(week=2))["high_score"]) == ["mi"]
    assert keys(boards_of(o, Scope(state="CA"))["high_score"]) == ["ca"]
    assert keys(boards_of(o, Scope(district="norcal"))["high_score"]) == ["ca"]
    assert keys(boards_of(o, Scope(district="socal"))["high_score"]) == []
    assert keys(boards_of(o, Scope(district="regionals"))["high_score"]) == []
    assert keys(boards_of(o, Scope(elim=True))["high_score"]) == ["mi"]


# ------------------------------------------------------------ team boards


def test_twelve_matches_put_a_team_on_the_team_boards():
    e = event(f"{Y}casj", Y)
    ms = played_matches("a", e.key, Y, [1, 2, 3], MIN_MATCHES - 1, 0)
    orders, rows, _ = team_orders(season(Y, [e], ms))
    assert all(v == [] for board in orders.values() for v in board.values())
    ms += played_matches("b", e.key, Y, [1, 2, 3], 1, 100)
    orders, rows, _ = team_orders(season(Y, [e], ms))
    assert orders["best_records"]["all"] == [1, 2, 3, 91, 92, 93]


def test_best_records_ties_go_to_more_wins_then_the_team_number():
    e = event(f"{Y}casj", Y)
    # Teams 1-3 win 12 of 12; 4-6 win 24 of 24; 91-93 lose all.
    ms = played_matches("a", e.key, Y, [1, 2, 3], 12, 0)
    ms += played_matches("b", e.key, Y, [4, 5, 6], 24, 100)
    orders, _, _ = team_orders(season(Y, [e], ms))
    assert orders["best_records"]["all"][:6] == [4, 5, 6, 1, 2, 3]


def test_a_tie_counts_half_a_win_and_ends_a_streak():
    e = event(f"{Y}casj", Y)
    ms = played_matches("a", e.key, Y, [1, 2, 3], 5, 0)
    ms.append(match("tie", e.key, Y, [1, 2, 3], [91, 92, 93], 50, 50, 10))
    ms += played_matches("b", e.key, Y, [1, 2, 3], 6, 20)
    _, rows, _ = team_orders(season(Y, [e], ms))
    row = {r["team"]: r for r in rows}[1]
    assert (row["w"], row["t"], row["win_rate"]) == (11, 1, round(11.5 / 12 * 100, 1))
    assert row["streak"] == 6 and row["streak_first_name"] == "b0"


def test_a_streak_runs_across_events_in_the_order_played():
    e1, e2 = event(f"{Y}casj", Y), event(f"{Y}casf", Y, week=2)
    ms = played_matches("x", e1.key, Y, [1, 2, 3], 2, 0, won=False)
    ms += played_matches("a", e1.key, Y, [1, 2, 3], 6, 10)
    ms += played_matches("b", e2.key, Y, [1, 2, 3], 6, 100)
    orders, rows, named = team_orders(season(Y, [e1, e2], ms))
    row = {r["team"]: r for r in rows}[1]
    assert (row["streak"], row["streak_events"]) == (12, 2)
    assert (row["streak_first_name"], row["streak_last_name"]) == ("a0", "b5")
    assert (row["streak_first_event"], row["streak_last_event"]) == (e1.key, e2.key)
    assert set(named) == {e1.key, e2.key}
    # The season is not the current one: no run is running.
    assert row["running"] is False


def test_a_streak_still_going_is_running_in_the_current_season(monkeypatch):
    monkeypatch.setattr(constants, "CURR_YEAR", Y)
    e = event(f"{Y}casj", Y)
    ms = played_matches("a", e.key, Y, [1, 2, 3], 12, 0)
    _, rows, _ = team_orders(season(Y, [e], ms))
    assert {r["team"]: r for r in rows}[1]["running"] is True


def test_equal_streaks_go_to_the_one_that_started_earlier():
    e = event(f"{Y}casj", Y)
    ms = played_matches("late", e.key, Y, [4, 5, 6], 12, 100)
    ms += played_matches("early", e.key, Y, [1, 2, 3], 12, 0)
    orders, _, _ = team_orders(season(Y, [e], ms))
    assert orders["win_streaks"]["all"] == [1, 2, 3, 4, 5, 6]


def test_win_rate_against_expectation_ranks_the_top_quarter_by_epa():
    e = event(f"{Y}casj", Y)
    # Twelve teams with 12 matches, EPA falling with the number: the top
    # quarter is 1-3. Teams 1-3 win every match at a 75% chance; 7-9 win
    # half of theirs at a 50% chance.
    ms = played_matches("a", e.key, Y, [1, 2, 3], 12, 0, red_prob=0.75, blue=[4, 5, 6])
    ms += [match(f"b{i}", e.key, Y, [7, 8, 9], [10, 11, 12], 60 if i % 2 else 40, 50, 100 + i)
           for i in range(12)]
    tys = [team_year(t, Y, epa=100.0 - t) for t in range(1, 13)]
    orders, rows, _ = team_orders(season(Y, [e], ms, tys))
    assert orders["win_rate_vs_expected"]["above"] == [1, 2, 3]
    assert orders["win_rate_vs_expected"]["below"] == [1, 2, 3]
    row = {r["team"]: r for r in rows}[1]
    assert row["expected"] == 75.0 and row["win_rate"] == 100.0
    assert row["gap"] == 25.0 and row["extra_wins"] == 3.0
    assert 7 not in {r["team"] for r in rows if r["team"] in orders["win_rate_vs_expected"]["above"]}


def test_placeholder_teams_are_on_no_team_board():
    e = event(f"{Y}casj", Y)
    ms = played_matches("a", e.key, Y, [9999, 9998, 3], 12, 0)
    orders, rows, _ = team_orders(season(Y, [e], ms))
    assert not {9999, 9998} & {r["team"] for r in rows}
    assert orders["most_matches"]["all"] == [3, 91, 92, 93]


def test_epa_leaders_rank_a_part_ties_by_total_epa():
    e = event(f"{Y}casj", Y)
    ms = played_matches("a", e.key, Y, [1, 2, 3], 12, 0)
    tys = [team_year(1, Y, epa=50.0, auto_epa=10.0), team_year(2, Y, epa=60.0, auto_epa=10.0),
           team_year(3, Y, epa=70.0, auto_epa=20.0)]
    orders, rows, _ = team_orders(season(Y, [e], ms, tys))
    # The opponents (91-93) hold 12.5 in auto.
    assert orders["epa_leaders"]["auto"] == [3, 91, 92, 93, 2, 1]
    assert list(orders["epa_leaders"]) == ["auto", "teleop", "endgame", "rp_1", "rp_2"]
    assert {r["team"]: r for r in rows}[1]["parts"]["rp_1"] == 0.5


# ---------------------------------------------------------- region boards


def test_unpredictable_events_need_fifty_matches_and_a_tie_is_a_wrong_pick():
    big, small = event(f"{Y}casj", Y), event(f"{Y}casf", Y)
    ms = [match(f"b{i}", big.key, Y, [1, 2, 3], [4, 5, 6], 60, 40, i, red_prob=0.6)
          for i in range(49)]
    ms.append(match("tie", big.key, Y, [1, 2, 3], [4, 5, 6], 50, 50, 99, red_prob=0.6))
    ms += [match(f"s{i}", small.key, Y, [1, 2, 3], [4, 5, 6], 60, 40, 200 + i) for i in range(10)]
    o = season(Y, [big, small], ms)
    board, medians = unpredictable_events(o[2], list(o[3].values()), ms)
    assert [(r["event"], r["correct"], r["matches"], r["accuracy"], r["teams"])
            for r in board["all"]] == [(big.key, 49, 50, 98.0, 6)]
    assert medians == {"all": 98.0, "offseason": None}


def test_region_boards_count_played_teams_at_home_and_no_placeholder():
    tys = {
        1: team_year(1, Y, epa=90.0, count=5, state="CA"),
        2: team_year(2, Y, epa=80.0, count=5, state="CA", district="ca"),
        3: team_year(3, Y, epa=70.0, count=5, country="Canada", state="ON"),
        4: team_year(4, Y, epa=99.0, count=5, country="Israel", state=None, district="isr"),
        5: team_year(5, Y, epa=200.0, count=0, state="CA"),  # no season match
        9999: team_year(9999, Y, epa=300.0, count=5, state="CA"),
    }
    regions = best_team_by_region(tys)
    assert [(r["kind"], r["country"], r["state"], r["team"], r["teams"]) for r in regions] == [
        ("country", "Israel", None, 4, 1), ("state", "USA", "CA", 1, 2),
        ("state", "Canada", "ON", 3, 1)]
    assert strongest_countries(tys) == []
    rows = districts_vs_regionals(tys)
    assert [(r["district"], r["teams"], r["median"], r["top100"]) for r in rows] == [
        ("isr", 1, 99.0, 1), (None, 2, 80.0, 2), ("ca", 1, 80.0, 1)]


def test_a_team_with_no_country_or_a_us_team_with_no_state_is_in_no_region_row_and_printed(capsys):
    tys = {
        1: team_year(1, Y, epa=90.0, count=5, state="CA"),
        2: team_year(2, Y, epa=99.0, count=5, state=None),  # USA, no state
        3: team_year(3, Y, epa=95.0, count=5, country=None, state=None),
        4: team_year(4, Y, epa=50.0, count=5, country="Canada", state=None),
    }
    assert [(r["kind"], r["country"], r["state"], r["team"]) for r in best_team_by_region(tys)] == [
        ("state", "USA", "CA", 1)]
    printed = capsys.readouterr().out
    for team, what in ((2, "state"), (3, "country"), (4, "state")):
        assert f"RECORDS {Y} region: team {team} has no {what} that season" in printed
    # A US team with no state is still a team of its country; one with no
    # country is in none.
    more = {t: team_year(t, Y, epa=float(t), count=3) for t in range(10, 17)}
    rows = strongest_countries({**tys, **more})
    assert [(r["country"], r["teams"]) for r in rows] == [("USA", 9)]
    assert f"RECORDS {Y} region: team 3 has no country that season; left out of Strongest countries" in (
        capsys.readouterr().out)


def test_strongest_countries_need_eight_teams_and_rank_by_the_best_eight():
    tys = {t: team_year(t, Y, epa=float(t), count=3) for t in range(1, 10)}
    rows = strongest_countries(tys)
    assert [(r["country"], r["teams"], r["best8"], r["median"], r["team"]) for r in rows] == [
        ("USA", 9, 5.5, 5.0, 9)]


# ---------------------------------------------------------------- All time


def test_an_all_time_streak_runs_across_seasons():
    s1, s2 = 2018, 2019
    e1, e2 = event(f"{s1}casj", s1), event(f"{s2}casj", s2)
    ms1 = played_matches("a", e1.key, s1, [1, 2, 3], 3, 0, won=False)
    ms1 += played_matches("b", e1.key, s1, [1, 2, 3], 5, 10)
    ms2 = played_matches("c", e2.key, s2, [1, 2, 3], 7, 0)
    ms2 += played_matches("d", e2.key, s2, [1, 2, 3], 1, 100, won=False)
    summaries = []
    for y, e, ms in ((s1, e1, ms1), (s2, e2, ms2)):
        o = season(y, [e], ms)
        summaries.append(season_summary(y, o[2], season_team_records(y, o[2], ms)))
    orders, rows, names = all_time(list(reversed(summaries)), {
        t.team: t for t in teams_rows([1, 2, 3, 91, 92, 93])})
    row = {r["team"]: r for r in rows}[1]
    assert (row["streak"], row["streak_first_name"], row["streak_last_name"], row["streak_events"]) == (
        12, "b0", "c6", 2)
    assert (row["matches"], row["w"], row["events"]) == (16, 12, 2)
    assert names == {e1.key: e1.name, e2.key: e2.name}
    assert row["running"] is False
    assert orders["best_records"]["all"] == []  # 100 matches needed


def test_an_all_time_streak_ending_now_is_running(monkeypatch):
    monkeypatch.setattr(constants, "CURR_YEAR", 2027)
    y = 2026
    e = event(f"{y}casj", y)
    ms = played_matches("a", e.key, y, [1, 2, 3], 12, 0)
    o = season(y, [e], ms)
    summary = season_summary(y, o[2], season_team_records(y, o[2], ms))
    _, rows, _ = all_time([summary], {t.team: t for t in teams_rows([1, 2, 3, 91, 92, 93])})
    assert {r["team"]: r for r in rows}[1]["running"] is True


# ------------------------------------------------------------- the files


def test_a_season_with_no_match_played_has_empty_boards():
    y = 2027
    e = event(f"{y}casj", y)
    ms = [match("u", e.key, y, [1, 2, 3], [4, 5, 6], None, None, 1, status=MatchStatus.UPCOMING)]
    files = season_files(season(y, [e], ms), live=True)
    holders = files[f"records/{y}/holders"]
    assert holders["played"] is False and "unsettled" in holders
    assert all(h["row"] is None and h["count"] == 0 for h in holders["holders"].values())
    assert all(v == [] for v in files[f"records/{y}/matches"]["boards"].values())


def test_the_first_30_file_holds_the_first_30_of_each_full_order_and_only_their_rows():
    """The team boards' pair: orders cut to 30, rows exactly those named,
    event names cut to them, the same counts in both files."""
    e1, e2 = event(f"{Y}casj", Y), event(f"{Y}casf", Y, week=2)
    groups = [[3 * g + 1, 3 * g + 2, 3 * g + 3] for g in range(14)]
    ms = [
        match(f"g{g}-{i}", (e1, e2)[i % 2].key, Y, groups[g], groups[(g + 1) % 14],
              50 + (g * 7 + i * 13) % 40, 40 + (g * 11 + i * 3) % 50, g * 100 + i)
        for g in range(14)
        for i in range(12)
    ]
    files = season_files(season(Y, [e1, e2], ms), live=False)
    slim, full = files[f"records/{Y}/teams"], files[f"records/{Y}/teams_full"]
    assert len(full["orders"]["best_records"]["all"]) == 42
    for board, variants in full["orders"].items():
        for variant, order in variants.items():
            assert slim["orders"][board][variant] == order[:30], (board, variant)
            assert slim["counts"][board][variant] == full["counts"][board][variant] == len(order)
    named = {t for vs in slim["orders"].values() for ts in vs.values() for t in ts}
    assert [r["team"] for r in slim["teams"]] == [r["team"] for r in full["teams"] if r["team"] in named]
    events = {r[k] for r in slim["teams"] for k in ("streak_first_event", "streak_last_event")}
    assert set(slim["event_names"]) == events - {None}
    assert {k: v for k, v in slim.items() if k not in ("teams", "orders", "counts", "event_names")} == {
        k: v for k, v in full.items() if k not in ("teams", "orders", "counts", "event_names")}


def test_a_past_season_s_files_carry_no_windows_and_name_their_events():
    e = event(f"{Y}casj", Y)
    ms = played_matches("a", e.key, Y, [1, 2, 3], 12, 0)
    files = season_files(season(Y, [e], ms), live=False)
    assert not any("unsettled" in f for f in files.values())
    teams = files[f"records/{Y}/teams"]
    assert teams["event_names"] == {e.key: e.name}
    assert teams["percentiles"]["total_points"]["p99"] == 90.0
    holders = files[f"records/{Y}/holders"]
    assert holders["holders"]["win_streaks"]["row"]["team"] == 1
    assert holders["holders"]["win_streaks"]["count"] == 3  # 91-93 won nothing
    assert holders["event_names"] == {e.key: e.name}
    assert len(holders["holders"]) == 19
