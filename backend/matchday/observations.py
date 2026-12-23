"""The observations of a run (the match-day rehearsal's design, "The observations").

The conductor writes them under `runs/{run}/` in the inputs bucket; the report reads them.
Google's objects cannot be appended to, so each file but `run.json` is a folder of parts,
`runs/{run}/{file}/{sequence:06}.jsonl`, each part holding at most one minute's lines and
written whole; a reader joins the parts in order. `run.json` is one object, written whole
(again whenever it changes: at the start and when the run stops).

Times are ISO 8601 strings in UTC ending in `Z`; a wall time is the real clock's, a
rehearsal time the rehearsal clock's (`src/clock.py`).

`bucket` is anything with google-cloud-storage's `Bucket` surface as used here:
`bucket.blob(name).upload_from_string(data, content_type=...)`, `bucket.list_blobs(prefix=)`
and `blob.download_as_bytes()` (the real bucket, or `tests/fake_gcs.py`'s).
"""
import json
from dataclasses import asdict, dataclass, fields
from typing import Any, Callable, Dict, Generic, List, Optional, Tuple, Type, TypeVar

# One line of each part-folder file.


@dataclass(frozen=True)
class Tick:
    """A tick or a daily job the conductor sent. `route` is the path sent; `http` the HTTP
    status, None when no answer came within the time-out; `status` and `reason` the gate's
    answer (`skipped`, `pipeline-busy`, …), None when the answer held none; `seconds` how
    long the answer took."""

    wall: str
    rehearsal: str
    route: str
    http: Optional[int]
    status: Optional[str]
    reason: Optional[str]
    seconds: float


@dataclass(frozen=True)
class Request:
    """A request of the client load. `kind` is one of `KINDS`; `client` the client id it was
    sent as; `size` `ordinary` or `bulk` (the API Worker's classes); `status` the HTTP status,
    None when no answer came; `cached` true when the answer carried no row store headers;
    `queued` true when the limits held it in their queue.

    `wall` is when the request was due (its planned time) and `seconds` runs from then to its
    answer, so a load generator that fell behind shows as slowness; `late_s` is how long after
    it was due it was sent, and `loop_late_s` how much of that the conductor's own loop was
    held before handing it to a thread (the rest it waited for a free thread). `error` names the class of the transport error when no answer
    came (a time-out, a failed connection, a body cut off), else None."""

    wall: str
    kind: str
    client: str
    size: str
    path: str
    status: Optional[int]
    seconds: float
    cached: bool
    queued: bool
    late_s: float
    loop_late_s: float
    error: Optional[str]


@dataclass(frozen=True)
class Score:
    """An appearance at the stand-in and when the API first showed it. `correction` is true
    for a correction's appearance; `visible_wall` None when the watch ended at 30 minutes
    without it; `polls` the watch's polls."""

    match: str
    correction: bool
    appeared_wall: str
    appeared_rehearsal: str
    visible_wall: Optional[str]
    polls: int


@dataclass(frozen=True)
class Publish:
    """A publish seen at the row store (`/_row-store/main/meta` read every 5 s):
    `opened_seen_wall` the first read whose `writing` equals it, `committed_at` the row
    store's commit time, None when it was never seen committed."""

    publish: int
    opened_seen_wall: str
    committed_at: Optional[str]


@dataclass(frozen=True)
class RunInfo:
    """`run.json`. `window` is the day's window `[from, to]` in UTC; `plan` the run's
    `CLOCK_PLAN` and `disturbances` its `STAND_IN_DISTURBANCES`, each as their JSON value;
    `real_pace_hours` `[from, to]` in rehearsal time; `daily_jobs_not_sent` the daily jobs
    in the window that read paths outside the recording; `stopped` why the run stopped
    before the plan's end, None while it runs or when it ran to the end. `pipeline` is where
    the rehearsal pipeline runs (the command's `PIPELINE`: `google`, and in phase 4
    `cloudflare`), which decides whether its publishes send within a budget;
    `pipeline_host` its address. `left_out_later_season` counts the recorded requests left
    out because they name a season after the rehearsal's."""

    run: str
    day: str
    window: Tuple[str, str]
    release: str
    pipeline: str
    pipeline_host: str
    plan: Dict[str, Any]
    disturbances: Dict[str, Any]
    traffic_file: str
    multiplier: int
    left_out_later_season: int
    real_pace_hours: Tuple[str, str]
    daily_jobs_not_sent: Tuple[str, ...]
    stopped: Optional[str]


@dataclass(frozen=True)
class Change:
    """A change at the stand-in in a run of the watcher, and when the API and the prepared
    files first showed it (the watcher's design details, "The rehearsal's rules for the
    watcher"). `kind` is one of `CHANGE_KINDS`: a score's appearance, a correction's, a team
    list posted (`teams`) or a qualification schedule posted (`schedule`); `key` the match
    (a score, a correction) or the event (a posting); `stopped` true when it appeared in the
    stretch in which the watcher was stopped. `api_wall` and `file_wall` are None when that
    watch ended at 30 minutes without it. `file_via` is how a page reads the file (`live`:
    its live copy; `index`: through the index), `file_at` where the conductor read it
    (`edge`: the rehearsal's data address; `bucket`: the site bucket itself, in a run with no
    starter to purge)."""

    kind: str
    key: str
    event: str
    appeared_wall: str
    appeared_rehearsal: str
    stopped: bool
    api_wall: Optional[str]
    file_wall: Optional[str]
    file_via: str
    file_at: str
    api_polls: int
    file_polls: int


