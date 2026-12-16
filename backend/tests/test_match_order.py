"""The season's order (``src/data/match_order.py``; owner decisions Tue
2026-12-15), computed where it is needed and never stored: ``Match.time``
stays TBA's time, which the API and the files publish.

The rule, as invariants, each tested here with real TBA answers:

1. Within an event the schedule decides what it knows: qualification
   matches by number, rounds in turn, a set's matches by number, sets started
   in set order. TBA's times decide only the rest (which set's second match
   comes first), so two-match series (2026azrl) and best-of-three brackets keep
   TBA's order.
2. The matches whose times agree with that order keep them; one wrong time
   moves only itself (2024new with qm1 timed after Einstein).
3. No match is placed outside its event's frame (its dates widened by three
   days, inside its season's year).
4. The same matches give the same order, in full and partial cycles alike.

The health check ``match_order`` fails for a match outside its frame, an
event out of its schedule, or a team's matches at an event rated after its
matches at an event that starts on or after the first one's last day.
"""

import calendar
import copy
from datetime import datetime

import pytest

import src.data.tba as data_tba
import src.tba.read_tba as read_tba
from src.data import invariants_event as inv
from src.data import match_order as mo
from src.data import wins
from src.data.avg import process_year as process_year_avg
from src.data.epa.main import process_year as process_year_epa
from src.data.utils import create_objs
from src.db.models import Event
from src.db.models.create import match_dict_to_objs
from tests.fake_tba import FakeTBA, load

DAY = 86400


def day(s: str) -> int:
    return calendar.timegm(datetime.strptime(s, "%Y-%m-%d").timetuple())


def event(key, start, end, year=None):
    return Event(key=key, year=year or int(key[:4]), start_date=start, end_date=end, time=day(start))


def read(monkeypatch, tmp_path, key, ev, year=None):
    """An event's matches as the ingest stores them (production's reader)."""
    year = year or int(key[:4])
    FakeTBA.install(monkeypatch, tmp_path / key)
    dicts, _ = read_tba.get_event_matches(year, key, ev.time, cache=False)
    return [match_dict_to_objs(d, year, 1) for d in dicts]


def objs_of(year, events_and_matches):
    objs = create_objs(year)
    for ev, ms in events_and_matches:
        objs[2][ev.key] = ev
        for m in ms:
            objs[4][m.key] = m
    return objs


def names(objs):
    return [m.key.split("_")[1] for m in mo.season_order(objs)]


def check(objs, year):
    return inv.match_order(objs, year)[0]


# ------------------------------------------------- within an event


def test_2019isde3_qualifications_keep_their_numbers_and_playoffs_follow(monkeypatch, tmp_path):
    """Qualification matches 33 to 57 timed twelve hours late: the order is
    the schedule's; the playoffs, whose times now come before those
    qualifications, are placed after them, and the stored times are TBA's."""
    ev = event("2019isde3", "2019-03-11", "2019-03-12")
    ms = read(monkeypatch, tmp_path, "2019isde3", ev)
    tba = {d["key"]: d["time"] for d in load("event/2019isde3/matches")}
    assert all(m.time == tba[m.key] for m in ms)  # the published time is TBA's
    order = names(objs_of(2019, [(ev, ms)]))
    quals = [k for k in order if k.startswith("qm")]
    assert quals == [f"qm{n}" for n in range(1, len(quals) + 1)]
    assert order[: len(quals)] == quals
    assert check(objs_of(2019, [(ev, ms)]), 2019).count == 0


@pytest.mark.parametrize("key,start,end,first_playoff_after", [
    ("2024micmp2", "2024-04-04", "2024-04-06", "qm80"),  # playoffs timed a day early
    ("2006nh", "2006-03-02", "2006-03-04", "qm78"),  # playoffs timed in 1900
    ("2025alhu", "2025-03-12", "2025-03-15", "qm81"),  # qm59-81 keep Saturday times
])
def test_playoffs_follow_every_qualification_match(monkeypatch, tmp_path, key, start, end, first_playoff_after):
    ev = event(key, start, end)
    ms = read(monkeypatch, tmp_path, key, ev)
    objs = objs_of(int(key[:4]), [(ev, ms)])
    order = names(objs)
    assert order.index(first_playoff_after) == max(i for i, k in enumerate(order) if k.startswith("qm"))
    assert all(not k.startswith("qm") for k in order[order.index(first_playoff_after) + 1:])
    assert check(objs, int(key[:4])).count == 0


