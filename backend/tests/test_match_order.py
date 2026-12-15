"""The order of an event's matches, and their place in the season's order
(``read_tba.match_times``; owner decisions Tue 2026-12-15).

The rule, as invariants:

1. Within an event the order is the schedule's, never the times': the
   qualification matches by match number, then each playoff round in bracket
   order (by match then set number up to 2022, best-of-three brackets; by set
   then match number from 2023, double elimination).
2. A match's place in the season's order (``Match.time``) is TBA's scheduled
   ``time`` where that time lies inside the event's frame and after the
   match before it in that order; any other match is placed one second after
   the match before it. So no match leaves its event's frame or its season.
3. The frame: the event's dates widened by three days, inside its season's
   year (TBA's dates themselves are wrong by up to 2.3 days at 2019nyli2).
4. The season's order is total: time, then match key.

TBA's ``time`` is typed by people and goes wrong in blocks; the match number
does not (in every season the mirror holds, scheduled times follow the match
number at all but four events, by one mistyped match each):

- 2025alhu: qualification matches 59 to 81, played Friday evening, keep
  Saturday times among the playoff matches.
- 2024micmp2: the playoff matches carry Friday times, a day early.
- 2019isde3: qualification matches 33 to 57 are timed twelve hours late.
- 2006nh: the playoff matches are timed 1900-01-01.
- 2026miwyo: the finals have no time (tests/test_settled_events.py).
- 2024lake: qm13 was replayed two hours after its slot; TBA keeps its slot's
  time and the replay's result, and the mirror rates it in its slot.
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
from src.db.models import Event, Match
from src.types.enums import CompLevel
from tests.fake_tba import FakeTBA, load

ALHU = "2025alhu"


def day(s: str) -> int:
    return calendar.timegm(datetime.strptime(s, "%Y-%m-%d").timetuple())


START = day("2025-03-12")
END = day("2025-03-15")


def m(key, level, set_number, match_number, time):
    return {"key": key, "comp_level": level, "set_number": set_number,
            "match_number": match_number, "time": time}


def order(times):
    return [k for k, _ in sorted(times.items(), key=lambda kv: (kv[1], kv[0]))]


# ----------------------------------------------------------- the rule alone


def test_times_in_schedule_order_inside_the_frame_are_kept():
    ms = [m("qm1", "qm", 1, 1, START + 100), m("qm2", "qm", 1, 2, START + 200),
          m("sf1m1", "sf", 1, 1, START + 300), m("f1m1", "f", 1, 1, START + 400)]
    p = read_tba.match_times(ms, 2025, START, END)
    assert p.times == {"qm1": START + 100, "qm2": START + 200, "sf1m1": START + 300, "f1m1": START + 400}
    assert p.overridden() == {}


def test_qualification_matches_follow_their_numbers_not_their_times():
    """2019isde3's shape: a block of qualification matches timed twelve hours
    late; and one mistyped time inside the qualifications."""
    ms = [m("qm1", "qm", 1, 1, START + 100), m("qm2", "qm", 1, 2, START + 50),
          m("qm3", "qm", 1, 3, START + 300), m("qf1m1", "qf", 1, 1, START + 200)]
    p = read_tba.match_times(ms, 2025, START, END)
    assert order(p.times) == ["qm1", "qm2", "qm3", "qf1m1"]
    assert p.times["qm1"] == START + 100 and p.times["qm3"] == START + 300
    assert p.overridden() == {"out of order": 2}


def test_playoffs_follow_the_bracket_not_their_times():
    """2023 on, double elimination: set then match (sf9m2 replays sf9m1).
    Up to 2022, best of three: match then set."""
    de = [m("qm1", "qm", 1, 1, START + 100), m("sf10m1", "sf", 10, 1, START + 200),
          m("sf9m2", "sf", 9, 2, START + 250), m("sf9m1", "sf", 9, 1, START + 300),
          m("f1m1", "f", 1, 1, START + 150)]
    assert order(read_tba.match_times(de, 2025, START, END).times) == ["qm1", "sf9m1", "sf9m2", "sf10m1", "f1m1"]
    s19, e19 = day("2019-03-11"), day("2019-03-12")
    b3 = [m("qf2m1", "qf", 2, 1, s19 + 20), m("qf1m2", "qf", 1, 2, s19 + 30),
          m("qf1m1", "qf", 1, 1, s19 + 10), m("qf2m2", "qf", 2, 2, s19 + 40)]
    p = read_tba.match_times(b3, 2019, s19, e19)
    assert order(p.times) == ["qf1m1", "qf2m1", "qf1m2", "qf2m2"]
    assert p.overridden() == {}


def test_a_time_outside_the_frame_or_the_season_is_not_used():
    """2006nh's playoffs timed in 1900; a time a week after the event; no
    time at all, where the event's other matches have times."""
    ms = [m("qm1", "qm", 1, 1, START + 100), m("qm2", "qm", 1, 2, END + 10 * 86400),
          m("qf1m1", "qf", 1, 1, -2208971040), m("f1m1", "f", 1, 1, None)]
    p = read_tba.match_times(ms, 2025, START, END)
    lo, hi = read_tba.match_frame(2025, START, END)
    assert all(lo <= t <= hi for t in p.times.values())
    assert order(p.times) == ["qm1", "qm2", "qf1m1", "f1m1"]
    assert p.overridden() == {"outside the dates": 2, "untimed": 1}


