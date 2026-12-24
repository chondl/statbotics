import statistics
import threading
from collections import OrderedDict, defaultdict
from typing import Any, Dict, Iterable, List, Optional, Set, Tuple

from src.breakdown import derived_breakdown, key_to_name
from src.data.match_order import season_order
from src.data.utils import objs_type, season_teams
from src.db.models import Match, TeamEvent, TeamYear
from src.models.epa.unitless import (
    NormEpaTable,
    epa_to_unitless_epa,
    norm_epa_from_table,
    norm_epa_table,
)
from src.tba.clean_data import is_synthetic_team
from src.types.enums import EventType
from src.utils.utils import r


def process_year_epas(
    matches: List[Match], team: int, default: float, offseason_events: Set[str]
) -> Tuple[float, float, float]:
    # Offseason matches carry per-event sandbox EPA, which must never reach
    # season aggregates -- these feed norm_epa, ranks, and next season's seed.
    matches = [m for m in matches if m.event not in offseason_events]
    post_epas = [(m.epas or {}).get(str(team), {}).get("epa") for m in matches]
    arr = [x for x in post_epas if x is not None]
    pre_champs_arr = [
        x for x, m in zip(post_epas, matches) if x is not None and m.week < 8
    ]
    pre_champs = pre_champs_arr[-1] if pre_champs_arr else default
    end = arr[-1] if arr else default
    max_ = max(arr[8:]) if len(arr) > 8 else end
    return pre_champs, end, max_


def compact_from_match(
    match: Match, team: int, offseason_events: Set[str]
) -> Dict[str, Any]:
    pre = (match.pre_epas or {}).get(str(team), {})
    post = (match.epas or {}).get(str(team), {})
    alliance = "red" if team in match.get_red() else "blue"
    return {
        "match": match.key,
        "event": match.event,
        "alliance": alliance,
        "time": match.time,
        "week": match.week,
        "elim": match.elim,
        "status": match.status,
        "offseason": match.event in offseason_events,
        **pre,
        "post_epa": post.get("epa"),
    }


def set_ca_half_ranks(
    team_years: Iterable[TeamYear], season: Optional[Set[int]] = None
) -> None:
    """Rank, percentile and count within the California half (NorCal /
    SoCal), ordered by epa like the district rank. Team-years without a half,
    synthetic teams, and teams outside ``season`` (the season teams, when
    given) get None."""
    halves: Dict[str, List[TeamYear]] = defaultdict(list)
    tys = list(team_years)
    for ty in tys:
        ty.ca_half_epa_rank = None
        ty.ca_half_epa_percentile = None
        ty.ca_half_team_count = None
        ranked = season is None or ty.team in season
        if ty.ca_half is not None and not is_synthetic_team(ty.team) and ranked:
            halves[ty.ca_half].append(ty)
    for members in halves.values():
        ordered = sorted(members, reverse=True, key=lambda ty: ty.epa)
        count = len(ordered)
        for i, ty in enumerate(ordered):
            ty.ca_half_epa_rank = i + 1
            ty.ca_half_epa_percentile = r(1 - (i + 1) / count, 4)
            ty.ca_half_team_count = count


def season_population(objs: objs_type) -> Set[int]:
    """The teams every season figure counts: the season teams (a team event at a season
    event), without synthetic teams."""
    return {t for t in season_teams(objs) if not is_synthetic_team(t)}


# The tables last built, by their season teams' EPAs in ascending order (the only input
# ``norm_epa_table`` reads; it sorts them itself). Building one fits two distributions,
# 0.4 to 0.7 s whatever the season's size; ``process_year`` builds a season's table and the
# season figures file's builder, called by every publishing and watcher cycle after it,
# asks for the same one. Keyed by the inputs themselves, a season whose EPAs changed since
# gets a new table, never an older one. Four entries: two live seasons, each computed and
# then published, with room for a past season's reprocess between.
_TABLES: "OrderedDict[Tuple[float, ...], NormEpaTable]" = OrderedDict()
_TABLES_KEPT = 4
_TABLES_LOCK = threading.Lock()


def forget_norm_epa_tables() -> None:
    """Empty the tables kept (tests that count the fits)."""
    with _TABLES_LOCK:
        _TABLES.clear()


def norm_epa_table_of(objs: objs_type) -> Optional[NormEpaTable]:
    """The season's normalised-EPA table, from its season teams' EPAs (``ty.epa``, set by
    ``process_year`` before it computes any normalised EPA); None for a season with no
    season team. ``process_year`` computes every stored ``norm_epa`` from it and the season
    figures file (``src/site/season_figures.py``) carries it: the table is built once per
    computation of the season's EPAs (``_TABLES``). A copy is returned, so no caller can
    change the one kept."""
    population = season_population(objs)
    epas = [ty.epa for ty in objs[1].values() if ty.team in population]
    if not epas:
        return None
    key = tuple(sorted(epas))
    with _TABLES_LOCK:
        table = _TABLES.get(key)
        if table is not None:
            _TABLES.move_to_end(key)
    if table is None:
        table = norm_epa_table(epas)
        with _TABLES_LOCK:
            _TABLES[key] = table
            while len(_TABLES) > _TABLES_KEPT:
                _TABLES.popitem(last=False)
    return {"epa": list(table["epa"]), "norm": list(table["norm"])}


