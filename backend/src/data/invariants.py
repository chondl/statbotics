# STUB written by BE-2 so its invariant functions have their types. BE-3 owns
# this module (contract 3.7); keep BE-3's version at merge.
from typing import Callable, List, NamedTuple

from src.data.utils import objs_type


class InvariantResult(NamedTuple):
    name: str
    count: int
    examples: List[str]


Invariant = Callable[[objs_type, int], List[InvariantResult]]
