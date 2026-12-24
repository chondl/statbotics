"""The report of a match-day rehearsal run (the design, "The report"): each pass rule passing
and failing at its bound, too little evidence failing with its reason, a missing input giving
no verdict, the reported figure, and the printed lines. Built observations, no network."""
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List

import pytest

from matchday import observations as obs
from matchday import report as rp
from matchday import run_lines as rl
from matchday.run_lines import Missing, RunLine
from tests.fake_gcs import FakeBucket

RUN = "2026-03-21-20270105T1600Z"
# The plan: 2.5 rehearsal hours at rate 3 (50 wall minutes), the real-pace hours
# 16:00-20:00Z at rate 1 (wall 16:50-20:50Z), then rate 3 to the window's end.
PLAN = {"start_wall": "2027-01-05T16:00:00Z", "segments": [
    {"from": "2026-03-21T13:30:00Z", "to": "2026-03-21T16:00:00Z", "rate": 3},
    {"from": "2026-03-21T16:00:00Z", "to": "2026-03-21T20:00:00Z", "rate": 1},
    {"from": "2026-03-21T20:00:00Z", "to": "2026-03-22T04:15:00Z", "rate": 3}]}
DIST = {"seed": 20260321,
        "clump": {"from": "2026-03-21T17:00:00Z", "to": "2026-03-21T18:00:00Z", "release_every_s": 900},
        "slow": {"from": "2026-03-21T18:00:00Z", "to": "2026-03-21T19:00:00Z",
                 "extra_ms_p50": 500, "extra_ms_p95": 3000, "no_answer_share": 0.002},
        "corrections": {"share": 0.01, "after_s": 600}}
WALL0 = datetime(2027, 1, 5, 16, 50, tzinfo=timezone.utc)
REH0 = datetime(2026, 3, 21, 16, 0, tzinfo=timezone.utc)


def iso(t: datetime) -> str:
    return t.strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def W(m: float) -> datetime:
    """The wall time `m` minutes into the real-pace hours."""
    return WALL0 + timedelta(minutes=m)


def R(m: float) -> datetime:
    return REH0 + timedelta(minutes=m)


RUN_INFO = obs.RunInfo(
    run=RUN, day="2026-03-21", window=("2026-03-21T13:30:00Z", "2026-03-22T04:15:00Z"),
    release="ecd2c474a1b2c3d4", pipeline="google", pipeline_host="https://statbotics-matchday-abc-uc.a.run.app",
    plan=PLAN, disturbances=DIST, traffic_file="traffic/2026-11-21-2026-12-20.jsonl.gz", multiplier=5,
    left_out_later_season=0,
    real_pace_hours=("2026-03-21T16:00:00Z", "2026-03-21T20:00:00Z"), daily_jobs_not_sent=(), stopped=None)

TICK_MINUTES = list(range(0, 250, 5))  # 0 to 245: 48 in the real-pace hours, and the next two


def tick(m: float, **kw: Any) -> obs.Tick:
    t = obs.Tick(wall=iso(W(m)), rehearsal=iso(R(m)), route=rp.TICK_ROUTE, http=200, status="started",
                 reason=None, seconds=0.5)
    return replace(t, **kw)


def line(source: str, start: datetime, duration_s: float, **kw: Any) -> RunLine:
    """A finish line as the pipeline sends it: a tick's gate run (the conductor's trigger, one
    probe, a cycle started) or a cycle, which carries no season (only the reprocess job's
    lines do)."""
    gate = source == "tick"
    base = dict(run=f"{source[:4]}{int(start.timestamp())}", source=source,
                trigger=rp.GATE_TRIGGER if gate else "tick", at=start + timedelta(seconds=duration_s),
                duration_s=duration_s, outcome="ok", season=None, note_kinds="", failure_kinds="",
                scheduled=1.0 if gate else None, probes=1.0 if gate else None, idle=0.0 if gate else None,
                row_store_owed=None if gate else 0.0, row_store_send_s=None)
    base.update(kw)
    return RunLine(**base)


def publish(i: int, m: float, send_s: float = 20.0) -> obs.Publish:
    return obs.Publish(publish=i, opened_seen_wall=iso(W(m) + timedelta(seconds=60)),
                       committed_at=iso(W(m) + timedelta(seconds=60 + send_s)))


def request(at: datetime, size: str, seconds: float, **kw: Any) -> obs.Request:
    r = obs.Request(wall=iso(at), kind="recorded", client="3f9c0a1b2d4e", size=size, path="/v3/matches",
                    status=200, seconds=seconds, cached=False, queued=False, late_s=0.0, loop_late_s=0.0,
                    error=None)
    return replace(r, **kw)


def score(i: int, m: float, visible_after_s: float = 240.0, **kw: Any) -> obs.Score:
    appeared = W(m) + timedelta(seconds=30)
    s = obs.Score(match=f"2026txhou_qm{i}", correction=False, appeared_wall=iso(appeared),
                  appeared_rehearsal=iso(R(m) + timedelta(seconds=30)),
                  visible_wall=iso(appeared + timedelta(seconds=visible_after_s)), polls=17)
    return replace(s, **kw)


COMPARISON = "\n".join(
    [f"row-store-fill 2025 {t} upserts=0 deletes=0 count=10 equal=yes" for t in
     ("year", "events", "team_years", "team_events", "matches")]
    + [f"row-store-fill 2026 {t} upserts=0 deletes=0 count=10 equal=yes" for t in
       ("year", "events", "team_years", "team_events", "matches", "teams")]) + "\n"


def good() -> Dict[str, Any]:
    """A run that passes every rule: a tick every five minutes, each starting a 100 s cycle
    whose publish writes for 20 s a minute after the tick; five ordinary and five bulk answers
    in each send window; a score per period, visible four minutes after it appeared."""
    ticks = [tick(m) for m in TICK_MINUTES]
    lines: List[RunLine] = []
    pubs, reqs, scores = [], [], []
    for i, m in enumerate(TICK_MINUTES):
        lines.append(line("tick", W(m) + timedelta(seconds=0.2), 0.3))
        lines.append(line("cycle-current", W(m) + timedelta(seconds=3), 100.0))
        pubs.append(publish(i, m))
        for k in range(5):
            at = W(m) + timedelta(seconds=62 + 3 * k)
            reqs.append(request(at, "ordinary", 0.5))
            reqs.append(request(at, "bulk", 1.5, cached=k == 0))
        scores.append(score(i, m))
    return dict(run=RUN_INFO, ticks=ticks, requests=reqs, scores=scores, publishes=pubs, run_lines=lines,
                comparison=COMPARISON)


def run(budget: bool = True, **over: Any) -> rp.Report:
    data = good()
    data.update(over)
    return rp.judge(rp.Inputs(**data), budget=budget, pipeline="google")


def out_line(report: rp.Report, prefix: str) -> str:
    found = [x for x in report.lines if x.startswith(prefix)]
    assert len(found) == 1, (prefix, report.lines)
    return found[0]


# -- rule 1 -------------------------------------------------------------------------------

