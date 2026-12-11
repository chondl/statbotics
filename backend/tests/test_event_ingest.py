"""The mirror's own ingest of TBA, over recorded answers (items 1, 9, 12, 15).

Runs the real readers (`read_tba`, `get_tba`'s cache and etag handling,
`src/data/tba.py`) against tests/fake_tba.py. The clock is fixed per test.
"""

from datetime import datetime

import pytest

import src.data.tba as data_tba
import src.tba.read_tba as read_tba
from src.data import playoffs, wins
from src.data.utils import create_objs
from src.db.models import ETag, Event
from src.site.event import _read_event
from src.types.enums import EventStatus, EventType
from tests.fake_tba import FakeTBA, load, rec


def freeze(monkeypatch, when: datetime) -> None:
    class Frozen(datetime):
        @classmethod
        def now(cls, tz=None):
            return when

    monkeypatch.setattr(read_tba, "datetime", Frozen)
    monkeypatch.setattr(data_tba, "datetime", Frozen)


@pytest.fixture
def fake(monkeypatch, tmp_path):
    return FakeTBA.install(monkeypatch, tmp_path)


def only_event(fake, key):
    fake.answer("events/2026", [e for e in load("events/2026") if e["key"] == key])


def roster_from(fake, key, matches):
    """Synthesised: the event's team list, from its recorded matches (the
    offseason quality filter reads it; it was not recorded)."""
    teams = sorted(
        {t for m in matches for side in ("red", "blue") for t in m["alliances"][side]["team_keys"]}
    )
    fake.answer(f"event/{key}/teams/simple", [{"key": t} for t in teams])


# ------------------------------------------------------------- full ingest


def test_full_ingest_2026cancmp(monkeypatch, fake):
    freeze(monkeypatch, datetime(2027, 6, 1, 12, 0))
    only_event(fake, "2026cancmp")
    _, objs = data_tba.process_year(2026, [], create_objs(2026), partial=False, cache=False)
    event = objs[2]["2026cancmp"]
    assert (event.timezone, event.playoff_type, event.first_event_code, event.city) == (
        "America/Los_Angeles", 10, "cancmp", "Daly City"
    )
    assert event.webcasts == [
        {"channel": "zs_AxRJusy0", "date": "2026-04-10"},
        {"channel": "VPIY_1F3Mvg", "date": "2026-04-11"},
        {"channel": "NQUe8VRXmwk", "date": "2026-04-12"},
    ]
    assert len(event.alliances) == 8 and event.alliances[0]["picks"] == [254, 1323, 6238]

    objs = wins.process_year(objs)
    objs = playoffs.process_year(objs, None)
    te = objs[3]["254_2026cancmp"]
    record = te.to_dict()["record"]
    assert record["elim"]["alliance"] == "Alliance 1" and record["elim"]["is_captain"] is True
    tba_ranks = {r["team_key"]: r["rank"] for r in load("event/2026cancmp/rankings")["rankings"]}
    for te in objs[3].values():
        assert te.rank == tba_ranks[f"frc{te.team}"]
    match = objs[4]["2026cancmp_sf4m1"].to_dict()
    assert (match["display_name"], match["red_alliance"], match["blue_alliance"]) == (
        "Playoff Match 4", "A3", "A6"
    )
    assert match["match_name"] == "Semis 4 Match 1"

    as_dict = event.to_dict()
    assert as_dict["status_str"] == "Completed" and as_dict["display_status_str"] == "Completed"
    assert as_dict["first_event_code"] == "cancmp" and as_dict["ca_half"] is None

    page = _read_event(objs[0], event, list(objs[4].values()), list(objs[3].values()))
    assert set(page) == {"event", "matches", "team_events", "team_matches", "year",
                         "alliances", "playoff_groups", "round_1_predictions"}
    assert page["alliances"]["complete"] is True
    assert page["alliances"]["list"][0]["record"] == {"wins": 5, "losses": 1, "ties": 0}
    # Not a live year (trailing window closed): no Win Event.
    assert page["round_1_predictions"] is None
    assert page["alliances"]["list"][0]["win_event"] is None


