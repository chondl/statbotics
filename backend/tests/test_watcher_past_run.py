"""Past-season runs and the watcher's install of their results (the watcher-in-production
design, "Past-season runs write only their own keys"; its details, "Past-season runs",
"Window close from 2027's on"; the plan, interface 6).

The slice's season, 2026, is the trailing season of 2027: the watcher writes it while its
window is open, then the calendar passes Mon 2026-12-28 00:00 PT and 2026 is a past season
whose run recomputes it from TBA (the stand-in, answering as at the recorded moment
throughout). What these show that no faster test can: the run's real reader, rating code
and renderers, the real index, copy and row store protocol agree with each other and with
the tick's own window close of the same answers.
"""

import json
import zlib
from datetime import datetime, timedelta, timezone

from src import failures
from src.google import site_store
from src.google.publish import historical_key
from src.google.year_path import year_from_path
from src.watcher import nightly, past_run, seed_copy, server, store, sweep
from src.watcher.config import GRANT_NONE, Settings
from tests.watcher_harness import SEASON, Slice

CURR = SEASON + 1
DECEMBER = datetime(2026, 12, 20, 18, 0, tzinfo=timezone.utc)
CLOSED = datetime(2026, 12, 28, 12, 0, tzinfo=timezone.utc)  # 04:00 PT, after window close


def _december(monkeypatch, tmp_path, row_store):
    """The watcher through a cycle in December (2026 trailing, 2027 with no event yet),
    then the calendar past window close; the watcher, the slice."""
    from src.data import trailing

    monkeypatch.setattr(trailing, "trailing_window_open", lambda now=None: trailing._window_open_at(trailing._now(now)))
    sl = Slice(monkeypatch, tmp_path, row_store, season=CURR)
    start, _ = sl.day_window()
    recorded = start + timedelta(hours=3)
    sl.at(DECEMBER)
    sl.shift_by = DECEMBER - recorded
    for path in (f"events/{CURR}", f"districts/{CURR}"):
        sl.stand_in.posted[path] = b"[]"
    w = sl.watcher()
    with sl.running(w):
        w.rebuild()
        w.cycle()
        w.drain()
    sl.shift_by += CLOSED - sl.now
    sl.at(CLOSED)
    return sl, w


def _media(path, etag):
    """TBA's avatars for the run's icons: the recording holds none, so every path is a 404."""
    return False, None


def _run(year=SEASON, serial=1, close=False):
    with failures.run(past_run.SOURCE, long=True, season=year):
        return past_run.run(year, serial, close, store, icons_fetch=_media)


def _index():
    return json.loads(zlib.decompress(site_store.read_index()))


def _season_entries(index, year):
    return sorted(k for k in index["blobs"] if year_from_path(k) == year and not k.startswith("parquet/"))


def _private(prefixes):
    return {k: v for k, v in site_store.PRIVATE_FAKE.objects.items() if k.startswith(prefixes)}


def test_writes_only_its_own_keys(monkeypatch, tmp_path, row_store):
    """A run changes no key a reader of production uses: the past copy, the index header,
    the tables the watcher reads and the index stay byte for byte; what it adds to the site
    bucket is its season's files under an epoch no index names, and its season's fixed-name
    files; in the private bucket, only its own prefix."""
    sl, w = _december(monkeypatch, tmp_path, row_store)
    read = ("watcher/parquet/", seed_copy.INDEX_HEADER_KEY, seed_copy.RECORDS_PREFIX, seed_copy.TEAM_EVENT_TEAMS_KEY)
    private_before = dict(site_store.PRIVATE_FAKE.objects)
    site_before = dict(site_store.FAKE.objects)
    index_before = site_store.read_index()
    result = _run()
    assert _private(read) == {k: v for k, v in private_before.items() if k.startswith(read)}
    added = {k for k, v in site_store.PRIVATE_FAKE.objects.items() if private_before.get(k) != v}
    added -= {failures._key(past_run.SOURCE)}  # the run's own failure record
    # The icons' state, as the nightly pass keeps it (`nightly.icons`).
    icon_state = {nightly.avatars_key(SEASON), nightly.LAST_FULL_KEY}
    assert icon_state <= added
    added -= icon_state
    assert added and all(k.startswith(past_run.prefix(SEASON, 1)) for k in added)
    assert site_store.read_index() == index_before
    changed = {k for k, v in site_store.FAKE.objects.items() if site_before.get(k) != v}
    hist = f"{historical_key(result['epoch'], '')}"
    fixed = (f"records/{SEASON}/", f"event_places/{SEASON}", f"team_to_events/{SEASON}",
             f"icons/{SEASON}/", f"icon_sheets/{SEASON}/")
    assert changed and all(k.startswith(hist) or k.startswith(fixed) for k in changed)
    # The season's icon files and sheets, as the reprocess job writes them (a full fetch).
    from src.google.team_parts import TEAM_PART_STARTS

    for start in TEAM_PART_STARTS:
        assert f"icons/{SEASON}/{start}.bin" in changed and f"icon_sheets/{SEASON}/{start}.bin" in changed
    assert str(SEASON) not in _index()["hist_epochs"] or _index()["hist_epochs"][str(SEASON)] != result["epoch"]