def test_an_event_without_times_is_placed_from_its_start_and_noted_by_nothing():
    """Seasons before 2014: TBA has no times. The matches are placed from
    the event's first day in schedule order; nothing was overridden."""
    ms = [m("qf1m1", "qf", 1, 1, None), m("qm2", "qm", 1, 2, None), m("qm1", "qm", 1, 1, None)]
    p = read_tba.match_times(ms, 2025, START, END)
    assert p.times == {"qm1": START, "qm2": START + 1, "qf1m1": START + 2}
    assert p.overridden() == {}


def test_the_frame_is_the_dates_widened_by_three_days_inside_the_year():
    assert read_tba.match_frame(2025, START, END) == (START - 3 * 86400, END + 4 * 86400 - 0)
    dec = day("2025-12-30")
    assert read_tba.match_frame(2025, dec, dec)[1] == day("2026-01-01") - 1
    assert read_tba.match_frame(2025, 0) == (day("2025-01-01"), day("2026-01-01") - 1)


def test_the_same_matches_in_any_order_give_the_same_times():
    ms = load("event/2024micmp2/matches")
    a = read_tba.match_times(ms, 2024, day("2024-04-04"), day("2024-04-06")).times
    b = read_tba.match_times(list(reversed(ms)), 2024, day("2024-04-04"), day("2024-04-06")).times
    assert a == b and len(set(a.values())) == len(a)


# ------------------------------------------------- real events, the reader


@pytest.mark.parametrize("key,year,start,end,overridden", [
    ("2024micmp2", 2024, "2024-04-04", "2024-04-06", {"out of order": 15}),
    ("2019isde3", 2019, "2019-03-11", "2019-03-12", {"out of order": 18}),
    ("2006nh", 2006, "2006-03-02", "2006-03-04", {"outside the dates": 21}),
    ("2024lake", 2024, "2024-04-03", "2024-04-06", {}),
])
def test_real_events_keep_the_schedule_s_order_inside_their_frame(monkeypatch, tmp_path, key, year, start, end, overridden):
    FakeTBA.install(monkeypatch, tmp_path)
    s, e = day(start), day(end)
    p = read_tba.match_times(load(f"event/{key}/matches"), year, s, e)
    assert p.overridden() == overridden
    dicts, _ = read_tba.get_event_matches(year, key, s, cache=False, end_time=e)
    lo, hi = read_tba.match_frame(year, s, e)
    by_time = sorted(dicts, key=lambda d: (d["time"], d["key"]))
    assert all(lo <= d["time"] <= hi for d in dicts)
    quals = [d for d in by_time if d["comp_level"] == CompLevel.QUAL]
    assert [d["match_number"] for d in quals] == sorted(d["match_number"] for d in quals)
    assert by_time[: len(quals)] == quals  # every qualification match before any playoff match
    if key == "2024lake":
        # The replayed qm13 is rated in its slot, between qm12 and qm14.
        keys = [d["key"] for d in by_time]
        assert keys.index("2024lake_qm12") < keys.index("2024lake_qm13") < keys.index("2024lake_qm14")


# --------------------------------------------- 2025alhu through the pipeline


@pytest.fixture
def fake(monkeypatch, tmp_path):
    return FakeTBA.install(monkeypatch, tmp_path)


