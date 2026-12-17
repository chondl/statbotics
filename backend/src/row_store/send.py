"""Sending a publish's changed rows and checking the row store (interfaces, section 6.3).
Skeleton of step 0; unit P1 builds it."""

from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional

from src.data.utils import objs_type
from src.db.models import Team
from src.row_store.client import RowStoreClient
from src.row_store.rows import Tables


@dataclass
class SendResult:
    # per table {"upserts", "deletes", "rows_written", "batches"}
    tables: Dict[str, Dict[str, int]] = field(default_factory=dict)
    # per table, k -> h sent (None: deleted)
    acknowledged: Dict[str, Dict[str, Optional[str]]] = field(default_factory=dict)
    # every changed row sent and the publish committed
    complete: bool = False


def send_season(
    year: int,
    tables: Tables,
    *,
    previous: Callable[[str, Optional[int]], Dict[str, str]],
    client: RowStoreClient,
    source: str,
    budget_s: Optional[float],
) -> SendResult:
    """One publish of the rows whose hash differs from ``previous(table, year)``, paced,
    then committed; stops at the budget and commits what was sent."""
    raise NotImplementedError("not built")


def check_season(year: int, tables: Tables, client: RowStoreClient) -> List[str]:
    """The tables whose count or checksum differ, each recorded ``row-store-differs``."""
    raise NotImplementedError("not built")


def publish_rows(year: int, objs: objs_type, teams: Optional[List[Team]]) -> None:
    """The step the pipeline calls after the snapshot (phases 1 and 2); nothing when
    ``settings.switch("ROW_STORE_SEND")`` is False."""
    raise NotImplementedError("not built")
