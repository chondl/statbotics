#!/usr/bin/env python3
"""Delete the unversioned copies from Google's storage (requirements F3.8; decommissioning step 9).

The unversioned copies are the current season's prepared files written under their
logical path (`teams/all`, `event/2027casf`, `team/254/2027`, ...) at the top of the
pipeline's bucket, beside its own files (`manifest.json`, `v2/`, `hist/`, `state/`, ...).
So the deletion goes by the list of paths in the pipeline's index, `manifest.json`'s
`blobs`, never by a pattern over the bucket:

  1. read `manifest.json`; its `blobs` keys are the paths, less the Parquet tables
     (`parquet/...`), which only ever have versioned copies;
  2. refuse, deleting nothing, if a listed path lies under one of the pipeline's own
     prefixes (an index like that is not the one this tool was written for);
  3. print how many paths the index lists;
  4. list which of those exist (a listing per first path segment, read-only), and
     delete exactly those, in one `gcloud storage rm` fed the URLs on stdin.

    unversioned_delete.py --project statbotics-staging --bucket statbotics-staging-site [--dry-run]

Run through `make unversioned-delete`. Recoverable for 7 days by the bucket's soft delete.
Stdlib only; reaches Google only through `gcloud`.
"""
import argparse
import gzip
import json
import subprocess
import sys

# Prefixes of the pipeline's own objects, never an unversioned copy.
OWN_PREFIXES = ("v2/", "hist/", "parquet/", "state/", "icons/", "icon_sheets/", "home/",
                "live/", "site-builds/", "manifest")
NO_MATCH = "matched no objects"


def gcloud(project, args, stdin=None):
    """(exit code, stdout bytes, stderr text) of one gcloud call."""
    proc = subprocess.run(["gcloud", "--project", project, *args], input=stdin,
                          capture_output=True)
    return proc.returncode, proc.stdout, proc.stderr.decode(errors="replace")


def read_index(project, bucket):
    code, out, err = gcloud(project, ["storage", "cat", f"gs://{bucket}/manifest.json"])
    if code != 0:
        sys.exit(f"unversioned-delete: cannot read gs://{bucket}/manifest.json: {err.strip()}")
    if out[:2] == b"\x1f\x8b":
        out = gzip.decompress(out)
    index = json.loads(out)
    if not isinstance(index.get("blobs"), dict):
        sys.exit(f"unversioned-delete: gs://{bucket}/manifest.json has no blobs map")
    return index


def listed_paths(index):
    """(the paths to delete, how many Parquet entries were left out)."""
    keys = sorted(index["blobs"])
    parquet = [k for k in keys if k.startswith("parquet/")]
    paths = [k for k in keys if not k.startswith("parquet/")]
    own = [k for k in paths if k.startswith(OWN_PREFIXES)]
    if own:
        sys.exit(f"unversioned-delete: the index lists {len(own)} path(s) under the pipeline's "
                 f"own prefixes, e.g. {own[0]!r}; nothing deleted")
    return paths, len(parquet)


def existing(project, bucket, paths):
    """The listed paths that exist, by one read-only listing per first path segment."""
    found = set()
    for top in sorted({p.split("/", 1)[0] for p in paths if "/" in p}):
        found |= _list(project, f"gs://{bucket}/{top}/**", bucket)
    if any("/" not in p for p in paths):
        found |= _list(project, f"gs://{bucket}/", bucket)
    return [p for p in paths if p in found]


def _list(project, url, bucket):
    code, out, err = gcloud(project, ["storage", "ls", url])
    if code != 0:
        if NO_MATCH in err:
            return set()
        sys.exit(f"unversioned-delete: cannot list {url}: {err.strip()}")
    prefix = f"gs://{bucket}/"
    return {line[len(prefix):] for line in out.decode().splitlines()
            if line.startswith(prefix) and not line.endswith("/")}


def main(argv=None):
    p = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    p.add_argument("--project", required=True)
    p.add_argument("--bucket", required=True)
    p.add_argument("--dry-run", action="store_true", help="print the counts and delete nothing")
    a = p.parse_args(argv)

    paths, parquet = listed_paths(read_index(a.project, a.bucket))
    print(f"unversioned-delete: manifest.json lists {len(paths)} unversioned path(s) "
          f"({parquet} Parquet entries left out)")
    present = existing(a.project, a.bucket, paths)
    print(f"unversioned-delete: {len(present)} of them exist in gs://{a.bucket}")
    if a.dry_run or not present:
        print("unversioned-delete: nothing deleted" + (" (dry run)" if a.dry_run else ""))
        return 0
    urls = "".join(f"gs://{a.bucket}/{path}\n" for path in present).encode()
    code, _, err = gcloud(a.project, ["storage", "rm", "-I"], stdin=urls)
    if code != 0:
        sys.exit(f"unversioned-delete: gcloud storage rm failed: {err.strip()}")
    print(f"unversioned-delete: deleted {len(present)} object(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
