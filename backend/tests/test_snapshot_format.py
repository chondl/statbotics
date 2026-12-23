import json
import pickle
import zlib

import attr
import numpy as np
import pytest
import zstandard

import src.google.snapshot as snap
from src.db.models import ETag, Event, Match, Team, TeamEvent, TeamYear, Year
from src.types.enums import (CompLevel, EventStatus, EventType, MatchStatus,
                             MatchWinner)
from tests.fake_gcs import FakeBucket

ZSTD_MAGIC = b"\x28\xb5\x2f\xfd"


def make_snapshot():
    year = Year(year=2026)
    team_years = {
        "254_2026": TeamYear(team=254, year=2026, epa=np.float64(90.25)),
        "1678_2026": TeamYear(team=1678, year=2026, epa=np.float64(88.5)),
    }
    events = {
        "2026cc": Event(
            key="2026cc",
            year=2026,
            name="Chezy Champs",
            type=EventType.OFFSEASON,
            status=EventStatus.COMPLETED,
            week=9,
        )
    }
    team_events = {
        "254_2026cc": TeamEvent(team=254, year=2026, event="2026cc"),
        "1678_2026cc": TeamEvent(team=1678, year=2026, event="2026cc"),
    }
    matches = {
        "2026cc_qm1": Match(
            key="2026cc_qm1",
            year=2026,
            event="2026cc",
            comp_level=CompLevel.QUAL,
            set_number=1,
            match_number=1,
            status=MatchStatus.COMPLETED,
            winner=MatchWinner.RED,
            red_1=254,
            red_2=1678,
            blue_1=118,
            blue_2=148,
            red_score=100,
            blue_score=90,
        )
    }
    etags = {
        "/events/2026": ETag(year=2026, path="/events/2026", etag="abc123"),
    }
    objs = (year, team_years, events, team_events, matches, etags)
    teams = [
        Team(team=254, name="The Cheesy Poofs", active=True),
        Team(team=1678, name="Citrus Circuits", active=True),
    ]
    return objs, teams


def legacy_serialize(objs, teams):
    # Byte-for-byte replica of the pre-schema-2 json+zlib writer.
    def dump_values(d):
        return [attr.asdict(o) for o in sorted(d.values(), key=lambda o: o.pk())]

    payload = {
        "schema": 1,
        "year": objs[0].year,
        "teams": [attr.asdict(t) for t in sorted(teams, key=lambda t: t.team)],
        "objs": {
            "year": attr.asdict(objs[0]),
            "team_years": dump_values(objs[1]),
            "events": dump_values(objs[2]),
            "team_events": dump_values(objs[3]),
            "matches": dump_values(objs[4]),
            "etags": dump_values(objs[5]),
        },
    }
    return zlib.compress(json.dumps(payload).encode("utf-8"))


def assert_snapshot_equal(got, expected):
    # Model.__eq__ compares pk() only, so compare full field dicts instead.
    got_objs, got_teams = got
    exp_objs, exp_teams = expected
    assert attr.asdict(got_objs[0]) == attr.asdict(exp_objs[0])
    for i in range(1, 6):
        assert set(got_objs[i]) == set(exp_objs[i])
        for k in exp_objs[i]:
            assert attr.asdict(got_objs[i][k]) == attr.asdict(exp_objs[i][k])
    key = lambda t: t.team  # noqa: E731
    assert [attr.asdict(t) for t in sorted(got_teams, key=key)] == [
        attr.asdict(t) for t in sorted(exp_teams, key=key)
    ]


def test_round_trip_equality():
    objs, teams = make_snapshot()
    raw = snap.serialize(objs, teams)
    assert raw[:4] == ZSTD_MAGIC
    assert_snapshot_equal(snap.deserialize(raw), (objs, teams))


def test_round_trip_preserves_enum_types():
    objs, teams = make_snapshot()
    got_objs, _ = snap.deserialize(snap.serialize(objs, teams))
    event = got_objs[2]["2026cc"]
    match = got_objs[4]["2026cc_qm1"]
    assert isinstance(event.type, EventType)
    assert isinstance(event.status, EventStatus)
    assert isinstance(match.comp_level, CompLevel)
    assert isinstance(match.status, MatchStatus)
    assert isinstance(match.winner, MatchWinner)


