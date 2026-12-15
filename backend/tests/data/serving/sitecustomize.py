"""Loaded at the start of every Python process of the real-server tests
(tests/test_startup.py puts this folder on PYTHONPATH): a name outside this
machine is refused, so the server under test reaches nothing outside the
container. Each refused name is printed once, so a test can say what the
server tried to reach (in production the metadata server, for the API
latency lines' instance)."""

import socket
import sys

_LOCAL = {"localhost", "127.0.0.1", "::1", "", None}
_real_getaddrinfo = socket.getaddrinfo
_refused = set()


def _getaddrinfo(host, *args, **kwargs):
    name = host.decode() if isinstance(host, bytes) else host
    if name not in _LOCAL:
        if name not in _refused:
            _refused.add(name)
            print(f"network refused: {name}", file=sys.stderr, flush=True)
        raise socket.gaierror(socket.EAI_NONAME, "refused by the real-server tests")
    return _real_getaddrinfo(host, *args, **kwargs)


socket.getaddrinfo = _getaddrinfo
