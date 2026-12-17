"""The replay of a match day into the replay row store (interfaces, section 6.6).
Skeleton of step 0; unit P2 builds it.

``python -m src.row_store.replay --day YYYY-MM-DD --season 2026 [--batch-rows N]
[--pause-s S]`` or ``--list-days``
"""

import sys
from typing import List


def main(argv: List[str]) -> int:
    raise NotImplementedError("not built")


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
