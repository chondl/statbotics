"""Reporting to Sentry from the server (interfaces 5.1): the route-error cap,
a Sentry that refuses or times out, what is removed before sending, ``init``
and the ``--test`` entry. Events reach the ``sentry_sent`` fixture (the
replaced ``SENDER``); nothing reaches Sentry."""

import json
from datetime import datetime, timedelta, timezone

import pytest
import sentry_sdk
from fastapi import FastAPI
from fastapi.testclient import TestClient

import main
from src import failures
from src.failures import sentry

T0 = datetime(2026, 12, 16, 23, 0, tzinfo=timezone.utc)


@pytest.fixture
def clock(monkeypatch):
    box = {"at": T0}
    monkeypatch.setattr(failures, "now", lambda: box["at"])
    return box


@pytest.fixture
def client():
    """An app with main.py's handler for uncaught errors and one failing route."""
    app = FastAPI()
    app.add_exception_handler(Exception, main.report_route_error)

    @app.get("/boom")
    def boom(token: str = ""):
        raise LookupError("no such season")

    return TestClient(app, raise_server_exceptions=False)


def test_the_eleventh_error_of_one_kind_in_a_day_from_a_route_is_a_sentry_log_line(
    client, clock, sentry_sent
):
    for _ in range(11):
        assert client.get("/boom").status_code == 500
    kinds = [e.get("type", "error") for e in sentry_sent]
    assert kinds == ["error"] * 10 + ["log"]
    main_exc = sentry_sent[0]["exception"]["values"][-1]
    assert main_exc["type"] == "LookupError"
    # Titled by what failed, in plain words; one issue per route pattern and cause.
    assert main_exc["value"] == "API request failed: /boom — no such season"
    assert sentry_sent[0]["tags"] == {"part": "server", "subject": "/boom"}
    assert sentry_sent[0]["fingerprint"] == ["api-request", "/boom", "LookupError", "boom"]
    # The cap is per UTC day: the next day starts again.
    clock["at"] = T0 + timedelta(hours=2)
    client.get("/boom")
    assert sentry_sent[-1]["level"] == "error"


def test_the_cap_counts_each_distinct_error_on_its_own(clock, sentry_sent, monkeypatch):
    monkeypatch.setenv("SENTRY_ERRORS_PER_DAY", "1")

    def raise_(exc):
        try:
            raise exc
        except Exception as e:  # noqa: BLE001 - handed to route_error as a route would
            sentry.route_error(e, title="API request failed: /x", part="server")

    raise_(KeyError("a"))
    raise_(KeyError("a"))
    raise_(ValueError("a"))
    assert [e.get("type", "error") for e in sentry_sent] == ["error", "log", "error"]


def test_the_cap_counts_each_route_apart_as_the_fingerprint_does(clock, sentry_sent, monkeypatch):
    """Review of feedback release 3: the cap was keyed on type and top frame alone while
    the issue is per route, so a route's errors could use up another route's cap and its
    issue never open."""
    monkeypatch.setenv("SENTRY_ERRORS_PER_DAY", "1")

    def raise_(pattern):
        try:
            raise KeyError("a")
        except KeyError as e:
            sentry.route_error(e, title=f"API request failed: {pattern}", part="server", subject=pattern)

    raise_("/v3/events")
    raise_("/v3/events")
    raise_("/v3/matches")
    assert [e.get("type", "error") for e in sentry_sent] == ["error", "log", "error"]


def test_errors_differing_only_in_their_text_share_one_cap(clock, sentry_sent):
    """Seeing-ship review, finding 14: the cap was keyed on the error's text,
    so 200 errors with 200 texts were 200 Sentry errors."""

    def raise_(text):
        try:
            raise LookupError(text)
        except LookupError as e:
            sentry.route_error(e, title="API request failed: /x", part="server")

    for i in range(200):
        raise_(f"no such season {i}")
    kinds = [e.get("type", "error") for e in sentry_sent]
    assert kinds.count("error") == 10 and kinds.count("log") == 190


def test_a_refused_or_timed_out_send_is_printed_and_the_run_s_outcome_is_unchanged(
    monkeypatch, capsys, private
):
    """Review focus 2: Sentry down never fails a run."""
    for error in (ConnectionRefusedError("refused"), TimeoutError("timed out")):

        def refuse(event, error=error):
            raise error

        monkeypatch.setattr(sentry, "SENDER", refuse)
        with failures.run("job-team-refresh", long=True) as run:
            run.fail("write-failed", "team/254")
            run.note("tba-limited", "2027casf")
        assert run.failed
        record = json.loads(private.objects["failures/job-team-refresh.json"])
        assert record["last_finished"] is not None
        out = capsys.readouterr().out
        assert out.count("sentry: not sent: ") == 2
        assert type(error).__name__ in out