def test_rule_1():
    ok = run()
    assert ok.verdicts[1].state == "pass"
    assert out_line(ok, "rule 1 ") == ("rule 1 publishes end before the next is due: pass ticks=48 busy=0 "
                                       "cycles=48 longest=100 s")

    # One tick answered pipeline-busy fails the rule.
    data = good()
    # As in the first real run: a busy tick enters no run, so it has no finish line and starts
    # no cycle; the busy answer alone is its failure, never "too little evidence".
    data["ticks"][10] = replace(data["ticks"][10], status="skipped", reason="pipeline-busy", seconds=0.0677264420010033)
    busy_at = rp.utc(data["ticks"][10].wall)
    lines = [x for x in data["run_lines"] if not (busy_at <= x.start < busy_at + timedelta(minutes=5))]
    busy = run(ticks=data["ticks"], run_lines=lines)
    assert busy.verdicts[1].state == "fail"
    assert "busy=1" in out_line(busy, "rule 1 ")
    assert busy.verdicts[1].failed == ["the tick at Tue 01-05 09:40 PT answered pipeline-busy"]
    assert busy.verdicts[1].short == []

    # A cycle that ends exactly at the next tick has not ended before it; one second sooner has.
    for duration, state in ((297.0, "fail"), (296.0, "pass")):
        data = good()
        lines = [x if not (x.source == "cycle-current" and x.start == W(50) + timedelta(seconds=3))
                 else line("cycle-current", x.start, duration) for x in data["run_lines"]]
        assert run(run_lines=lines).verdicts[1].state == state, duration

    # Outside the real-pace hours a late cycle is not judged.
    data = good()
    lines = data["run_lines"] + [line("cycle-current", W(-20) + timedelta(seconds=3), 900.0)]
    early = [tick(-20, rehearsal=iso(R(0) - timedelta(minutes=60)))]
    assert run(ticks=early + data["ticks"], run_lines=lines).verdicts[1].state == "pass"


# The first real run's lines (2026-03-21-20261222T2133Z, Tue 12-22 17:30 to 17:35 PT), cut
# down to the rows the report reads: two ticks the conductor sent, each starting a cycle; the
# cycle of the first; and the payment run that followed that cycle (a tick run of its own,
# `_pay_live_debts_after_cycles`, which inherited the tick's trigger and, throttled after the
# tick's answer, sent its finish line 3.4 s after its start with duration_s 0.0, so it seems
# to start inside the second tick's sending).
REAL_TICKS = [
    obs.Tick(wall="2026-12-23T01:30:00.005Z", rehearsal="2026-03-21T20:00:27.005Z", route=rp.TICK_ROUTE, http=200,
             status="backgrounded", reason=None, seconds=7.468984739000007),
    obs.Tick(wall="2026-12-23T01:35:00.000Z", rehearsal="2026-03-21T20:05:27.000Z", route=rp.TICK_ROUTE, http=200,
             status="backgrounded", reason=None, seconds=5.372523513000488),
]


def real_row(timestamp: str, run_id: str, source: str, trigger: str, duration_s: float, **figures: Any) -> Dict[str, Any]:
    out = {"timestamp": timestamp, "run": run_id, "source": source, "trigger": trigger, "outcome": "ok",
           "note_kinds": "", "failure_kinds": "", "tags[duration_s,number]": duration_s, "tags[season,number]": None}
    for name in ("scheduled", "probes", "idle", "row_store_owed", "row_store_send_s"):
        out[f"tags[{name},number]"] = figures.get(name)
    return out


def real_rows(payment_trigger: str) -> List[Dict[str, Any]]:
    return [
        real_row("2026-12-23T01:30:07.445353+00:00", "bf05817b", "tick", "scheduler", 5.6,
                 scheduled=1.0, probes=1.0, idle=0.0),
        real_row("2026-12-23T01:34:56.104650+00:00", "8122d644", "cycle-current", "tick", 287.0,
                 row_store_owed=0.0, row_store_send_s=16.277264971000022),
        real_row("2026-12-23T01:34:59.499461+00:00", "3170a8a3", "tick", payment_trigger, 0.0,
                 scheduled=0.0, probes=0.0, idle=0.0, row_store_owed=0.0),
        real_row("2026-12-23T01:35:05.344273+00:00", "72cf068d", "tick", "scheduler", 3.5,
                 scheduled=1.0, probes=1.0, idle=0.0),
    ]


def test_a_tick_s_own_line_is_told_from_a_payment_line():
    # Before the payment had a request of its own its run carried the conductor's trigger and
    # no gate figure; after, the server's own trigger `tick`. Either way the tick at 01:35 is
    # matched to its own run, never to the payment that seemed to start within its sending.
    for payment_trigger in ("scheduler", "tick"):
        lines = [rl.line_from_row(r) for r in real_rows(payment_trigger)]
        own = rp._tick_lines(REAL_TICKS, lines)
        assert {i: x.run for i, x in own.items()} == {0: "bf05817b", 1: "72cf068d"}, payment_trigger
        assert rp.is_payment(lines[2]) and not rp.is_payment(lines[0]) and not rp.is_payment(lines[3])
    # A gate run that failed before its decision counted no gate figure: an unreadable snapshot,
    # which only the gate records, keeps it the tick's own; a kind either run could record does
    # not tell them apart, and the report stops naming it.
    undecided = replace(rl.line_from_row(real_rows("scheduler")[3]), outcome="failed", scheduled=0.0, probes=0.0)
    assert not rp.is_payment(replace(undecided, failure_kinds="snapshot-unreadable:1"))
    with pytest.raises(ValueError, match=r"run 72cf068d ended stopped \(read-failed:1\) with no gate figure"):
        rp.is_payment(replace(undecided, outcome="stopped", failure_kinds="read-failed:1"))


def test_ambiguous_or_unidentifiable_tick_lines_are_refused_naming_them():
    lines = [rl.line_from_row(r) for r in real_rows("scheduler")]
    # Two gate runs starting within one tick's sending: truly ambiguous.
    twin = replace(lines[3], run="0badf00d", at=lines[3].at + timedelta(seconds=1))
    with pytest.raises(ValueError, match=r"2 tick finish lines \(runs 72cf068d, 0badf00d\) for the tick sent at "
                                         r"2026-12-23T01:35:00.000Z"):
        rp._tick_lines(REAL_TICKS, lines + [twin])
    # A tick line without its gate figures cannot be told from a payment.
    blind = replace(lines[2], probes=None)
    with pytest.raises(ValueError, match="run 3170a8a3 carries no probes"):
        rp._tick_lines(REAL_TICKS, [lines[0], lines[1], blind, lines[3]])
    with pytest.raises(ValueError, match="run 3170a8a3 carries no trigger"):
        rp._tick_lines(REAL_TICKS, [lines[0], lines[1], replace(lines[2], trigger=None), lines[3]])


def test_cycles_are_the_current_season_s_by_their_source():
    # Real cycle lines carry no season (the helper builds them so): rule 1 counts them by
    # their source.
    lines = [rl.line_from_row(r) for r in real_rows("tick")]
    assert lines[1].season is None
    assert "cycles=48" in out_line(run(), "rule 1 ")


def _at10() -> datetime:
    return rp.utc(good()["ticks"][10].wall)


def _in10(x: RunLine) -> bool:
    return _at10() <= x.start < _at10() + timedelta(minutes=5)


def test_a_tick_whose_own_run_failed_fails_rule_1():
    # The review's probe: the tick answered 500 (an unreadable snapshot), its run failed and
    # started nothing.
    data = good()
    data["ticks"][10] = replace(data["ticks"][10], http=500, status="error", reason="snapshot-unreadable")
    lines = [x for x in data["run_lines"] if not (_in10(x) and x.source == "cycle-current")]
    lines = [replace(x, outcome="failed", scheduled=0.0, probes=0.0, failure_kinds="snapshot-unreadable:1")
             if _in10(x) and x.source == "tick" else x for x in lines]
    got = run(ticks=data["ticks"], run_lines=lines).verdicts[1]
    assert got.state == "fail"
    assert got.failed == ["the tick at Tue 01-05 09:40 PT ended failed (snapshot-unreadable:1)"]


