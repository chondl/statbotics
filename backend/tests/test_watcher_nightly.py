"""The nightly pass (the design, "The nightly pass"; the details, "The nightly pass"): on
the answers the watcher froze, a result the watcher computed or published wrongly is
``watcher-differs`` and the watcher's resynchronisation repairs it; answers that changed
at TBA since are handed over as a change, with no failure."""

import json
from datetime import datetime, timedelta, timezone

import pytest

import src.constants as constants
import src.tba.main as tba_main
from src import failures
from src.watcher import grant as grant_mod
from src.watcher import nightly
from tests.watcher_harness import SEASON, Slice, differences


def test_same_inputs_difference_recorded_and_repaired(monkeypatch, tmp_path, row_store, failures_seen):
    sl = Slice(monkeypatch, tmp_path, row_store)
    start, _ = sl.day_window()
    sl.at(start + timedelta(hours=3))
    w = sl.watcher()
    compute = w._compute

    def wrong(year, answers, teams, seed):
        teams, objs = compute(year, answers, teams, seed)
        match = objs[4]["2026arli_qm1"]
        match.red_score = (match.red_score or 0) + 7  # a result computed wrongly
        return teams, objs

    with sl.running(w):
        w._compute = wrong
        w.rebuild()
        w.cycle()
        w.drain()
        w.freeze()
    with failures.run("watcher-nightly", long=True):
        result, _, _, _ = nightly.check(w.store, [SEASON], SEASON)
    assert f"row_store/matches/{SEASON}" in result.differs and "event/2026arli" in result.differs
    differs = {f[3] for f in failures_seen if f[:3] == ("watcher-nightly", "fail", "watcher-differs")}
    assert {f"row_store/matches/{SEASON}", "event/2026arli"} <= differs
    # The grant asks the watcher to resynchronise: it reads the records again and writes
    # every difference between its newest state and what was published.
    w._compute = compute
    with sl.running(w):
        w.resync()
        w.cycle()
        w.drain()
    mine_rows, mine_files = sl.published()
    theirs_rows, theirs_files = sl.tick_publish(w.answers, w.past)
    assert differences(mine_rows, theirs_rows) == [] and differences(mine_files, theirs_files) == []


def test_a_night_with_no_watcher_finds_the_last_watcher_equal(monkeypatch, tmp_path, row_store, failures_seen):
    """On a night with no watcher running (every night from the writer switch to the first
    watch day: the grant asks no freeze), the pass compares what the last watcher froze when
    it stopped, after its last writes, and finds it equal; every job of the pass runs. The
    watcher is stopped through its loop, as a watcher started for a change stops."""
    from src.watcher import __main__ as main_mod
    from src.watcher import store, sweep
    from src.watcher.server import Calls

    sl = Slice(monkeypatch, tmp_path, row_store)
    start, _ = sl.day_window()
    sl.at(start + timedelta(hours=3))
    w = sl.watcher()
    main_mod.loop(w, Calls(), w.s, lambda seconds: w.stop())
    sl.move(12 * 3600)
    monkeypatch.setattr(nightly, "_media", lambda path, etag: (False, None))
    reports = []
    result = nightly.run_pass(store, SEASON, sl.now, post=lambda p, b: (reports.append(p), (200, {}))[1])
    assert result.differs == []
    assert not [f for f in failures_seen if f[2] == "watcher-differs"]
    assert store.read(nightly.index_dated_key(sl.now.date().isoformat())) is not None
    assert store.read(sweep.CURSOR_KEY) is not None  # the recheck ran


def test_computed_right_never_written_is_found(monkeypatch, tmp_path, row_store, failures_seen):
    """A file the watcher computed right whose writes all failed differs from what is
    published (the site bucket), though its frozen digest is the nightly pass's own; a file
    the season no longer renders (an event TBA dropped, still named, as the tick's publish
    keeps it) is no difference."""
    from src.google import site_store

    sl = Slice(monkeypatch, tmp_path, row_store)
    start, _ = sl.day_window()
    sl.at(start + timedelta(hours=3))
    w = sl.watcher()
    put = site_store.mirror_put

    def refusing(key, data, cache_control):
        if key.startswith("v2/event/2026arli."):
            raise site_store.MirrorWriteError(f"R2 put {key} failed")
        put(key, data, cache_control)

    monkeypatch.setattr(site_store, "mirror_put", refusing)
    with sl.running(w):
        w.rebuild()
        w.cycle()
        w.drain()
        w.files.planned["event/2026gone"] = "0" * 12  # handed over once, no longer rendered
        w.freeze()
    with failures.run("watcher-nightly", long=True):
        result, _, _, _ = nightly.check(w.store, [SEASON], SEASON)
    # The failed event file held back its season's season figures file and event files from
    # the index (Choice 3: they are named together or not at all), so all of them differ.
    held = sorted(
        p for p in w.files.planned
        if (p.startswith("event/2026") or p == "season_figures/2026") and p != "event/2026gone"
    )
    assert "event/2026arli" in held and len(held) > 2
    assert result.differs == held