def test_a_json_snapshot_is_refused():
    """The JSON snapshot reader is gone (C5, F8.3): such a snapshot is
    refused like any other format this code does not read."""
    objs, teams = make_snapshot()
    raw = legacy_serialize(objs, teams)
    assert raw[:1] == b"\x78"
    with pytest.raises(ValueError, match="unrecognized snapshot format"):
        snap.deserialize(raw)


def test_deserialize_rejects_unknown_magic():
    with pytest.raises(Exception):
        snap.deserialize(b"not a snapshot")


def patch_bucket(monkeypatch, raw):
    bucket = FakeBucket()
    bucket.objects[snap.snapshot_key(2026)] = raw
    monkeypatch.setattr(snap, "_bucket", lambda: bucket)


def new_format_blob(schema=None, fingerprint=None):
    objs, teams = make_snapshot()
    payload = {
        "schema": snap.SNAPSHOT_SCHEMA if schema is None else schema,
        "fingerprint": (
            snap._models_fingerprint() if fingerprint is None else fingerprint
        ),
        "year": 2026,
        "teams": teams,
        "objs": objs,
    }
    return zstandard.ZstdCompressor(level=3).compress(pickle.dumps(payload, protocol=5))


def test_read_snapshot_happy_path(monkeypatch):
    objs, teams = make_snapshot()
    patch_bucket(monkeypatch, snap.serialize(objs, teams))
    got = snap.read_snapshot(2026)
    assert isinstance(got, snap.Loaded)
    assert_snapshot_equal((got.objs, got.teams), (objs, teams))


@pytest.mark.parametrize(
    "raw",
    [
        ZSTD_MAGIC + b"\x00garbage",
        b"not a snapshot",
        new_format_blob(schema=3),
        new_format_blob(fingerprint="0" * 16),
    ],
    ids=["corrupt", "unknown-format", "wrong-schema", "wrong-fingerprint"],
)
def test_read_snapshot_refuses_what_it_cannot_load(monkeypatch, raw):
    patch_bucket(monkeypatch, raw)
    assert isinstance(snap.read_snapshot(2026), snap.Refused)


def test_read_snapshot_absent_and_unreadable(monkeypatch):
    bucket = FakeBucket()
    monkeypatch.setattr(snap, "_bucket", lambda: bucket)
    assert snap.read_snapshot(2026) == snap.Absent()

    def download_fails(blob):
        raise ConnectionError("storage did not answer")

    bucket.objects[snap.snapshot_key(2026)] = b"anything"
    bucket.before_download.append(download_fails)
    assert snap.read_snapshot(2026) == snap.Unreadable("ConnectionError")


@pytest.mark.parametrize("state", ["absent", "unreadable", "refused"])
def test_a_partial_trailing_cycle_by_the_snapshot_s_state(state, monkeypatch, failures_seen, trailing_open):
    """Absent or refused escalates to a full trailing cycle [D8]; unreadable
    fails, recorded, and the cycle does not run."""
    import src.data.main as data_main
    from src.data import trailing

    given = STATES[state]
    ran = []
    monkeypatch.setattr(data_main, "DISABLE_GCS", False)
    monkeypatch.setattr(data_main, "read_snapshot", lambda y: given)
    monkeypatch.setattr(data_main, "write_trailing_status", lambda status: None)
    monkeypatch.setattr(data_main, "load_teams_tba", lambda cache=True: [])
    monkeypatch.setattr(data_main, "process_year", lambda *a, **k: ran.append(a[1]))
    monkeypatch.setattr(data_main, "stamp_trailing_bootstrap", lambda year: None)
    monkeypatch.setattr(data_main, "chain_pending_now", lambda: False)
    result = data_main.update_trailing_year(full=False)
    ty = str(trailing.trailing_year())
    if state == "unreadable":
        assert result["failed"] is True and result["status"] == "error"
        assert ran == []
        assert ("cycle-trailing", "fail", "snapshot-unreadable", ty) in failures_seen
    else:
        assert result["status"] == "success" and result["full"] is True
        assert ran == [False]  # process_year(partial=False): a full cycle
        assert ("cycle-trailing", "note", f"snapshot-{state}", ty) in failures_seen


# ------------------------------------------- the three states at each caller
#
# The details' table "The snapshot's three states" (F4.6), one row per state
# and one column per caller. Each caller's outcome is read from what it
# scheduled or ran and from the failure record's test hook.


