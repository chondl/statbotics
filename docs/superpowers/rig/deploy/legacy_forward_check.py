#!/usr/bin/env python3
"""The legacy API address's forward, checked (server-on-Cloudflare interfaces, sections
16.2 and 16.4). Standard library only.

  legacy_forward_check.py --served-by <API_ADDRESSES_SERVED_BY>

With the routing switch at `statbotics-proxy`, sends test-forwarded requests through the
legacy API address (one aimed at the primary API address, then a set aimed at the test
address) and compares each with the address it names asked directly; with
`statbotics-api-worker`, sends the same set as plain requests to the legacy API address and
compares them with the primary API address. Then reads back that the API Worker counted the
check's own client. The copy token is read from Google's secret store into the process and
sent in a header only.

Written as a skeleton at phase 3's step 0; unit D3 builds it.
"""
import sys


def main(argv=None) -> int:
    raise NotImplementedError("not built")


if __name__ == "__main__":
    sys.exit(main())