def test_team_list_change_found_at_night_reaches_the_cycle(monkeypatch, tmp_path, row_store, failures_seen):
    """The team fields the tick's full cycle publishes: each cycle runs ``post_process``
    and the prune over every season's team years (career figures, normalised EPA), and
    TBA's team list, which no cycle asks, is asked by the nightly pass; a change there is
    handed to the watcher, whose next cycle publishes it, equal to the tick's."""
    import json

    sl = Slice(monkeypatch, tmp_path, row_store)
    start, _ = sl.day_window()
    sl.at(start + timedelta(hours=3))
    w = sl.watcher()
    with sl.running(w):
        w.rebuild()
        w.cycle()
        w.drain()
        w.freeze()
    assert any(t.norm_epa is not None for t in w.teams)  # post_process, from 2025's team years
    page = json.loads(w.answers.held["teams/0"].raw)
    page[0] = {**page[0], "nickname": "Renamed at TBA"}
    sl.stand_in.posted["teams/0"] = json.dumps(page).encode()
    with failures.run("watcher-nightly", long=True):
        frozen = nightly.held_answers([nightly.read_frozen(w.store, SEASON)])
        changed = nightly.new_answers(frozen, [SEASON], int(sl.now.timestamp() * 1000))
    assert "teams/0" in changed
    with sl.running(w):
        w.changed_paths(changed)
        w.cycle()
        w.drain()
    renamed = [t for t in w.teams if t.name == "Renamed at TBA"]
    assert renamed
    mine_rows, mine_files = sl.published()
    theirs_rows, theirs_files = sl.tick_publish(w.answers, w.past)
    assert differences(mine_rows, theirs_rows) == [] and differences(mine_files, theirs_files) == []
    assert not [f for f in failures_seen if f[1] == "fail" and f[2] != "watcher-behind"]


def test_new_answers_handed_over_without_failure(monkeypatch, tmp_path, row_store, failures_seen):
    sl = Slice(monkeypatch, tmp_path, row_store)
    start, _ = sl.day_window()
    sl.at(start + timedelta(hours=3))
    w = sl.watcher()
    with sl.running(w):
        w.rebuild()
        w.cycle()
        w.drain()
        w.freeze()
    sl.move(1800)  # TBA has scored more matches since the freeze
    with failures.run("watcher-nightly", long=True):
        result, computed, teams, answers = nightly.check(w.store, [SEASON], SEASON)
        result.changed = nightly.new_answers(answers, [SEASON], int(sl.now.timestamp() * 1000))
        written = nightly.tables(w.store, computed, teams)
    assert result.differs == []
    assert "event/2026arli/matches" in result.changed
    assert all(p.startswith(("event/", "events/")) for p in result.changed)
    assert not [f for f in failures_seen if f[1] == "fail"]
    assert f"watcher/parquet/{SEASON}/matches.parquet" in written
    sent = []
    grant_mod.report_nightly(result.differs, result.changed, post=lambda path, body: (sent.append((path, body)), (200, {}))[1])
    assert sent == [("/changed", {"paths": result.changed})]


# --- the nightly pass's additions (the watcher-in-production plan, unit 5) ----------------
#
# The recheck of one past season (src/watcher/sweep.py), the live seasons' icons, the health
# checks, the dated frozen answers and the dated index copy. Each is driven alone over the
# suite's in-memory buckets with TBA given as a function, so none needs the slice; the
# order of the whole pass is held by `test_pass_runs_every_part_in_order`.

NIGHT = "2026-12-31"
NOW = datetime(2026, 12, 31, 10, 0, tzinfo=timezone.utc)


