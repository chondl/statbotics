"""The contained rehearsal's inputs, copied into a local folder (the match-day rehearsal's
design, "The contained rehearsal"; `make matchday-fetch`): the recording of the day's season
from the inputs bucket, and from production's bucket every object a cycle of that season
reads for the seasons before it (`setup.copy_list`: their tables, the records' summaries
and marker) with production's `manifest.json`. Read only: it lists and downloads, and
writes nothing to either bucket.

  python -m matchday.fetch --day DAY --project PROJECT --recordings gs://INPUTS/recordings/ \
      --production gs://BUCKET [--into DIR]

The folder (`--into`, default `~/.cache/statbotics-matchday/DAY`) then holds `recording/`
(the recording's own form) and `production/` (each object as a file named by its object
name), which `python -m matchday.contained --recording … --production …` reads
(`make matchday-local`). It runs with the credentials of whoever runs it.
"""
import argparse
import os
import sys
from datetime import date
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from matchday import recording as rec_mod
from matchday.contained import LOCAL_ROOT
from matchday.recording import Recording

MANIFEST = "manifest.json"


def _gs(address: str) -> Tuple[str, str]:
    """A `gs://bucket/prefix` address's bucket and prefix."""
    if not address.startswith("gs://"):
        raise ValueError(f"not a gs:// address: {address!r}")
    name, _, prefix = address[len("gs://"):].partition("/")
    if not name:
        raise ValueError(f"no bucket in {address!r}")
    return name, prefix


def fetch_recording(day: date, recordings: str, inputs: Any, into: Path) -> int:
    """The recording of `day`'s season (`{recordings}{season}/`) into `into/recording/`;
    returns its paths."""
    rec = Recording.open(f"{recordings}{day.year}/", bucket=inputs)
    bodies = {path: rec.answer(path)[1] for path in rec.paths()}  # type: ignore[index]
    rec_mod.write(str(into / "recording") + "/", rec.manifest, bodies)
    return len(bodies)


def fetch_production(day: date, production: Any, into: Path) -> List[str]:
    """Production's past seasons' objects and its `manifest.json` into `into/production/`;
    returns the names written. Raises when an object the table index names is absent."""
    from matchday import setup

    names = setup.copy_list(production, setup.FIRST_SEASON, day.year) + [MANIFEST]
    folder = into / "production"
    for name in names:
        blob = production.get_blob(name)
        if blob is None:
            raise setup.Missing(f"production's bucket {production.name!r} has no {name}, which its table index names")
        file = folder / name
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(blob.download_as_bytes())
    return names


def fetch(day: date, recordings: str, inputs: Any, production: Any, into: Path) -> Dict[str, Any]:
    paths = fetch_recording(day, recordings, inputs, into)
    names = fetch_production(day, production, into)
    return {"recording": paths, "production": len(names)}


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m matchday.fetch", description=__doc__.splitlines()[0])
    ap.add_argument("--day", required=True, type=date.fromisoformat)
    ap.add_argument("--project", required=True, help="the Google project the buckets are read in (the rig's PROJECT_ID)")
    ap.add_argument("--recordings", required=True, help="gs://INPUTS/recordings/, the recordings by season")
    ap.add_argument("--production", required=True, help="gs://BUCKET, production's Google bucket, read only")
    ap.add_argument("--into", help="the local folder (default: ~/.cache/statbotics-matchday/DAY)")
    a = ap.parse_args(argv)
    # The pipeline's modules this reads through (`matchday.setup`) need the mode set; a
    # local read is local.
    os.environ["PROD"] = "False"
    from google.cloud import storage

    client = storage.Client(project=a.project)
    inputs_name, _ = _gs(a.recordings)
    production_name, _ = _gs(a.production)
    into = Path(a.into) if a.into else LOCAL_ROOT / a.day.isoformat()
    got = fetch(a.day, a.recordings, client.bucket(inputs_name), client.bucket(production_name), into)
    print(f"matchday-fetch: {got['recording']} recorded paths and {got['production']} of production's objects "
          f"into {into}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
