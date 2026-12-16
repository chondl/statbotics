"""The API's tables never answer from what they cannot read (F1.7): a table
index that cannot be read fails the read, and a season the index has
tables for, without the table asked, is an error rather than no rows."""

import os

import pytest
from google.api_core.exceptions import ServiceUnavailable

import src.google.storage as storage
from src.db.models.team_year import TeamYear, TeamYearORM
from src.db_duckdb import main as duck
from src.google.parquet import serialize_table


class UnreadableIndex:
    """A bucket whose table index (manifest.json) cannot be read."""

    def blob(self, name):
        class Blob:
            generation = None

            def reload(self):
                raise ServiceUnavailable("index unreadable")

        return Blob()


def test_a_failed_index_read_fails_the_read(tmp_path, monkeypatch):
    # The tables of an earlier index are on disk and their time is up.
    old = tmp_path / "gen_old"
    old.mkdir()
    monkeypatch.setattr(duck, "_cache_root", str(tmp_path))
    monkeypatch.setattr(duck, "_current_dir", str(old))
    monkeypatch.setattr(duck, "_last_sync", 1.0)
    monkeypatch.setattr(duck, "_manifest_generation", 7)
    monkeypatch.setattr(duck, "SYNC_TTL", 0.0)
    monkeypatch.setattr(storage, "_bucket", lambda: UnreadableIndex())
    with pytest.raises(ServiceUnavailable):
        duck.get_team_years(year=2025)
    # Nothing was kept as if the read had succeeded.
    assert duck._current_dir == str(old) and duck._manifest_generation == 7


def _season(base, year, tables):
    d = os.path.join(base, duck.PARQUET_PREFIX, str(year))
    os.makedirs(d, exist_ok=True)
    for table in tables:
        with open(os.path.join(d, f"{table}.parquet"), "wb") as f:
            f.write(serialize_table([TeamYear(team=254, year=year)], TeamYearORM))


def test_a_season_with_tables_and_no_file_is_an_error(tmp_path, monkeypatch):
    base = str(tmp_path)
    _season(base, 2025, ["team_years"])
    monkeypatch.setattr(duck, "_sync", lambda: base)
    monkeypatch.setattr(duck, "_con", None)
    assert [ty.team for ty in duck.get_team_years(year=2025)] == [254]
    with pytest.raises(duck.TableMissing, match="2025.*events"):
        duck.get_events(year=2025)
    with pytest.raises(duck.TableMissing, match="events"):
        duck.get_events()
    # A season the index has no tables for has no rows.
    assert duck.get_team_years(year=2030) == []


def test_the_downloaded_tables_are_removed_when_the_process_exits(tmp_path, monkeypatch):
    # Each server or script that reads the tables downloads them (hundreds of MB) into a
    # folder of its own; what it registers for its exit removes that folder.
    at_exit = []
    monkeypatch.setattr(duck.atexit, "register", lambda f, *a, **k: at_exit.append((f, a, k)))
    monkeypatch.setattr(duck.tempfile, "tempdir", str(tmp_path))
    root = duck._make_cache_root()
    os.makedirs(os.path.join(root, "gen_1", duck.PARQUET_PREFIX))
    assert os.path.dirname(root) == str(tmp_path)
    for f, a, k in at_exit:
        f(*a, **k)
    assert os.listdir(tmp_path) == []


def test_folders_of_ended_processes_are_removed_and_others_kept(tmp_path, monkeypatch):
    # A server stopped by a signal never runs its exit; the next process to make its
    # folder removes those whose process is gone, and keeps a running process's.
    monkeypatch.setattr(duck.atexit, "register", lambda *a, **k: None)
    monkeypatch.setattr(duck.tempfile, "tempdir", str(tmp_path))
    with open("/proc/sys/kernel/pid_max") as f:
        never_running = int(f.read()) + 1
    ended = tmp_path / f"{duck.CACHE_PREFIX}{never_running}_abc"
    running = tmp_path / f"{duck.CACHE_PREFIX}{os.getpid()}_def"
    other = tmp_path / "duckdb_parquet_notapid"
    for folder in (ended, running, other):
        (folder / "gen_1").mkdir(parents=True)
    root = duck._make_cache_root()
    assert sorted(os.listdir(tmp_path)) == sorted(
        [running.name, other.name, os.path.basename(root)])
