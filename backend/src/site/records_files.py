"""The record files (the Records interface, section 2, and its section
"The team boards' files are split in two"), built from a season's pipeline
objects and, for All time, from the seasons' summaries.

- ``records/{year}/holders``, ``records/{year}/matches``,
  ``records/{year}/teams``, ``records/{year}/teams_full``,
  ``records/{year}/regions``: ``season_files``.
- ``records/all/teams``, ``records/all/teams_full``: ``all_time_files``,
  from every season's summary (``season_summary``), which the pipeline
  keeps at ``state/records/{year}``.

Each team boards' pair is cut by ``split_teams``: the ``_full`` file holds
every qualifying team, the other the first ``TOP`` of each order.

A live season's files carry ``unsettled`` (``src/site/freshness.py``): the
holders and matches files the windows of its season events, the team and
regions files those of every event (their Offseason variants change with
offseason events). The All time pair carries the windows of the season
events of every live season. A past season's files carry none.

Nothing here reads a store; src/site/records_publish.py writes the files.
"""

from typing import Any, Dict, List, Optional, Tuple

from src.data.utils import objs_type, season_event_keys
from src.db.models import TeamYear
from src.site.freshness import season_windows
from src.site.records import (
    DEFAULT_SCOPE,
    TOP,
    has_breakdown,
    match_boards,
    record_boards,
)
from src.site.records_regions import (
    best_team_by_region,
    districts_vs_regionals,
    strongest_countries,
    unpredictable_events,
)
from src.site.records_teams import (
    AllTimeFold,
    all_time,
    from_earlier_season,
    parts_of,
    season_summary,
    season_team_records,
    team_boards,
)
from src.types.enums import MatchStatus

TEAM_BOARDS = (
    "best_records",
    "win_rate_vs_expected",
    "win_streaks",
    "most_matches",
    "epa_leaders",
    "most_improved",
)
REGION_BOARDS = (
    "unpredictable_events",
    "best_team_by_region",
    "strongest_countries",
    "districts_vs_regionals",
)
# The default view of each board with variants (All records view).
DEFAULT_VARIANT = {"win_rate_vs_expected": "above"}
ALL_TEAMS = "records/all/teams"
ALL_TEAMS_FULL = "records/all/teams_full"
ALL_TIME_PATHS = [ALL_TEAMS, ALL_TEAMS_FULL]
SEASON_FILES = ("holders", "matches", "teams", "teams_full", "regions")


def summary_key(year: int) -> str:
    return f"state/records/{year}"


def paths(year: int) -> List[str]:
    return [f"records/{year}/{name}" for name in SEASON_FILES]


EarlierSeasons = Dict[int, Dict[int, TeamYear]]


