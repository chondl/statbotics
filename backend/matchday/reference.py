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
  {path}` line for each of the first `SHOWN` that differ. The report's rule 4 reads them.

It exits 1 when a file differs. Nothing here writes to a production place: the guards of
`src/settings.py` refuse every bucket and row store but the rehearsal's in this process.
"""
import argparse
import json
import sys
import zlib
from typing import Any, Dict, Iterable, List, Optional, Tuple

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
    # The index as pages read it: its header and names (its `cycle` is a stamp), and each
    # team part it names, by content.
    raw = mirror.get(site_store.INDEX_KEY)
    if raw is None:
        raise LookupError("the bucket holds no index")
    index = json.loads(zlib.decompress(raw))
    index.pop("cycle")
    index["team_parts"] = {
        start: json.loads(zlib.decompress(mirror.get(site_store.r2_key(key)))) for start, key in index["team_parts"].items()
    }
    out[site_store.INDEX_KEY] = content_hash(json.dumps(index, sort_keys=True).encode())
    return out


def differences(mine: Dict[str, str], theirs: Dict[str, str]) -> List[str]:
    return sorted(k for k in set(mine) | set(theirs) if mine.get(k) != theirs.get(k))


def file_lines(season: int, mine: Dict[str, str], theirs: Dict[str, str]) -> List[str]:
    differ = differences(mine, theirs)
    lines = [f"prepared-files {season} files={len(theirs)} differ={len(differ)} equal={'no' if differ else 'yes'}"]
    return lines + [f"prepared-files-differs {path}" for path in differ[:SHOWN]]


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
    fake, manifest, _ = reference_publish()
    lines = file_lines(a.season, watcher_published(site, a.season), prepared(fake, manifest))
    print("\n".join(lines), flush=True)
    write_lines(gcs.Client().bucket(a.inputs), a.run, lines)
    return 0 if lines[0].endswith("equal=yes") else 1


if __name__ == "__main__":
    sys.exit(main())
