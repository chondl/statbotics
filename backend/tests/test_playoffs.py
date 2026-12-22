"""Playoff names, rounds, chips, alliance list, Win Event (items 1 and 12).

Pure rules over recorded TBA answers (tests/data/tba) and fixed predictions.
"""

from datetime import datetime, timezone

import pytest

import src.tba.read_tba as read_tba
from src.data import playoffs
from src.db.models import Event, Match, TeamEvent
from src.db.models.create import match_dict_to_objs
from src.types.enums import EventStatus, EventType, MatchStatus
from tests.fake_tba import FakeTBA, load, rec


class _Later:
    """The match reader's calendar clock: well after every recorded event, so no recorded
    result is deferred for a missing breakdown."""

    AT = datetime(2027, 6, 1, 12, 0, 0, tzinfo=timezone.utc)

    @classmethod
    def now(cls):
        return cls.AT

    @classmethod
    def naive(cls):
        return cls.AT.replace(tzinfo=None)


@pytest.fixture
def fake(monkeypatch, tmp_path):
    monkeypatch.setattr(read_tba, "clock", _Later)
    return FakeTBA.install(monkeypatch, tmp_path)


def recorded_matches(fake, key, simple=True):
    """The event's recorded matches through the real parser. 2026cancmp is
    recorded with full matches only."""
    simple = simple and key != "2026cancmp"
    path = f"event/{key}/matches/simple" if simple else f"event/{key}/matches"
    fake.answer(f"event/{key}/matches", load(path))
    year = int(key[:4])
    dicts, _ = read_tba.get_event_matches(year, key, 0, cache=False)
    return [match_dict_to_objs(d, year, 1) for d in dicts]


def recorded_event(key, playoff_type, alliances_path=None):
    alliances = read_tba.parse_alliances(load(alliances_path or f"event/{key}/alliances"))
    return Event(
        key=key,
        year=int(key[:4]),
        name=key,
        type=EventType.DISTRICT_CMP,
        status=EventStatus.COMPLETED,
        playoff_type=playoff_type,
        alliances=alliances,
    )


# ---------------------------------------------------------------- names


NAME_TABLE = [
    # year, playoff_type, event, level, set, match -> name, round, bracket
    (2026, 10, "2026cancmp", "qm", 1, 13, "Quals 13", None, None),
    (2026, 10, "2026cancmp", "sf", 4, 1, "Playoff Match 4", "r1", "upper"),
    (2026, 10, "2026cancmp", "sf", 5, 1, "Playoff Match 5", "r2", "lower"),
    (2026, 10, "2026cancmp", "sf", 7, 1, "Playoff Match 7", "r2", "upper"),
    (2026, 10, "2026cancmp", "sf", 10, 1, "Playoff Match 10", "r3", "lower"),
    (2026, 10, "2026cancmp", "sf", 11, 1, "Playoff Match 11", "r4", "upper"),
    (2026, 10, "2026cancmp", "sf", 12, 1, "Playoff Match 12", "r4", "lower"),
    (2026, 10, "2026cancmp", "sf", 13, 2, "Playoff Match 13 (Play 2)", "r5", "lower"),
    (2026, 10, "2026cancmp", "f", 1, 2, "Finals 2", "finals", None),
    (2026, 10, "2026cancmp", "f", 1, 4, "Finals 4 (Overtime)", "finals", None),
    (2026, 11, "2026micmp", "sf", 2, 1, "Playoff Match 2", "r1", "upper"),
    (2026, 11, "2026micmp", "sf", 3, 1, "Playoff Match 3", "r2", "upper"),
    (2026, 11, "2026micmp", "sf", 4, 1, "Playoff Match 4", "r2", "lower"),
    (2026, 11, "2026micmp", "sf", 5, 1, "Playoff Match 5", "r3", "lower"),
    (2026, 9, "2026necmp", "f", 1, 3, "Finals 3", "finals", None),
    (2026, 4, "2026nhmm", "sf", 1, 7, "Round Robin Match 7", "round_robin", None),
    (2022, 4, "2022cmptx", "sf", 1, 15, "Round Robin Match 15", "round_robin", None),
    (2022, 4, "2022cmptx", "f", 1, 1, "Finals 1", "finals", None),
    (2015, 3, "2015casj", "qf", 1, 2, "Quarters 2", "quarters", None),
    (2015, 3, "2015casj", "sf", 1, 6, "Semis 6", "semis", None),
    (2015, 3, "2015casj", "f", 1, 1, "Finals 1", "finals", None),
    (2019, None, "2019casj", "qf", 2, 1, "Quarters 2 Match 1", "quarters", None),
    (2019, None, "2019casj", "sf", 1, 2, "Semis 1 Match 2", "semis", None),
    (2019, None, "2019casj", "f", 1, 1, "Finals 1", "finals", None),
    (2026, 1, "2026x", "ef", 3, 1, "Eighths 3 Match 1", "eighths", None),
]


