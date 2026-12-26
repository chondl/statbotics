"""The fill of past seasons' season figures files (``python -m src.site.season_figures_fill``,
the season-file plan's Unit 3): each past season's ``season_figures/{year}`` written under
its current year epoch from the stored tables, only where absent and only after the
season's check (every stored normalised EPA reproduced from the table) passes. No index
write, no epoch moved."""

import calendar
import copy
import math
import zlib

import orjson
import pytest

import src.constants as constants
from records_data import event, objs, team_year
from src import clock
from src.data import trailing
from src.db.models import TeamEvent
from src.google import site_store
from src.google import storage
from src.google.publish import Manifest
from src.site import season_figures_fill as fill
from src.site.season_figures import season_figures
from src.data.epa.agg import norm_epa_table_of
from src.models.epa.unitless import norm_epa_from_table
from src.types.enums import EventStatus, EventType
from src.utils.utils import r
from tests.fake_gcs import FakeBucket
from tests.test_records_files import _write_tables, tables  # noqa: F401 (fixture)

CURR = 2027
PAST = 2019
OLD = 2008


@pytest.fixture(autouse=True)
def _setup(monkeypatch):
    monkeypatch.setattr(constants, "CURR_YEAR", CURR)
    monkeypatch.setattr(fill, "HIST_EPOCH", 1)
    # The trailing window's own rule (the suite pins it closed), on a clock before window
    # close: 2026 is the live trailing season.
    monkeypatch.setattr(trailing, "trailing_window_open", lambda now=None: trailing._window_open_at(trailing._now(now)))
    monkeypatch.setattr(clock, "_wall_s", lambda: calendar.timegm((2026, 12, 23, 20, 0, 0)))


@pytest.fixture
def bucket(monkeypatch):
    b = FakeBucket()
    monkeypatch.setattr(storage, "_bucket", lambda: b)
    return b


_SEASONS: dict = {}


def season(year):
    """A fresh copy of ``_season(year)``, built once a session (each build fits the table's
    distributions)."""
    if year not in _SEASONS:
        _SEASONS[year] = _season(year)
    return copy.deepcopy(_SEASONS[year])


def _season(year, n=14):
    """A regional and an offseason event; ``n`` season teams at the regional with spread
    EPAs, one team only at the offseason event. Every ``norm_epa`` is computed from the
    season's table, as ``agg.process_year`` computes it."""
    reg = event(f"{year}casj", year)
    off = event(f"{year}cc", year, offseason=True, start_date=f"{year}-10-01", end_date=f"{year}-10-03")
    tys = [team_year(t, year, epa=5.0 + 3.7 * t + (t % 3) * 1.1) for t in range(1, n + 1)]
    tys.append(team_year(900, year, epa=80.0))
    o = objs(year, [reg, off], [], team_years=tys)

    def te(t, key, epa):
        return TeamEvent(team=t, year=year, event=key, time=0, team_name=f"Team {t}", event_name=key,
                         type=EventType.OFFSEASON if key == off.key else EventType.REGIONAL, week=1,
                         status=EventStatus.COMPLETED, first_event=False, epa=epa)

    tes = [te(t, reg.key, 4.0 + 3.5 * t) for t in range(1, n + 1)]
    tes += [te(900, off.key, 81.5), te(1, off.key, 9.25)]
    o[3].clear()
    o[3].update({x.pk(): x for x in tes})
    table = norm_epa_table_of(o)
    for x in list(o[1].values()) + list(o[3].values()):
        x.norm_epa = r(norm_epa_from_table(table, x.epa))
    return o


def path(epoch, year):
    return f"hist/{epoch}/season_figures/{year}"


def body(raw):
    return orjson.loads(zlib.decompress(raw))


def seed_manifest(bucket, **kw):
    bucket.objects["manifest.json"] = Manifest(**kw).to_json().encode()


def stored(bucket, tables, o, epoch=1, year=None):  # noqa: F811
    """The season's tables, and the event file under its epoch that the fill compares the
    file's ``year`` with, embedding ``year`` (the season's own by default)."""
    _write_tables(tables, o)
    key = f"hist/{epoch}/event/{fill.beside_event_key(o)}"
    bucket.objects[key] = storage.compress({"year": o[0].to_dict() if year is None else year, "team_events": []})
    return key