def test_2026azrl_two_match_series_keep_tba_s_order(monkeypatch, tmp_path):
    """Each set played as two matches, round by round (sf1m1 … sf4m1, then
    sf1m2 …): TBA's times agree with the schedule's rules, so every time is
    kept and nothing is noted."""
    ev = event("2026azrl", "2026-10-23", "2026-10-24")
    ms = read(monkeypatch, tmp_path, "2026azrl", ev)
    objs = objs_of(2026, [(ev, ms)])
    keys, placed = mo.season_placement(objs)
    assert placed == {}
    by_time = [m.key for m in sorted(ms, key=lambda m: (m.time, m.key))]
    assert [m.key for m in mo.season_order(objs)] == by_time
    assert check(objs, 2026).count == 0


def test_a_replay_keeps_its_slot(monkeypatch, tmp_path):
    """2024lake qm13, replayed two hours after its slot: one record with the
    slot's time and the replay's result, rated in its slot."""
    ev = event("2024lake", "2024-04-03", "2024-04-06")
    order = names(objs_of(2024, [(ev, read(monkeypatch, tmp_path, "2024lake", ev))]))
    assert order.index("qm12") < order.index("qm13") < order.index("qm14")


@pytest.mark.parametrize("playoff_type,expected", [
    # 8-alliance double elimination: set numbers are the play order.
    (10, ["qm1", "sf9m1", "sf9m2", "sf10m1", "f1m1"]),
    # Any other format: a round's sets by TBA's time, a set's matches by number.
    (11, ["qm1", "sf10m1", "sf9m1", "sf9m2", "f1m1"]),
])
def test_playoff_sets_follow_the_bracket_only_where_it_is_known(playoff_type, expected):
    from src.db.models import Match
    from src.types.enums import CompLevel

    ev = event("2025xx", "2025-03-12", "2025-03-15")
    ev.playoff_type = playoff_type
    t = day("2025-03-14")
    ms = [Match(key=f"2025xx_{k}", year=2025, event="2025xx", comp_level=lv, set_number=s, match_number=n,
                time=t + dt, elim=lv != CompLevel.QUAL, red_1=1, red_2=2, red_3=3, blue_1=4, blue_2=5, blue_3=6,
                red_dq="", blue_dq="", red_surrogate="", blue_surrogate="")
          for k, lv, s, n, dt in [("qm1", CompLevel.QUAL, 1, 1, 0), ("sf9m1", CompLevel.SEMI, 9, 1, 100),
                                  ("sf10m1", CompLevel.SEMI, 10, 1, 90), ("sf9m2", CompLevel.SEMI, 9, 2, 80),
                                  ("f1m1", CompLevel.FINAL, 1, 1, 50)]]
    objs = objs_of(2025, [(ev, ms)])
    assert names(objs) == expected
    assert check(objs, 2025).count == 0


# --------------------------------------------- one wrong time, the frame


@pytest.mark.parametrize("wrong", ["qm1", "qm60"])
def test_one_wrong_time_moves_only_itself(monkeypatch, tmp_path, wrong):
    """The reviewer's case: Newton (2024new) with one match timed Sunday
    noon, after Einstein's last match. Every other division match keeps its
    time, the whole division is still rated before Einstein, and the teams
    that play both are rated in the order of the events."""
    new_ev = event("2024new", "2024-04-17", "2024-04-20")
    ein_ev = event("2024cmptx", "2024-04-20", "2024-04-20")
    new = read(monkeypatch, tmp_path, "2024new", new_ev)
    ein = read(monkeypatch, tmp_path, "2024cmptx", ein_ev)
    for m in new:
        if m.key == f"2024new_{wrong}":
            m.time = day("2024-04-21") + 12 * 3600
    objs = objs_of(2024, [(new_ev, new), (ein_ev, ein)])
    keys, placed = mo.season_placement(objs)
    assert placed == {"2024new": 1}
    order = [m.event for m in mo.season_order(objs)]
    assert order.index("2024cmptx") > max(i for i, e in enumerate(order) if e == "2024new")
    quals = [k for k in names(objs) if k.startswith("qm")]  # Einstein has none
    assert quals.index(wrong) == int(wrong[2:]) - 1  # in its numbered slot
    assert check(objs, 2024).count == 0


def test_a_division_whose_times_all_fall_after_einstein_fails_the_check(monkeypatch, tmp_path):
    """A whole division timed a day late (inside its frame, consistent with
    itself) is kept as timed, so its teams' division matches would be rated
    after their Einstein matches: the check fails, naming them."""
    new_ev = event("2024new", "2024-04-17", "2024-04-20")
    ein_ev = event("2024cmptx", "2024-04-20", "2024-04-20")
    new = read(monkeypatch, tmp_path, "2024new", new_ev)
    ein = read(monkeypatch, tmp_path, "2024cmptx", ein_ev)
    for m in new:
        m.time += DAY
    r = check(objs_of(2024, [(new_ev, new), (ein_ev, ein)]), 2024)
    assert r.count >= 1 and all(e.startswith("2024new_") for e in r.examples)


