"""The stand-in for TBA (the match-day rehearsal's design, "The stand-in"): what it serves at
a moment, read from the slice of the 2026 recording, and how the HTTP service answers."""
import json
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pytest
from starlette.testclient import TestClient

from matchday.recording import Recording
from matchday.stand_in import disturb, timeline
from matchday.stand_in.app import CACHE_CONTROL, StandIn, make_app
from matchday.stand_in.timeline import Clump, Corrections, Disturbances, Posting, Postings, Slow
from src.clock import Plan, Segment
from src.settings import BadSetting

SLICE = Path(__file__).parent / "data" / "matchday" / "2026-03-21"
FAR = datetime(2020, 1, 1, tzinfo=timezone.utc)
AGE = timedelta(seconds=disturb.EDGE_MAX_AGE_S)
SECOND = timedelta(seconds=1)


def quiet(seed=1):
    """Disturbances that move nothing: their hours long before the season, no correction."""
    return Disturbances(seed, Clump(FAR, FAR + timedelta(hours=1), 900),
                        Slow(FAR, FAR + timedelta(hours=1), 500, 3000, 0.0), Corrections(0.0, 600))


@pytest.fixture(scope="module")
def rec():
    return Recording.open(str(SLICE))


def utc(seconds):
    return datetime.fromtimestamp(seconds, timezone.utc)


def recorded(rec, path):
    return json.loads(rec.answer(path)[1])


def served(rec, path, at, dist=None):
    return json.loads(timeline.answer(rec, path, at, dist or quiet()).body)


def by_key(matches):
    return {m["key"]: m for m in matches}


def test_after_the_day_every_path_is_as_recorded(rec):
    at = datetime(2026, 12, 1, tzinfo=timezone.utc)
    for path in rec.paths():
        got = timeline.answer(rec, path, at, quiet())
        assert (got.status, got.body) == rec.answer(path), path


def test_score_appears_at_its_post_result_time(rec):
    path = "event/2026txwac/matches"
    match = by_key(recorded(rec, path))["2026txwac_qm50"]
    posted = utc(match["post_result_time"])
    before = by_key(served(rec, path, posted - SECOND))["2026txwac_qm50"]
    # TBA's unscored shape: played, so its actual_time shows, not yet posted; predicted at the
    # time it was played.
    assert before["alliances"]["red"]["score"] == before["alliances"]["blue"]["score"] == -1
    assert before["score_breakdown"] is None and before["winning_alliance"] == ""
    assert before["actual_time"] == match["actual_time"] and before["post_result_time"] is None
    assert before["predicted_time"] == match["actual_time"]
    # Before it was played, neither time.
    unplayed = by_key(served(rec, path, utc(match["actual_time"]) - SECOND))["2026txwac_qm50"]
    assert unplayed["actual_time"] is None and unplayed["post_result_time"] is None
    assert before["alliances"]["red"]["team_keys"] == match["alliances"]["red"]["team_keys"]
    # An answer is at most 61 s old: by then the score shows as recorded.
    assert by_key(served(rec, path, posted + AGE))["2026txwac_qm50"] == match
    # A match posted earlier shows; every qualification match is listed.
    shown = by_key(served(rec, path, posted - SECOND))
    assert shown["2026txwac_qm49"] == by_key(recorded(rec, path))["2026txwac_qm49"]
    assert sum(1 for k in shown if "_qm" in k) == 50


def test_answer_is_at_most_61_s_old(rec):
    path = "event/2026txwac/matches"
    posted = utc(by_key(recorded(rec, path))["2026txwac_qm50"]["post_result_time"])
    ages = set()
    for minute in range(200):
        at = posted + timedelta(minutes=minute)
        age = disturb.edge_age_s(quiet().seed, path, at)
        assert 0 <= age <= 61
        ages.add(age)
    assert len(ages) > 30  # drawn, not fixed
    # Within the age after the appearance some reads still see the older body.
    seen = {by_key(served(rec, path, posted + timedelta(seconds=s)))["2026txwac_qm50"]["alliances"]["red"]["score"]
            for s in range(0, 61)}
    assert -1 in seen


