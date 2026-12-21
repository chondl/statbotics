"""The recording of a season (the match-day rehearsal's design, "The recording"): TBA's
answers for every path the pipeline asks, byte for byte with their status.

Its form, under a location (`gs://statbotics-matchday-inputs/recordings/{season}/` or a
local folder such as `backend/tests/data/matchday/2026-03-21/`):

- `manifest.json`: `{"season", "fetched_at", "recorder", "answer_ms": [...],
  "paths": {path: {"status", "sha256"}}}`;
- one object per path, `{path}.json`, holding the answer's bytes.

Signatures only (step 0); unit S writes the bodies.
"""
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple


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


class Recording:
    """A recording opened for reading. A path is TBA's API path without its prefix, e.g.
    `event/2026txhou/matches`."""

    manifest: Manifest

    @classmethod
    def open(cls, location: str) -> "Recording":
        """Opens the recording at `location`: a `gs://bucket/prefix/` address or a local
        folder. Raises when its manifest is missing or names a path whose object is absent
        or whose bytes do not match their SHA-256."""
        raise NotImplementedError("unit S")

    def answer(self, path: str) -> Optional[Tuple[int, bytes]]:
        """TBA's recorded status and body for `path`; None when the recording does not hold
        it (the stand-in's 422). A recorded 404 is `(404, body)`."""
        raise NotImplementedError("unit S")

    def paths(self) -> List[str]:
        """Every recorded path, sorted."""
        raise NotImplementedError("unit S")
