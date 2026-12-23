"""The engine and the saved point (the match-day watcher's plan, unit 2; the design's
details, "Computing and the saved point").

The guarantee is exactness: the season computed from a saved point is the whole-season
computation, every field of every object the prepared files are rendered from and every
row of every table, and each change that would make it differ is found by `breaks`.

The season is the repository's slice of Sat 2026-03-21 (`tests/data/matchday/2026-03-21`:
a week 1 event, an event of the week before and two events playing on the day), made by
the mirror's own ingest through `tests/fake_tba.py` after every event ended. A moment of
the day is that season with every match timed after the moment unplayed (as the ingest
makes one not yet scored). The watcher holds a computed season and its ingest updates
the matches' scores in what it holds, so a moment after the point is the season held at
the point, updated with the scores TBA gives at the moment. The whole-season computation
the engine is compared with is production's steps (`src.data.main.process_year`'s
averages, records and EPA) on a copy of the same input. The seed is a made-up set of
earlier seasons' team years, so starting ratings differ from team to team."""

import copy
import json
import pickle
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

import attr
import pytest

import src.data.tba as data_tba
from matchday.recording import Recording
from matchday.stand_in import timeline
from matchday.stand_in.timeline import Clump, Corrections, Disturbances, Slow
from src import clock as calendar_clock
from src.data import trailing, wins
from src.data.avg import process_year as process_year_avg
from src.data.epa import calc
from src.data.epa.agg import process_year as process_year_agg
from src.data.epa.main import process_year as process_year_epa
from src.data.epa.metrics import process_year as process_year_metrics
from src.data.match_order import season_order
from src.data.playoffs import process_year as process_year_playoffs
from src.data.utils import create_objs
from src.db.models import TeamYear
from src.models.epa.main import EPA
from src.row_store import replay
from src.row_store import rows as rs
from src.types.enums import EventType, MatchStatus
from src.utils.utils import get_team_event_key, get_team_year_key
from src.watcher import engine
from tests.fake_tba import FakeTBA

SLICE = Path(__file__).parent / "data" / "matchday" / "2026-03-21"
SEASON = 2026
# After every event of the slice ended (UTC).
INGESTED = datetime(2026, 12, 15, 12, 0, tzinfo=timezone.utc)

# What the ingest changes in a match when TBA scores it (the watcher's ingest updates
# these in what it holds; every other field of the match stays as last computed).
SCORED = ("status",) + tuple(
    c for c in replay.UNPLAYED_COLUMNS if c not in ("pre_epas", "epas") and not c.startswith("epa_")
)


def utc(text: str) -> int:
    return int(datetime.fromisoformat(text).replace(tzinfo=timezone.utc).timestamp())


DAY_START = utc("2026-03-21T13:00:00")  # before the day's first match (13:50 UTC)
DAY_END = utc("2026-03-22T03:00:00")  # after the day's last match


# --- the season ----------------------------------------------------------------------


@pytest.fixture(scope="module")
def ingested(tmp_path_factory):
    """The slice's season as TBA answers it after every event ended: ingested, not rated."""
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(trailing, "trailing_window_open", lambda now=None: True)
        mp.setattr(calendar_clock, "_wall_s", lambda: INGESTED.timestamp())
        fake = FakeTBA.install(mp, tmp_path_factory.mktemp("tba"))
        for file in SLICE.rglob("*.json"):
            if file.name != "manifest.json":
                fake.answer(str(file.relative_to(SLICE))[: -len(".json")], json.loads(file.read_text()))
        _, objs = data_tba.process_year(SEASON, [], create_objs(SEASON), partial=False, cache=False)
    assert len(objs[4]) == 262 and all(m.status == MatchStatus.COMPLETED for m in objs[4].values())
    return objs


