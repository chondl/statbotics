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


class IndexAt:
    """A bucket whose table index is at ``generation`` and names no table."""

    def __init__(self, generation):
        self.generation = generation

    def blob(self, name):
        from src.google.publish import Manifest

        outer = self

        class Blob:
            generation = outer.generation

            def reload(self):
                pass

            def download_as_bytes(self):
                return Manifest().to_json().encode()

        return Blob()


def test_a_snapshot_checks_the_index_whatever_the_api_s_ttl_and_names_its_generation(tmp_path, monkeypatch):
    # The after-prep review, finding 1: a payment straight after a cycle must not read the
    # table directory the API's 30 s TTL still holds, older than the index the cycle wrote.
    old = tmp_path / "gen_old"
    old.mkdir()
    monkeypatch.setattr(duck, "_cache_root", str(tmp_path))
    monkeypatch.setattr(duck, "_current_dir", str(old))
    monkeypatch.setattr(duck, "_prev_dir", None)
    monkeypatch.setattr(duck, "_keys", {})
    monkeypatch.setattr(duck, "_manifest_generation", 7)
    monkeypatch.setattr(duck, "_last_sync", duck.time.monotonic())
    monkeypatch.setattr(storage, "_bucket", lambda: IndexAt(9))
    assert duck._sync() == str(old)  # the API's read: inside its TTL, the older directory
    base, generation = duck.snapshot()
    assert base != str(old) and generation == 9
    # The same index again: the same directory, its generation.
    assert duck.snapshot() == (base, 9)


def test_a_snapshot_whose_directory_moved_on_before_it_answered_names_no_generation(tmp_path, monkeypatch):
    monkeypatch.setattr(duck, "_current_dir", str(tmp_path / "newer"))
    monkeypatch.setattr(duck, "_manifest_generation", 12)
    monkeypatch.setattr(duck, "_sync", lambda: str(tmp_path / "older"))
    assert duck.snapshot() == (str(tmp_path / "older"), None)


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


# The largest process id there can be: no process on Linux or macOS has it.
NEVER_A_PROCESS = 2**31 - 1


def test_folders_of_ended_processes_are_removed_and_others_kept(tmp_path, monkeypatch):
    # A server stopped by a signal never runs its exit; the next process to make its
    # folder removes those whose process is gone. It keeps a running process's folder, and
    # every name it did not make: the folders of the code before were the prefix and 8
    # characters, some of them digits and underscores.
    monkeypatch.setattr(duck.atexit, "register", lambda *a, **k: None)
    monkeypatch.setattr(duck.tempfile, "tempdir", str(tmp_path))
    ended = f"{duck.CACHE_PREFIX}{NEVER_A_PROCESS}_abc_1234"
    kept = [f"{duck.CACHE_PREFIX}{os.getpid()}_def_5678", f"{duck.CACHE_PREFIX}123_abcd",
            f"{duck.CACHE_PREFIX}12345678", f"{duck.CACHE_PREFIX}{NEVER_A_PROCESS}",
            f"{duck.CACHE_PREFIX}{NEVER_A_PROCESS}_abc",
            f"{duck.CACHE_PREFIX}{NEVER_A_PROCESS}_abcdefgh.extra", "other_99_abcdefgh"]
    for name in [ended, *kept]:
        (tmp_path / name / "gen_1").mkdir(parents=True)
    root = duck._make_cache_root()
    assert sorted(os.listdir(tmp_path)) == sorted([*kept, os.path.basename(root)])


def test_a_live_pid_is_known_from_one_no_process_has():
    assert duck._live_pid(os.getpid()) == os.getpid()
    assert duck._live_pid(NEVER_A_PROCESS) is None


def test_a_folder_whose_process_this_one_may_not_signal_is_kept(tmp_path, monkeypatch):
    # On a shared machine the pid of a folder can belong to another user's process: the
    # signal is refused, and the process is running all the same.
    others = 4242

    def kill(pid, sig):
        if pid == others:
            raise PermissionError(1, "Operation not permitted")
        raise ProcessLookupError(3, "No such process")

    monkeypatch.setattr(duck.os, "kill", kill)
    monkeypatch.setattr(duck.atexit, "register", lambda *a, **k: None)
    monkeypatch.setattr(duck.tempfile, "tempdir", str(tmp_path))
    kept = f"{duck.CACHE_PREFIX}{others}_abcdefgh"
    (tmp_path / kept / "gen_1").mkdir(parents=True)
    assert duck._live_pid(others) == others
    root = duck._make_cache_root()
    assert sorted(os.listdir(tmp_path)) == sorted([kept, os.path.basename(root)])


def test_the_first_read_makes_the_folder_that_is_removed(tmp_path, monkeypatch):
    made = []
    monkeypatch.setattr(duck, "_make_cache_root", lambda: made.append(1) or str(tmp_path))
    monkeypatch.setattr(duck, "_cache_root", None)
    monkeypatch.setattr(duck, "_current_dir", None)
    monkeypatch.setattr(storage, "_bucket", lambda: UnreadableIndex())
    with pytest.raises(ServiceUnavailable):
        duck.get_team_years(year=2025)
    assert made == [1]