def test_a_cycle_inside_a_busy_tick_s_interval_is_counted():
    data = good()
    data["ticks"][10] = replace(data["ticks"][10], status="skipped", reason="pipeline-busy")
    lines = [x for x in data["run_lines"] if not _in10(x)]
    lines.append(line("cycle-current", _at10() + timedelta(seconds=12), 200.0, outcome="failed"))
    got = run(ticks=data["ticks"], run_lines=lines).verdicts[1]
    assert got.figures == "ticks=48 busy=1 cycles=48 longest=200 s not ok=1"
    assert got.failed == ["the tick at Tue 01-05 09:40 PT answered pipeline-busy",
                          "the cycle started at Tue 01-05 09:40 PT ended failed"]
    assert got.short == []


def test_failed_payments_are_never_a_tick_s_own_line():
    data = good()
    # After the payment's own request: trigger `tick`, ignored whatever its outcome.
    after = data["run_lines"] + [line("tick", _at10() + timedelta(seconds=2), 0.0, trigger="tick", outcome="failed",
                                      scheduled=0.0, probes=0.0, idle=0.0)]
    assert run(run_lines=after).verdicts[1].state == "pass"
    # Before it, as in the first real run: a payment that failed on the row store's bound, with
    # the tick's trigger and no gate figure, is a payment.
    owed = line("tick", _at10() + timedelta(seconds=2), 1923.0, outcome="failed", scheduled=0.0, probes=0.0,
                idle=0.0, failure_kinds="row-store-owed:1")
    assert rp.is_payment(owed)
    assert run(run_lines=data["run_lines"] + [owed]).verdicts[1].state == "pass"
    # One that failed with no kind the payment or the gate alone records, where the tick's own
    # line and its cycle's are missing, cannot stand in for them: the report stops naming it.
    lines = [x for x in data["run_lines"] if not _in10(x)]
    unknown = line("tick", _at10() + timedelta(seconds=1), 0.0, outcome="failed", scheduled=0.0, probes=0.0, idle=0.0)
    with pytest.raises(ValueError, match=f"run {unknown.run} ended failed \\(no failure kind\\) with no gate figure"):
        run(run_lines=lines + [unknown])


# -- rule 2 -------------------------------------------------------------------------------

def test_rule_1_a_failed_cycle_did_not_end_in_time():
    data = good()
    lines = [x if not (x.source == "cycle-current" and x.start == W(65) + timedelta(seconds=3))
             else line("cycle-current", x.start, 20.0, outcome="failed", failure_kinds="write-failed")
             for x in data["run_lines"]]
    got = run(run_lines=lines)
    assert got.verdicts[1].state == "fail"
    assert any("ended failed (write-failed)" in f for f in got.verdicts[1].failed)
    assert "not ok=1" in out_line(got, "rule 1 ")


def test_rule_2():
    ok = run()
    assert ok.verdicts[2].state == "pass"
    assert out_line(ok, "rule 2 ") == ("rule 2 answers inside targets while publishes write: pass ordinary "
                                       "p99=0.50 s n=240 (uncached 0.50 s), bulk p99=1.50 s n=240 (uncached 1.50 s)")

    def with_slow(size: str, seconds: float, n: int, **kw: Any) -> rp.Report:
        data = good()
        slow = [i for i, r in enumerate(data["requests"]) if r.size == size][:n]
        for i in slow:
            data["requests"][i] = replace(data["requests"][i], seconds=seconds, **kw)
        return run(requests=data["requests"])

    # The 99th percentile of 240 answers is the 238th: three slow answers move it, two do not.
    assert with_slow("ordinary", 2.0, 3).verdicts[2].state == "pass"
    assert with_slow("ordinary", 2.01, 2).verdicts[2].state == "pass"
    over = with_slow("ordinary", 2.01, 3)
    assert over.verdicts[2].state == "fail" and "ordinary p99 2.01 s is over 2 s" in over.verdicts[2].failed
    assert with_slow("bulk", 5.0, 3).verdicts[2].state == "pass"
    assert with_slow("bulk", 5.01, 3).verdicts[2].state == "fail"
    # Cached answers count; the uncached figure is printed beside.
    cached = with_slow("ordinary", 2.5, 3, cached=True)
    assert cached.verdicts[2].state == "fail" and "(uncached 0.50 s)" in out_line(cached, "rule 2 ")
    # Burst clients' answers are reported, not judged.
    assert with_slow("ordinary", 9.0, 3, kind="burst").verdicts[2].state == "pass"
    assert with_slow("ordinary", 0.1, 1, kind="burst", status=429).verdicts[2].state == "pass"
    # A judged client's request refused 429, answered 5xx or not answered fails the rule,
    # however fast: a refusal never vanishes from the judgement.
    refused = with_slow("ordinary", 0.01, 1, status=429)
    assert refused.verdicts[2].state == "fail"
    assert "requests in send windows not answered: refused 429 1" in refused.verdicts[2].failed
    assert with_slow("bulk", 0.01, 1, status=503).verdicts[2].state == "fail"
    none = with_slow("ordinary", 60.0, 2, status=None)
    assert "requests in send windows not answered: no answer 2" in none.verdicts[2].failed
    assert "no answer 2" in out_line(none, "limits: ")
    # A load that fell behind its schedule is too little evidence, saying so; its lateness is
    # inside `seconds`, which runs from when each request was due.
    behind = with_slow("ordinary", 0.5, 2, late_s=4.0, loop_late_s=3.5)
    assert behind.verdicts[2].state == "fail"
    assert ("the load fell behind its schedule: 2 judged requests in send windows sent over 1 s late (latest 4.0 s):"
            " 2 held by the conductor's own loop, 0 waiting for a free thread") in behind.verdicts[2].short
    threads = with_slow("ordinary", 0.5, 1, late_s=4.0)
    assert "0 held by the conductor's own loop, 1 waiting for a free thread" in threads.verdicts[2].short[0]
    assert with_slow("ordinary", 0.5, 3, late_s=0.5).verdicts[2].state == "pass"

    # An answer outside every send window is not judged; a tick payment's window counts as any.
    data = good()
    outside = [request(W(m) + timedelta(seconds=200), "ordinary", 9.0) for m in TICK_MINUTES]
    assert run(requests=data["requests"] + outside).verdicts[2].state == "pass"
    payment = obs.Publish(publish=999, opened_seen_wall=iso(W(7)), committed_at=iso(W(7) + timedelta(seconds=10)))
    assert run(requests=data["requests"] + outside, publishes=data["publishes"] + [payment]).verdicts[2].state == "pass"
    inside = [request(W(7), "ordinary", 9.0) for _ in range(3)]
    assert run(requests=data["requests"] + inside, publishes=data["publishes"] + [payment]).verdicts[2].state == "fail"
    # A request that started before a window opens and was still answering in it overlaps it.
    overlap = [request(W(7) - timedelta(seconds=30), "ordinary", 40.0) for _ in range(3)]
    assert run(requests=data["requests"] + overlap, publishes=data["publishes"] + [payment]).verdicts[2].state == "fail"


# -- rule 3 -------------------------------------------------------------------------------

def test_rule_3():
    ok = run()
    assert ok.verdicts[3].state == "pass"
    assert out_line(ok, "rule 3 ") == (
        "rule 3 new score visible within 6 min: pass scores=48 late=0 p50=4 min 00 s p90=4 min 00 s "
        "p99=4 min 00 s max=4 min 00 s; to the API by minute 4-5:48; not chosen, not counted: within 11 min "
        "48 of 48, behind the publish that should carry it by at most 30 s and the cached minute 48 of 48")
    for after, state in ((360.0, "pass"), (361.0, "fail")):
        data = good()
        data["scores"][5] = score(5, TICK_MINUTES[5], visible_after_s=after)
        got = run(scores=data["scores"])
        assert got.verdicts[3].state == state, after
    assert "late=1" in out_line(got, "rule 3 ")
    assert "6 min 01 s" in got.verdicts[3].failed[0]


