from datetime import datetime, timedelta, timezone

import pytest

import src.data.tba as data_tba
import src.tba.cache as tba_cache
import src.tba.read_tba as rt
from src import clock, failures
from src.data.utils import create_objs
from src.db.models import Event
from src.tba.constants import EVENT_TYPE_OVERRIDES, EVENT_WEEKS
from src.types.enums import EventStatus, EventType
from tests.fake_tba import FakeTBA

YEAR = 2026
FUTURE = (datetime.now() + timedelta(days=30)).strftime("%Y-%m-%d")
PAST = (datetime.now() - timedelta(days=30)).strftime("%Y-%m-%d")


def mk_event(key, event_type, week=None, start_date=PAST, end_date=PAST):
    return {
        "key": key,
        "event_type": event_type,
        "district": None,
        "week": week,
        "name": f"Event {key}",
        "country": "USA",
        "state_prov": "IN",
        "start_date": start_date,
        "end_date": end_date,
        "webcasts": [],
    }


def mk_teams(nums):
    return [{"key": f"frc{n}"} for n in nums]


def mk_match(red, blue):
    return {
        "alliances": {
            "red": {"team_keys": [f"frc{t}" for t in red]},
            "blue": {"team_keys": [f"frc{t}" for t in blue]},
        }
    }


def patch_tba(monkeypatch, events, extra=None, calls=None):
    payloads = {f"events/{YEAR}": events, "events/2024": events, **(extra or {})}

    def _get(path, etag=None, cache=True, fresh=False):
        if calls is not None:
            calls.append((path, etag, cache, fresh))
        return payloads.get(path, []), None

    monkeypatch.setattr(rt, "get_tba", _get)


def get_keys(year=YEAR):
    out, _ = rt.get_events(year)
    return {e["key"]: e for e in out}


def test_offseason_event_ingested_as_week9_offseason(monkeypatch):
    patch_tba(
        monkeypatch,
        [mk_event("2026iri", 99)],
        {
            "event/2026iri/teams/simple": mk_teams(range(1, 40)),
            "event/2026iri/matches": [mk_match([1, 2, 3], [4, 5, 6])],
        },
    )
    events = get_keys()
    assert "2026iri" in events
    assert events["2026iri"]["type"] == EventType.OFFSEASON
    assert events["2026iri"]["week"] == 9


def test_preseason_dropped(monkeypatch):
    patch_tba(
        monkeypatch,
        [mk_event("2026week0", 100)],
        {
            "event/2026week0/teams/simple": mk_teams(range(1, 40)),
            "event/2026week0/matches": [mk_match([1, 2, 3], [4, 5, 6])],
        },
    )
    assert "2026week0" not in get_keys()


def test_offseason_before_2025_dropped(monkeypatch):
    patch_tba(
        monkeypatch,
        [mk_event("2024cc", 99)],
        {
            "event/2024cc/teams/simple": mk_teams(range(1, 40)),
            "event/2024cc/matches": [mk_match([1, 2, 3], [4, 5, 6])],
        },
    )
    assert "2024cc" not in get_keys(2024)


def test_under_6_teams_dropped(monkeypatch):
    patch_tba(
        monkeypatch,
        [mk_event("2026tiny", 99)],
        {
            "event/2026tiny/teams/simple": mk_teams([1, 2, 3, 4, 5]),
            "event/2026tiny/matches": [],
        },
    )
    assert "2026tiny" not in get_keys()


def test_placeholder_team_event_kept(monkeypatch):
    """FIRST's demo teams (9970-9999) fill out odd rosters at offseason
    events. Dropping the whole event over them cost ~27 of 64 type-99 events
    in 2026 alone. The EPA protection they were guarding lives one layer
    down: template.py sets skip_update for any match containing a placeholder
    team, and offseason events are frozen regardless."""
    patch_tba(
        monkeypatch,
        [mk_event("2026ph", 99)],
        {
            "event/2026ph/teams/simple": mk_teams([1, 2, 3, 4, 5, 9971]),
            "event/2026ph/matches": [mk_match([1, 2, 3], [4, 5, 9971])],
        },
    )
    events = get_keys()
    assert "2026ph" in events
    assert events["2026ph"]["type"] == EventType.OFFSEASON
    assert events["2026ph"]["week"] == 9


# B-team events are no longer dropped — they are ingested with the second
# robot packed into the team id. See tests/test_b_team_keys.py.