def test_2025alhu_playoffs_are_predicted_from_the_epa_after_qualifications(monkeypatch, fake, failures_seen):
    """The real 2025alhu answer (qualification matches 55 to 81 and every
    playoff match) through the mirror's ingest, EPA replay and health
    checks. Shows what no unit test can: that the times the reader gives are
    the order the replay rates in and the checks read, so each playoff team's
    first playoff match is predicted from its EPA after its last
    qualification match, the strict in-season checks pass, and the event is
    noted for the times the mirror overrode."""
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

    from src import failures
    with failures.run("job-reprocess"):
        _, objs = data_tba.process_year(2025, [], create_objs(2025), partial=False, cache=False)
    assert ("job-reprocess", "note", "match-times-placed", ALHU) in [s[:4] for s in failures_seen]
    as_week_1 = [copy.copy(x) for x in objs[4].values()]
    for x in as_week_1:
        x.week = 1
    objs = (process_year_avg(objs[0], as_week_1), *objs[1:])
    objs = process_year_epa(wins.process_year(objs), {})

    ms = objs[4]
    assert len(ms) == 42  # the recording keeps qm55 onwards
    last_qual = max(x.time for x in ms.values() if not x.elim)
    first_playoff = min(x.time for x in ms.values() if x.elim)
    assert last_qual < first_playoff
    assert ms[f"{ALHU}_qm81"].time == 1742056860  # TBA's time, kept
    assert ms[f"{ALHU}_sf1m1"].time < ms[f"{ALHU}_sf13m1"].time < ms[f"{ALHU}_f1m1"].time < ms[f"{ALHU}_f1m2"].time

    results = {r.name: r for check in inv.INVARIANTS for r in check(objs, 2025)}
    assert (results["epa_pre_elim_mismatch"].count, results["match_order"].count) == (0, 0)
    qm81, sf1 = ms[f"{ALHU}_qm81"], ms[f"{ALHU}_sf1m1"]
    assert "10011" in qm81.epas and "10011" in sf1.pre_epas
    assert sf1.pre_epas["10011"]["epa"] == pytest.approx(qm81.epas["10011"]["epa"])
    assert objs[3][f"10011_{ALHU}"].epa_pre_elim == pytest.approx(qm81.epas["10011"]["epa"], abs=0.01)


# ------------------------------------------------------ the health check


def _match(key, level, s, n, t):
    return Match(key=f"2025xx_{key}", year=2025, event="2025xx", comp_level=level, set_number=s,
                 match_number=n, time=t, elim=level != CompLevel.QUAL)


def _objs(matches):
    objs = create_objs(2025)
    objs[2]["2025xx"] = Event(key="2025xx", year=2025, start_date="2025-03-12", end_date="2025-03-15", time=START)
    for x in matches:
        objs[4][x.key] = x
    return objs


def test_match_order_passes_when_the_order_is_the_schedule_s_inside_the_frame():
    objs = _objs([_match("qm1", CompLevel.QUAL, 1, 1, START + 1), _match("qm2", CompLevel.QUAL, 1, 2, START + 2),
                  _match("sf1m1", CompLevel.SEMI, 1, 1, START + 3), _match("f1m1", CompLevel.FINAL, 1, 1, START + 4)])
    assert inv.match_order(objs, 2025)[0].count == 0


@pytest.mark.parametrize("bad,why", [
    (_match("qm2", CompLevel.QUAL, 1, 2, START - 4 * 86400), "before the frame"),
    (_match("qm2", CompLevel.QUAL, 1, 2, -2208971040), "in 1900"),
    (_match("qm2", CompLevel.QUAL, 1, 2, START + 10), "a qualification match after a playoff match"),
    (_match("qm2", CompLevel.QUAL, 1, 2, START + 0), "qualification numbers out of order"),
])
def test_match_order_fails_naming_the_match(bad, why):
    objs = _objs([_match("qm1", CompLevel.QUAL, 1, 1, START + 1), _match("sf1m1", CompLevel.SEMI, 1, 1, START + 5),
                  _match("sf2m1", CompLevel.SEMI, 2, 1, START + 6), bad])
    r = inv.match_order(objs, 2025)[0]
    assert r.count >= 1, why
    assert any(e.startswith("2025xx_") for e in r.examples), why


def test_match_order_fails_on_a_playoff_round_out_of_bracket_order():
    objs = _objs([_match("qm1", CompLevel.QUAL, 1, 1, START + 1), _match("sf2m1", CompLevel.SEMI, 2, 1, START + 2),
                  _match("sf1m1", CompLevel.SEMI, 1, 1, START + 3)])
    assert inv.match_order(objs, 2025)[0].examples == ["2025xx_sf1m1"]
