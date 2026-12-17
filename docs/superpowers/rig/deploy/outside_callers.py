#!/usr/bin/env python3
"""Who calls the pipeline's paths through the API addresses (server-on-Cloudflare
interfaces, section 16.9). Standard library only.

  outside_callers.py --since <ISO>

Reads the server's request logs since `--since`, read-only (`gcloud logging read`), for
`/v3/data/` and `/v3/site/update_curr_year`, and prints one line per remote network
(Cloudflare's addresses, Google's, other) and user agent with its count, the pipeline's,
Cloud Scheduler's and the rig's user agents marked. A request that reached the server from
Cloudflare's addresses came through a proxy and is named an outside caller, whatever its
user agent.

Written as a skeleton at phase 3's step 0; unit D3 builds it.
"""
import sys


def main(argv=None) -> int:
    raise NotImplementedError("not built")


if __name__ == "__main__":
    sys.exit(main())
