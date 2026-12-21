"""The publish protocol's client (interfaces, sections 5 and 6.2), against the row
store's fake: what it retries, what it does not, its time-outs inside the publish's
budget, and that nothing it raises holds the token."""

import json

import pytest
import requests
from requests.adapters import BaseAdapter

from src import failures
from src.row_store import client as rc
from src.row_store import schema
from src.row_store.rows import Row
from tests.fake_row_store import FakeRowStore

TOKEN = "s3cret-row-store-token"
URL = "http://row-store.test"
META = {"schema": schema.version(), "curr_year": 2027, "upcoming_seasons": [2027], "breakdown_seasons": [2026], "probe_year": 2026}


class Clock:
    def __init__(self):
        self.t = 1000.0
        self.slept = []

    def monotonic(self):
        return self.t

    def sleep(self, s):
        self.slept.append(s)
        self.t += s


@pytest.fixture
def clock(monkeypatch):
    c = Clock()
    monkeypatch.setattr(rc, "_monotonic", c.monotonic)
    monkeypatch.setattr(rc, "_sleep", c.sleep)
    monkeypatch.setenv("ROW_STORE_RETRY_S", "1")
    monkeypatch.setenv("ROW_STORE_TIMEOUT_S", "10")
    return c


class Scripted(BaseAdapter):
    """A transport that answers from a script, then from the fake: each entry is a
    status to answer, ``"hang"`` (no answer within the time-out: the clock moves by
    it) or ``"fake"``. Records each call's time-out."""

    def __init__(self, fake, clock, script):
        self.fake_adapter = fake.adapter()
        self.clock = clock
        self.script = list(script)
        self.timeouts = []
        self.calls = []

    def send(self, request, **kwargs):  # type: ignore[override]
        self.timeouts.append(kwargs.get("timeout"))
        self.calls.append(request.path_url)
        step = self.script.pop(0) if self.script else "fake"
        if step == "fake":
            return self.fake_adapter.send(request, **kwargs)
        if step == "hang":
            self.clock.t += kwargs["timeout"]
            raise requests.exceptions.ReadTimeout(f"read timed out at {request.url}")
        response = requests.Response()
        response.status_code = step
        response._content = json.dumps({"detail": "scripted"}).encode()
        response.request = request
        return response

    def close(self):
        return None


def _client(monkeypatch, adapter, token=TOKEN):
    def session():
        s = requests.Session()
        s.mount(URL, adapter)
        return s

    monkeypatch.setattr(rc, "new_session", session)
    return rc.RowStoreClient(URL, token)


def _row(k):
    return Row(k=k, ord=f"2026\t{k}", cols={"year": 2026, "cols": "{}"}, h="a" * 16, body="{}")


def test_a_publish_runs_through_the_fake(monkeypatch, clock):
    fake = FakeRowStore(TOKEN)
    c = _client(monkeypatch, fake.adapter())
    n = c.begin("cycle-current", META)
    assert c.rows(n, "year", [_row("2026")], []) == {"upserted": 1, "deleted": 0, "rows_written": 1}
    c.commit(n)
    assert c.keys("year", 2026) == {"2026": "a" * 16}
    count, checksum = c.check("year", 2026)
    assert count == 1 and len(checksum) == 64
    assert fake.stores["main"].in_force == n
    assert fake.stores["main"].values["curr_year"] == 2027


def test_a_5xx_is_tried_again_after_each_wait_and_raises_after_the_last(monkeypatch, clock):
    fake = FakeRowStore(TOKEN)
    adapter = Scripted(fake, clock, [503] * rc.TRIES)
    c = _client(monkeypatch, adapter)
    with pytest.raises(rc.RowStoreRefused, match="GET /meta|POST /publish"):
        c.begin("cycle-current", META)
    assert len(adapter.calls) == rc.TRIES
    assert clock.slept == [1.0] * (rc.TRIES - 1)


def test_a_call_answered_on_a_later_try_counts_row_store_retries(monkeypatch, clock, run_lines):
    fake = FakeRowStore(TOKEN)
    adapter = Scripted(fake, clock, [502, "hang", "fake"])
    c = _client(monkeypatch, adapter)
    with failures.run("cycle-current", long=True) as run:
        assert c.begin("cycle-current", META) == 1
        c.commit(1)
    assert run.figures["row_store_retries"] == 1
    assert clock.slept == [1.0, 1.0]


@pytest.mark.parametrize("status", [401, 400, 404, 409])
def test_401_400_404_and_409_are_not_retried(monkeypatch, clock, status):
    fake = FakeRowStore(TOKEN)
    adapter = Scripted(fake, clock, [status])
    c = _client(monkeypatch, adapter)
    with pytest.raises(rc.RowStoreRefused, match=str(status)):
        c.commit(4)
    assert len(adapter.calls) == 1 and clock.slept == []


def test_a_wrong_token_is_refused_by_the_fake_and_not_retried(monkeypatch, clock):
    fake = FakeRowStore(TOKEN)
    adapter = Scripted(fake, clock, [])
    c = _client(monkeypatch, adapter, token="not-it")
    with pytest.raises(rc.RowStoreRefused, match="401"):
        c.begin("cycle-current", META)
    assert len(adapter.calls) == 1