def test_a_passing_season_is_written_once_under_its_epoch_and_moves_nothing(
    bucket, mirror, tables, capsys  # noqa: F811
):
    seed_manifest(bucket, hist_epoch=2, hist_epochs={str(PAST): 4})
    o = season(PAST)
    stored(bucket, tables, o, epoch=4)
    before = dict(bucket.objects)

    assert fill.main(["--year", str(PAST)]) == 0

    key = path(4, PAST)
    assert body(bucket.objects[key]) == season_figures(o)
    assert mirror.objects[f"{key}.bin"] == bucket.objects[key]
    # Nothing else written: no index write, no other file, no epoch moved.
    assert {k for k in bucket.objects if bucket.objects[k] != before.get(k)} == {key}
    assert set(mirror.objects) == {f"{key}.bin"}
    out = capsys.readouterr().out
    # 15 team years (the offseason-only team's included) and 16 team events.
    assert f"season-figures-fill {PAST} check: 31 of 31 stored values reproduced" in out
    assert f"season-figures-fill {PAST} written {key}" in out

    # A second run writes nothing.
    written = dict(bucket.objects)
    assert fill.main(["--year", str(PAST)]) == 0
    assert bucket.objects == written
    assert set(mirror.objects) == {f"{key}.bin"}
    assert f"season-figures-fill {PAST} present {key}" in capsys.readouterr().out


def test_a_season_never_under_an_epoch_is_written_under_the_code_s_epoch(
    bucket, mirror, tables, monkeypatch  # noqa: F811
):
    """Without a manifest entry the season resolves under ``max(hist_epoch, HIST_EPOCH)``,
    as ``year_epoch.publish_past_year`` probes it."""
    monkeypatch.setattr(fill, "HIST_EPOCH", 3)
    seed_manifest(bucket, hist_epoch=1)
    stored(bucket, tables, season(PAST), epoch=3)
    fill.main(["--year", str(PAST)])
    assert path(3, PAST) in bucket.objects


def test_a_failing_season_is_named_left_unwritten_and_fails_the_job(
    bucket, mirror, tables, capsys, failures_seen  # noqa: F811
):
    seed_manifest(bucket, hist_epoch=1)
    good, bad = season(OLD), season(PAST)
    off_by_one = next(x for x in bad[3].values() if x.team == 7)
    off_by_one.norm_epa += 1
    for o in (good, bad):
        stored(bucket, tables, o)

    with pytest.raises(fill.SeasonsNotReproduced, match=str(PAST)):
        fill.fill([OLD, PAST], check_only=False)

    assert path(1, OLD) in bucket.objects
    assert path(1, PAST) not in bucket.objects
    assert f"{path(1, PAST)}.bin" not in mirror.objects
    out = capsys.readouterr().out
    assert f"season-figures-fill {PAST} check: 30 of 31 stored values reproduced" in out
    assert f"season-figures-fill {PAST} differs: team_event {PAST}casj:7" in out
    assert f"season-figures-fill {PAST} not written" in out


def test_the_job_fails_in_its_run(bucket, mirror, tables, failures_seen):  # noqa: F811
    seed_manifest(bucket, hist_epoch=1)
    bad = season(PAST)
    next(iter(bad[1].values())).norm_epa = None
    _write_tables(tables, bad)
    with pytest.raises(fill.SeasonsNotReproduced):
        fill.main(["--year", str(PAST)])
    assert ("job-season-figures-fill", "start", None, None) in failures_seen
    assert any(f[0] == "job-season-figures-fill" and f[2] == "run-failed" for f in failures_seen)


def test_check_only_writes_nothing(bucket, mirror, tables, capsys):  # noqa: F811
    seed_manifest(bucket, hist_epoch=1)
    stored(bucket, tables, season(PAST))
    before = dict(bucket.objects)
    assert fill.main(["--year", str(PAST), "--check-only"]) == 0
    assert bucket.objects == before
    assert mirror.objects == {}
    assert f"season-figures-fill {PAST} check: 31 of 31" in capsys.readouterr().out


def test_a_present_file_that_differs_is_named_and_left(bucket, mirror, tables, capsys):  # noqa: F811
    """``hist/`` is never rewritten: a file already there that the tables do not give again
    stays, and the season fails, named."""
    seed_manifest(bucket, hist_epoch=1)
    stored(bucket, tables, season(PAST))
    bucket.objects[path(1, PAST)] = storage.compress({"year": {}, "norm_epa": None})
    with pytest.raises(fill.SeasonsNotReproduced):
        fill.fill([PAST], check_only=False)
    assert body(bucket.objects[path(1, PAST)]) == {"year": {}, "norm_epa": None}
    assert f"season-figures-fill {PAST} present {path(1, PAST)} differs" in capsys.readouterr().out