def test_rule_3_s_unchosen_forms_are_figures_never_the_verdict():
    """The owner's rule is six minutes; the staying-current page's restatements are printed
    beside, not counted, and none is ever printed as the verdict's pass."""
    # Visible 8 min 40 s after appearing: the owner's rule fails, though 11 minutes would hold.
    scores = [score(i, m, visible_after_s=520.0) for i, m in enumerate(TICK_MINUTES)]
    got = run(scores=scores)
    assert got.verdicts[3].state == "fail" and got.lines[-1] == "matchday: fail (rule 3)"
    line3 = out_line(got, "rule 3 ")
    assert line3.startswith("rule 3 new score visible within 6 min: fail scores=48 late=48")
    assert "not chosen, not counted: within 11 min 48 of 48" in line3
    # Its carrying publish (the first tick at least the edge age after it, here the next one)
    # committed 5 min 50 s after the appearance: 8 min 40 s is past it and the cached minute.
    assert "the cached minute 0 of 48" in line3
    assert "to the API by minute 8-9:48" in line3
    # A score in the stand-in's edge age at a tick waits for the tick after.
    appeared = W(10) - timedelta(seconds=30)
    assert rp.carrying_publish(appeared, good()["ticks"], good()["publishes"]).publish == 3


# -- rule 4 -------------------------------------------------------------------------------

def test_rule_4():
    ok = run()
    assert ok.verdicts[4].state == "pass"
    assert out_line(ok, "rule 4 ") == "rule 4 row store equals the pipeline's tables: pass tables=11 equal=11"
    bad = run(comparison=COMPARISON.replace("2025 matches upserts=0 deletes=0 count=10 equal=yes",
                                            "2025 matches upserts=3 deletes=0 count=10 equal=no"))
    assert bad.verdicts[4].state == "fail" and bad.verdicts[4].failed == ["2025 matches not equal"]
    # Lines of the job's own log are not tables; a table line of another form is refused.
    assert run(comparison="RUN job-row-store-fill finished\n" + COMPARISON).verdicts[4].state == "pass"
    with pytest.raises(ValueError):
        run(comparison="row-store-fill 2026 matches equal=yes\n")


# -- too little evidence, and missing inputs ----------------------------------------------

def test_missing_evidence_fails():
    data = good()
    # Fewer than 200 answers of a size in send windows.
    few = run(requests=[r for r in data["requests"] if r.size == "ordinary"][:199] +
              [r for r in data["requests"] if r.size == "bulk"])
    assert few.verdicts[2].state == "fail"
    assert few.verdicts[2].short == ["199 ordinary answers in send windows, 200 needed"]
    # A tick without its finish line.
    no_line = run(run_lines=[x for x in data["run_lines"] if not (x.source == "tick" and x.start < W(1))])
    assert no_line.verdicts[1].state == "fail"
    assert no_line.verdicts[1].short == ["the tick at Tue 01-05 08:50 PT has no finish line"]
    # A tick that started a cycle with no finish line; a tick not answered.
    no_cycle = run(run_lines=[x for x in data["run_lines"] if not (x.source == "cycle-current" and x.start < W(1))])
    assert no_cycle.verdicts[1].short == ["a cycle the tick at Tue 01-05 08:50 PT started has no finish line"]
    ticks = list(data["ticks"])
    ticks[0] = replace(ticks[0], http=None, status=None)
    assert run(ticks=ticks).verdicts[1].short == ["the tick at Tue 01-05 08:50 PT was not answered"]
    ticks[0] = replace(ticks[0], http=503, status=None)
    assert run(ticks=ticks).verdicts[1].short == [
        "the tick at Tue 01-05 08:50 PT answered 503 without the gate's status"]
    no_figure = [replace(x, scheduled=None) if x.source == "tick" and x.start < W(1) else x for x in data["run_lines"]]
    assert run(run_lines=no_figure).verdicts[1].short == [
        "the finish line of the tick at Tue 01-05 08:50 PT carries no scheduled"]
    # A watch ended at 30 minutes.
    scores = list(data["scores"])
    scores[0] = replace(scores[0], visible_wall=None, polls=120)
    ended = run(scores=scores)
    assert ended.verdicts[3].state == "fail"
    assert ended.verdicts[3].short == ["the watch of 2026txhou_qm0 at Tue 01-05 08:50 PT ended at 30 minutes"]
    # A publish never seen committed.
    pubs = list(data["publishes"])
    pubs[3] = replace(pubs[3], committed_at=None)
    assert run(publishes=pubs).verdicts[2].short == [
        "publish 3, seen writing at Tue 01-05 09:06 PT, was never seen committed"]
    # A comparison that printed no table, or none of the current season.
    assert run(comparison="").verdicts[4].short == ["the comparison printed no table"]
    only_past = "\n".join(x for x in COMPARISON.splitlines() if " 2025 " in x)
    assert run(comparison=only_past).verdicts[4].short == ["the comparison printed no table of 2026"]
    # Nothing in the hours judged.
    assert run(ticks=[], scores=[]).verdicts[1].short == ["no tick in the hours judged"]
    assert run(scores=[]).verdicts[3].short == ["no score appeared in the hours judged"]


def test_missing_input_gives_no_verdict_naming_it():
    got = run(run_lines=Missing("SENTRY_AUTH_TOKEN is not set"), comparison=Missing("no runs/x/comparison.txt"))
    assert got.verdicts[1].state == "no verdict"
    assert out_line(got, "rule 1 ") == ("rule 1 publishes end before the next is due: no verdict "
                                        "(missing: run lines (SENTRY_AUTH_TOKEN is not set))")
    assert out_line(got, "rule 4 ").endswith("no verdict (missing: comparison (no runs/x/comparison.txt))")
    assert got.verdicts[2].state == "pass" and got.verdicts[3].state == "pass"
    assert out_line(got, "figure ") == "figure owed rows: no figure (missing: run lines (SENTRY_AUTH_TOKEN is not set))"
    assert got.lines[-1] == "matchday: no verdict (rule 1, 4 missing an input)"
    assert got.exit_status == 1
    for name, rule in (("ticks", 1), ("requests", 2), ("scores", 3), ("publishes", 2)):
        assert run(**{name: Missing("no part")}).verdicts[rule].state == "no verdict", name


def test_report_reads_its_inputs_and_names_a_missing_file():
    bucket = FakeBucket()
    data = good()
    obs.write_run(bucket, RUN_INFO)
    for file in ("ticks", "requests", "scores"):
        w = obs.PartWriter(bucket, RUN, file, lambda: 0.0)
        for x in data[file]:
            w.add(x)
        w.flush()
    periods = []

    def lines(period):
        periods.append(period)
        return data["run_lines"]

    inputs = rp.read_inputs(bucket, RUN, lines)
    assert inputs.ticks == data["ticks"] and inputs.run_lines == data["run_lines"]
    assert inputs.publishes == Missing(f"no part of runs/{RUN}/publishes/")
    assert inputs.comparison == Missing(f"no runs/{RUN}/comparison.txt: the comparison did not run")
    assert periods == [(datetime(2027, 1, 5, 15, 0, tzinfo=timezone.utc),
                        datetime(2027, 1, 6, 0, 5, tzinfo=timezone.utc))]
    bucket.put(f"runs/{RUN}/comparison.txt", COMPARISON.encode())
    assert rp.read_inputs(bucket, RUN, lines).comparison == COMPARISON
    with pytest.raises(SystemExit, match="no verdict"):
        rp.read_inputs(FakeBucket(), RUN, lines)
    assert rp.pipeline_of(RUN_INFO.pipeline) == ("google", True)
    with pytest.raises(SystemExit):
        rp.pipeline_of("cloudflare")


