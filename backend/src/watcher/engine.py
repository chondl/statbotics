"""The engine: a season computed whole or from a saved point (the match-day watcher's
design, details, "Computing and the saved point" and "Interfaces between the units").

A season's computation rates every match in the season's order
(``src.data.match_order.season_order``) from the season's start. Rating a match reads
only the model's state, the match and its event, and the model's state after a match
depends only on the season's start and the matches before it. So the season after the
last match of an unbroken run of played matches can be saved and rated on from: the
**saved point** holds the model's state there (its ratings, counts and sandboxes), what
rating those matches wrote into them, into their team events and into the team years,
and the inputs they were rated from. The result from it is the whole-season
computation's, to the bit, while those inputs stay as they were; ``breaks`` says when
one changed.

What the point holds is judged by parts, one per reason it can break:

- ``events``: each event's key, type, week, dates and playoff type: the season's order,
  its frames and the sandboxes follow them.
- ``roster``: each team year's team and district: ``start_season`` seeds team years
  (a team event added for a team the season already has seeds nothing and is not
  judged).
- ``week1-score``: the season's averages (``src.data.avg``, from week 1's played
  matches), from which starting ratings and every prediction's scale are made.
- ``reordered``: the matches before the point, in the season's order.
- ``correction``: every field of those matches that rating reads: every field but the
  ones a computation writes (``EPA.written_fields`` and the playoff fields
  ``src.data.playoffs`` sets) and two that are shown and never rated
  (``predicted_time``, ``video``).

``inputs_digest`` is the digest of all of them and of the release
(``rows.inputs_version``). A new release and changed past seasons are the watcher's to
handle (it computes whole); ``compute`` still refuses a point of another release, and
judges the point again before it rates from it, raising ``PointBroken`` rather than give
a result the point does not hold for. The earlier seasons the season is seeded from are
not part of the point: a computation from it does not seed the season.
"""

import enum
import hashlib
import io
import pickle
from dataclasses import dataclass, field
from typing import Any, Dict, Iterable, List, NamedTuple, Optional, Tuple

import attr
import zstandard

from src.data.avg import process_year as process_year_avg
from src.data.epa import calc
from src.data.epa.agg import process_year as process_year_agg
from src.data.epa.metrics import process_year as process_year_metrics
from src.data.match_order import season_order
from src.data.utils import objs_type
from src.data.wins import process_year as process_year_wins
from src.db.models import Match, TeamYear, Year
from src.models.epa.init import get_constants
from src.models.epa.main import EPA
from src.row_store import rows
from src.types.enums import MatchStatus
from src.utils.utils import get_team_event_key

Seed = Dict[int, Dict[int, TeamYear]]

# Each reason `breaks` gives, in the order it judges them.
REASONS = ("events", "roster", "week1-score", "reordered", "correction")
# What only `compute` refuses: a point of another release.
RELEASE = "release"

SCHEMA = 1
_ZSTD_MAGIC = b"\x28\xb5\x2f\xfd"

# Match fields a computation writes outside the model (src/data/playoffs.py), and the
# fields shown and never rated.
_PLAYOFF_FIELDS = ("display_name", "playoff_round", "bracket", "red_alliance", "blue_alliance")
NOT_RATED = ("predicted_time", "video")

# The season's averages: every field of Year that src/data/avg.py writes.
_AVERAGES = tuple(
    f.name for f in attr.fields(Year) if f.name.endswith("_mean") or f.name == "score_sd"
)


class PointBroken(Exception):
    """The saved point does not hold for the season given; ``reason`` is one of
    ``REASONS`` or ``RELEASE``."""

    def __init__(self, reason: str) -> None:
        super().__init__(f"the saved point no longer holds: {reason}")
        self.reason = reason