@pytest.mark.parametrize("year,ptype,event,level,s,m,name,round_,bracket", NAME_TABLE)
def test_name_round_bracket(year, ptype, event, level, s, m, name, round_, bracket):
    assert playoffs.display_name(year, ptype, event, level, s, m) == name
    assert playoffs.playoff_round(ptype, level, s) == (round_, bracket)


def test_recorded_types_match_the_table():
    """The table's playoff types are TBA's for those events."""
    events_2026 = {e["key"]: e for e in load("events/2026")}
    for key, ptype in [("2026cancmp", 10), ("2026micmp", 11), ("2026necmp", 9),
                       ("2026nhmm", 4), ("2026orwv", 11), ("2026cmptx", 10)]:
        assert events_2026[key]["playoff_type"] == ptype
    assert load("event/2022cmptx")["playoff_type"] == 4
    assert load("event/2015casj")["playoff_type"] == 3
    assert load("event/2019casj")["playoff_type"] is None


@pytest.mark.parametrize(
    "key,ptype",
    [("2026cancmp", 10), ("2026cmptx", 10), ("2026micmp", 11), ("2026orwv", 11),
     ("2026necmp", 9), ("2026nhmm", 4), ("2022cmptx", 4), ("2015casj", 3),
     ("2026cc", 10), ("2026txmca", 10)],
)
def test_every_recorded_playoff_match_falls_in_a_group(fake, key, ptype):
    groups = {(g["round"], g["bracket"]) for g in playoffs.playoff_groups(ptype)}
    for m in recorded_matches(fake, key):
        round_, bracket = playoffs.playoff_round(ptype, m.comp_level, m.set_number)
        if not m.elim:
            assert round_ is None
            continue
        assert (round_, bracket) in groups, m.key


def test_groups_in_play_order():
    labels = [g["label"] for g in playoffs.playoff_groups(10)]
    assert labels == [
        "Round 1 · Upper bracket",
        "Round 2 · Lower bracket",
        "Round 2 · Upper bracket",
        "Round 3 · Lower bracket",
        "Round 4 · Upper bracket final",
        "Round 4 · Lower bracket",
        "Round 5 · Lower bracket final",
        "Finals",
    ]
    assert playoffs.playoff_groups(10)[0]["note"] == "loser moves to the lower bracket"
    assert playoffs.playoff_groups(10)[-1]["note"] == "best of three"
    assert [g["round"] for g in playoffs.playoff_groups(11)] == [
        "r1", "r2", "r2", "r3", "finals"
    ]
    assert playoffs.playoff_groups(None) is None


# ---------------------------------------------------------------- alliances


def test_alliances_numbered_list():
    alliances = read_tba.parse_alliances(load("event/2026cancmp/alliances"))
    assert len(alliances) == 8
    assert alliances[0] == {"name": "Alliance 1", "picks": [254, 1323, 6238], "backup": None}
    assert playoffs.chips(alliances) == [f"A{n}" for n in range(1, 9)]
    assert playoffs.is_complete(alliances, 10)
    assert not playoffs.is_division(alliances)


def test_alliances_unnamed_after_the_event():
    """2026isios kept no names even after the event: chips from position."""
    alliances = read_tba.parse_alliances(load("event/2026isios/alliances"))
    assert [a["name"] for a in alliances] == [None] * 8
    assert playoffs.chips(alliances) == [f"A{n}" for n in range(1, 9)]
    assert playoffs.is_complete(alliances, 10)


def test_alliances_null_during_quals():
    assert read_tba.parse_alliances(rec("2026isios", "alliances-20261208T003558")) is None


GOOD_ALLIANCE = {"name": "Alliance 1", "picks": ["frc254", "frc1323"], "backup": None}