# -- the reported figure ------------------------------------------------------------------

def test_owed_rows_figure():
    data = good()
    lines = list(data["run_lines"])
    # The cycle of the tick at minute 50 left 1,234 rows owed; the score that appeared before
    # it became visible after the next publish, 7 min 30 s after it appeared.
    i = next(k for k, x in enumerate(lines) if x.source == "cycle-current" and x.start == W(50) + timedelta(seconds=3))
    lines[i] = replace(lines[i], row_store_owed=1234.0, note_kinds="row-store-behind:1")
    scores = list(data["scores"])
    scores[9] = score(9, 45, visible_after_s=450.0)
    # A cycle that noted row-store-behind with nothing owed (a complete send with no time for
    # its check), and a tick payment with rows owed, are not counted; nor is a past season's
    # (the trailing season's cycle, the reprocess job's publish).
    j = next(k for k, x in enumerate(lines) if x.source == "cycle-current" and x.start == W(100) + timedelta(seconds=3))
    lines[j] = replace(lines[j], note_kinds="row-store-behind:1")
    t = next(k for k, x in enumerate(lines) if x.source == "tick" and x.start == W(150) + timedelta(seconds=0.2))
    lines[t] = replace(lines[t], row_store_owed=500.0)
    lines.append(line("cycle-trailing", W(-100), 100.0, row_store_owed=99.0))
    lines.append(line("job-reprocess", W(-90), 100.0, row_store_owed=98.0, season=2025))
    # Before the real-pace hours, a cycle with rows owed counts for the whole day only.
    lines.append(line("cycle-current", W(-30), 100.0, row_store_owed=10.0))
    got = run(run_lines=lines, scores=scores)
    assert [x for x in got.lines if x.startswith(("figure", "  cycle"))] == [
        "figure owed rows: cycles leaving owed rows 2 (real-pace 1), scores late by them 1, latest 7 min 30 s",
        "  cycle Tue 01-05 08:20 PT owed=10",
        "  cycle Tue 01-05 09:40 PT owed=1,234",
    ]
    # The figure fails no rule by itself: rule 1 passes; the late score fails rule 3 on its own.
    assert got.verdicts[1].state == "pass" and got.verdicts[3].state == "fail"
    # A cycle line without row_store_owed gives no figure.
    lines[i] = replace(lines[i], row_store_owed=None)
    assert out_line(run(run_lines=lines), "figure ") == (
        "figure owed rows: no figure (1 cycle finish lines without row_store_owed)")


def test_figure_without_budget():
    data = good()
    pubs = list(data["publishes"])
    pubs[10] = publish(10, TICK_MINUTES[10], send_s=241.0)  # opened at +60 s, committed after the next tick
    pubs[11] = publish(11, TICK_MINUTES[11], send_s=240.0)  # committed exactly at the next tick
    scores = list(data["scores"])
    scores[9] = score(9, TICK_MINUTES[9], visible_after_s=700.0)
    got = run(budget=False, publishes=pubs, scores=scores)
    assert [x for x in got.lines if x.startswith(("figure", "  publish"))] == [
        "figure unsent rows: publishes still sending at the next tick 1 (real-pace 1), "
        "scores late by them 1, latest 11 min 40 s, publishes with no next tick 1",
        "  publish 10 seen writing at Tue 01-05 09:41 PT",
    ]


# -- per kind of hour, the limits line, the printed lines ---------------------------------

def test_verdicts_per_kind_of_hour():
    data = good()
    lines = [x if not (x.source == "cycle-current" and x.start == W(65) + timedelta(seconds=3))
             else line("cycle-current", x.start, 400.0) for x in data["run_lines"]]
    reqs = data["requests"] + [request(W(5) + timedelta(seconds=62), "bulk", 1.0, kind="burst", queued=True),
                               request(W(5) + timedelta(seconds=62), "ordinary", 0.1, status=429, queued=True)]
    got = run(run_lines=lines, requests=reqs)
    assert got.verdicts[1].state == "fail"
    assert [x for x in got.lines if x.startswith("  rule 1")] == [
        "  rule 1 calm: pass ticks=24 busy=0 cycles=24 longest=100 s",
        "  rule 1 clump: fail ticks=12 busy=0 cycles=12 longest=400 s; the cycle started at Tue 01-05 09:55 PT "
        "ended at Tue 01-05 10:01 PT, after the next tick at Tue 01-05 10:00 PT",
        "  rule 1 slow: pass ticks=12 busy=0 cycles=12 longest=100 s",
    ]
    # Each kind of hour holds fewer than 200 answers of a size: per kind, too little evidence.
    assert out_line(got, "  rule 2 calm: ").startswith("  rule 2 calm: fail")
    assert out_line(got, "limits: ") == "limits: 429 answers 1 (bursts 0), queued 2 (bursts 1); no answer 0"


def test_disturbed_hours_reported_not_judged(monkeypatch):
    """The owner's choice 2, option (b): the verdict rests on the calm hours alone."""
    data = good()
    lines = [x if not (x.source == "cycle-current" and x.start == W(65) + timedelta(seconds=3))
             else line("cycle-current", x.start, 400.0) for x in data["run_lines"]]
    monkeypatch.setattr(rp, "DISTURBED_HOURS_JUDGED", False)
    got = run(run_lines=lines)
    assert got.verdicts[1].state == "pass"
    assert out_line(got, "  rule 1 clump: ").startswith("  rule 1 clump: fail")
    assert "rules 1 to 3 judged on the calm hours; the clump and slow hours are figures" in got.lines


def test_output_and_exit_status():
    ok = run()
    assert ok.lines[:3] == [
        "matchday 2026-03-21 run=2026-03-21-20270105T1600Z release=ecd2c474a1b2 pipeline=google",
        "window Sat 03-21 06:30 PT to Sat 03-21 21:15 PT; daily jobs in it: none",
        "real-pace hours Sat 03-21 09:00-13:00 PT (wall Tue 01-05 08:50-12:50 PT)",
    ]
    assert ok.lines[3] == ("recorded traffic traffic/2026-11-21-2026-12-20.jsonl.gz at 5 times; "
                           "left out, naming a season after 2026: 0")
    assert out_line(ok, "figure ") == "figure owed rows: cycles leaving owed rows 0 (real-pace 0), scores late by them 0, latest 0 min 00 s"
    assert out_line(ok, "limits: ") == "limits: 429 answers 0 (bursts 0), queued 0 (bursts 0); no answer 0"
    assert ok.lines[-1] == "matchday: pass" and ok.exit_status == 0
    data = good()
    data["scores"][5] = score(5, TICK_MINUTES[5], visible_after_s=500.0)
    bad = run(scores=data["scores"], comparison=COMPARISON.replace("equal=yes", "equal=no", 1))
    assert bad.lines[-1] == "matchday: fail (rule 3, 4)" and bad.exit_status == 1
    stopped = run(run=replace(RUN_INFO, stopped="the row store's meta read answered 401",
                              daily_jobs_not_sent=("job-tba-sweep",)))
    assert "the run stopped before the plan's end: the row store's meta read answered 401" in stopped.lines
    assert stopped.lines[1].endswith("daily jobs in it: job-tba-sweep (not sent)")
    # A stopped run has no verdict, even when every rule it saw passed.
    assert stopped.lines[-1] == "matchday: no verdict (the run stopped before the plan's end)"
    assert stopped.exit_status == 1


