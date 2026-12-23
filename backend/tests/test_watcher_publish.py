"""What a cycle hands its writers, in what order, and how the writers write (the
design, "What is written, in what order"; the details, "Writing", "Coalescing",
"Failures", "The purge").

The cycle's own rules are tested in the small world of `tests/watcher_fakes.py`; what
the real sinks write (only changed rows and files, a failed write written again, the
purge list) is tested on the slice (`tests/watcher_harness.py`), since only the real
row store protocol, renderers and index show it.
"""

import threading
from datetime import datetime, timedelta, timezone

from src import failures
from src.google import site_store
from src.watcher.config import GRANT_STARTER, Settings
from src.watcher.grant import Grant
from src.watcher.writers import Batch, Outcome, Writer
from tests import watcher_fakes as wf
from tests.watcher_harness import Slice

T0 = datetime(2026, 3, 21, 18, 0, tzinfo=timezone.utc).timestamp()


def scored(answers, event, n, teams, score, posted=None):
    answers[f"event/{event}/matches"][n - 1] = wf.match(event, n, teams, score, posted)


def submissions(w):
    """Every batch handed to a writer, in the order handed over: (writer, step, keys)."""
    log = []
    for writer in (w.rows_writer, w.files_writer):
        original = writer.submit

        def submit(batch, writer=writer, original=original):
            log.append((writer.name, batch.step, set(batch.items)))
            original(batch)

        writer.submit = submit
    return log


def test_cycle_does_not_wait_for_uploads(monkeypatch):
    clock = wf.Clock(monkeypatch, T0)
    w, tba = wf.world(monkeypatch, wf.two_events())
    w.files.gate = threading.Event()
    with wf.running(w):
        w.rebuild()
        w.cycle()  # returns with every file write still held
        assert w.files.batches == [] and w.files_writer.pending_keys()
        scored(tba.answers, "2026aaa", 1, wf.A_TEAMS, 40)
        clock.move(30)
        w.cycle()  # and the next cycle does not wait either
        assert w.files.batches == []
        w.files.gate.set()
        w.drain()
    assert len(w.files.batches) >= 2 and not w.files_writer.pending_keys()


def test_own_changes_first(monkeypatch):
    """A score's own rows, then its own files, then the season-wide rows, then the
    season-wide files; each writer writes them in that order."""
    clock = wf.Clock(monkeypatch, T0)
    w, tba = wf.world(monkeypatch, wf.two_events())
    with wf.running(w):
        w.rebuild()
        w.cycle()
        w.drain()
        log = submissions(w)
        scored(tba.answers, "2026aaa", 1, wf.A_TEAMS, 40)
        clock.move(30)
        w.cycle()
        w.drain()
    assert [(name, step) for name, step, _ in log] == [
        ("rows", "own"), ("files", "own"), ("rows", "season"), ("files", "season")
    ]
    own_rows, own_files, season_rows, season_files = (keys for _, _, keys in log)
    assert (2026, "matches", "2026aaa_qm1") in own_rows
    assert {(2026, "team_years", f"{t}_2026") for t in wf.A_TEAMS} <= own_rows
    assert {(2026, "team_years", f"{t}_2026") for t in wf.B_TEAMS} <= season_rows
    assert {"event/2026aaa", "team_years/2026"} <= own_files and "event/2026bbb" not in own_files
    assert {f"team/{t}" for t in wf.B_TEAMS} <= season_files
    assert [b.step for b in w.rows.batches[-2:]] == ["own", "season"]


def test_week1_files_first(monkeypatch):
    """A week-1 score changes every row and file: its own rows first, then the files, then
    the season-wide rows."""
    clock = wf.Clock(monkeypatch, T0)
    w, tba = wf.world(monkeypatch, wf.two_events(week_a=1))
    with wf.running(w):
        w.rebuild()
        w.cycle()
        w.drain()
        log = submissions(w)
        scored(tba.answers, "2026aaa", 1, wf.A_TEAMS, 40)
        clock.move(30)
        w.cycle()
        w.drain()
    assert [(name, step) for name, step, _ in log] == [
        ("rows", "own"), ("files", "own"), ("files", "season"), ("rows", "season")
    ]


