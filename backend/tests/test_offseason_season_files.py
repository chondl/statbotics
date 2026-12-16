"""An offseason event leaves the trailing season's season-wide files as they are.

Over the rollover rehearsal's 2026 season, through the real record and EPA
steps: the season files are rendered, an offseason event's results are added
(with the season's own teams, then with a team seen only offseason), and they
are rendered again. The season's figures count only season matches and season
teams (teams with a team event at a season event): its prediction accuracy
(``year.metrics``), its EPA percentiles (``year.percentiles``), every team's
ranks and ``norm_epa``. Offseason EPA is sandboxed per event and the season
record leaves offseason matches out. So the trailing season's list, its top-100
file and Noteworthy keep every byte, their windows included (those of the
season events alone), and are recorded settled once the last season event
has. The current season's list is different: it lists every team year and
names each team's next event, so an offseason event adds a row there and its
windows keep every event's."""

import zlib
from copy import deepcopy

import orjson

import src.constants as constants
from src.data.avg import process_year as process_year_avg
from src.data.epa.main import process_year as process_year_epa
from src.data.wins import process_year as process_year_wins
from src.db.models import Event, Match, TeamEvent, TeamYear
from src.google import storage
from src.site.freshness import event_window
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


def processed(objs, monkeypatch, curr=Y + 1):
    monkeypatch.setattr(constants, "CURR_YEAR", curr)
    objs = deepcopy(objs)
    objs = (process_year_avg(objs[0], list(objs[4].values())), *objs[1:])
    return process_year_epa(process_year_wins(objs), {})


def trailing_bytes(objs, monkeypatch):
    """The trailing season's season-wide files as the trailing publish renders them."""
    rendered = storage.render_site_blobs(Y, processed(objs, monkeypatch), TEAMS, live=True)
    return {p: rendered[p] for p in SEASON_FILES}


def season_files(objs, monkeypatch):
    return {p: orjson.loads(zlib.decompress(b)) for p, b in trailing_bytes(objs, monkeypatch).items()}


# Two real teams (not FIRST's placeholder robots 9970-9999) seen only offseason.
OFFSEASON_ONLY = [7770, 7771]


def test_an_offseason_event_leaves_the_trailing_season_files_byte_identical(monkeypatch):
    before = trailing_bytes(rehearsal_season(), monkeypatch)
    for red, blue in (([6238, 1678], [254, 118]), (OFFSEASON_ONLY, [254, 1678])):
        after = trailing_bytes(with_offseason_event(rehearsal_season(), red, blue), monkeypatch)
        for path in SEASON_FILES:
            assert after[path] == before[path], (red, path)
    # Their windows are the season events' alone: the regional's.
    casj = rehearsal_season()[2][f"{Y}casj"]
    for path in SEASON_FILES:
        assert season_files(rehearsal_season(), monkeypatch)[path]["unsettled"] == [
            list(event_window(casj.start_date, casj.end_date))
        ], path


def test_the_season_s_figures_count_only_season_matches_and_season_teams(monkeypatch):
    objs = processed(with_offseason_event(rehearsal_season(), OFFSEASON_ONLY, [254, 1678]), monkeypatch)
    year, team_years, events = objs[0], objs[1], objs[2]
    season_matches = [m for m in objs[4].values() if events[m.event].type != EventType.OFFSEASON]
    assert year.count == len(season_matches) == 1
    # The offseason event's own accuracy stays with the event.
    assert events[f"{Y}mmr"].count == 1
    # The percentiles and ranks take the four season teams, not the two seen only offseason.
    season = [ty for ty in team_years.values() if ty.team not in OFFSEASON_ONLY]
    epas = sorted((ty.epa for ty in season), reverse=True)
    assert year.epa_99p == epas[0] and year.epa_25p == epas[3]
    assert {ty.total_team_count for ty in season} == {4}
    for t in OFFSEASON_ONLY:
        assert team_years[f"{t}_{Y}"].total_epa_rank is None