def _gate_client(monkeypatch, calls):
    import src.data.router as dr
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from src.google import storage
    from src.google.publish import Manifest

    monkeypatch.setattr(dr.requests, "get", lambda url, **kw: calls.append(url))
    monkeypatch.setattr(dr, "check_year_partial_tba", lambda y, e, t: False)
    monkeypatch.setattr(dr.home, "stamp_checked", lambda: False)
    monkeypatch.setattr(storage, "read_manifest", lambda b=None: Manifest())
    app = FastAPI()
    app.include_router(dr.site_router, prefix="/v3/site")
    return dr, TestClient(app)


STATES = {
    "absent": snap.Absent(),
    "unreadable": snap.Unreadable("ServiceUnavailable"),
    "refused": snap.Refused("snapshot schema 3 != expected 2"),
}


@pytest.mark.parametrize("state", list(STATES))
def test_each_of_the_three_states_gives_its_outcome_at_each_caller(
    state, monkeypatch, failures_seen, trailing_open
):
    import src.constants as constants
    import src.data.main as data_main
    from src import failures
    from src.data import trailing
    from src.google.publish import Manifest

    given = STATES[state]
    curr, ty = constants.CURR_YEAR, trailing.trailing_year()
    loaded = snap.Loaded((None, {}, {}, {}, {}, {}), [])

    def recorded(source):
        return [(w, k, s) for src, w, k, s in failures_seen if src == source and w != "start"]

    # The gate, current season (the trailing season's snapshot loads).
    calls = []
    dr, client = _gate_client(monkeypatch, calls)
    monkeypatch.setattr(dr, "read_snapshot", lambda y: given if y == curr else loaded)
    monkeypatch.setattr(dr, "chain_gate_pending", lambda: False)
    monkeypatch.setattr(
        dr.gcs_storage, "read_manifest", lambda b=None: Manifest(trailing_year=ty)
    )
    resp = client.get("/v3/site/update_curr_year")
    if state == "unreadable":
        assert resp.status_code == 500
        assert recorded("tick") == [("fail", "snapshot-unreadable", str(curr))]
        assert calls == []
    else:
        assert resp.status_code == 200
        assert resp.json()["reason"] == f"snapshot-{state}"
        assert recorded("tick") == [("note", f"snapshot-{state}", str(curr))]
        # The cycle, then the tick's payment after it (a request of its own).
        assert [c.rsplit("/v3/", 1)[1] for c in calls] == ["data/reset_curr_year", "data/pay_owed"]

    # The gate, trailing season (the current season's snapshot loads).
    failures_seen.clear()
    calls.clear()
    monkeypatch.setattr(dr, "read_snapshot", lambda y: given if y == ty else loaded)
    resp = client.get("/v3/site/update_curr_year")
    if state == "unreadable":
        assert resp.status_code == 500
        assert recorded("tick") == [("fail", "snapshot-unreadable", str(ty))]
        assert calls == []
    else:
        assert resp.status_code == 200 and resp.json()["trailing"] == "full"
        assert recorded("tick") == [("note", f"snapshot-{state}", str(ty))]
        assert [c.rsplit("/v3/", 1)[1] for c in calls] == ["data/update_trailing_year?full=1", "data/pay_owed"]

    # A partial current-season cycle: it never runs from anything but a
    # loaded snapshot.
    failures_seen.clear()
    ran = []
    monkeypatch.setattr(data_main, "DISABLE_GCS", False)
    monkeypatch.setattr(data_main, "read_snapshot", lambda y: given)
    monkeypatch.setattr(data_main, "process_year", lambda *a, **k: ran.append(a))
    with failures.run("cycle-current", long=True):
        assert data_main.update_curr_year(partial=True, tba_partial=True) is None
    assert ran == []
    kind = "fail" if state == "unreadable" else "note"
    assert recorded("cycle-current") == [(kind, f"snapshot-{state}", str(curr))]

    # The team refresh: fails, recorded, in every state.
    failures_seen.clear()
    monkeypatch.setattr(data_main, "load_teams_tba", lambda cache=True: [])
    with failures.run("job-team-refresh", long=True) as run:
        assert data_main.refresh_teams() == {"teams_updated": 0}
    assert run.failed
    if state == "unreadable":
        assert recorded("job-team-refresh") == [("fail", "snapshot-unreadable", str(curr))]
    else:
        assert recorded("job-team-refresh") == [
            ("note", f"snapshot-{state}", str(curr)),
            ("fail", "run-failed", str(curr)),
        ]