def test_events_outside_the_day(rec):
    noon = datetime(2026, 3, 21, 18, tzinfo=timezone.utc)
    for tail in ("matches", "rankings", "alliances", "teams/simple"):
        path = f"event/2026txmca/{tail}"
        assert timeline.answer(rec, path, noon, quiet()).body == rec.answer(path)[1]
    # Before an event's start (00:00 of its first day in its zone), as an event after the day.
    start = datetime(2026, 3, 18, 5, tzinfo=timezone.utc)  # 2026-03-18 00:00 America/Chicago
    assert timeline.answer(rec, "event/2026arli/matches", start - SECOND, quiet()).body == b"[]"
    assert timeline.answer(rec, "event/2026arli/rankings", start - SECOND, quiet()).body == b"null"
    assert timeline.answer(rec, "event/2026arli/alliances", start - SECOND, quiet()).body == b"null"
    listed = served(rec, "event/2026arli/matches", start + AGE)
    assert len(listed) == 50 and all(m["alliances"]["red"]["score"] == -1 for m in listed)


def alliance_time(rec, event):
    matches = recorded(rec, f"event/{event}/matches")
    last_qual = max(m["post_result_time"] for m in matches if m["comp_level"] == "qm")
    first_playoff = min(m["actual_time"] for m in matches if m["comp_level"] != "qm")
    return utc(last_qual + (first_playoff - last_qual) / 2)


def test_alliances_appear_at_alliance_time(rec):
    for event in ("2026arli", "2026txwac"):
        path = f"event/{event}/alliances"
        at = alliance_time(rec, event)
        assert served(rec, path, at - SECOND) is None
        assert timeline.answer(rec, path, at + AGE, quiet()).body == rec.answer(path)[1]
        assert len(served(rec, path, at + AGE)) == 8  # the whole list at once


def test_playoff_match_listed_one_match_ahead(rec):
    path = "event/2026txwac/matches"
    at = alliance_time(rec, "2026txwac")
    playoffs = sorted((m for m in recorded(rec, path) if m["comp_level"] != "qm"), key=lambda m: m["actual_time"])
    first_round = [m["key"] for m in playoffs[:4]]
    assert first_round == [f"2026txwac_sf{i}m1" for i in range(1, 5)]
    assert not set(first_round) & set(by_key(served(rec, path, at - SECOND)))
    listed = by_key(served(rec, path, at + AGE))
    assert all(listed[k]["alliances"]["red"]["score"] == -1 for k in first_round)
    assert playoffs[4]["key"] not in listed
    # The fifth match played is listed once the fourth has appeared, unscored until its own.
    fourth = utc(playoffs[3]["post_result_time"])
    assert playoffs[4]["key"] not in by_key(served(rec, path, fourth - SECOND))
    fifth = by_key(served(rec, path, fourth + AGE))[playoffs[4]["key"]]
    assert fifth["alliances"]["red"]["score"] == -1 and fifth["predicted_time"] == playoffs[4]["actual_time"]


class Wall:
    def __init__(self, at):
        self.at = at

    def __call__(self):
        return self.at


def stand_in(rec, at, dist=None, past=()):
    plan = Plan(at, (Segment(at, at + timedelta(days=400), 1),))
    waits = []

    async def sleep(s):
        waits.append(s)

    s = StandIn("stand-in-key", plan, dist or quiet(), opener=lambda: rec, past_opener=lambda: tuple(past),
                wall=Wall(at), sleep=sleep)
    return s, waits


KEY = {"X-TBA-Auth-Key": "stand-in-key"}


def test_wrong_key_is_401(rec):
    s, _ = stand_in(rec, datetime(2026, 12, 1, tzinfo=timezone.utc))
    with TestClient(make_app(s)) as client:
        for headers in ({}, {"X-TBA-Auth-Key": "another"}):
            r = client.get("/api/v3/events/2026", headers=headers)
            assert r.status_code == 401 and "Error" in r.json()
        assert client.get("/api/v3/events/2026", headers=KEY).status_code == 200