def _seed_answers(year, paths):
    """``watcher/past/{year}/answers.json`` as the adoption writes it: path -> (ETag, the
    digest of the answer's data)."""
    from src.watcher import store, sweep

    body = sweep.answers_body(year, {p: (etag, sweep.answer_digest(data)) for p, (etag, data) in paths.items()})
    store.write(sweep.answers_key(year), body, None)


def _seed_cursor(year):
    from src.watcher import store, sweep

    store.write(sweep.CURSOR_KEY, json.dumps({"schema": 1, "year": year}).encode(), None)


class SerialTBA:
    """TBA as the recheck asks it (``answers.get``'s shape): ``answers[path]`` is ``"304"``,
    ``"404"``, an exception to raise or the data of a 200. Records each ask and the most
    asks ever in flight at once."""

    def __init__(self, answers):
        self.answers = answers
        self.asked = []
        self.in_flight = 0
        self.most_in_flight = 0

    def __call__(self, path, etag):
        self.in_flight += 1
        self.most_in_flight = max(self.most_in_flight, self.in_flight)
        try:
            self.asked.append((path, etag))
            got = self.answers[path]
            if isinstance(got, Exception):
                raise got
            if got == "304":
                return True, etag, None
            if got == "404":
                return False, None, None
            raw = json.dumps(got).encode()
            return got, '"new"', raw
        finally:
            self.in_flight -= 1


def _requests():
    from src.watcher import store, sweep

    got = store.read(sweep.REQUESTS_KEY)
    return None if got is None else sweep.parse_requests(got.body)["requests"]


def test_sweep_one_season_serial(failures_seen):
    """One past season a night, its stored paths asked one at a time with their ETags; a 304
    and a 200 whose data is the stored answer's change nothing, queue nothing and move the
    cursor to the next past season (2021 passed over)."""
    from src.watcher import store, sweep

    _seed_cursor(2020)
    _seed_answers(2020, {"events/2020": ('"e1"', [{"key": "2020casj"}]), "event/2020casj/matches": ('"m1"', [1, 2])})
    _seed_answers(2019, {"events/2019": ('"x"', [])})
    tba = SerialTBA({"events/2020": "304", "event/2020casj/matches": [1, 2]})
    with failures.run("watcher-nightly", long=True):
        visit = sweep.recheck(store, NOW, get=tba)
    assert tba.asked == [("event/2020casj/matches", '"m1"'), ("events/2020", '"e1"')]
    assert tba.most_in_flight == 1
    assert (visit.year, visit.checked, visit.changed, visit.queued) == (2020, 2, [], False)
    assert _requests() is None
    assert sweep.cursor(store) == 2022
    assert not [f for f in failures_seen if f[1] in ("fail", "note")]


def test_changed_season_queued(failures_seen):
    """A 200 whose data differs from the stored answer queues a past-season run of the
    season on the request list, beside what the list already holds; a season with no stored
    answers is queued without asking TBA; a fault is a note naming the season and keeps
    nothing from being asked; a 404 is ``tba-gone`` naming the path."""
    from src.watcher import store, sweep

    held = {"id": "1b4e28ba-2fa1-41d2-883f-0016d3cca427", "kind": "resync", "year": None, "close": False,
            "rows_only": False, "by": "writer-switch", "at": "2026-12-31T09:00:00Z"}
    store.write(sweep.REQUESTS_KEY, json.dumps({"schema": 1, "requests": [held]}).encode(), None)
    _seed_cursor(2019)
    _seed_answers(2019, {"events/2019": ('"e"', []), "event/2019casj/matches": ('"m"', [1]),
                         "event/2019casj/rankings": ('"r"', {})})
    tba = SerialTBA({
        "event/2019casj/matches": [1, 2],
        "event/2019casj/rankings": tba_main.TBAUnavailable("event/2019casj/rankings", 503),
        "events/2019": "404",
    })
    with failures.run("watcher-nightly", long=True):
        visit = sweep.recheck(store, NOW, get=tba)
    assert visit.changed == ["event/2019casj/matches"] and visit.queued
    requests_now = _requests()
    assert requests_now[0] == held
    queued = requests_now[1]
    assert {k: queued[k] for k in ("kind", "year", "close", "rows_only", "by", "at")} == {
        "kind": "past-season", "year": 2019, "close": False, "rows_only": False,
        "by": "watcher-nightly", "at": "2026-12-31T10:00:00Z"}
    # The request is the one the contract's makers say the nightly pass adds.
    import pathlib

    contract = json.loads((pathlib.Path(__file__).parent / "data" / "watcher_requests_contract.json").read_text())
    maker = contract["makers"]["the nightly pass (a past season whose recheck found a change)"]
    assert {k: queued[k] for k in ("kind", "close", "rows_only", "by")} == {
        k: maker[k] for k in ("kind", "close", "rows_only", "by")}
    assert ("watcher-nightly", "note", "tba-unavailable", "2019") in failures_seen
    assert ("watcher-nightly", "fail", "tba-gone", "events/2019") in failures_seen
    assert sweep.cursor(store) == 2020

    # 2020 has no stored answers: queued at once, nothing asked.
    nothing = SerialTBA({})
    with failures.run("watcher-nightly", long=True):
        visit = sweep.recheck(store, NOW, get=nothing)
    assert (visit.year, visit.queued, nothing.asked) == (2020, True, [])
    assert [r["year"] for r in _requests()] == [None, 2019, 2020]


