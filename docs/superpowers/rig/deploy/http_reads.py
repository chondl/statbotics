"""Read-only HTTP reads for the ship's checks: retried, paced and counted. Standard library only.

A read (`Reader.__call__`) answers `(status, headers with lower-case names, body bytes)`. An
HTTP error status is an answer like any other (a 404 is a miss for the caller to judge, at
once, never retried). A read that times out, cannot connect, or answers a status Cloudflare
or R2 gives for a passing fault (`RETRY_STATUSES`) is tried again after a wait, up to `tries`
times in all: one slow or refused read does not decide a check, while a file that is truly
absent still answers 404 at its first try. After the last try a timeout or refused connection
raises `NoAnswer`, which names the URL, what each try saw and that it was a timeout; a status
of `RETRY_STATUSES` at the last try is returned as the answer.

Pacing: with `rate` set, the reads of one Reader start at most `rate` a second, whatever the
number of threads, so a check of thousands of files is a steady stream, not a burst.

The clock and the wait are arguments, so tests run with no real wait.
"""
import http.client
import threading
import time
import urllib.error
import urllib.request

USER_AGENT = "statbotics-rig (ship checks)"
# Answers that mean "try again" at Cloudflare and R2: too many requests, and the 5xx a
# passing fault gives (502 and 504 from the edge, 503 from R2).
RETRY_STATUSES = (429, 500, 502, 503, 504)


class NoAnswer(Exception):
    """No answer after the last try: `url`, `tries`, `seen` (what each try saw) and
    `timed_out` (every try timed out)."""

    def __init__(self, url, tries, seen, timeout_s):
        self.url, self.tries, self.seen, self.timeout_s = url, tries, list(seen), timeout_s
        self.timed_out = all(s.startswith("timed out") for s in self.seen)
        kind = f"timed out each time ({timeout_s:g} s a try)" if self.timed_out else "; ".join(self.seen)
        super().__init__(f"{url}: no answer after {tries} tr{'y' if tries == 1 else 'ies'}, {kind}")


def urlopen_transport(url, method, timeout_s, headers):
    """One request with urllib: (status, headers with lower-case names, body bytes). An HTTP
    error status is returned as the answer; no answer at all raises."""
    req = urllib.request.Request(url, method=method, headers={"User-Agent": USER_AGENT, **headers})
    try:
        with urllib.request.urlopen(req, timeout=timeout_s) as r:
            return r.status, {k.lower(): v for k, v in r.headers.items()}, r.read()
    except urllib.error.HTTPError as e:
        return e.code, {k.lower(): v for k, v in e.headers.items()}, e.read()


def describe(error):
    """A short account of a read that got no answer: `timed out` or the reason."""
    reason = getattr(error, "reason", error)
    if isinstance(error, TimeoutError) or isinstance(reason, TimeoutError) or "timed out" in str(reason):
        return "timed out"
    return f"no connection ({type(reason).__name__}: {reason})"


class Reader:
    """Reads with retries, pacing and counts. `waits[i]` is the wait before try i + 2 (the
    last one repeats); `rate` reads a second at most (0: no pacing)."""

    def __init__(self, tries=4, waits=(2.0, 5.0, 10.0), timeout_s=30.0, rate=0.0,
                 transport=urlopen_transport, clock=time.monotonic, sleep=time.sleep):
        if tries < 1:
            raise ValueError("tries must be at least 1")
        self.tries, self.waits, self.timeout_s, self.rate = tries, tuple(waits) or (0.0,), timeout_s, rate
        self.transport, self.clock, self.sleep = transport, clock, sleep
        self._lock = threading.Lock()
        self._next_start = None
        self.reads = 0          # reads asked for
        self.requests = 0       # requests sent, retries included
        self.retried = 0        # reads that needed more than one try
        self.timeouts = 0       # tries that timed out
        self.refused = 0        # tries answered with a RETRY_STATUSES status
        self.slowest_s = 0.0    # the slowest single try
        self.started = clock()

    def _pace(self):
        """Wait for this request's start: at most `rate` starts a second across threads."""
        if not self.rate:
            return
        with self._lock:
            now = self.clock()
            start = now if self._next_start is None or self._next_start < now else self._next_start
            self._next_start = start + 1.0 / self.rate
        if start > now:
            self.sleep(start - now)

    def _wait(self, attempt):
        return self.waits[min(attempt, len(self.waits) - 1)]

    def _count(self, seconds, timed_out=False, refused=False):
        with self._lock:
            self.requests += 1
            self.slowest_s = max(self.slowest_s, seconds)
            self.timeouts += timed_out
            self.refused += refused

    def __call__(self, url, method="GET", headers=None):
        with self._lock:
            self.reads += 1
        seen = []
        for attempt in range(self.tries):
            if attempt == 1:
                with self._lock:
                    self.retried += 1
            self._pace()
            t0 = self.clock()
            try:
                status, answer_headers, body = self.transport(url, method, self.timeout_s, headers or {})
            except (urllib.error.URLError, OSError, http.client.HTTPException) as e:
                seen.append(describe(e))
                self._count(self.clock() - t0, timed_out=seen[-1] == "timed out")
                if attempt + 1 < self.tries:
                    self.sleep(self._wait(attempt))
                continue
            refused = status in RETRY_STATUSES
            self._count(self.clock() - t0, refused=refused)
            if refused and attempt + 1 < self.tries:
                seen.append(f"answered {status}")
                self.sleep(self._wait(attempt))
                continue
            return status, answer_headers, body
        raise NoAnswer(url, self.tries, seen, self.timeout_s)

    def summary(self, name):
        """One line: the reads, the requests and the pacing, for the ship log."""
        took = self.clock() - self.started
        pace = f"at most {self.rate:g} a second" if self.rate else "unpaced"
        return (f"{name}: {self.reads} reads, {self.requests} requests in {took:.0f} s ({pace}); "
                f"{self.retried} retried, {self.timeouts} timed out, {self.refused} answered "
                f"{'/'.join(map(str, RETRY_STATUSES))}; slowest {self.slowest_s:.1f} s")
