"""The watcher's half of its contracts with the starter and with the row store's holder
check (``tests/data/watcher_grant_contract.json``, ``tests/data/row_store_holder_contract.json``;
the other halves are ``watcher-starter/test/contract.test.ts`` and
``api-worker/test/row_store/holder_contract.test.ts``).

What these show that no test of one side can: the watcher's client sends exactly the
requests the starter and the row store are held to answer, and reads exactly the answers
they are held to give, so a route, body, status or shape changed on one side alone fails a
contained test on that side."""

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from src import failures, settings
from src.google import site_store
from src.row_store import record
from src.row_store.client import RowStoreRefused
from src.row_store.rows import Row
from src.row_store.schema import version as schema_version
from src.watcher import asking, files, server
from src.watcher.config import GRANT_STARTER
from src.watcher.grant import Grant, report_nightly
from src.watcher.rows import HolderClient, HolderOlder, Rows

DATA = Path(__file__).parent / "data"
GRANT = json.loads((DATA / "watcher_grant_contract.json").read_text())
HOLDER = json.loads((DATA / "row_store_holder_contract.json").read_text())


def _ms(iso: str) -> int:
    return int(datetime.fromisoformat(iso.replace("Z", "+00:00")).timestamp() * 1000)


def test_the_grant_client_sends_and_reads_as_written():
    """The client's take, renew and purge, in the contract's order: each request as
    written, each answer read to the outcome it means (a 409 renewal loses the right)."""
    exchanges = [x for x in GRANT["watcher_to_grant"]["exchanges"] if x["client"] is not None]
    pending = list(exchanges)
    data_url = GRANT["container_env"]["WATCHER_DATA_URL"]

    def urls_of(x):
        # The list as the watcher's files build it (files.purge_urls: the index, each live
        # copy written, each fixed-name file written), at the data address the grant gives.
        return files.purge_urls(data_url, x["indexed"], x["live_paths"], x["fixed_paths"])

    def post(path, body):
        x = pending.pop(0)
        sent = x["body"] if x["body"] is not None else {"urls": urls_of(x)}
        assert (path, body) == (x["path"], sent)
        return x["status"], x["answer"]

    wall = [_ms(GRANT["watcher_to_grant"]["start"])]
    grant = Grant(GRANT["watcher_instance"], post=post, now_ms=lambda: wall[0])
    for x in exchanges:
        wall[0] += x["advance_ms"]
        if x["client"] == "take":
            assert grant.take() is True
            assert (grant.holder(), grant.right.until_ms) == (x["answer"]["holder"], x["answer"]["until_ms"])
            assert grant.held()
        elif x["client"] == "renew":
            assert grant.renew() is (x["status"] == 200)
            assert grant.held() is (x["status"] == 200)
        elif x["client"] == "purge":
            urls = urls_of(x)
            if x["body"] is not None:
                assert urls == x["body"]["urls"]
            assert grant.purge(urls) == x["status"]
    assert pending == []


def test_the_nightly_report_sends_as_written():
    sent = []
    exchanges = [x for x in GRANT["nightly_to_grant"]["exchanges"] if x["client"] == "report_nightly"]

    def post(path, body):
        sent.append((path, body))
        x = exchanges[len(sent) - 1]
        return x["status"], x["answer"]

    changed = exchanges[0]["body"]["paths"]
    report_nightly(GRANT["nightly_to_grant"]["differs"], changed, post=post)
    assert sent == [(x["path"], x["body"]) for x in exchanges]


def test_the_conductor_s_controls_are_sent_and_read_as_written():
    """The conductor's controls on the rehearsal's starter: each request as written (route,
    bearer token), each status read as the control's outcome, which rule 6 takes as the
    evidence of the stopped stretch."""
    from matchday.control import StarterControl

    c = GRANT["rehearsal_controls"]
    sent = []

    class _Answer:
        def __init__(self, status, answer):
            self.status, self.body = status, json.dumps(answer).encode()

    exchanges = [x for x in c["exchanges"] if x["auth"]]
    pending = list(exchanges)

    def http(method, url, headers, timeout):
        x = pending.pop(0)
        sent.append((method, url, headers["authorization"]))
        return _Answer(x["status"], x["answer"])

    control = StarterControl("https://starter.test/", c["token"], http, "agent")
    for x in exchanges:
        assert control(x["action"])[0] == x["status"]
    assert sent == [("POST", f"https://starter.test/rehearsal/{x['action']}", f"Bearer {c['token']}") for x in exchanges]
    assert pending == []