@dataclass(frozen=True)
class SavedPoint:
    """What the saved point holds."""

    year: int
    index: int  # place in season_order of the first match after it
    inputs_digest: str  # digest of every input of the matches before it
    parts: Dict[str, str] = field(repr=False)  # the release's and each reason's digest
    head: Tuple[str, ...] = field(repr=False)  # the matches before it, in order
    state: bytes = field(repr=False)  # the model's state and what rating wrote, pickled

    def dumps(self) -> bytes:
        payload = {
            "schema": SCHEMA,
            "year": self.year,
            "index": self.index,
            "inputs_digest": self.inputs_digest,
            "parts": self.parts,
            "head": self.head,
            "state": self.state,
        }
        return zstandard.ZstdCompressor(level=3).compress(pickle.dumps(payload, protocol=5))

    @staticmethod
    def loads(raw: bytes) -> "SavedPoint":
        if raw[:4] != _ZSTD_MAGIC:
            raise ValueError("not a saved point: not zstd")
        payload = pickle.loads(zstandard.ZstdDecompressor().decompress(raw))
        if not isinstance(payload, dict) or payload.get("schema") != SCHEMA:
            raise ValueError(f"not a saved point of schema {SCHEMA}")
        return SavedPoint(
            year=payload["year"],
            index=payload["index"],
            inputs_digest=payload["inputs_digest"],
            parts=payload["parts"],
            head=tuple(payload["head"]),
            state=payload["state"],
        )

    def resume(self, objs: objs_type, all_team_years: Seed, order: List[Match]) -> Tuple[EPA, int]:
        """The seam ``calc.process_year`` calls (``calc.Point``): judges the point
        against the season as it now stands, then gives back the model and what rating
        the matches before the point wrote."""
        if objs[0].year != self.year:
            raise ValueError(f"a saved point of {self.year} given the season {objs[0].year}")
        if _release() != self.parts[RELEASE]:
            raise PointBroken(RELEASE)
        reason = _reason(self, objs, order, averaged=objs[0])
        if reason is not None:
            raise PointBroken(reason)
        kept = pickle.loads(self.state)
        match_fields, te_fields, ty_fields = kept["fields"]
        _put(objs[4], kept["matches"], match_fields)
        _put(objs[3], kept["team_events"], te_fields)
        _put(objs[1], kept["team_years"], ty_fields)
        model = EPA()
        model.resume_season(objs[0], kept["state"])
        return model, self.index


class Computed(NamedTuple):
    objs: objs_type
    model: EPA  # the state after the season's last match
    point: SavedPoint  # the saved point this computation took (see `compute`)


# --- taking a point ------------------------------------------------------------------


def point_index(order: List[Match]) -> int:
    """Where a point is taken: before the first match of the season's order not yet
    played (the season's end when every match is played). Every match before it is
    played, so a change to one of them is a correction, never a new score."""
    for i, m in enumerate(order):
        if m.status != MatchStatus.COMPLETED:
            return i
    return len(order)


def take(year: int, objs: objs_type, model: EPA) -> SavedPoint:
    """The saved point of ``objs``, the season being rated, with ``model`` after exactly
    the matches before ``point_index`` of the season's order and nothing after them.
    ``compute`` takes it on the way (``Computed.point``): after the season's last match
    the model and the team events hold what later matches wrote."""
    order = season_order(objs)
    return _take(year, objs, model, order, point_index(order))


def _take(year: int, objs: objs_type, model: EPA, order: List[Match], index: int) -> SavedPoint:
    if objs[0].year != year:
        raise ValueError(f"a point of {year} taken from the season {objs[0].year}")
    head = order[:index]
    match_fields, te_fields, ty_fields = EPA.written_fields(year)
    rated: Dict[str, None] = {}
    for m in head:
        # the team events process_match records the match into: the rated teams'
        red, blue = m.get_red()[: model.num_teams], m.get_blue()[: model.num_teams]
        for team in red + blue:
            rated[get_team_event_key(team, m.event)] = None
    kept = {
        "fields": (match_fields, te_fields, ty_fields),
        "state": model.saved_state(),
        "matches": _fields_of({m.key: m for m in head}, match_fields),
        "team_events": _fields_of({k: objs[3][k] for k in rated}, te_fields),
        "team_years": _fields_of(objs[1], ty_fields),
    }
    parts = _parts(objs, head, averaged=objs[0])
    return SavedPoint(
        year=year,
        index=index,
        inputs_digest=_digest(sorted(parts.items())),
        parts=parts,
        head=tuple(m.key for m in head),
        state=pickle.dumps(kept, protocol=5),
    )


class _Taker:
    """``calc.Take``: takes the point at ``point_index`` on the way."""

    def __init__(self, year: int) -> None:
        self.year = year
        self.point: Optional[SavedPoint] = None

    def index(self, order: List[Match]) -> int:
        return point_index(order)

    def reached(self, objs: objs_type, model: EPA, order: List[Match], index: int) -> None:
        self.point = _take(self.year, objs, model, order, index)


# --- judging a point -----------------------------------------------------------------


def breaks(point: SavedPoint, before: objs_type, after: objs_type) -> Optional[str]:
    """None when the saved point still holds for `after`, else the reason:
    'week1-score', 'correction', 'reordered', 'roster', 'events'. ``after`` is the
    season as the watcher holds it before computing. The point keeps what it was taken
    from, so it is judged against ``after`` alone: a change made between the point and
    ``before`` is not missed."""
    if after[0].year != point.year:
        raise ValueError(f"a saved point of {point.year} given the season {after[0].year}")
    averaged = process_year_avg(_copy_year(after[0]), list(after[4].values()))
    return _reason(point, after, None, averaged=averaged)


