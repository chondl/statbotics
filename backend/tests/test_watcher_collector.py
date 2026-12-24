"""The watcher's long-lived state is kept out of the garbage collector's passes.

A full collection walks every object the collector tracks. The watcher holds about 2 GB
for its whole life (the past seasons, TBA's answers, the row records), so a full pass fell
due in whichever step allocated and held it for up to 12.8 CPU s locally. The rebuild ends
by collecting once and freezing what the process then holds (``send.hold_frozen``), so a
cycle's passes walk only what was made since: the cycle's own season objects."""

import gc
from typing import Iterator

import pytest

import tests.watcher_fakes as wf
from src.row_store import send
from src.watcher.config import GRANT_NONE, Settings


@pytest.fixture
def thawed() -> Iterator[None]:
    """The real freeze, given back after the test so the suite's process is collected as
    usual."""
    depth = send._frozen_depth[0]
    yield
    gc.unfreeze()
    send._held_frozen[0] = False
    send._frozen_depth[0] = depth


def test_rebuild_freezes_what_the_watcher_holds(monkeypatch, thawed):
    w, tba = wf.world(monkeypatch, wf.two_events(), s=Settings(grant=GRANT_NONE), hold_frozen=send.hold_frozen)
    with wf.running(w):
        w.rebuild()
        frozen = gc.get_freeze_count()
        tracked_at_rebuild = len(gc.get_objects())
        for n in range(1, 4):
            tba.answers["event/2026aaa/matches"][0] = wf.match("2026aaa", 1, wf.A_TEAMS, 10 * n)
            w.cycle()
            w.drain()
        tracked = gc.get_objects()
    # Everything the process held at the rebuild's end is frozen, the watcher's state among
    # it; a full pass after a cycle walks only what the cycles made, a small share.
    assert frozen > 0 and tracked_at_rebuild < frozen // 100
    assert not any(o is w.answers or o is w.past for o in tracked)
    assert len(tracked) < frozen // 10, (len(tracked), frozen)


def test_held_freeze_outlives_a_publish_step(thawed):
    """The row store step's own freeze (``_collector_frozen``) gives back only what it
    froze: after it the watcher's held objects are still frozen."""
    held = [[n] for n in range(3)]
    send.hold_frozen()
    assert not any(o is held for o in gc.get_objects())
    with send._collector_frozen():
        pass
    assert not any(o is held for o in gc.get_objects())


def test_the_entry_freezes_at_its_rebuild():
    """Only the fakes leave it out: the watcher's entry builds the real freeze."""
    from src.watcher.__main__ import build

    w = build(Settings(grant=GRANT_NONE), wf.FakeStore(), "i1")
    assert w._hold_frozen is send.hold_frozen
