"""One-time copy of the site's prepared files from Google's storage to R2
(community round 1, rollout step 5; amendment A2).

Copies every existing site-read object (``v2/…`` except Parquet, ``hist/…``,
and the fixed ``home/…`` and ``icons/…`` files) to the R2 bucket under its
key plus ``.bin``, then builds the R2 index (team part files, then
``manifest.bin``) from Google's ``manifest.json``. After it, the pipeline's
own mirror writes keep R2 current.

Parallel, resumable and safe to rerun: an object R2 already holds with the
same MD5 (R2's ETag for a single-part upload) is skipped, so a rerun after an
interruption copies only what is missing. It never deletes.

Run from ``backend/``::

    PYTHONPATH=. python scripts/copy_gcs_to_r2.py [--public] [--workers 32] [--dry-run]

Google: application default credentials (``gcloud auth
application-default login``), or ``--public`` to read the public bucket
without credentials. ``GCS_BUCKET`` names the bucket (default
``statbotics-staging-site``). Cloudflare: the environment variables
``R2_ACCOUNT_ID``, ``R2_ACCESS_KEY_ID``, ``R2_SECRET_ACCESS_KEY``,
``R2_BUCKET``; a missing one stops the script, naming it.
"""

import argparse
import base64
import gzip
import os
import sys
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Dict, Iterable, List, Optional, Tuple

from src.google.publish import MANIFEST_OBJECT, Manifest
from src.google.team_parts import build_r2_index

R2_VARS = ("R2_ACCOUNT_ID", "R2_ACCESS_KEY_ID", "R2_SECRET_ACCESS_KEY", "R2_BUCKET")
PREFIXES = ("v2/", "hist/", "home/", "icons/")
IMMUTABLE_CACHE = "public, max-age=31536000, immutable"
DEFAULT_CACHE = {
    "v2/": IMMUTABLE_CACHE,
    "hist/": IMMUTABLE_CACHE,
    "home/": "public, max-age=60",
    "icons/": "public, max-age=86400",
}
INDEX_CACHE = "public, max-age=60"
CONTENT_TYPE = "application/octet-stream"


def is_copied(name: str) -> bool:
    return name.startswith(PREFIXES) and not name.startswith("v2/parquet/")


def md5_hex(gcs_md5_b64: Optional[str]) -> Optional[str]:
    if not gcs_md5_b64:
        return None
    return base64.b64decode(gcs_md5_b64).hex()


class R2Dest:
    """The R2 bucket through the S3 API."""

    def __init__(self, account_id: str, key_id: str, secret: str, bucket: str) -> None:
        import boto3

        self.bucket = bucket
        self.client = boto3.client(
            "s3",
            endpoint_url=f"https://{account_id}.r2.cloudflarestorage.com",
            aws_access_key_id=key_id,
            aws_secret_access_key=secret,
            region_name="auto",
        )

    def existing(self) -> Dict[str, str]:
        """key -> MD5 hex (the ETag without quotes)."""
        out: Dict[str, str] = {}
        paginator = self.client.get_paginator("list_objects_v2")
        for prefix in PREFIXES:
            for page in paginator.paginate(Bucket=self.bucket, Prefix=prefix):
                for obj in page.get("Contents") or []:
                    out[obj["Key"]] = obj.get("ETag", "").strip('"')
        return out

    def put(self, key: str, data: bytes, cache_control: str) -> None:
        self.client.put_object(
            Bucket=self.bucket, Key=key, Body=data,
            ContentType=CONTENT_TYPE, CacheControl=cache_control,
        )


def plan(blobs: Iterable[Any], existing: Dict[str, str]) -> List[Any]:
    """The Google objects R2 lacks or holds with other bytes."""
    todo = []
    for blob in blobs:
        if not is_copied(blob.name):
            continue
        if existing.get(blob.name + ".bin") == md5_hex(blob.md5_hash):
            continue
        todo.append(blob)
    return todo


def cache_control_for(blob: Any) -> str:
    if getattr(blob, "cache_control", None):
        return blob.cache_control
    for prefix, cache in DEFAULT_CACHE.items():
        if blob.name.startswith(prefix):
            return cache
    return IMMUTABLE_CACHE


def copy_all(source: Any, dest: Any, workers: int = 32, dry_run: bool = False) -> Dict[str, Any]:
    """Copy what R2 lacks, then the index. ``source`` is a Google bucket
    (``list_blobs``, ``blob``); ``dest`` has ``existing`` and ``put``."""
    existing = dest.existing()
    listed: List[Any] = []
    for prefix in PREFIXES:
        listed.extend(source.list_blobs(prefix=prefix))
    todo = plan(listed, existing)
    print(f"COPY: {len(listed)} listed, {len(todo)} to copy, {len(listed) - len(todo)} already in R2")

    failures: List[Tuple[str, str]] = []

    def copy(blob: Any) -> None:
        try:
            data = source.blob(blob.name).download_as_bytes()
            if not dry_run:
                dest.put(blob.name + ".bin", data, cache_control_for(blob))
        except Exception as e:  # keep going; report at the end
            failures.append((blob.name, f"{type(e).__name__}: {e}"))

    with ThreadPoolExecutor(max_workers=workers) as pool:
        for i, _ in enumerate(pool.map(copy, todo), 1):
            if i % 1000 == 0:
                print(f"COPY: {i}/{len(todo)}")

    index_written = False
    if failures:
        print(f"COPY: {len(failures)} failed; the index is not written. Rerun to retry.")
        for name, err in failures[:20]:
            print(f"  {name}: {err}")
    elif not dry_run:
        index_written = write_index(source, dest)
    return {
        "listed": len(listed),
        "copied": 0 if dry_run else len(todo) - len(failures),
        "failed": len(failures),
        "index": index_written,
    }


def write_index(source: Any, dest: Any) -> bool:
    """Team part files, then manifest.bin, from Google's manifest.json."""
    try:
        raw = source.blob(MANIFEST_OBJECT).download_as_bytes()
    except Exception as e:
        print(f"COPY: no manifest.json ({type(e).__name__}); index not written")
        return False
    if raw[:2] == b"\x1f\x8b":
        raw = gzip.decompress(raw)
    index, parts = build_r2_index(Manifest.from_json(raw))
    for key, data in parts.items():
        dest.put(key + ".bin", data, IMMUTABLE_CACHE)
    dest.put("manifest.bin", index, INDEX_CACHE)
    print(f"COPY: index written ({len(parts)} team parts, then manifest.bin)")
    return True


def r2_env() -> Tuple[str, str, str, str]:
    missing = [v for v in R2_VARS if not os.getenv(v)]
    if missing:
        sys.exit(f"ERROR: environment variable(s) not set: {', '.join(missing)}")
    return tuple(os.environ[v] for v in R2_VARS)  # type: ignore


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--public", action="store_true", help="read the public bucket without credentials")
    parser.add_argument("--workers", type=int, default=32)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    dest = R2Dest(*r2_env())
    from google.cloud import storage

    client = storage.Client.create_anonymous_client() if args.public else storage.Client()
    source = client.bucket(os.getenv("GCS_BUCKET") or "statbotics-staging-site")
    result = copy_all(source, dest, args.workers, args.dry_run)
    print(f"COPY RESULT {result}")
    if result["failed"]:
        sys.exit(1)


if __name__ == "__main__":
    main()
