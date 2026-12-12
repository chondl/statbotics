"""Unsettled windows and season windows (contract 2.1, 2.2, 3.4), checked
against the vectors the frontend checks too."""

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import src.constants as constants
from src.data import trailing
from src.site.freshness import event_window, season_windows

VECTORS = json.loads((Path(__file__).parent / "data" / "freshness_vectors.json").read_text())


def test_event_windows_match_the_shared_vectors():
    for v in VECTORS["event_windows"]:
        window = event_window(v["start_date"], v["end_date"])
        assert window == tuple(v["window"])
        for now, unsettled in v["at"]:
            assert (window[0] <= now < window[1]) is unsettled


def test_season_windows_merge_touching_and_overlapping_windows():
    for v in VECTORS["season_windows"]:
        events = [
            {"key": f"2027e{i}", "start_date": s, "end_date": e}
            for i, (s, e) in enumerate(v["events"])
        ]
        windows = season_windows(events)
        assert windows == v["windows"]
        for now, expected in v["next_from"]:
            later = [w[0] for w in windows if w[0] > now]
            assert (min(later) if later else None) == expected


def test_season_windows_take_event_objects():
    events = [SimpleNamespace(key="2027a", start_date="2027-03-05", end_date="2027-03-07")]
    assert season_windows(events) == [[1804154400000, 1804680000000]]


def test_an_event_without_valid_dates_is_left_out_with_a_warning(capsys):
    events = [
        {"key": "2027bad", "start_date": "", "end_date": "2027-03-07"},
        {"key": "2027odd", "start_date": "2027-13-40", "end_date": "2027-03-07"},
        {"key": "2027none", "start_date": None, "end_date": None},
        {"key": "2027ok", "start_date": "2027-03-05", "end_date": "2027-03-07"},
    ]
    assert season_windows(events) == [[1804154400000, 1804680000000]]
    out = capsys.readouterr().out
    assert "WARNING: event without dates 2027bad" in out
    assert "WARNING: event without dates 2027odd" in out
    assert "WARNING: event without dates 2027none" in out
    assert event_window("", "2027-03-07") is None
    assert event_window("2027-03-05", "2027-3-7") is None


def test_trailing_py_agrees_with_the_shared_trailing_close_vectors(monkeypatch):
    for v in VECTORS["trailing_close"]:
        monkeypatch.setattr(constants, "CURR_YEAR", v["year"] + 1)
        close = datetime.fromtimestamp(v["close_ms"] / 1000, tz=timezone.utc)
        assert trailing._window_open_at(close - timedelta(milliseconds=1))
        assert not trailing._window_open_at(close)


def test_live_year_vectors(monkeypatch):
    for v in VECTORS["live_year_at"]:
        monkeypatch.setattr(constants, "CURR_YEAR", v["curr_year"])
        now = datetime.fromtimestamp(v["now"] / 1000, tz=timezone.utc)
        assert trailing._is_live_year_at(v["year"], now) is v["live"]
