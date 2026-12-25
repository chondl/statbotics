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

import os
import re
import resource
import time
from typing import Any, Dict, List, Optional, Tuple, Union

from src.failures import figures

# The run's limit for sources without a scheduler deadline or a lateness
# window: each Cloud Run job's own task timeout
# (docs/superpowers/rig/deploy/Makefile: `make reprocess-year`'s
# --task-timeout 3600; `make row-store-fill` and `make replay-match-day`, the
# third argument of make_row_store_job). The replay of a match day may run six
# hours; judged against the reprocess job's hour it would read as run-slow.
REPROCESS_LIMIT_S = 3600
JOB_LIMIT_S: Dict[str, int] = {
    "job-reprocess": REPROCESS_LIMIT_S,
    "job-row-store-fill": 3600,
    "job-replay": 21600,
    # `make fill-season-figures`, its --task-timeout.
    "job-season-figures-fill": 3600,
    # The watcher's run is a day of cycles; the nightly pass's container is given 30
    # minutes (about 10 believed); the starter's record holds no run of the backend's.
    "watcher": 86400,
    "watcher-nightly": 1800,
    "starter": 60,
    # A past-season run's container (the grant's `past-{Y}-{serial}`, at NIGHTLY_INSTANCE_TYPE)
    # has no run time limit: the starter sets only its instance type and keeps it running
    # (watcher-starter/src/instance.ts KEEP_MS is an inactivity time-out, renewed by every
    # cycle's call), and it runs until the process exits. It does the work of Google's
    # reprocess job, so it is judged against that job's task timeout: `run-slow` past half.
    "past-season-run": REPROCESS_LIMIT_S,
    # The adoption and the return job (writer_switch.py's one-off Cloud Run jobs), each given
    # at most its step's bound as --task-timeout (WRITER_SWITCH_ADOPT_S, WRITER_SWITCH_RETURN_S).
    "writer-switch-jobs": 1800,
}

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
    window, else its Cloud Run job's task timeout."""
    if source.deadline_s is not None:
        return int(source.deadline_s)
    if source.late.get("rule") == "change-seen":
        return int(source.late["minutes"]) * 60
    return JOB_LIMIT_S[source.name]


def started_one() -> Tuple[int, bool]:
    """Seconds since this process started, and whether this is its first
    run (a cold start explains a slow run)."""
    global _runs_started
    _runs_started += 1
    return int(time.monotonic() - _PROCESS_T0), _runs_started == 1


class Unread:
    """A process figure that could not be read: left out of the finish line,
    which names it in ``unread`` and its message, so the gap is seen in the
    line itself. Never a run's failure: a run line never changes what a run
    does (the design, "What a line never does")."""

    def __repr__(self) -> str:
        return "UNREAD"


UNREAD = Unread()


def _not_read(name: str, why: str) -> None:
    print(f"RUN FIGURE {name} not read: {why}")


def rss_peak_mb() -> Union[int, Unread]:
    """This process's peak resident memory (Linux reports KiB), or UNREAD
    when the system does not give it."""
    try:
        usage = resource.getrusage(resource.RUSAGE_SELF)
    except OSError as e:
        _not_read("rss_peak_mb", f"getrusage: {type(e).__name__}")
        return UNREAD
    return int(usage.ru_maxrss / 1024)


_CGROUP_FILES = ("/sys/fs/cgroup/memory.max", "/sys/fs/cgroup/memory/memory.limit_in_bytes")
_limit: List[Union[int, None, Unread]] = []
_DIGITS = re.compile(rb"[0-9]+")


def _read_limit(path: str) -> Union[int, None, Unread]:
    """The limit one cgroup file names in MiB; None for no limit (v2's
    ``max``, v1's huge number); UNREAD for a file that exists and cannot be
    read or does not hold a limit."""
    try:
        with open(path, "rb") as f:
            raw = f.read().strip()
    except OSError as e:
        _not_read("mem_limit_mb", f"{path}: {type(e).__name__}")
        return UNREAD
    if raw == b"max":
        return None
    if not _DIGITS.fullmatch(raw):
        _not_read("mem_limit_mb", f"{path}: not a number of bytes")
        return UNREAD
    n = int(raw)
    if n >= 1 << 60:
        return None
    return n // (1024 * 1024)


def _find_limit() -> Union[int, None, Unread]:
    for path in _CGROUP_FILES:
        if os.path.exists(path):
            return _read_limit(path)
    _not_read("mem_limit_mb", "no cgroup memory file")
    return UNREAD


def mem_limit_mb() -> Union[int, None, Unread]:
    """The container's memory limit in MiB, read once from the first cgroup
    file that exists; None where it names no limit (the line then carries no
    limit and no share); UNREAD where none could be read."""
    if not _limit:
        _limit.append(_find_limit())
    return _limit[0]


def process_figures() -> Dict[str, Any]:
    """The process's figures for a finish line: ``rss_peak_mb``, and
    ``mem_limit_mb`` with ``mem_share`` where the cgroup names a limit; a
    figure that could not be read is left out and named in ``unread``."""
    out: Dict[str, Any] = {}
    unread: List[str] = []
    rss = rss_peak_mb()
    if isinstance(rss, Unread):
        unread.append("rss_peak_mb")
    else:
        out["rss_peak_mb"] = rss
    limit = mem_limit_mb()
    if isinstance(limit, Unread):
        unread.append("mem_limit_mb")
    elif limit is not None:
        out["mem_limit_mb"] = limit
        if not isinstance(rss, Unread):
            out["mem_share"] = round(rss / limit, 3)
    if unread:
        out["unread"] = ",".join(unread)
    return out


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
    "row-store-failed": "the row store did not take {s}",
    "row-store-differs": "the row store differs for {s}",
    "row-store-owed": "the row store has been owed {s} for over {bound}",
    "run-failed": "run failed{for_s}",
    "watcher-behind": "{s} was written late",
    "watcher-differs": "{s} differs from the whole season",
    "watcher-blind": "no answer about {s}",
    "watcher-lease-lost": "another writer wrote {s}",
    "purge-failed": "the purge of {s} was not taken",
    "requests-refused": "the request list {s} was refused whole",
    "request-refused": "a past-season run of {s}, a live season, was dropped",
    "past-refused": "a past-season result was refused by {s}",
    "past-run-ended": "the past-season run of {s} ended without its result",
}

# The bound a row-store-owed failure was judged by, from its subject (send.overdue): a
# live entry's changed rows (``row_store/{entry}/changed``) past send.OWED_LIVE_S, any
# other debt (``row_store/{entry}``) past send.OWED_MAX_S. A test keeps them equal.
OWED_BOUNDS = {"changed": "15 min", "debt": "26 h"}


def owed_bound(subject: Optional[str]) -> str:
    """The bound a ``row-store-owed`` with this subject was judged by, in words."""
    return OWED_BOUNDS["changed" if subject is not None and subject.endswith("/changed") else "debt"]


def phrase(kind: str, subject: Optional[str]) -> str:
    s = "it" if subject is None else subject
    for_s = "" if subject is None else f" for {subject}"
    return _PHRASES[kind].format(s=s, for_s=for_s, bound=owed_bound(subject))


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
