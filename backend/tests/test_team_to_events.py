"""``team_to_events``, each current-season team's events, read by the Events
page for a reader who follows a team (remaining features R3.6). As a live
season's season-wide file it carries its ``unsettled`` windows (F6.3): the
season windows of the events ``events/{year}`` holds, so the page judges it
by the same freshness as the season's events file and a team registered
during the season is found. The windows are checked against the vectors the
frontend checks too."""

import json
import zlib
from pathlib import Path

import src.constants as constants
from src.db.models import Event, Team, TeamEvent, Year
from src.google import storage
from src.google.publish import Manifest
from src.site.event import _read_events, _read_team_to_events
from src.site.freshness import season_windows
from src.types.enums import EventStatus, EventType

VECTORS = json.loads((Path(__file__).parent / "data" / "freshness_vectors.json").read_text())
Y = 2027


def event(key, start, end, status=EventStatus.UPCOMING):
    return Event(
        key=key, year=Y, name=key, status=status, week=1, time=0,
        type=EventType.REGIONAL, start_date=start, end_date=end,
    )


def team_event(team, key):
    return TeamEvent(
        team=team, year=Y, event=key, team_name=str(team), event_name=key, time=0,
        type=EventType.REGIONAL, week=1, status=EventStatus.UPCOMING,
        first_event=True, count=1,
    )


def test_the_file_s_windows_match_the_shared_vectors():
    for v in VECTORS["team_to_events"]:
        events = [event(f"{Y}e{i}", s, e) for i, (s, e) in enumerate(v["events"])]
        out = _read_team_to_events(Year(year=Y), events, [team_event(254, events[0].key)])
        assert out["unsettled"] == v["unsettled"]
        assert out["teams"] == {254: [events[0].key]}


def test_its_windows_are_those_of_the_season_s_events_file():
    """The events the events file leaves out (an invalid event) give no window."""
    events = [
        event(f"{Y}casj", f"{Y}-03-05", f"{Y}-03-07"),
        event(f"{Y}bad", f"{Y}-06-01", f"{Y}-06-02", status=EventStatus.INVALID),
    ]
    out = _read_team_to_events(Year(year=Y), events, [])
    assert out["unsettled"] == season_windows(_read_events(Year(year=Y), events)["events"])
    assert len(out["unsettled"]) == 1
    assert out["teams"] == {}


def test_the_current_season_s_publish_writes_it_with_its_windows(monkeypatch):
    rendered = {}

    def keep(plan, mutate=None):
        rendered.update({p: plan.uploads[k] for p, k in plan.blob_updates.items()})

    monkeypatch.setattr(constants, "CURR_YEAR", Y)
    monkeypatch.setattr(storage, "read_manifest", lambda: Manifest())
    monkeypatch.setattr(storage, "get_events_db", lambda: [])
    monkeypatch.setattr(storage, "get_team_years_db", lambda: [])
    monkeypatch.setattr(storage, "_publish", keep)
    e = event(f"{Y}casj", f"{Y}-03-05", f"{Y}-03-07")
    te = team_event(6238, e.key)
    objs = (Year(year=Y), {}, {e.key: e}, {f"6238_{e.key}": te}, {}, {})
    storage.write_objs(objs, None, [Team(team=6238, name="Popcorn Penguins")])
    data = json.loads(zlib.decompress(rendered["team_to_events"]))
    assert data == {"teams": {"6238": [e.key]}, "unsettled": season_windows([e])}