def test_a_season_whose_request_could_not_be_written_is_visited_again(failures_seen):
    """A changed season whose past-season request could not be written (the request list
    refused whole) fails the pass and keeps the cursor on the season: the next night visits it
    again, rather than a round of every past season later."""
    import pytest

    from src.watcher import store, sweep

    store.write(sweep.REQUESTS_KEY, b'{"schema": 1, "requests": "broken"}', None)
    _seed_cursor(2019)
    _seed_answers(2019, {"event/2019casj/matches": ('"m"', [1])})
    with pytest.raises(sweep.BadRequests):
        with failures.run("watcher-nightly", long=True):
            sweep.recheck(store, NOW, get=SerialTBA({"event/2019casj/matches": [1, 2]}))
    assert sweep.cursor(store) == 2019


def test_a_refused_key_ends_the_visit(failures_seen):
    from src.watcher import store, sweep

    _seed_cursor(2019)
    _seed_answers(2019, {"a/2019": ('"a"', 1), "b/2019": ('"b"', 2)})
    tba = SerialTBA({"a/2019": tba_main.TBARejected("a/2019", 401), "b/2019": [9]})
    with failures.run("watcher-nightly", long=True):
        visit = sweep.recheck(store, NOW, get=tba)
    assert tba.asked == [("a/2019", '"a"')] and not visit.queued
    assert ("watcher-nightly", "fail", "tba-rejected", "2019") in failures_seen


def test_the_cursor_passes_over_live_and_cancelled_seasons(monkeypatch):
    from src.watcher import sweep

    monkeypatch.setattr(constants, "CURR_YEAR", 2027)
    assert sweep.normalize(None) == 2002
    assert sweep.normalize(2021) == 2022
    assert sweep.normalize(2027) == 2002
    # 2026 is live (the trailing season) while its window is open.
    monkeypatch.setattr(sweep.trailing, "is_live_year", lambda y: y in (2026, 2027))
    assert sweep.normalize(2026) == 2002
    assert sweep.normalize(2025) == 2025


def test_the_request_list_is_read_by_the_contract_and_refused_whole():
    """The request list's rules, the contract's valid and invalid lists; a list that breaks
    them is refused whole and never written over."""
    import pathlib

    from src.watcher import store, sweep

    contract = json.loads((pathlib.Path(__file__).parent / "data" / "watcher_requests_contract.json").read_text())
    assert sweep.REQUESTS_KEY == contract["key"]
    for valid in contract["valid"]:
        assert sweep.parse_requests(json.dumps(valid).encode()) == valid
    for case in contract["invalid"]:
        raw = case["raw"].encode() if "raw" in case else json.dumps(case["list"]).encode()
        with pytest.raises(sweep.BadRequests):
            sweep.parse_requests(raw)
    broken = json.dumps({"schema": 2, "requests": []}).encode()
    store.write(sweep.REQUESTS_KEY, broken, None)
    with pytest.raises(sweep.BadRequests):
        sweep.queue_past_season(store, 2019, NOW)
    assert store.read(sweep.REQUESTS_KEY).body == broken


