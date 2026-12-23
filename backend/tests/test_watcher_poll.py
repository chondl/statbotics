"""The asking tiers (the design, "What is asked, every day of a live season"; the
details, "Asking TBA"): pure, on a season's events and the calendar clock."""

from datetime import datetime, timezone

from src.watcher import asking
from src.watcher.asking import Ask
from src.watcher.config import Settings

S = Settings(cycle_s=1, mid_s=300, far_s=1800, ended_s=300)
NOW = datetime(2026, 3, 21, 18, 0, tzinfo=timezone.utc)
NOW_MS = int(NOW.timestamp() * 1000)
MIN = 60_000


def event(key: str, start: str, end: str) -> dict:
    return {"key": key, "start_date": start, "end_date": end}


EVENTS = [
    event("2026play", "2026-03-19", "2026-03-21"),  # playing
    event("2026next", "2026-03-26", "2026-03-28"),  # starts within 7 days
    event("2026mid", "2026-04-20", "2026-04-22"),  # within 60 days
    event("2026far", "2026-07-01", "2026-07-03"),  # further out
    event("2026ended", "2026-03-18", "2026-03-19"),  # past its window, not settled
    event("2026done", "2026-03-05", "2026-03-07"),  # settled
]


def paths(asks):
    return [a.path for a in asks]


def test_tiers():
    """Every cycle the season's event list (conditional), then each event by its tier;
    the slower tiers only once their interval has passed since their last ask."""
    kinds = {e["key"]: asking.tier(e, NOW_MS, S) for e in EVENTS}
    assert kinds == {
        "2026play": asking.PLAYING,
        "2026next": asking.PLAYING,
        "2026mid": asking.MID,
        "2026far": asking.FAR,
        "2026ended": asking.ENDED,
        "2026done": asking.SETTLED,
    }
    first = asking.first_asks(2026, EVENTS, NOW_MS, {}, S)
    assert first[0] == Ask("events/2026", True)
    assert set(paths(first)) == {
        "events/2026",
        *(f"event/{k}/matches" for k in ("2026play", "2026next", "2026mid", "2026far", "2026ended")),
        *(f"event/{k}/teams/simple" for k in ("2026play", "2026next", "2026mid", "2026far")),
    }
    # Matches are asked before any team list, so their answers come back first.
    assert max(i for i, a in enumerate(first) if a.path.endswith("/matches")) < min(
        i for i, a in enumerate(first) if a.path.endswith("/teams/simple")
    )
    asked = {a.path: NOW_MS for a in first}
    later = asking.first_asks(2026, EVENTS, NOW_MS + 4 * MIN, asked, S)
    assert set(paths(later)) == {
        "events/2026",
        "event/2026play/matches", "event/2026play/teams/simple",
        "event/2026next/matches", "event/2026next/teams/simple",
    }
    later = asking.first_asks(2026, EVENTS, NOW_MS + 5 * MIN, asked, S)
    assert "event/2026mid/matches" in paths(later) and "event/2026ended/matches" in paths(later)
    assert "event/2026far/matches" not in paths(later)
    assert "event/2026far/matches" in paths(asking.first_asks(2026, EVENTS, NOW_MS + 30 * MIN, asked, S))
    # Rankings and alliances follow a change of the event's matches.
    assert asking.follow_asks(["2026play"], []) == [
        Ask("event/2026play/rankings", True), Ask("event/2026play/alliances", True)
    ]


def test_team_lists_unconditional():
    """A team list is asked without its ETag, whatever was answered before; matches and
    the event list carry theirs."""
    asks = asking.first_asks(2026, EVENTS, NOW_MS, {}, S)
    assert all(not a.conditional for a in asks if a.path.endswith("/teams/simple"))
    assert all(a.conditional for a in asks if not a.path.endswith("/teams/simple"))


def _match(level: str, n: int, scored: bool) -> dict:
    score = 50 if scored else -1
    return {
        "key": f"2026play_{level}{n}",
        "comp_level": level,
        "alliances": {"red": {"score": score}, "blue": {"score": score}},
    }


def test_alliances_while_chosen():
    """Between the last qualification match and the first playoff match the alliances are
    asked every cycle, with no match changing; before and after, only when matches
    changed."""
    choosing = [_match("qm", 1, True), _match("qm", 2, True), _match("sf", 1, False)]
    assert asking.choosing_alliances(choosing)
    assert not asking.choosing_alliances([_match("qm", 1, True), _match("qm", 2, False), _match("sf", 1, False)])
    assert not asking.choosing_alliances([_match("qm", 1, True), _match("sf", 1, True)])
    assert not asking.choosing_alliances([])
    assert asking.follow_asks([], ["2026play"]) == [Ask("event/2026play/alliances", True)]


def test_ended_until_settled():
    """An event past its watch window is asked for its matches alone, every `ended_s`,
    until it settles (84 h after its end date), then not at all (the nightly pass)."""
    ended = event("2026ended", "2026-03-18", "2026-03-19")
    just_after = int(datetime(2026, 3, 20, 13, 0, tzinfo=timezone.utc).timestamp() * 1000)
    assert asking.tier(ended, just_after, S) == asking.ENDED
    asks = asking.first_asks(2026, [ended], just_after, {}, S)
    assert paths(asks) == ["events/2026", "event/2026ended/matches"]
    assert paths(asking.first_asks(2026, [ended], just_after + MIN, {"event/2026ended/matches": just_after}, S)) == [
        "events/2026"
    ]
    settled = int(datetime(2026, 3, 23, 12, 0, tzinfo=timezone.utc).timestamp() * 1000)
    assert asking.tier(ended, settled, S) == asking.SETTLED
    assert paths(asking.first_asks(2026, [ended], settled, {}, S)) == ["events/2026"]
    # A watch day is one with an event inside its window.
    assert asking.is_watch_day([ended], just_after - 3 * 3_600_000)
    assert not asking.is_watch_day([ended], settled)


def test_rankings_and_alliances_every_cycle_in_the_window():
    """As the tick reads an active event's rankings and alliances before its matches
    shortcut: within the watch window, rankings once a match is scored and alliances once
    the qualification matches are over (or there are none), every cycle, whatever changed;
    outside it, none."""
    held = {
        "2026play": [_match("qm", 1, True), _match("qm", 2, False)],
        "2026next": [],
        "2026ended": [_match("qm", 1, True)],
    }
    asks = asking.standing_asks(EVENTS, NOW_MS, lambda k: held.get(k))
    assert asks == [Ask("event/2026play/rankings", True)]
    held["2026play"][1] = _match("qm", 2, True)
    assert paths(asking.standing_asks(EVENTS, NOW_MS, lambda k: held.get(k))) == [
        "event/2026play/rankings", "event/2026play/alliances"
    ]
    # A division event with no qualification matches: its alliances from the window's start.
    division = event("2026div", "2026-03-21", "2026-03-22")
    assert paths(asking.standing_asks([division], NOW_MS, lambda k: [])) == ["event/2026div/alliances"]


def test_undated_event_asked_every_cycle():
    """An event without two valid dates is asked every cycle, matches and team list."""
    undated = {"key": "2026nodate", "start_date": None, "end_date": "2026-03-21"}
    assert asking.tier(undated, NOW_MS, S) == asking.PLAYING
    assert paths(asking.first_asks(2026, [undated], NOW_MS, {"event/2026nodate/matches": NOW_MS}, S)) == [
        "events/2026", "event/2026nodate/matches", "event/2026nodate/teams/simple"
    ]
