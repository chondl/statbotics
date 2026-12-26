"""The recording of a season (the match-day rehearsal's design, "The recording"): TBA's
answers for every path the pipeline asks, byte for byte with their status.

Its form, under a location (`gs://statbotics-matchday-inputs/recordings/{season}/`, a past
season's made from production's TBA cache archive at `gs://statbotics-matchday/recordings/{season}/`
(`matchday.record_past`), or a local folder such as `backend/tests/data/matchday/2026-03-21/`):

- `manifest.json`: `{"season", "fetched_at", "recorder", "answer_ms": [...],
  "paths": {path: {"status", "sha256"}}}`;
- one object per path, `{path}.json`, holding the answer's bytes.

The whole recording is read into memory when it is opened (the season's answers are tens
of megabytes), and each body is checked against its SHA-256 then.
"""
import hashlib
import json
import re
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Dict, List, Mapping, Optional, Tuple

MANIFEST = "manifest.json"


@dataclass(frozen=True)
class PathEntry:
    """One recorded path: TBA's HTTP status and the SHA-256 (hex) of its body."""

    status: int
    sha256: str


@dataclass(frozen=True)
class Manifest:
    """`manifest.json`: the season, when it was fetched (UTC, ending in Z), the recorder's
    release, TBA's measured answer times in ms, and every recorded path."""

    season: int
    fetched_at: str
    recorder: str
    answer_ms: Tuple[int, ...]
    paths: Dict[str, PathEntry]

    def to_json(self) -> bytes:
        data = {
            "season": self.season,
            "fetched_at": self.fetched_at,
            "recorder": self.recorder,
            "answer_ms": list(self.answer_ms),
            "paths": {p: {"status": e.status, "sha256": e.sha256} for p, e in sorted(self.paths.items())},
        }
        return (json.dumps(data, indent=1) + "\n").encode("utf-8")

    @classmethod
    def from_json(cls, raw: bytes) -> "Manifest":
        data = json.loads(raw)
        return cls(
            season=int(data["season"]),
            fetched_at=data["fetched_at"],
            recorder=data["recorder"],
            answer_ms=tuple(int(ms) for ms in data["answer_ms"]),
            paths={p: PathEntry(int(e["status"]), e["sha256"]) for p, e in data["paths"].items()},
        )


def sha256(body: bytes) -> str:
    return hashlib.sha256(body).hexdigest()


_YEAR = re.compile(r"\d{4}")


def season_of(path: str) -> Optional[int]:
    """The season a path belongs to, by the TBA cache's own rule (`src.tba.cache.archive_for`,
    which a test holds this to): `events/{season}`, `districts/{season}`, and `event/{key}/…`,
    `district/{key}/…` by the key's four-digit year; None for every other path (TBA's team
    pages `teams/{page}` are no season's, as they are in the cache's global archive)."""
    parts = path.strip("/").split("/")
    if len(parts) == 2 and parts[0] in ("events", "districts") and _YEAR.fullmatch(parts[1]):
        return int(parts[1])
    if len(parts) >= 2 and parts[0] in ("event", "district") and _YEAR.match(parts[1]):
        return int(parts[1][:4])
    return None


def object_name(path: str) -> str:
    """The object holding `path`'s body, relative to the recording's location."""
    return f"{path}.json"


class _Folder:
    """A local folder as a store of named objects."""

    def __init__(self, root: str) -> None:
        self.root = Path(root)

    def read(self, name: str) -> bytes:
        return (self.root / name).read_bytes()

    def write(self, name: str, data: bytes) -> None:
        file = self.root / name
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(data)


class _Prefix:
    """A prefix of a bucket with google-cloud-storage's `Bucket` surface."""

    def __init__(self, bucket: Any, prefix: str) -> None:
        self.bucket = bucket
        self.prefix = prefix if prefix == "" or prefix.endswith("/") else prefix + "/"

    def read(self, name: str) -> bytes:
        return self.bucket.blob(self.prefix + name).download_as_bytes()

    def write(self, name: str, data: bytes) -> None:
        blob = self.bucket.blob(self.prefix + name)
        blob.upload_from_string(data, content_type="application/json")