def test_etag_follows_body_and_304(rec):
    path = "event/2026txwac/matches"
    posted = utc(by_key(recorded(rec, path))["2026txwac_qm50"]["post_result_time"])
    s, waits = stand_in(rec, posted - timedelta(minutes=5))
    with TestClient(make_app(s)) as client:
        r = client.get(f"/api/v3/{path}", headers=KEY)
        assert r.status_code == 200 and r.headers["cache-control"] == CACHE_CONTROL
        etag = r.headers["etag"]
        assert etag == timeline.etag_of(r.content) and etag.startswith('W/"') and len(etag) == 44
        again = client.get(f"/api/v3/{path}", headers={**KEY, "If-None-Match": etag})
        assert again.status_code == 304 and again.content == b"" and again.headers["etag"] == etag
        s.wall.at = posted + timedelta(minutes=5)
        moved = client.get(f"/api/v3/{path}", headers={**KEY, "If-None-Match": etag})
        assert moved.status_code == 200 and moved.headers["etag"] != etag
    # Each answer waited its drawn answer time, one of TBA's measured ones.
    assert len(waits) == 3 and all(round(w * 1000) in rec.manifest.answer_ms for w in waits)


def test_teams_simple_etag_stays(rec):
    path = "event/2026txwac/teams/simple"
    s, _ = stand_in(rec, datetime(2026, 3, 21, 18, tzinfo=timezone.utc))
    with TestClient(make_app(s)) as client:
        first = client.get(f"/api/v3/{path}", headers=KEY).headers["etag"]
        # A roster that changes keeps the first ETag served, as TBA's did.
        bodies = {p: rec.answer(p)[1] for p in rec.paths()}
        bodies[path] = b"[]"
        from matchday import recording

        m = rec.manifest
        s.recording = Recording(recording.manifest_of(m.season, m.fetched_at, m.recorder, m.answer_ms,
                                                      {p: (200, b) for p, b in bodies.items()}), bodies)
        r = client.get(f"/api/v3/{path}", headers=KEY)
        assert r.content == b"[]" and r.headers["etag"] == first
        other = client.get("/api/v3/event/2026txwac/alliances", headers=KEY)
        assert other.headers["etag"] == timeline.etag_of(other.content)


def test_unrecorded_path_is_422_and_listed(rec):
    s, _ = stand_in(rec, datetime(2026, 3, 21, 18, tzinfo=timezone.utc))
    with TestClient(make_app(s)) as client:
        assert client.get("/_stand-in/unrecorded").json() == []
        r = client.get("/api/v3/team/frc254/media/2026", headers=KEY)
        assert r.status_code == 422 and r.json() == {"stand_in": "not recorded", "path": "team/frc254/media/2026"}
        client.get("/api/v3/events/2019", headers=KEY)
        assert client.get("/_stand-in/unrecorded").json() == ["events/2019", "team/frc254/media/2026"]


def test_health_once_the_recording_is_open(rec):
    s, _ = stand_in(rec, datetime(2026, 3, 21, 18, tzinfo=timezone.utc))
    app = make_app(s)
    client = TestClient(app)  # not started: the recording is not open
    assert client.get("/_stand-in/health").status_code == 503
    with TestClient(app) as started:
        r = started.get("/_stand-in/health")
        assert r.status_code == 200 and r.json()["paths"] == len(rec.paths())


def test_an_unanswered_read_is_held_past_the_time_out(rec):
    at = datetime(2026, 3, 21, 18, tzinfo=timezone.utc)
    slow = Slow(at - timedelta(hours=1), at + timedelta(hours=1), 500, 3000, 1.0)
    dist = Disturbances(1, quiet().clump, slow, quiet().corrections)
    s, waits = stand_in(rec, at, dist)
    with TestClient(make_app(s)) as client:
        r = client.get("/api/v3/events/2026", headers=KEY)
    assert r.status_code == 504
    assert waits[-1] > 30  # past the pipeline's 30 s time-out