def test_a_run_over_a_recorded_season_leaves_out_its_icons(monkeypatch, tmp_path, row_store, capsys):
    """Over the rehearsal's stand-in (`nightly.recorded_match_day`) a run asks no avatar: no
    recording holds team media (a past season's is made from the TBA cache archive, which
    keeps only the ingest's paths), so the icons are left out as the nightly pass leaves them
    out there, named on the run's line, and the run reaches its result."""
    sl, w = _december(monkeypatch, tmp_path, row_store)

    def asked(*a, **k):
        raise AssertionError("the icons asked TBA for avatars over a recorded season")

    monkeypatch.setattr(nightly, "recorded_match_day", lambda: True)
    monkeypatch.setattr(nightly, "icons", asked)
    result = _run()
    assert result["year"] == SEASON
    assert f"PAST RUN {SEASON} left_out=icons (TBA is a recording)" in capsys.readouterr().out
    assert not [k for k in site_store.FAKE.objects if k.startswith(f"icons/{SEASON}/")]


def test_changed_season_named_after_install(monkeypatch, tmp_path, row_store):
    """A changed season's run writes its files under the new epoch; once the watcher installs
    the result, its next index write names the epoch, holds none of the season's entries,
    and every file of the season resolves under the epoch; the index header and the copy
    carry it."""
    sl, w = _december(monkeypatch, tmp_path, row_store)
    assert _season_entries(_index(), SEASON)  # the trailing season's files, still named
    first = _run()  # never published under its epoch: filled there
    with sl.running(w):
        w.past_result(first)
        w.cycle()
        w.drain()
    assert _season_entries(_index(), SEASON) == []
    assert SEASON in w.past.by_year and w.past_waiting == []

    # A correction at TBA since: the season changed.
    path = "event/2026arli/matches"
    matches = json.loads(w.answers.held[path].raw)
    scored = next(m for m in matches if (m["alliances"]["red"]["score"] or -1) >= 0)
    scored["alliances"]["red"]["score"] += 1
    sl.stand_in.posted[path] = json.dumps(matches).encode()
    second = _run(serial=2)
    epoch = second["epoch"]
    assert epoch == first["epoch"] + 1
    assert max(_index()["hist_epoch"], int(_index()["hist_epochs"].get(str(SEASON), 0))) == first["epoch"]
    with sl.running(w):
        w.past_result(second)
        w.cycle()
        w.drain()
    index = _index()
    assert _season_entries(index, SEASON) == []
    assert index["hist_epochs"][str(SEASON)] == epoch
    header = json.loads(store.read(seed_copy.INDEX_HEADER_KEY).body)
    assert header["hist_epochs"][str(SEASON)] == epoch and w.past.index_header == header
    for p in (f"events/{SEASON}", f"season_figures/{SEASON}", "event/2026arli"):
        assert site_store.mirror_get(historical_key(epoch, p)) is not None, p


def test_a_failed_forced_index_write_is_handed_over_again_without_a_render():
    """An install's forced index batch (the index written though no file changed, then the
    window close's fixed-name files) that fails is taken again by the next cycle whether or
    not it renders, and only once while it is in flight; no render carries it."""
    from src.google import storage
    from src.watcher import files as files_mod
    from src.watcher.grant import Alone
    from src.watcher.uploads import Uploads
    from src.watcher.writers import SEASON as SEASON_BATCH, Batch

    from tests.watcher_fakes import TEST_HEADER

    f = files_mod.Files(store, Alone(), None, Uploads(1, separate=False))
    f.header = dict(TEST_HEADER)
    items = f.index_batch({"team_to_events/2026": b"t"})
    batch = Batch(SEASON_BATCH, 1, items)
    with failures.run("watcher", long=True):
        f._settle(batch, set(), set(items), {})  # the write failed
    assert f.changed(storage.Rendered(None)) == {}  # a render does not carry it
    assert f.unwritten_index() == items
    assert f.unwritten_index() == {}  # in flight: not taken twice
    with failures.run("watcher", long=True):
        f._settle(batch, set(), set(items), {})  # failed again: kept for the next cycle
        assert f.unwritten_index() == items
        f._settle(batch, set(items), set(), {})  # written
    assert f.unwritten_index() == {}


