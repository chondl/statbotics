"""The reference a watcher run is judged against (the watcher's design details, "The
rehearsal's rules for the watcher", rule 4): the tick's own whole-season publish of the
stand-in's final answers, made once at the run's end, after the watcher has stopped.

  python -m matchday.reference --run RUN --inputs BUCKET --season SEASON

Run by the command's step `reference` as the fill job (the rehearsal pipeline's settings: the
rehearsal's own Google bucket, its R2 buckets, the stand-in as TBA, the run's clock plan, whose
calendar clock stays at the plan's end once it has passed, where the watcher's last cycles
computed). Before it, the setup job has put the rehearsal's Google bucket back to the morning's
start (`matchday.setup --google-only`: past seasons' tables alone), so the publish writes every
current-season file and table afresh, as the contained equivalence test's tick does.

- **The tick's full cycle, twice** (`data_main._update_curr_year_held(False, False)`, as
  `tests/watcher_harness.py` runs it: the second cycle reads the tables the first wrote): its
  tables and index go to the rehearsal's Google bucket, which the run's comparison
  (`matchday.compare`, the fill's check) then holds the row store to; its prepared files go to
  an in-memory bucket, never to the rehearsal's site bucket, which holds the watcher's files;
  it sends no row (`publish_rows` is this job's recorder), so the row store keeps exactly what
  the watcher wrote.
- **The prepared files compared**: every file a page reads (`prepared`) of that publish against
  the watcher's in the rehearsal's site bucket, resolved through the watcher's own index
  (`watcher/{season}/manifest.json` in the private bucket). The exclusions are the contained
  equivalence test's, defined here once and used by it: the tables (`parquet/…`, which no page
  reads) and the home files' two stamps. The lines go to `runs/{run}/prepared_files.txt`:
  `prepared-files {season} files=N differ=M equal=yes|no`, then one `prepared-files-differs
  {path}` line for each of the first `SHOWN` that differ, then one `prepared-files-left-the-season
  {path}` line for each file only the watcher has whose event the season no longer holds
  (`Differences`), which is named and not counted. The index is compared name by name
  (`INDEX_NAMES`), so such a file's name in the watcher's index is told apart the same way.
- **The same value of `SEASON_WIDE_FIELDS`**: the job runs with the rehearsal pipeline's
  settings, which the rig gives the watcher's value (`matchday.env`'s
  `MATCHDAY_SEASON_WIDE_FIELDS`), so the watcher's files are compared with a publish written
  as they are, `embedded` or `left_out`.
- **The season figures checked** on that publish (`season_figure_lines`): the values a page
  joins from `season_figures/{season}` and the team figures parts equal the old fields of the
  season objects the publish was made from, under either value. Lines `season-figures {season}
  files=N differ=M equal=yes|no` and `season-figures-differs {path}`, in the same file.

It exits 1 when a file differs or a season figure does. Nothing here writes to a production place: the guards of
`src/settings.py` refuse every bucket and row store but the rehearsal's in this process.
"""
import argparse
import json
import sys
import zlib
from typing import Any, Callable, Collection, Dict, Iterable, List, Mapping, Optional, Set, Tuple

PREPARED = "prepared_files.txt"
SHOWN = 20
# Stamps of when a file was written or checked, not of what it holds: the home files'.
STAMPS = ("changed_at", "checked_at")