# -- the posting scenario (the watcher's design details, "The stand-in's posting scenario") --

POSTED = "2026txman"  # the slice's event that starts the week after the day
TEAMS_AT = datetime(2026, 3, 21, 17, 10, tzinfo=timezone.utc)
SCHEDULE_AT = datetime(2026, 3, 21, 17, 40, tzinfo=timezone.utc)


def posting(dist=None):
    base = dist or quiet()
    return Disturbances(base.seed, base.clump, base.slow, base.corrections,
                        Postings(TEAMS_AT - HOUR_, TEAMS_AT, (Posting(POSTED, TEAMS_AT, SCHEDULE_AT),)))


HOUR_ = timedelta(hours=1)


def at_seen(at):
    """A moment from which every read sees `at`'s body (the edge age past)."""
    return at + AGE + SECOND


def test_a_posted_team_list_turns_from_empty_to_the_recorded_list(rec):
    path = f"event/{POSTED}/teams/simple"
    dist = posting()
    assert served(rec, path, TEAMS_AT - SECOND, dist) == []
    assert served(rec, path, at_seen(TEAMS_AT), dist) == recorded(rec, path)
    # With no postings (the tick's runs) the recorded list all day.
    assert served(rec, path, TEAMS_AT - SECOND) == recorded(rec, path)


def test_a_posted_schedule_is_the_qualification_matches_unscored(rec):
    path = f"event/{POSTED}/matches"
    dist = posting()
    assert served(rec, path, SCHEDULE_AT - SECOND, dist) == []
    schedule = served(rec, path, at_seen(SCHEDULE_AT), dist)
    quals = [m for m in recorded(rec, path) if m["comp_level"] == "qm"]
    assert [m["key"] for m in schedule] == [m["key"] for m in quals] and len(schedule) == 54
    assert all(m["alliances"]["red"]["score"] == -1 and m["post_result_time"] is None
               and m["score_breakdown"] is None for m in schedule)
    assert [m["alliances"]["red"]["team_keys"] for m in schedule] == [
        m["alliances"]["red"]["team_keys"] for m in quals]
    # Without postings an event before its start lists no match, as built.
    assert served(rec, path, at_seen(SCHEDULE_AT)) == []


def test_a_posted_team_list_keeps_its_first_etag(rec):
    path = f"event/{POSTED}/teams/simple"
    s, _ = stand_in(rec, TEAMS_AT - timedelta(minutes=5), posting())
    with TestClient(make_app(s)) as client:
        first = client.get(f"/api/v3/{path}", headers=KEY)
        assert first.json() == []
        s.wall.at = at_seen(TEAMS_AT)
        filled = client.get(f"/api/v3/{path}", headers=KEY)
        assert filled.json() == recorded(rec, path) and filled.headers["etag"] == first.headers["etag"]
        # So an asker that sends the ETag is told nothing changed: team lists are asked without it.
        assert client.get(f"/api/v3/{path}", headers={**KEY, "If-None-Match": first.headers["etag"]}
                          ).status_code == 304


def test_postings_read_back_and_list_their_appearances(rec):
    dist = posting()
    assert timeline.parse_disturbances(timeline.dump_disturbances(dist)) == dist
    assert timeline.parse_disturbances(timeline.dump_disturbances(quiet())).postings is None
    assert timeline.posting_appearances(dist) == [
        timeline.PostingAppearance("teams", POSTED, TEAMS_AT, False),
        timeline.PostingAppearance("schedule", POSTED, SCHEDULE_AT, False)]
    assert timeline.posting_appearances(quiet()) == []
    bad = json.loads(timeline.dump_disturbances(dist))
    bad["postings"]["events"][0]["schedule_at"] = "2026-03-21T17:00:00Z"
    with pytest.raises(BadSetting, match="posts its schedule before its team list"):
        timeline.parse_disturbances(json.dumps(bad))
    assert timeline.next_week_events(rec, date(2026, 3, 21)) == [POSTED]


