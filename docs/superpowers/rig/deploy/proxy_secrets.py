#!/usr/bin/env python3
"""The ship's first-part step `proxy-secrets` (server-on-Cloudflare interfaces, section
16.2). Standard library only.

  proxy_secrets.py

Before anything is built or uploaded, reads the bindings of `statbotics-api-worker` and of
`statbotics-proxy` in the primary account (the primary account's variables) and of
`statbotics-proxy` in the legacy account (the unprefixed variables), and fails, naming the
Worker, when one holds no secret `COPY_TOKEN`. It writes nothing.

Written as a skeleton at phase 3's step 0; unit D3 builds it.
"""
import sys


def main(argv=None) -> int:
    raise NotImplementedError("not built")


if __name__ == "__main__":
    sys.exit(main())
