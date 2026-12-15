"""The current season's ``events/{year}`` carries each event's coordinates,
``lat`` and ``lng`` as the home listing names them, from the location
tables, null when not known (remaining features, section 3). A past season's
events file is unchanged: its bytes, and its year epoch, stay put."""

import json
import zlib

import src.constants as constants
from src.db.models import Event, Team, Year
from src.google import storage
from src.google.publish import Manifest
from src.site.event import _read_events
from src.site.home import _places
from src.types.enums import EventStatus, EventType


def event(key, year):
    return Event(
        key=key, year=year, name=key, status=EventStatus.UPCOMING, week=1, time=0,
        type=EventType.REGIONAL, start_date=f"{year}-03-01", end_date=f"{year}-03-03",
    )


def test_each_event_carries_the_listing_s_coordinates():
    events = [event("2027isde1", 2027), event("2027nosuch", 2027)]
    rows = _read_events(Year(year=2027), events, place=_places(2027))["events"]
    place = _places(2027)("2027isde1")
    assert place is not None
    assert (rows[0]["lat"], rows[0]["lng"]) == (place[0], place[1])
    assert (rows[1]["lat"], rows[1]["lng"]) == (None, None)


def test_without_places_the_file_is_as_before():
    rows = _read_events(Year(year=2026), [event("2026casj", 2026)])["events"]
    assert "lat" not in rows[0] and "lng" not in rows[0]


def test_the_current_season_s_publish_writes_them(monkeypatch):
    rendered = {}

    def keep(plan, mutate=None):
        rendered.update({p: plan.uploads[k] for p, k in plan.blob_updates.items()})

    monkeypatch.setattr(constants, "CURR_YEAR", 2027)
    monkeypatch.setattr(storage, "read_manifest", lambda: Manifest())
    monkeypatch.setattr(storage, "get_events_db", lambda: [])
    monkeypatch.setattr(storage, "get_team_years_db", lambda: [])
    monkeypatch.setattr(storage, "_publish", keep)
    e = event("2027isde1", 2027)
    objs = (Year(year=2027), {}, {e.key: e}, {}, {}, {})
    storage.write_objs(objs, None, [Team(team=1, name="one")])
    row = json.loads(zlib.decompress(rendered["events/2027"]))["events"][0]
    assert row["lat"] is not None and row["lng"] is not None


def test_a_past_or_trailing_season_s_file_has_none():
    e = event("2026casj", 2026)
    objs = (Year(year=2026), {}, {e.key: e}, {}, {}, {})
    for live in (False, True):
        files = storage.render_site_blobs(2026, objs, [], live=live)
        row = json.loads(zlib.decompress(files["events/2026"]))["events"][0]
        assert "lat" not in row and "lng" not in row