@pytest.fixture(scope="module")
def seed(ingested):
    """Two earlier seasons of every team of the slice, with normalised EPAs that differ
    from team to team (a made-up seed: the starting ratings are then not all alike)."""
    teams = sorted(ty.team for ty in ingested[1].values())
    out: Dict[int, Dict[int, TeamYear]] = {2024: {}, 2025: {}}
    for i, team in enumerate(teams):
        out[2025][team] = TeamYear(year=2025, team=team, norm_epa=1300.0 + (team * 7919 % 500))
        if i % 3:
            out[2024][team] = TeamYear(year=2024, team=team, norm_epa=1350.0 + (team * 104729 % 400))
    return out


def at(ingested, t: int, held=None):
    """The season TBA gives at the moment `t`: every match timed after it unplayed. With
    `held` (a computed season), the held season with those scores put into its matches,
    as the watcher's ingest updates what it holds."""
    now = copy.deepcopy(ingested)
    for m in now[4].values():
        if m.time > t:
            replay.unplayed(m)
    if held is None:
        return now
    out = copy.deepcopy(held)
    _scores_from(now, out)
    return out


def score_into(held, ingested, t: int) -> None:
    """`at`, in place: the scores TBA gives at `t` put into the held season's matches."""
    for key, m in ingested[4].items():
        into = held[4][key]
        for name in SCORED:
            setattr(into, name, copy.deepcopy(getattr(m, name)) if m.time <= t else None)
        if m.time > t:
            into.status = MatchStatus.UPCOMING


def _scores_from(now, held) -> None:
    for key, m in now[4].items():
        for name in SCORED:
            setattr(held[4][key], name, getattr(m, name))


def whole(objs, seed):
    """The whole-season computation as production runs it (`src.data.main.process_year`'s
    steps after the ingest), on a copy of the input."""
    objs = copy.deepcopy(objs)
    objs = (process_year_avg(objs[0], list(objs[4].values())), *objs[1:])
    objs = wins.process_year(objs)
    return process_year_epa(objs, seed)


def computed(objs, point, seed) -> engine.Computed:
    """The engine on a copy of the input (it computes in place, as process_year does)."""
    return engine.compute(SEASON, copy.deepcopy(objs), point, seed)


def compute(objs, point, seed):
    return computed(objs, point, seed).objs


def point_at(ingested, seed, t: int):
    """The watcher at moment `t` after a whole-season computation: what it holds (the
    computed season) and the saved point that computation took."""
    done = computed(at(ingested, t), None, seed)
    return done.objs, done.point


def _canonical(value: Any) -> bytes:
    return rs._canonical(value)


def _first_difference(a, b) -> Optional[str]:
    """None when every field of every object is the same, in the same order (floats by
    their bits); else the first field that differs."""
    names = ("year", "team_years", "events", "team_events", "matches")
    for name, x, y in zip(names, [{"year": a[0]}, *a[1:]], [{"year": b[0]}, *b[1:]]):
        if list(x) != list(y):
            return f"{name}: keys differ ({len(x)} and {len(y)})"
        for key, ox in x.items():
            oy = y[key]
            if _canonical(attr.astuple(ox, recurse=False)) == _canonical(attr.astuple(oy, recurse=False)):
                continue
            for f in attr.fields(type(ox)):
                vx, vy = getattr(ox, f.name), getattr(oy, f.name)
                if _canonical(vx) != _canonical(vy):
                    return f"{name} {key} {f.name}: {vx!r} != {vy!r}"
    return None


def _rows(objs) -> Dict[str, Dict[str, Any]]:
    tables = rs.with_boards(SEASON, objs, rs.build_rows(SEASON, objs, None))
    return {t: {k: (row.h, row.body) for k, row in rows.items()} for t, rows in tables.items()}


def assert_identical(got, want, rows: bool = True) -> None:
    """Every figure the prepared files are rendered from, and every row of every table."""
    assert _first_difference(got, want) is None, _first_difference(got, want)
    if rows:
        got_rows, want_rows = _rows(got), _rows(want)
        for table in want_rows:
            diff = sorted(k for k in set(got_rows[table]) | set(want_rows[table]) if got_rows[table].get(k) != want_rows[table].get(k))
            assert not diff, f"{table}: {len(diff)} rows differ, {diff[:3]}"