def test_each_call_s_time_out_is_the_smaller_of_row_store_timeout_s_and_the_budget_left(monkeypatch, clock):
    fake = FakeRowStore(TOKEN)
    adapter = Scripted(fake, clock, [])
    c = _client(monkeypatch, adapter)
    c.start_budget(None)
    c.begin("cycle-current", META)
    c.start_budget(15.0)
    c.begin("cycle-current", META)
    clock.t += 8.5
    c.begin("cycle-current", META)
    assert adapter.timeouts == [10.0, 10.0, pytest.approx(6.5)]


def test_no_call_starts_once_the_budget_is_spent(monkeypatch, clock):
    fake = FakeRowStore(TOKEN)
    adapter = Scripted(fake, clock, ["hang"] * 5)
    c = _client(monkeypatch, adapter)
    c.start_budget(15.0)
    with pytest.raises(rc.RowStoreRefused, match="budget"):
        c.begin("cycle-current", META)
    # 10 s, a wait of 1 s, then the 4 s left: the budget is spent and no call follows.
    assert adapter.timeouts == [10.0, pytest.approx(4.0)]
    assert clock.t - 1000.0 == pytest.approx(15.0)
    with pytest.raises(rc.RowStoreRefused, match="budget"):
        c.check("events", 2026)
    assert len(adapter.timeouts) == 2
    # The commit alone closes a publish past its budget: one try with its whole time-out,
    # and no retry, whose wait would start past the budget.
    with pytest.raises(rc.RowStoreRefused, match="budget"):
        c.commit(1)
    assert adapter.timeouts == [10.0, pytest.approx(4.0), 10.0]
    assert clock.t - 1000.0 == pytest.approx(25.0)


def test_a_wait_never_runs_past_the_budget(monkeypatch, clock):
    fake = FakeRowStore(TOKEN)
    c = _client(monkeypatch, Scripted(fake, clock, []))
    c.start_budget(0.3)
    c.pause(0.05)
    c.pause(1.0)
    assert clock.slept == [0.05, pytest.approx(0.25)]
    assert c.left() == pytest.approx(0.0)


def test_no_exception_s_text_holds_the_token(monkeypatch, clock):
    fake = FakeRowStore(TOKEN)
    for script, token in (([503] * rc.TRIES, TOKEN), (["hang"] * rc.TRIES, TOKEN), ([], "wrong-" + TOKEN), ([400], TOKEN)):
        c = _client(monkeypatch, Scripted(fake, clock, script), token=token)
        with pytest.raises(rc.RowStoreRefused) as caught:
            c.begin("cycle-current", META)
        e = caught.value
        texts = [str(e), repr(e), str(e.__cause__), str(e.__context__)]
        assert not any(TOKEN in t for t in texts), texts


def test_an_answer_that_is_not_json_is_a_refusal(monkeypatch, clock):
    class NotJson(BaseAdapter):
        def send(self, request, **kwargs):  # type: ignore[override]
            response = requests.Response()
            response.status_code = 200
            response._content = b"<html>"
            response.request = request
            return response

        def close(self):
            return None

    c = _client(monkeypatch, NotJson())
    with pytest.raises(rc.RowStoreRefused, match="not JSON"):
        c.commit(1)


class Answers(BaseAdapter):
    """Every call answered 200 with the given JSON body."""

    def __init__(self, body):
        self.body = body

    def send(self, request, **kwargs):  # type: ignore[override]
        response = requests.Response()
        response.status_code = 200
        response._content = json.dumps(self.body).encode()
        response.request = request
        return response

    def close(self):
        return None


@pytest.mark.parametrize(
    "call, body, field",
    [
        (lambda c: c.begin("cycle-current", META), {"ok": True}, "publish"),
        (lambda c: c.begin("cycle-current", META), {"publish": "one"}, "publish"),
        (lambda c: c.rows(1, "year", [], []), {"upserted": 0, "deleted": 0}, "rows_written"),
        (lambda c: c.rows(1, "year", [], []), {"upserted": 0, "deleted": 0, "rows_written": None}, "rows_written"),
        (lambda c: c.commit(1), {"done": True}, "publish"),
        (lambda c: c.check("year", 2026), {"count": 1}, "checksum"),
        (lambda c: c.check("year", 2026), {"count": "1", "checksum": "ab"}, "count"),
        (lambda c: c.keys("year", 2026), {"keys": {"2026": "h"}}, "keys"),
        (lambda c: c.keys("year", 2026), {"keys": [["2026"]]}, "keys"),
        (lambda c: c.keys("year", 2026), {"keys": [[2026, "h"]]}, "keys"),
    ],
)
def test_an_answer_of_another_shape_is_a_refusal_naming_the_call_and_the_field(monkeypatch, clock, call, body, field):
    # Phase 1 review, finding 2: a 200 of the wrong shape is a refusal, never a KeyError
    # or a TypeError that would leave the publish step.
    c = _client(monkeypatch, Answers(body))
    with pytest.raises(rc.RowStoreRefused, match=field):
        call(c)


def test_the_store_name_is_in_the_address(monkeypatch, clock):
    fake = FakeRowStore(TOKEN)
    adapter = Scripted(fake, clock, [])

    def session():
        s = requests.Session()
        s.mount(URL, adapter)
        return s

    monkeypatch.setattr(rc, "new_session", session)
    c = rc.RowStoreClient(URL + "/", TOKEN, store="replay")
    n = c.begin("job-replay", META)
    assert adapter.calls == ["/_row-store/replay/publish"]
    assert fake.stores["replay"].writing == n and fake.stores["main"].writing is None