def test_unchanged_season_writes_nothing(monkeypatch, tmp_path, row_store):
    """A second run of a season whose answers did not change writes nothing to the site
    bucket, and its result, installed, moves no epoch."""
    sl, w = _december(monkeypatch, tmp_path, row_store)
    first = _run()
    with sl.running(w):
        w.past_result(first)
        w.cycle()
        w.drain()
    site_before = dict(site_store.FAKE.objects)
    second = _run(serial=2)
    assert second["epoch"] == first["epoch"]
    assert site_store.FAKE.objects == site_before
    hist_epochs = _index()["hist_epochs"]
    with sl.running(w):
        w.past_result(second)
        w.cycle()
        w.drain()
    assert _index()["hist_epochs"] == hist_epochs


def test_nightly_check_equal_around_past_run(monkeypatch, tmp_path, row_store, failures_seen):
    """The nightly check reads the copy the running watcher rendered from: after a run and
    before its install (the copy unchanged), and after the install (the copy renewed and the
    watcher rendered from it), it finds the watcher equal. (The season is first retired by
    its window close's run, so the check and the watcher compute the same live seasons.)"""
    sl, w = _december(monkeypatch, tmp_path, row_store)
    with sl.running(w):
        w.past_result(_run(close=True))
        w.cycle()
        w.drain()
    path = "event/2026arli/matches"
    matches = json.loads(w.answers.held[path].raw)
    scored = next(m for m in matches if (m["alliances"]["red"]["score"] or -1) >= 0)
    scored["alliances"]["red"]["score"] += 1  # corrected at TBA since: the season changes
    sl.stand_in.posted[path] = json.dumps(matches).encode()

    def check():
        with sl.running(w):
            w.cycle()
            w.drain()
            assert w.freeze()
        with failures.run("watcher-nightly", long=True):
            result, *_ = nightly.check(store, w.years(), CURR)
        assert result.differs == []

    check()
    result = _run(serial=2)
    assert result["epoch"] > past_run.epoch_of(w.past.index_header, SEASON)
    check()
    w.past_result(result)
    check()
    assert not [f for f in failures_seen if f[2] == "watcher-differs"]


def _teams_rows(row_store):
    return dict(row_store.stores["main"].rows.get("teams", {}))


def _season_rows(row_store, year=SEASON):
    held = row_store.stores["main"].rows
    return {(t, k): r["h"] for t, rows in held.items() for k, r in rows.items() if r["cols"].get("year") == year}


def test_a_watcher_started_after_the_close_keeps_the_retiring_season(monkeypatch, tmp_path, row_store):
    """A watcher started between a trailing window's close and the install of its result (a
    day without play, a deploy, a restart: never the watcher that held the season) holds what
    a running watcher holds: the retiring season stays computed, its rows and the teams' rows
    stay in the row store and its files stay named, until the install."""
    sl, w = _december(monkeypatch, tmp_path, row_store)
    teams_before, season_before = _teams_rows(row_store), _season_rows(row_store)
    entries_before = _season_entries(_index(), SEASON)
    assert teams_before and season_before and entries_before
    fresh = sl.watcher()
    with sl.running(fresh):
        fresh.rebuild()
        assert SEASON in fresh.years()
        fresh.cycle()
        fresh.drain()
    # The season is computed afresh, as the close's run computes it (on the slice, whose
    # events were mid-play on the recorded day, a past season drops its unplayed events):
    # every team of the season keeps its row and its team year, and every file stays named.
    objs = fresh.objs[SEASON]
    season_teams = {str(te.team) for te in objs[3].values()}
    assert season_teams and season_teams <= set(_teams_rows(row_store))
    held = _season_rows(row_store)
    assert {("team_years", ty.pk()) for ty in objs[1].values()} <= set(held)
    assert {("events", k) for k in objs[2]} <= set(held)
    assert _season_entries(_index(), SEASON) == entries_before
    assert _index()["trailing_year"] == SEASON  # retired only in the index write of the install


