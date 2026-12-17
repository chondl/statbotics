#!/usr/bin/env python3
"""Print the one compatibility date every Worker the rig uploads runs at.

The date is `compatibility_date` of `api-worker/wrangler.toml`: the API Worker's tests run at
it (their local runtime reads that file), and so do the proxies' tests, which run inside the
same runtime. `make ship` passes it to every `wrangler deploy` (the API Worker, the site) and
`deploy.sh` names it in the metadata of each proxy's upload. A file without it, or with a
value that is not a date, fails naming the file. Standard library only.

  compatibility_date.py WRANGLER_TOML
"""
import re
import sys

# The top-level line `compatibility_date = "YYYY-MM-DD"` (before any table).
LINE = re.compile(r'^compatibility_date\s*=\s*"([0-9]{4}-[0-9]{2}-[0-9]{2})"\s*(#.*)?$')


def compatibility_date(path: str) -> str:
    with open(path) as f:
        for line in f:
            if line.startswith("["):
                break
            m = LINE.match(line.strip())
            if m:
                return m.group(1)
    sys.exit(f"compatibility-date: {path} names no compatibility_date YYYY-MM-DD")


def main(argv=None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 1:
        sys.exit("usage: compatibility_date.py WRANGLER_TOML")
    print(compatibility_date(args[0]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
