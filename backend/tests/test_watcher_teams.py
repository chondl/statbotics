"""The watcher's teams equal the daily team refresh's (the watcher-in-production design,
"Where Google's jobs go": the team refresh moves into the watcher; its details, "Where each
job goes", "Team refresh").

What this shows that no faster test can: when TBA's team list changes after the tick's full
cycle, the tick's team refresh (`data_main._refresh_teams_held`, TBA's team list read again
and every stale field set) and the watcher, handed the changed page as the nightly pass
hands it, publish the same teams file, team files and teams rows, on the slice; so
production loses nothing when the refresh job stops.
"""

import json
from datetime import timedelta

from src import failures
from src.data import main as data_main
from src.google import site_store, storage
from src.google.publish import Manifest
from src.row_store import rows as rs
from src.watcher import files as files_mod, store
from src.watcher.answers import body_sha
from tests.watcher_harness import SEASON, Slice, differences, prepared


def _teams_files(mirror, manifest):
    return {p: d for p, d in prepared(mirror, manifest).items() if p == "teams/all" or p.startswith("team/")}


def test_teams_equal_refresh_teams(monkeypatch, tmp_path, row_store):
    sl = Slice(monkeypatch, tmp_path, row_store)
    start, _ = sl.day_window()
    sl.at(start + timedelta(hours=3))
    w = sl.watcher()
    with sl.running(w):
        w.rebuild()
        w.cycle()
        w.drain()
    sl.tick_publish(w.answers, w.past)

    # TBA's team list changes since: a team's name and city.
    page = next(p for p in sorted(w.answers.held) if p.startswith("teams/") and w.answers.data(p))
    teams_page = json.loads(w.answers.held[page].raw)
    changed = teams_page[0]
    changed["nickname"] = (changed.get("nickname") or "") + " Renamed"
    changed["city"] = "Elsewhere"
    sl.stand_in.posted[page] = json.dumps(teams_page).encode()

    # The tick's team refresh reads it, into the tick's own buckets.
    refreshed = []

    def publish_rows(year, objs, teams, **kwargs):
        refreshed.append((year, objs, teams, kwargs))
        return True

    monkeypatch.setattr(data_main, "publish_rows", publish_rows)
    watcher_mirror = site_store.FAKE
    site_store.FAKE = sl.tick_mirror
    try:
        with failures.run("job-team-refresh", long=True):
            assert data_main._refresh_teams_held()["teams_updated"] >= 1
        manifest = storage.read_manifest()
    finally:
        site_store.FAKE = watcher_mirror
    assert manifest is not None and refreshed
    year, objs, teams, kwargs = refreshed[-1]
    assert kwargs.get("only") == ("teams",)

    # The watcher is handed the changed page, as the nightly pass hands a change.
    w.changed_paths({page: body_sha(sl.stand_in.posted[page])})
    sl.move(30)
    with sl.running(w):
        assert w.cycle()["changes"] >= 1
        w.drain()

    theirs = _teams_files(sl.tick_mirror, manifest)
    mine = _teams_files(site_store.FAKE, Manifest.from_json(store.read(files_mod.manifest_key()).body))
    assert "teams/all" in theirs and f"team/{changed['team_number']}" in theirs
    assert differences(mine, theirs) == []
    expected = {k: r.h for k, r in rs.build_rows(SEASON, objs, teams)["teams"].items()}
    mine_rows = {k: r["h"] for k, r in row_store.stores["main"].rows["teams"].items()}
    assert expected and differences(mine_rows, expected) == []