def test_a_lost_request_write_is_read_again(monkeypatch):
    """The grant takes the list between the pass's read and its write: the write loses, is
    read again and applied again over the list the grant left."""
    from src.watcher import store, sweep

    store.write(sweep.REQUESTS_KEY, json.dumps({"schema": 1, "requests": []}).encode(), None)
    write = store.write
    raced = []

    def racing(key, body, if_match):
        if key == sweep.REQUESTS_KEY and not raced:
            raced.append(key)
            got = store.read(key)
            write(key, b'{"schema": 1, "requests": []} ', got.etag)  # the grant's write-back
        return write(key, body, if_match)

    monkeypatch.setattr(store, "write", racing)
    sweep.queue_past_season(store, 2019, NOW)
    assert [r["year"] for r in _requests()] == [2019]


def _avatar(colour):
    import base64
    import io

    from PIL import Image

    out = io.BytesIO()
    Image.new("RGBA", (40, 40), colour).save(out, "PNG")
    return base64.b64encode(out.getvalue()).decode()


def _season_objs(year, events_teams, lone=()):
    """A season as the pass computes it, as far as the icons read it: its team years, events
    and team events."""
    from types import SimpleNamespace

    teams = sorted({t for ts in events_teams.values() for t in ts} | set(lone))
    team_years = {f"{t}_{year}": SimpleNamespace(team=t) for t in teams}
    events = {k: SimpleNamespace(key=k) for k in events_teams}
    team_events = {f"{t}_{k}": SimpleNamespace(team=t) for k, ts in events_teams.items() for t in ts}
    return (SimpleNamespace(year=year), team_years, events, team_events, {}, {})


class MediaTBA:
    """TBA's media answers by path; a conditional ask answers 304 when ``unchanged``."""

    def __init__(self, answers):
        self.answers = answers
        self.asked = []
        self.unchanged = False

    def __call__(self, path, etag):
        self.asked.append((path, etag))
        if etag is not None and self.unchanged:
            return True, etag
        return self.answers[path], f'"{path}"'


def test_icons_written(mirror, private, failures_seen):
    """The live seasons' icon files and icon sheets are written to the site bucket in R2,
    their state to the private bucket (``watcher/avatars/``); a night with every answer
    unchanged writes no icon file, sheet or image; a week after the last full fetch every
    answer is asked without its ETag."""
    from src.google import icons as icons_mod
    from src.google.team_parts import TEAM_PART_STARTS
    from src.watcher import store

    media = [{"type": "avatar", "team_keys": ["frc254"], "details": {"base64Image": _avatar((200, 0, 0, 255))}}]
    tba = MediaTBA({"event/2026casj/team_media": media, "team/frc604/media/2026": []})
    computed = {2026: _season_objs(2026, {"2026casj": [254, 1678]}, lone=[604])}
    with failures.run("watcher-nightly", long=True):
        nightly.icons(store, computed, NIGHT, fetch=tba)
    for start in TEAM_PART_STARTS:
        assert f"icons/2026/{start}.bin" in mirror.objects
        assert f"icon_sheets/2026/{start}.bin" in mirror.objects
    files = icons_mod.read_icon_files(2026)
    assert set(files) == {"254"}
    images = [k for k in mirror.objects if k.endswith(".webp")]
    assert len(images) == len(TEAM_PART_STARTS)
    assert "watcher/avatars/2026" in private.objects and "watcher/avatars/last_full" in private.objects
    assert sorted(p for p, _ in tba.asked) == ["event/2026casj/team_media", "team/frc604/media/2026"]
    assert all(etag is None for _, etag in tba.asked)

    puts = len(mirror.puts)
    tba.asked.clear()
    tba.unchanged = True
    with failures.run("watcher-nightly", long=True):
        nightly.icons(store, computed, "2027-01-01", fetch=tba)
    assert len(mirror.puts) == puts
    assert dict(tba.asked)["event/2026casj/team_media"] == '"event/2026casj/team_media"'

    tba.asked.clear()
    with failures.run("watcher-nightly", long=True):
        nightly.icons(store, computed, "2027-01-07", fetch=tba)
    assert all(etag is None for _, etag in tba.asked)
    assert not [f for f in failures_seen if f[1] == "fail"]