# -- the finish lines from Sentry ---------------------------------------------------------

class Answer:
    def __init__(self, status: int, body: Any) -> None:
        self.status_code, self.body = status, body

    def json(self) -> Any:
        return self.body


def row(i: int) -> Dict[str, Any]:
    return {"timestamp": iso(W(i)), "run": "bf05817b", "source": "tick", "trigger": "scheduler", "outcome": "ok",
            "note_kinds": None, "failure_kinds": None, "tags[duration_s,number]": 0.3, "tags[season,number]": None,
            "tags[scheduled,number]": 1.0, "tags[probes,number]": 1.0, "tags[idle,number]": 0.0,
            "tags[row_store_owed,number]": None, "tags[row_store_send_s,number]": None}


def test_run_lines_read_every_page():
    asked: List[Dict[str, Any]] = []
    pages = [[row(i) for i in range(100)], [row(i) for i in range(100, 130)]]

    def get(url, headers, timeout, params=None):
        assert headers["Authorization"] == "Bearer t0k"
        if url.endswith("/projects/"):
            return Answer(200, [{"slug": "statbotics-matchday", "id": 7}, {"slug": "other", "id": 8}])
        asked.append(params)
        return Answer(200, {"data": pages[len(asked) - 1]})

    period = (W(-60), W(300))
    got = rl.read("statbotics-matchday", period, "t0k", "https://sentry.example", "org", get)
    assert isinstance(got, list) and len(got) == 130
    assert got[0] == RunLine(run="bf05817b", source="tick", trigger="scheduler", at=W(0), duration_s=0.3,
                             outcome="ok", season=None, note_kinds="", failure_kinds="", scheduled=1.0, probes=1.0,
                             idle=0.0, row_store_owed=None, row_store_send_s=None)
    assert [p["cursor"] for p in asked] == ["0:0:0", "0:100:0"]
    assert asked[0]["project"] == ["7"] and asked[0]["query"] == "event:finish"
    assert asked[0]["start"] == "2027-01-05T15:50:00Z" and asked[0]["end"] == "2027-01-05T21:50:00Z"


def test_run_lines_missing_says_why():
    def refuse(url, headers, timeout, params=None):
        return Answer(403, {"detail": "no"}) if "events" in url else Answer(200, [{"slug": "statbotics-matchday", "id": 7}])

    period = (W(0), W(10))
    assert rl.read("statbotics-matchday", period, None, "h", "o", refuse) == Missing("SENTRY_AUTH_TOKEN is not set")
    assert rl.read("statbotics-matchday", period, "t", "h", "o", refuse) == Missing(
        "Sentry answered 403 to page 1 of the finish lines")
    assert rl.read("absent", period, "t", "h", "o", refuse) == Missing("Sentry has no project absent")


# -- the watcher's rules ------------------------------------------------------------------
#
# The watcher's design details, "The rehearsal's rules for the watcher": every change judged
# from its appearance at the stand-in; rules 1 to 6 judged, rule 7 printed.

WATCHER_INFO = replace(RUN_INFO, pipeline="watcher-cloudflare")
SEEN_S, ROW_S, FILE_S, API_S, READ_S = 40.0, 100.0, 130.0, 150.0, 160.0


def change(kind: str, key: str, m: float, *, stopped: bool = False, api_s: Any = API_S, file_s: Any = READ_S,
           via: str = "live", at: str = "edge", event: str = "2026txhou") -> obs.Change:
    appeared = W(m)
    return obs.Change(kind=kind, key=key, event=event, appeared_wall=iso(appeared), appeared_rehearsal=iso(R(m)),
                      stopped=stopped,
                      api_wall=None if api_s is None else iso(appeared + timedelta(seconds=api_s)),
                      file_wall=None if file_s is None else iso(appeared + timedelta(seconds=file_s)),
                      file_via=via, file_at=at, api_polls=3, file_polls=3)


def wrote(c: obs.Change, seen_s: float = SEEN_S, row_s: float = ROW_S, file_s: float = FILE_S):
    """The watcher's lines for `c`: seen, its row committed, its file readable."""
    t = int(utc_ms(c.appeared_wall))
    return ([rp.Seen(rp.tba_path(c), t + int(seen_s * 1000))],
            [rp.Written(rp.row_of(c), True, t + int(row_s * 1000)),
             rp.Written(rp.file_of(c), False, t + int(file_s * 1000))])


def utc_ms(text: str) -> float:
    return rp.utc(text).timestamp() * 1000


def watcher_good() -> Dict[str, Any]:
    """A watcher run that passes rules 1 to 6: a score every five minutes, a correction, a
    team list and a schedule posted at two events (one pair in the stopped stretch, read
    through the index), each seen 40 s, committed 100 s and readable 130 s after it appeared,
    in the API 150 s and in its file 160 s after it; the restart at minute 200."""
    data = good()
    changes = [change("score", f"2026txhou_qm{i}", m) for i, m in enumerate(TICK_MINUTES)]
    changes.append(change("correction", "2026txhou_qm3", 17))
    for kind, m, stopped in (("teams", 10, True), ("schedule", 20, True), ("teams", 100, False),
                             ("schedule", 110, False)):
        event = "2026txman" if stopped else "2026txfar"
        changes.append(change(kind, event, m, stopped=stopped, via="index", event=event))
    seen: List[Any] = []
    written: List[Any] = []
    for c in changes:
        s, w = wrote(c)
        seen += s
        written += w
    controls = [obs.Control(wall=iso(W(5)), rehearsal=iso(R(5)), action="stop", status=200, detail="cancelled 1"),
                obs.Control(wall=iso(W(60)), rehearsal=iso(R(60)), action="start", status=200, detail="ran"),
                obs.Control(wall=iso(W(200)), rehearsal=iso(R(200)), action="restart", status=200,
                            detail="the starter's restart")]
    return dict(run=WATCHER_INFO, ticks=[], scores=[], run_lines=[], requests=data["requests"],
                publishes=data["publishes"], comparison=COMPARISON, changes=changes, controls=controls,
                seen=seen, written=written, prepared_files=PREPARED_FILES)


PREPARED_FILES = ("prepared-files 2026 files=9902 differ=0 equal=yes\n"
                  "season-figures 2026 files=5300 differ=0 equal=yes\n")


def test_watcher_rule_6_without_evidence_of_the_stop_has_no_verdict_never_a_pass():
    """Review H2: a stretch the conductor did not stop with a call that answered (the
    starter's calendar, no call made) proves nothing about the watcher being stopped."""
    starter = [obs.Control(wall=iso(W(5)), rehearsal=iso(R(5)), action=a, status=None,
                           detail=f"{a}: the starter's calendar marks the stretch without play; no call")
               for a in ("stop", "start")]
    report = watcher_run(controls=starter)
    assert verdict(report, 6).state == "no verdict"
    assert "evidence the watcher was stopped through the stretch (stop answered None; start answered None)" \
           in out_line(report, "rule 6 ")
    assert report.exit_status == 1 and report.lines[-1].startswith("matchday: no verdict (rule 6")
    failed_stop = [replace(c, status=500) if c.action == "stop" else c for c in watcher_good()["controls"]]
    assert verdict(watcher_run(controls=failed_stop), 6).state == "no verdict"


