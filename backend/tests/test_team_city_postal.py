"""Teams keep TBA's city and postal code (item 7). The record below is TBA's
/team/frc254 answer of 2026-12-11 07:55 UTC (Thu 12-10 23:55 PT), cut to the fields
read_tba.get_teams reads; /teams/{page} carries the same full records."""

from src.data import tba as data_tba
from src.tba import read_tba

TEAM_254 = {
    "key": "frc254",
    "nickname": "The Cheesy Poofs",
    "city": "San Jose",
    "state_prov": "California",
    "country": "USA",
    "postal_code": "95126",
    "rookie_year": 1999,
}


def _fake_get_tba(url, etag=None, cache=True, fresh=False):
    if url == "teams/0":
        return [TEAM_254], None
    return False, None


def test_get_teams_keeps_city_and_postal_code(monkeypatch):
    monkeypatch.setattr(read_tba, "get_tba", _fake_get_tba)
    (team,) = read_tba.get_teams(cache=False)
    assert (team["city"], team["postal_code"]) == ("San Jose", "95126")


def test_load_teams_puts_them_on_the_team_row(monkeypatch):
    monkeypatch.setattr(read_tba, "get_tba", _fake_get_tba)
    monkeypatch.setattr(data_tba.tba_cache, "hydrate", lambda *a, **k: None)
    (team,) = data_tba.load_teams(cache=False)
    assert (team.city, team.postal_code) == ("San Jose", "95126")
    assert team.to_dict()["postal_code"] == "95126"