def prepared(mirror: Any, manifest: Any) -> Dict[str, str]:
    """Every prepared file a page reads from a site bucket, path -> content digest: each file
    its index names (the tables, ``parquet/…``, which no page reads, left out), each
    fixed-name file, each live copy. The home files are compared without their stamps. A file
    the index names that the bucket does not hold is an error naming it."""
    from src.google import site_store
    from src.google.publish import content_hash
    from src.watcher import files as files_mod

    out: Dict[str, str] = {}
    for logical, key in manifest.blobs.items():
        if logical.startswith("parquet/"):
            continue
        data = mirror.get(site_store.r2_key(key))
        if data is None:
            raise LookupError(f"the index names {key}, which the bucket does not hold")
        out[logical] = content_hash(data)
    for key, _ in mirror.list(""):
        name = key[: -len(site_store.SUFFIX)] if key.endswith(site_store.SUFFIX) else key
        if files_mod.is_fixed(name):
            data = mirror.get(key)
            if name.startswith("home/"):
                body = {k: v for k, v in json.loads(zlib.decompress(data)).items() if k not in STAMPS}
                data = json.dumps(body, sort_keys=True).encode()
            out[name] = content_hash(data)
        elif name.startswith(site_store.LIVE_PREFIX) and key != site_store.RECORD_KEY:
            out[name] = content_hash(mirror.get(key))
    # The index as pages read it: its header (its `cycle` is a stamp) with each team part it
    # names by content, and each name it gives (`INDEX_NAMES` + the logical path), so a name
    # differs on its own line and a file that left the season is told by its own name.
    raw = mirror.get(site_store.INDEX_KEY)
    if raw is None:
        raise LookupError("the bucket holds no index")
    index = json.loads(zlib.decompress(raw))
    index.pop("cycle")
    for logical, key in index.pop("blobs").items():
        out[INDEX_NAMES + logical] = content_hash(key.encode())
    index["team_parts"] = {
        start: json.loads(zlib.decompress(mirror.get(site_store.r2_key(key)))) for start, key in index["team_parts"].items()
    }
    out[site_store.INDEX_KEY] = content_hash(json.dumps(index, sort_keys=True).encode())
    return out


# Each name the index gives, as `prepared` lists it: `manifest.bin/blobs/{logical path}`.
INDEX_NAMES = "manifest.bin/blobs/"


class Differences(List[str]):
    """The paths whose digests differ, as a sorted list, less those only the watcher has for
    an event the season no longer holds, which are `left_the_season`: an event that left the
    season (an offseason event the viability filter drops the day after its end) keeps its
    `event/{key}` file and its name in the watcher's index, as in production's tick, while a
    publish from an empty store never writes it. Removing such a file is the owner's decision,
    pending; until it is made the comparison names it under its own heading and does not count
    it as a difference. Any other path only the watcher has differs."""

    def __init__(self, differ: Iterable[str], left_the_season: Iterable[str] = ()) -> None:
        super().__init__(differ)
        self.left_the_season = list(left_the_season)

    @property
    def differ(self) -> List[str]:
        return list(self)

    @property
    def equal(self) -> bool:
        return not self


def _event_of(path: str) -> Optional[str]:
    """The event whose file `path` is (`event/{key}`) or names (`INDEX_NAMES` + it)."""
    name = path[len(INDEX_NAMES):] if path.startswith(INDEX_NAMES) else path
    return name[len("event/"):] if name.startswith("event/") and name.count("/") == 1 else None


def season_events(events_file: bytes) -> Set[str]:
    """The events a season holds: the keys of its `events/{season}` file (zlib JSON)."""
    return {e["key"] for e in json.loads(zlib.decompress(events_file))["events"]}


def differences(mine: Dict[str, str], theirs: Dict[str, str], held: Optional[Collection[str]] = None) -> Differences:
    """`mine` (the watcher's digests, or rows' hashes) against `theirs` (the tick's), `held`
    the events of the tick's season (`season_events`); without `held` nothing is taken as
    having left the season."""
    differ = sorted(k for k in set(mine) | set(theirs) if mine.get(k) != theirs.get(k))

    def left(path: str) -> bool:
        event = _event_of(path)
        return held is not None and path not in theirs and event is not None and event not in held

    gone = [p for p in differ if left(p)]
    return Differences([p for p in differ if not left(p)], gone)


def file_lines(season: int, mine: Dict[str, str], theirs: Dict[str, str], held: Collection[str]) -> List[str]:
    d = differences(mine, theirs, held)
    files = sum(1 for p in theirs if not p.startswith(INDEX_NAMES))
    lines = [f"prepared-files {season} files={files} differ={len(d.differ)} equal={'yes' if d.equal else 'no'}"]
    return (lines + [f"prepared-files-differs {path}" for path in d.differ[:SHOWN]]
            + [f"{LEFT_THE_SEASON} {path}" for path in d.left_the_season])


LEFT_THE_SEASON = "prepared-files-left-the-season"


