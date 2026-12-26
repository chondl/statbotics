"""The season figures file and the team figures parts (the season-file design, "The season
figures file", "The team figures parts"; the plan's Unit 1).

- The normalised-EPA table is the one ``agg.py`` computes every stored value from, and it
  leaves every value as the interpolation before the table computed it.
- The shared vectors (``tests/data/norm_epa_vectors.json``), which the pages' copy of the
  arithmetic is held to, agree with the pipeline's function.
- The builders' output has the contract's shapes (``tests/data/season_file_shapes.json``).
- On the recorded slice, at every cycle of the shared run (``tests/season_file_fixture.py``):
  the file's ``year`` is ``_read_event``'s, the table applied as a page applies it gives every
  team event's ``norm_epa``, and each part row is ``_read_team``'s current row.
"""

import json
import math
import random
import re
from bisect import bisect_left
from pathlib import Path
from typing import Any, Callable, Dict, List

import numpy as np
import pytest
from scipy.stats import expon, exponnorm

from src.db.models import TeamEvent, TeamYear
from src.types.enums import EventStatus, EventType
from src.google import team_parts
from src.models.epa import unitless
from src.models.epa.constants import NORM_MEAN, NORM_SD
from src.site import season_figures as sf
from src.utils.utils import r
from tests.season_file_fixture import slice_embedded, slice_left_out  # noqa: F401 (fixtures)
from tests.season_file_shapes import check
from tests.watcher_harness import SEASON

DATA = Path(__file__).parent / "data"
SHAPES = json.loads((DATA / "season_file_shapes.json").read_text())


@pytest.fixture(scope="module")
def vectors() -> Any:
    return json.loads((DATA / "norm_epa_vectors.json").read_text())