def test_records_read_again_with_two_live_seasons_are_written_over_their_own_versions(
    monkeypatch, tmp_path, row_store, failures_seen
):
    """With two live seasons (the trailing season in its window, or after its close until the
    install), reading the records again (a resynchronisation, a right given again, a past
    season's rows) keeps the version held of every other season's records: the next write of
    the trailing season's records is made over it, never refused as another writer's."""
    sl, w = _december(monkeypatch, tmp_path, row_store)
    sl.shift_by -= CLOSED - DECEMBER
    sl.at(DECEMBER)
    path = "event/2026arli/matches"
    matches = json.loads(w.answers.held[path].raw)
    scored = next(m for m in matches if (m["alliances"]["red"]["score"] or -1) >= 0)
    scored["alliances"]["red"]["score"] += 1
    sl.stand_in.posted[path] = json.dumps(matches).encode()
    before = _season_rows(row_store)
    with sl.running(w):
        w.resync()
        w.changed_paths({path: "0" * 64})
        w.cycle()
        w.drain()
    assert not [f for f in failures_seen if f[2] == "watcher-lease-lost"]
    assert not w.lost() and _season_rows(row_store) != before


def _finished(w):
    return [(r["year"], r["serial"]) for r in w.past_report()["finished"]]


def test_a_result_handed_to_a_fresh_watcher_is_installed_whole_and_reported(monkeypatch, tmp_path, row_store):
    """The grant keeps a result until a watcher reports it finished and hands it to every new
    watcher (a watcher that ended with it waiting, a restart, a deploy): a fresh watcher given
    the window close's result installs it whole (the season's entries leave the index, the
    copy holds it, its rows are the run's) and reports it finished only once all of that is
    written; until then it does not stop by itself."""
    sl, w = _december(monkeypatch, tmp_path, row_store)
    result = _run(close=True)
    with sl.running(w):
        assert w.past_result(result) is None  # taken; the process then ends before its install
    fresh = sl.watcher(s=Settings(grant=GRANT_NONE))
    with sl.running(fresh):
        fresh.rebuild()
        fresh.ready_seen()
        assert fresh.past_result(result) is None
        assert not fresh.done(False)  # a result waits
        fresh.cycle()
        # Installed in the private bucket, its writes not yet all done: no freeze meanwhile.
        assert server.answer(fresh, server.Calls(), "POST", "/freeze", b'{"night": "2026-12-28"}')[0] == 409
        fresh.drain()
        assert not fresh.installing()
        assert _season_entries(_index(), SEASON) == [] and _index()["trailing_year"] is None
        assert SEASON in fresh.past.by_year and SEASON not in fresh.years()
        assert not fresh.done(False)  # finished, not yet reported to the grant
        assert _finished(fresh) == [(SEASON, 1)]
        assert _finished(fresh) == [(SEASON, 1)]  # again, until the grant lets it go
        fresh.cycle()
        fresh.drain()
        assert fresh.done(False)
    assert _season_rows(row_store)


def test_a_result_whose_rows_failed_is_not_finished_until_they_are_sent(monkeypatch, tmp_path, row_store):
    """An install whose row send the row store refused is sent again at the next cycle; the
    result is reported finished only once its rows are in."""
    from src.row_store import send
    from src.row_store.client import PublishStepFailed

    sl, w = _december(monkeypatch, tmp_path, row_store)
    result = _run(close=True)
    real = send.send_plan
    refused = []

    def once(year, *a, **kw):
        if year == SEASON and not refused:
            refused.append(year)
            raise PublishStepFailed("the row store did not answer")
        return real(year, *a, **kw)

    monkeypatch.setattr(send, "send_plan", once)
    with sl.running(w):
        w.ready_seen()
        w.past_result(result)
        w.cycle()
        w.drain()
        assert refused and w.installing() and _finished(w) == []
        w.cycle()
        w.drain()
        assert not w.installing() and _finished(w) == [(SEASON, 1)]


