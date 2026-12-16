"""Settled events (owner decision Tue 2026-12-15): once an event is settled it
is Completed, whatever its playoff results, and off-season data TBA has wrong
or lacks is not a failure.

Replays the real cases of 2026 through the mirror's own ingest
(tests/fake_tba.py; the answers recorded Tue 2026-12-15 are listed in
tests/data/tba/README.md):

- ten off-season events still Ongoing long after their end: seven with no
  playoff match at TBA, three (2026kylou, 2026rsr, 2026wvrox) with matches
  TBA never filled in;
- four off-season events with a team in a playoff match on no alliance at TBA
  (2026aroz, 2026isios, 2026nydix, 2026sunshow);
- 2026miwyo, whose finals TBA gives no time.
"""

import calendar
import copy
from datetime import datetime

import pytest

import src.data.tba as data_tba
import src.tba.read_tba as read_tba
from src import failures
from src.data import invariants
from src.data import invariants_event as inv
from src.data import playoffs, wins
from src.data.avg import process_year as process_year_avg
from src.data.epa.main import process_year as process_year_epa
from src.data.utils import create_objs
from src.site.event import _read_event
from src.site.freshness import is_settled
from src.types.enums import EventStatus
from tests.fake_tba import DATA, FakeTBA, load

STUCK = [
    "2026catstd", "2026gasuw", "2026kylou", "2026pacra", "2026paphi1",
    "2026rsr", "2026txdri1", "2026txman1", "2026wieau", "2026wvrox",
]
NO_ALLIANCE = ["2026aroz", "2026isios", "2026nydix", "2026sunshow"]
MIWYO = "2026miwyo"

# Every event above settled: its end date plus 84 hours has passed.
SETTLED = datetime(2026, 12, 15, 12, 0)
REGIONAL = 0  # TBA's event_type of a regional, an official in-season event


def freeze(monkeypatch, when: datetime) -> None:
    class Frozen(datetime):
        @classmethod
        def now(cls, tz=None):
            return when

    monkeypatch.setattr(read_tba, "datetime", Frozen)
    monkeypatch.setattr(data_tba, "datetime", Frozen)
    monkeypatch.setattr(inv, "_now_ms", lambda: ms(when))


def ms(when: datetime) -> int:
    """A naive time, read as UTC, in ms."""
    return calendar.timegm(when.utctimetuple()) * 1000


@pytest.fixture
def fake(monkeypatch, tmp_path):
    return FakeTBA.install(monkeypatch, tmp_path)


def serve(fake, keys, event_type=None):
    """The events list holds only these events (typed `event_type` when set,
    to stand an off-season case in for an in-season event); their matches
    are the recorded simple matches, unless full ones were recorded; their
    team lists are synthesised from the matches (not recorded)."""
    listed = []
    for e in load("events/2026"):
        if e["key"] in keys:
            # An in-season event has a week; TBA gives an off-season one none.
            listed.append(e if event_type is None else dict(e, event_type=event_type, week=5))
    fake.answer("events/2026", listed)
    for key in keys:
        if not (DATA / f"event/{key}/matches.json").exists():
            fake.answer(f"event/{key}/matches", load(f"event/{key}/matches/simple"))
        matches = fake.body(f"event/{key}/matches")
        teams = sorted(
            {t for m in matches for side in ("red", "blue") for t in m["alliances"][side]["team_keys"]}
        )
        fake.answer(f"event/{key}/teams/simple", [{"key": t} for t in teams])


def cycle(monkeypatch, when, objs=None, partial=False, teams=None):
    """One cycle at `when`. Team rows carry over between cycles in `teams`,
    as in the pipeline (process_year_tba returns the rows it made)."""
    freeze(monkeypatch, when)
    teams = [] if teams is None else teams
    new_teams, objs = data_tba.process_year(
        2026, list(teams), objs if objs is not None else create_objs(2026), partial=partial, cache=False
    )
    teams.extend(new_teams)
    return objs


def rate(objs):
    """Averages, records and the EPA replay (which ends with the playoff
    rules), as a cycle runs them. The year's averages come from week 1; these
    off-season events alone have none, so they stand in for it."""
    as_week_1 = [copy.copy(m) for m in objs[4].values()]
    for m in as_week_1:
        m.week = 1
    objs = (process_year_avg(objs[0], as_week_1), *objs[1:])
    objs = wins.process_year(objs)
    return process_year_epa(objs, {})


def checks(objs):
    return {r.name: r for check in inv.INVARIANTS for r in check(objs, 2026)}


# ------------------------------------------------------------------ status


