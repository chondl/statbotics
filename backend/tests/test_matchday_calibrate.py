"""The calibration run of the stand-in (`matchday/calibrate.py`), against a fake TBA and a fake
stand-in: what it compares and how it reports. The real calibration reaches TBA and is not a
test (`make matchday-calibrate`)."""
from matchday import calibrate


class FakeResponse:
    def __init__(self, status, content):
        self.status_code = status
        self.content = content


class FakeSession:
    def __init__(self, answers):
        self.answers = answers
        self.asked = []

    def get(self, url, headers, timeout):
        self.asked.append((url, headers))
        return FakeResponse(*self.answers[url])


def test_the_sample_is_drawn_by_the_seed_and_repeats():
    paths = [f"event/2026e{i}/matches" for i in range(200)]
    first = calibrate.sample_paths(paths, 50, 20260321)
    assert first == calibrate.sample_paths(list(reversed(paths)), 50, 20260321)
    assert len(first) == 50 and first == sorted(first) and set(first) <= set(paths)
    assert calibrate.sample_paths(paths[:3], 50, 1) == sorted(paths[:3])


def test_each_path_is_compared_byte_for_byte_with_its_status_and_reported():
    base = "https://tba.invalid/api/v3/"
    session = FakeSession({base + "a": (200, b"[1]"), base + "b": (200, b"[2]"), base + "c": (404, b"{}")})
    served = {"a": (200, b"[1]"), "b": (200, b"[2, 3]"), "c": (200, b"{}")}
    ticks = iter([0.0, 0.1, 1.0, 1.25, 2.0, 2.5])
    fetch = calibrate.tba_fetch(session, "key", base, clock=lambda: next(ticks))
    results = calibrate.compare(["a", "b", "c"], fetch, served.__getitem__)
    assert [r.same for r in results] == [True, False, False]
    assert [r.answer_ms for r in results] == [100, 250, 500]
    assert all(h["X-TBA-Auth-Key"] == "key" for _, h in session.asked)
    out = calibrate.lines(results)
    assert out[0] == "calibrate: a same (200, 3 bytes, 100 ms)"
    assert out[1] == "calibrate: b differs (TBA 200 3 bytes, stand-in 200 6 bytes)"
    assert out[2] == "calibrate: c differs (TBA 404 2 bytes, stand-in 200 2 bytes)"
    assert out[-1] == "calibrate: 3 paths, 1 same, 2 differ; TBA answer ms p50=250 p95=500 max=500"


def test_a_path_of_the_recording_the_stand_in_does_not_hold_stops_the_run():
    fetch = lambda path: (200, b"[]", 5)  # noqa: E731
    try:
        calibrate.compare(["x"], fetch, lambda path: None)
    except SystemExit as stop:
        assert "does not hold x" in str(stop)
    else:
        raise AssertionError("a path the stand-in does not hold must stop the run")