class _Watcher:
    ready = True

    def ready_seen(self):
        pass

    def years(self):
        return [2026, 2027]

    def stop(self):
        pass

    def resync(self):
        pass

    def changed_paths(self, paths):
        self.paths = paths

    def ask_freeze(self, night):
        return {"night": night, "state": "asked"}, True

    def freeze_state(self):
        (frozen,) = [c for c in GRANT["grant_to_container"] if (c["method"], c["path"]) == ("GET", "/freeze")]
        return frozen["answer"]

    def freeze_for(self, night):
        pass

    def installing(self):
        return False


class _Calls(server.Calls):
    def put(self, work):
        from concurrent.futures import Future

        done = Future()
        done.set_result(work())
        return done


def test_every_shape_of_key_a_purge_can_name_is_in_the_contract(monkeypatch):
    """Every key the watcher's purge lists can name (`files.purge_urls`: the index, each live
    copy of `site_store.desired_live_copies`, each fixed-name file of `files.fixed_paths`), built
    by the writers' own path builders for a current and a trailing season, is the contract's
    `purge_paths`, which the starter's suite holds every one of to its purge rule
    (watcher-starter/test/purge.test.ts): a new shape of key fails here until both sides take it.
    The live copies' `=` (the season parts, the top-100 file) once failed every purge naming one
    (the rehearsal, Sat 2026-12-26)."""
    import src.constants as constants

    from datetime import datetime, timezone

    from src.google.team_parts import TEAM_PART_STARTS

    monkeypatch.setattr(constants, "CURR_YEAR", 2027)
    # The live set as the writers decide it (`desired_live_copies`, the review of pull request
    # 207, L4) over a planted index holding one of each kind of file and some that are never
    # live: a new kind of live copy added there fails here until the contract names it.
    events = {2027: [{"key": "2027isde1", "start_date": "2027-02-28", "end_date": "2027-03-01"}],
              2026: [{"key": "2026mnbt2", "start_date": "2027-02-28", "end_date": "2027-03-01"},
                     {"key": "2026casj", "start_date": "2026-03-20", "end_date": "2026-03-22"}]}
    planted = ["team_years/2027.limit=100.metric=epa", *[f"team_years/2027.part={s}" for s in TEAM_PART_STARTS],
               "season_figures/2027", "season_figures/2026", "event/2027isde1", "event/2026mnbt2", "event/2026casj",
               "team/254", "events/2027", "team_figures/2027.part=0", "team_years/2027"]
    at = int(datetime(2027, 2, 28, 18, tzinfo=timezone.utc).timestamp() * 1000)
    live = sorted(site_store.desired_live_copies({p: f"v2/{p}" for p in planted}, events, 2027, at))
    built = {site_store.INDEX_KEY}
    built |= {site_store.live_key(p) for p in live}
    for year in (2027, 2026):
        built |= {site_store.r2_key(p) for p in files.fixed_paths(year)}
    want = set(GRANT["purge_paths"]["paths"])
    assert sorted(built) == sorted(want), sorted(built ^ want)
    # And the purge list names each at the data address, as the starter's rule reads it.
    data = f"https://{GRANT['data_address']}"
    urls = files.purge_urls(data, True, live, [p for y in (2027, 2026) for p in files.fixed_paths(y)])
    assert sorted(u[len(data) + 1:] for u in urls) == sorted(want)


def test_the_watcher_answers_the_grants_calls_as_written():
    for call in GRANT["grant_to_container"]:
        body = b"" if call["body"] is None else json.dumps(call["body"]).encode()
        status, answer = server.answer(_Watcher(), _Calls(), call["method"], call["path"], body)
        assert status == call["status"], call
        if "answer" in call:
            assert answer == call["answer"], call


class _PastWatcher(_Watcher):
    def __init__(self):
        self.results = []

    def past_result(self, result):
        self.results.append(result)
        return None

    def installing(self):
        return bool(self.results)

    def past_report(self):
        return GRANT["past_runs"]["report"]["answer"]


