"""The run lines: one Sentry log line at the start and one at the finish of
every run of the failure record, one each interval while it is open (a
progress line), and one for a run skipped because the
pipeline lock was held (the design,
docs/superpowers/specs/2026-12-15-pipeline-run-lines-design.md).

This module builds a line's message and attributes from a ``Run``; the run
(``src/failures/__init__.py``) decides when, and ``sentry.run_line`` sends it
(scrubbed, under its daily ceiling). Nothing here reads a store or the
network: the process facts are the clock, ``getrusage`` and one cgroup file
read once.
"""

import resource
import time
from typing import Any, Dict, List, Optional, Tuple

from src.failures import figures

# The run's limit for sources without a scheduler deadline or a lateness
# window: the Cloud Run job's task timeout (`make reprocess-year`,
# docs/superpowers/rig/deploy/Makefile, --task-timeout 3600).
REPROCESS_LIMIT_S = 3600

# A run that used this share of its limit records the note ``run-slow``.
# Evidence in the design ("Leading indicators").
SLOW_SHARE: Dict[str, float] = {"tick": 0.15}
SLOW_SHARE_DEFAULT = 0.5
# The process's peak memory as a share of the container's limit that
# records ``memory-high``.
MEMORY_SHARE = 0.75
# Store retries (R2) and retried answers (Google's storage) in one run that
# record ``store-retrying``: at least this many, and at least this share of
# the run's calls.
STORE_RETRIES = 5
STORE_RETRY_SHARE = 0.01
# Objects the blob collection found to delete that record
# ``collection-backlog``: deleting them alone takes about half its limit at
# the rate measured on Tue 12-15 (76,702 objects in 65 minutes).
COLLECTION_BACKLOG = 20000

TRENDS = ("run-slow", "memory-high", "store-retrying", "collection-backlog")

_PROCESS_T0 = time.monotonic()
_runs_started = 0


def limit_s(source: Any) -> int:
    """A source's limit: its scheduler's attempt deadline, else its lateness
    window, else the reprocess job's task timeout."""
    if source.deadline_s is not None:
        return int(source.deadline_s)
    if source.late.get("rule") == "change-seen":
        return int(source.late["minutes"]) * 60
    return REPROCESS_LIMIT_S


def started_one() -> Tuple[int, bool]:
    """Seconds since this process started, and whether this is its first
    run (a cold start explains a slow run)."""
    global _runs_started
    _runs_started += 1
    return int(time.monotonic() - _PROCESS_T0), _runs_started == 1


def rss_peak_mb() -> int:
    """This process's peak resident memory (Linux reports KiB)."""
    return int(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024)


_CGROUP_FILES = ("/sys/fs/cgroup/memory.max", "/sys/fs/cgroup/memory/memory.limit_in_bytes")
_limit: List[Optional[int]] = []


def _read_limit(path: str) -> Optional[int]:
    try:
        with open(path) as f:
            text = f.read().strip()
    except FileNotFoundError:
        return None
    if not text.isdigit() or int(text) >= 1 << 60:
        return None  # "max", or cgroup v1's "no limit"
    return int(text) // (1024 * 1024)


def mem_limit_mb() -> Optional[int]:
    """The container's memory limit, read once; None where no cgroup file
    names one (the line then carries no limit and no share)."""
    if not _limit:
        found = [m for m in (_read_limit(p) for p in _CGROUP_FILES) if m is not None]
        _limit.append(found[0] if found else None)
    return _limit[0]


# --- the message -----------------------------------------------------------------

_PHRASES = {
    "read-failed": "could not read {s}",
    "write-failed": "could not write {s}",
    "render-failed": "could not build {s}",
    "snapshot-unreadable": "could not read the {s} snapshot",
    "live-copy-behind": "the live copies are behind",
    "health-check-failed": "health checks failed for {s}",
    "tba-rejected": "TBA refused the key",
    "tba-unreadable": "could not read TBA's answer for {s}",
    "tba-gone": "TBA no longer has {s}",
    "run-failed": "run failed{for_s}",
}


def phrase(kind: str, subject: Optional[str]) -> str:
    s = "it" if subject is None else subject
    for_s = "" if subject is None else f" for {subject}"
    return _PHRASES[kind].format(s=s, for_s=for_s)


def _n(value: float) -> str:
    return f"{int(value):,}"