def test_a_present_file_from_an_earlier_release_s_maths_passes_and_stays(
    bucket, mirror, tables, capsys  # noqa: F811
):
    """A file the fill wrote with the maths of an earlier release (scipy's, before the table
    was computed the same on every machine) differs from today's computation in the table's
    last bits until the season is recomputed. It shows what pages must show: the season's
    ``year``, its EPA quantiles, and a table from which every stored ``norm_epa`` comes again.
    So it passes, unchanged, and the run does not fail."""
    seed_manifest(bucket, hist_epoch=1)
    o = season(PAST)
    stored(bucket, tables, o)
    earlier = season_figures(o)
    earlier["norm_epa"]["norm"] = [v + math.ulp(v) * (i % 3 - 1) for i, v in enumerate(earlier["norm_epa"]["norm"])]
    assert earlier != season_figures(o)
    bucket.objects[path(1, PAST)] = storage.compress(earlier)
    before = dict(bucket.objects)
    assert fill.main(["--year", str(PAST)]) == 0
    assert bucket.objects == before and mirror.objects == {}
    out = capsys.readouterr().out
    assert f"season-figures-fill {PAST} present {path(1, PAST)}, from an earlier release's maths" in out


def test_a_present_file_whose_table_does_not_give_the_stored_values_fails(
    bucket, mirror, tables, capsys  # noqa: F811
):
    seed_manifest(bucket, hist_epoch=1)
    o = season(PAST)
    stored(bucket, tables, o)
    wrong = season_figures(o)
    wrong["norm_epa"]["norm"] = [v + 5.0 for v in wrong["norm_epa"]["norm"]]
    bucket.objects[path(1, PAST)] = storage.compress(wrong)
    with pytest.raises(fill.SeasonsNotReproduced):
        fill.fill([PAST], check_only=False)
    assert f"season-figures-fill {PAST} present {path(1, PAST)} differs" in capsys.readouterr().out


def test_a_season_whose_event_files_embed_another_year_is_named_and_left_unwritten(
    bucket, mirror, tables, capsys  # noqa: F811
):
    """A page joins the file with the season's event files under the epoch: a ``year`` row
    that differs from the one they embed (event files rendered from older tables), or no
    event file there, leaves the season unwritten and the job failing, named, in a dry run
    too."""
    seed_manifest(bucket, hist_epoch=1)
    o = season(PAST)
    older = {**o[0].to_dict(), "score_mean": 1.0}
    key = stored(bucket, tables, o, year=older)
    for check_only in (True, False):
        with pytest.raises(fill.SeasonsNotReproduced, match=str(PAST)):
            fill.fill([PAST], check_only=check_only)
    assert path(1, PAST) not in bucket.objects and mirror.objects == {}
    out = capsys.readouterr().out
    assert f"season-figures-fill {PAST} not written: year differs from {key}'s in score_mean" in out

    del bucket.objects[key]
    with pytest.raises(fill.SeasonsNotReproduced, match=str(PAST)):
        fill.fill([PAST], check_only=False)
    assert path(1, PAST) not in bucket.objects
    assert f"no event file {key} under the season's epoch" in capsys.readouterr().out


def test_the_year_is_compared_with_a_season_event_s_file():
    o = season(PAST)
    assert fill.beside_event_key(o) == f"{PAST}casj"


def test_a_season_with_no_season_team_has_no_table_and_no_values(bucket, mirror, tables):  # noqa: F811
    """Its only roster is an offseason event's: ``agg.process_year`` stores no normalised EPA."""
    seed_manifest(bucket, hist_epoch=1)
    o = objs(PAST, [event(f"{PAST}cc", PAST, offseason=True)], [],
             team_years=[team_year(5, PAST, norm_epa=None)])
    o[3][f"5-{PAST}cc"] = TeamEvent(
        team=5, year=PAST, event=f"{PAST}cc", time=0, team_name="Team 5", event_name="x",
        type=EventType.OFFSEASON, week=9, status=EventStatus.COMPLETED, first_event=False,
        epa=10.0, norm_epa=None,
    )
    stored(bucket, tables, o)
    fill.fill([PAST], check_only=False)
    assert body(bucket.objects[path(1, PAST)])["norm_epa"] is None


MARKER_KEY = f"{fill.FILLED_MARKER}.bin"


def live_blobs():
    """The index entries of both live seasons' season figures files and team figures parts,
    as the publishes of the writers of ship 1 leave them."""
    paths = [p for y in (2026, CURR) for p in [f"season_figures/{y}"] + storage.team_figures_paths(y)]
    return {p: f"v2/{p}.aa" for p in paths}


