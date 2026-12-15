"""Can an offseason event change the trailing season's season-wide files?

Over the rollover rehearsal's 2026 season, through the real record and EPA
steps: the season files are rendered, an offseason event's results are added,
and they are rendered again. Offseason EPA is sandboxed per event and the
season record leaves offseason matches out, so no team's row changes, and
Noteworthy (season events only) does not change. But both files embed the
season (``year``): its prediction accuracy (``year.metrics``) counts every
completed match, offseason ones included, and its EPA percentiles
(``year.percentiles``) take every team year, a team seen only offseason
included. So an offseason event changes ``team_years/2026`` and its top-100
file, and their windows keep the offseason events'."""

import zlib
from copy import deepcopy

import orjson

import src.constants as constants
from src.data.avg import process_year as process_year_avg
from src.data.epa.main import process_year as process_year_epa
from src.data.wins import process_year as process_year_wins
from src.db.models import Event, Match, TeamEvent, TeamYear
from src.google import storage
from src.types.enums import CompLevel, EventStatus, EventType, MatchStatus, MatchWinner
from tests.test_rollover_rehearsal import TEAMS, season_source

Y = 2026
SEASON_FILES = (f"team_years/{Y}", f"team_years/{Y}.limit=100.metric=epa", f"noteworthy_matches/{Y}")


def rehearsal_season():
    """The rehearsal's 2026, with a team year and team event for every team its matches
    name (the rehearsal skips the record and EPA steps, which need them)."""
    year, team_years, events, team_events, matches, etags = deepcopy(season_source(Y))
    for m in matches.values():
        for t in m.get_red() + m.get_blue():
            team_years.setdefault(f"{t}_{Y}", TeamYear(team=t, year=Y, name=str(t), count=1))
            ev = events[m.event]
            team_events.setdefault(
                f"{t}_{m.event}",
                TeamEvent(
                    team=t, year=Y, event=m.event, team_name=str(t), event_name=m.event,
                    time=0, type=ev.type, week=ev.week, status=ev.status,
                    first_event=False, count=1,
                ),
            )
    return (year, team_years, events, team_events, matches, etags)


def with_offseason_event(objs, red, blue):
    """The season plus a November offseason event whose one match has these alliances."""
    year, team_years, events, team_events, matches, etags = deepcopy(objs)
    key = f"{Y}mmr"
    events[key] = Event(
        key=key, year=Y, name="Mill Valley", time=300, country="USA", state="CA",
        start_date=f"{Y}-11-21", end_date=f"{Y}-11-21", type=EventType.OFFSEASON,
        week=9, status=EventStatus.COMPLETED,
    )
    for t in red + blue:
        if f"{t}_{Y}" not in team_years:
            team_years[f"{t}_{Y}"] = TeamYear(team=t, year=Y, name=str(t))
        team_events[f"{t}_{key}"] = TeamEvent(
            team=t, year=Y, event=key, team_name=str(t), event_name=key, time=0,
            type=EventType.OFFSEASON, week=9, status=EventStatus.COMPLETED,
            first_event=False, count=0,
        )
    matches[f"{key}_qm1"] = Match(
        key=f"{key}_qm1", year=Y, event=key, week=9, elim=False,
        comp_level=CompLevel.QUAL, set_number=1, match_number=1,
        status=MatchStatus.COMPLETED, winner=MatchWinner.RED,
        red_1=red[0], red_2=red[1], blue_1=blue[0], blue_2=blue[1], red_dq="",
        red_surrogate="", blue_dq="", blue_surrogate="", red_score=300,
        blue_score=10, red_no_foul=290, blue_no_foul=5, time=310,
    )
    return (year, team_years, events, team_events, matches, etags)


def season_files(objs, monkeypatch):
    monkeypatch.setattr(constants, "CURR_YEAR", Y + 1)
    objs = deepcopy(objs)
    objs = (process_year_avg(objs[0], list(objs[4].values())), *objs[1:])
    objs = process_year_epa(process_year_wins(objs), {})
    rendered = storage.render_site_blobs(Y, objs, TEAMS)
    return {p: orjson.loads(zlib.decompress(rendered[p])) for p in SEASON_FILES}


def test_offseason_results_change_the_season_in_the_season_list_and_top_100_file(monkeypatch):
    before = season_files(rehearsal_season(), monkeypatch)
    # The season's own teams, then two teams seen only offseason.
    for red, blue in (([6238, 1678], [254, 118]), ([9970, 9971], [254, 1678])):
        event = with_offseason_event(rehearsal_season(), red, blue)
        after = season_files(event, monkeypatch)
        for path in SEASON_FILES[:2]:
            # No team's row moves: EPA, ranks and records leave offseason matches out.
            assert after[path]["team_years"] == before[path]["team_years"], path
            # The season's prediction accuracy counts the offseason match.
            season = after[path]["year"]["metrics"]["win_prob"]["season"]
            assert season["count"] == before[path]["year"]["metrics"]["win_prob"]["season"]["count"] + 1
            assert after[path] != before[path], path
        # Noteworthy is drawn from season events only.
        assert after[SEASON_FILES[2]] == before[SEASON_FILES[2]]
    # A team seen only offseason also enters the season's EPA percentiles.
    assert after[SEASON_FILES[0]]["year"]["percentiles"] != before[SEASON_FILES[0]]["year"]["percentiles"]