def test_which_events_a_team_must_finish_first():
    """Divisions before Einstein and district championship divisions before
    their finals (in-season, same last day); any event before one that starts
    after it ends; not two off-season events on one day, where TBA lists 5125
    at both 2025mogw and 2025witw on 10-11."""
    from src.types.enums import EventType

    def ev(key, start, end, t):
        e = event(key, start, end)
        e.type = t
        return e

    division = ev("2024new", "2024-04-17", "2024-04-20", EventType.CHAMPS_DIV)
    einstein = ev("2024cmptx", "2024-04-20", "2024-04-20", EventType.EINSTEIN)
    assert inv._comes_before(division, einstein) and not inv._comes_before(einstein, division)
    mogw = ev("2025mogw", "2025-10-10", "2025-10-11", EventType.OFFSEASON)
    witw = ev("2025witw", "2025-10-11", "2025-10-11", EventType.OFFSEASON)
    assert not inv._comes_before(mogw, witw) and not inv._comes_before(witw, mogw)
    week1 = ev("2025abc", "2025-03-01", "2025-03-02", EventType.REGIONAL)
    week2 = ev("2025def", "2025-03-08", "2025-03-09", EventType.REGIONAL)
    assert inv._comes_before(week1, week2) and not inv._comes_before(week2, week1)


def test_a_time_at_the_frame_s_end_keeps_what_follows_inside_the_frame():
    """The matches after one timed at the frame's last second, and an event
    on 12-31 whose first match is at 23:59:59, stay inside the frame and the
    year."""
    from src.db.models import Match
    from src.types.enums import CompLevel

    for key, start, end in (("2025xx", "2025-03-12", "2025-03-15"), ("2025yy", "2025-12-31", "2025-12-31")):
        ev = event(key, start, end)
        first, last = mo.frame(2025, ev)
        ms = [Match(key=f"{key}_qm{n}", year=2025, event=key, comp_level=CompLevel.QUAL, set_number=1,
                    match_number=n, time=last if n == 1 else None, elim=False)
              for n in range(1, 6)]
        keys, _ = mo.season_placement(objs_of(2025, [(ev, ms)]))
        assert all(first <= k[0] <= last for k in keys.values())
        assert len(set(keys.values())) == 5


# --------------------------------------------------- the pipeline


@pytest.fixture
def fake(monkeypatch, tmp_path):
    return FakeTBA.install(monkeypatch, tmp_path)


def _freeze(monkeypatch):
    when = datetime(2026, 12, 15, 12, 0)

    class Frozen(datetime):
        @classmethod
        def now(cls, tz=None):
            return when

    monkeypatch.setattr(read_tba, "datetime", Frozen)
    monkeypatch.setattr(data_tba, "datetime", Frozen)
    monkeypatch.setattr(inv, "_now_ms", lambda: calendar.timegm(when.utctimetuple()) * 1000)


def _rate(objs):
    as_week_1 = [copy.copy(x) for x in objs[4].values()]
    for x in as_week_1:
        x.week = 1
    objs = (process_year_avg(objs[0], as_week_1), *objs[1:])
    return process_year_epa(wins.process_year(objs), {})


def test_2025alhu_playoffs_are_predicted_from_the_epa_after_qualifications(monkeypatch, fake):
    """The real 2025alhu answer (qualification matches 55 to 81 and every
    playoff match) through the ingest, the EPA replay and the checks. Shows
    what no unit test can: that the replay and the checks read the same
    order, so each playoff team's first playoff match is predicted from its
    EPA after its last qualification match, while every stored time is still
    TBA's."""
    matches = load("event/2025alhu/matches")
    fake.answer("events/2025", load("events/2025"))
    teams = sorted({t for x in matches for s in ("red", "blue") for t in x["alliances"][s]["team_keys"]})
    fake.answer("event/2025alhu/teams/simple", [{"key": t} for t in teams])
    _freeze(monkeypatch)
    _, objs = data_tba.process_year(2025, [], create_objs(2025), partial=False, cache=False)
    objs = _rate(objs)
    ms = objs[4]
    tba = {d["key"]: d["time"] for d in matches}
    assert {k: m.time for k, m in ms.items()} == tba
    results = {r.name: r for c in inv.INVARIANTS for r in c(objs, 2025)}
    assert (results["epa_pre_elim_mismatch"].count, results["match_order"].count) == (0, 0)
    assert results["match_order"].noted == ("2025alhu",)
    qm81, sf1 = ms["2025alhu_qm81"], ms["2025alhu_sf1m1"]
    assert sf1.pre_epas["10011"]["epa"] == pytest.approx(qm81.epas["10011"]["epa"])
    assert objs[3]["10011_2025alhu"].epa_pre_elim == pytest.approx(qm81.epas["10011"]["epa"], abs=0.01)