@pytest.mark.parametrize(
    "answer",
    [
        "not a list",
        [None],
        [GOOD_ALLIANCE, None],
        [{"name": "Alliance 1", "picks": ["frc254", None]}],
        [{"name": "Alliance 1", "picks": ["frc254", 1323]}],
        [{"name": "Alliance 1", "declines": []}],
        [{"name": "Alliance 1", "picks": "frc254"}],
        [{"name": "Alliance 1", "picks": ["frc254"], "backup": "frc604"}],
        ["frc254"],
    ],
)
def test_an_unreadable_alliance_answer_keeps_the_stored_list(fake, answer, capsys):
    """An odd answer from TBA for one event must not fail the season: the
    event keeps what it has (True), no ETag is kept so the next read asks
    again, and a line names the event."""
    fake.answer("event/2026casj/alliances", answer)
    alliances, etag = read_tba.get_event_alliances("2026casj", None, cache=False)
    assert alliances is True and etag is None
    assert "ALLIANCES UNREADABLE 2026casj" in capsys.readouterr().out


def test_every_recorded_alliance_answer_is_readable():
    import json
    from pathlib import Path

    files = sorted((Path(__file__).parent / "data" / "tba").rglob("*alliances*.json"))
    assert len(files) >= 14
    for f in files:
        read_tba.parse_alliances(json.loads(f.read_text()))


def test_a_readable_alliance_answer_is_still_read(fake):
    fake.answer("event/2026casj/alliances", [GOOD_ALLIANCE])
    alliances, etag = read_tba.get_event_alliances("2026casj", None, cache=False)
    assert alliances == [{"name": "Alliance 1", "picks": [254, 1323], "backup": None}]
    assert etag is not None
    fake.answer("event/2026casj/alliances", None)
    assert read_tba.get_event_alliances("2026casj", None, cache=False)[0] is None


def test_alliances_empty_list_is_none():
    """TBA answers [] at events that played playoffs without uploading a
    selection (2025bc, 2025cmrc, 2025isios, 2025nybal; seen Fri 12-11 on a
    local reprocess of 2025). That is "TBA has none": the event file's
    `alliances` is null, and playoff_team_without_alliance does not count
    every playoff team there."""
    assert read_tba.parse_alliances([]) is None
    event = Event(key="2025bc", year=2025, playoff_type=8, alliances=read_tba.parse_alliances([]))
    assert playoffs.event_file_additions(event, [])["alliances"] is None


def test_alliances_partial_list_during_selection():
    """01:16 Tue 12-08: one alliance holding only its captain. Stored, chip
    from list position, not complete."""
    alliances = read_tba.parse_alliances(rec("2026isios", "alliances-20261208T011601"))
    assert alliances == [{"name": None, "picks": [1690], "backup": None}]
    assert playoffs.chips(alliances) == ["A1"]
    assert not playoffs.is_complete(alliances, 10)
    event = Event(key="2026isios", year=2026, playoff_type=10, alliances=alliances)
    out = playoffs.event_file_additions(event, [])["alliances"]
    assert out == {
        "complete": False,
        "division": False,
        "list": [
            {"number": 1, "name": None, "chip": "A1", "teams": [1690], "backup": None,
             "win_event": None, "record": None}
        ],
    }


def test_alliances_division_chips():
    cmptx = read_tba.parse_alliances(load("event/2026cmptx/alliances"))
    assert playoffs.chips(cmptx) == ["ARC", "CUR", "DAL", "GAL", "HOP", "JOH", "MIL", "NEW"]
    assert playoffs.is_division(cmptx)
    assert [len(a["picks"]) for a in cmptx] == [4] * 8
    assert playoffs.is_complete(cmptx, 10)
    micmp = read_tba.parse_alliances(load("event/2026micmp/alliances"))
    assert playoffs.chips(micmp) == ["DTE", "CON", "HEM", "APT"]
    necmp = read_tba.parse_alliances(load("event/2026necmp/alliances"))
    assert playoffs.chips(necmp) == ["NEW", "BUR"]
    assert playoffs.is_complete(necmp, 9)


def test_division_chips_lengthen_until_unique():
    alliances = [{"name": n, "picks": [], "backup": None} for n in ["Newton", "Newsom", "Curie"]]
    assert playoffs.chips(alliances) == ["NEWT", "NEWS", "CUR"]


