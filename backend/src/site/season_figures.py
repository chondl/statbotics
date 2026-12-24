"""The builders of the season figures file ``season_figures/{year}`` and the team figures
parts ``team_figures/{year}.part={start}``, and the definition of the old fields that
``SEASON_WIDE_FIELDS=left_out`` leaves out of a live season's files (the season-file
design; the shapes are ``tests/data/season_file_shapes.json``).

One builder per file serves the tick, the watcher and the nightly pass, so their files are
equal by construction. The season figures file holds ``year`` exactly as ``_read_event``
embeds it and the normalised-EPA table ``agg.py`` computed every stored ``norm_epa`` from.
A team figures part holds, for each team year of its season in its team-number range, the
row ``team/{n}`` carries for that season (``team_year_row``, which ``_read_team`` uses too).
"""

from typing import Any, Dict, Iterable, Optional

from src.data.epa.agg import norm_epa_table_of
from src.data.utils import objs_type
from src.db.models import TeamYear
from src.google.team_parts import TEAM_PART_STARTS, team_part_start


def season_figures_path(year: int) -> str:
    return f"season_figures/{year}"


def team_figures_path(year: int, start: int) -> str:
    return f"team_figures/{year}.part={start}"


def season_figures(objs: objs_type) -> Dict[str, Any]:
    """``season_figures/{year}``: ``{"year": Year.to_dict(), "norm_epa": table or None}``."""
    return {"year": objs[0].to_dict(), "norm_epa": norm_epa_table_of(objs)}


def team_year_row(ty: TeamYear) -> Dict[str, Any]:
    """A team's row of a season, as ``team/{n}``'s ``team_years`` and the team figures
    parts carry it."""
    return {
        "year": ty.year,
        "team": ty.team,
        "norm_epa": ty.norm_epa,
        "unitless_epa": ty.unitless_epa,
        "epa_rank": ty.total_epa_rank,
        "epa_percentile": ty.total_epa_percentile,
        "country_epa_rank": ty.country_epa_rank,
        "country_epa_percentile": ty.country_epa_percentile,
        "district_epa_rank": ty.district_epa_rank,
        "district_epa_percentile": ty.district_epa_percentile,
        "state_epa_rank": ty.state_epa_rank,
        "state_epa_percentile": ty.state_epa_percentile,
        "ca_half": ty.ca_half,
        "ca_half_epa_rank": ty.ca_half_epa_rank,
        "ca_half_epa_percentile": ty.ca_half_epa_percentile,
    }


def team_figures_parts(year: int, team_years: Iterable[TeamYear]) -> Dict[str, Dict[str, Any]]:
    """The season's 11 team figures parts, by logical path: each holds every team year of
    ``year`` whose team's part start is the part's, keyed by the team number as text, in
    ascending team order. A part with no such team holds ``"teams": {}``: every part exists
    for a live season."""
    rows: Dict[int, Dict[int, Dict[str, Any]]] = {s: {} for s in TEAM_PART_STARTS}
    for ty in team_years:
        if ty.year != year:
            raise ValueError(f"team year {ty.team}_{ty.year} given for the {year} parts")
        rows[team_part_start(ty.team)][ty.team] = team_year_row(ty)
    return {
        team_figures_path(year, start): team_figures_part(year, start, rows[start])
        for start in TEAM_PART_STARTS
    }


def team_figures_part(year: int, start: int, rows: Dict[int, Dict[str, Any]]) -> Dict[str, Any]:
    return {
        "year": year,
        "start": start,
        "teams": {str(team): rows[team] for team in sorted(rows)},
    }


# --- SEASON_WIDE_FIELDS=left_out: the old fields --------------------------------------
# Under ``left_out`` (the rehearsal until ship 3; every process from ship 3) a live season's
# event and team files leave out exactly these keys; past seasons' files keep every field.
# The keys are absent, never null. The same definition is the contract's ``left_out``
# section, which the page suite's fixtures apply.

EVENT_KEYS_LEFT_OUT = ("year",)
TEAM_EVENT_EPA_KEYS_LEFT_OUT = ("norm",)
TEAM_KEYS_LEFT_OUT = ("norm_epa",)
CURRENT_ROW_KEPT = ("year", "team", "ca_half")


def event_file_left_out(data: Dict[str, Any]) -> Dict[str, Any]:
    """``event/{key}`` of a live season without the old fields: no ``year``, and no
    ``epa.norm`` in any team event. ``data`` is not changed."""
    out = {k: v for k, v in data.items() if k not in EVENT_KEYS_LEFT_OUT}
    out["team_events"] = [
        {**te, "epa": {k: v for k, v in te["epa"].items() if k not in TEAM_EVENT_EPA_KEYS_LEFT_OUT}}
        for te in data["team_events"]
    ]
    return out


def team_file_left_out(data: Dict[str, Any], current_year: Optional[int]) -> Dict[str, Any]:
    """``team/{n}`` without the old fields: no ``team.norm_epa``, and of the row of
    ``current_year`` only ``year``, ``team`` and ``ca_half`` (read by the year menu and
    ``hasTeamYear``). Every other season's row is kept whole. ``data`` is not changed."""
    team = {k: v for k, v in data["team"].items() if k not in TEAM_KEYS_LEFT_OUT}
    rows = [
        {k: row[k] for k in CURRENT_ROW_KEPT} if row["year"] == current_year else row
        for row in data["team_years"]
    ]
    return {**data, "team": team, "team_years": rows}