def scores_between(ingested, t0: int, t1: int) -> List[str]:
    return sorted(k for k, m in ingested[4].items() if t0 < m.time <= t1)


def resumes_exactly(ingested, seed, held, point, after) -> None:
    """`breaks` finds nothing, and the season computed from the point is the whole
    season's computation of the same input."""
    assert engine.breaks(point, held, after) is None
    assert_identical(compute(after, point, seed), whole(after, seed))


# --- from the saved point the result is the whole season's ---------------------------


def test_resume_equals_whole_season_qualification(ingested, seed):
    t0, t1 = utc("2026-03-21T14:00:30"), utc("2026-03-21T14:05:00")
    assert scores_between(ingested, t0, t1) == ["2026arli_qm38"]
    held, point = point_at(ingested, seed, t0)
    resumes_exactly(ingested, seed, held, point, at(ingested, t1, held))


def test_resume_equals_whole_season_playoff(ingested, seed):
    t0, t1 = utc("2026-03-21T18:12:00"), utc("2026-03-21T18:19:00")
    assert scores_between(ingested, t0, t1) == ["2026arli_sf3m1"]
    held, point = point_at(ingested, seed, t0)
    resumes_exactly(ingested, seed, held, point, at(ingested, t1, held))
    # and from the day's start, the morning's qualifications between
    held, point = point_at(ingested, seed, DAY_START)
    resumes_exactly(ingested, seed, held, point, at(ingested, t1, held))


def test_resume_equals_whole_season_busy_stretch(ingested, seed):
    t1 = utc("2026-03-21T15:55:00")
    assert len(scores_between(ingested, DAY_START, t1)) == 27
    held, point = point_at(ingested, seed, DAY_START)
    resumes_exactly(ingested, seed, held, point, at(ingested, t1, held))


def test_resume_from_the_day_s_start_to_its_end(ingested, seed):
    held, point = point_at(ingested, seed, DAY_START)
    resumes_exactly(ingested, seed, held, point, at(ingested, DAY_END, held))


def test_resume_mid_event_across_days(ingested, seed):
    """A point taken on Friday evening, inside two events that play on to Saturday."""
    held, point = point_at(ingested, seed, utc("2026-03-20T19:00:00"))
    resumes_exactly(ingested, seed, held, point, at(ingested, DAY_END, held))


def test_resume_with_offseason_sandboxes_equals_whole_season(ingested, seed):
    """Off-season events rate in sandboxes: one wholly before the point, one playing
    across it, so the point holds sandboxes and resumes inside one."""
    retyped = copy.deepcopy(ingested)
    for key in ("2026txmca", "2026arli"):
        retyped[2][key].type = EventType.OFFSEASON
    held, point = point_at(retyped, seed, DAY_START)
    after = at(retyped, DAY_END, held)
    resumes_exactly(retyped, seed, held, point, after)


def test_across_a_night_each_computation_from_the_point_the_last_one_took(ingested, seed):
    """Two days of two events: Friday's cycles run from the morning's point, each from
    the point the last computation took; the nightly pass computes the season whole
    from TBA's answers afresh and takes the point Saturday's cycles run from."""

    def day(held, point, moments):
        for t in moments:
            after = at(ingested, utc(t), held)
            assert engine.breaks(point, held, after) is None, t
            got = computed(after, point, seed)
            assert_identical(got.objs, whole(after, seed), rows=False)
            assert got.point.index >= point.index
            held, point = got.objs, got.point
        return held, point

    held, point = point_at(ingested, seed, utc("2026-03-20T13:00:00"))
    held, point = day(held, point, ("2026-03-20T15:45:00", "2026-03-20T19:00:00", "2026-03-20T23:00:00"))
    night = utc("2026-03-21T10:00:00")  # 03:00 PT
    nightly = computed(at(ingested, night), None, seed)
    assert nightly.point.inputs_digest == computed(at(ingested, night, held), None, seed).point.inputs_digest
    day(nightly.objs, nightly.point, ("2026-03-21T14:30:00", "2026-03-21T15:55:00", "2026-03-21T19:00:00", "2026-03-21T22:00:00"))