def test_the_derived_breakdown_columns_have_percentiles_over_the_season_teams(monkeypatch):
    """Leftover 5.1: the Breakdown table colors a column by ``year.percentiles``
    under its name; 2026's derived columns (Total Fuel, Teleop Fuel, Total
    Tower) get theirs from the same population as every season figure."""
    from src.breakdown import derived_breakdown

    objs = processed(with_offseason_event(rehearsal_season(), OFFSEASON_ONLY, [254, 1678]), monkeypatch)
    year, team_years = objs[0], objs[1]
    percentiles = year.to_dict()["percentiles"]
    season = [ty for ty in team_years.values() if ty.team not in OFFSEASON_ONLY]
    assert len(season) == 4
    for name in derived_breakdown[Y]:
        values = sorted((ty.to_dict()["epa"]["breakdown"][name] for ty in season), reverse=True)
        assert percentiles[name] == {
            "p99": values[0], "p90": values[0], "p75": values[1], "p25": values[3],
        }


def _empty_season(year):
    from src.db.models import Year as YearModel

    return (YearModel(year=year), {}, {}, {}, {}, {})


def test_a_season_with_no_season_team_has_derived_percentiles_as_its_others(monkeypatch):
    """With no season team yet, every season figure is None (agg.py). The
    derived columns' percentiles are the same all-None objects the other
    columns' are, under the same keys' rule; nothing partial."""
    from src.breakdown import derived_breakdown

    # The season's score means from the rehearsal (the EPA start divides by
    # them); its only event an offseason one, so no season team.
    monkeypatch.setattr(constants, "CURR_YEAR", Y + 1)
    full = rehearsal_season()
    means = process_year_avg(deepcopy(full[0]), list(full[4].values()))
    only = with_offseason_event((means, {}, {}, {}, {}, {}), [254, 1678], [118, 148])
    objs = process_year_epa(process_year_wins(only), {})
    year = objs[0]
    assert year.epa_99p is None
    percentiles = year.to_dict()["percentiles"]
    nothing = {"p99": None, "p90": None, "p75": None, "p25": None}
    assert percentiles["auto_points"] == nothing
    for name in derived_breakdown[Y]:
        assert percentiles[name] == nothing


def test_the_current_season_before_its_first_event_reads_as_today(monkeypatch):
    """2027 has no derived columns: ``Year.to_dict()``, what the year route
    and the Teams list read, has exactly the keys it had before the column."""
    objs = processed(_empty_season(Y + 1), monkeypatch, curr=Y + 1)
    year = objs[0]
    assert year.derived_percentiles is None
    as_built = year.to_dict()
    year.derived_percentiles = {}
    assert year.to_dict() == as_built
    assert set(as_built["percentiles"]) == {
        "total_points", "auto_points", "teleop_points", "endgame_points", "rp_1", "rp_2", "rp_3",
    }


def test_the_current_season_s_list_changes_only_by_the_offseason_teams_rows(monkeypatch):
    import src.site.team_year as site_team_year

    monkeypatch.setattr(site_team_year, "CURR_YEAR", Y)

    def lists(objs):
        p = processed(objs, monkeypatch, curr=Y)
        out = storage.season_lists(Y, p[0], list(p[1].values()), list(p[2].values()), list(p[3].values()))
        return orjson.loads(orjson.dumps(out[f"team_years/{Y}"]))

    before = lists(rehearsal_season())
    after = lists(with_offseason_event(rehearsal_season(), OFFSEASON_ONLY, [254, 1678]))
    rows = {r["team"]: r for r in after["team_years"]}
    # The season, every season team's row: unchanged.
    assert after["year"] == before["year"]
    assert [rows[r["team"]] for r in before["team_years"]] == before["team_years"]
    # Added: a row for each team seen only offseason, with no season rank.
    assert set(rows) - {r["team"] for r in before["team_years"]} == set(OFFSEASON_ONLY)
    assert rows[OFFSEASON_ONLY[0]]["epa"]["ranks"]["total"]["rank"] is None
    # So the current season's windows keep every event's, offseason ones included.
    mmr = with_offseason_event(rehearsal_season(), OFFSEASON_ONLY, [254, 1678])[2][f"{Y}mmr"]
    assert list(event_window(mmr.start_date, mmr.end_date)) in after["unsettled"]
