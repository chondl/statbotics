"""The site router after the way back's retirement (requirements F3.1, F3.2).

The ten page routes and the router's root are gone; the routes of the filtered
Noteworthy tab and the filtered Upcoming Matches tab stay, mounted where the
pages call them.
"""

from fastapi.testclient import TestClient

import main
from src.site import match as site_match
from src.site.router import router as site_router

FILTERED = {"/upcoming_matches", "/noteworthy_matches/{year}"}

REMOVED = (
    "/v3/site/",
    "/v3/site/events/all",
    "/v3/site/events/2027",
    "/v3/site/event/2027casf",
    "/v3/site/event/2027casf/team_matches/254",
    "/v3/site/match/2027casf_qm1",
    "/v3/site/teams/all",
    "/v3/site/team/254",
    "/v3/site/team/254/2027",
    "/v3/site/team_years/2027",
    "/v3/site/team_year/2027/254/matches",
)


class _Match:
    def __init__(self, key):
        self.key = key

    def to_dict(self):
        return {"key": self.key}


def test_the_site_router_serves_only_the_two_filtered_routes():
    assert {r.path for r in site_router.routes} == FILTERED
    client = TestClient(main.app)
    for path in REMOVED:
        assert client.get(path).status_code == 404, path


def test_the_two_filtered_routes_answer(monkeypatch):
    asked = {}

    def upcoming(**kwargs):
        asked["upcoming"] = kwargs
        return [(_Match("2027casf_qm1"), "Silicon Valley")]

    def noteworthy(year, scope, matches, events, whole):
        asked["noteworthy"] = {"year": year, "scope": scope}
        return {"high_score": [{"key": "2027casf_qm2"}]}

    monkeypatch.setattr(site_match, "get_upcoming_matches", upcoming)
    monkeypatch.setattr(site_match, "get_events", lambda year: [])
    monkeypatch.setattr(site_match, "get_completed_matches", lambda year, fields: [])
    monkeypatch.setattr(site_match, "filtered_answer", noteworthy)
    client = TestClient(main.app)

    res = client.get("/v3/site/upcoming_matches?country=USA&elim=qual&limit=5")
    assert res.status_code == 200
    assert res.json() == [{"match": {"key": "2027casf_qm1"}, "event_name": "Silicon Valley"}]
    assert asked["upcoming"]["country"] == "USA"
    assert asked["upcoming"]["elim"] is False
    assert asked["upcoming"]["limit"] == 5

    res = client.get("/v3/site/noteworthy_matches/2027?district=fim&week=3")
    assert res.status_code == 200
    assert res.json() == {"high_score": [{"key": "2027casf_qm2"}]}
    assert asked["noteworthy"]["year"] == 2027
    assert asked["noteworthy"]["scope"].district == "fim"
    assert asked["noteworthy"]["scope"].week == 3
