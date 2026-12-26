"""The containers' watcher's cycle lines, read from the rehearsal's Sentry project, and the
short measurement's figures made from them (DEPLOY.md §12, "The short measurement").

Each cycle sends one line (`src/watcher/lines.py`): its seconds and each step's (`ask_s`,
`compute_s`, `plan_s`, `build_s`, `render_s`, `handover_s`), the rows and files written, the
rows writer's send seconds (`rows_send_s`), the rebuild's seconds (`rebuild_s`, the same on
every line of one process) and the memory of the watcher and of its upload process. A
process numbers its cycles from 1, so a line whose number does not follow the line before,
or whose rebuild differs, begins another start.

`read` takes the lines as `matchday.run_lines.read` takes the finish lines (the same host,
organisation and token, never printed). `starts` groups them; `summary` prints, per start
and over all, each step's median and largest, the send's rows a second, and the peaks of
memory by process.
"""
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Sequence, Tuple, Union

from matchday.run_lines import MAX_PAGES, PAGE, TIMEOUT_S, USER_AGENT, Get, Missing

STEPS = ("ask_s", "compute_s", "plan_s", "build_s", "render_s", "handover_s")
NUMBERS = ("cycle", "cycle_s", "changes", "scores_seen", "rows_upserted", "files_written", "rows_send_s", "rebuild_s",
           "watcher_rss_mb", "watcher_peak_mb", "upload_rss_mb", "upload_peak_mb", "behind_s", "upload_queue") + STEPS
FIELDS = ["timestamp", "release"] + [f"tags[{n},number]" for n in NUMBERS]


@dataclass(frozen=True)
class CycleLine:
    """One cycle line; a figure an older watcher's line does not carry is None."""

    at: datetime
    figures: Dict[str, Optional[float]]

    def __getitem__(self, name: str) -> Optional[float]:
        return self.figures[name]


def line_from_row(row: Dict[str, Any]) -> CycleLine:
    at = datetime.fromisoformat(row["timestamp"].replace("Z", "+00:00")).astimezone(timezone.utc)
    return CycleLine(at, {n: row[f"tags[{n},number]"] for n in NUMBERS})


def read(project: str, period: Tuple[datetime, datetime], token: Optional[str], host: str, org: str,
         get: Get) -> Union[List[CycleLine], Missing]:
    """Every cycle line of `project` sent within `period` (wall times), oldest first."""
    if not token:
        return Missing("SENTRY_AUTH_TOKEN is not set")
    base = host.rstrip("/") + "/api/0/"
    headers = {"Authorization": f"Bearer {token}", "Accept": "application/json", "User-Agent": USER_AGENT}
    answer = get(f"{base}organizations/{org}/projects/", headers=headers, timeout=TIMEOUT_S)
    if answer.status_code != 200:
        return Missing(f"Sentry answered {answer.status_code} to the list of projects")
    ids = {p["slug"]: str(p["id"]) for p in answer.json()}
    if project not in ids:
        return Missing(f"Sentry has no project {project}")
    rows: List[Dict[str, Any]] = []
    for page in range(MAX_PAGES):
        query = {
            "dataset": "logs", "field": FIELDS, "project": [ids[project]], "query": "source:watcher event:cycle",
            "sort": "timestamp", "per_page": str(PAGE), "sampling": "HIGHEST_ACCURACY",
            "start": period[0].strftime("%Y-%m-%dT%H:%M:%SZ"), "end": period[1].strftime("%Y-%m-%dT%H:%M:%SZ"),
            "cursor": f"0:{page * PAGE}:0",
        }
        answer = get(f"{base}organizations/{org}/events/", headers=headers, params=query, timeout=TIMEOUT_S)
        if answer.status_code != 200:
            return Missing(f"Sentry answered {answer.status_code} to page {page + 1} of the cycle lines")
        data = answer.json()["data"]
        rows += data
        if len(data) < PAGE:
            return sorted((line_from_row(r) for r in rows), key=lambda x: x.at)
    return Missing(f"more than {MAX_PAGES * PAGE:,} cycle lines in the run; the rest were not read")


def starts(lines: Sequence[CycleLine]) -> List[List[CycleLine]]:
    """The lines by start: a new start where the cycle number does not follow the last one's
    or the rebuild's seconds change."""
    out: List[List[CycleLine]] = []
    for line in lines:
        last = out[-1][-1] if out else None
        if last is None or line["cycle"] != last["cycle"] + 1 or line["rebuild_s"] != last["rebuild_s"]:
            out.append([line])
        else:
            out[-1].append(line)
    return out


def _spread(values: List[float]) -> str:
    if not values:
        return "none"
    ordered = sorted(values)
    median = ordered[(len(ordered) - 1) // 2]
    return f"p50={median:.2f} max={ordered[-1]:.2f}"


def _known(lines: Sequence[CycleLine], name: str) -> List[float]:
    return [float(v) for v in (line[name] for line in lines) if v is not None]


def send_rate(lines: Sequence[CycleLine]) -> Optional[float]:
    """The rows writer's rows a second over the lines: rows upserted over send seconds."""
    rows = sum(_known(lines, "rows_upserted"))
    seconds = sum(_known(lines, "rows_send_s"))
    return None if seconds <= 0 else rows / seconds


def figures(lines: Sequence[CycleLine], title: str) -> List[str]:
    """One start's figures (or all starts'): cycles with a change, each step's median and
    largest over them, whole cycles, the send's rows a second, and memory peaks."""
    working = [line for line in lines if line["changes"]]
    out = [f"{title}: {len(lines)} cycles, {len(working)} with a change"]
    for name in ("cycle_s",) + STEPS:
        out.append(f"  {name} {_spread(_known(working, name))}")
    computed = [line for line in working if line["compute_s"]]
    out.append(f"  compute_s where the season was computed {_spread(_known(computed, 'compute_s'))}")
    for name in ("rows_upserted", "files_written"):
        out.append(f"  {name} {_spread(_known(working, name))}")
    rate = send_rate(lines)
    out.append(f"  send {'none timed' if rate is None else f'{rate:.0f} rows a second'}"
               f" (rows {sum(_known(lines, 'rows_upserted')):.0f} over {sum(_known(lines, 'rows_send_s')):.1f} s)")
    for name in ("watcher_peak_mb", "upload_peak_mb"):
        known = _known(lines, name)
        out.append(f"  {name} " + (f"{max(known):.0f}" if known else "not on the lines"))
    return out


def summary(lines: Union[List[CycleLine], Missing]) -> List[str]:
    """The short measurement's section of the report."""
    if isinstance(lines, Missing):
        return [f"cycle lines: none read ({lines.why})"]
    groups = starts(lines)
    out = [f"cycle lines: {len(lines)} in {len(groups)} start{'s' if len(groups) != 1 else ''}"]
    for i, group in enumerate(groups, 1):
        first = group[0]
        rebuild = first["rebuild_s"]
        out += figures(group, f"start {i} at {first.at.strftime('%Y-%m-%dT%H:%M:%SZ')},"
                              f" rebuild {'unknown' if rebuild is None else f'{rebuild:.1f} s'}")
    if len(groups) > 1:
        out += figures(lines, "all starts")
    return out
