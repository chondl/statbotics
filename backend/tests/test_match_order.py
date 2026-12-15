"""Within an event, the mirror orders matches by round: every match of a later
round is placed after the event's latest match of an earlier round
(``read_tba.match_times``). TBA's ``time`` is the scheduled time, and the
schedule is not always kept up to date:

- 2025alhu (Rocket City Regional): qualification matches 59 to 81 were played
  on Friday evening, ahead of the schedule, but TBA keeps Saturday-morning
  times for them, interleaved with the playoff matches (sf1m1 at 14:00 UTC,
  qm61 at 14:08, sf2m1 at 14:09, ...). Placed by those times, the EPA replay
  rated playoff matches before the last qualification matches, so the playoffs
  were predicted from an EPA missing up to 23 qualification matches and
  ``epa_pre_elim_mismatch`` failed for all 25 playoff teams.
- 2024micmp2: the playoff matches keep Friday times, a day before they were
  played, among the qualification matches.
- 2006nh: the playoff matches are timed 1900-01-01.
- 2026miwyo: the finals have no time (tests/test_settled_events.py).
"""

import calendar
import copy
from datetime import datetime

import pytest

import src.data.tba as data_tba
import src.tba.read_tba as read_tba
from src.data import invariants_event as inv
from src.data import wins
from src.data.avg import process_year as process_year_avg
from src.data.epa.main import process_year as process_year_epa
from src.data.utils import create_objs
from tests.fake_tba import FakeTBA, load

ALHU = "2025alhu"
START = 1_741_737_600  # 2025-03-12 00:00 UTC


def m(key, level, set_number, match_number, time):
    return {"key": key, "comp_level": level, "set_number": set_number,
            "match_number": match_number, "time": time}


# ----------------------------------------------------------- the rule alone


def test_times_in_round_order_are_kept():
    ms = [m("qm1", "qm", 1, 1, START + 100), m("qm2", "qm", 1, 2, START + 200),
          m("sf1m1", "sf", 1, 1, START + 300), m("f1m1", "f", 1, 1, START + 400)]
    assert read_tba.match_times(ms, START) == {
        "qm1": START + 100, "qm2": START + 200, "sf1m1": START + 300, "f1m1": START + 400
    }


def test_a_round_timed_before_an_earlier_rounds_match_is_placed_after_it():
    """2025alhu's shape: qualification matches keep times after the first
    playoff matches'. The playoff rounds are placed after the latest
    qualification match, each round after the one before, in bracket order."""
    ms = [m("qm1", "qm", 1, 1, START + 100), m("sf1m1", "sf", 1, 1, START + 150),
          m("qm2", "qm", 1, 2, START + 200), m("sf2m1", "sf", 1, 2, START + 250),
          m("f1m1", "f", 1, 1, START + 260), m("f1m2", "f", 1, 2, START + 900)]
    t = read_tba.match_times(ms, START)
    assert t["qm1"] == START + 100 and t["qm2"] == START + 200  # kept
    assert t["qm2"] < t["sf1m1"] < t["sf2m1"] < t["f1m1"] < t["f1m2"]


def test_playoffs_timed_a_day_early_are_placed_after_the_qualifications():
    """2024micmp2's shape: the playoff matches keep a time among the
    qualification matches, one at the same second as one of them."""
    ms = [m("qm20", "qm", 1, 20, START + 1000), m("sf1m1", "sf", 1, 1, START + 1000),
          m("qm21", "qm", 1, 21, START + 1480), m("sf2m1", "sf", 2, 1, START + 1540)]
    t = read_tba.match_times(ms, START)
    assert t["qm21"] < t["sf1m1"] < t["sf2m1"]


def test_playoffs_timed_in_1900_are_placed_after_the_qualifications():
    """2006nh's shape: every playoff match timed 1900-01-01."""
    ms = [m("qm1", "qm", 1, 1, START + 100), m("qm78", "qm", 1, 78, START + 9000),
          m("qf1m1", "qf", 1, 1, -2208971040), m("sf1m1", "sf", 1, 1, -2208971040),
          m("f1m1", "f", 1, 1, -2208971040)]
    t = read_tba.match_times(ms, START)
    assert t["qm78"] < t["qf1m1"] < t["sf1m1"] < t["f1m1"]