def test_no_freeze_while_a_past_season_result_waits_to_be_installed():
    """Between taking a result and installing it the watcher holds a season the past copy
    does not (a window close's season, still as last computed): it answers ``/freeze`` 409,
    so the grant starts no nightly pass that would read the two apart as ``watcher-differs``,
    and asks again at its next cycle."""
    p = GRANT["past_runs"]
    w = _PastWatcher()
    ask = json.dumps({"night": "2026-03-21"}).encode()
    assert server.answer(w, _Calls(), "POST", "/freeze", ask)[0] == 200
    call = p["grant_to_container"][0]
    server.answer(w, _Calls(), call["method"], call["path"], json.dumps(call["body"]).encode())
    status, body = server.answer(w, _Calls(), "POST", "/freeze", ask)
    assert (status, body) == (p["freeze_while_installing"]["status"], {"detail": "a past-season result waits to be installed"})


def test_the_watcher_answers_the_grants_past_calls_as_written():
    """``POST /past`` with each body the grant hands over is taken (200), to be installed at
    the watcher's next cycle; a body outside the contract's shape is refused (400) and
    taken nowhere."""
    p = GRANT["past_runs"]
    w = _PastWatcher()
    for call in p["grant_to_container"]:
        status, _ = server.answer(w, _Calls(), call["method"], call["path"], json.dumps(call["body"]).encode())
        assert status == call["status"], call
    assert w.results == [call["body"] for call in p["grant_to_container"]]
    for bad in ({"year": 2025}, {**p["grant_to_container"][0]["body"], "rows": False},
                {**p["grant_to_container"][0]["body"], "epoch": "3"}):
        status, _ = server.answer(w, _Calls(), "POST", "/past", json.dumps(bad).encode())
        assert status == 400, bad
    assert len(w.results) == len(p["grant_to_container"])


def test_the_watcher_reports_its_installs_as_written(monkeypatch, tmp_path, row_store):
    """``GET /past`` answers the installs of the results handed over in the contract's shape:
    each finished (rows sent, index written, files settled) by season and serial, and each
    still installing; a finished one is answered at every call while the process lives."""
    from tests.watcher_harness import Slice

    p = GRANT["past_runs"]["report"]
    sl = Slice(monkeypatch, tmp_path, row_store)
    w = sl.watcher()
    from src.watcher.watcher import Installing

    (done,) = p["answer"]["finished"]
    (left,) = p["answer"]["installing"]
    w.installs = [Installing({"year": done["year"], "serial": done["serial"], "rows": True}, finished=True),
                  Installing({"year": left["year"], "serial": left["serial"], "rows": "whole"})]
    for _ in range(2):
        status, body = server.answer(w, _Calls(), p["method"], p["path"], b"")
        assert (status, body) == (p["status"], p["answer"])


def test_a_past_season_run_reports_its_result_as_written(monkeypatch):
    """The run reads its season and serial from the instance name the grant gave it, and
    ends by ``POST /past-done`` with exactly the contract's body; an answer other than 200
    is raised, so the run ends without a result (the grant's ``past-run-ended``)."""
    from src.watcher import past_run

    p = GRANT["past_runs"]
    for name, value in p["container_env"].items():
        monkeypatch.setenv(name, value)
    assert past_run.instance_serial(settings.required("WATCHER_INSTANCE"), int(p["command"][-1])) == 1
    with pytest.raises(past_run.NotThisRun):
        past_run.instance_serial(GRANT["watcher_instance"], 2025)
    with pytest.raises(past_run.NotThisRun):
        past_run.instance_serial(p["instance"], 2019)
    for x in p["run_to_grant"]:
        if x["from"] != p["instance"] and not x["from"].startswith("past-"):
            continue
        sent = []

        def post(path, body, x=x):
            sent.append((path, body))
            return x["status"], x["answer"]

        b = x["body"]
        if x["status"] == 200:
            past_run.report(b["year"], b["serial"], b["epoch"], b["close"], b["rows"], post=post)
        else:
            with pytest.raises(past_run.ResultRefused):
                past_run.report(b["year"], b["serial"], b["epoch"], b["close"], b["rows"], post=post)
        assert sent == [(x["path"], b)]


def test_the_container_settings_are_the_ones_the_watcher_reads(monkeypatch):
    for name, value in GRANT["container_env"].items():
        monkeypatch.setenv(name, value)
    assert settings.required("WATCHER_GRANT") == GRANT_STARTER
    assert settings.required("WATCHER_INSTANCE") == GRANT["watcher_instance"]
    assert settings.required("WATCHER_DATA_URL") == f"https://{GRANT['data_address']}"