def test_backup_robot_belongs_to_its_alliance():
    """Synthesised answer (no recorded event called a backup in): TBA's
    documented shape {"in": team key, "out": team key}."""
    raw = [{"name": "Alliance 1", "picks": ["frc1", "frc2", "frc3"], "declines": [],
            "backup": {"in": "frc604B", "out": "frc3"}}]
    alliances = read_tba.parse_alliances(raw)
    assert alliances[0]["backup"] == {"in": (1 << 16) | 604, "out": 3}
    t2a = playoffs.team_to_alliance(alliances)
    assert t2a[(1 << 16) | 604] == 1
    te = TeamEvent(team=(1 << 16) | 604, event="2026x")
    playoffs.apply_to_team_events(Event(key="2026x", alliances=alliances), [te], [])
    assert (te.elim_alliance, te.is_captain) == ("Alliance 1", False)


def test_team_event_alliance_and_captain_filled():
    """The key bug: elim_alliance / is_captain were never set (string keys
    against integer lookups). Now from the stored list."""
    event = recorded_event("2026cancmp", 10)
    tes = [TeamEvent(team=t, event="2026cancmp") for t in (254, 1323, 6036, 5940, 9999)]
    playoffs.apply_to_team_events(event, tes, [])
    assert [(te.elim_alliance, te.is_captain) for te in tes] == [
        ("Alliance 1", True),
        ("Alliance 1", False),
        ("Alliance 3", True),
        ("Alliance 3", False),
        (None, None),
    ]
    unnamed = recorded_event("2026isios", 10)
    te = TeamEvent(team=1690, event="2026isios")
    playoffs.apply_to_team_events(unnamed, [te], [])
    assert (te.elim_alliance, te.is_captain) == ("Alliance 1", True)


def test_match_chips_and_names_on_recorded_matches(fake):
    event = recorded_event("2026cancmp", 10)
    matches = recorded_matches(fake, "2026cancmp", simple=False)
    playoffs.apply_to_matches(event, matches)
    by_key = {m.key: m for m in matches}
    sf4 = by_key["2026cancmp_sf4m1"]
    assert (sf4.display_name, sf4.playoff_round, sf4.bracket) == ("Playoff Match 4", "r1", "upper")
    assert (sf4.red_alliance, sf4.blue_alliance) == ("A3", "A6")
    qm = by_key["2026cancmp_qm25"]
    assert (qm.display_name, qm.red_alliance, qm.blue_alliance) == ("Quals 25", None, None)
    assert sf4.to_dict()["match_name"] == "Semis 4 Match 1"  # API keeps today's name

    cmptx = recorded_event("2026cmptx", 10)
    cm = recorded_matches(fake, "2026cmptx")
    playoffs.apply_to_matches(cmptx, cm)
    sf1 = {m.key: m for m in cm}["2026cmptx_sf1m1"]
    assert (sf1.red_alliance, sf1.blue_alliance) == ("ARC", "NEW")


@pytest.mark.parametrize("key,ptype", [("2026cancmp", 10), ("2026cmptx", 10),
                                       ("2026micmp", 11), ("2026orwv", 11)])
def test_bracket_routing_matches_recorded_events(fake, key, ptype):
    """Every recorded set is played between the alliances the bracket table
    routes there, given the recorded winners (the 4-alliance routing is the
    observed one: set 3 W1vW2, set 4 L1vL2, set 5 L3vW4)."""
    event = recorded_event(key, ptype)
    matches = recorded_matches(fake, key)
    t2a = playoffs.team_to_alliance(event.alliances)
    set_results, _ = playoffs.played_results(matches, t2a)
    sets, (fin_a, fin_b) = playoffs.BRACKETS[ptype]
    won, lost = {}, {}

    def resolve(src):
        kind, n = src
        return n if kind == "S" else (won[n] if kind == "W" else lost[n])

    played = {}
    for m in matches:
        if m.elim:
            pair = {playoffs.side_alliance(m.get_red(), t2a),
                    playoffs.side_alliance(m.get_blue(), t2a)}
            played[(m.comp_level, m.set_number)] = pair
    for set_number, a, b in sets:
        pair = {resolve(a), resolve(b)}
        assert played[("sf", set_number)] == pair, (key, set_number)
        winner = set_results[set_number]
        won[set_number], lost[set_number] = winner, (pair - {winner}).pop()
    assert played[("f", 1)] == {resolve(fin_a), resolve(fin_b)}


