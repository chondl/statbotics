"""The watcher's two record files of a day, in parts (the design details, "Interfaces
between the units", the watcher and the rehearsal).

- ``seen``: one line per change first seen, ``{"path": <TBA path>, "seen_ms": <ms>}``;
- ``written``: one line per row committed, ``{"row": "<table>/<key>", "committed_ms": <ms>}``,
  or per prepared file made readable at its fixed address, ``{"path": <logical path>,
  "purged_ms": <ms>}`` (when the purge naming it was accepted; with no starter to purge,
  when its fixed address was written). Only each change's own rows and files are listed.

Each cycle that has lines, and the drain at a stop or freeze, writes them as one part of
its own, ``watcher/{year}/{name}/{at_ms:013d}-{part:06d}.jsonl`` (``part``: the writer's
count of flushes, so two flushes at one moment name two parts), written once and never
again (conditional on the key being absent), so a cycle's cost does not grow with the day. A
reader lists the parts and joins them in key order (``read``), which is the order they were
written in.
"""

from typing import Any, List

SEEN = "seen"
WRITTEN = "written"
NAMES = (SEEN, WRITTEN)


def prefix(year: int, name: str) -> str:
    return f"watcher/{year}/{name}/"


def part_key(year: int, name: str, at_ms: int, part: int) -> str:
    return f"{prefix(year, name)}{at_ms:013d}-{part:06d}.jsonl"


def read(bucket: Any, year: int, name: str) -> List[bytes]:
    """Every part of ``name`` of ``year`` in a bucket with the ``FakeMirror``/``R2Mirror``
    surface (``list``, ``get``), in key order."""
    keys = sorted(k for k, _ in bucket.list(prefix(year, name)) if k.endswith(".jsonl"))
    out = []
    for key in keys:
        body = bucket.get(key)
        if body is None:
            raise FileNotFoundError(f"{key} was listed and is gone")
        out.append(body)
    return out