def test_the_calendar_is_read_as_written(private):
    """The failure check takes the calendar the grant writes, and its watch windows are the
    watcher's own (``asking.watch_window``) for the same events."""
    c = GRANT["calendar"]
    windows = sorted(w for w in (asking.watch_window(e) for e in c["events"]) if w is not None)
    assert [list(w) for w in windows] == c["body"]["watch_windows"]
    assert failures._parse_calendar(json.dumps(c["body"]).encode())["watch_windows"] == c["body"]["watch_windows"]
    assert c["key"] == failures.CALENDAR_KEY


def test_the_watch_windows_are_judged_on_the_calendar_clock(private, monkeypatch):
    """The grant's windows are calendar times: under a clock plan the failure check judges
    the wall time's rehearsal time against them, so a rehearsal's watcher is judged late on
    the rehearsal's watch day, and not by the wall's date."""
    monkeypatch.setenv("WATCHER_RUNS", "starter")  # where the starter runs a watcher
    c = GRANT["calendar"]
    private.put(failures.CALENDAR_KEY, json.dumps(c["body"]).encode(), site_store.PRIVATE_CACHE, "application/json")
    wall = datetime(2026, 12, 23, 1, 0, tzinfo=timezone.utc)
    at = [wall]
    monkeypatch.setattr(failures, "now", lambda: at[0])
    plan = {"start_wall": "2026-12-23T00:00:00Z", "segments": [{"from": "2026-03-21T17:00:00Z", "to": "2026-03-21T20:00:00Z", "rate": 1}]}
    late = lambda: [i.reason for i in failures.verdict(at[0]).failing if i.source == "watcher"]  # noqa: E731
    with failures.run("watcher", long=True) as run:
        run.checkpoint()
        at[0] = wall.replace(minute=5)
        monkeypatch.delenv("CLOCK_PLAN", raising=False)
        assert late() == []  # the wall's 2026-12-23 is no watch day
        monkeypatch.setenv("CLOCK_PLAN", json.dumps(plan))
        assert late() == ["late"]  # its rehearsal time, 2026-03-21 18:05, is
        run.checkpoint()


def test_a_grant_that_stopped_writing_its_calendar_is_the_starter_late(private, monkeypatch):
    """The grant writes the calendar at every cycle (30 s); one older than the rule's
    seconds (on the wall clock, whatever the calendar clock) is the source ``starter`` late,
    whether or not the day is a watch day. No calendar at all (no starter has run, as in
    production before the cutover) is no lateness."""
    monkeypatch.setenv("WATCHER_RUNS", "starter")  # where the starter runs a watcher
    c = GRANT["calendar"]
    written = datetime.fromtimestamp(c["body"]["written_ms"] / 1000, tz=timezone.utc)
    seconds = failures.SOURCES["starter"].late["seconds"]
    at = [written]
    monkeypatch.setattr(failures, "now", lambda: at[0])
    late = lambda: [i.reason for i in failures.verdict(at[0]).failing if i.source == "starter"]  # noqa: E731
    at[0] = written + timedelta(seconds=seconds + 1)
    assert late() == []  # no calendar written
    body = {**c["body"], "watch_windows": []}  # no watch day
    private.put(failures.CALENDAR_KEY, json.dumps(body).encode(), site_store.PRIVATE_CACHE, "application/json")
    at[0] = written + timedelta(seconds=seconds)
    assert late() == []
    at[0] = written + timedelta(seconds=seconds + 1)
    assert late() == ["late"]
    item = next(i for i in failures.verdict(at[0]).failing if i.source == "starter")
    assert failures.check_title(item) == f"Starter late: the grant has written no calendar for {seconds} s"


def test_the_starter_record_is_read_as_written(private, monkeypatch):
    """The source ``starter``'s record parses as every source's does, and its failure
    counts at the failure check while it is visible."""
    monkeypatch.setenv("WATCHER_RUNS", "starter")  # where the starter runs a watcher
    r = GRANT["starter_record"]
    assert r["key"] == failures._key("starter")
    private.put(r["key"], json.dumps(r["body"]).encode(), site_store.PRIVATE_CACHE, "application/json")
    failures._parse_record(json.dumps(r["body"]).encode(), "starter")
    at = datetime(2026, 3, 21, 18, 5, tzinfo=timezone.utc)
    monkeypatch.setattr(failures, "now", lambda: at)
    starter = [(i.reason, i.kind, i.subject) for i in failures.verdict(at).failing if i.source == "starter"]
    assert starter == [("failed", "purge-failed", "purge")]