# --- the season figures: the new files against the old fields ------------------------------
#
# The season-file design: a page joins `season_figures/{season}` with an event file and a team
# figures part with a team file, and must draw exactly the values the old fields held. So at
# every publish, under either value of SEASON_WIDE_FIELDS: the season figures file's `year`
# and every team event's normalised EPA computed as a page computes it (the table at
# `epa.total_points`, then `r()`) equal the stored values the embedded files carry (`year`,
# each team event's `epa.norm`), and each team figures part's row equals the team year's row
# (`team_year_row`); where a file still carries an old field (`embedded`), it equals the
# joined value too. The stored values are the publish's own season objects, which the
# embedded files embed (`_read_event`, `_read_team`), so a `left_out` publish is held to the
# same old fields an `embedded` publish of the same answers writes.

SEASON_FIGURES = "season-figures"


def _canon(value: Any) -> str:
    return json.dumps(value, sort_keys=True)


def season_figure_files(read: Callable[[str], Optional[bytes]], names: Iterable[str], season: int) -> Dict[str, Any]:
    """The files of `season` the check reads, parsed: its event files, every team file, its
    season figures file and team figures parts. `read(logical)` gives the file's zlib bytes."""
    from src.google.year_path import year_from_path

    out: Dict[str, Any] = {}
    for name in names:
        family = name.split("/")[0]
        wanted = (family in ("event", "season_figures", "team_figures") and year_from_path(name) == season) or (
            family == "team" and name.count("/") == 1)
        if wanted:
            body = read(name)
            if body is None:
                raise LookupError(f"the publish names {name}, which its bucket does not hold")
            out[name] = json.loads(zlib.decompress(body))
    return out


def season_figure_differences(files: Mapping[str, Any], objs: Any, season: int) -> List[str]:
    """Each file of one publish (`season_figure_files`) whose values joined from the new files
    differ from the old fields of the season objects `objs` the publish was made from."""
    from src.google.team_parts import team_part_start
    from src.models.epa.unitless import norm_epa_from_table
    from src.site import season_figures as sf
    from src.utils.utils import r

    figures_path = sf.season_figures_path(season)
    figures = files.get(figures_path)
    if figures is None:
        return [figures_path]
    out = set()
    year = _canon(objs[0].to_dict())
    if _canon(figures["year"]) != year:
        out.add(figures_path)
    table = figures["norm_epa"]
    stored = {(te.team, te.event): te.norm_epa for te in objs[3].values()}
    for path, data in files.items():
        if not path.startswith("event/"):
            continue
        if "year" in data and _canon(data["year"]) != year:
            out.add(path)
        event = data["event"]["key"]
        for te in data["team_events"]:
            total = te["epa"]["total_points"]
            joined = None if table is None or total is None else r(norm_epa_from_table(table, total))
            if _canon(joined) != _canon(stored.get((te["team"], event))):
                out.add(path)
            if "norm" in te["epa"] and _canon(te["epa"]["norm"]) != _canon(joined):
                out.add(path)
    rows = {ty.team: _canon(sf.team_year_row(ty)) for ty in objs[1].values()}
    parted: Dict[int, str] = {}
    for path, data in files.items():
        if path.startswith("team_figures/"):
            parted.update({int(team): _canon(row) for team, row in data["teams"].items()})
            if any(team_part_start(int(team)) != data["start"] for team in data["teams"]):
                out.add(path)
    for team in set(rows) | set(parted):
        if rows.get(team) != parted.get(team):
            out.add(sf.team_figures_path(season, team_part_start(team)))
    for path, data in files.items():
        if not (path.startswith("team/") and path.count("/") == 1):
            continue
        for row in data["team_years"]:
            whole = set(row) != set(sf.CURRENT_ROW_KEPT)
            if row["year"] == season and whole and _canon(row) != parted.get(row["team"]):
                out.add(path)
    return sorted(out)


def season_figure_lines(season: int, files: Mapping[str, Any], objs: Any) -> List[str]:
    differ = season_figure_differences(files, objs, season)
    lines = [f"{SEASON_FIGURES} {season} files={len(files)} differ={len(differ)} equal={'no' if differ else 'yes'}"]
    return lines + [f"{SEASON_FIGURES}-differs {path}" for path in differ[:SHOWN]]