def process_year(objs: objs_type) -> objs_type:
    year = objs[0]

    mean = year.score_mean or 0
    sd = year.score_sd or 0

    # Single source of truth for "is this event offseason" across this pass.
    offseason_events = {
        e.key for e in objs[2].values() if e.type == EventType.OFFSEASON
    }

    curr_epas: Dict[int, float] = {}

    event_team_events_dict: Dict[str, List[TeamEvent]] = defaultdict(list)
    for team_event in objs[3].values():
        event_team_events_dict[team_event.event].append(team_event)

    team_matches_dict: Dict[int, List[Match]] = defaultdict(list)
    for match in season_order(objs):  # the replay's order
        for team in match.get_red() + match.get_blue():
            team_matches_dict[team].append(match)

    # TEAM YEARS
    population = season_population(objs)
    epa_list: List[float] = []
    total_epas: List[Tuple[int, float]] = []
    country_epas: Dict[str, List[Tuple[int, float]]] = defaultdict(list)
    state_epas: Dict[str, List[Tuple[int, float]]] = defaultdict(list)
    district_epas: Dict[str, List[Tuple[int, float]]] = defaultdict(list)
    for ty in objs[1].values():
        curr_epas[ty.team] = ty.epa_start

        ms = team_matches_dict[ty.team]

        ty.epa_pre_champs, ty.epa, ty.epa_max = process_year_epas(
            ms, ty.team, ty.epa_start, offseason_events
        )

        ty.team_matches = [compact_from_match(m, ty.team, offseason_events) for m in ms]

        # Placeholder demo robots and packed second robots (604B) compete at
        # offseason events but are not season teams. norm_epa and the rank
        # fields are population-relative, so including them shifts every real
        # team's numbers -- and upstream never had them, since its offseason
        # filters dropped any event containing one. A team seen only at
        # offseason events is no season team either: the season's figures
        # count season teams only (season_teams), so no offseason event
        # changes them.
        if ty.team not in population:
            continue

        epa_list.append(ty.epa)
        total_epas.append((ty.team, ty.epa))
        country_epas[ty.country or ""].append((ty.team, ty.epa))
        district_epas[ty.district or ""].append((ty.team, ty.epa))
        state_epas[ty.state or ""].append((ty.team, ty.epa))

    epa_list.sort(reverse=True)

    def epa_tups_to_teams(v: List[Tuple[int, float]]):
        return [x[0] for x in sorted(v, reverse=True, key=lambda x: x[1])]

    sorted_teams = epa_tups_to_teams(total_epas)
    country_sorted_teams = {k: epa_tups_to_teams(v) for k, v in country_epas.items()}
    state_sorted_teams = {k: epa_tups_to_teams(v) for k, v in state_epas.items()}
    district_sorted_teams = {k: epa_tups_to_teams(v) for k, v in district_epas.items()}

    # norm_epa places an EPA among the season teams' EPAs, through the season's
    # normalised-EPA table, which the season figures file carries. A season with no
    # season team yet (its only rosters are offseason events') has none to place it
    # among: norm_epa, like every season figure, is absent then.
    table = norm_epa_table_of(objs)
    epa_to_norm_epa = (lambda epa: norm_epa_from_table(table, epa)) if table else None
    for ty in objs[1].values():
        unitless_epa: float = epa_to_unitless_epa(ty.epa, mean, sd)
        ty.unitless_epa = r(unitless_epa)

        ty.norm_epa = r(epa_to_norm_epa(ty.epa)) if epa_to_norm_epa else None

        team = ty.team
        if team not in population:
            # Not in any sorted population above: no year-level rank exists.
            continue

        total_epa_rank = sorted_teams.index(team) + 1
        total_team_count = len(total_epas)
        ty.total_epa_percentile = r(1 - total_epa_rank / total_team_count, 4)
        ty.total_epa_rank = total_epa_rank
        ty.total_team_count = total_team_count

        country_epas_ = country_sorted_teams[ty.country or ""]
        country_epa_rank = country_epas_.index(team) + 1
        country_team_count = len(country_epas_)
        ty.country_epa_percentile = r(1 - country_epa_rank / country_team_count, 4)
        ty.country_epa_rank = country_epa_rank
        ty.country_team_count = country_team_count

        state_epas_ = state_sorted_teams[ty.state or ""]
        state_epa_rank = state_epas_.index(team) + 1
        state_team_count = len(state_epas_)
        ty.state_epa_percentile = r(1 - state_epa_rank / state_team_count, 4)
        ty.state_epa_rank = state_epa_rank
        ty.state_team_count = state_team_count

        district_epas_ = district_sorted_teams[ty.district or ""]
        district_epa_rank = district_epas_.index(team) + 1
        district_team_count = len(district_epas_)
        ty.district_epa_percentile = r(1 - district_epa_rank / district_team_count, 4)
        ty.district_epa_rank = district_epa_rank
        ty.district_team_count = district_team_count

    set_ca_half_ranks(objs[1].values(), population)

    # YEAR
    def get_percentiles(arr: List[float]) -> Tuple[Any, Any, Any, Any]:
        if not arr:
            return None, None, None, None  # no season team: no season figure
        sorted_arr = sorted(arr, reverse=True)
        return (
            sorted_arr[int(len(sorted_arr) * 0.01)],
            sorted_arr[int(len(sorted_arr) * 0.1)],
            sorted_arr[int(len(sorted_arr) * 0.25)],
            sorted_arr[int(len(sorted_arr) * 0.75)],
        )

    year = objs[0]
    sorted_epas = sorted(epa_list, reverse=True)
    year.epa_99p, year.epa_90p, year.epa_75p, year.epa_25p = get_percentiles(
        sorted_epas
    )

    if year.year >= 2016:
        for key in ["auto", "teleop", "endgame", "rp_1", "rp_2", "rp_3"] + [
            f"comp_{i}" for i in range(0, 10)
        ]:
            raw_epas = [
                getattr(ty, f"{key}_epa") for ty in objs[1].values() if ty.team in population
            ]
            epas: List[float] = [epa for epa in raw_epas if epa is not None]
            p99, p90, p75, p25 = get_percentiles(epas)
            setattr(year, f"{key}_epa_99p", p99)
            setattr(year, f"{key}_epa_90p", p90)
            setattr(year, f"{key}_epa_75p", p75)
            setattr(year, f"{key}_epa_25p", p25)

        # The derived breakdown columns (Total Fuel, ...): each team's value as
        # its team year's breakdown sums it, over the same population.
        key_of = {name: key for key, name in key_to_name[year.year].items()}
        derived = derived_breakdown.get(year.year, {})
        year.derived_percentiles = None
        if derived:
            year.derived_percentiles = {}
            for name, sources in derived.items():
                values = [
                    sum(getattr(ty, f"{key_of[s]}_epa") or 0 for s in sources)
                    for ty in objs[1].values()
                    if ty.team in population
                ]
                p99, p90, p75, p25 = get_percentiles(values)
                year.derived_percentiles[name] = {"p99": p99, "p90": p90, "p75": p75, "p25": p25}

    # TEAM EVENTS
    for te in sorted(objs[3].values(), key=lambda te: te.week):
        unitless_epa: float = epa_to_unitless_epa(te.epa, mean, sd)
        te.unitless_epa = r(unitless_epa)

        te.norm_epa = r(epa_to_norm_epa(te.epa)) if epa_to_norm_epa else None

        tms = [m for m in team_matches_dict[te.team] if m.event == te.event]
        qual_tms = [m for m in tms if not m.elim]

        te.epa_start = r(curr_epas[te.team], 2)

        if len(tms) > 0:
            pre_epas = [
                (m.pre_epas or {}).get(str(te.team), {}).get("epa") for m in tms
            ]
            pre_epas_nonnull = [x for x in pre_epas if x is not None]
            if pre_epas_nonnull:
                te.epa_start = r(pre_epas_nonnull[0], 2)
                te.epa_mean = r(statistics.mean(pre_epas_nonnull), 2)
                te.epa_max = r(max(pre_epas_nonnull), 2)

            # An offseason event's final sandbox EPA must not become the next
            # event's epa_start -- that would leak IRI into Chezy Champs.
            if te.event not in offseason_events:
                curr_epas[te.team] = te.epa  # for next event epa_start

        # EPA after qualifications: the last played qualification match's post
        # value, which is what the first playoff match is predicted from. (It
        # used to be that match's pre value, one match early: 5940 at
        # 2026cancmp stored 223.96, entered the playoffs at 216.0.)
        qual_posts = [
            (m.epas or {}).get(str(te.team), {}).get("epa") for m in qual_tms
        ]
        qual_posts_nonnull = [x for x in qual_posts if x is not None]
        if qual_posts_nonnull:
            te.epa_pre_elim = r(qual_posts_nonnull[-1], 2)
        elif len(qual_tms) > 0:
            # No qualification match played yet: the rating it starts from.
            last_qual_pre = (
                (qual_tms[-1].pre_epas or {}).get(str(te.team), {}).get("epa")
            )
            if last_qual_pre is not None:
                te.epa_pre_elim = r(last_qual_pre, 2)

    # EVENTS
    for e in objs[2].values():
        tes = sorted(event_team_events_dict[e.key], key=lambda te: te.epa, reverse=True)
        if len(tes) > 0:
            e.epa_max = max([te.epa for te in tes])
            e.epa_mean = r(statistics.mean([te.epa for te in tes]), 2)
            if len(tes) >= 2:
                e.epa_sd = r(statistics.stdev([te.epa for te in tes]), 2)

        if len(tes) >= 8:
            e.epa_top_8 = tes[7].epa

        if len(tes) >= 24:
            e.epa_top_24 = tes[23].epa

    return objs