@pytest.mark.parametrize("key", STUCK)
def test_a_settled_event_is_completed_whatever_its_playoffs(monkeypatch, fake, trailing_open, key):
    serve(fake, [key])
    objs = cycle(monkeypatch, SETTLED)
    event = objs[2][key]
    assert event.status == EventStatus.COMPLETED
    assert event.to_dict()["display_status_str"] == "Completed"
    assert {te.status for te in objs[3].values()} == {EventStatus.COMPLETED}
    # The event file builds, with no alliances and no Win Event.
    objs = playoffs.process_year(wins.process_year(objs), None)
    page = _read_event(objs[0], event, list(objs[4].values()), list(objs[3].values()))
    assert page["event"]["status"] == EventStatus.COMPLETED
    assert page["round_1_predictions"] is None
    assert checks(objs)["live_event_past_end_not_completed"].count == 0


@pytest.mark.parametrize(
    "key,before",
    [("2026catstd", datetime(2026, 10, 13, 11, 0)), ("2026kylou", datetime(2026, 7, 14, 11, 0)),
     ("2026rsr", datetime(2026, 9, 22, 11, 0))],
)
def test_before_it_settles_the_status_is_unchanged(monkeypatch, fake, trailing_open, key, before):
    serve(fake, [key])
    objs = cycle(monkeypatch, before)
    event = objs[2][key]
    assert not is_settled(event.start_date, event.end_date, ms(before))
    assert event.status == EventStatus.ONGOING


def test_a_partial_cycle_completes_an_event_once_it_settles(monkeypatch, fake, trailing_open):
    """An Ongoing event whose matches no longer change is passed over by a
    partial cycle's shortcut; it is still Completed once it settles."""
    serve(fake, ["2026catstd"])
    before = datetime(2026, 10, 13, 11, 0)
    teams: list = []
    objs = cycle(monkeypatch, before, teams=teams)
    objs = cycle(monkeypatch, before, objs, partial=True, teams=teams)
    assert objs[2]["2026catstd"].status == EventStatus.ONGOING
    calls = len(fake.calls)
    objs = cycle(monkeypatch, datetime(2026, 10, 13, 12, 0), objs, partial=True, teams=teams)
    # The matches did not change: the shortcut passed the event over.
    assert ("event/2026catstd/matches", fake.current_etag("event/2026catstd/matches")) in fake.calls[calls:]
    assert objs[2]["2026catstd"].status == EventStatus.COMPLETED
    assert {te.status for te in objs[3].values()} == {EventStatus.COMPLETED}


def test_an_event_without_matches_stays_upcoming_after_it_settles(trailing_open):
    assert data_tba.settle(EventStatus.UPCOMING, True) == EventStatus.UPCOMING
    assert data_tba.settle(EventStatus.ONGOING, True) == EventStatus.COMPLETED
    assert data_tba.settle(EventStatus.ONGOING, False) == EventStatus.ONGOING
    assert data_tba.settle(EventStatus.COMPLETED, True) == EventStatus.COMPLETED


# ------------------------------------------------- the real cases together


def test_every_real_case_ends_with_no_failing_check(monkeypatch, fake, trailing_open, failures_seen, capsys):
    serve(fake, STUCK + NO_ALLIANCE + [MIWYO])
    objs = rate(cycle(monkeypatch, SETTLED))

    with failures.run("cycle-trailing", long=True):
        failing = invariants.run_invariants(objs, 2026, inv.INVARIANTS + inv.SHAPE_INVARIANTS)
    assert failing == {}
    assert not [s for s in failures_seen if s[1] == "fail"]
    # What TBA cannot tell (a placeholder robot, an alliance missing from its
    # list) is a note naming the event.
    noted = sorted(s[3] for s in failures_seen if s[1] == "note")
    assert noted == ["2026aroz", "2026nydix"]
    assert {s[2] for s in failures_seen if s[1] == "note"} == {"health-check-noted"}
    out = capsys.readouterr().out
    assert "HEALTH NOTE invariant playoff_team_without_alliance year=2026 events=2026aroz,2026nydix" in out

    for key in STUCK + NO_ALLIANCE + [MIWYO]:
        event = objs[2][key]
        assert event.status == EventStatus.COMPLETED, key
        page = _read_event(objs[0], event, list(objs[4].values()), list(objs[3].values()))
        assert page["event"]["key"] == key


