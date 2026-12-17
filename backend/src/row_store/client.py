"""The publish protocol's client (interfaces, sections 5 and 6.2). Skeleton of step 0;
unit P1 builds it."""

from typing import Any, Dict, List, Optional, Tuple

from src.row_store.rows import Row


class RowStoreRefused(Exception):
    """A call answered 4xx, or not answered after its retries or within the budget;
    ``str(e)`` names the call, never the token."""


class RowStoreClient:
    def __init__(self, url: str, token: str, store: str = "main") -> None:
        raise NotImplementedError("not built")

    def begin(self, source: str, meta: Dict[str, Any]) -> int:
        raise NotImplementedError("not built")

    def rows(self, n: int, table: str, upserts: List[Row], deletes: List[str]) -> Dict[str, int]:
        raise NotImplementedError("not built")

    def commit(self, n: int) -> None:
        raise NotImplementedError("not built")

    def check(self, table: str, year: Optional[int]) -> Tuple[int, str]:
        raise NotImplementedError("not built")

    def keys(self, table: str, year: Optional[int]) -> Dict[str, str]:
        raise NotImplementedError("not built")