def reference_publish(cycles: int = 2) -> Tuple[Any, Any, List[Tuple[int, Any, Any]]]:
    """The tick's full cycle `cycles` times, its prepared files into an in-memory bucket and
    no row sent: (that bucket, the index it wrote, what it would have sent)."""
    from src import failures
    from src.data import main as data_main
    from src.google import site_store, storage

    fake = site_store.FakeMirror()
    # The site bucket's client, which every write of the publish goes through
    # (`site_store._backend`), is this in-memory bucket for the rest of the process: in
    # place of the R2 client in the job, of the suite's in-memory site bucket in a test.
    if site_store.mirror_mode() == "fake":
        site_store.FAKE = fake
    else:
        site_store._r2 = fake
    sent: List[Tuple[int, Any, Any]] = []

    def publish_rows(year: int, objs: Any, teams: Any, **kwargs: Any) -> bool:
        sent.append((year, objs, teams))
        return True

    data_main.publish_rows = publish_rows
    for _ in range(cycles):
        with failures.run("cycle-current", long=True):
            data_main._update_curr_year_held(False, False)
    manifest = storage.read_manifest()
    if manifest is None:
        raise LookupError("the reference publish wrote no manifest.json")
    return fake, manifest, sent


def watcher_published(site: Any, season: int) -> Dict[str, str]:
    """The watcher's prepared files: its index in the private bucket, its files in `site`."""
    from src.google.publish import Manifest
    from src.watcher import files as files_mod
    from src.watcher import store

    got = store.read(files_mod.manifest_key(season))
    if got is None:
        raise LookupError(f"the private bucket holds no {files_mod.manifest_key(season)}: the watcher published nothing")
    return prepared(site, Manifest.from_json(got.body))


def reference_lines(season: int, mine: Dict[str, str], fake: Any, manifest: Any,
                    sent: List[Tuple[int, Any, Any]]) -> Tuple[List[str], bool]:
    """The run's lines on the reference publish (`fake`, `manifest`, `sent`) against the
    watcher's files (`mine`): the prepared files compared (`file_lines`), then the season
    figures checked on the publish (`season_figure_lines`); and whether both are equal."""
    from src.google import site_store

    def read(logical: str) -> Optional[bytes]:
        return fake.get(site_store.r2_key(manifest.blobs[logical]))

    events_key = f"events/{season}"
    if events_key not in manifest.blobs:
        raise LookupError(f"the reference publish wrote no {events_key}")
    held = season_events(read(events_key) or b"")
    files = file_lines(season, mine, prepared(fake, manifest), held)
    objs = [o for year, o, _ in sent if year == season]
    if not objs:
        raise LookupError(f"the reference publish built no season objects of {season}")
    figures = season_figure_lines(season, season_figure_files(read, manifest.blobs, season), objs[-1])
    return files + figures, files[0].endswith("equal=yes") and figures[0].endswith("equal=yes")


def write_lines(bucket: Any, run: str, lines: Iterable[str]) -> None:
    from matchday import observations as obs

    bucket.blob(f"{obs.run_prefix(run)}{PREPARED}").upload_from_string(
        "".join(line + "\n" for line in lines), content_type="text/plain")


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m matchday.reference", description=__doc__.splitlines()[0])
    ap.add_argument("--run", required=True)
    ap.add_argument("--inputs", required=True, help="the inputs bucket's name")
    ap.add_argument("--season", required=True, type=int)
    a = ap.parse_args(argv)
    from google.cloud import storage as gcs

    from src.failures import sentry
    from src.google import site_store

    sentry.init()
    # The rehearsal's site bucket, read for the watcher's files, opened before the publish's
    # writes are turned to the in-memory bucket.
    site = site_store._backend()
    fake, manifest, sent = reference_publish()
    lines, equal = reference_lines(a.season, watcher_published(site, a.season), fake, manifest, sent)
    print("\n".join(lines), flush=True)
    write_lines(gcs.Client().bucket(a.inputs), a.run, lines)
    return 0 if equal else 1


if __name__ == "__main__":
    sys.exit(main())