def _reason(
    point: SavedPoint, objs: objs_type, order: Optional[List[Match]], averaged: Year
) -> Optional[str]:
    """The first reason the point does not hold for ``objs``, in the order of
    ``REASONS`` (the cheap parts first; the season's order is computed only when they
    hold). ``averaged`` is the season's year with its averages made."""
    if _events(objs) != point.parts["events"]:
        return "events"
    if _roster(objs) != point.parts["roster"]:
        return "roster"
    if _averages(averaged) != point.parts["week1-score"]:
        return "week1-score"
    if order is None:
        order = season_order(objs)
    head = order[: point.index]
    if tuple(m.key for m in head) != point.head:
        return "reordered"
    if _matches(head) != point.parts["correction"]:
        return "correction"
    return None


def _parts(objs: objs_type, head: List[Match], averaged: Year) -> Dict[str, str]:
    return {
        RELEASE: _release(),
        "events": _events(objs),
        "roster": _roster(objs),
        "week1-score": _averages(averaged),
        "reordered": _digest([m.key for m in head]),
        "correction": _matches(head),
    }


def _release() -> str:
    return rows.inputs_version()


def _events(objs: objs_type) -> str:
    return _digest(
        sorted(
            (e.key, _plain(e.type), e.week, e.start_date, e.end_date, e.playoff_type)
            for e in objs[2].values()
        )
    )


def _roster(objs: objs_type) -> str:
    return _digest(sorted((ty.team, ty.district) for ty in objs[1].values()))


def _averages(year: Year) -> str:
    return _digest([getattr(year, name) for name in _AVERAGES])


def rated_match_fields(year: int) -> Tuple[str, ...]:
    """The fields of a match before the point its digest covers: what rating reads."""
    written = set(EPA.written_fields(year)[0]) | set(_PLAYOFF_FIELDS) | set(NOT_RATED)
    return tuple(f.name for f in attr.fields(Match) if f.name not in written)


def _matches(head: List[Match]) -> str:
    if not head:
        return _digest([])
    names = rated_match_fields(head[0].year)
    return _digest([tuple(_plain(getattr(m, n)) for n in names) for m in head])


# --- computing -----------------------------------------------------------------------


def compute(
    year: int, objs: objs_type, point: Optional[SavedPoint], all_team_years: Seed
) -> Computed:
    """The season computed from the point, or whole when point is None: the steps of
    ``src.data.main.process_year`` after the ingest (averages, records, EPA), in place
    on ``objs``, the season as ingested. ``all_team_years``: the earlier seasons' team
    years a whole computation seeds the season from. ``Computed.point`` is the saved
    point taken on the way, before the first match of the season's order not yet
    played. Raises ``PointBroken`` when ``point`` does not hold."""
    if objs[0].year != year:
        raise ValueError(f"compute of {year} given the season {objs[0].year}")
    # get_constants (src/models/epa/init.py) caches by the Year object, which the
    # averages below change in place: in a process that computes the season again and
    # again, an object already seen would start the season from its old averages, and
    # the cache would grow by a Year a computation. Emptied, it holds this
    # computation's year alone.
    get_constants.cache_clear()
    year_obj = process_year_avg(objs[0], list(objs[4].values()))
    objs = (year_obj, *objs[1:])
    objs = process_year_wins(objs)
    taker = _Taker(year)
    objs, model = calc.rate_season(objs, all_team_years, point, taker)
    objs = process_year_agg(objs)
    objs = process_year_metrics(objs)
    if taker.point is None:
        raise RuntimeError("the computation took no saved point")
    return Computed(objs, model, taker.point)


# --- helpers -------------------------------------------------------------------------


def _copy_year(year: Year) -> Year:
    return attr.evolve(year)


def _fields_of(objects: Dict[str, Any], names: Iterable[str]) -> Dict[str, Tuple[Any, ...]]:
    names = tuple(names)
    return {k: tuple(getattr(o, n) for n in names) for k, o in objects.items()}


def _put(objects: Dict[str, Any], kept: Dict[str, Tuple[Any, ...]], names: Tuple[str, ...]) -> None:
    for key, values in kept.items():
        obj = objects[key]
        for name, value in zip(names, values):
            setattr(obj, name, value)


def _plain(value: Any) -> Any:
    """An enum member as its value, so a digest is of values, not of classes."""
    return value.value if isinstance(value, enum.Enum) else value


def _digest(parts: Any) -> str:
    """SHA-256 of the values pickled with no memo: the bytes depend on the values alone."""
    out = io.BytesIO()
    pickler = pickle.Pickler(out, protocol=5)
    pickler.fast = True
    pickler.dump(parts)
    return hashlib.sha256(out.getvalue()).hexdigest()