def test_matchless_past_event_dropped(monkeypatch):
    patch_tba(
        monkeypatch,
        [mk_event("2026dead", 99, end_date=PAST)],
        {
            "event/2026dead/teams/simple": mk_teams(range(1, 40)),
            "event/2026dead/matches": [],
        },
    )
    assert "2026dead" not in get_keys()


def test_matchless_upcoming_event_kept(monkeypatch):
    patch_tba(
        monkeypatch,
        [mk_event("2026cc", 99, start_date=FUTURE, end_date=FUTURE)],
        {
            "event/2026cc/teams/simple": mk_teams(range(1, 40)),
            "event/2026cc/matches": [],
        },
    )
    events = get_keys()
    assert "2026cc" in events
    assert events["2026cc"]["week"] == 9


def test_event_type_override_beats_offseason(monkeypatch):
    # 2026isrtp, played during the season, counts for it (EVENT_TYPE_OVERRIDES -> DISTRICT).
    # TBA files it as offseason and gives it no week, as here; without EVENT_WEEKS it was
    # dropped. It must bypass the offseason path: DISTRICT type, its own week (4 at TBA, 5 on
    # the site), and none of the offseason quality filter's TBA calls.
    patch_tba(monkeypatch, [mk_event("2026isrtp", 99, week=None)])
    events = get_keys()
    assert "2026isrtp" in events
    assert events["2026isrtp"]["type"] == EventType.DISTRICT
    assert events["2026isrtp"]["week"] == 5


def test_every_event_overridden_to_a_season_type_has_a_week():
    seasonal = {k for k, t in EVENT_TYPE_OVERRIDES.items() if t != EventType.OFFSEASON}
    assert seasonal == set(EVENT_WEEKS)


def test_district_forced_offseason_by_override(monkeypatch):
    # 2026isde1, 2026isde2, and 2026iscmp are real entries in
    # EVENT_TYPE_OVERRIDES (-> OFFSEASON): official Israeli district events
    # that ran AFTER Worlds 2026 finished (war-delayed), so they must not
    # move season EPA/standings or next season's seed. The override makes
    # them week-9 offseason events; the sandbox handles the rest downstream.
    patch_tba(
        monkeypatch,
        [
            mk_event("2026isde1", 1, week=16),
            mk_event("2026isde2", 1, week=17),
            mk_event("2026iscmp", 2, week=18),
        ],
    )
    events = get_keys()
    for key in ("2026isde1", "2026isde2", "2026iscmp"):
        assert events[key]["type"] == EventType.OFFSEASON
        assert events[key]["week"] == 9


def test_pre_worlds_israeli_districts_stay_district(monkeypatch):
    # 2026isde3/2026isde4 ran BEFORE Worlds and are deliberately absent from
    # EVENT_TYPE_OVERRIDES: they stay ordinary district events and keep
    # updating season EPA.
    patch_tba(monkeypatch, [mk_event("2026isde3", 1, week=2)])
    events = get_keys()
    assert events["2026isde3"]["type"] == EventType.DISTRICT
    assert events["2026isde3"]["week"] == 3


def test_regular_regional_unaffected(monkeypatch):
    patch_tba(monkeypatch, [mk_event("2026gal", 0, week=0)])
    events = get_keys()
    assert events["2026gal"]["type"] == EventType.REGIONAL
    assert events["2026gal"]["week"] == 1


"""
Offseason quality-filter probes are tiered (TBA cache design §2.3). Partial
cycles re-run the filters every cycle, so the per-event roster/match fetches
must not hit the network every time: serve the pickle unless the manifest
says the path has gone stale.
"""


def _seed(url, age_hours):
    ts = datetime.utcnow() - timedelta(hours=age_hours)
    tba_cache._manifest[url] = {
        "etag": 'W/"x"',
        "last_validated": ts.strftime("%Y-%m-%dT%H:%M:%SZ"),
    }


def _probe_flags(monkeypatch, key="2026tier", tier_probes=True):
    calls = []
    patch_tba(
        monkeypatch,
        [mk_event(key, 99)],
        {
            f"event/{key}/teams/simple": mk_teams(range(1, 40)),
            f"event/{key}/matches": [mk_match([1, 2, 3], [4, 5, 6])],
        },
        calls=calls,
    )
    rt.get_events(YEAR, cache=False, tier_probes=tier_probes)
    return {path: cache for path, _etag, cache, _fresh in calls if key in path}


