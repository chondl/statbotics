"""The declared list of prepared files (contract 3.2) is well formed, agrees
with the path grammar the resolvers use, and its completeness per entity
(``for_each``, requirements G2, interfaces 9) holds for what the rehearsal
publishes."""

import json
import zlib
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

import src.constants as constants
import src.data.main as data_main
from src.google import team_parts
from src.google.year_path import year_from_path
from tests.test_rollover_rehearsal import (  # noqa: F401 (rig is a fixture)
    at,
    rig,
    run_current_cycle,
    run_icon_job,
    run_past_reprocess,
)

DECLARED = json.loads(
    (Path(__file__).parent / "data" / "prepared_files.json").read_text()
)
KINDS = {"fixed", "manifest", "team_part", "hist", "live", "live_while_unsettled"}
# What a `for_each` value names: the list that holds the entities, and the
# placeholder of the path it fills.
FOR_EACH = {"listed_team": ("teams/all", "{team}"), "listed_event": ("events/all", "{event}")}


def test_entries_are_well_formed():
    seasons = set(DECLARED["season_kinds"]) | {"yearless"}
    pages = set(DECLARED["page_kinds"])
    paths = [e["path"] for e in DECLARED["files"]]
    assert len(paths) == len(set(paths))
    for entry in DECLARED["files"]:
        assert set(entry["resolve"]) <= seasons, entry["path"]
        assert set(entry["resolve"].values()) <= KINDS, entry["path"]
        assert entry["pages"] and set(entry["pages"]) <= pages, entry["path"]
        # A file is either yearless or per season, never both.
        assert ("yearless" in entry["resolve"]) != bool(set(entry["resolve"]) - {"yearless"})
        if "for_each" in entry:
            assert entry["for_each"] in FOR_EACH, entry["path"]
            assert FOR_EACH[entry["for_each"]][1] in entry["path"], entry["path"]
        # `first_season`: a per-season file that exists only from that season on.
        if "first_season" in entry:
            assert "yearless" not in entry["resolve"], entry["path"]
            assert isinstance(entry["first_season"], int) and entry["first_season"] > 2002, entry["path"]
        # `until_marker`: a family a fill completes; the ship's check requires its past
        # seasons only once the marker (a key in the site bucket) is there.
        if "until_marker" in entry:
            assert "yearless" not in entry["resolve"], entry["path"]
            assert entry["until_marker"].startswith("state/"), entry["path"]


def test_the_team_and_event_files_exist_for_every_listed_entity():
    by_path = {e["path"]: e.get("for_each") for e in DECLARED["files"]}
    assert by_path["team/{team}"] == "listed_team"
    assert by_path["event/{event}"] == "listed_event"


def test_the_season_file_families_are_declared():
    """The season-file build's two families (the plan's shared contract): the season figures
    file for every season, with a live copy while live; the team figures parts for live
    seasons only, through the index."""
    by_path = {e["path"]: e for e in DECLARED["files"]}
    figures = by_path["season_figures/{year}"]
    assert figures["resolve"] == {"current": "live", "trailing": "live", "past": "hist"}
    assert figures["pages"] == ["event", "match"]
    parts = by_path["team_figures/{year}.part={start}"]
    assert parts["resolve"] == {"current": "manifest", "trailing": "manifest"}
    assert parts["pages"] == ["team", "compare"]


def for_each_misses(mirror: Any, seasons: List[int]) -> List[str]:
    """Every file a `for_each` entry names, for every team in the published
    ``teams/all`` and every event of ``seasons`` in the published
    ``events/all``, resolved in R2 as a page resolves it; returns the misses."""
    index = json.loads(zlib.decompress(mirror.objects["manifest.bin"]))
    curr = constants.CURR_YEAR

    def read_part(key: str) -> Dict[str, Any]:
        return json.loads(zlib.decompress(mirror.objects[key + ".bin"]))

    def key_of(path: str):
        key = team_parts.resolve_r2(path, index, read_part, curr)
        return key if key is not None and key + ".bin" in mirror.objects else None

    def listed(name: str) -> List[str]:
        key = key_of(FOR_EACH[name][0])
        assert key is not None, f"{FOR_EACH[name][0]} is not published"
        rows = read_part(key)
        if name == "listed_team":
            return [str(row["team"]) for row in rows]
        return [row["key"] for row in rows if int(row["key"][:4]) in seasons]

    misses = []
    for entry in DECLARED["files"]:
        name = entry.get("for_each")
        if name is None:
            continue
        entities = listed(name)
        assert entities, f"{entry['path']}: no listed entity to check"
        for entity in entities:
            path = entry["path"].replace(FOR_EACH[name][1], entity)
            if key_of(path) is None:
                misses.append(path)
    return misses


def test_every_for_each_file_exists_for_every_listed_entity_of_the_rehearsal(rig, mirror, monkeypatch):
    # In season (2026 current, 2025 past), then with 2026 trailing, then
    # after window close: the rehearsal's three dates.
    at(monkeypatch, datetime(2026, 3, 21, 18, 0, tzinfo=timezone.utc), 2026)
    run_past_reprocess(2025)
    run_current_cycle()
    run_icon_job()
    assert for_each_misses(mirror, [2025, 2026]) == []

    at(monkeypatch, datetime(2026, 11, 1, 18, 0, tzinfo=timezone.utc), 2027)
    run_current_cycle()
    assert data_main.update_trailing_year(full=True)["status"] == "success"
    run_current_cycle()
    assert for_each_misses(mirror, [2025, 2026, 2027]) == []

    at(monkeypatch, datetime(2027, 1, 5, 18, 0, tzinfo=timezone.utc), 2027)
    assert data_main.close_trailing_year()["status"] == "closed"
    run_current_cycle()
    assert for_each_misses(mirror, [2025, 2026, 2027]) == []


def test_a_listed_team_or_event_without_its_file_is_caught(rig, mirror, monkeypatch):
    at(monkeypatch, datetime(2026, 3, 21, 18, 0, tzinfo=timezone.utc), 2026)
    run_current_cycle()
    index = json.loads(zlib.decompress(mirror.objects["manifest.bin"]))

    def read_part(key: str) -> Dict[str, Any]:
        return json.loads(zlib.decompress(mirror.objects[key + ".bin"]))

    for path in ("team/6631", "event/2026cc"):
        key = team_parts.resolve_r2(path, index, read_part, 2026)
        del mirror.objects[key + ".bin"]
    assert for_each_misses(mirror, [2026]) == ["event/2026cc", "team/6631"]


def test_paths_agree_with_the_year_grammar():
    for entry in DECLARED["files"]:
        sample = (
            entry["path"]
            .replace("{year}", "2026")
            .replace("{event}", "2026casj")
            .replace("{team}", "6238")
            .replace("{start}", "6000")
        )
        if "yearless" in entry["resolve"]:
            assert year_from_path(sample) is None, sample
        else:
            assert year_from_path(sample) == 2026, sample
        # Past seasons resolve by the epoch rule only for paths with a year.
        if entry["resolve"].get("past") == "hist":
            assert year_from_path(sample) is not None
