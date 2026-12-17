"""The page exceptions' columns of the matches rows (interfaces, sections 3 and 7.5).
Skeleton of step 0; unit W2 builds it.

The boards' rules keep their one definition in ``src/site/records.py``; this module
only records each match's place on each board.
"""

from typing import Any, Dict

from src.data.utils import objs_type


def season_board_columns(year: int, objs: objs_type) -> Dict[str, Dict[str, Any]]:
    """Match key -> {"order_key": …, "nb_<board>": …, "board_rows": JSON text}, for every
    match of the season (NULLs for a match not completed)."""
    raise NotImplementedError("not built")