def test_fresh_offseason_probes_serve_the_pickle(monkeypatch):
    key = "2026fresh"
    _seed(f"event/{key}/teams/simple", age_hours=1)
    _seed(f"event/{key}/matches", age_hours=1)
    flags = _probe_flags(monkeypatch, key)
    assert flags[f"event/{key}/teams/simple"] is True
    assert flags[f"event/{key}/matches"] is True


def test_stale_offseason_probes_revalidate(monkeypatch):
    key = "2026stale"
    _seed(f"event/{key}/teams/simple", age_hours=25)
    _seed(f"event/{key}/matches", age_hours=25)
    flags = _probe_flags(monkeypatch, key)
    assert flags[f"event/{key}/teams/simple"] is False
    assert flags[f"event/{key}/matches"] is False


def test_cold_offseason_probes_fetch_normally(monkeypatch):
    # No manifest state: nothing to revalidate against, so the plain cache
    # path runs and get_tba fetches because no pickle exists yet.
    key = "2026cold"
    tba_cache._manifest.pop(f"event/{key}/teams/simple", None)
    tba_cache._manifest.pop(f"event/{key}/matches", None)
    flags = _probe_flags(monkeypatch, key)
    assert flags[f"event/{key}/teams/simple"] is True
    assert flags[f"event/{key}/matches"] is True


def test_full_cycle_probes_keep_plain_cache(monkeypatch):
    # cache=True (historical/full runs) is untouched by the tier.
    key = "2026full"
    _seed(f"event/{key}/teams/simple", age_hours=99)
    calls = []
    patch_tba(
        monkeypatch,
        [mk_event(key, 99)],
        {
            f"event/{key}/teams/simple": mk_teams(range(1, 40)),
            f"event/{key}/matches": [mk_match([1, 2, 3], [4, 5, 6])],
        },
        calls=calls,
    )
    rt.get_events(YEAR, cache=True)
    flags = {p: c for p, _e, c, _f in calls if key in p}
    assert flags[f"event/{key}/teams/simple"] is True


def test_full_cycle_revalidates_every_probe(monkeypatch):
    """A full cycle is an explicit rebuild from TBA, so the tier must not
    apply: a roster cached while the event was still empty would otherwise
    survive the rebuild and keep the event dropped. 2026mirr hit exactly this
    on the first deploy — TBA had 30 teams, the reprocess served a stale
    pickle, and the event stayed missing."""
    key = "2026rebuild"
    _seed(f"event/{key}/teams/simple", age_hours=1)  # fresh: the tier would skip
    _seed(f"event/{key}/matches", age_hours=1)
    flags = _probe_flags(monkeypatch, key, tier_probes=False)
    assert flags[f"event/{key}/teams/simple"] is False
    assert flags[f"event/{key}/matches"] is False


"""
TBA's answers read for what they say (requirements F2.1 to F2.3), and the
event correction table (F6.4). These run the production reader of every
answer through tests/fake_tba.py.
"""


@pytest.fixture
def fake(monkeypatch, tmp_path):
    return FakeTBA.install(monkeypatch, tmp_path)


def _stored_event(key):
    return Event(
        key=key,
        year=YEAR,
        name=f"Event {key}",
        time=0,
        country="USA",
        state="IN",
        district=None,
        start_date=PAST,
        end_date=PAST,
        type=EventType.OFFSEASON,
        week=9,
        status=EventStatus.COMPLETED,
    )


def _partial_cycle(objs):
    with failures.run("cycle-current", long=True) as run:
        _, objs = data_tba.process_year(YEAR, [], objs, partial=True, cache=False)
    return objs, run


@pytest.mark.parametrize(
    "outage, kind",
    [(503, "tba-unavailable"), ("timeout", "tba-unavailable"), (429, "tba-limited")],
)
def test_an_outage_or_a_429_keeps_the_previous_inclusion_and_is_a_note(
    fake, failures_seen, outage, kind
):
    fake.answer(f"events/{YEAR}", [mk_event("2026keep", 99), mk_event("2026new", 99)])
    for key in ("2026keep", "2026new"):
        path = f"event/{key}/teams/simple"
        if outage == "timeout":
            fake.timeout(path)
        else:
            fake.status(path, outage)
    objs = create_objs(YEAR)
    objs[2]["2026keep"] = _stored_event("2026keep")

    objs, run = _partial_cycle(objs)

    assert "2026keep" in objs[2]  # included before: stays included
    assert "2026new" not in objs[2]  # met for the first time: stays out
    assert ("cycle-current", "note", kind, "2026keep") in failures_seen
    assert ("cycle-current", "note", kind, "2026new") in failures_seen
    assert run.failed is False