def test_the_transport_prints_what_it_drops(capsys):
    transport = sentry._PrintingTransport.__new__(sentry._PrintingTransport)
    transport.on_dropped_event("status_429")
    assert capsys.readouterr().out == "sentry: not sent: status_429\n"


def test_no_request_header_cookie_user_or_secret_reaches_the_sender(client, sentry_sent, monkeypatch):
    monkeypatch.setenv("TBA_AUTH_KEY", "tba-value-123")
    client.get("/boom?year=2026&key=tba-value-123", headers={"X-Secret-Header": "s3cr3t-header"})
    sent = json.dumps(sentry_sent)
    assert sentry_sent and "s3cr3t" not in sent and "X-Secret-Header" not in sent
    assert "tba-value-123" not in sent
    # The title and the subject name the request by its path alone; the request keeps
    # its query string (F13.3).
    assert sentry_sent[0]["tags"]["subject"] == "/boom"
    assert sentry_sent[0]["message"] == "API request failed: /boom"
    # The route error's event carries the request's path and query string, the
    # secret value in it removed, and nothing else of the request.
    assert sentry_sent[0]["request"] == {"url": "/boom?year=2026&key=[removed]"}
    event = sentry.before_send(
        {
            "level": "error",
            "request": {
                "url": "https://api.example/v3/team/254?year=2026&key=tba-value-123",
                "headers": {"Cookie": "s3cr3t"},
                "cookies": {"session": "s3cr3t"},
                "query_string": "year=2026&key=tba-value-123",
            },
            "user": {"ip_address": "203.0.113.9"},
        }
    )
    # F13.3 (owner, Tue 12-15): a request's path and query string are sent; a secret
    # value is removed wherever it appears, a query string included.
    assert event == {"level": "error", "request": {"url": "/v3/team/254?year=2026&key=[removed]"}}


def test_secrets_and_r2_hosts_are_removed_from_every_string(monkeypatch):
    monkeypatch.setenv("TBA_AUTH_KEY", "tba-value-123")
    monkeypatch.setenv("R2_ACCESS_KEY_ID", "key-id-456")
    monkeypatch.setenv("R2_SECRET_ACCESS_KEY", "secret-789")
    text = "tba-value-123 key-id-456 secret-789 https://abc.r2.cloudflarestorage.com/x"
    assert sentry.scrub({"a": [text], text: 1}) == {
        "a": ["[removed] [removed] [removed] https://[removed]/x"],
        "[removed] [removed] [removed] https://[removed]/x": 1,
    }


def test_a_storage_address_loses_its_host_and_query_string_and_others_keep_theirs():
    """F13.3 (owner, Tue 12-15): query strings are sent, since the mirror's
    addresses carry no personal data and no secret; a storage address's query
    string could only be a signature, so it goes with the host."""
    text = (
        "GET https://abc.r2.cloudflarestorage.com/statbotics-private/x?X-Amz-Signature=abc&k=v "
        "failed; then http://127.0.0.1:8000/v3/data/update_curr_year?year=2026#top answered 500"
    )
    out = sentry.scrub(text, ())
    assert out == (
        "GET https://[removed]/statbotics-private/x failed; "
        "then http://127.0.0.1:8000/v3/data/update_curr_year?year=2026#top answered 500"
    )


def test_a_google_storage_address_loses_its_query_string():
    """Google's storage client puts the request's address in its error text. A
    resumable upload's address carries ``upload_id``, which stands for
    authorisation to write that object for up to a week, and a signed address
    carries ``X-Goog-Signature``: the query string of every address at
    storage.googleapis.com goes, by host, its path stays."""
    text = (
        "PUT https://storage.googleapis.com/upload/storage/v1/b/statbotics-staging-site/o"
        "?uploadType=resumable&upload_id=ADPycdt-SECRET 503; "
        "GET https://statbotics-staging-site.storage.googleapis.com/x?X-Goog-Signature=abc#f failed"
    )
    assert sentry.scrub(text, ()) == (
        "PUT https://storage.googleapis.com/upload/storage/v1/b/statbotics-staging-site/o 503; "
        "GET https://statbotics-staging-site.storage.googleapis.com/x failed"
    )


def test_a_secret_value_in_a_query_string_is_removed():
    text = "GET http://127.0.0.1:8000/v3/x?year=2026&key=tba-value-123 answered 500"
    assert sentry.scrub(text, ("tba-value-123",)) == "GET http://127.0.0.1:8000/v3/x?year=2026&key=[removed] answered 500"