def test_alliance_records(fake):
    event = recorded_event("2026cancmp", 10)
    matches = recorded_matches(fake, "2026cancmp", simple=False)
    records = playoffs.alliance_records(event.alliances, matches)
    # TBA's own playoff record per alliance, from the same recorded answer.
    tba_records = [a["status"]["record"] for a in load("event/2026cancmp/alliances")]
    assert records == tba_records
    assert playoffs.alliance_records(event.alliances, [m for m in matches if not m.elim]) == [None] * 8


# ---------------------------------------------------------------- Win Event

# EPA after qualifications of the 2026cancmp alliance teams, from the mirror's
# event file (fetched Tue 2026-12-08), and the 2026 score_sd; with the site's
# win formula they are the fixed predictions the spec's 99.8% came from.
CANCMP_AFTER_QUALS = {
    254: 360.82, 1323: 332.7, 6238: 131.78, 9470: 250.82, 1678: 271.45, 6665: 25.73,
    6036: 191.66, 5940: 216.0, 3501: 137.63, 3045: 202.11, 581: 211.04, 846: 163.72,
    972: 166.99, 971: 113.77, 3256: 176.52, 8: 159.3, 5026: 187.06, 841: 198.84,
    2813: 180.67, 4698: 195.46, 6962: 110.99, 2073: 156.86, 604: 198.32, 1868: 171.46,
}
SD_2026 = 93.78


def cancmp_p_win():
    alliances = read_tba.parse_alliances(load("event/2026cancmp/alliances"))
    totals = {i + 1: sum(CANCMP_AFTER_QUALS[t] for t in a["picks"][:3])
              for i, a in enumerate(alliances)}

    def p_win(a, b):
        return 1 / (1 + 10 ** (-5 / 8 * (totals[a] - totals[b]) / SD_2026))

    return p_win


def test_win_event_cancmp_alliance_1():
    chances = playoffs.win_event_chances(10, cancmp_p_win())
    assert round(chances[1], 3) == 0.998
    assert sum(chances.values()) == pytest.approx(1.0)
    assert chances[4] < 0.002


def test_win_event_four_alliance_bracket_is_fair_at_even_odds():
    chances = playoffs.win_event_chances(11, lambda a, b: 0.5)
    assert chances == pytest.approx({1: 0.25, 2: 0.25, 3: 0.25, 4: 0.25})


def test_win_event_two_alliance_final_is_best_of_three():
    chances = playoffs.win_event_chances(9, lambda a, b: 0.7 if a == 1 else 0.3)
    assert chances[1] == pytest.approx(0.7**2 + 2 * 0.7**2 * 0.3)
    after_one_loss = playoffs.win_event_chances(9, lambda a, b: 0.7, finals_wins={2: 1})
    assert after_one_loss[1] == pytest.approx(0.7**2)


def test_win_event_fixes_played_sets():
    strong = playoffs.win_event_chances(10, lambda a, b: 1.0 if a < b else 0.0)
    assert strong[1] == pytest.approx(1.0)
    # Alliance 8 beat Alliance 1 in set 1: Alliance 1 drops to the lower bracket.
    upset = playoffs.win_event_chances(10, lambda a, b: 1.0 if a < b else 0.0, {1: 8})
    assert sum(upset.values()) == pytest.approx(1.0)
    assert upset[1] == pytest.approx(1.0)  # still wins every later match
    coin = playoffs.win_event_chances(10, lambda a, b: 0.5)
    coin_upset = playoffs.win_event_chances(10, lambda a, b: 0.5, {1: 8})
    assert coin_upset[8] > coin[8] and coin_upset[1] < coin[1]


def _played(key, red, blue, winner, level="sf", s=1, m=1, t=0):
    return Match(key=key, year=2026, event="2026x", elim=True, comp_level=level,
                 set_number=s, match_number=m, time=t, status=MatchStatus.COMPLETED,
                 red_1=red[0], red_2=red[1], red_3=red[2], blue_1=blue[0], blue_2=blue[1],
                 blue_3=blue[2], red_dq="", red_surrogate="", blue_dq="", blue_surrogate="",
                 winner=winner)