@dataclass(frozen=True)
class Control:
    """The conductor's stop or start of the watcher: `action` one of `CONTROL_ACTIONS`
    (`stop` and `start` around the stopped stretch, `restart` the deliberate restart),
    `status` the HTTP status of the call that did it (None when no answer came, or when the
    starter's calendar does it with no call), `detail` what was asked."""

    wall: str
    rehearsal: str
    action: str
    status: Optional[int]
    detail: str


KINDS = ("recorded", "written", "burst", "watch", "tick")
SIZES = ("ordinary", "bulk")
CHANGE_KINDS = ("score", "correction", "teams", "schedule")
CONTROL_ACTIONS = ("stop", "start", "restart")

L = TypeVar("L", Tick, Request, Score, Publish, Change, Control)

# Each part-folder file's name and its line type. `changes` and `controls` are a watcher
# run's; `ticks` and `scores` the tick's.
FILES: Dict[str, type] = {"ticks": Tick, "requests": Request, "scores": Score, "publishes": Publish,
                          "changes": Change, "controls": Control}
RUN_FILE = "run.json"
PART_S = 60


def run_prefix(run: str) -> str:
    return f"runs/{run}/"


def part_name(run: str, file: str, sequence: int) -> str:
    return f"{run_prefix(run)}{file}/{sequence:06d}.jsonl"


def _from_dict(cls: Type[Any], data: Dict[str, Any]) -> Any:
    names = {f.name for f in fields(cls)}
    if set(data) != names:
        raise ValueError(f"observations: a {cls.__name__} line with keys {sorted(data)}, not {sorted(names)}")
    tuples = {f.name for f in fields(cls) if str(f.type).startswith(("Tuple", "typing.Tuple"))}
    return cls(**{k: tuple(v) if k in tuples else v for k, v in data.items()})


def write_run(bucket: Any, info: RunInfo) -> None:
    body = json.dumps(asdict(info), separators=(",", ":"), sort_keys=True).encode("utf-8")
    bucket.blob(f"{run_prefix(info.run)}{RUN_FILE}").upload_from_string(body, content_type="application/json")


def read_run(bucket: Any, run: str) -> RunInfo:
    return _from_dict(RunInfo, json.loads(bucket.blob(f"{run_prefix(run)}{RUN_FILE}").download_as_bytes()))


class PartWriter(Generic[L]):
    """Writes one part-folder file: lines are held until the minute (of `wall_s`, the wall
    clock in seconds, injected) of the first held line has passed, then written whole as the
    next part. `flush()` writes what is held; call it at the run's end."""

    def __init__(self, bucket: Any, run: str, file: str, wall_s: Callable[[], float]) -> None:
        if file not in FILES:
            raise ValueError(f"observations: no file {file!r}; the files are {sorted(FILES)}")
        self.bucket, self.run, self.file, self.wall_s = bucket, run, file, wall_s
        self.sequence = 0
        self.held: List[L] = []
        self.opened_s: Optional[float] = None

    def add(self, line: L) -> None:
        if not isinstance(line, FILES[self.file]):
            raise TypeError(f"observations: a {type(line).__name__} line for the file {self.file}")
        now = self.wall_s()
        if self.held and self.opened_s is not None and now - self.opened_s >= PART_S:
            self.flush()
        if not self.held:
            self.opened_s = now
        self.held.append(line)

    def flush(self) -> None:
        if not self.held:
            return
        body = "".join(json.dumps(asdict(x), separators=(",", ":"), sort_keys=True) + "\n" for x in self.held)
        name = part_name(self.run, self.file, self.sequence)
        self.bucket.blob(name).upload_from_string(body.encode("utf-8"), content_type="application/x-ndjson")
        self.sequence += 1
        self.held = []
        self.opened_s = None


def read_file(bucket: Any, run: str, file: str) -> List[Any]:
    """Every line of a part-folder file, its parts joined in sequence order. A gap in the
    sequence raises: a part missing is evidence missing, never skipped."""
    cls = FILES[file]
    prefix = f"{run_prefix(run)}{file}/"
    names = sorted(b.name for b in bucket.list_blobs(prefix=prefix))
    expected = [part_name(run, file, i) for i in range(len(names))]
    if names != expected:
        raise ValueError(f"observations: the parts of {prefix} are not 000000 onwards without a gap: {names[:5]}…")
    out: List[Any] = []
    for name in names:
        for text in bucket.blob(name).download_as_bytes().decode("utf-8").splitlines():
            out.append(_from_dict(cls, json.loads(text)))
    return out