def test_a_substitute_robot_takes_the_alliance_it_played_for(monkeypatch, fake, trailing_open):
    """TBA's lists at these off-season events name no backup robot; a robot
    that played a playoff match in another's place is on the alliance of the
    side it played on. A placeholder robot (9970-9999) plays for whichever
    alliance lacks a robot, so it is on none."""
    serve(fake, NO_ALLIANCE)
    objs = playoffs.process_year(wins.process_year(cycle(monkeypatch, SETTLED)), None)
    tes = objs[3]
    assert (tes["10695_2026isios"].elim_alliance, tes["10695_2026isios"].is_captain) == ("Alliance 7", False)
    assert tes["4186_2026sunshow"].elim_alliance == "Alliance 8"
    assert tes["10339_2026sunshow"].elim_alliance == "Alliance 2"
    # The listed robots keep their places.
    assert (tes["5990_2026isios"].elim_alliance, tes["5990_2026isios"].is_captain) == ("Alliance 7", True)
    assert tes["9999_2026aroz"].elim_alliance is None
    # nydix's eighth alliance (9990, 9991, 9992) is missing from TBA's list.
    assert len(objs[2]["2026nydix"].alliances) == 7
    assert {tes[f"{t}_2026nydix"].elim_alliance for t in (9990, 9991, 9992)} == {None}


def test_finals_without_a_time_are_ordered_after_the_semifinals(monkeypatch, fake, trailing_open):
    """2026miwyo: TBA gives its finals no time. The time the mirror gives
    them comes after the event's latest earlier-round match, so the EPA
    replay rates them last and the pre-playoff EPA is the qualifications'."""
    serve(fake, [MIWYO])
    simple = {m["key"]: m for m in load("event/2026miwyo/matches/simple")}
    assert simple["2026miwyo_f1m1"]["time"] is None and simple["2026miwyo_f1m2"]["time"] is None
    objs = rate(cycle(monkeypatch, SETTLED))
    m = objs[4]
    assert m["2026miwyo_qm18"].time < m["2026miwyo_sf5m1"].time < m["2026miwyo_f1m1"].time < m["2026miwyo_f1m2"].time
    assert checks(objs)["epa_pre_elim_mismatch"].count == 0
    # The finalists entered the finals with their semifinal EPA.
    f1 = m["2026miwyo_f1m1"]
    sf5 = m["2026miwyo_sf5m1"]
    shared = set(f1.pre_epas) & set(sf5.epas)
    assert shared
    for team in shared:
        assert f1.pre_epas[team]["epa"] == pytest.approx(sf5.epas[team]["epa"])


# ----------------------------------- what still fails: in-season, unsettled


def test_an_in_season_event_with_a_team_on_no_alliance_still_fails(monkeypatch, fake, trailing_open):
    serve(fake, ["2026nydix"], event_type=REGIONAL)
    objs = playoffs.process_year(wins.process_year(cycle(monkeypatch, SETTLED)), None)
    result = checks(objs)["playoff_team_without_alliance"]
    assert (result.count, result.examples, result.noted) == (
        3, ["9990_2026nydix", "9991_2026nydix", "9992_2026nydix"], ()
    )


def test_an_unsettled_off_season_event_with_a_team_on_no_alliance_still_fails(monkeypatch, fake, trailing_open):
    serve(fake, ["2026nydix"])
    objs = playoffs.process_year(wins.process_year(cycle(monkeypatch, datetime(2026, 11, 4, 11, 0))), None)
    result = checks(objs)["playoff_team_without_alliance"]
    assert (result.count, result.noted) == (3, ())


def test_an_in_season_event_ongoing_past_its_end_still_fails(monkeypatch, fake, trailing_open):
    """A day after its end, before it settles: an in-season event still
    Ongoing fails, as before; an off-season one is judged once it settles."""
    when = datetime(2026, 10, 12, 12, 0)
    serve(fake, ["2026catstd"], event_type=REGIONAL)
    objs = cycle(monkeypatch, when)
    assert objs[2]["2026catstd"].status == EventStatus.ONGOING
    assert checks(objs)["live_event_past_end_not_completed"].count == 1

    serve(fake, ["2026catstd"])
    objs = cycle(monkeypatch, when)
    assert objs[2]["2026catstd"].status == EventStatus.ONGOING
    assert checks(objs)["live_event_past_end_not_completed"].count == 0


def test_a_settled_off_season_event_left_ongoing_is_the_mirrors_own_failure(monkeypatch):
    """Should anything leave a settled event Ongoing, the check fails for it,
    off-season or not."""
    from src.db.models import Event
    from src.types.enums import EventType

    objs = create_objs(2026)
    objs[2]["2026x"] = Event(key="2026x", year=2026, status=EventStatus.ONGOING, type=EventType.OFFSEASON,
                             start_date="2026-10-10", end_date="2026-10-10")
    monkeypatch.setattr(inv.trailing, "is_live_year", lambda y: True)
    monkeypatch.setattr(inv, "_now_ms", lambda: ms(SETTLED))
    assert inv.live_event_past_end_not_completed(objs, 2026)[0].examples == ["2026x"]