def test_event_predictions_rules():
    alliances = read_tba.parse_alliances(load("event/2026cancmp/alliances"))
    calls = []

    def predictor(event, red, blue):
        calls.append((tuple(red), tuple(blue)))
        total = lambda ts: sum(CANCMP_AFTER_QUALS[t] for t in ts)  # noqa: E731
        p = 1 / (1 + 10 ** (-5 / 8 * (total(red) - total(blue)) / SD_2026))
        return total(red) * 0.6, total(blue) * 0.6, p

    event = Event(key="2026cancmp", year=2026, playoff_type=10, alliances=alliances,
                  status=EventStatus.ONGOING)
    win_event, round_1 = playoffs.event_predictions(event, [], predictor, live=True)
    assert round(win_event[0], 3) == 0.998
    assert [(r["set_number"], r["red"], r["blue"]) for r in round_1] == [
        (1, 1, 8), (2, 4, 5), (3, 2, 7), (4, 3, 6)
    ]
    assert round_1[0]["red_win_prob"] > 0.9
    assert (254, 1323, 6238) in [c[0] for c in calls]

    assert playoffs.event_predictions(event, [], predictor, live=False) == (None, None)
    partial = Event(key="2026x", year=2026, playoff_type=10, alliances=alliances[:7])
    assert playoffs.event_predictions(partial, [], predictor, live=True) == (None, None)
    other_format = Event(key="2026x", year=2026, playoff_type=4, alliances=alliances)
    assert playoffs.event_predictions(other_format, [], predictor, live=True) == (None, None)
    finals = [_played(f"2026x_f1m{i}", [254, 1323, 6238], [9470, 1678, 6665], "red",
                      level="f", m=i, t=i) for i in (1, 2)]
    assert playoffs.event_predictions(event, finals, predictor, live=True) == (None, None)


def test_fielded_teams_reads_the_latest_match_in_the_season_s_order():
    """The robots an alliance is predicted to field come from its latest
    match in the season's order, the order every sequence reader uses
    (``match_order``): in the 8-alliance double elimination bracket sets go in
    set order, so ``sf7`` timed before ``sf1`` is still the later match."""
    from src.data import match_order as mo
    from src.data.utils import create_objs

    alliances = [{"picks": [10 * a + 1, 10 * a + 2, 10 * a + 3, 10 * a + 4]} for a in range(1, 9)]
    event = Event(key="2026x", year=2026, playoff_type=10, alliances=alliances,
                  start_date="2026-03-12", end_date="2026-03-15", status=EventStatus.ONGOING)
    t = 1773532800  # 2026-03-15 00:00 UTC
    sf1 = _played("2026x_sf1m1", [11, 12, 13], [81, 82, 83], "red", s=1, t=t + 100)
    sf7 = _played("2026x_sf7m1", [11, 12, 14], [41, 42, 43], "red", s=7, t=t + 50)
    matches = [sf1, sf7]
    t2a = playoffs.team_to_alliance(alliances)
    assert playoffs.fielded_teams(alliances[0], 1, event, matches, t2a) == [11, 12, 14]
    objs = create_objs(2026)
    objs[2][event.key] = event
    objs[4].update({m.key: m for m in matches})
    season = [m.key for m in mo.season_order(objs)]
    assert [m.key for m in mo.in_event_order(matches, event)] == season == ["2026x_sf1m1", "2026x_sf7m1"]


def test_event_file_additions_complete_list():
    alliances = read_tba.parse_alliances(load("event/2026cancmp/alliances"))
    event = Event(key="2026cancmp", year=2026, playoff_type=10, alliances=alliances,
                  win_event=[0.998, 0.001] + [0.0002] * 6,
                  round_1_predictions=[{"set_number": 1, "red": 1, "blue": 8,
                                        "red_score": 1.0, "blue_score": 0.5,
                                        "red_win_prob": 0.9}])
    out = playoffs.event_file_additions(event, [])
    assert out["alliances"]["complete"] is True
    assert out["alliances"]["list"][0]["win_event"] == 0.998
    assert out["alliances"]["list"][0]["chip"] == "A1"
    assert out["round_1_predictions"][0]["red"] == 1
    assert out["playoff_groups"][0]["round"] == "r1"
    nothing = playoffs.event_file_additions(Event(key="2009x", year=2009), [])
    assert nothing == {"alliances": None, "playoff_groups": None, "round_1_predictions": None}
