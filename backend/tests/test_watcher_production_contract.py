"""The production contract's names that code as built already holds, and the shape of the
parts later units build against (``tests/data/watcher_production_contract.json``, the
``past_runs`` section of ``tests/data/watcher_grant_contract.json``): a key, a setting list or
a line written differently here and in the code fails before any unit builds on it."""

import json
import re
from pathlib import Path

from src import failures, settings, writer_state
from src.watcher import seed_copy

DATA = Path(__file__).parent / "data"
PRODUCTION = json.loads((DATA / "watcher_production_contract.json").read_text())
GRANT = json.loads((DATA / "watcher_grant_contract.json").read_text())
STATE = json.loads((DATA / "writer_state_contract.json").read_text())


def test_keys_already_built_are_the_code_s():
    keys = PRODUCTION["keys"]
    assert seed_copy.INDEX_HEADER_KEY in keys
    assert failures.CALENDAR_KEY in keys
    assert failures.STARTED_KEY in keys
    assert writer_state.KEY in keys


def test_a_past_season_run_s_outcomes_are_the_contract_s():
    """The epoch decision's three outcomes (the tick's rule, `year_epoch.publish_past_year`)
    are the contract's line and table, so a reader of the lines meets no unnamed value."""
    from src.watcher import past_run

    p = PRODUCTION["jobs"]["past_run"]
    named = re.search(r"PAST <year> <serial> ([a-z_|]+) epoch=<e>", p["lines"][0]).group(1).split("|")
    code = [past_run.UNCHANGED, past_run.GAP_FILLED, past_run.ADVANCED]
    assert named == code
    assert sorted(k for k in p["outcomes"] if k != "rule") == sorted(code)


def test_the_production_container_s_settings_are_the_watcher_s_and_never_a_rehearsal_s():
    """What the starter passes every container is exactly what `--check watcher` requires;
    none of the settings that make a process a rehearsal's, or that the grant sets itself."""
    s = PRODUCTION["starter_settings"]
    passed = set(s["container"]) | (set(s["secrets"]) - {"PURGE_TOKEN"}) | {"RELEASE_COMMIT"}
    assert passed == set(settings.REQUIRED_WATCHER)
    assert set(settings.REHEARSAL_SETTINGS) <= set(s["never_passed"])
    assert not set(s["never_passed"]) & set(settings.WATCHER_PASSED)
    assert s["container"]["ROW_STORE_RECORDS"] == "r2"


def test_the_adoption_and_return_job_run_only_from_records_the_switch_can_hold():
    for job in ("adopt", "return"):
        for allowed in PRODUCTION["jobs"][job]["allowed_when"]:
            assert allowed["step"] in STATE["steps"][allowed["writer"]], allowed
    assert PRODUCTION["jobs"]["adopt"]["refused_exit"] == 3


def test_every_ship_log_line_s_example_matches_its_pattern():
    for line in PRODUCTION["ship_log_lines"]["lines"]:
        assert re.fullmatch(line["pattern"], line["example"]), line["format"]


def test_the_past_season_routes_are_consistent():
    p = GRANT["past_runs"]
    instance = re.compile(r"past-(\d{4})-([1-9]\d*)")
    assert p["container_env"]["WATCHER_INSTANCE"] == p["instance"]
    assert p["command"][-1] == instance.fullmatch(p["instance"]).group(1)
    for x in p["run_to_grant"]:
        body = x["body"]
        assert sorted(body) == ["close", "epoch", "rows", "serial", "year"]
        assert body["rows"] in (True, "whole")
        match = instance.fullmatch(x["from"])
        if match is None:
            assert x["status"] == 403
        elif body["year"] in p["live_seasons"]:
            assert x["status"] == 400
        else:
            assert (int(match.group(1)), int(match.group(2))) == (body["year"], body["serial"])
            assert x["status"] == 200
    for x in p["grant_to_container"]:
        assert x["body"] in [y["body"] for y in p["run_to_grant"] if y["status"] == 200]