def test_a_match_of_a_shape_the_reader_cannot_read_does_not_stop_its_event(fake, failures_seen):
    """A match with no alliances and no key, set or match number is left out
    and named (``tba-unreadable``); the event's other matches are read with
    TBA's times."""
    from src import failures

    good = [x for x in load("event/2025alhu/matches") if x["key"] == "2025alhu_qm81"]
    fake.answer("event/2025alhu/matches", good + [{"comp_level": "qm"}, {"comp_level": "qm", "alliances": None}])
    with failures.run("tick"):
        dicts, _ = read_tba.get_event_matches(2025, "2025alhu", day("2025-03-12"), cache=False)
    assert [(d["key"], d["time"]) for d in dicts] == [("2025alhu_qm81", good[0]["time"])]
    assert ("tick", "fail", "tba-unreadable", "2025alhu") in [s[:4] for s in failures_seen]


def test_a_records_streak_follows_the_season_s_order_not_2025alhu_s_mistyped_times(monkeypatch, tmp_path):
    """2025alhu's qualification matches 59 to 81 keep Saturday times though
    played Friday: by time they fall among the playoffs. A team's runs of wins
    on the Records boards follow the season's order (the schedule), so the
    mistyped times neither break a run nor make one."""
    from src.site.records_teams import runs, season_team_records
    from src.types.enums import MatchStatus

    ev = event("2025alhu", "2025-03-12", "2025-03-15")
    ms = read(monkeypatch, tmp_path, "2025alhu", ev)
    for m in ms:
        m.epa_win_prob = 0.5
    played = [m for m in ms if m.status == MatchStatus.COMPLETED and m.winner is not None]
    records = season_team_records(2025, {ev.key: ev}, ms)
    order = mo.in_event_order(played, ev)
    by_time = sorted(played, key=lambda m: (m.time, m.key))
    assert order != by_time  # the mistyped block reorders by time

    def result(m, team):
        side = "red" if team in m.get_red() else "blue"
        return "W" if m.winner.value == side else "T" if m.winner.value == "tie" else "L"

    def seq(ordered, team):
        return [(m, result(m, team)) for m in ordered if team in m.get_red() + m.get_blue()]

    differ = 0
    for team, rec in records.items():
        expected = runs(seq(order, team), lambda m: 0)
        got = {k: rec[k] for k in ("best", "prefix", "suffix")}
        strip = lambda r: None if r is None else {k: v for k, v in r.items() if k != "start"}  # noqa: E731
        assert {k: strip(v) for k, v in got.items()} == {k: strip(expected[k]) for k in got}, team
        differ += strip(runs(seq(by_time, team), lambda m: 0)["best"]) != strip(expected["best"])
    assert differ > 0  # by Match.time some team's longest run would be another


def test_partial_and_full_cycles_order_2026_alike(monkeypatch, fake, trailing_open):
    """2026's events with odd times (2026miwyo's untimed finals, 2026azrl's
    two-match series): a full cycle and the partial cycle after it give the
    same order, and the check passes after each, so the trailing season needs
    no reprocess after the ship."""
    from tests.test_settled_events import serve

    serve(fake, ["2026miwyo", "2026azrl"])
    _freeze(monkeypatch)
    teams: list = []
    new_teams, objs = data_tba.process_year(2026, teams, create_objs(2026), partial=False, cache=False)
    teams.extend(new_teams)
    full = mo.season_keys(objs)
    full_events = _each_event_s_order(objs)
    assert check(objs, 2026).count == 0
    _, objs = data_tba.process_year(2026, teams, objs, partial=True, cache=False)
    assert mo.season_keys(objs) == full
    assert _each_event_s_order(objs) == full_events
    assert check(objs, 2026).count == 0


def _each_event_s_order(objs):
    """Each event's matches as ``in_event_order`` gives them to the playoff
    readers (``playoffs.fielded_teams``, ``apply_to_team_events``), checked
    to be the season's order restricted to the event."""
    season = mo.season_order(objs)
    out = {}
    for key, ev in objs[2].items():
        ms = [m for m in objs[4].values() if m.event == key]
        order = [m.key for m in mo.in_event_order(ms, ev)]
        assert order == [m.key for m in season if m.event == key], key
        out[key] = order
    return out