def interpolation_before_the_table(year_epas: List[float], machine_free: bool = True) -> Callable[[float], float]:
    """``get_epa_to_norm_epa_func`` as it was before the table (``cph-staging`` at
    ``341cbe3a``): the normalised EPA computed at each quantile, then the line between them.
    ``machine_free``: each quantile's value from the fit, the distribution function and the
    inversion as the pipeline computes them now (``unitless``, in fixed maths, the same bits on
    every machine); else from scipy's distributions, which every stored value was computed by
    before (their last bits depend on the machine)."""
    desc_sorted_epas = sorted(year_epas, reverse=True)
    total_N, cutoff_N = len(desc_sorted_epas), int(len(desc_sorted_epas) / 10)
    sorted_epas = desc_sorted_epas[::-1]
    if machine_free:
        k, loc, scale = unitless.fit_exponnorm(desc_sorted_epas)
        e_loc, e_scale = expon.fit(desc_sorted_epas[:cutoff_N]) if cutoff_N > 0 else (None, None)

        def exponnorm_cdf(epa: float) -> float:
            return float(unitless.exponnorm_cdf(np.asarray([(epa - loc) / scale]), k)[0])

        def expon_cdf(epa: float) -> float:
            return float(-unitless.fm.expm1(np.asarray([-((epa - e_loc) / e_scale)]))[0])

        def ppf_all(ps: List[float]) -> List[float]:
            # Each element's bisection is its own: one call over all of them computes each as
            # a call of its own would.
            return unitless.distrib_ppf(np.asarray(ps)).tolist()
    else:
        exponnorm_distrib = exponnorm(*exponnorm.fit(desc_sorted_epas))
        expon_distrib = expon(*expon.fit(desc_sorted_epas[:cutoff_N])) if cutoff_N > 0 else None
        exponnorm_cdf = exponnorm_distrib.cdf
        expon_cdf = expon_distrib.cdf if expon_distrib is not None else None
        scipy_ppf = exponnorm(unitless.DISTRIB_K, unitless.DISTRIB_LOC, unitless.DISTRIB_SCALE).ppf

        def ppf_all(ps: List[float]) -> List[float]:
            return [float(scipy_ppf(p)) for p in ps]

    def _get_percentile(epa: float) -> float:
        i = total_N - bisect_left(sorted_epas, epa)
        exponnorm_value: float = exponnorm_cdf(epa)
        percentile = exponnorm_value
        if i < cutoff_N:
            expon_value: float = expon_cdf(epa)
            expon_value = 1 - cutoff_N / total_N * (1 - expon_value)
            expon_frac = min(1, 2 * (cutoff_N - i) / cutoff_N)
            percentile = expon_frac * expon_value + (1 - expon_frac) * exponnorm_value
        return percentile

    quantiles = [sorted_epas[((total_N - 1) * i) // 100] for i in range(101)]
    quantile_norm_epas = [NORM_MEAN + NORM_SD * out for out in ppf_all([_get_percentile(e) for e in quantiles])]

    def get_norm_epa(epa: float) -> float:
        i = bisect_left(quantiles, epa)
        if i == 0:
            return quantile_norm_epas[0]
        if i == 101:
            return quantile_norm_epas[100]
        x0, x1 = quantiles[i - 1], quantiles[i]
        y0, y1 = quantile_norm_epas[i - 1], quantile_norm_epas[i]
        return y0 + (y1 - y0) * (epa - x0) / (x1 - x0)

    return get_norm_epa


# --- the table ------------------------------------------------------------------------


def test_table_has_101_points_sorted():
    table = unitless.norm_epa_table([float(x) for x in range(1, 400)])
    assert set(table) == {"epa", "norm"}
    assert len(table["epa"]) == len(table["norm"]) == 101
    assert table["epa"] == sorted(table["epa"])


@pytest.mark.parametrize("seed", range(6))
def test_table_leaves_every_value_as_before(seed):
    """The function interpolating from the table gives, bit for bit, what the function
    before the table gave, for EPAs at, between, below and above the table's points."""
    rng = random.Random(seed)
    n = rng.choice([1, 3, 9, 10, 57, 400, 3000])
    epas = [round(rng.expovariate(1 / 30), 2) for _ in range(n)]
    before = interpolation_before_the_table(epas)
    now = unitless.get_epa_to_norm_epa_func(epas)
    probes = epas + [min(epas) - 5, max(epas) + 5] + [rng.uniform(-10, 300) for _ in range(200)]
    assert [now(x) for x in probes] == [before(x) for x in probes]


@pytest.mark.parametrize("seed", range(3))
def test_where_the_search_lands_alike_the_table_is_the_library_s_but_for_last_bits(seed):
    """What is promised is the same table on every host of ours, not the library's. The
    library (scipy's fit, distribution functions and root finding) rounds by the host, and a
    last-bit difference in the fit's objective can turn one of the search's comparisons, so on
    some populations the search ends at other parameters (a nearly normal population, whose
    shape the data barely determine), and a shown ``norm_epa`` can then differ from the
    library's in its last shown digit. Where the search lands at the library's parameters,
    each normalised EPA is within 1e-13 of the library's (the inversion near the season's top
    amplifies a last-bit difference in the distribution function, as between two hosts' scipy)
    and every value a page or the API shows, rounded by ``r()``, is the same. Measured on
    production's seasons in the design ("The same bytes on every machine")."""
    from scipy.stats import exponnorm as scipy_exponnorm

    rng = random.Random(seed)
    n = rng.choice([10, 57, 400, 3000])
    epas = [round(rng.expovariate(1 / 30), 2) for _ in range(n)]
    desc = sorted(epas, reverse=True)
    if unitless.fit_exponnorm(desc) != tuple(float(v) for v in scipy_exponnorm.fit(desc)):
        return  # the search landed elsewhere: nothing is promised against the library
    now = interpolation_before_the_table(epas)
    scipy_s = interpolation_before_the_table(epas, machine_free=False)
    probes = epas + [rng.uniform(-10, 300) for _ in range(300)]
    for x in probes:
        assert abs(now(x) - scipy_s(x)) <= 1e-13 * abs(scipy_s(x)), x
        assert r(now(x)) == r(scipy_s(x)), x


def test_the_search_is_scipy_s_step_for_step_with_a_stated_tie_rule():
    """`unitless.nelder_mead` against scipy 1.13's `optimize.fmin` over the same objective and
    start: the same parameters on the six planted seasons and on populations whose sorts tie
    (EPAs rounded to a coarse grid). And the tie rule: a flat objective leaves every vertex
    tied at every sort, and the start, first before any sort, stays first (numpy's argsort
    promises no order for ties)."""
    from scipy import optimize
    from scipy.stats import exponnorm as scipy_exponnorm

    from watcher_measure import hostcheck

    populations = [hostcheck.planted_season(j) for j in (0, 2)]
    rng = random.Random(11)
    populations += [[round(rng.gauss(30, 8) * 2) / 2 for _ in range(400)] for _ in range(2)]
    for epas in populations:
        data = np.asarray(sorted(epas, reverse=True), dtype=np.float64)
        x0 = [float(v) for v in scipy_exponnorm._fitstart(data)]
        scipy_s = [float(v) for v in optimize.fmin(unitless.penalized_nnlf, x0, args=(data,), disp=0)]
        assert unitless.nelder_mead(lambda t: unitless.penalized_nnlf(t, data), x0) == scipy_s
    assert unitless.nelder_mead(lambda t: 0.0, [1.0, 2.0, 3.0]) == [1.0, 2.0, 3.0]
    with pytest.raises(ValueError, match="not a number"):
        unitless.nelder_mead(lambda t: float("nan"), [1.0, 2.0, 3.0])


def test_the_inversion_s_domain():
    """0 < p < 1 inverts; the ends are scipy's (-inf, +inf), which `r()` refuses, so a cycle
    meeting one stops; a probability that is not a number raises."""
    inside = unitless.distrib_ppf(np.asarray([0.25, 0.75]))
    mixed = unitless.distrib_ppf(np.asarray([0.0, 0.25, 1.0, -0.5, 0.75, 1.5]))
    assert mixed.tolist() == [-math.inf, inside[0], math.inf, -math.inf, inside[1], math.inf]
    with pytest.raises(ValueError, match="not a number"):
        unitless.distrib_ppf(np.asarray([0.5, float("nan")]))


def test_applying_the_table_is_the_function():
    epas = [round(random.Random(7).expovariate(1 / 30), 2) for _ in range(800)]
    table = unitless.norm_epa_table(epas)
    f = unitless.get_epa_to_norm_epa_func(epas)
    for x in epas + [-1.0, 1e6, table["epa"][0], table["epa"][100], table["epa"][50]]:
        assert unitless.norm_epa_from_table(table, x) == f(x)


def test_one_fit_per_season_computation(monkeypatch):
    """A season's computation fits the normalised-EPA distributions once: ``process_year``
    builds the table and the season figures file's builder takes that one (every publishing
    cycle and watcher cycle calls both). A season whose EPAs then change gets a new table,
    equal to one built afresh."""
    from records_data import event, objs, team_year
    from src.data.epa import agg

    fits: List[int] = []
    real = agg.norm_epa_table

    def counted(epas: List[float]) -> Any:
        fits.append(len(epas))
        return real(epas)

    monkeypatch.setattr(agg, "norm_epa_table", counted)
    agg.forget_norm_epa_tables()
    year = 2019
    teams = range(1, 30)
    o = objs(year, [event(f"{year}casj", year)], [], team_years=[team_year(t, year, epa=5.0 + 3.7 * t) for t in teams])
    o[3].update({
        f"{t}-{year}casj": TeamEvent(team=t, year=year, event=f"{year}casj", time=0, team_name=f"Team {t}",
                                     event_name=f"{year}casj", type=EventType.REGIONAL, week=1,
                                     status=EventStatus.COMPLETED, first_event=False)
        for t in teams
    })
    agg.process_year(o)
    assert o[1][f"1_{year}"].norm_epa is not None
    figures = sf.season_figures(o)
    assert len(fits) == 1, fits
    assert figures["norm_epa"] == real([ty.epa for ty in o[1].values()])

    next(iter(o[1].values())).epa += 1.0
    figures = sf.season_figures(o)
    assert len(fits) == 2, fits
    assert figures["norm_epa"] == real([ty.epa for ty in o[1].values()])


# --- the shared vectors ---------------------------------------------------------------


def page_value(table: Any, x: float) -> float:
    """``norm_epa`` as the stored value is made: the interpolation, then ``r()``."""
    return r(unitless.norm_epa_from_table(table, x))


def test_vectors_match_pipeline(vectors):
    """Every vector's value is the pipeline's function applied to its table, rounded as
    ``agg.py`` rounds: the cases from the recorded season and the edges."""
    assert len(vectors["cases"]) >= 3
    kinds = {c["kind"] for c in vectors["cases"]}
    assert {"season", "edges"} <= kinds
    seen = 0
    for case in vectors["cases"]:
        table = case["table"]
        assert len(table["epa"]) == len(table["norm"]) == 101
        for epa, norm, *_ in case["values"]:
            assert page_value(table, epa) == norm, (case["name"], epa)
            seen += 1
    assert seen > 20_000


def test_vectors_cover_the_edges(vectors):
    [edges] = [c for c in vectors["cases"] if c["kind"] == "edges"]
    table, notes = edges["table"], {v[2] for v in edges["values"]}
    assert {"below", "above", "on_point", "equal_points", "near_half"} <= notes
    xs = table["epa"]
    assert any(xs[i] == xs[i + 1] for i in range(100)), "the edge table has equal points"


def test_season_vectors_are_the_recorded_seasons_stored_values(vectors):
    """The season cases hold every team event's stored ``norm_epa`` as the pipeline computed
    it at that moment (the script asserts each before writing it), so these vectors are real
    data, not values made by the check; the fixture cases name each value's team event."""
    kinds = [c["kind"] for c in vectors["cases"]]
    assert kinds.count("season") == 2 and kinds.count("fixture") == 2
    for case in vectors["cases"]:
        if case["kind"] == "season":
            assert len(case["values"]) > 5_000, case["name"]
            assert all(len(v) == 2 for v in case["values"])
        if case["kind"] == "fixture":
            assert all(v[2].startswith(case["event"] + ":") for v in case["values"])


# --- the shapes -----------------------------------------------------------------------


def test_schema_check_refuses_what_differs():
    """The shape check itself: an extra key, a missing key and a wrong type are refused."""
    schema = SHAPES["$defs"]["team_figures_row"]
    row = {k: None for k in schema["required"]} | {"year": 2026, "team": 254}
    assert check(SHAPES, schema, row) == []
    assert check(SHAPES, schema, {**row, "extra": 1})
    assert check(SHAPES, schema, {k: v for k, v in row.items() if k != "norm_epa"})
    assert check(SHAPES, schema, {**row, "year": "2026"})


def shape(name: str, value: Any) -> List[str]:
    return check(SHAPES, SHAPES["$defs"][name], json.loads(json.dumps(value)))


def team_year(team: int, year: int = 2026, **kw: Any) -> TeamYear:
    values = dict(
        team=team, year=year, norm_epa=1500.0, unitless_epa=1490.0, total_epa_rank=3,
        total_epa_percentile=0.99, country_epa_rank=2, country_epa_percentile=0.98,
        district_epa_rank=None, district_epa_percentile=None, state_epa_rank=1,
        state_epa_percentile=0.97, ca_half=None, ca_half_epa_rank=None, ca_half_epa_percentile=None,
    )
    values.update(kw)
    return TeamYear(**values)


def test_parts_hold_every_team_year_by_range():
    tys = [team_year(254), team_year(4414), team_year(9), team_year(4000), team_year(10500)]
    parts = sf.team_figures_parts(2026, tys)
    assert list(parts) == [f"team_figures/2026.part={s}" for s in range(0, 11000, 1000)]
    assert list(parts["team_figures/2026.part=0"]["teams"]) == ["9", "254"]
    assert list(parts["team_figures/2026.part=4000"]["teams"]) == ["4000", "4414"]
    assert list(parts["team_figures/2026.part=10000"]["teams"]) == ["10500"]
    assert parts["team_figures/2026.part=1000"] == {"year": 2026, "start": 1000, "teams": {}}
    for part in parts.values():
        assert shape("team_figures_part", part) == []
    with pytest.raises(ValueError, match="2025"):
        sf.team_figures_parts(2026, [team_year(254, 2025)])


def test_old_fields_left_out_exactly():
    event = {
        "event": {"key": "2026abc"}, "year": {"year": 2026}, "matches": [],
        "team_events": [{"team": 254, "epa": {"total_points": 31.5, "unitless": 1600, "norm": 1700}}],
    }
    out = sf.event_file_left_out(event)
    assert out == {
        "event": {"key": "2026abc"}, "matches": [],
        "team_events": [{"team": 254, "epa": {"total_points": 31.5, "unitless": 1600}}],
    }
    assert "year" in event and "norm" in event["team_events"][0]["epa"]  # not changed
    team = {
        "team": {"team": 254, "name": "x", "norm_epa": {"current": 1}},
        "team_years": [sf.team_year_row(team_year(254, 2025)), sf.team_year_row(team_year(254, 2026, ca_half="norcal"))],
    }
    out = sf.team_file_left_out(team, 2026)
    assert out["team"] == {"team": 254, "name": "x"}
    assert out["team_years"] == [team["team_years"][0], {"year": 2026, "team": 254, "ca_half": "norcal"}]
    assert sf.team_file_left_out(team, 2027)["team_years"] == team["team_years"]


def test_left_out_definition_is_the_contracts():
    """The builders' definition of the old fields and the contract's ``left_out`` section,
    which the page suite's fixtures apply, name the same keys."""
    left = SHAPES["left_out"]
    assert tuple(left["event"]["remove"]) == sf.EVENT_KEYS_LEFT_OUT
    assert left["event"]["remove_in_each_team_event"] == [f"epa.{k}" for k in sf.TEAM_EVENT_EPA_KEYS_LEFT_OUT]
    assert tuple(left["team"]["remove_in_team"]) == sf.TEAM_KEYS_LEFT_OUT
    assert tuple(left["team"]["current_season_row_keeps"]) == sf.CURRENT_ROW_KEPT
    assert set(sf.CURRENT_ROW_KEPT) <= set(SHAPES["$defs"]["team_figures_row"]["required"])


# --- on the recorded slice, every cycle of the shared run ------------------------------


def event_files(cycle: Any) -> Dict[str, Any]:
    out = {p: json.loads(b) for p, b in cycle.watcher_bodies.items() if p.startswith("event/")}
    assert out, "the run published no event file"
    return out


def published(cycle: Any, path: str) -> Any:
    """A file as the cycle published it: the body its index names, inflated and parsed, so a
    stale or mis-encoded published file fails these tests, not only a wrong builder."""
    assert path in cycle.watcher_bodies, f"the cycle's index names no {path}"
    return json.loads(cycle.watcher_bodies[path])


def test_file_year_is_read_events_every_cycle(slice_embedded):
    """The published season figures file's ``year`` is the ``year`` every published event
    file of the season carries, at every cycle; the file has the contract's shape."""
    for cycle in slice_embedded.cycles:
        figures = published(cycle, sf.season_figures_path(SEASON))
        assert shape("season_figures_file", figures) == []
        for path, data in event_files(cycle).items():
            assert data["year"] == figures["year"], (cycle.at, path)


def test_joined_values_equal_old_fields_every_cycle(slice_embedded):
    """The published file's table applied as a page applies it (at ``epa.total_points``, then
    ``r()``) gives every team event's ``epa.norm`` in every published event file, and every
    team event's stored ``norm_epa``, at every cycle: the table is the one ``agg.py``
    computed from."""
    joined = 0
    for cycle in slice_embedded.cycles:
        objs, _ = cycle.season()
        table = published(cycle, sf.season_figures_path(SEASON))["norm_epa"]
        assert table is not None
        for te in objs[3].values():
            assert page_value(table, te.epa) == te.norm_epa, te.team
        for path, data in event_files(cycle).items():
            for te in data["team_events"]:
                assert page_value(table, te["epa"]["total_points"]) == te["epa"]["norm"], (path, te["team"])
                joined += 1
    assert joined > 100


def test_event_digests_are_the_index_s_every_cycle(slice_embedded, slice_left_out):  # noqa: F811
    """Choice 3 as decided (a page joins only matching files): the published season figures
    file names, for every event file of its season the same index names, the digest that
    index names it by (the first 12 hex digits of the SHA-256 of its bytes, the end of its
    versioned key), and no other event; at every cycle under both values, though a cycle
    renders only the event files whose inputs moved."""
    for run in (slice_embedded, slice_left_out):
        for cycle in run.cycles:
            figures = published(cycle, sf.season_figures_path(SEASON))
            assert shape("season_figures_file", figures) == []
            named = {
                p[len("event/"):]: d for p, d in cycle.watcher_files.items()
                if p.startswith(f"event/{SEASON}")
            }
            assert named, "the run published no event file"
            assert figures["event_digests"] == named, (run.value, cycle.at)


def test_builder_names_event_digests_only_when_given():
    """A live season's file names its event files' digests, sorted by key; a past season's
    file (the fill's, a reprocess's, window close's) names none, so its bytes do not move."""
    from records_data import event, objs, team_year as record_team_year

    year = 2019
    o = objs(year, [event(f"{year}casj", year)], [], team_years=[record_team_year(t, year, epa=5.0 + t) for t in range(1, 5)])
    past = sf.season_figures(o)
    assert "event_digests" not in past
    live = sf.season_figures(o, {f"{year}zzz": "bbbbbbbbbbbb", f"{year}casj": "aaaaaaaaaaaa"})
    assert list(live["event_digests"]) == [f"{year}casj", f"{year}zzz"]
    assert {k: v for k, v in live.items() if k != "event_digests"} == past
    assert shape("season_figures_file", live) == [] and shape("season_figures_file", past) == []


def test_event_digests_take_built_bytes_else_the_published_copy():
    """The digests a publish writes: an event file built now by its bytes, else the copy
    the index already names; an event with neither has no file and is not named."""
    from src.google.publish import content_hash

    from src.google.publish import Manifest

    built = {"event/2027aaa": b"new bytes", "team/254": b"other"}
    index = Manifest(blobs={"event/2027aaa": "v2/event/2027aaa.111111111111", "event/2027bbb": "v2/event/2027bbb.222222222222"})
    got = sf.event_digests(["2027aaa", "2027bbb", "2027ccc"], built, index.hash_for)
    assert got == {"2027aaa": content_hash(b"new bytes"), "2027bbb": "222222222222"}


def test_part_rows_equal_team_file_rows(slice_embedded):
    """Each published team figures part's row is the current-season row of the team's
    published ``team/{n}``, at every cycle; every team file with a current-season row has
    its row."""
    rows = 0
    for cycle in slice_embedded.cycles:
        parts = {
            path: published(cycle, path)
            for path in (sf.team_figures_path(SEASON, s) for s in team_parts.TEAM_PART_STARTS)
        }
        for part in parts.values():
            assert shape("team_figures_part", part) == []
        teams = {p: json.loads(b) for p, b in cycle.watcher_bodies.items() if re.fullmatch(r"team/\d+", p)}
        assert teams, "the run published no team file"
        for path, data in teams.items():
            current = [row for row in data["team_years"] if row["year"] == SEASON]
            if not current:
                continue
            team = int(path.split("/")[1])
            part = parts[sf.team_figures_path(SEASON, team_parts.team_part_start(team))]
            assert part["teams"][str(team)] == current[0], path
            rows += 1
    assert rows > 100
