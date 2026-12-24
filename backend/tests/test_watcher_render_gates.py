"""The watcher's render gates (`src/watcher/files.py`, ``Changes``): a file is built only when
an input it is built from moved, decided from the row store's input digests before it is
built; never skipped when one did.

The oracle is the whole render: for a planted change in each input of each file kind, the
files whose bytes differ between the whole render before and after the change must all be
built by the gated render, under both values of ``SEASON_WIDE_FIELDS``; and an event, team or
``teams/all`` file is built only when its bytes differ. On a small season, in milliseconds.
"""

from copy import deepcopy
from typing import Any, Callable, Dict, List, Tuple

import pytest

import src.constants as constants
from src import settings
from src.db.models import Match, Team, TeamEvent
from src.db_duckdb.schema import SPECS, columns
from src.google import storage
from src.row_store import send
from src.site import records_files, records_publish
from src.site.records_teams import AllTimeFold, all_time
from src.types.enums import CompLevel, EventStatus, MatchStatus, MatchWinner
from src.watcher import files as files_mod
from src.watcher.past import Past
from src.watcher.rows import names
from tests.test_rollover_rehearsal import INACTIVE, TEAMS, season_source

YEAR = 2026
# Built whatever moved: they follow the clock.
CLOCK = {f for f in storage.UPCOMING_PATHS.values()} | set(files_mod.HOME_PATHS)


def season_digests(objs: Any, teams: List[Team], year: int = YEAR) -> files_mod.Digests:
    """The season's input digests as the watcher's row plan takes them (``send.season_inputs``)."""
    return send.season_inputs(year, objs, teams, names(year, teams))[1]


def _past() -> Past:
    earlier = season_source(YEAR - 1)
    summary = records_files.season_files(earlier, False, {})[records_files.summary_key(YEAR - 1)]
    return Past({}, events=list(earlier[2].values()), summaries={YEAR - 1: summary}, all_time_started=True)


def _inputs(objs: Any, teams: List[Team], past: Past, digests: Any = None, prev_digests: Any = None,
            prev_teams: Any = None) -> files_mod.Inputs:
    return files_mod.Inputs(
        teams=teams, prev_teams=prev_teams, past=past, past_by_team={}, live={YEAR: objs},
        seeds={YEAR: {}}, digests=digests, prev_digests=prev_digests,
    )


def _render(objs: Any, teams: List[Team], changes: files_mod.Changes, past: Past, memo: files_mod.Memo,
            published: Dict[str, str], stored: Dict[str, Any], summaries: Dict[int, Any]) -> Dict[str, bytes]:
    out = storage.Rendered(None)
    files_mod.render_current(YEAR, objs, teams, {}, changes, published, [], out)
    files_mod.render_fixed(YEAR, objs, changes, _inputs(objs, teams, past), stored, summaries, memo, out)
    return out.files


def _whole(objs: Any, teams: List[Team], past: Past) -> Dict[str, bytes]:
    return _render(objs, teams, files_mod.Changes(objs, None), past, files_mod.Memo(), {}, {}, {})


def _match(key: str, event: str, time: int) -> Match:
    return Match(
        key=key, year=YEAR, event=event, week=1, elim=False, comp_level=CompLevel.QUAL, set_number=1,
        match_number=2, status=MatchStatus.COMPLETED, winner=MatchWinner.BLUE, red_1=254, red_2=1678,
        blue_1=6238, blue_2=118, red_dq="", red_surrogate="", blue_dq="", blue_surrogate="", red_score=80,
        blue_score=95, red_no_foul=80, blue_no_foul=90, time=time, epa_win_prob=0.4, epa_winner=MatchWinner.RED,
    )


def _set(table: int, key: str, **values: Any) -> Callable[[Any, List[Team]], None]:
    def plant(objs: Any, teams: List[Team]) -> None:
        obj = objs[0] if table == 0 else objs[table][key]
        for name, value in values.items():
            setattr(obj, name, value)
    return plant


def _team(num: int, **values: Any) -> Callable[[Any, List[Team]], None]:
    def plant(objs: Any, teams: List[Team]) -> None:
        for name, value in values.items():
            setattr(next(t for t in teams if t.team == num), name, value)
    return plant


def _add_match(objs: Any, teams: List[Team]) -> None:
    objs[4]["2026casj_qm2"] = _match("2026casj_qm2", "2026casj", 115)