def test_watcher_rule_1_never_counts_a_write_made_for_another_change():
    """Review M7. Two scores at one event a minute apart: the first's sighting and its file's
    write come after the second appeared. The second is judged from the sighting its own row
    was built from (the last one before its row's commit), never from the first's; and a row
    written only after the next change of that row appeared is not taken as this change's."""
    hours = rp.Hours.of(WATCHER_INFO)
    a = change("score", "2026txhou_qm1", 30)
    b = change("score", "2026txhou_qm2", 31)
    t = int(utc_ms(b.appeared_wall))
    path = rp.tba_path(b)
    seen = [rp.Seen(path, t + 10_000), rp.Seen(path, t + 200_000)]
    written = [rp.Written(rp.row_of(a), True, t + 20_000), rp.Written("event/2026txhou", False, t + 30_000),
               rp.Written(rp.row_of(b), True, t + 210_000), rp.Written("event/2026txhou", False, t + 240_000)]
    v = rp.watcher_rule_1([b], seen, written, hours, rp.HOUR_KINDS)
    # The file readable at 30 s was the first score's; the second's came at 240 s, past 235 s.
    assert v.failed == ["2026txhou_qm2 at Tue 01-05 09:21 PT: event/2026txhou after 4 min 00 s"]
    # A correction of the second score appears at minute 41; a commit of its row only after that
    # is not the score's own.
    fix = change("correction", "2026txhou_qm2", 41)
    late = [rp.Written(rp.row_of(b), True, t + 660_000), rp.Written("event/2026txhou", False, t + 661_000)]
    v = rp.watcher_rule_1([b, fix], [rp.Seen(path, t + 10_000), rp.Seen(path, t + 650_000)], late, hours,
                          rp.HOUR_KINDS)
    assert "2026txhou_qm2 at Tue 01-05 09:21 PT: matches/2026txhou_qm2 not written before its next change" \
           " appeared" in v.failed


def test_watcher_rule_4_holds_the_rows_and_the_files_to_the_reference_publish():
    ok = watcher_run()
    assert verdict(ok, 4).state == "pass"
    assert out_line(ok, "rule 4 ").endswith("pass tables=11 equal=11; files=9902 differ=0; season figures equal")
    bad = watcher_run(prepared_files="prepared-files 2026 files=9902 differ=2 equal=no\n"
                                     "prepared-files-differs event/2026txhou\nprepared-files-differs home/live\n"
                                     "season-figures 2026 files=5300 differ=0 equal=yes\n")
    assert verdict(bad, 4).failed == ["file event/2026txhou differs", "file home/live differs"]
    # A file only the watcher has, whose event left the season, is named and passes.
    left = watcher_run(prepared_files=PREPARED_FILES + "prepared-files-left-the-season event/2026mnbt2\n"
                       "prepared-files-left-the-season manifest.bin/blobs/event/2026mnbt2\n")
    assert verdict(left, 4).state == "pass"
    assert out_line(left, "rule 4 ").endswith(
        "files=9902 differ=0; season figures equal; left the season: event/2026mnbt2,"
        " manifest.bin/blobs/event/2026mnbt2")
    # The season figures: a value a page would join differently fails, naming the file; no
    # line of the season is no verdict.
    figures = watcher_run(prepared_files="prepared-files 2026 files=9902 differ=0 equal=yes\n"
                          "season-figures 2026 files=5300 differ=1 equal=no\nseason-figures-differs event/2026txhou\n")
    assert verdict(figures, 4).failed == ["season figures of event/2026txhou differ from the old fields"]
    unchecked = watcher_run(prepared_files="prepared-files 2026 files=9902 differ=0 equal=yes\n")
    assert verdict(unchecked, 4).short == ["the reference printed no season-figures line of 2026"]
    rows = watcher_run(comparison=COMPARISON.replace("2025 matches upserts=0 deletes=0 count=10 equal=yes",
                                                     "2025 matches upserts=0 deletes=0 count=10 equal=no"))
    assert verdict(rows, 4).failed == ["2025 matches not equal"]
    assert verdict(watcher_run(prepared_files=""), 4).short == ["the reference printed no prepared files line of 2026",
                                                                "the reference printed no season-figures line of 2026"]
    missing = watcher_run(prepared_files=rp.Missing("no runs/x/prepared_files.txt: the reference publish did not run"))
    assert verdict(missing, 4).state == "no verdict"
    assert "prepared files (no runs/x/prepared_files.txt" in out_line(missing, "rule 4 ")


def watcher_run(**over: Any) -> rp.Report:
    data = watcher_good()
    data.update(over)
    return rp.judge(rp.Inputs(**data), budget=False, pipeline=data["run"].pipeline)


def verdict(report: rp.Report, rule: int) -> rp.Verdict:
    return report.verdicts[rule]


def test_watcher_run_passes_rules_1_to_6_and_prints_rule_7():
    report = watcher_run()
    assert {r: v.state for r, v in report.verdicts.items()} == {r: "pass" for r in range(1, 7)}
    assert report.exit_status == 0 and report.lines[-1] == "matchday: pass"
    assert out_line(report, "rule 1 ").endswith(
        "pass changes=53 rows late=0 p50=1 min 40 s p90=1 min 40 s max=1 min 40 s;"
        " files late=0 p50=2 min 10 s p90=2 min 10 s max=2 min 10 s")
    assert "(score=48 correction=1 teams=2 schedule=2)" in out_line(report, "rule 3 ")
    # Rule 7 is printed, never judged: the first write after the restart and the gap's changes.
    seven = out_line(report, "rule 7 ")
    assert "not judged" in seven and "first write after it 1 min 40 s later; changes in that gap 1" in seven
    assert 7 not in report.verdicts
    # The tick's report is not what judged it.
    assert not any(x.startswith("figure ") for x in report.lines)


def test_watcher_rule_1_rows_within_270_s_and_files_within_235_s():
    c = change("score", "2026txhou_qm1", 30)
    for row_s, file_s, ok in ((270, 235, True), (271, 235, False), (270, 236, False)):
        seen, written = wrote(c, row_s=row_s, file_s=file_s)
        v = rp.watcher_rule_1([c], seen, written, rp.Hours.of(WATCHER_INFO), rp.HOUR_KINDS)
        assert (v.state == "pass") is ok, (row_s, file_s, v.text())
    seen, written = wrote(c, row_s=271)
    v = rp.watcher_rule_1([c], seen, written, rp.Hours.of(WATCHER_INFO), rp.HOUR_KINDS)
    assert v.failed == ["2026txhou_qm1 at Tue 01-05 09:20 PT: matches/2026txhou_qm1 after 4 min 31 s"]


def test_watcher_rule_1_counts_only_writes_after_the_watcher_saw_the_change():
    hours = rp.Hours.of(WATCHER_INFO)
    c = change("score", "2026txhou_qm1", 30)
    t = int(utc_ms(c.appeared_wall))
    # Its row committed before the watcher saw the change (another change's commit) does not
    # count: the commit after the seen line does.
    seen = [rp.Seen("event/2026txhou/matches", t + 200_000)]
    written = [rp.Written("matches/2026txhou_qm1", True, t + 10_000), rp.Written("event/2026txhou", False, t + 5_000),
               rp.Written("matches/2026txhou_qm1", True, t + 280_000), rp.Written("event/2026txhou", False, t + 230_000)]
    v = rp.watcher_rule_1([c], seen, written, hours, rp.HOUR_KINDS)
    assert v.failed == ["2026txhou_qm1 at Tue 01-05 09:20 PT: matches/2026txhou_qm1 after 4 min 40 s"]
    # A change never seen, and one seen but never written, fail naming it.
    v = rp.watcher_rule_1([c], [], written, hours, rp.HOUR_KINDS)
    assert v.failed == ["2026txhou_qm1 at Tue 01-05 09:20 PT was never seen by the watcher"]
    v = rp.watcher_rule_1([c], seen, written[:2], hours, rp.HOUR_KINDS)
    assert len(v.failed) == 2 and all("never written after the watcher saw it" in f for f in v.failed)
    # A posting is joined by its own path and row: the team list by `teams/simple` and its
    # event's row; the schedule by `matches` and its first qualification match.
    teams, schedule = change("teams", "2026txman", 30, event="2026txman"), change("schedule", "2026txman", 30,
                                                                                  event="2026txman")
    assert (rp.tba_path(teams), rp.row_of(teams)) == ("event/2026txman/teams/simple", "events/2026txman")
    assert (rp.tba_path(schedule), rp.row_of(schedule)) == ("event/2026txman/matches", "matches/2026txman_qm1")