def test_with_the_stand_in_s_corrections_on(seed, tmp_path):
    """The stand-in's corrections: some scores first appear with the red score one point
    high and as recorded ten minutes later. The watcher's cycle every five minutes
    through Saturday morning, from TBA's answers afresh as the stand-in serves them
    (`matchday.stand_in.timeline.answer`, through the mirror's own ingest at that
    moment): a point that took a wrong score breaks as a correction, and every
    result, from the point or whole, is the whole season's."""
    rec = Recording.open(str(SLICE))
    far = datetime(2020, 1, 1, tzinfo=timezone.utc)
    dist = Disturbances(
        7, Clump(far, far + timedelta(hours=1), 900), Slow(far, far + timedelta(hours=1), 500, 3000, 0.0),
        Corrections(0.5, 600),
    )

    def served(t: int):
        at_ = datetime.fromtimestamp(t, timezone.utc)
        with pytest.MonkeyPatch.context() as mp:
            mp.setattr(trailing, "trailing_window_open", lambda now=None: True)
            mp.setattr(calendar_clock, "_wall_s", lambda: float(t))
            fake = FakeTBA.install(mp, tmp_path / str(t))
            for path in rec.paths():
                answer = timeline.answer(rec, path, at_, dist)
                if answer.status == 200:
                    fake.answer(path, json.loads(answer.body))
            return data_tba.process_year(SEASON, [], create_objs(SEASON), partial=False, cache=False)[1]

    start = utc("2026-03-21T13:40:00")
    done = computed(served(start), None, seed)
    held, point = done.objs, done.point
    reasons = []
    for t in range(start + 300, utc("2026-03-21T15:10:00") + 1, 300):
        after = served(t)
        reason = engine.breaks(point, held, after)
        reasons.append(reason)
        got = computed(after, None if reason else point, seed)
        assert_identical(got.objs, whole(after, seed), rows=False)
        held, point = got.objs, got.point
    assert "correction" in reasons and None in reasons, reasons


def test_the_point_is_before_the_first_unplayed_match(ingested, seed):
    held, point = point_at(ingested, seed, DAY_START)
    order = season_order(held)
    assert point.year == SEASON
    assert all(m.status == MatchStatus.COMPLETED for m in order[: point.index])
    assert order[point.index].status == MatchStatus.UPCOMING
    # 2026txwac_qm36 was played on the day; its time, later than the season's order
    # places it, is not kept, so the point is before it, among Friday's matches.
    assert order[point.index].key == "2026txwac_qm36"
    _, done = point_at(ingested, seed, DAY_END)
    assert done.index == len(order)


def test_the_saved_point_round_trips_through_bytes(ingested, seed):
    held, point = point_at(ingested, seed, DAY_START)
    raw = point.dumps()
    assert raw[:4] == b"\x28\xb5\x2f\xfd"  # zstd
    again = engine.SavedPoint.loads(raw)
    assert (again.year, again.index, again.inputs_digest) == (point.year, point.index, point.inputs_digest)
    after = at(ingested, DAY_END, held)
    assert_identical(compute(after, again, seed), compute(after, point, seed), rows=False)
    with pytest.raises(ValueError):
        engine.SavedPoint.loads(b"not a saved point")


def test_a_point_used_twice_gives_the_same_result(ingested, seed):
    """Resuming never changes the point (each resume reads its own copy)."""
    held, point = point_at(ingested, seed, DAY_START)
    after = at(ingested, DAY_END, held)
    first = compute(after, point, seed)
    assert_identical(compute(after, point, seed), first, rows=False)


