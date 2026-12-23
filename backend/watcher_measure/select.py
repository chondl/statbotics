"""Which objects the R2 writes use, and where they go. Pure functions, tested in
tests/test_watcher_measure.py."""
import re
from typing import Dict

# The qualification score of the per-score work (2026mibkn_qm32, 13:29 PT) changed 2,200
# files: 342 other events' files, 1,837 team files (the six teams' and 1,831 others'), and 21
# season files (the season list, its parts and top-100 file, events, home, Upcoming and the
# record files). A set of the same make is drawn from a full render.
QUAL_EVENTS = 342
QUAL_TEAMS = 1837
QUAL_OTHERS = 21
QUAL_FILES = QUAL_EVENTS + QUAL_TEAMS + QUAL_OTHERS
assert QUAL_FILES == 2200

# An instance label and a set name: lower-case letters, digits and dashes only.
LABEL = re.compile(r"[a-z0-9][a-z0-9-]{0,40}")


def kind(path: str) -> str:
    """`event`, `team` or `other`, by a rendered file's logical path."""
    head = path.split("/", 1)[0]
    if head == "event":
        return "event"
    if head == "team":
        return "team"
    return "other"


def qualification_like(files: Dict[str, bytes]) -> Dict[str, bytes]:
    """2,200 files of a full render, made like the qualification score's changed set: the
    first 342 event files and the first 1,837 team files by path, and the 21 largest other
    files (the season files are the large ones). Raises when the render holds too few."""
    by_kind: Dict[str, list] = {"event": [], "team": [], "other": []}
    for path in sorted(files):
        by_kind[kind(path)].append(path)
    want = {"event": QUAL_EVENTS, "team": QUAL_TEAMS, "other": QUAL_OTHERS}
    for k, n in want.items():
        if len(by_kind[k]) < n:
            raise ValueError(f"the render holds {len(by_kind[k])} {k} files, fewer than the {n} the set needs")
    others = sorted(by_kind["other"], key=lambda p: (-len(files[p]), p))[:QUAL_OTHERS]
    chosen = by_kind["event"][:QUAL_EVENTS] + by_kind["team"][:QUAL_TEAMS] + others
    return {p: files[p] for p in chosen}


def check_prefix(prefix: str, root: str) -> str:
    """`prefix`, refused unless it is `root` or under it: what the measurement lists and
    deletes never leaves its own prefix."""
    if not root.endswith("/") or not prefix.startswith(root) or ".." in prefix.split("/"):
        raise ValueError(f"refused: {prefix!r} is not under {root!r}")
    return prefix


def r2_keys(prefix: str, instance: str, set_name: str, files: Dict[str, bytes]) -> Dict[str, bytes]:
    """Each file at `{prefix}{instance}/{set_name}/{path}.bin`, its path's `:` made `/`.
    `prefix` must be `measure/`'s kind (ending in `/`); labels are checked so no key leaves it."""
    if not prefix.endswith("/") or prefix.startswith("/"):
        raise ValueError(f"refused prefix {prefix!r}")
    for label in (instance, set_name):
        if not LABEL.fullmatch(label):
            raise ValueError(f"refused label {label!r}")
    out = {}
    for path, data in files.items():
        clean = path.replace(":", "/")
        if clean.startswith("/") or ".." in clean.split("/"):
            raise ValueError(f"refused path {path!r}")
        out[f"{prefix}{instance}/{set_name}/{clean}.bin"] = data
    return out