def test_a_whole_fill_writes_its_marker_once_every_season_s_file_is_there(
    bucket, mirror, tables, monkeypatch, capsys  # noqa: F811
):
    """The marker (``state/season_figures_filled`` in the site bucket, which the ship's check
    reads at the data address) is written by a run over every past season that leaves every
    one written and finds each live season's files named by the index: from it on, the
    ship's check requires every season's file."""
    seed_manifest(bucket, hist_epoch=1, blobs=live_blobs())
    for y in (OLD, PAST):
        stored(bucket, tables, season(y))
    monkeypatch.setattr(fill, "seasons", lambda: [OLD, PAST])
    assert fill.main([]) == 0
    assert body(mirror.objects[MARKER_KEY])["seasons"] == [OLD, PAST]
    assert path(1, OLD) in bucket.objects and path(1, PAST) in bucket.objects
    assert f"season-figures-fill: marker written {fill.FILLED_MARKER}" in capsys.readouterr().out


def test_no_marker_from_one_season_a_dry_run_or_a_failing_season(
    bucket, mirror, tables, monkeypatch  # noqa: F811
):
    seed_manifest(bucket, hist_epoch=1, blobs=live_blobs())
    good, bad = season(OLD), season(PAST)
    next(x for x in bad[3].values() if x.team == 7).norm_epa += 1
    for o in (good, bad):
        stored(bucket, tables, o)
    monkeypatch.setattr(fill, "seasons", lambda: [OLD, PAST])
    fill.main(["--year", str(OLD)])
    fill.main(["--check-only", "--year", str(OLD)])
    with pytest.raises(fill.SeasonsNotReproduced):
        fill.main([])
    assert MARKER_KEY not in mirror.objects


def test_no_marker_while_a_live_season_has_not_published_its_files(
    bucket, mirror, tables, monkeypatch, capsys  # noqa: F811
):
    """A live season's files are written by its first publish with the writers of ship 1,
    which nothing makes happen at the ship: until each live season has published them, the
    fill writes the past seasons' files and no marker, names the season and the command
    whose publish writes it, and fails. A dry run says the same and writes nothing."""
    blobs = live_blobs()
    del blobs["team_figures/2026.part=3000"]
    seed_manifest(bucket, hist_epoch=1, blobs=blobs)
    stored(bucket, tables, season(PAST))
    monkeypatch.setattr(fill, "seasons", lambda: [PAST])
    with pytest.raises(fill.LiveSeasonsNotPublished, match="2026"):
        fill.main(["--check-only"])
    assert mirror.objects == {}
    with pytest.raises(fill.LiveSeasonsNotPublished, match="2026"):
        fill.main([])
    assert path(1, PAST) in bucket.objects
    assert MARKER_KEY not in mirror.objects
    out = capsys.readouterr().out
    assert ("season-figures-fill 2026 live: the index does not name team_figures/2026.part=3000; "
            "make reprocess-year YEAR=2026 publishes it") in out


def test_the_marker_is_the_declared_list_s():
    """The ship's check reads the marker the declared list names on the two families."""
    import json
    from pathlib import Path

    declared = json.loads((Path(__file__).parent / "data" / "prepared_files.json").read_text())
    gated = {e["path"]: e.get("until_marker") for e in declared["files"] if "until_marker" in e}
    # Ship 1's list marks both families with the fill's marker; ship 2's, whose pages read
    # them, marks neither (the frontend's guard holds the list to the pages).
    assert gated in ({}, {"season_figures/{year}": fill.FILLED_MARKER,
                          "team_figures/{year}.part={start}": fill.FILLED_MARKER})


def test_the_seasons_are_every_past_season_with_matches(monkeypatch):
    """Before window close: 2002 to 2025 without 2021. After Mon 2026-12-28 00:00 PT the
    trailing season 2026 is past too."""
    before = fill.seasons()
    assert before[0] == 2002 and before[-1] == 2025 and 2021 not in before
    monkeypatch.setattr(clock, "_wall_s", lambda: calendar.timegm((2026, 12, 28, 8, 0, 0)))
    assert fill.seasons()[-1] == 2026


def test_a_live_season_or_one_with_no_matches_is_refused(bucket):
    for year in (2026, CURR, 2021):
        with pytest.raises(SystemExit):
            fill.main(["--year", str(year)])
    assert site_store.FAKE.objects == {}