def test_display_status_str():
    event = Event(key="2026x", year=2026, status=EventStatus.ONGOING, qual_matches=10,
                  current_match=12, type=EventType.REGIONAL)
    assert event.get_event_status_str() == "Elims Ongoing"
    assert event.to_dict()["display_status_str"] == "Playoffs Ongoing"
    assert event.to_dict()["status_str"] == "Elims Ongoing"


def test_webcasts_youtube_only_in_tba_order():
    assert read_tba.youtube_webcasts(
        [{"type": "twitch", "channel": "firstinspires"},
         {"type": "youtube", "channel": "abc", "date": "2026-03-01"},
         {"type": "youtube", "channel": "def"}]
    ) == [{"channel": "abc", "date": "2026-03-01"}, {"channel": "def", "date": None}]


# ------------------------------------------- item 15: offseason records


def test_offseason_records_match_tba_rankings(monkeypatch, fake, trailing_open):
    """2026isios after the event: each team event's record, ranking points
    and Ranking Score equal TBA's rankings; the season record stays empty."""
    freeze(monkeypatch, datetime(2026, 12, 20, 12, 0))
    only_event(fake, "2026isios")
    roster_from(fake, "2026isios", load("event/2026isios/matches"))
    _, objs = data_tba.process_year(2026, [], create_objs(2026), partial=False, cache=False)
    objs = wins.process_year(objs)

    rankings = load("event/2026isios/rankings")["rankings"]
    assert len(rankings) == 36
    for row in rankings:
        te = objs[3][f"{row['team_key'][3:]}_2026isios"]
        assert (te.qual_wins, te.qual_losses, te.qual_ties) == (
            row["record"]["wins"], row["record"]["losses"], row["record"]["ties"]
        ), row["team_key"]
        assert te.qual_count == row["matches_played"]
        assert te.rps == row["extra_stats"][0], row["team_key"]
        assert te.rps_per_match == pytest.approx(row["sort_orders"][0], abs=0.005)
        assert te.rank == row["rank"]
        assert te.count > te.qual_count or te.elim_alliance is None
    for ty in objs[1].values():
        assert ty.count == 0


# ------------------------------------- item 1: partial cycles and the gate


ISIOS_LIVE = datetime(2026, 12, 8, 1, 20)


TEAMS: list = []


def isios_cycle(objs):
    """One partial cycle; team rows carry over between cycles as in the
    pipeline (process_year_tba returns the rows it synthesised)."""
    teams = list(TEAMS)
    new_teams, objs = data_tba.process_year(2026, teams, objs, partial=True, cache=False)
    TEAMS.extend(new_teams)
    return objs


@pytest.fixture(autouse=True)
def _fresh_teams():
    TEAMS.clear()


def test_partial_cycles_follow_alliance_selection(monkeypatch, fake, trailing_open):
    """The recorded 2026isios sequence. Alliances (and ranks) that change
    while the matches do not are still taken in; before the fix the cycle
    skipped the event until the playoff schedule arrived."""
    freeze(monkeypatch, ISIOS_LIVE)
    only_event(fake, "2026isios")
    quals = rec("2026isios", "matches-simple-20261208T011101")
    roster_from(fake, "2026isios", quals)
    fake.sequence(
        "event/2026isios/matches",
        [quals, quals, rec("2026isios", "matches-simple-20261208T021105")],
    )
    fake.sequence(
        "event/2026isios/alliances",
        [
            rec("2026isios", "alliances-20261208T003558"),
            rec("2026isios", "alliances-20261208T011601"),
            rec("2026isios", "alliances-20261208T021105"),
        ],
    )
    # Synthesised: no rankings at the first cycle (believed: `null` before
    # rankings exist), the recorded 01:23 rankings from the second.
    fake.sequence(
        "event/2026isios/rankings", [None, rec("2026isios", "rankings-20261208T012324")]
    )

    # Cycle 1, 00:35: qualification matches, no alliances.
    objs = isios_cycle(create_objs(2026))
    event = objs[2]["2026isios"]
    assert event.status == EventStatus.ONGOING
    assert event.alliances is None
    assert all(te.rank is None for te in objs[3].values() if te.event == "2026isios")

    # Cycle 2, 01:16: matches unchanged; one captain posted; ranks posted.
    for path in ("event/2026isios/alliances", "event/2026isios/rankings"):
        fake.advance(path)
    fake.advance("event/2026isios/matches")
    objs = isios_cycle(objs)
    event = objs[2]["2026isios"]
    assert event.alliances == [{"name": None, "picks": [1690], "backup": None}]
    additions = playoffs.event_file_additions(event, [])
    assert additions["alliances"]["complete"] is False
    assert additions["alliances"]["list"][0]["chip"] == "A1"
    ranks = {r["team_key"]: r["rank"] for r in rec("2026isios", "rankings-20261208T012324")["rankings"]}
    for te in objs[3].values():
        assert te.rank == ranks[f"frc{te.team}"]

    # Cycle 3, 02:11: all eight alliances with the playoff schedule.
    fake.advance("event/2026isios/alliances")
    fake.advance("event/2026isios/matches")
    objs = isios_cycle(objs)
    event = objs[2]["2026isios"]
    assert len(event.alliances) == 8
    assert playoffs.is_complete(event.alliances, event.playoff_type)
    # TBA lists all 16 playoff matches; only Round 1's four have teams yet
    # (later ones are dropped until their teams are known).
    round_1 = sorted(m.key for m in objs[4].values() if m.elim)
    assert round_1 == [f"2026isios_sf{s}m1" for s in (1, 2, 3, 4)]