def test_watcher_rule_3_every_change_in_the_api_within_300_s():
    hours = rp.Hours.of(WATCHER_INFO)
    assert rp.watcher_api([change("score", "a", 30, api_s=300)], hours, rp.HOUR_KINDS).state == "pass"
    late = rp.watcher_api([change("teams", "2026txman", 30, api_s=301, event="2026txman")], hours, rp.HOUR_KINDS)
    assert late.failed == ["2026txman team list at Tue 01-05 09:20 PT in the API after 5 min 01 s"]
    ended = rp.watcher_api([change("score", "a", 30, api_s=None)], hours, rp.HOUR_KINDS)
    assert ended.state == "fail" and ended.short == ["the API watch of a at Tue 01-05 09:20 PT ended at 30 minutes"]
    # Outside the real-pace hours nothing is judged.
    assert rp.watcher_api([change("score", "a", 245, api_s=900)], hours, rp.HOUR_KINDS).short == [
        "no change appeared in the hours judged"]


def test_watcher_rule_5_files_less_the_page_s_own_and_the_edge_s_minute_at_the_bucket():
    hours = rp.Hours.of(WATCHER_INFO)
    for via, at, bound in (("live", "edge", 270), ("index", "edge", 240), ("live", "bucket", 210),
                           ("index", "bucket", 180)):
        assert rp.watcher_files([change("score", "a", 30, file_s=bound, via=via, at=at)], hours,
                                rp.HOUR_KINDS).state == "pass", (via, at)
        v = rp.watcher_files([change("score", "a", 30, file_s=bound + 1, via=via, at=at)], hours, rp.HOUR_KINDS)
        assert v.state == "fail" and len(v.failed) == 1, (via, at)


def test_watcher_rule_6_judges_the_postings_of_the_stopped_stretch_alone():
    data = watcher_good()
    changes = list(data["changes"])
    # A late posting outside the stretch fails rule 3, not rule 6.
    changes[-1] = replace(changes[-1], api_wall=iso(rp.utc(changes[-1].appeared_wall) + timedelta(seconds=400)))
    report = watcher_run(changes=changes)
    assert verdict(report, 3).state == "fail" and verdict(report, 6).state == "pass"
    # A late posting in the stretch fails both, its file as much as its API.
    stopped = next(i for i, c in enumerate(changes) if c.stopped)
    changes[stopped] = replace(changes[stopped],
                               file_wall=iso(rp.utc(changes[stopped].appeared_wall) + timedelta(seconds=241)))
    report = watcher_run(changes=changes)
    assert verdict(report, 5).state == "fail" and verdict(report, 6).state == "fail"
    assert report.lines[-1] == "matchday: fail (rule 3, 5, 6)"
    # No posting in the stretch: too little evidence.
    report = watcher_run(changes=[c for c in data["changes"] if not c.stopped])
    assert verdict(report, 6).short == ["no change appeared in the hours judged"]


def test_watcher_rule_7_prints_the_gap_and_its_changes_lateness():
    data = watcher_good()
    written = [w for w in data["written"] if not (utc_ms(iso(W(200))) <= w.at_ms <= utc_ms(iso(W(203))))]
    lines = rp.watcher_rule_7(data["controls"], data["changes"], written)
    # The writes of the score at minute 200 left out: the first after the restart is the next
    # score's row, 6 min 40 s later, and both scores appeared in that gap.
    assert lines == ["asked at Tue 01-05 12:10 PT (status 200); first write after it 6 min 40 s later;"
                     " changes in that gap 2, latest to the API 2 min 30 s, latest to the files 2 min 40 s"]
    assert rp.watcher_rule_7([], data["changes"], written) == ["no restart asked"]


def test_watcher_run_with_a_file_missing_has_no_verdict_naming_it():
    report = watcher_run(written=Missing("no runs/x/written.jsonl: the watcher's file was not copied"))
    assert verdict(report, 1).state == "no verdict"
    assert "rule 7 a restart, not judged: no figure (missing: written" in out_line(report, "rule 7 ")
    assert report.lines[-1].startswith("matchday: no verdict (rule 1 missing an input")
    assert report.exit_status == 1


def on_the_rehearsal_clock(wall_ms: int) -> int:
    """A wall time as the watcher stamps it: on the calendar clock (`clock.now_ms`; a stamp
    written is a calendar reading), the rehearsal clock while the plan is in force."""
    plan = rp.Hours.of(WATCHER_INFO).plan
    return int(rp.rehearsal_time(plan, datetime.fromtimestamp(wall_ms / 1000, timezone.utc)).timestamp() * 1000)


def test_watcher_lines_stamped_on_the_rehearsal_clock_are_judged_at_their_wall_times():
    """The watcher's lines carry calendar times; the report maps each to the wall time at
    which the rehearsal clock read it, through the run's plan, before rule 1 compares it with
    the appearances (wall times). Read as wall times, every change was never seen."""
    bucket = FakeBucket()
    data = watcher_good()
    obs.write_run(bucket, WATCHER_INFO)
    bucket.put(f"runs/{RUN}/seen.jsonl", "".join(
        f'{{"path": "{s.path}", "seen_ms": {on_the_rehearsal_clock(s.seen_ms)}}}\n' for s in data["seen"]).encode())
    bucket.put(f"runs/{RUN}/written.jsonl", "".join(
        (f'{{"row": "{w.name}", "committed_ms": {on_the_rehearsal_clock(w.at_ms)}}}\n' if w.row else
         f'{{"path": "{w.name}", "purged_ms": {on_the_rehearsal_clock(w.at_ms)}}}\n') for w in data["written"]).encode())
    inputs = rp.read_inputs(bucket, RUN, lambda period: [])
    assert inputs.seen == data["seen"] and inputs.written == data["written"]


def test_report_reads_a_watcher_run_s_inputs():
    bucket = FakeBucket()
    data = watcher_good()
    obs.write_run(bucket, WATCHER_INFO)
    for file in ("requests", "publishes", "changes", "controls"):
        w = obs.PartWriter(bucket, RUN, file, lambda: 0.0)
        for x in data[file]:
            w.add(x)
        w.flush()
    bucket.put(f"runs/{RUN}/seen.jsonl", "".join(
        f'{{"path": "{s.path}", "seen_ms": {on_the_rehearsal_clock(s.seen_ms)}}}\n' for s in data["seen"]).encode())

    def no_lines(period):
        raise AssertionError("a watcher run reads no tick lines")

    inputs = rp.read_inputs(bucket, RUN, no_lines)
    assert inputs.changes == data["changes"] and inputs.controls == data["controls"]
    assert inputs.seen == data["seen"]
    assert inputs.written == Missing(f"no runs/{RUN}/written.jsonl: the watcher's file was not copied")
    assert rp.pipeline_of("watcher") == ("watcher", False)
    assert rp.pipeline_of("watcher-cloudflare") == ("watcher-cloudflare", False)