def test_record_parts_one_per_cycle(monkeypatch):
    """Each cycle writes its own lines of the record of seen and written changes as a new
    part, never rewriting an earlier one, so a cycle's writes do not grow with the day;
    the parts joined in order are the whole record."""
    from src.watcher import journal

    clock = wf.Clock(monkeypatch, T0)
    w, tba = wf.world(monkeypatch, wf.two_events())
    writes = []
    original = w.store.write

    def write(key, body, if_match):
        writes.append((key, body, if_match))
        return original(key, body, if_match)

    w.store.write = write
    with wf.running(w):
        w.rebuild()
        for n in range(1, 5):
            tba.answers["event/2026aaa/matches"][0] = wf.match("2026aaa", 1, wf.A_TEAMS, 10 * n)
            clock.move(30)
            w.cycle()
            w.drain()
    seen = [(k, b, m) for k, b, m in writes if k.startswith(journal.prefix(2026, journal.SEEN))]
    assert len(seen) == 4 and len({k for k, _, _ in seen}) == 4 and all(m is None for _, _, m in seen)
    assert all(b.count(b"\n") <= 4 for _, b, _ in seen)  # a cycle's own lines only
    parts = journal.read(_Listing(w.store), 2026, journal.SEEN)
    assert b"".join(parts) == b"".join(b for _, b, _ in seen)


class _Listing:
    """The fake store's objects with the bucket surface `journal.read` reads."""

    def __init__(self, store):
        self.store = store

    def list(self, prefix):
        return [(k, None) for k in sorted(self.store.objects) if k.startswith(prefix)]

    def get(self, key):
        return self.store.objects[key][0]


def test_newer_value_replaces_pending():
    """A newer batch takes the same key out of every batch still waiting; the one in flight
    finishes first. So a writer never writes an older value after a newer one."""
    gate, started = threading.Event(), threading.Event()
    written = []

    def write(batch):
        started.set()
        gate.wait()
        written.append(dict(batch.items))
        return Outcome(batch=batch, written=set(batch.items), failed=set(), done_ms=0)

    with failures.run("watcher", long=True) as run:
        writer = Writer("rows", write, lambda: run)
        writer.submit(Batch("own", 1, {"a": 1}))  # in flight, held at the gate
        started.wait()
        writer.submit(Batch("season", 1, {"a": 2, "b": 1}))
        writer.submit(Batch("own", 2, {"a": 3}))
        gate.set()
        done = writer.drain()
        writer.close()
    assert written == [{"a": 1}, {"b": 1}, {"a": 3}]
    assert [o.batch.cycle for o in done] == [1, 1, 2]


# --- the real sinks, on the slice ----------------------------------------------------


def test_writes_only_changed_rows(monkeypatch, tmp_path, row_store):
    """A cycle with nothing new sends no row; a cycle with new scores sends exactly the
    rows whose content changed."""
    sl = Slice(monkeypatch, tmp_path, row_store)
    start, _ = sl.day_window()
    sl.at(start + timedelta(hours=3))
    w = sl.watcher()
    with sl.running(w):
        w.rebuild()
        w.cycle()
        w.drain()
        held = row_store.stores["main"].rows
        before = {(t, k): r["h"] for t, rows in held.items() for k, r in rows.items()}
        upserted = w.rows.upserted
        w.cycle()  # the same moment: nothing new
        w.drain()
        assert w.rows.upserted == upserted
        sl.move(900)
        figures = w.cycle()
        w.drain()
    assert figures["scores_seen"] >= 1
    after = {(t, k): r["h"] for t, rows in held.items() for k, r in rows.items()}
    changed = {k for k in after if before.get(k) != after[k]}
    assert changed and w.rows.upserted - upserted == len(changed)
    assert len(changed) < len(after) / 2


def test_renders_only_changed_files(monkeypatch, tmp_path, row_store):
    """Only the files whose objects changed are rendered, and only those whose content
    changed are uploaded."""
    sl = Slice(monkeypatch, tmp_path, row_store)
    start, _ = sl.day_window()
    sl.at(start + timedelta(hours=3))
    w = sl.watcher()
    built = []
    original = w.files.changed

    def changed(out):
        built.append(set(out.files))
        return original(out)

    w.files.changed = changed
    with sl.running(w):
        w.rebuild()
        w.cycle()
        w.drain()
        everything = built[-1]
        written = w.files.files_written
        w.cycle()  # nothing new: only the files that follow the clock are rendered
        w.drain()
        timed = {"events/all", "home/listing", "home/live"}
        assert built[-1] == {p for p in everything if p.startswith("upcoming_matches") or p in timed}
        # and nothing is written at the same moment (the home's live file carries the
        # clock, checked_at, so a later cycle writes it, as the tick does)
        assert w.files.files_written == written
        sl.move(900)
        w.cycle()
        w.drain()
    assert built[-1] < everything
    assert 0 < w.files.files_written - written <= len(built[-1])