def test_a_runs_season_paths_stored_and_a_result_that_cannot_be_installed_refused(monkeypatch, tmp_path, row_store):
    """A result whose run's objects are not all there is refused when handed over (the grant
    keeps it and records ``past-refused``), never taken and then lost."""
    from src.google import site_store
    from src.watcher import server

    from src.tba.cache import archive_for

    sl, w = _december(monkeypatch, tmp_path, row_store)
    result = _run()
    # (M3) The run stores only its season's own paths for the recheck, as the tick's cache
    # keeps a season's archive: TBA's team list, which changes all year, never queues it.
    stored = json.loads(store.read(past_run.prefix(SEASON, 1) + "answers.json").body)["paths"]
    assert stored and all(archive_for(p) == str(SEASON) for p in stored)
    del site_store.PRIVATE_FAKE.objects[past_run.prefix(SEASON, 1) + "answers.json"]
    status, body = server.answer(w, server.Calls(), "POST", "/past", json.dumps(result).encode())
    assert status == 409 and "answers.json" in body["detail"]
    assert w.past_waiting == []


def test_rows_only_sends_whole_season(monkeypatch, tmp_path, row_store):
    """A run's install sends the season's rows from its tables; a ``--rows-only`` result
    then brings the row store to those tables whatever it holds: a row it lost is sent again
    and a row the season does not hold is deleted."""
    sl, w = _december(monkeypatch, tmp_path, row_store)
    with sl.running(w):
        w.past_result(_run())
        w.cycle()
        w.drain()
    held = row_store.stores["main"].rows
    season = {(t, k): r["h"] for t, rows in held.items() for k, r in rows.items() if r["cols"].get("year") == SEASON}
    assert {t for t, _ in season} >= {"year", "events", "team_years", "team_events", "matches"}
    (lost_table, lost_key) = sorted(k for k in season if k[0] == "matches")[0]
    stray = dict(held[lost_table].pop(lost_key))
    held[lost_table][f"{SEASON}stray_qm1"] = stray
    result = past_run.rows_only(SEASON, 3, store)
    assert result["rows"] == "whole" and result["close"] is False
    with sl.running(w):
        w.past_result(result)
        w.cycle()
        w.drain()
    after = {(t, k): r["h"] for t, rows in held.items() for k, r in rows.items() if r["cols"].get("year") == SEASON}
    assert after == season


def test_close_equals_tick_window_close(monkeypatch, tmp_path, row_store):
    """Window close by a past-season run with ``close`` equals the tick's window close of the
    same answers: the season's files under its epoch, file for file; its fixed-name files;
    and the index (no entry of the season, no trailing season, the same epochs)."""
    from src.data import main as data_main

    sl, w = _december(monkeypatch, tmp_path, row_store)
    # The tick's side: its full trailing and current cycles in December, then its window
    # close past Dec 28, into its own buckets.
    sl.at(DECEMBER)
    sl.shift_by -= CLOSED - DECEMBER
    sl.tick_publish(w.answers, w.past)
    sl.shift_by += CLOSED - DECEMBER
    sl.at(CLOSED)
    watcher_mirror = site_store.FAKE
    site_store.FAKE = sl.tick_mirror
    try:
        with failures.run("cycle-trailing", long=True):
            assert data_main._close_trailing_year_held()["status"] == "closed"
        tick_index = _index()
    finally:
        site_store.FAKE = watcher_mirror

    result = _run(close=True)
    with sl.running(w):
        w.past_result(result)
        w.cycle()
        w.drain()
    index = _index()
    for key in ("hist_epoch", "hist_epochs", "trailing_year", "trailing_windows"):
        assert index[key] == tick_index[key], key
    assert _season_entries(index, SEASON) == _season_entries(tick_index, SEASON) == []
    epoch = max(index["hist_epoch"], int(index["hist_epochs"].get(str(SEASON), 0)))
    prefix = historical_key(epoch, "")
    mine = {k: v for k, v in site_store.FAKE.objects.items() if k.startswith(prefix) and f"{SEASON}" in k}
    theirs = {k: v for k, v in sl.tick_mirror.objects.items() if k.startswith(prefix) and f"{SEASON}" in k}
    assert len(mine) >= 20 and sorted(mine) == sorted(theirs)
    assert any("/event/" in k for k in mine) and any("/team/" in k for k in mine)
    assert [k for k in mine if mine[k] != theirs[k]] == []
    fixed = (f"records/{SEASON}/", f"team_to_events/{SEASON}", f"event_places/{SEASON}")
    mine_fixed = {k: v for k, v in site_store.FAKE.objects.items() if k.startswith(fixed)}
    theirs_fixed = {k: v for k, v in sl.tick_mirror.objects.items() if k.startswith(fixed)}
    assert mine_fixed and mine_fixed == theirs_fixed
