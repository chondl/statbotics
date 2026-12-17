"""The rows a publish sends (interfaces, section 6.1). Skeleton of step 0; unit P1 builds it."""

from dataclasses import dataclass
from typing import Any, Dict, List, Optional

from src.data.utils import objs_type
from src.db.models import Team


@dataclass(frozen=True)
class Row:
    k: str
    ord: str
    cols: Dict[str, Any]
    h: str
    body: str


# table name -> k -> Row
Tables = Dict[str, Dict[str, Row]]


def build_rows(year: int, objs: objs_type, teams: Optional[List[Team]]) -> Tables:
    """The season's five seasonal tables from the run's objects, base columns only;
    ``teams`` only when teams is given (the newest season's)."""
    raise NotImplementedError("not built")


def rows_from_tables(year: int) -> Tables:
    """The same as ``build_rows``, from the pipeline tables (Parquet)."""
    raise NotImplementedError("not built")


def with_boards(year: int, objs: objs_type, tables: Tables) -> Tables:
    """The matches rows given the page exceptions' extra columns
    (``boards.season_board_columns``), their hashes made again."""
    raise NotImplementedError("not built")


def row_hash(ord: str, cols: Dict[str, Any], body: str) -> str:
    """The first 16 hex of SHA-256 over ``ord``, the columns as sorted compact JSON and
    the body, joined by U+001F (interfaces, section 3)."""
    raise NotImplementedError("not built")