def _drop_match(objs: Any, teams: List[Team]) -> None:
    del objs[4]["2026cc_qm1"]


def _add_team_event(objs: Any, teams: List[Team]) -> None:
    objs[3]["118_2026casj"] = TeamEvent(
        team=118, year=YEAR, event="2026casj", team_name="Robonauts", event_name="2026casj", time=0,
        type=objs[2]["2026casj"].type, week=1, status=EventStatus.COMPLETED, first_event=True, count=1,
    )


def _drop_team_event(objs: Any, teams: List[Team]) -> None:
    del objs[3]["6238_2026cc"]


def _reorder(table: int) -> Callable[[Any, List[Team]], None]:
    def plant(objs: Any, teams: List[Team]) -> None:
        items = list(objs[table].items())
        objs[table].clear()
        objs[table].update(reversed(items))
    return plant


def _reorder_teams(objs: Any, teams: List[Team]) -> None:
    teams.reverse()


def _add_team(objs: Any, teams: List[Team]) -> None:
    teams.append(deepcopy(INACTIVE))


# Each input of each file kind, changed alone.
PLANTS: Dict[str, Callable[[Any, List[Team]], None]] = {
    "season object": _set(0, "", score_mean=123.0),
    "event name": _set(2, "2026casj", name="Silicon Valley Regional"),
    "event dates": _set(2, "2026casj", end_date="2026-03-23"),
    "event status": _set(2, "2026cc", status=EventStatus.ONGOING),
    "event time": _set(2, "2026cc", time=50),
    "match score": _set(4, "2026casj_qm1", red_score=101, winner=MatchWinner.RED),
    "match time": _set(4, "2026cc_qm1", time=205),
    "match added": _add_match,
    "match removed": _drop_match,
    "matches reordered": _reorder(4),
    "team event EPA": _set(3, "254_2026casj", unitless_epa=1999.0),
    "team event normalised EPA": _set(3, "254_2026casj", norm_epa=1544.0),
    "team event record": _set(3, "1678_2026cc", wins=3),
    "team event added": _add_team_event,
    "team event removed": _drop_team_event,
    "team events reordered": _reorder(3),
    "team year EPA": _set(1, "254_2026", epa=55.5),
    "team year rank": _set(1, "254_2026", total_epa_rank=2, total_epa_percentile=0.5),
    "team year normalised EPA": _set(1, "1678_2026", norm_epa=1612.0),
    "team year California half": _set(1, "6238_2026", ca_half="norcal"),
    "team year count": _set(1, "6238_2026", count=0),
    "team years reordered": _reorder(1),
    "team row record": _team(1678, wins=9, count=10),
    "team row name": _team(254, name="Cheesy Poofs"),
    "team row normalised EPA": _team(254, norm_epa=1600.0, norm_epa_recent=1590.0),
    "team row home": _team(6238, state="NV"),
    "team row active": _team(6238, active=False),
    "team added": _add_team,
    "teams reordered": _reorder_teams,
}


@pytest.fixture
def season(monkeypatch: Any) -> Tuple[Any, List[Team], Past]:
    monkeypatch.setattr(constants, "CURR_YEAR", YEAR)
    monkeypatch.setattr(records_publish, "seasons", lambda: [YEAR - 1, YEAR])
    return season_source(YEAR), deepcopy(TEAMS), _past()


@pytest.mark.parametrize("value", ("embedded", "left_out"))
@pytest.mark.parametrize("plant", sorted(PLANTS))
def test_a_file_whose_input_moved_is_never_skipped(monkeypatch, season, value, plant):
    monkeypatch.setattr(settings, "SEASON_WIDE_FIELDS", value)
    prev, prev_teams, past = season
    objs, teams = deepcopy(prev), deepcopy(prev_teams)
    PLANTS[plant](objs, teams)
    before, after = _whole(prev, prev_teams, past), _whole(objs, teams, past)
    must = {p for p in before.keys() | after.keys() if before.get(p) != after.get(p)}
    assert must, f"the plant {plant!r} changes no file: it tests nothing"

    # The watcher's sequence: the season rendered whole, then gated against it.
    memo, stored, summaries = files_mod.Memo(), {}, {}
    prev_digests = season_digests(prev, prev_teams)
    first = _render(prev, prev_teams, files_mod.Changes(prev, prev_digests), past, memo, {}, stored, summaries)
    published = {p: "v" for p in first}
    changes = files_mod.Changes(objs, season_digests(objs, teams), prev, prev_digests, teams, prev_teams)
    built = set(_render(objs, teams, changes, past, memo, published, stored, summaries))
    assert must - built == set(), f"skipped although an input moved ({plant})"
    exact = {p for p in built - must if p.startswith(("event/", "team/")) or p == "teams/all"}
    assert exact == set(), f"built although no input moved ({plant})"