def test_a_past_season_run_and_a_pass_at_once_keep_each_others_full_fetch(mirror, private, failures_seen):
    """A past-season run and a nightly pass write ``watcher/avatars/last_full`` at once (the
    design lets them overlap): each records its own season's full fetch over the other's,
    and neither fails after its work."""
    import zlib

    import orjson

    from src.watcher import store

    tba = MediaTBA({"event/2026casj/team_media": [], "team/frc604/media/2026": [], "event/2019casj/team_media": []})
    real_write = nightly._write_state
    done = []

    def other_writer_first(st, key, data, etag):
        if key == nightly.LAST_FULL_KEY and not done:
            done.append(key)  # the run of 2019 records its full fetch meanwhile
            got = st.read(key)
            st.write(key, zlib.compress(orjson.dumps({"2019": "2026-12-30"})), None if got is None else got.etag)
        return real_write(st, key, data, etag)

    nightly._write_state = other_writer_first
    try:
        with failures.run("watcher-nightly", long=True):
            nightly.icons(store, {2026: _season_objs(2026, {"2026casj": [254]}, lone=[604])}, NIGHT, fetch=tba)
    finally:
        nightly._write_state = real_write
    last = orjson.loads(zlib.decompress(private.objects[nightly.LAST_FULL_KEY]))
    assert last == {"2019": "2026-12-30", "2026": NIGHT}


def test_an_unnamed_sheet_image_goes_after_its_grace(mirror, private):
    """The icon update's deletion of sheet images no index names moves with it: in R2, once
    the image and the index that replaced it are 48 hours old; the image the index names
    stays."""
    from datetime import timedelta as td

    from src.watcher import store

    tba = MediaTBA({"event/2026casj/team_media": []})
    computed = {2026: _season_objs(2026, {"2026casj": [254]})}
    with failures.run("watcher-nightly", long=True):
        nightly.icons(store, computed, NIGHT, fetch=tba)
    named = [k for k in mirror.objects if k.startswith("icon_sheets/2026/0.") and k.endswith(".webp")]
    old = datetime.now(timezone.utc) - td(days=3)
    stale = "icon_sheets/2026/0.aaaaaaaaaaaa.webp"
    mirror.objects[stale] = b"old image"
    mirror.created[stale] = old
    mirror.created["icon_sheets/2026/0.bin"] = old
    tba.unchanged = True
    with failures.run("watcher-nightly", long=True):
        nightly.icons(store, computed, "2027-01-01", fetch=tba)
    assert stale not in mirror.objects
    assert all(k in mirror.objects for k in named)


def test_health_checks_recorded(failures_seen):
    """The health checks run over each live season the pass computed, recorded in its own
    run: a failing check is ``health-check-failed`` naming the season, a noted event
    ``health-check-noted``."""
    from src.data.invariants import InvariantResult

    def failing(objs, year):
        return [InvariantResult("match_order", 2, ["2026casj_qm1", "2026casj_qm2"], ("2026casj",))]

    with failures.run("watcher-nightly", long=True):
        out = nightly.health({2026: _season_objs(2026, {})}, invariants=[failing])
    assert out == {2026: ["match_order"]}
    assert ("watcher-nightly", "fail", "health-check-failed", "2026") in failures_seen
    assert ("watcher-nightly", "note", "health-check-noted", "2026casj") in failures_seen


def test_health_checks_run_every_registered_check(monkeypatch):
    from src.data import invariants

    seen = []
    monkeypatch.setattr(invariants, "all_invariants", lambda: [lambda objs, year: seen.append(year) or []])
    with failures.run("watcher-nightly", long=True):
        nightly.health({2025: _season_objs(2025, {}), 2026: _season_objs(2026, {})})
    assert seen == [2025, 2026]


def _frozen(year, cycle):
    import zstandard

    body = {"year": year, "cycle": cycle, "at_ms": 0, "answers": {}, "rows": {}, "files": {}}
    return zstandard.ZstdCompressor(level=3).compress(json.dumps(body, sort_keys=True).encode())


