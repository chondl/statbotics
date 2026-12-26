"""A watcher that outlives its removal (the watcher-in-production design, "One writer at every
moment"; its details, "A watcher that outlives its removal").

Deleting a starter does not stop its containers: in the short measurement of Fri 2026-12-25 a
watcher went on cycling 10.5 and 15 minutes after its container application was deleted (SEEN,
its cycle lines, rows 0 and files 0). The way back and the put-back therefore retire the starter
first (the grant stops its watcher, which exits) and remove it only then
(test_writer_switch.WayBack, watcher-starter/test/retire.test.ts). These tests hold what a
watcher does if it does outlive its removal, for 15 minutes of the test's clock:

- its starter gone, its calls unanswered: it starts no write once less than half the lease is
  left (30 s after its last answered renewal), writes no row, file, index or frozen set for the
  rest of its life, and records ``watcher-blind`` (``starter/lease``) in its own source's record
  (``failures/watcher.json``), the one object it still writes;
- the grant having given the right to another instance: its next renewal (within
  ``WATCHER_RENEW_S``) is refused and it starts no write after it.

The grant is `lease.ts`'s rule in Python (test_watcher_right's `LeaseModel`).
"""

from datetime import datetime, timezone

from src.watcher.config import GRANT_STARTER, Settings
from src.watcher.grant import Grant
from tests import watcher_fakes as wf
from tests.test_watcher_right import LeaseModel

T0 = datetime(2026, 3, 21, 18, 0, tzinfo=timezone.utc)
FIFTEEN_MINUTES_S = 15 * 60


def _score(tba, n):
    tba.answers["event/2026aaa/matches"][0] = wf.match("2026aaa", 1, wf.A_TEAMS, n)


def _live(monkeypatch, clock, model):
    s = Settings(grant=GRANT_STARTER, blind_s=145)
    w, tba = wf.world(monkeypatch, wf.two_events(), s=s, grant=Grant("old", post=model.post, lease_s=s.lease_s))
    return w, tba, s


def _cycles(w, tba, clock, s, seconds, writes_seen):
    """Cycles every 30 s, the keeper renewing every WATCHER_RENEW_S, a new score each cycle;
    each batch handed to a sink is noted with the test clock's time it was written."""
    n = 100
    for _ in range(int(seconds // 30)):
        n += 1
        _score(tba, n)
        before = (len(w.rows.batches), len(w.files.batches))
        w.cycle()
        w.drain()
        if (len(w.rows.batches), len(w.files.batches)) != before:
            writes_seen.append(clock.ms())
        for _ in range(3):
            clock.move(s.renew_s)
            w.keeper.step()


def test_a_watcher_whose_starter_was_deleted_writes_nothing_for_15_minutes(monkeypatch, failures_seen):
    clock = wf.Clock(monkeypatch, T0.timestamp())
    model = LeaseModel(clock.ms)
    w, tba, s = _live(monkeypatch, clock, model)
    writes = []
    with wf.running(w):
        w.rebuild()
        _cycles(w, tba, clock, s, 60, writes)
        assert writes, "it wrote while its starter answered"
        model.silent = True  # the starter deleted: no call is answered again
        removed_ms = clock.ms()
        last_answered_ms = removed_ms  # the keeper's last renewal was answered just before
        _cycles(w, tba, clock, s, FIFTEEN_MINUTES_S, writes)
    window_ms = s.lease_s * 1000 / 2
    assert [t for t in writes if t > last_answered_ms + window_ms] == []
    assert w.grant.holder() is None or not w.grant.writable()
    assert ("watcher", "fail", "watcher-blind", "starter/lease") in failures_seen


def test_a_watcher_let_go_by_the_grant_starts_no_write_after_its_next_renewal(monkeypatch):
    clock = wf.Clock(monkeypatch, T0.timestamp())
    model = LeaseModel(clock.ms)
    w, tba, s = _live(monkeypatch, clock, model)
    writes = []
    with wf.running(w):
        w.rebuild()
        _cycles(w, tba, clock, s, 60, writes)
        assert writes
        given_ms = clock.ms()
        # The grant let it go and gave the right to the new instance, which keeps renewing it
        # (its time stands past the test's 15 minutes).
        model.right = (99, given_ms + 2 * FIFTEEN_MINUTES_S * 1000, "new")
        _cycles(w, tba, clock, s, FIFTEEN_MINUTES_S, writes)
    assert [t for t in writes if t > given_ms + s.renew_s * 1000] == []
    assert w.grant.holder() is None
