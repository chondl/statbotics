"""The send's stop rule (interfaces, section 5, "The budget"): while sending, a publish keeps
back one batch and the commit, each at the slowest call of its own budget so far, and nothing
for the check, which is skipped with a note when it does not fit. Nothing is kept from one
budget to the next, so a slow spell is forgotten at the next send.

Every test runs the real client and ``send.send_plan`` on a clock the test moves, behind a
transport whose calls cost what the row store's calls were measured to cost (the findings of
Mon 2026-12-21 on whether the row store stays current on a match day, "The rates"). Nothing
waits on a real timer or reaches a network."""

import functools
import json
import random
import statistics
from typing import Dict, List

import pytest
import requests
from requests.adapters import BaseAdapter

from src.row_store import client as rc
from src.row_store import send as sd
from src.row_store.rows import Row

URL = "http://row-store.test"
TOKEN = "token-for-tests"
ORDER = ("year", "events", "team_years", "team_events", "matches", "teams")


class Clock:
    def __init__(self):
        self.t = 1000.0

    def monotonic(self):
        return self.t

    def sleep(self, s):
        self.t += s


class Rates(BaseAdapter):
    """The row store as its calls cost: ``cost(kind, rows, i)`` seconds for the ``i``-th call
    of the process, ``rows`` the rows of a rows call. Answers are the protocol's shapes."""

    def __init__(self, clock, cost):
        self.clock = clock
        self.cost = cost
        self.publish = 0
        self.calls: List[str] = []
        self.rows_calls = 0

    def send(self, request, **kwargs):  # type: ignore[override]
        path = request.path_url.split("/_row-store/main", 1)[1].split("?")[0]
        body = json.loads(request.body) if request.body else {}
        if path == "/publish":
            kind, self.publish, self.rows_calls = "begin", self.publish + 1, 0
            answer = {"publish": self.publish}
        elif path.endswith("/rows"):
            kind, n = "rows", body["n"]
            answer = {"upserted": n, "deleted": 0, "rows_written": n}
        elif path.endswith("/commit"):
            kind, answer = "commit", {"publish": self.publish}
        else:
            kind, answer = "check", {"count": 0, "checksum": ""}
        took = self.cost(kind, body.get("n", 0), len(self.calls), self.rows_calls)
        self.rows_calls += kind == "rows"
        self.calls.append(kind)
        if took > kwargs["timeout"]:
            self.clock.t += kwargs["timeout"]
            raise requests.exceptions.ReadTimeout("no answer in time")
        self.clock.t += took
        response = requests.Response()
        response.status_code = 200
        response._content = json.dumps(answer).encode()
        response.request = request
        return response

    def close(self):
        return None


@pytest.fixture
def clock(monkeypatch):
    c = Clock()
    monkeypatch.setattr(rc, "_monotonic", c.monotonic)
    monkeypatch.setattr(rc, "_sleep", c.sleep)
    monkeypatch.setenv("ROW_STORE_RETRY_S", "1")
    monkeypatch.setenv("ROW_STORE_TIMEOUT_S", "10")
    monkeypatch.setenv("ROW_STORE_BATCH_ROWS", "500")
    monkeypatch.setenv("ROW_STORE_PAUSE_S", "0.05")
    # A rows call's body carries its row count alone: the transport prices it by the count,
    # and a day of rows is not encoded twice.
    monkeypatch.setattr(rc, "rows_body", lambda table, upserts, deletes: {"table": table, "n": len(upserts) + len(deletes)})
    return c


def _client(monkeypatch, clock, cost):
    adapter = Rates(clock, cost)

    def session():
        s = requests.Session()
        # No proxy settings read from the environment at each of a day's thousands of calls.
        s.trust_env = False
        s.mount(URL, adapter)
        return s

    monkeypatch.setattr(rc, "new_session", session)
    return rc.RowStoreClient(URL, TOKEN), adapter


def _plan(clock, candidates: Dict[str, List[str]], tag: str, build_s: float, held=None, row=None) -> sd.Plan:
    """A publish of these keys of the six tables, each row built in ``build_s`` seconds;
    ``held``: each table's every key (else the candidates); ``row(k)``: the row built (else
    one whose hash is ``tag``)."""

    def build(keys, table):
        clock.t += build_s * len(keys)
        if row is not None:
            return {k: row(table, k) for k in keys}
        return {k: Row(k=k, ord=k, cols={}, h=tag, body="") for k in keys}

    return {
        t: sd.TablePlan(
            keys=held[t] if held else set(candidates.get(t, [])),
            candidates=sorted(candidates.get(t, [])),
            build=lambda keys, t=t: build(keys, t),
            inputs={k: tag for k in candidates.get(t, [])},
        )
        for t in ORDER
    }