def test_the_inputs_digest_is_stable_across_a_computation(ingested, seed):
    """What the point is judged by is not moved by the computation itself: a season held
    after a computation breaks nothing, and a computation of what the watcher holds
    breaks nothing either."""
    held, point = point_at(ingested, seed, DAY_START)
    assert engine.breaks(point, held, held) is None
    again = compute(held, None, seed)
    assert engine.breaks(point, held, again) is None
    fresh = at(ingested, DAY_START)
    assert engine.breaks(point, held, fresh) is None


def test_whole_computations_in_one_process_are_not_held_by_a_cached_year(ingested, seed):
    """`get_constants` (src/models/epa/init.py) caches by the Year object, so a season
    whose averages change in a Year object already seen would start from the old
    averages. The engine empties that cache before each computation."""
    week1 = utc("2026-03-06T20:00:00")
    held = compute(at(ingested, week1), None, seed)
    after = at(ingested, utc("2026-03-06T23:00:00"), held)
    got = engine.compute(SEASON, after, None, seed).objs  # in place, as the watcher would
    assert_identical(got, whole(at(ingested, utc("2026-03-06T23:00:00"), held), seed), rows=False)


# --- production's path ---------------------------------------------------------------


def _process_year_as_built(objs, all_team_years):
    """`src.data.epa.calc.process_year` as it stood before the saved point's seam."""
    from collections import defaultdict

    year, team_years, events, team_events, matches = objs[:5]
    match_events, match_team_events, match_team_years = {}, defaultdict(dict), defaultdict(dict)
    for match in matches.values():
        match_events[match.key] = events[match.event]
        red_teams, blue_teams = match.get_teams()
        for team in red_teams + blue_teams:
            match_team_events[match.key][team] = team_events[get_team_event_key(team, match.event)]
            match_team_years[match.key][team] = team_years[get_team_year_key(team, match.year)]
    model = EPA()
    model.start_season(year, all_team_years, team_years)
    for curr_match in season_order(objs):
        model.process_match(
            curr_match, match_events[curr_match.key], match_team_events[curr_match.key], match_team_years[curr_match.key]
        )
    for team_event in team_events.values():
        with model._sandbox(events[team_event.event]):
            if team_event.qual_count == 0:
                model.post_record_team(team_event.team, team_event, None)
    return process_year_playoffs(objs, calc.make_predictor(model))


def test_process_year_without_point_is_as_built(ingested, seed):
    """With no saved point the season is rated exactly as before the seam: the same
    pickled bytes of every object, at a moment of the day, with sandboxes, with no seed."""
    retyped = copy.deepcopy(ingested)
    retyped[2]["2026arli"].type = EventType.OFFSEASON
    for objs, aty in ((at(ingested, DAY_START), seed), (at(retyped, DAY_END), seed), (at(ingested, DAY_END), {})):
        prepared = copy.deepcopy(objs)
        prepared = (process_year_avg(prepared[0], list(prepared[4].values())), *prepared[1:])
        prepared = wins.process_year(prepared)
        built = _process_year_as_built(copy.deepcopy(prepared), aty)
        now = calc.process_year(copy.deepcopy(prepared), aty)
        assert pickle.dumps(now) == pickle.dumps(built)
        assert_identical(process_year_metrics(process_year_agg(now)), process_year_metrics(process_year_agg(built)), rows=False)


def test_the_model_s_state_pickles_with_its_shared_starting_rating(ingested, seed):
    """The unseeded teams' rating is one object shared by every team that takes it (as
    `defaultdict(lambda: init_rating)` gave); the named factory keeps that through a
    pickle, and the sandboxes keep forking from the real ratings."""
    objs = whole(at(ingested, DAY_START), seed)
    model = EPA()
    model.start_season(objs[0], seed, objs[1])
    first, second = model.epas[10001], model.epas[10002]
    assert first is second
    model.enter_sandbox("2026arli")
    model.epas[16]
    model.exit_sandbox()
    epas, counts, sandboxes = pickle.loads(pickle.dumps(model.saved_state()))
    assert epas[10001] is epas[10002] is epas[10003]
    assert sandboxes["2026arli"][0]._base is epas
    assert (epas[16].mean == model.epas[16].mean).all()