def summary(source: str, f: Dict[str, float], season: Optional[int]) -> str:
    """What the run did, in a few words."""

    def g(name: str) -> float:
        return f.get(name, 0)
    if source == "tick":
        if g("idle"):
            return "idle, nothing probed"
        probes = f"{_n(g('probes'))} probe{'' if g('probes') == 1 else 's'}"
        if not g("probes_changed"):
            return f"{probes}, nothing changed"
        return f"{probes}, {_n(g('probes_changed'))} changed, {_n(g('scheduled'))} started"
    if source in ("cycle-current", "cycle-trailing"):
        kind = "full" if g("full") else "partial"
        return f"{kind}, {_n(g('files_written'))} files written of {_n(g('files_built'))} built"
    if source == "job-blob-collection":
        return (
            f"{_n(g('objects_deleted'))} of {_n(g('objects_listed'))} objects deleted, "
            f"{_n(g('backlog_left'))} left"
        )
    if source == "job-tba-sweep":
        return f"season {season}: {_n(g('paths_checked'))} paths checked, {_n(g('paths_changed'))} changed"
    if source == "job-team-refresh":
        return f"{_n(g('teams_changed'))} of {_n(g('teams_read'))} teams changed"
    if source == "job-icon-update":
        return (
            f"{_n(g('icon_files_written'))} icon files and "
            f"{_n(g('icon_sheets_written'))} sheets written"
        )
    return f"season {season}: {_n(g('files_written'))} files written"


def start_message(source: str, trigger: str, season: Optional[int]) -> str:
    return f"{source} started ({trigger})" + ("" if season is None else f", season {season}")


def progress_message(source: str, seconds: float, f: Dict[str, float], season: Optional[int]) -> str:
    """``cycle-current running for 120 s: full, 300 files written of 900
    built``: what the run has done so far."""
    return f"{source} running for {int(round(seconds))} s: {summary(source, f, season)}"


def finish_message(
    source: str,
    outcome: str,
    seconds: float,
    f: Dict[str, float],
    season: Optional[int],
    failures_seen: List[Tuple[str, Optional[str]]],
    notes_seen: List[str],
    stopped_by: Optional[str],
) -> str:
    """``tick finished in 14 s: 2 probes, nothing changed``; ``cycle-current
    stopped after 212 s: could not write manifest.json``."""
    s = int(round(seconds))
    if outcome == "ok":
        text = f"{source} finished in {s} s: {summary(source, f, season)}"
    else:
        verb = "failed" if outcome == "failed" else "stopped"
        named = [(k, sub) for k, sub in failures_seen if k != "run-failed"]
        if named:
            what = phrase(*named[0]) + ("" if len(named) == 1 else f" and {len(named) - 1} more")
        elif stopped_by is not None:
            what = stopped_by
        elif failures_seen:
            what = phrase(*failures_seen[0])
        else:
            what = "no failure recorded"
        text = f"{source} {verb} after {s} s: {what}"
    if notes_seen:
        text += f" (notes: {', '.join(notes_seen)})"
    return text


def kinds_text(entries: Dict[Tuple[str, Optional[str]], Dict[str, Any]]) -> str:
    """``write-failed:1,render-failed:3``: each kind and its calls."""
    totals: Dict[str, int] = {}
    for (kind, _), e in entries.items():
        totals[kind] = totals.get(kind, 0) + int(e["count"])
    return ",".join(f"{k}:{n}" for k, n in sorted(totals.items()))


def trends(source: str, attrs: Dict[str, Any]) -> List[str]:
    """The leading indicators a finish line's figures cross."""
    out = []
    share = attrs.get("limit_share")
    if share is not None and share >= SLOW_SHARE.get(source, SLOW_SHARE_DEFAULT):
        out.append("run-slow")
    mem = attrs.get("mem_share")
    if mem is not None and mem >= MEMORY_SHARE:
        out.append("memory-high")
    retries = attrs["r2_retries"] + attrs["gcs_faults"]
    calls = attrs["r2_calls"] + attrs["gcs_calls"]
    if retries >= STORE_RETRIES and retries >= STORE_RETRY_SHARE * calls:
        out.append("store-retrying")
    if attrs.get("objects_stale", 0) >= COLLECTION_BACKLOG:
        out.append("collection-backlog")
    return out


def figure_attributes(source: str, counted: Dict[str, float]) -> Dict[str, float]:
    out: Dict[str, float] = {name: 0 for name in figures.SOURCE_FIGURES[source]}
    out.update(counted)
    return out