def test_failed_file_recorded_and_written_next_cycle(monkeypatch, tmp_path, row_store, failures_seen):
    sl = Slice(monkeypatch, tmp_path, row_store)
    start, _ = sl.day_window()
    sl.at(start + timedelta(hours=3))
    w = sl.watcher()
    put = site_store.mirror_put
    refused = []

    def flaky(key, data, cache_control):
        if key.startswith("v2/event/2026arli.") and not refused:
            refused.append(key)
            raise site_store.MirrorWriteError(f"R2 put {key} failed")
        put(key, data, cache_control)

    monkeypatch.setattr(site_store, "mirror_put", flaky)
    with sl.running(w):
        w.rebuild()
        w.cycle()
        w.drain()
        assert refused and ("watcher", "fail", "write-failed", "event/2026arli") in failures_seen
        assert "event/2026arli" not in w.files.published()
        w.cycle()  # nothing new at TBA: the file is written again
        w.drain()
    assert w.files.published()["event/2026arli"] == refused[0]


def test_failed_rows_sent_next_cycle(monkeypatch, tmp_path, row_store, failures_seen):
    sl = Slice(monkeypatch, tmp_path, row_store)
    start, _ = sl.day_window()
    sl.at(start + timedelta(hours=3))
    w = sl.watcher()
    handle = row_store.handle
    refusals = []

    def refusing(method, path, headers, body):
        if path.endswith("/rows") and len(refusals) < 3:
            refusals.append(path)
            return 503, {"detail": "unavailable"}
        return handle(method, path, headers, body)

    monkeypatch.setattr(row_store, "handle", refusing)
    with sl.running(w):
        w.rebuild()
        w.cycle()
        w.drain()
        assert any(f[1:3] == ("fail", "row-store-failed") for f in failures_seen)
        w.cycle()
        w.drain()
    mine, theirs = sl.published()[0], sl.tick_publish(w.answers, w.past)[0]
    assert mine == theirs


def test_purge_list(monkeypatch, tmp_path, row_store):
    """After each index write the fixed addresses written, and only those, are purged at
    the watcher's own data address: ``manifest.bin`` and the live copies whose version
    changed; never a versioned file."""
    sl = Slice(monkeypatch, tmp_path, row_store)
    start, _ = sl.day_window()
    sl.at(start + timedelta(hours=3))
    purges = []

    def post(path, body):
        if path == "/purge":
            purges.append(body["urls"])
            return 200, {}
        if path in ("/lease", "/lease/renew"):
            return 200, {"holder": 1, "until_ms": int(sl.now.timestamp() * 1000) + 60_000}
        raise AssertionError(path)

    data = "https://data-matchday-statbotics.popcornpenguins.com"
    grant = Grant("i1", post=post)
    w = sl.watcher(Settings(grant=GRANT_STARTER), grant=grant, data_url=data)
    with sl.running(w):
        w.rebuild()
        w.cycle()
        w.drain()
        first = list(purges)
        sl.move(900)
        w.cycle()
        w.drain()
    # The index first, whenever a batch wrote it; a batch of fixed-name files alone names those.
    assert first and all(urls[0] == f"{data}/manifest.bin" or f"{data}/manifest.bin" not in urls for urls in purges)
    assert any(f"{data}/home/live.bin" in urls for urls in purges)
    from src.watcher.files import is_fixed

    for urls in purges:
        assert all(u.startswith(f"{data}/") for u in urls)
        names = [u[len(data) + 1 :] for u in urls]
        assert all(
            n == "manifest.bin" or n.startswith("live/") or (n.endswith(".bin") and is_fixed(n[: -len(".bin")]))
            for n in names
        ), names
        assert len(urls) <= 100
    later = purges[len(first):]
    assert any(f"{data}/live/event/2026arli.bin" in urls for urls in later)
    assert all(f"{data}/live/event/2026txmca.bin" not in urls for urls in later)


# --- the past seasons as held -----------------------------------------------------------

PAST_YEARS = (2019, 2022, 2023, 2024, 2025)