def test_unreadable_alliances_keep_the_stored_list(monkeypatch, fake, trailing_open):
    freeze(monkeypatch, ISIOS_LIVE)
    only_event(fake, "2026isios")
    quals = rec("2026isios", "matches-simple-20261208T011101")
    roster_from(fake, "2026isios", quals)
    fake.answer("event/2026isios/matches", quals)
    fake.answer("event/2026isios/alliances", rec("2026isios", "alliances-20261208T021105"))
    objs = isios_cycle(create_objs(2026))
    assert len(objs[2]["2026isios"].alliances) == 8

    fake.sequences.pop("event/2026isios/alliances")  # no answer: TBA unreachable
    fake.sequence("event/2026isios/matches", [rec("2026isios", "matches-simple-20261208T021105")])
    objs = isios_cycle(objs)
    assert len(objs[2]["2026isios"].alliances) == 8


def division_event(**kw):
    defaults = dict(
        key="2026cmptx", year=2026, time=0, status=EventStatus.UPCOMING,
        start_date="2026-04-29", end_date="2026-05-02", qual_matches=0, current_match=0,
    )
    defaults.update(kw)
    return Event(**defaults)


def test_gate_probes_alliances_of_division_events(monkeypatch, fake):
    """Einstein has no qualification matches and stays Upcoming until its
    first playoff match: its alliances move the gate."""
    freeze(monkeypatch, datetime(2026, 5, 2, 9, 0))
    only_event(fake, "2026cmptx")
    fake.answer("event/2026cmptx/matches", [])
    fake.sequence("event/2026cmptx/alliances", [None, load("event/2026cmptx/alliances")])
    etags = [
        ETag(2026, "2026/events", fake.current_etag("events/2026")),
        ETag(2026, "2026cmptx/matches", fake.current_etag("event/2026cmptx/matches")),
        ETag(2026, "2026cmptx/alliances", fake.current_etag("event/2026cmptx/alliances")),
    ]
    assert data_tba.check_year_partial(2026, [division_event()], etags) is False
    fake.advance("event/2026cmptx/alliances")
    assert data_tba.check_year_partial(2026, [division_event()], etags) is True


def test_upcoming_division_event_reads_alliances_in_window(monkeypatch, fake, trailing_open):
    freeze(monkeypatch, datetime(2026, 5, 2, 9, 0))
    only_event(fake, "2026cmptx")
    fake.answer("event/2026cmptx/matches", [])
    fake.answer("event/2026cmptx/teams/simple", [])
    fake.answer("event/2026cmptx/alliances", load("event/2026cmptx/alliances"))
    _, objs = data_tba.process_year(2026, [], create_objs(2026), partial=False, cache=False)
    event = objs[2]["2026cmptx"]
    assert event.status == EventStatus.UPCOMING
    assert playoffs.chips(event.alliances)[0] == "ARC"
