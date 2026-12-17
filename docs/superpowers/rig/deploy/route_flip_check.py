#!/usr/bin/env python3
"""A route's Worker changed under requests (server-on-Cloudflare interfaces, section 16.9).
Standard library only.

  route_flip_check.py

With the route-test address's route naming `statbotics-proxy`, sends 10 requests a second to
it while the route is written to `statbotics-api-worker` and back, and fails on any answer
that is not a Worker's (a Cloudflare 5xx or 52x, or none). It leaves the route naming the
proxy.

Written as a skeleton at phase 3's step 0; unit D3 builds it.
"""
import sys


def main(argv=None) -> int:
    raise NotImplementedError("not built")


if __name__ == "__main__":
    sys.exit(main())