def _close(client, plan, record, budget_s):
    """``send_plan`` and what ``send._publish`` does after it: the record, then the check's
    calls when they fit."""
    result = sd.send_plan(2026, plan, previous=lambda t, s: record.setdefault(t, {}), client=client,
                          source="tick", budget_s=budget_s)
    for t, acked in result.acknowledged.items():
        record[t].update(acked)
    if result.complete and sd.check_fits(client, list(ORDER)):
        for t in ORDER:
            client.check(t, 2026)
    return result


def _events(n, tag="e"):
    return {"events": [f"2026{tag}{i:05d}" for i in range(n)]}


# --- (1) the stop rule at today's budget -----------------------------------------------


def test_a_publish_keeps_back_one_batch_and_the_commit_at_its_slowest_call(monkeypatch, clock):
    """At 2 s a call and 15 s: the rule before kept back eight calls (16 s) and sent nothing;
    now one batch and the commit (4 s), so five batches go and the publish ends inside its
    budget with less than those two calls unused."""
    client, adapter = _client(monkeypatch, clock, lambda kind, n, i, r: 2.0)
    began = clock.t
    result = _close(client, _plan(clock, _events(20_000), "a", 0.0), {}, 15.0)
    assert not result.complete and adapter.calls[-1] == "commit"
    assert result.tables["events"]["batches"] == 5
    assert clock.t - began <= 15.0
    assert 15.0 - (clock.t - began) <= 2 * 2.0


def test_a_first_build_that_would_end_past_the_budget_is_not_begun_so_the_publish_closes(monkeypatch, clock):
    """Second review of PR 140, S1: 0.1 s a call, 500 rows built in 1 s, 0.8 s left after
    the opening. The first build, untimed, is kept back at the slowest measured rate (3 ms a
    row, 1.5 s), so it is not begun: the publish commits cleanly inside its budget, every row
    owed, where before the build ended past the budget and the commit was refused."""
    client, adapter = _client(monkeypatch, clock, lambda kind, n, i, r: 0.1)
    began = clock.t
    result = sd.send_plan(2026, _plan(clock, _events(500), "a", 0.002), previous=lambda t, s: {},
                          client=client, source="tick", budget_s=0.9)
    assert adapter.calls == ["begin", "commit"]
    assert not result.complete and result.publish is not None and result.stopped_at == "events"
    assert clock.t - began <= 0.9


def test_one_slow_spell_of_checks_leaves_every_later_publish_free_to_open_and_send(monkeypatch, clock):
    """The review of PR 140, High 1: a price kept from one send to the next sealed itself.
    Six checks of 2.2 s once (a sweep's publish, no budget); then 50 publishes of 12.5 s each
    open and send, the row store healthy again."""
    cost = {"begin": 0.1, "rows": 0.3, "commit": 0.1, "check": 2.2}
    client, adapter = _client(monkeypatch, clock, lambda kind, n, i, r: cost[kind])
    _close(client, _plan(clock, {}, "p", 0.0), {}, None)
    cost["check"] = 0.1
    for i in range(50):
        before = len(adapter.calls)
        result = _close(client, _plan(clock, _events(1000, f"k{i}"), f"t{i}", 0.002), {}, 12.5)
        assert result.publish is not None and adapter.calls[before:].count("rows") >= 2


def test_one_timed_out_commit_leaves_every_later_payment_free_to_open(monkeypatch, clock):
    """High 1's other form: one commit that is not answered (a refusal: the acknowledged rows
    recorded, the rest owed), then 50 payments with 7.5 s each (15 s less a read of 5 s and
    planning of 2.5 s) open, the row store healthy again."""
    cost = {"begin": 0.1, "rows": 0.3, "commit": 11.0, "check": 0.1}
    client, adapter = _client(monkeypatch, clock, lambda kind, n, i, r: cost[kind])
    with pytest.raises(rc.RowStoreRefused):
        _close(client, _plan(clock, _events(10, "x"), "x", 0.0), {}, 12.5)
    cost["commit"] = 0.1
    for i in range(50):
        result = _close(client, _plan(clock, _events(1000, f"k{i}"), f"t{i}", 0.002), {}, 7.5)
        assert result.publish is not None


