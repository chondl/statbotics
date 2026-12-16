"""Tests of http_reads.Reader: retries, pacing and counts, with a fake transport and a fake
clock (no real wait, no network)."""
import socket
import threading
import unittest
import urllib.error

import http_reads


class Clock:
    """A clock the waits move: `sleep` adds to it and records the wait."""

    def __init__(self):
        self.t = 1000.0
        self.waits = []
        self._lock = threading.Lock()

    def __call__(self):
        return self.t

    def sleep(self, s):
        with self._lock:
            self.waits.append(s)
            self.t += s


def transport_of(*answers):
    """Each call takes the next answer: a tuple is returned, an exception raised."""
    queue = list(answers)
    calls = []

    def transport(url, method, timeout_s, headers):
        calls.append((url, method, timeout_s, dict(headers)))
        a = queue.pop(0)
        if isinstance(a, BaseException):
            raise a
        return a
    return transport, calls


OK = (200, {}, b"body")


def reader(transport, clock, **kw):
    return http_reads.Reader(transport=transport, clock=clock, sleep=clock.sleep, **kw)


class Retries(unittest.TestCase):
    def test_a_read_that_times_out_once_then_answers_is_an_answer(self):
        clock = Clock()
        transport, calls = transport_of(socket.timeout("The read operation timed out"), OK)
        r = reader(transport, clock, tries=3, waits=(2, 5), timeout_s=30)
        self.assertEqual(r("https://d.test/a.bin"), OK)
        self.assertEqual(len(calls), 2)
        self.assertEqual(clock.waits, [2])
        self.assertEqual((r.reads, r.requests, r.retried, r.timeouts), (1, 2, 1, 1))

    def test_an_absent_file_answers_404_at_once_and_is_not_tried_again(self):
        clock = Clock()
        transport, calls = transport_of((404, {}, b""))
        r = reader(transport, clock, tries=4)
        self.assertEqual(r("https://d.test/gone.bin")[0], 404)
        self.assertEqual(len(calls), 1)
        self.assertEqual(clock.waits, [])

    def test_a_passing_fault_status_is_tried_again_and_returned_at_the_last_try(self):
        clock = Clock()
        transport, calls = transport_of((503, {}, b""), (502, {}, b""), (503, {}, b""))
        r = reader(transport, clock, tries=3, waits=(1, 4))
        self.assertEqual(r("https://d.test/a.bin")[0], 503)
        self.assertEqual(clock.waits, [1, 4])
        self.assertEqual(r.refused, 3)

    def test_no_answer_after_the_last_try_names_the_url_and_says_it_timed_out(self):
        clock = Clock()
        t = socket.timeout("The read operation timed out")
        transport, _ = transport_of(t, t, urllib.error.URLError(TimeoutError("timed out")))
        r = reader(transport, clock, tries=3, waits=(2, 5, 10), timeout_s=30)
        with self.assertRaises(http_reads.NoAnswer) as e:
            r("https://d.test/slow.bin")
        self.assertTrue(e.exception.timed_out)
        self.assertEqual(str(e.exception), "https://d.test/slow.bin: no answer after 3 tries, "
                                           "timed out each time (30 s a try)")
        self.assertEqual(clock.waits, [2, 5])  # no wait after the last try

    def test_a_refused_connection_is_named_as_such(self):
        clock = Clock()
        transport, _ = transport_of(urllib.error.URLError(ConnectionRefusedError(111, "refused")))
        with self.assertRaises(http_reads.NoAnswer) as e:
            reader(transport, clock, tries=1)("https://d.test/a.bin")
        self.assertFalse(e.exception.timed_out)
        self.assertIn("no connection (ConnectionRefusedError", str(e.exception))

    def test_headers_and_the_timeout_reach_the_transport(self):
        clock = Clock()
        transport, calls = transport_of(OK)
        reader(transport, clock, timeout_s=7)("https://x.test/", "HEAD", {"Authorization": "Bearer t"})
        self.assertEqual(calls, [("https://x.test/", "HEAD", 7, {"Authorization": "Bearer t"})])


class Pacing(unittest.TestCase):
    def test_reads_start_at_most_rate_a_second(self):
        clock = Clock()
        transport, _ = transport_of(*[OK] * 5)
        r = reader(transport, clock, rate=10)
        for _ in range(5):
            r("https://d.test/a.bin")
        # The first starts at once; each next one a tenth of a second after the one before.
        self.assertEqual([round(w, 6) for w in clock.waits], [0.1, 0.1, 0.1, 0.1])
        self.assertIn("5 reads, 5 requests", r.summary("check"))
        self.assertIn("at most 10 a second", r.summary("check"))

    def test_without_a_rate_nothing_waits(self):
        clock = Clock()
        transport, _ = transport_of(*[OK] * 3)
        r = reader(transport, clock)
        for _ in range(3):
            r("https://d.test/a.bin")
        self.assertEqual(clock.waits, [])
        self.assertIn("unpaced", r.summary("check"))


if __name__ == "__main__":
    unittest.main()