# -- a past season's recording beside the main one (a past-season run's ingest) --

NOON = datetime(2026, 3, 21, 18, tzinfo=timezone.utc)


@pytest.fixture
def past(tmp_path):
    """The planted 2025 archive made into a recording by the past-season recorder."""
    from matchday import record_past
    from tests import past_archive

    raw = past_archive.pack(tmp_path / "cache", past_archive.answers())
    got = record_past.convert(raw, 2025, "2026-12-20T09:30:05Z", "rec")
    return Recording(got.manifest, got.bodies)


def with_paths(rec, extra):
    """`rec` with more recorded answers (path to body, each a 200)."""
    from matchday import recording

    bodies = {p: rec.answer(p)[1] for p in rec.paths()}
    statuses = {p: rec.answer(p)[0] for p in rec.paths()}
    bodies.update(extra)
    m = rec.manifest
    answers = {p: (statuses[p] if p in statuses else 200, b) for p, b in bodies.items()}
    return Recording(recording.manifest_of(m.season, m.fetched_at, m.recorder, m.answer_ms, answers), bodies)


def test_a_past_season_s_paths_are_answered_from_its_recording(rec, past):
    s, _ = stand_in(rec, NOON, past=[past])
    with TestClient(make_app(s)) as client:
        for path in past.paths():
            r = client.get(f"/api/v3/{path}", headers=KEY)
            assert (r.status_code, r.content) == past.answer(path), path
        # Every other path as before, from the main recording.
        for path in ("events/2026", "teams/0", "event/2026txwac/teams/simple"):
            r = client.get(f"/api/v3/{path}", headers=KEY)
            assert r.status_code == 200 and r.content == timeline.answer(rec, path, NOON, quiet()).body
        assert client.get("/_stand-in/unrecorded").json() == []


def test_a_past_season_is_settled_its_final_answers_at_every_time(rec, past):
    path = "event/2025aaa/matches"
    # The current season's rules cannot place a scored match with no post_result_time, which
    # many matches of a past season are: so a past season does not go through them.
    with pytest.raises(timeline.Unposted):
        timeline.answer(past, path, NOON, quiet())
    corrected = Disturbances(1, Clump(datetime(2025, 3, 6, tzinfo=timezone.utc), datetime(2025, 3, 9, tzinfo=timezone.utc),
                                      900), quiet().slow, Corrections(1.0, 600))
    for at in (NOON, datetime(2025, 3, 7, 12, tzinfo=timezone.utc), datetime(2024, 1, 1, tzinfo=timezone.utc),
               datetime(2027, 1, 1, tzinfo=timezone.utc)):
        for p in past.paths():
            got = timeline.past_answer(past, p, at, corrected, rec.manifest.answer_ms)
            assert (got.status, got.body) == past.answer(p), (p, at)


def test_each_path_has_one_owner_and_none_falls_back(rec, past):
    # The main recording given a 2025 path the past recording lacks: still not recorded,
    # because a 2025 path is the 2025 recording's alone.
    main = with_paths(rec, {"event/2025zzz/matches": b"[]"})
    s, _ = stand_in(main, NOON, past=[past])
    with TestClient(make_app(s)) as client:
        for path in ("event/2025zzz/matches", "events/2024", "district/2024xx/teams"):
            assert client.get(f"/api/v3/{path}", headers=KEY).status_code == 422, path
        assert client.get("/_stand-in/unrecorded").json() == ["district/2024xx/teams", "event/2025zzz/matches",
                                                              "events/2024"]
    # With no past recording a 2025 path is the main recording's, as before.
    s, _ = stand_in(main, NOON)
    with TestClient(make_app(s)) as client:
        assert client.get("/api/v3/event/2025zzz/matches", headers=KEY).content == b"[]"
        assert client.get("/api/v3/events/2025", headers=KEY).status_code == 422