def test_every_failure_kind_the_grant_writes_is_a_kind_of_the_failure_check():
    """The grant writes the records of ``starter`` and ``past-season-run`` itself
    (``watcher-starter/src/record.ts``): each failure kind it writes is one the failure
    check knows and titles, so a failing item reaches Sentry with its title."""
    import re

    text = (Path(__file__).resolve().parents[2] / "watcher-starter" / "src" / "record.ts").read_text()
    kinds = set()
    for name in ("FAILURE_KINDS", "PAST_FAILURE_KINDS"):
        listed = re.search(rf"export const {name} = \[([^\]]*)\]", text)
        assert listed is not None, name
        kinds |= set(re.findall(r'"([a-z-]+)"', listed.group(1)))
    assert {"purge-failed", "past-run-ended", "requests-refused", "request-refused", "past-refused"} <= kinds
    for kind in kinds:
        assert kind in failures.KINDS_FAILURE, kind
        assert failures.title("starter", kind, None), kind


class _Answer:
    def __init__(self, status, body):
        self.status_code = status
        self.text = json.dumps(body)

    def json(self):
        return json.loads(self.text)


class _Session:
    def __init__(self, status, body):
        self.answer = _Answer(status, body)
        self.sent = []

    def request(self, method, url, data=None, headers=None, timeout=None):
        self.sent.append((method, url, json.loads(data)))
        return self.answer


def _client(holder, status, answer):
    c = HolderClient("http://row-store.test", "token-for-tests", lambda: holder)
    c._session = _Session(status, answer)
    return c


def test_the_publish_openings_are_sent_and_read_as_written():
    for o in HOLDER["openings"]:
        body = {**o["body"], "schema": o["body"]["schema"] or schema_version()}
        meta = {k: v for k, v in body.items() if k not in ("source", "holder")}
        c = _client(o["holder"], o["status"], o.get("answer", {"publish": 1, "in_force": 0}))
        if o["client"] == "lease-lost":
            with pytest.raises(HolderOlder):
                c.begin("watcher", meta)
        elif o["client"] == "refused":
            # Refused for another reason: not the lost right.
            with pytest.raises(RowStoreRefused) as refused:
                c.begin("watcher", meta)
            assert not isinstance(refused.value, HolderOlder)
        else:
            assert c.begin("watcher", meta) == 1
        assert c._session.sent == [("POST", "http://row-store.test/_row-store/main/publish", body)]


def test_the_lost_right_is_read_by_its_code_not_its_wording():
    """A 409 at the opening whose detail reads like the older holder's but carries no code is
    a refusal; the code alone says the right is lost."""
    o = next(o for o in HOLDER["openings"] if o["client"] == "lease-lost")
    meta = {k: v for k, v in {**o["body"], "schema": schema_version()}.items() if k not in ("source", "holder")}
    c = _client(o["holder"], 409, {"detail": o["answer"]["detail"]})
    with pytest.raises(RowStoreRefused) as refused:
        c.begin("watcher", meta)
    assert not isinstance(refused.value, HolderOlder)


def test_an_older_holder_refused_is_lease_lost(failures_seen):
    """The row store's refusal of an older holder stops the watcher's writes as
    ``watcher-lease-lost``, not as a row store failure retried next cycle."""
    o = next(o for o in HOLDER["openings"] if o["client"] == "lease-lost")
    rows = Rows(_client(o["holder"], o["status"], o["answer"]), 500, 0.05)
    rows.written[(2026, "year")] = record.Held({}, {})
    rows.planned[(2026, "year")] = record.Held({}, {})
    row = Row(k="2026", ord="0", cols={}, h="h1", body="{}")
    with failures.run("watcher", long=True):
        rows._publish(2026, {"year": {"2026": (row, "d:v:g")}}, None)
    assert rows.lost
    assert ("watcher", "fail", "watcher-lease-lost", "row_store/holder") in failures_seen
    assert not [f for f in failures_seen if f[2] == "row-store-failed"]
