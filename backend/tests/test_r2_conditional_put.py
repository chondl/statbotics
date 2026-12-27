"""A conditional put whose outcome is unknown is never sent again blindly (the review of pull
request 214, H1).

A `PutObject` with `If-Match` that R2 applied but answered 5xx, or whose answer never came,
was sent again by botocore's own retry with the same `If-Match`; the object then held this
writer's own new ETag, so the second try answered 412 and the writer judged its lease lost
with no other writer. Now a conditional put is one try at the client, and on an unknown
outcome the writer reads what the store holds: its own bytes (the write applied), the version
it wrote over (not applied: sent again), or another (a real conflict). A local HTTP server
stands for R2's S3 interface, judging `If-Match` against the stored ETag as R2 was seen to
(testdata/r2/s3-conditional-*.json). Whether real R2 ever applies a put it then answers 5xx
or does not answer is not seen: believed, the at-least-once case of any HTTP store.
"""

import hashlib
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from src.google import site_store


def etag(body):
    return '"' + hashlib.md5(body).hexdigest() + '"'


class StandIn:
    """R2's S3 interface for one key: PUT (with If-Match / If-None-Match), HEAD. `first` says
    what the first PUT does: `apply-500` (stored, answered 500), `apply-drop` (stored, the
    connection closed with no answer), `refuse-500` (not stored, answered 500), `other`
    (another writer's bytes stored, answered 500), or `ok`."""

    def __init__(self, first, body=b"old"):
        self.first = first
        self.body = body
        self.puts = []
        self.heads = 0
        stand_in = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _answer(self, status, headers=(), out=b"", length=None):
                self.send_response(status)
                for k, v in headers:
                    self.send_header(k, v)
                self.send_header("Content-Length", str(len(out) if length is None else length))
                self.end_headers()
                self.wfile.write(out)

            def do_HEAD(self):
                stand_in.heads += 1
                if stand_in.body is None:
                    self._answer(404)
                else:
                    self._answer(200, [("ETag", etag(stand_in.body))], length=len(stand_in.body))

            def do_PUT(self):
                body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
                if_match = self.headers.get("If-Match")
                first = not stand_in.puts
                stand_in.puts.append(if_match)
                held = None if stand_in.body is None else etag(stand_in.body)
                if if_match is not None and if_match != held:
                    self._answer(412, out=b"<Error><Code>PreconditionFailed</Code><Message>x</Message></Error>")
                    return
                if first and stand_in.first == "refuse-500":
                    self._answer(500, out=b"<Error><Code>InternalError</Code><Message>x</Message></Error>")
                    return
                if first and stand_in.first == "other":
                    stand_in.body = b"another writer's"
                    self._answer(500, out=b"<Error><Code>InternalError</Code><Message>x</Message></Error>")
                    return
                stand_in.body = body
                if first and stand_in.first == "apply-500":
                    self._answer(500, out=b"<Error><Code>InternalError</Code><Message>x</Message></Error>")
                    return
                if first and stand_in.first == "apply-drop":
                    self.close_connection = True
                    self.connection.close()
                    return
                self._answer(200, [("ETag", etag(body))])

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def mirror(self):
        return site_store.R2Mirror("acct", "k", "s", "b", endpoint=f"http://127.0.0.1:{self.server.server_address[1]}")

    def close(self):
        self.server.shutdown()


@pytest.fixture(autouse=True)
def no_wait(monkeypatch):
    monkeypatch.setattr(site_store, "CONDITIONAL_WAIT_S", 0.0)


@pytest.mark.parametrize("first", ["apply-500", "apply-drop"])
def test_a_put_applied_whose_answer_failed_is_this_writer_s_own(first):
    s = StandIn(first)
    try:
        got = s.mirror().put("manifest.bin", b"new", "no-store", if_match=etag(b"old"))
    finally:
        s.close()
    assert got == etag(b"new") and s.body == b"new"
    assert s.puts == [etag(b"old")] and s.heads == 1  # never sent again; the store was read


def test_a_put_not_applied_whose_answer_failed_is_sent_again_over_the_same_version():
    s = StandIn("refuse-500")
    try:
        got = s.mirror().put("manifest.bin", b"new", "no-store", if_match=etag(b"old"))
    finally:
        s.close()
    assert got == etag(b"new") and s.puts == [etag(b"old"), etag(b"old")] and s.heads == 1


def test_another_writer_s_version_found_after_an_unknown_outcome_is_a_conflict():
    s = StandIn("other")
    try:
        with pytest.raises(site_store.RecordConflict, match="another writer"):
            s.mirror().put("manifest.bin", b"new", "no-store", if_match=etag(b"old"))
    finally:
        s.close()
    assert s.puts == [etag(b"old")]


def test_a_412_at_the_first_try_is_a_conflict_and_nothing_is_read():
    s = StandIn("ok", body=b"someone else's")
    try:
        with pytest.raises(site_store.RecordConflict):
            s.mirror().put("manifest.bin", b"new", "no-store", if_match=etag(b"old"))
    finally:
        s.close()
    assert s.heads == 0


def test_the_fake_mirror_applies_a_write_and_loses_its_answer_as_r2_may():
    """FakeMirror's `answer_lost` (believed, not seen at R2): the write is applied and its
    answer lost; the same judgment then finds this writer's own bytes."""
    fake = site_store.FakeMirror()
    fake.put("manifest.bin", b"old", "no-store")
    fake.answer_lost.add("manifest.bin")
    assert fake.put("manifest.bin", b"new", "no-store", if_match=etag(b"old")) == etag(b"new")
    assert fake.puts.count("manifest.bin") == 2 and not fake.answer_lost


def test_a_put_applied_late_after_an_unknown_outcome_is_this_writer_s(monkeypatch):
    """The second review of pull request 214, M-1 (its probe): try 1 gets no answer and is not
    yet applied when the ETag is read; it lands before try 2, whose condition then fails. The
    store holds the bytes sent: the put is this writer's, not another writer's version."""
    monkeypatch.setattr(site_store, "CONDITIONAL_WAIT_S", 0.0)
    data = b"new"
    state = {"etag": '"old"', "tries": 0}

    def try_once():
        state["tries"] += 1
        if state["tries"] == 1:
            raise site_store.OutcomeUnknown("ReadTimeoutError")
        if state["etag"] != '"old"':
            raise site_store.RecordConflict("412")
        return site_store.body_etag(data)

    def etag_now(key):
        now = state["etag"]
        state["etag"] = site_store.body_etag(data)  # the first put lands after this read
        return now

    assert site_store.conditional_put("manifest.bin", data, '"old"', try_once, etag_now) == site_store.body_etag(data)


def test_a_412_after_an_unknown_outcome_with_another_version_stays_a_conflict(monkeypatch):
    monkeypatch.setattr(site_store, "CONDITIONAL_WAIT_S", 0.0)
    answers = iter([site_store.OutcomeUnknown("timeout"), site_store.RecordConflict("412")])

    def try_once():
        raise next(answers)

    reads = iter(['"old"', '"another"'])
    with pytest.raises(site_store.RecordConflict):
        site_store.conditional_put("manifest.bin", b"new", '"old"', try_once, lambda key: next(reads))