def test_a_past_season_s_waits_are_drawn_from_the_main_recording_s_answer_times(rec, past):
    assert past.manifest.answer_ms == ()
    s, waits = stand_in(rec, NOON, past=[past])
    with TestClient(make_app(s)) as client:
        for path in past.paths():
            client.get(f"/api/v3/{path}", headers=KEY)
    assert len(waits) == len(past.paths()) and all(round(w * 1000) in rec.manifest.answer_ms for w in waits)


def test_a_past_season_answers_no_one_in_the_slow_hour_s_share(rec, past):
    slow = Slow(NOON - timedelta(hours=1), NOON + timedelta(hours=1), 500, 3000, 1.0)
    s, waits = stand_in(rec, NOON, Disturbances(1, quiet().clump, slow, quiet().corrections), past=[past])
    with TestClient(make_app(s)) as client:
        assert client.get("/api/v3/events/2025", headers=KEY).status_code == 504
    assert waits[-1] > 30


def test_health_names_both_recordings(rec, past):
    s, _ = stand_in(rec, NOON, past=[past])
    with TestClient(make_app(s)) as client:
        got = client.get("/_stand-in/health").json()
    assert got["paths"] == len(rec.paths()) and got["fetched_at"] == rec.manifest.fetched_at
    assert got["recordings"] == [
        {"season": 2026, "paths": len(rec.paths()), "fetched_at": rec.manifest.fetched_at, "recorder": rec.manifest.recorder},
        {"season": 2025, "paths": len(past.paths()), "fetched_at": "2026-12-20T09:30:05Z", "recorder": "rec"}]


@pytest.mark.parametrize("seasons", [(2026,), (2027,), (2025, 2025)])
def test_open_refuses_a_past_recording_not_of_an_earlier_season_or_twice_one_season(rec, past, seasons):
    import asyncio
    from dataclasses import replace

    bodies = {p: past.answer(p)[1] for p in past.paths()}
    pasts = [Recording(replace(past.manifest, season=y), bodies) for y in seasons]
    s, _ = stand_in(rec, NOON, past=pasts)
    with pytest.raises(ValueError, match="past recording"):
        asyncio.run(s.open())


def test_a_path_s_season_is_the_cache_archive_s():
    from matchday.recording import season_of
    from src.tba.cache import archive_for

    for path in ("events/2025", "districts/2025", "event/2025aaa/matches", "event/2025aaa/teams/simple",
                 "district/2025xx/teams", "events/2026", "event/2026txwac/rankings", "teams/0", "teams/49"):
        archive = archive_for(path)
        assert season_of(path) == (None if archive == "global" else int(archive)), path
    for path in ("team/frc254/media/2025", "status", "events/abcd", "event/x/matches"):
        assert season_of(path) is None, path


def test_the_past_recordings_setting_is_explicit():
    from matchday.stand_in import __main__ as main

    assert "STAND_IN_PAST_RECORDINGS" in main.NAMES
    assert main.past_locations("none") == ()
    assert main.past_locations("gs://statbotics-matchday/recordings/2025/") == (
        "gs://statbotics-matchday/recordings/2025/",)
    assert main.past_locations("gs://b/recordings/2024/,gs://b/recordings/2025/") == (
        "gs://b/recordings/2024/", "gs://b/recordings/2025/")
    for bad in ("none,gs://b/recordings/2025/", "gs://b/recordings/2025/,", " ", "None"):
        with pytest.raises(BadSetting, match="STAND_IN_PAST_RECORDINGS"):
            main.past_locations(bad)


def test_the_stand_in_stops_without_the_past_recordings_setting(monkeypatch):
    from matchday.stand_in import __main__ as main
    from src.settings import MissingSetting

    for name in main.NAMES:
        monkeypatch.setenv(name, "x")
    monkeypatch.delenv("STAND_IN_PAST_RECORDINGS")
    with pytest.raises(MissingSetting, match="STAND_IN_PAST_RECORDINGS"):
        main.main()
    monkeypatch.setenv("STAND_IN_PAST_RECORDINGS", "")
    with pytest.raises(MissingSetting, match="STAND_IN_PAST_RECORDINGS"):
        main.main()