def test_init_is_idempotent_and_sends_nothing_with_an_empty_sentry_dsn(monkeypatch):
    calls = []
    monkeypatch.setattr(sentry_sdk, "init", lambda **kw: calls.append(kw))
    monkeypatch.setattr(sentry, "_initialized", False)
    monkeypatch.setenv("SENTRY_DSN", "")
    sentry.init()
    sentry.init()
    assert calls == []
    assert not sentry_sdk.get_client().is_active()

    monkeypatch.setattr(sentry, "_initialized", False)
    monkeypatch.setenv("SENTRY_DSN", "https://public@o1.ingest.us.sentry.io/2")
    monkeypatch.setenv("RELEASE_COMMIT", "a" * 40)
    sentry.init()
    sentry.init()
    [options] = calls
    assert options["release"] == "a" * 40
    assert options["send_default_pii"] is False
    assert options["include_local_variables"] is False
    assert options["default_integrations"] is False
    assert options["before_send"] is sentry.before_send
    # The machine's name is not sent (seeing-ship review, finding 13).
    assert options["server_name"] == ""


def test_a_report_with_no_error_must_name_its_fault(sentry_sent):
    """Without a stack trace Sentry groups by the message's text, so a reworded title
    would open a new issue: a report with no error carries a fingerprint."""
    with pytest.raises(ValueError):
        sentry.error(None, "Something happened", part="server")
    assert sentry_sent == []


def _transport():
    """A real ``_PrintingTransport`` for a DSN nothing is sent to (no send is made)."""
    from sentry_sdk.client import _get_options

    return sentry._PrintingTransport(_get_options(dsn="https://public@o1.ingest.us.sentry.io/2"))


def _log_envelope():
    from sentry_sdk._log_batcher import LogBatcher
    from sentry_sdk.envelope import Envelope

    log = {"time_unix_nano": 1, "severity_text": "warn", "severity_number": 13, "body": "x", "attributes": {}}
    return Envelope(items=[LogBatcher._to_envelope_item([log])])


def test_a_log_line_the_sdk_drops_under_a_rate_limit_is_counted_and_printed(capsys, monkeypatch):
    """F13.4: the SDK drops a log line it holds back for Sentry's rate limit by
    recording it as lost, never through ``on_dropped_event``; it was neither
    counted nor printed."""
    monkeypatch.setattr(sentry, "DROPS", 0)
    transport = _transport()
    transport._disabled_until["log_item"] = datetime.now(timezone.utc) + timedelta(hours=1)
    assert transport._prepare_envelope(_log_envelope()) is None
    assert sentry.DROPS == 1
    assert capsys.readouterr().out == "sentry: not sent: ratelimit_backoff (log_item)\n"


def test_a_failed_send_is_counted_and_printed_once(capsys, monkeypatch):
    monkeypatch.setattr(sentry, "DROPS", 0)
    _transport()._handle_request_error(_log_envelope(), loss_reason="network")
    assert sentry.DROPS == 1
    assert capsys.readouterr().out == "sentry: not sent: network (log_item)\n"


def test_the_test_entry_sends_one_error_and_one_log_line_titled_as_a_test_from_the_server(
    sentry_sent, monkeypatch
):
    monkeypatch.setattr(sentry, "_initialized", False)
    assert sentry.main(("--test",)) == 0
    [event, line] = sentry_sent
    assert event["level"] == "error"
    assert event["message"] == "Test report from the server (release 000000000000)"
    assert event["tags"] == {"part": "server", "kind": "test"}
    assert event["fingerprint"] == ["server test error"]
    # A test report is no fault of production: its own environment (the issue hygiene design).
    assert event["environment"] == "test"
    assert line["type"] == "log"
    assert line["body"] == "Test log line from the server (release 000000000000)"
    assert line["attributes"] == {"part": "server", "kind": "test", "release": "0" * 40}
    assert sentry.main(()) == 2


def test_the_test_entry_puts_its_mark_in_both(sentry_sent, monkeypatch):
    """``make sentry-test`` reads the log line back from Sentry by its mark."""
    monkeypatch.setattr(sentry, "_initialized", False)
    assert sentry.main(("--test", "--mark", "st-1797348642")) == 0
    assert [e.get("message", e.get("body")) for e in sentry_sent] == [
        "Test report from the server (release 000000000000) st-1797348642",
        "Test log line from the server (release 000000000000) st-1797348642",
    ]
    assert sentry.main(("--test", "--mark")) == 2


def test_the_test_entry_fails_when_its_error_is_not_sent(monkeypatch, capsys):
    """Seeing-ship review, finding 16: it answered 0 with nothing delivered."""

    def refuse(event):
        raise ConnectionRefusedError("refused")

    monkeypatch.setattr(sentry, "_initialized", True)
    monkeypatch.setattr(sentry, "SENDER", refuse)
    assert sentry.main(("--test",)) == 1
    assert "sentry: not sent: ConnectionRefusedError" in capsys.readouterr().out
    # The SDK's transport dropping it counts too.
    monkeypatch.setattr(sentry, "SENDER", lambda event: sentry._PrintingTransport.on_dropped_event(None, "status_429"))
    assert sentry.main(("--test",)) == 1
    # So does the log line alone.
    monkeypatch.setattr(sentry, "SENDER", lambda event: event.get("type") == "log" and refuse(event))
    assert sentry.main(("--test",)) == 1