# --- each change that breaks the saved point -----------------------------------------


def breaks_with(reason: str, seed, held, point, after) -> None:
    """`breaks` gives the reason; a computation from the point refuses it with the same
    reason; the whole-season computation the watcher runs instead is exact."""
    assert engine.breaks(point, held, after) == reason
    with pytest.raises(engine.PointBroken) as refused:
        compute(after, point, seed)
    assert refused.value.reason == reason
    assert_identical(compute(after, None, seed), whole(after, seed), rows=False)


def test_breaks_on_week1_score(ingested, seed):
    """A corrected score of a week 1 match moves the season's averages."""
    held, point = point_at(ingested, seed, DAY_START)
    after = at(ingested, DAY_START, held)
    after[4]["2026txbel_qm10"].red_score += 7
    breaks_with("week1-score", seed, held, point, after)


def test_week1_scenario_every_score_whole_season(ingested, seed):
    """During week 1 every score forces the whole-season computation. The week 1 event is
    recorded, not re-dated: 2026txbel, TBA's week 0 (Thu to Sat 2026-03-05 to 03-07), the
    season's week 1 (`tests/data/tba/` holds none: its earliest season event, 2026txmca,
    is the season's week 2, and is in the slice too). Through its first day each score moves the season's averages, which is
    what breaks the point; through its last day the watcher's cycle runs score by score
    (each score breaks the point the last computation took, the season is computed
    whole, and each result is compared with production's). The season is computed from
    its second score: before two week 1 scores its averages have no spread, and the
    model divides by it, as built."""
    times = sorted({m.time for m in ingested[4].values() if m.event == "2026txbel"})
    assert len(times) == 81
    last_day = utc("2026-03-07T00:00:00")
    first_day = [t for t in times[1:] if t < last_day]
    averages = []
    now = copy.deepcopy(ingested)
    for t in first_day:
        score_into(now, ingested, t)
        averages.append(engine._averages(process_year_avg(copy.copy(now[0]), list(now[4].values()))))
    assert all(a != b for a, b in zip(averages, averages[1:]))
    held, point = point_at(ingested, seed, first_day[-1])
    last = [t for t in times if t >= last_day]
    for i, t in enumerate(last):
        before = copy.copy(held)  # the season as the point was checked against (unused by breaks)
        score_into(held, ingested, t)  # the watcher's ingest, into what it holds
        assert engine.breaks(point, before, held) == "week1-score", t
        held, _, point = engine.compute(SEASON, held, None, seed)
        if i % 6 == 0 or t == last[-1]:
            # production's computation of the season TBA gives at t, from nothing held
            assert_identical(held, whole(at(ingested, t), seed), rows=t == last[-1])


def test_breaks_on_correction_before_point(ingested, seed):
    """A corrected score of a match before the point (a replay TBA keeps as one record
    with the replay's result, as 2024lake's qm13, is the same change)."""
    held, point = point_at(ingested, seed, DAY_START)
    after = at(ingested, DAY_START, held)
    after[4]["2026arli_qm10"].red_score += 12
    after[4]["2026arli_qm10"].red_teleop += 12
    breaks_with("correction", seed, held, point, after)
    # a match before the point that TBA makes unplayed again
    after = at(ingested, DAY_START, held)
    replay.unplayed(after[4]["2026txwac_qm30"])
    breaks_with("correction", seed, held, point, after)
    # a moved time of a match before the point, even one that leaves the order as it was
    after = at(ingested, DAY_START, held)
    after[4]["2026txbel_qm5"].time += 1
    breaks_with("correction", seed, held, point, after)


def test_breaks_on_reordered_match(ingested, seed):
    """Every time of an event moved, so its matches fall among another event's in a
    different order before the point."""
    held, point = point_at(ingested, seed, DAY_START)
    after = at(ingested, DAY_START, held)
    for m in after[4].values():
        if m.event == "2026txwac":
            m.time += 300
    breaks_with("reordered", seed, held, point, after)


