"""The declared list of prepared files (contract 3.2) is well formed and
agrees with the path grammar the resolvers use."""

import json
from pathlib import Path

from src.google.year_path import year_from_path

DECLARED = json.loads(
    (Path(__file__).parent / "data" / "prepared_files.json").read_text()
)
KINDS = {"fixed", "manifest", "team_part", "hist", "live", "live_while_unsettled"}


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
