"""A deploy's hand-over of the write right leaves no cycle without a writer (the match-day
watcher's details, "A deploy"; the watcher-in-production design, "Lateness across a ship").

The grant starts the new release's watcher beside the old one; once the new one is ready it
asks the old one to stop (`POST /stop`) and gives the right to the new one when the old one's
container has ended. The old watcher's `/stop` arrives during one of its cycles, and the right
comes free during one of the new watcher's cycles. Counted in cycles of the test's clock (30 s
apart), a score that appears just before both cycles is written in that cycle: by the old
watcher, whose cycle in progress still hands over what it computed, and the new watcher hands
over its own work in the cycle during which the right came free. Before this, both of those
cycles handed over nothing, and the score waited two cycles more.

The grant here is `lease.ts`'s rule in Python (test_watcher_right's `LeaseModel`).
"""

from datetime import datetime, timezone

from src.watcher.config import GRANT_STARTER, Settings
from src.watcher.grant import Grant
from tests import watcher_fakes as wf
from tests.test_watcher_right import LeaseModel

T0 = datetime(2026, 3, 21, 18, 0, tzinfo=timezone.utc)
SCORE_KEY = (2026, "matches", "2026aaa_qm1")


def _written_in(w, key):
    """The cycles whose batches carrying ``key`` this watcher wrote."""
    return [b.cycle for b in w.rows.batches if key in b.items]


def test_a_hand_over_leaves_no_cycle_without_a_writer(monkeypatch):
    clock = wf.Clock(monkeypatch, T0.timestamp())
    model = LeaseModel(clock.ms)
    s = Settings(grant=GRANT_STARTER, cycle_s=30)
    old, _ = wf.world(monkeypatch, wf.two_events(), s=s, grant=Grant("old", post=model.post, lease_s=s.lease_s))
    new, tba = wf.world(monkeypatch, wf.two_events(), s=s, grant=Grant("new", post=model.post, lease_s=s.lease_s))
    with wf.running(old), wf.running(new):
        old.rebuild()
        new.rebuild()
        old.cycle()  # cycle 1: the old watcher holds the right and writes
        old.drain()
        assert old.grant.holder() is not None
        clock.move(5)
        new.cycle()  # cycle 1 of the new one: ready, without the right, writes nothing
        new.drain()
        assert new.rows.batches == []

        # A score appears; both watchers' next cycles see it.
        clock.move(23)
        tba.answers["event/2026aaa/matches"][0] = wf.match("2026aaa", 1, wf.A_TEAMS, 77)
        old.keeper.step()
        clock.move(1)

        compute_new = new._compute

        def new_compute(*args):
            """During the new watcher's cycle 2: the old watcher's cycle 2, the grant's `/stop`
            arriving mid-way (during its compute), its last writes, its end, and the grant
            freeing the right when its container ended (`lease.ended`)."""
            compute_old = old._compute

            def stop_mid_cycle(*a):
                old.stop()
                return compute_old(*a)

            old._compute = stop_mid_cycle
            old.cycle()
            old._compute = compute_old
            old.drain()
            old.finish()
            old.keeper.stop()
            old.grant.release()
            model.right = None  # the old container ended: the grant frees the right
            new._compute = compute_new
            return compute_new(*args)

        new._compute = new_compute
        new.cycle()  # the new watcher's cycle 2, begun while the old one held the right
        new.drain()

    # The old watcher's cycle in progress at /stop handed over the score it computed.
    assert _written_in(old, SCORE_KEY) == [1, 2]
    # The new watcher took the right during its cycle 2 and handed that cycle's work over.
    assert new.grant.holder() is not None
    assert {b.cycle for b in new.rows.batches} == {2}
    # Cycles without a writer between the old watcher's last write and the new one's first: 0.
    last_old = max(b.cycle for b in old.rows.batches)
    first_new = min(b.cycle for b in new.rows.batches)
    assert first_new - last_old == 0