def season_files(objs: objs_type, live: bool, earlier_seasons: EarlierSeasons) -> Dict[str, Any]:
    """The five record files of one season, and its summary under
    ``summary_key(year)``. ``earlier_seasons``: the team years of the four
    seasons before it (season -> team -> TeamYear), the EPA seed the season
    was computed from; Most improved's field is decided from them
    (``from_earlier_season``)."""
    year_obj, team_years_by_pk, events, team_events, matches_by_key = objs[:5]
    year = year_obj.year
    matches = list(matches_by_key.values())
    team_years = {ty.team: ty for ty in team_years_by_pk.values()}
    breakdown = has_breakdown(year)
    season_events = {k: events[k] for k in season_event_keys(objs)}
    played = any(m.status == MatchStatus.COMPLETED and m.event in season_events for m in matches)
    head: Dict[str, Any] = {"year": year, "breakdown": breakdown, "played": played}
    season_head = dict(head)
    every_head = dict(head)
    if live:
        season_head["unsettled"] = season_windows(list(season_events.values()))
        every_head["unsettled"] = season_windows(list(events.values()))

    boards = record_boards(match_boards(matches, events, year, DEFAULT_SCOPE), events, year)

    records = season_team_records(year, events, matches)
    orders, rows, named = team_boards(
        year, team_years, records, from_earlier_season(year, earlier_seasons)
    )
    rows_by_team = {row["team"]: row for row in rows}
    event_names = {k: events[k].name for k in named}
    percentiles = year_obj.to_dict()["percentiles"]

    unpredictable, accuracy_median = unpredictable_events(
        events, list(team_events.values()), matches
    )
    regions = {
        "unpredictable_events": unpredictable,
        "best_team_by_region": {"all": best_team_by_region(team_years)},
        "strongest_countries": {"all": strongest_countries(team_years)},
        "districts_vs_regionals": {"all": districts_vs_regionals(team_years)},
    }

    holders: Dict[str, Any] = {}
    for board in boards:
        holders[board] = _holder("all", boards[board])
    for board in TEAM_BOARDS:
        variant = DEFAULT_VARIANT.get(board, parts_of(year)[0] if board == "epa_leaders" else "all")
        order = orders[board][variant]
        holders[board] = _holder(variant, [rows_by_team[t] for t in order[:1]], len(order))
    for board in REGION_BOARDS:
        holders[board] = _holder("all", regions[board]["all"])
    holder_names = {
        k: event_names[k]
        for h in holders.values()
        if h["row"] is not None and "streak_first_event" in h["row"]
        for k in (h["row"]["streak_first_event"], h["row"]["streak_last_event"])
        if k is not None
    }

    teams_slim, teams_full = split_teams({
        **every_head,
        "percentiles": percentiles,
        "event_names": event_names,
        "teams": rows,
        "orders": orders,
    })
    return {
        f"records/{year}/holders": {
            **season_head,
            "event_names": dict(sorted(holder_names.items())),
            "holders": holders,
        },
        f"records/{year}/matches": {**season_head, "boards": boards},
        f"records/{year}/teams": teams_slim,
        f"records/{year}/teams_full": teams_full,
        f"records/{year}/regions": {
            **every_head,
            "percentiles": percentiles,
            "accuracy_median": accuracy_median,
            "boards": regions,
        },
        summary_key(year): season_summary(year, events, records),
    }


def _holder(variant: str, rows: List[Dict[str, Any]], count: Optional[int] = None) -> Dict[str, Any]:
    return {"variant": variant, "row": rows[0] if rows else None, "count": len(rows) if count is None else count}


def split_teams(full: Dict[str, Any]) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    """A team boards' file pair (interfaces, "The team boards' files are
    split in two"): ``full`` holds every qualifying team; the first-30 file
    holds the first ``TOP`` of every order and only the rows those name,
    its ``event_names`` cut to them. Both carry ``counts``, each variant's
    number of qualifying teams. Returns (first-30 file, full file)."""
    counts = {b: {v: len(ts) for v, ts in vs.items()} for b, vs in full["orders"].items()}
    orders = {b: {v: ts[:TOP] for v, ts in vs.items()} for b, vs in full["orders"].items()}
    named = {t for vs in orders.values() for ts in vs.values() for t in ts}
    rows = [row for row in full["teams"] if row["team"] in named]
    events = {row[k] for row in rows for k in ("streak_first_event", "streak_last_event")}
    slim = {
        **full,
        "event_names": {k: v for k, v in full["event_names"].items() if k in events},
        "teams": rows,
        "orders": orders,
        "counts": counts,
    }
    return slim, {**full, "counts": counts}


def all_time_files(
    summaries: List[Dict[str, Any]], teams: Dict[int, Any], live_years: List[int],
    start: Optional[AllTimeFold] = None,
) -> Dict[str, Any]:
    """``records/all/teams`` and ``records/all/teams_full`` from every
    season's summary. ``live_years``: the seasons whose windows they carry.
    ``start``: the fold of the seasons before ``summaries`` (``AllTimeFold``),
    none of them live; ``summaries`` then holds the seasons after it."""
    if start is not None and any(y <= (start.last_year or 0) for y in live_years):
        raise ValueError(f"live seasons {live_years} are inside the fold up to {start.last_year}")
    orders, rows, event_names = all_time(summaries, teams, start)
    windows = season_windows(
        [e for s in summaries if s["year"] in live_years for e in s["events"]]
    )
    slim, full = split_teams({
        "played": (start is not None and start.played) or any(s["teams"] for s in summaries),
        "unsettled": windows,
        "event_names": event_names,
        "teams": rows,
        "orders": orders,
    })
    return {ALL_TEAMS: slim, ALL_TEAMS_FULL: full}