def test_a_slow_spell_skips_the_check_where_it_does_not_fit_and_starts_no_check_call(monkeypatch, clock):
    """Medium 3: the row store slow (every call 2 s) for one publish whose rows all fit. Its
    check's six calls do not fit in the 2.35 s left at this budget's 2 s a call, so no check
    call starts (``_publish`` then records the note row-store-behind, "left no time for the
    check"); the check is never started and cut by the budget into row-store-failed."""
    cost = {"begin": 0.1, "rows": 0.3, "commit": 0.1, "check": 0.1}
    client, adapter = _client(monkeypatch, clock, lambda kind, n, i, r: cost[kind])
    _close(client, _plan(clock, {}, "p", 0.0), {}, None)
    for k in cost:
        cost[k] = 2.0
    before = len(adapter.calls)
    result = _close(client, _plan(clock, _events(1500, "s"), "s", 0.0), {}, 12.5)
    assert result.complete and adapter.calls[-1] == "commit"
    assert "check" not in adapter.calls[before:]
    assert not sd.check_fits(client, list(ORDER))


# --- (2) production's call times -------------------------------------------------------


def test_with_production_s_call_times_a_publish_uses_its_budget_to_within_the_reserve_and_never_overruns(
    monkeypatch, clock
):
    """Calls of 0.3 s, every tenth 0.9 s (the row store's median and 90th percentile, Mon
    2026-12-21); rows built at 2 ms each. The rule before kept back eight calls at 0.9 s."""
    client, adapter = _client(monkeypatch, clock, lambda kind, n, i, r: 0.9 if i % 10 == 9 else 0.3)
    for budget_s in (15.0, 30.0, 60.0):
        keys = {"team_years": [f"2026ty{i:05d}" for i in range(3000)], "matches": [f"2026m{i:05d}" for i in range(30_000)]}
        record: Dict[str, Dict[str, str]] = {}
        plan = _plan(clock, keys, "a", 0.002)
        began = clock.t
        result = _close(client, plan, record, budget_s)
        used = clock.t - began
        # Kept back: building a batch (1 s), a batch and the commit at the slowest call, a pause.
        reserve = 500 * 0.002 + 2 * 0.9 + 0.05
        assert not result.complete
        assert used <= budget_s
        assert budget_s - used <= reserve < 8 * 0.9
        # Exact: what was not acknowledged is owed, and nothing else.
        owed = sd.owed_by(plan, result, {t: {} for t in ORDER})
        sent = sum(len(a) for a in result.acknowledged.values())
        assert sum(rows for rows, _ in owed.values()) == len(keys["team_years"]) + len(keys["matches"]) - sent
        assert {k for t in record for k in record[t]} == {k for t in result.acknowledged for k in result.acknowledged[t]}


# --- (3) a busy Saturday ---------------------------------------------------------------

# Rows a table holds that a tick can change (2026: every team season, team event and event,
# and the season's matches, scored and predicted).
HELD = {"year": 1, "events": 341, "team_years": 3835, "team_events": 11_400, "matches": 24_000}
# A synthetic day shaped on the arrival of Sat 2026-03-21 (rows changed in a tick that existed
# that day, with the ranking and alliance estimate): 169 played ticks whose sizes run on
# straight lines through the day's median 4,209, 90th percentile 5,737 and peak 7,676, from
# an assumed smallest tick of 1,000, in a fixed shuffled order (not the day's sequence); then
# the 13 ticks after play to the daily sweep, which change nothing.
QUANTILES = ((0.0, 1000.0), (0.5, 4209.0), (0.9, 5737.0), (1.0, 7676.0))
PLAYED, AFTER_PLAY = 169, 13
# By table, the day's medians' shares: events 61, team seasons 2,698, team events 904.
SHARE = {"events": 61 / 4209, "team_years": 2698 / 4209, "team_events": 904 / 4209}
# The measured rates, central: a row built in 2 ms, a rows call 0.1 s + 0.5 ms a row, the
# publish's third rows call 0.9 s (the slow call), the opening, the commit and a check 0.1 s
# each; planning 2.5 s; a payment's read of the tables 5 s.
BUILD_S, CALL_S, ROW_S, SLOW_S, PLAN_S, READ_S = 0.002, 0.1, 0.0005, 0.9, 2.5, 5.0


def _quantile(p):
    for (p0, v0), (p1, v1) in zip(QUANTILES, QUANTILES[1:]):
        if p <= p1:
            return v0 + (v1 - v0) * (p - p0) / (p1 - p0)
    return QUANTILES[-1][1]