def test_breaks_on_replayed_match_before_point(ingested, seed):
    """A replay TBA lists as a match of its own, placed before the point."""
    held, point = point_at(ingested, seed, DAY_START)
    after = at(ingested, DAY_START, held)
    replayed = copy.deepcopy(after[4]["2026txmca_f1m2"])
    replayed.key, replayed.match_number, replayed.time = "2026txmca_f1m3", 3, replayed.time + 1200
    after[4][replayed.key] = replayed
    breaks_with("reordered", seed, held, point, after)


def test_changes_after_the_point_hold(ingested, seed):
    """A replay listed as a match of its own after the point, a corrected score after
    it, and a moved time that leaves the order before the point as it was: none breaks
    the point, and the result from it is the whole season's."""
    held, point = point_at(ingested, seed, DAY_START)
    after = at(ingested, DAY_END, held)
    replayed = copy.deepcopy(after[4]["2026arli_f1m2"])
    replayed.key, replayed.match_number, replayed.time = "2026arli_f1m3", 3, replayed.time + 1200
    after[4][replayed.key] = replayed
    after[4]["2026txwac_qm45"].blue_score += 5
    after[4]["2026arli_qm10"].predicted_time = 1
    after[4]["2026arli_qm10"].video = "a-video"
    resumes_exactly(ingested, seed, held, point, after)


def test_breaks_on_roster_change(ingested, seed):
    """A team withdrawn: its team year leaves the season."""
    extra = _with_registered_team(ingested, 9206, "2026arli")
    held, point = point_at(extra, seed, DAY_START)
    after = at(ingested, DAY_START, held)
    del after[1][get_team_year_key(9206, SEASON)]
    del after[3][get_team_event_key(9206, "2026arli")]
    breaks_with("roster", seed, held, point, after)


def test_breaks_on_new_team_year(ingested, seed):
    """A team new to the season: `start_season` would seed it."""
    held, point = point_at(ingested, seed, DAY_START)
    after = _with_registered_team(at(ingested, DAY_START, held), 9206, "2026txwac")
    breaks_with("roster", seed, held, point, after)


def test_a_posted_team_list_for_teams_already_in_the_season_holds(ingested, seed):
    """A team list naming teams the season already has (a team event added, no team year
    added) seeds nothing: the point holds and the result from it is the whole season's."""
    held, point = point_at(ingested, seed, DAY_START)
    after = at(ingested, DAY_END, held)
    for team in (16, 6672):
        te = copy.deepcopy(next(iter(after[3].values())))
        te.team, te.event = team, "2026txmca"
        after[3][get_team_event_key(team, "2026txmca")] = te
    assert get_team_event_key(16, "2026txmca") not in held[3]
    resumes_exactly(ingested, seed, held, point, after)


def test_breaks_on_event_dates(ingested, seed):
    held, point = point_at(ingested, seed, DAY_START)
    after = at(ingested, DAY_START, held)
    after[2]["2026arli"].end_date = "2026-03-22"
    breaks_with("events", seed, held, point, after)


def test_breaks_on_event_added_or_removed(ingested, seed):
    held, point = point_at(ingested, seed, DAY_START)
    after = at(ingested, DAY_START, held)
    added = copy.deepcopy(after[2]["2026txmca"])
    added.key, added.start_date, added.end_date = "2026txzzz", "2026-03-26", "2026-03-28"
    after[2][added.key] = added
    breaks_with("events", seed, held, point, after)
    # and the same event gone again from a season whose point was taken with it
    held, point = point_at(after, seed, DAY_START)
    gone = at(ingested, DAY_START, held)
    del gone[2]["2026txzzz"]
    breaks_with("events", seed, held, point, gone)