def _store(location: str, bucket: Any = None, project: Optional[str] = None) -> Any:
    """`project` is the Google project a `gs://` location's bucket is reached in: the rig's
    `PROJECT_ID`, which every step run from the rig passes (`--project`). A part running in
    Cloud Run (the stand-in, the conductor) passes none: Google's client takes the project the
    part runs in."""
    if not location.startswith("gs://"):
        return _Folder(location)
    name, _, prefix = location[len("gs://"):].partition("/")
    if bucket is None:
        from google.cloud import storage

        bucket = storage.Client(project=project).bucket(name)
    return _Prefix(bucket, prefix)


def write(location: str, manifest: Manifest, bodies: Mapping[str, bytes], bucket: Any = None,
          project: Optional[str] = None) -> None:
    """Writes a recording: every body, then the manifest (so a manifest names only bodies
    already written). `bucket` stands in for the `gs://` location's bucket in tests; `project`
    as `_store`'s."""
    if set(bodies) != set(manifest.paths):
        raise ValueError("the manifest and the bodies name different paths")
    for path, body in bodies.items():
        if sha256(body) != manifest.paths[path].sha256:
            raise ValueError(f"{path}: the body does not match the manifest's SHA-256")
    store = _store(location, bucket, project)
    items = sorted(bodies.items())
    with ThreadPoolExecutor(max_workers=16) as pool:
        list(pool.map(lambda item: store.write(object_name(item[0]), item[1]), items))
    store.write(MANIFEST, manifest.to_json())


class Recording:
    """A recording opened for reading. A path is TBA's API path without its prefix, e.g.
    `event/2026txhou/matches`."""

    manifest: Manifest

    def __init__(self, manifest: Manifest, bodies: Dict[str, bytes]) -> None:
        for path, entry in manifest.paths.items():
            if path not in bodies:
                raise ValueError(f"the recording names {path} but holds no object for it")
            if sha256(bodies[path]) != entry.sha256:
                raise ValueError(f"{path}: the object does not match the manifest's SHA-256")
        self.manifest = manifest
        self._bodies = {p: bodies[p] for p in manifest.paths}
        self._parsed: Dict[str, Any] = {}
        # What readers derive from the recording once (the stand-in's timeline per event).
        self.memo: Dict[Any, Any] = {}

    @classmethod
    def open(cls, location: str, bucket: Any = None, project: Optional[str] = None) -> "Recording":
        """Opens the recording at `location`: a `gs://bucket/prefix/` address or a local
        folder. Raises when its manifest is missing or names a path whose object is absent
        or whose bytes do not match their SHA-256. `bucket` stands in for the `gs://`
        location's bucket in tests; `project` as `_store`'s."""
        store = _store(location, bucket, project)
        manifest = Manifest.from_json(store.read(MANIFEST))
        paths = sorted(manifest.paths)
        with ThreadPoolExecutor(max_workers=16) as pool:
            bodies = dict(zip(paths, pool.map(lambda p: store.read(object_name(p)), paths)))
        return cls(manifest, bodies)

    def answer(self, path: str) -> Optional[Tuple[int, bytes]]:
        """TBA's recorded status and body for `path`; None when the recording does not hold
        it (the stand-in's 422). A recorded 404 is `(404, body)`."""
        entry = self.manifest.paths.get(path)
        if entry is None:
            return None
        return entry.status, self._bodies[path]

    def paths(self) -> List[str]:
        """Every recorded path, sorted."""
        return sorted(self.manifest.paths)

    def json(self, path: str) -> Any:
        """The recorded 200 body of `path`, parsed once. Raises KeyError for a path not
        recorded and ValueError for one recorded with another status."""
        if path not in self._parsed:
            status, body = self.answer(path) or (None, b"")
            if status is None:
                raise KeyError(f"the recording does not hold {path}")
            if status != 200:
                raise ValueError(f"{path} is recorded with status {status}")
            self._parsed[path] = json.loads(body)
        return self._parsed[path]


def manifest_of(season: int, fetched_at: str, recorder: str, answer_ms: Tuple[int, ...],
                answers: Mapping[str, Tuple[int, bytes]]) -> Manifest:
    """The manifest of `answers` (path to status and body)."""
    return Manifest(season, fetched_at, recorder, tuple(answer_ms),
                    {p: PathEntry(s, sha256(b)) for p, (s, b) in answers.items()})


Fetch = Callable[[str], Tuple[int, bytes, int]]