def test_nothing_moved_builds_only_what_follows_the_clock(season):
    prev, teams, past = season
    memo, stored, summaries = files_mod.Memo(), {}, {}
    digests = season_digests(prev, teams)
    first = _render(prev, teams, files_mod.Changes(prev, digests), past, memo, {}, stored, summaries)
    same = deepcopy(prev)
    changes = files_mod.Changes(same, season_digests(same, teams), prev, digests, deepcopy(teams), teams)
    assert set(_render(same, teams, changes, past, memo, {p: "v" for p in first}, stored, summaries)) == CLOCK


def test_digests_of_other_objects_are_refused(season):
    """A render told by digests made from other objects than its own refuses them: it would
    skip files whose inputs moved."""
    prev, teams, _ = season
    objs = deepcopy(prev)
    _add_match(objs, teams)
    with pytest.raises(ValueError, match="matches digests"):
        files_mod.Changes(objs, season_digests(prev, teams), prev, season_digests(prev, teams), teams, teams)


def test_a_digest_covers_every_field_a_file_reads():
    """The render takes an unchanged digest for an unchanged object: a digest is over every
    column the row store keeps (``rows.digest_columns``), so those columns must be every field
    of the model the files are built from."""
    for table, (model, orm) in SPECS.items():
        stored = {name for name, _, _ in columns(orm)}
        fields = {f.name for f in model.__attrs_attrs__}  # type: ignore[attr-defined]
        assert fields <= stored, (table, sorted(fields - stored))


def test_all_time_continued_from_a_fold_equals_the_fold_from_the_start():
    """The watcher folds the past seasons' summaries once and continues from them; the
    boards are those of folding every season from the start."""
    seasons = [season_source(y) for y in (2023, 2024, 2025, 2026)]
    for objs in seasons[1:]:
        # A later season's runs: the first match lost by the red alliance this time.
        for m in objs[4].values():
            m.winner, m.red_score = MatchWinner.BLUE, 80
    summaries = [records_files.season_files(o, False, {})[records_files.summary_key(o[0].year)] for o in seasons]
    teams = {t.team: t for t in TEAMS}
    fold = AllTimeFold()
    for s in summaries[:2]:
        fold.add(s)
    assert all_time(summaries[2:], teams, fold) == all_time(summaries, teams)
    assert all_time(summaries[2:], teams, fold) == all_time(summaries, teams)  # the fold is not changed
    with pytest.raises(ValueError, match="folded after"):
        all_time(summaries[:1], teams, fold)


def test_past_seasons_are_folded_once(monkeypatch, season):
    """Each cycle continues the past seasons' fold; the fold itself is made once a process."""
    prev, teams, past = season
    added = []
    add = AllTimeFold.add

    def counted(self: AllTimeFold, summary: Dict[str, Any]) -> None:
        added.append(summary["year"])
        add(self, summary)

    monkeypatch.setattr(AllTimeFold, "add", counted)
    memo, stored, summaries = files_mod.Memo(), {}, {}
    digests = season_digests(prev, teams)
    _render(prev, teams, files_mod.Changes(prev, digests), past, memo, {}, stored, summaries)
    # Each a corrected result that moves the season's records.
    for winner, score in ((MatchWinner.BLUE, 80), (MatchWinner.RED, 120)):
        objs = deepcopy(prev)
        objs[4]["2026casj_qm1"].red_score, objs[4]["2026casj_qm1"].winner = score, winner
        changes = files_mod.Changes(objs, season_digests(objs, teams), prev, digests, teams, teams)
        built = _render(objs, teams, changes, past, memo, {}, stored, summaries)
        assert records_files.ALL_TIME_PATHS[0] in built
        prev, digests = objs, season_digests(objs, teams)
    assert added.count(YEAR - 1) == 1 and added.count(YEAR) == 3
