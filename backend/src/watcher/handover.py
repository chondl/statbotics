"""In what order a cycle hands its work to the writers (the details, "Writing"; the week-1
investigation of Wed 2026-12-23).

No row waits behind the file render. After the season is computed, each live season's
changed rows are found (``PLAN``: the digests, `Rows.plan`); then the rows are built and
handed to the rows writer one priority group at a time, every group before the render:

1. **own rows** (``OWN_ROWS``): the rows of the score's own match, event and teams
   (`watcher.own_keys`), sent as an own batch, ahead of anything season-wide waiting;
2. **playing rows** (``PLAYING_ROWS``): every other changed row of teams that have played
   this season, with every match, event and the year (and every row deleted);
3. **start-only rows** (``START_ONLY_ROWS``): the changed team-year and team-event rows
   of teams with no match yet this season, which in week 1 are most rows (each moves only
   with the season's averages).

Each group is a batch of its own, so the rows writer makes one publish of it and commits
it: one commit per priority group and live season, never one a batch (the API Worker's
cache key holds the publish number); three a cycle with one live season, up to six while
the trailing season is live too (``rows.py`` publishes each season of a batch apart).
Then each season's files are rendered and handed over, its own files first. ``order`` is
the one definition of this sequence: the watcher follows it (`Watcher._hand_over`) and so
does the week-1 simulation (`watcher_measure.week1_sim`).
"""

from dataclasses import dataclass
from typing import Any, Dict, Iterable, List, Optional, Sequence, Set, Tuple

from src.watcher.writers import OWN, SEASON

# A row's key in the writer: (season, table, row key).
RowKey = Tuple[int, str, str]

OWN_ROWS = "own"
PLAYING_ROWS = "playing"
START_ONLY_ROWS = "start-only"
ROW_GROUPS: Tuple[str, ...] = (OWN_ROWS, PLAYING_ROWS, START_ONLY_ROWS)

# The kinds of step.
PLAN = "plan"  # find a season's changed rows
BUILD = "build"  # build one group's rows of a season
HAND_ROWS = "hand-rows"  # hand the groups' rows built since to the rows writer, one batch
RENDER = "render"  # render a season's files
HAND_FILES = "hand-files"  # hand a season's own or season-wide files to the files writer


@dataclass(frozen=True)
class Step:
    kind: str
    year: Optional[int] = None
    # BUILD: the group; HAND_ROWS: the groups the batch holds; HAND_FILES: OWN or SEASON.
    groups: Tuple[str, ...] = ()


def order(years: Sequence[int]) -> List[Step]:
    """A cycle's hand-over for these live seasons: every season planned, then for each
    priority group every season's rows built and handed over as one batch, then each
    season rendered and its files handed over."""
    steps = [Step(PLAN, y) for y in years]
    for group in ROW_GROUPS:
        steps += [Step(BUILD, y, (group,)) for y in years]
        steps.append(Step(HAND_ROWS, None, (group,)))
    for y in years:
        steps += [Step(RENDER, y), Step(HAND_FILES, y, (OWN,)), Step(HAND_FILES, y, (SEASON,))]
    return steps


def batch_step(groups: Tuple[str, ...]) -> str:
    """The writer's step of a batch holding these groups' rows: own only for the own rows."""
    return OWN if groups == (OWN_ROWS,) else SEASON


def played_teams(objs: Any) -> Set[Any]:
    """The teams that have played a match this season (a team year's ``count``)."""
    return {ty.team for ty in objs[1].values() if ty.count > 0}


def group_of(key: RowKey, objs: Any, own: Set[RowKey], played: Set[Any]) -> str:
    """A changed row's priority group."""
    if key in own:
        return OWN_ROWS
    _, table, k = key
    index = {"team_years": 1, "team_events": 3}.get(table)
    if index is not None and k in objs[index] and objs[index][k].team not in played:
        return START_ONLY_ROWS
    return PLAYING_ROWS


def groups(keys: Iterable[RowKey], objs: Any, own: Set[RowKey]) -> Dict[str, Set[RowKey]]:
    """The keys by priority group (every group present, maybe empty)."""
    played = played_teams(objs)
    out: Dict[str, Set[RowKey]] = {g: set() for g in ROW_GROUPS}
    for key in keys:
        out[group_of(key, objs, own, played)].add(key)
    return out