def test_untimed_matches_are_placed_after_the_earlier_rounds():
    """2026miwyo's shape, and untimed qualification matches from the event's
    start, as before."""
    ms = [m("qm1", "qm", 1, 1, None), m("qm2", "qm", 1, 2, START + 500),
          m("sf5m1", "sf", 5, 1, START + 900), m("f1m1", "f", 1, 1, None),
          m("f1m2", "f", 1, 2, None)]
    t = read_tba.match_times(ms, START)
    assert t["qm1"] == START + 1
    assert t["sf5m1"] == START + 900
    assert t["sf5m1"] < t["f1m1"] < t["f1m2"]


# --------------------------------------------- 2025alhu through the pipeline


@pytest.fixture
def fake(monkeypatch, tmp_path):
    return FakeTBA.install(monkeypatch, tmp_path)


def test_2025alhu_playoffs_are_predicted_from_the_epa_after_qualifications(monkeypatch, fake):
    """The real 2025alhu answer (qualification matches 55 to 81 and every
    playoff match) through the mirror's ingest, EPA replay and
    health check. Shows what no unit test can: that the times the reader
    gives are the order the replay rates in and the check reads, so each
    playoff team's first playoff match is predicted from its EPA after its
    last qualification match, and the strict in-season check passes."""
    matches = load(f"event/{ALHU}/matches")
    fake.answer("events/2025", load("events/2025"))
    fake.answer(f"event/{ALHU}/matches", matches)
    teams = sorted({t for x in matches for s in ("red", "blue") for t in x["alliances"][s]["team_keys"]})
    fake.answer(f"event/{ALHU}/teams/simple", [{"key": t} for t in teams])

    when = datetime(2026, 12, 15, 12, 0)

    class Frozen(datetime):
        @classmethod
        def now(cls, tz=None):
            return when

    monkeypatch.setattr(read_tba, "datetime", Frozen)
    monkeypatch.setattr(data_tba, "datetime", Frozen)
    monkeypatch.setattr(inv, "_now_ms", lambda: calendar.timegm(when.utctimetuple()) * 1000)

    _, objs = data_tba.process_year(2025, [], create_objs(2025), partial=False, cache=False)
    as_week_1 = [copy.copy(x) for x in objs[4].values()]
    for x in as_week_1:
        x.week = 1
    objs = (process_year_avg(objs[0], as_week_1), *objs[1:])
    objs = process_year_epa(wins.process_year(objs), {})

    ms = objs[4]
    assert len(ms) == 42  # the recording keeps qm55 onwards
    # The qualification matches all come before the first playoff match.
    last_qual = max(x.time for x in ms.values() if not x.elim)
    first_playoff = min(x.time for x in ms.values() if x.elim)
    assert last_qual < first_playoff
    assert ms[f"{ALHU}_qm81"].time == 1742056860  # TBA's time, kept
    assert ms[f"{ALHU}_sf1m1"].time < ms[f"{ALHU}_sf13m1"].time < ms[f"{ALHU}_f1m1"].time < ms[f"{ALHU}_f1m2"].time

    result = {r.name: r for r in inv.epa_pre_elim_mismatch(objs, 2025)}["epa_pre_elim_mismatch"]
    assert (result.count, result.examples) == (0, [])
    # 10011 last played a qualification match in qm81; its first playoff
    # match, sf1m1, is predicted from the EPA qm81 left it with.
    qm81, sf1 = ms[f"{ALHU}_qm81"], ms[f"{ALHU}_sf1m1"]
    assert "10011" in qm81.epas and "10011" in sf1.pre_epas
    assert sf1.pre_epas["10011"]["epa"] == pytest.approx(qm81.epas["10011"]["epa"])
    assert objs[3][f"10011_{ALHU}"].epa_pre_elim == pytest.approx(qm81.epas["10011"]["epa"], abs=0.01)