def rich_past_seasons(sl) -> None:
    """Five past seasons for the slice's teams with every column the watcher reads filled
    and varied (absent values, both California halves, districts, records, ranks and
    percentiles at full precision; a team missing from some seasons), written to the tick's
    tables and copied to the private bucket again, as a past-season reprocess does."""
    from src.db.models import TeamYear, Year
    from src.google import parquet
    from src.watcher import seed_copy
    from tests.watcher_harness import slice_teams

    teams = slice_teams(sl.rec)
    for year in PAST_YEARS:
        team_years = {}
        for n, t in sorted(teams.items()):
            h = (n * 7919 + year * 104729) % 1000
            if h % 13 == 0:
                continue  # not in this season
            team_years[f"{n}_{year}"] = TeamYear(
                team=n, year=year, name=t.name, country=t.country, state=t.state, rookie_year=t.rookie_year,
                norm_epa=None if h % 11 == 0 else 1200 + h * 0.6180339887498949,
                unitless_epa=1500 + h / 7,
                total_epa_rank=None if h % 7 == 0 else h + 1, total_epa_percentile=None if h % 7 == 0 else h / 999,
                country_epa_rank=h % 400 + 1, country_epa_percentile=(h % 400) / 401,
                district_epa_rank=None if h % 3 else h % 90 + 1, district_epa_percentile=None if h % 3 else (h % 90) / 91,
                state_epa_rank=h % 60 + 1, state_epa_percentile=(h % 60) / 61,
                district=None if h % 3 else ("ca" if h % 2 else "fim"),
                ca_half=("norcal", "socal", None)[h % 3] if year == 2025 else None,
                ca_half_epa_rank=h % 50 + 1 if year == 2025 and h % 3 < 2 else None,
                ca_half_epa_percentile=(h % 50) / 51 if year == 2025 and h % 3 < 2 else None,
                wins=h % 40, losses=h % 30, ties=h % 3, count=h % 40 + h % 30 + h % 3,
            )
        parquet.write_parquet(year, (Year(year=year), team_years, {}, {}, {}, {}), list(teams.values()))
    with failures.run("job-reprocess", long=True):
        seed_copy.copy_past_seasons()
        seed_copy.copy_past_inputs()


def past_as_objects(held):
    """The same past seasons as the pipeline's ``TeamYear`` objects, every column, read
    from the copy by the pipeline's own reader (``db_duckdb``), the form the tick's render
    reads them in; every other past input as held."""
    import os
    import tempfile
    from collections import defaultdict

    from src.db_duckdb import main as duck
    from src.db_duckdb.schema import SPECS
    from src.watcher import past as past_mod, store

    model_cls, orm = SPECS["team_years"]
    with tempfile.TemporaryDirectory() as folder:
        path = os.path.join(folder, "team_years.parquet")
        with open(path, "wb") as f:
            f.write(store.read(past_mod.KEY).body)
        objects = duck._query(model_cls, orm, f"read_parquet('{path}')", [], [])
    by_year = defaultdict(dict)
    for ty in objects:
        by_year[ty.year][ty.team] = ty
    return past_mod.Past(
        dict(by_year), events=held.events, team_event_teams=held.team_event_teams, summaries=held.summaries,
        all_time_started=held.all_time_started, prev_season=held.prev_season, index_header=held.index_header,
    )


def every_file(w):
    """Every prepared file of every live season, rendered whole from the watcher's state."""
    from src import constants
    from src.watcher import files as files_mod

    out, summaries = {}, {}
    for year in sorted(w.years()):
        inputs = files_mod.Inputs(
            teams=w.teams if year == constants.CURR_YEAR else w.season_teams[year], prev_teams=None,
            past=w.past, past_by_team=w._past_by_team(), live=dict(w.objs), seeds=w.seeds,
        )
        out.update(files_mod.render_whole(year, inputs, summaries).files)
    return out


def test_held_past_seasons_render_identical_bytes(monkeypatch, tmp_path, row_store):
    """Every prepared file rendered from the past seasons as held (``PastTeamYear``) is
    byte for byte the file rendered from them as the pipeline's ``TeamYear`` objects, the
    form the tick's render reads every season in. What this shows that no faster test can:
    through the real computation and renderers, the held columns give the same EPA seed,
    the same teams' career figures (``teams/all``, the team files) and the same team
    files' earlier years."""
    from src.watcher.past import Past, PastTeamYear
    from src.watcher import store

    sl = Slice(monkeypatch, tmp_path, row_store)
    rich_past_seasons(sl)
    start, _ = sl.day_window()
    sl.at(start + timedelta(hours=3))
    held = Past.read(store)
    assert sorted(held.by_year) == list(PAST_YEARS)
    assert all(type(ty) is PastTeamYear for tys in held.by_year.values() for ty in tys.values())
    objects = past_as_objects(held)
    rendered = {}
    for name, past in (("held", held), ("objects", objects)):
        w = sl.watcher(past=lambda past=past: past)
        with sl.running(w):
            w.rebuild()
            rendered[name] = every_file(w)
    team_files = [p for p in rendered["objects"] if p.startswith("team/") and p.count("/") == 1]
    assert len(team_files) > 100 and "teams/all" in rendered["objects"]
    assert set(rendered["held"]) == set(rendered["objects"])
    assert [p for p in rendered["objects"] if rendered["held"][p] != rendered["objects"][p]] == []