def test_frozen_answers_dated(private):
    """The frozen answers the check compared are kept under the night's date, byte for byte,
    whatever the watcher froze since; the same night again changes nothing, and a second
    pass of the night with other answers replaces its copy."""
    from src.watcher import store
    from src.watcher.watcher import frozen_key

    store.write(frozen_key(2026), _frozen(2026, 7), None)
    checked = nightly.read_frozen(store, 2026)
    got = store.read(frozen_key(2026))
    store.write(frozen_key(2026), _frozen(2026, 8), got.etag)  # the watcher froze again
    written = nightly.keep_frozen(store, [checked], NIGHT)
    assert written == ["watcher/2026/frozen/2026-12-31.json.zst"]
    assert private.objects[written[0]] == _frozen(2026, 7)
    assert nightly.keep_frozen(store, [checked], NIGHT) == []
    again = nightly.read_frozen(store, 2026)
    assert nightly.keep_frozen(store, [again], NIGHT) == written
    assert private.objects[written[0]] == _frozen(2026, 8)


def test_index_copy_dated(private, monkeypatch):
    """The watcher's manifest object (interface 9: one key, no season) is kept each night as
    ``watcher/index/{date}.json``, for the removal at G1; an absent one is an error."""
    from src.watcher import files as files_mod
    from src.watcher import store

    assert files_mod.manifest_key() == "watcher/manifest.json"
    with pytest.raises(FileNotFoundError):
        nightly.keep_index(store, NIGHT)
    store.write("watcher/manifest.json", b'{"blobs": {}}', None)
    assert nightly.keep_index(store, NIGHT) == "watcher/index/2026-12-31.json"
    assert private.objects["watcher/index/2026-12-31.json"] == b'{"blobs": {}}'
    assert nightly.keep_index(store, NIGHT) is None


def test_pass_runs_every_part_in_order(monkeypatch, failures_seen):
    """The whole pass: the check, the health checks, the dated copies, TBA asked afresh, the
    tables, the report to the grant (so the watcher's repairs never wait on what follows),
    then the icons and the past season's recheck."""
    from src.watcher import store, sweep

    order = []
    computed = {2026: _season_objs(2026, {})}
    frozen = [nightly.Frozen(year=2026, cycle=1, answers={}, rows={}, files={}, raw=b"x")]

    def check(st, years, curr, client=None):
        order.append("check")
        return nightly.Result(differs=["event/2026casj"], frozen=frozen), computed, [], nightly.Answers()

    monkeypatch.setattr(nightly, "check", check)
    monkeypatch.setattr(nightly, "health", lambda c: order.append("health") or {})
    monkeypatch.setattr(nightly, "keep_frozen", lambda st, f, d: order.append(("frozen", d, f is frozen)) or [])
    monkeypatch.setattr(nightly, "keep_index", lambda st, d: order.append(("index", d)))
    monkeypatch.setattr(nightly, "new_answers", lambda a, y, n: order.append("new_answers") or {"events/2026": "s"})
    monkeypatch.setattr(nightly, "tables", lambda st, c, t: order.append("tables") or [])
    monkeypatch.setattr(nightly, "icons", lambda st, c, d: order.append(("icons", d)))
    monkeypatch.setattr(sweep, "recheck", lambda st, now: order.append("recheck") or sweep.Visit(year=2019))
    monkeypatch.setattr(nightly, "live_years", lambda curr, past: [2026])
    monkeypatch.setattr(nightly.Past, "read", classmethod(lambda cls, st: None))
    result = nightly.run_pass(store, 2026, NOW, post=lambda p, b: (order.append(("report", p)), (200, {}))[1])
    assert order == [
        "check", "health", ("frozen", NIGHT, True), ("index", NIGHT), "new_answers", "tables",
        ("report", "/changed"), ("report", "/resync"), ("icons", NIGHT), "recheck",
    ]
    assert result.changed == {"events/2026": "s"}


def test_the_nightly_entry_point_runs_the_whole_pass(monkeypatch):
    """``python -m src.watcher --nightly`` (the grant's nightly container) runs the whole pass
    over the live seasons at the calendar time, not a part of it."""
    from src import clock
    from src.watcher import __main__ as main_mod
    from src.watcher import store

    monkeypatch.setattr(clock, "_wall_s", lambda: NOW.timestamp())
    monkeypatch.setattr(constants, "CURR_YEAR", 2027)
    calls = []
    monkeypatch.setattr(nightly, "run_pass", lambda *a, **kw: calls.append((a, kw)))
    assert main_mod.main(["--nightly"]) == 0
    # The pass reads which seasons are live from the past copy itself (`past.live_years`).
    assert calls == [((store, 2027, NOW), {})]
