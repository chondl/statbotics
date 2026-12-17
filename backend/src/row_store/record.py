"""The last-sent record (interfaces, section 6.4). Skeleton of step 0; unit P1 builds it."""

from typing import Dict, Optional


def record_key(store: str, table: str, year: Optional[int]) -> str:
    """``state/row_store/{store}/{year}/{table}.json``, or ``state/row_store/{store}/teams.json``."""
    raise NotImplementedError("not built")


def read_record(store: str, table: str, year: Optional[int]) -> Dict[str, str]:
    """k -> h last sent; an absent record reads as empty."""
    raise NotImplementedError("not built")


def update_record(
    store: str, table: str, year: Optional[int], publish: int, acknowledged: Dict[str, Optional[str]]
) -> None:
    """The record with every acknowledged row taken in (None removes the key)."""
    raise NotImplementedError("not built")