def test_compute_refuses_a_point_of_another_release(ingested, seed, monkeypatch):
    """A new release is the watcher's to handle (its rebuild computes whole), so it is
    not one of `breaks`' reasons; a point of another release is still refused."""
    held, point = point_at(ingested, seed, DAY_START)
    monkeypatch.setattr(rs, "inputs_version", lambda: "another-release")
    after = at(ingested, DAY_END, held)
    assert engine.breaks(point, held, after) is None
    with pytest.raises(engine.PointBroken) as refused:
        compute(after, point, seed)
    assert refused.value.reason == "release"


def test_every_reason_is_named():
    assert engine.REASONS == ("events", "roster", "week1-score", "reordered", "correction")


# --- the digest covers what rating reads ---------------------------------------------


def _moved(match, name: str) -> None:
    """A change to one field of a match, whatever its type."""
    value = getattr(match, name)
    if isinstance(value, bool):
        setattr(match, name, not value)
    elif isinstance(value, (int, float)):
        setattr(match, name, value + 1)
    elif value is None:
        setattr(match, name, 1)
    elif name == "comp_level":
        setattr(match, name, type(value)("f" if value.value != "f" else "sf"))
    elif name == "status":
        setattr(match, name, MatchStatus.UPCOMING)
    elif name == "winner":
        setattr(match, name, type(value)("tie" if value.value != "tie" else "red"))
    else:
        setattr(match, name, f"{value}x")


def test_each_rating_field_moves_digest(ingested, seed):
    """For every field rating can read of a match before the point (scores, breakdown,
    teams, disqualifications, time, comp level, event, status and the rest: every field
    but those a computation writes and the two shown only), a point taken after the
    change has another `inputs_digest`, and the point taken before it no longer holds."""
    held, point = point_at(ingested, seed, DAY_START)
    names = engine.rated_match_fields(SEASON)
    for expected in ("red_score", "blue_comp_3", "red_1", "blue_dq", "time", "comp_level", "event", "status", "key"):
        assert expected in names
    assert set(names).isdisjoint(EPA.written_fields(SEASON)[0])
    target = "2026txwac_qm20"  # before the point
    changed = at(ingested, DAY_START, held)
    match = changed[4][target]
    for name in names:
        kept = getattr(match, name)
        _moved(match, name)
        assert engine.breaks(point, held, changed) is not None, name
        moved = dict(point.parts, correction=engine._matches([match]))
        same = dict(point.parts, correction=engine._matches([held[4][target]]))
        assert engine._digest(sorted(moved.items())) != engine._digest(sorted(same.items())), name
        setattr(match, name, kept)
    assert engine.breaks(point, held, changed) is None


def test_fields_not_in_the_digest_are_not_rated(ingested, seed):
    """The fields the digest leaves out of a match before the point (written by the
    computation, or shown only) can change without moving any rating: the whole-season
    computation with them scrambled rates every match, team event and team year alike."""
    names = set(attr.fields_dict(type(ingested[4]["2026arli_qm1"]))) - set(engine.rated_match_fields(SEASON))
    assert {"predicted_time", "video", "pre_epas", "epas", "display_name"} <= names
    base = at(ingested, DAY_START)
    scrambled = copy.deepcopy(base)
    for m in scrambled[4].values():
        for name in names:
            setattr(m, name, None)
        m.predicted_time, m.video = 1, "a-video"
    rated = ("epa", "epa_start", "pre_epas", "epas", "epa_win_prob", "epa_red_score_pred")

    def ratings(objs):
        return _canonical(
            [[getattr(o, n, None) for n in rated] for table in (objs[1], objs[3], objs[4]) for o in table.values()]
        )

    assert ratings(compute(scrambled, None, seed)) == ratings(compute(base, None, seed))


def _with_registered_team(objs, team: int, event: str):
    """The season with `team` registered at `event` (a team year and a team event, no
    match), as a posted team list adds a team new to the season."""
    out = copy.deepcopy(objs)
    ty = copy.deepcopy(next(iter(out[1].values())))
    ty.team = team
    out[1][get_team_year_key(team, SEASON)] = ty
    te = copy.deepcopy(next(t for t in out[3].values() if t.event == event))
    te.team = team
    out[3][get_team_event_key(team, event)] = te
    return out