def test_a_404_or_an_empty_list_is_not_viable(fake):
    fake.answer(
        f"events/{YEAR}",
        [mk_event("2026noteams", 99), mk_event("2026empty", 99), mk_event("2026nomatches", 99)],
    )
    # 2026noteams: no recording, so TBA answers 404 for its team list.
    fake.answer("event/2026empty/teams/simple", [])
    fake.answer("event/2026nomatches/teams/simple", mk_teams(range(1, 40)))
    # 2026nomatches/matches: 404, and the event has ended.
    out, _ = rt.get_events(YEAR)
    assert out == []


def test_an_unparseable_match_is_not_counted_and_is_a_failure(fake, failures_seen, private):
    fake.answer(f"events/{YEAR}", [mk_event("2026bad", 99), mk_event("2026allbad", 99)])
    good, bad = mk_match([1, 2, 3], [4, 5, 6]), mk_match([1, 2, "??"], [4, 5, 6])
    for key in ("2026bad", "2026allbad"):
        fake.answer(f"event/{key}/teams/simple", mk_teams(range(1, 40)))
    fake.answer("event/2026bad/matches", [good, bad])
    fake.answer("event/2026allbad/matches", [bad])

    with failures.run("cycle-current", long=True) as run:
        out, _ = rt.get_events(YEAR, cache=False)

    keys = {e["key"] for e in out}
    assert "2026bad" in keys  # one readable match counts
    assert "2026allbad" not in keys  # no readable match, and the event has ended
    assert ("cycle-current", "fail", "tba-unreadable", "2026bad") in failures_seen
    assert ("cycle-current", "fail", "tba-unreadable", "2026allbad") in failures_seen
    assert run.failed is True
    assert any("/event/2026bad/matches." in k for k, _ in private.list("evidence/tba/"))


def test_the_failure_clears_with_a_readable_answer_or_once_the_event_is_settled(
    fake, failures_seen, monkeypatch
):
    fake.answer(f"events/{YEAR}", [mk_event("2026bad", 99)])
    fake.answer("event/2026bad/teams/simple", mk_teams(range(1, 40)))
    fake.answer("event/2026bad/matches", [mk_match([1, 2, 3], [4, 5, 6])])
    with failures.run("cycle-current", long=True):
        rt.get_events(YEAR, cache=False)
    assert ("cycle-current", "clear", "tba-unreadable", "2026bad") in failures_seen

    # 48 hours after its end an event not read again clears too: the daily
    # tier passes over it in a partial cycle.
    failures_seen.clear()
    end = datetime(2026, 12, 1)
    stored = _stored_event("2026late")
    stored.start_date = stored.end_date = end.strftime("%Y-%m-%d")
    fake.answer(f"events/{YEAR}", [])
    objs = create_objs(YEAR)
    objs[2]["2026late"] = stored

    def at(when):
        # The settled check is a calendar reading.
        monkeypatch.setattr(clock, "_wall_s", lambda: when.replace(tzinfo=timezone.utc).timestamp())
        failures_seen.clear()
        _partial_cycle(objs)
        return ("cycle-current", "clear", "tba-unreadable", "2026late") in failures_seen

    assert at(end + timedelta(hours=24 + 12 + 47)) is False  # still unsettled
    # Settled at end + 84 h, but still in the active tier through its end date + 3 days
    # (in_event_window, the same calendar clock): the first partial cycle after that
    # passes over it and clears it.
    assert at(end + timedelta(hours=24 + 12 + 49)) is False
    assert at(end + timedelta(days=4, hours=1)) is True


def test_an_event_correction_table_entry_replaces_tba_s_time_zone(fake, monkeypatch):
    event = mk_event("2026tz", 0, week=1)
    event["timezone"] = "America/Not_A_Zone"
    other = mk_event("2026ok", 0, week=1)
    other["timezone"] = "America/Chicago"
    fake.answer(f"events/{YEAR}", [event, other])
    monkeypatch.setitem(
        rt.EVENT_CORRECTIONS, "2026tz", {"timezone": "America/Indiana/Indianapolis"}
    )
    out = {e["key"]: e for e in rt.get_events(YEAR)[0]}
    assert out["2026tz"]["timezone"] == "America/Indiana/Indianapolis"
    assert out["2026ok"]["timezone"] == "America/Chicago"