@functools.lru_cache(maxsize=1)
def _arrivals():
    """Each played tick's changed keys by table: the day's distribution of tick sizes in a
    fixed shuffled order, each table's keys drawn from what it holds."""
    rnd = random.Random(20260321)
    totals = [round(_quantile(i / (PLAYED - 1))) for i in range(PLAYED)]
    rnd.shuffle(totals)
    ticks = []
    for total in totals:
        n = {t: min(HELD[t], round(total * s)) for t, s in SHARE.items()}
        n["year"] = 1
        n["matches"] = total - sum(n.values())
        ticks.append({t: [f"{t}:{i:05d}" for i in rnd.sample(range(HELD[t]), k)] for t, k in n.items()})
    return ticks + [{} for _ in range(AFTER_PLAY)]


@functools.lru_cache(maxsize=1)
def _held():
    """Each table's keys, and two versions of each row: a changed row's hash differs from the
    one the record holds."""
    held = {t: {f"{t}:{i:05d}" for i in range(HELD.get(t, 0))} for t in ORDER}
    versions = {h: {t: {k: Row(k=k, ord=k, cols={}, h=h, body="") for k in held[t]} for t in ORDER} for h in "ab"}
    return held, versions


def busy_saturday(monkeypatch, clock, budget_s):
    """Each tick, the real ``send_plan`` and client on the clock at the central rates: the
    cycle's publish of what is owed and what changed, then, when rows are still owed, the
    tick's payment, each with its own budget less what it spends before its first call. The
    rest of the step (``_publish``, the ledger, ``_pay_live``) is modelled here: the check by
    ``_close``, the ledger by a dict of owed keys. Returns the figures."""

    def cost(kind, n, i, rows_calls):
        if kind == "rows":
            return SLOW_S if rows_calls == 2 else CALL_S + ROW_S * n
        return CALL_S

    client, adapter = _client(monkeypatch, clock, cost)
    complete, skipped = 0, 0
    held, versions = _held()
    record: Dict[str, Dict[str, str]] = {}

    def row(table, k):
        return versions["b" if record.get(table, {}).get(k) == "a" else "a"][table][k]
    owed: Dict[str, Dict[str, int]] = {t: {} for t in ORDER}  # key -> the tick it was first owed
    owed_rows, delays, overruns = [], [], []
    for tick, changed in enumerate(_arrivals()):
        for t, keys in changed.items():
            for k in keys:
                owed[t].setdefault(k, tick)
        for before in ((PLAN_S,), (READ_S, PLAN_S)):
            pending = {t: list(owed[t]) for t in ORDER}
            if not any(pending.values()) or budget_s - sum(before) <= 0:
                continue
            began, checks_before = clock.t, adapter.calls.count("check")
            result = _close(client, _plan(clock, pending, f"t{tick}", BUILD_S, held, row), record, budget_s - sum(before))
            overruns.append(clock.t - began - (budget_s - sum(before)))
            if result.complete:
                complete += 1
                skipped += adapter.calls.count("check") == checks_before
            for t, settled in result.settled.items():
                for k in settled:
                    first = owed[t].pop(k)
                    if t == "matches":
                        delays.append(tick - first)
        owed_rows.append(sum(len(v) for v in owed.values()))
    return {
        "owed_peak": max(owed_rows),
        "owed_after_play": owed_rows[PLAYED - 1],
        "owed_at_sweep": owed_rows[-1],
        "match_delay_median": statistics.median(delays),
        "match_delay_90": sorted(delays)[int(0.9 * len(delays))],
        "match_delay_max": max(delays),
        "overrun_max": max(overruns),
        "complete_sends": complete,
        "checks_skipped": skipped,
    }


def test_a_busy_saturday_owes_rows_at_15_s_and_none_at_the_api_worker_s_30_s(monkeypatch, clock):
    """A day shaped on Sat 2026-03-21, tick by tick through the real ``send_plan`` at the
    central rates. With today's 15 s a send, rows are owed through the day (scores up to seven
    ticks late) and all are paid by the end of play; with the API Worker's 30 s a send, every
    score is sent in the tick that sees it. No send overruns its budget."""
    at_15 = busy_saturday(monkeypatch, clock, 15.0)
    assert (at_15["owed_peak"], at_15["match_delay_max"], at_15["owed_after_play"]) == (2743, 7, 0), at_15
    assert at_15["overrun_max"] <= 0.0
    at_30 = busy_saturday(monkeypatch, clock, 30.0)
    assert (at_30["owed_peak"], at_30["match_delay_max"]) == (0, 0), at_30
    assert at_30["overrun_max"] <= 0.0
    # How often a complete send skips its check (DEPLOY.md §3, "The stop rule").
    assert (at_15["complete_sends"], at_15["checks_skipped"]) == (99, 63), at_15
    assert (at_30["complete_sends"], at_30["checks_skipped"]) == (169, 2), at_30
