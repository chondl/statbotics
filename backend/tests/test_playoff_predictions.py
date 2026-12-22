"""Win Event and Round 1 predictions come from the EPA model's own
predict_match (item 1), and EPA after qualifications is the last
qualification match's post value."""

import copy
import json
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pytest

import src.data.tba as data_tba
import src.tba.read_tba as read_tba
from src import clock
from src.data.avg import process_year as process_year_avg
from src.data.epa.agg import process_year as process_year_agg
from src.data.epa.calc import make_predictor
from src.data.epa.main import process_year as process_year_epa
from src.data.utils import create_objs
from src.data.wins import process_year as process_year_wins
from src.db.models import Event, Match, TeamEvent, TeamYear, Year
from src.models.epa.main import EPA
from src.models.epa.math import EPARating
from src.site.event import _read_event
from src.types.enums import CompLevel, EventType, MatchStatus
from tests.fake_tba import FakeTBA, load, rec

MIRROR = Path(__file__).parent / "data" / "mirror"


def test_predictor_reproduces_stored_2023_einstein_win_probs():
    """2023's capped scoring is applied inside the model, so the site's plain
    sum-of-EPA formula misses sf6m1 by 0.118; the model's own predict_match,
    fed each team's stored pre-match EPA, reproduces every stored value."""
    data = json.loads((MIRROR / "2023cmptx_playoffs.json").read_text())
    event = Event(key="2023cmptx", year=2023, type=EventType.EINSTEIN)
    for m in data["matches"]:
        model = EPA()
        model.year_obj = Year(year=2023, score_sd=data["score_sd"])
        model.year_num = 2023
        model.num_teams = 3
        model.k = EPA.k_func(2023)
        model.epas = {int(t): EPARating(np.array(v, dtype=np.float64))
                      for t, v in m["pre_epas"].items()}
        model.counts = {}
        predict = make_predictor(model)
        _, _, red_win_prob = predict(event, m["red"], m["blue"])
        assert red_win_prob == pytest.approx(m["red_win_prob"], abs=0.002), m["key"]


def _qual(key, n, red, blue, pre, post):
    teams = red + blue
    return Match(
        key=key, year=2014, event="2026x", week=1, elim=False, comp_level=CompLevel.QUAL,
        set_number=1, match_number=n, time=n, status=MatchStatus.COMPLETED,
        red_1=red[0], red_2=red[1], red_3=red[2], blue_1=blue[0], blue_2=blue[1],
        blue_3=blue[2], red_dq="", red_surrogate="", blue_dq="", blue_surrogate="",
        pre_epas={str(t): {"epa": pre} for t in teams},
        epas={str(t): {"epa": post} for t in teams},
    )


def test_epa_pre_elim_is_the_last_qualification_post_value():
    """5940 at 2026cancmp: its last qualification match started at 223.96
    and ended at 216.0, the EPA it entered the playoffs with."""
    red, blue = [5940, 2, 3], [4, 5, 6]
    m1 = _qual("2026x_qm1", 1, red, blue, 230.0, 223.96)
    m2 = _qual("2026x_qm2", 2, red, blue, 223.96, 216.0)
    upcoming = _qual("2026x_qm3", 3, red, blue, 216.0, None)
    upcoming.status, upcoming.epas = MatchStatus.UPCOMING, None
    # Year 2014 keeps the fixture to the total-EPA dimension.
    te = TeamEvent(team=5940, year=2014, event="2026x", week=1, epa=216.0)
    ty = TeamYear(team=5940, year=2014, epa=216.0, epa_start=200.0, country="USA")
    objs = (
        Year(year=2014, score_mean=100, score_sd=50),
        {"2014_5940": ty},
        {"2026x": Event(key="2026x", year=2014, type=EventType.REGIONAL)},
        {"5940_2026x": te},
        {m.key: m for m in (m1, m2, upcoming)},
        {},
    )
    process_year_agg(objs)
    assert te.epa_pre_elim == 216.0


class _Selection:
    """The match reader's calendar clock: well after the recording, so its simple matches
    (no score breakdown) are not held back as results still waiting for one."""

    AT = datetime(2026, 12, 20, 12, 0, tzinfo=timezone.utc)

    @classmethod
    def now(cls):
        return cls.AT

    @classmethod
    def naive(cls):
        return cls.AT.replace(tzinfo=None)


# The cycle's own calendar clock: the recording's moment, before the event settled (a
# settled event is Completed and has no Win Event).
RECORDED = datetime(2026, 12, 8, 2, 11, tzinfo=timezone.utc)


def test_win_event_published_after_selection(monkeypatch, tmp_path, trailing_open):
    """2026isios at 02:11 Tue 12-08 (recorded): every alliance formed, Round 1
    scheduled, nothing played. The whole cycle (ingest, averages, records,
    EPA) publishes Win Event and the Round 1 predictions."""
    monkeypatch.setattr(read_tba, "clock", _Selection)
    monkeypatch.setattr(clock, "_wall_s", RECORDED.timestamp)
    fake = FakeTBA.install(monkeypatch, tmp_path)
    fake.answer("events/2026", [e for e in load("events/2026") if e["key"] == "2026isios"])
    matches = rec("2026isios", "matches-simple-20261208T021105")
    teams = sorted({t for m in matches for s in ("red", "blue") for t in m["alliances"][s]["team_keys"]})
    fake.answer("event/2026isios/teams/simple", [{"key": t} for t in teams])  # synthesised
    fake.answer("event/2026isios/matches", matches)
    fake.answer("event/2026isios/alliances", rec("2026isios", "alliances-20261208T021105"))
    fake.answer("event/2026isios/rankings", rec("2026isios", "rankings-20261208T012324"))

    _, objs = data_tba.process_year(2026, [], create_objs(2026), partial=False, cache=False)
    # The year's averages come from week 1; an offseason event alone has
    # none, so average over this event's own matches as if they were week 1.
    as_week_1 = [copy.copy(m) for m in objs[4].values()]
    for m in as_week_1:
        m.week = 1
    objs = (process_year_avg(objs[0], as_week_1), *objs[1:])
    objs = process_year_wins(objs)
    objs = process_year_epa(objs, {})

    event = objs[2]["2026isios"]
    assert len(event.win_event) == 8
    assert sum(event.win_event) == pytest.approx(1.0, abs=1e-3)
    assert [(r["red"], r["blue"]) for r in event.round_1_predictions] == [
        (1, 8), (4, 5), (2, 7), (3, 6)
    ]
    # Round 1's prediction is the scheduled match's own prediction.
    sf1 = objs[4]["2026isios_sf1m1"]
    assert event.round_1_predictions[0]["red_win_prob"] == pytest.approx(sf1.epa_win_prob, abs=1e-3)
    assert (sf1.red_alliance, sf1.blue_alliance) == ("A1", "A8")

    page = _read_event(objs[0], event, list(objs[4].values()), list(objs[3].values()))
    assert page["alliances"]["complete"] is True
    assert [a["win_event"] for a in page["alliances"]["list"]] == event.win_event
    assert page["round_1_predictions"] == event.round_1_predictions
