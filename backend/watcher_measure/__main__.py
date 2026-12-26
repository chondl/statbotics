"""The measurement's entry.

  python -m watcher_measure serve [--port 8080]   the container: with MEASURE_MODE=measure,
                                                  rebuild at once, then answer GET /status,
                                                  POST /run (the measurement); with
                                                  MEASURE_MODE=hostcheck, no rebuild, and
                                                  GET /hostcheck (`watcher_measure.hostcheck`)
  python -m watcher_measure run --out FILE        rebuild and measure in one process
  python -m watcher_measure clean                 remove every object under measure/ in the
                                                  rehearsal's site bucket (MEASURE_R2=r2)

The rebuild is what a watcher does before it may write: load the past seasons, read the EPA
seed and the teams, compute the season whole, render and digest every prepared file, build
every row. `ready_s` is the time from the process's start to its end. The measurement is the
busy stretch's change (23 scores from 23 events) applied to that state, then the R2 writes."""
import argparse
import gc
import json
import multiprocessing
import re
import sys
import threading
import time
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

STARTED = time.time()

from watcher_measure import settings as ms  # noqa: E402

ms.apply(clean=sys.argv[1:2] == ["clean"])

import os  # noqa: E402

from watcher_measure import select, steps  # noqa: E402


class Run:
    def __init__(self) -> None:
        self.fig = steps.Figures(os.environ["MEASURE_INSTANCE"])
        self.fig.started = STARTED
        self.pipe = steps.Pipeline(self.fig)
        self.held: dict = {}

    def failed(self, where: str, e: BaseException) -> None:
        # The figures are published: an R2 address's account part is left out of the text.
        text = re.sub(r"[0-9a-f]{32}\.r2\.cloudflarestorage\.com", "<the account's R2 address>",
                      f"{where}: {type(e).__name__}: {e}")
        with self.fig.lock:
            self.fig.data["state"] = "failed"
            self.fig.data["error"] = text[:2000]
        traceback.print_exc()

    def rebuild(self) -> None:
        p = self.pipe
        p.load()
        p.seed()
        teams, objs = p.compute(ms.TBA_A, "a")
        files, _ = p.render(objs, teams, "a")
        self.held["digests_a"] = steps.digests(files)
        del files
        gc.collect()
        p.build_rows_whole(objs, teams, "a")
        self.held["a"] = (teams, objs)
        self.fig.put("ready_s", round(time.time() - STARTED, 3))
        with self.fig.lock:
            self.fig.data["state"] = "ready"

    def measure(self) -> None:
        """The first whole send of the rows (the record every later publish diffs against),
        then two whole cycles in one process: the busy stretch's (weeks 2 to 8) and a
        week-1 score's, then the R2 figures of the qualification-like set and the past team
        years."""
        p, fig = self.pipe, self.fig
        with fig.lock:
            fig.data["state"] = "measuring"
        p.mount_row_store()
        teams_a, objs_a = self.held.pop("a")
        p.publish_rows(objs_a, teams_a, "a_whole_season")
        del teams_a, objs_a
        gc.collect()
        mirror = steps.open_site_bucket() if os.environ["MEASURE_R2"] == "r2" else None
        prefix = f"{ms.R2_PREFIX}{os.environ['MEASURE_INSTANCE']}/"
        if mirror is not None:
            with fig.phase("r2_clear_before"):
                fig.put("r2_left_from_earlier", steps.remove_prefix(mirror, prefix))
        busy = steps.day_moments(ms.DAY, window=(ms.TBA_A, ms.TBA_B))
        fig.put("busy_moments", {"playing": len(busy["playing"]), "changed": len(busy["changed"]),
                                 "scores": busy["scores"]})
        files = self.cycle("busy", lambda lb: p.compute(ms.TBA_B, lb), self.held.pop("digests_a"), busy, mirror)
        if mirror is not None:
            self.r2_sets(mirror, files)
        del files
        gc.collect()
        # Week 1 as TBA served it on Sat 2026-03-07 (later events not yet listed).
        week1 = steps.day_moments(ms.WEEK1_DAY, match_key=ms.WEEK1_MATCH)
        teams1, objs1 = p.compute(week1["tba_a"], "week1_a", week1["tba_b"], week1["day_start"], fresh_tba=True)
        files1, _ = p.render(objs1, teams1, "week1_a")
        digests1 = steps.digests(files1)
        del files1
        p.publish_rows(objs1, teams1, "week1_a_whole_season")
        del teams1, objs1
        gc.collect()
        self.cycle("week1", lambda lb: p.compute(week1["tba_b"], lb, week1["tba_b"], week1["day_start"]),
                   digests1, week1, mirror)
        gc.collect()
        self.week1_held(week1, mirror)
        if mirror is not None:
            with fig.phase("r2_remove"):
                fig.put("r2_removed", steps.remove_prefix(mirror, prefix))
        with fig.lock:
            fig.data["state"] = "done"
        fig.put("done_s", round(time.time() - STARTED, 3))

    def cycle(self, label, compute, digests_before, moments, mirror, rows_process=False) -> dict:
        """One cycle in the design's order: ask; compute the whole season (`compute(label)`
        gives teams and objects); the changed rows built and sent in a background thread (or,
        with `rows_process`, in a second process, the design's Choice 5 (b)) while the
        prepared files render; the changed files uploaded in background threads while the
        next cycle's computation runs. The figures: each step's time, the processor steps
        (compute, render), and the whole until the last send and upload end."""
        p, fig = self.pipe, self.fig
        p.ask(f"{label}_wake", moments["playing"], moments["changed"])
        t0 = time.perf_counter()
        asked = p.ask(label, moments["playing"], moments["changed"])
        t_ask = time.perf_counter() - t0
        teams, objs = compute(label)
        t_compute = time.perf_counter() - t0
        if rows_process:
            rows = RowsProcess(p, objs, teams, label)
        else:
            rows = Background(f"rows-{label}", lambda: p.publish_rows(objs, teams, label, as_phase=False))
        files, per_path = p.render(objs, teams, label)
        changed = steps.changed_files(digests_before, files)
        t_render = time.perf_counter() - t0
        self.changed_figures(label, changed, per_path)
        upload = None
        if mirror is not None:
            keys = select.r2_keys(ms.R2_PREFIX, os.environ["MEASURE_INSTANCE"], label.replace("_", "-"), changed)
            upload = Background(f"upload-{label}", lambda: steps.write_objects(mirror, keys))
        del teams, objs
        compute(f"{label}_next")
        t_next = time.perf_counter() - t0
        rows_got = rows.join()
        t_rows = time.perf_counter() - t0
        if rows_process:
            fig.put(f"rows_publish_{label}_process", {k: round(v, 3) for k, v in rows_got.items()})
        upload_got = upload.join() if upload is not None else None
        t_all = time.perf_counter() - t0
        fig.put(f"cycle_{label}", {
            "ask_s": round(t_ask, 3) if asked is not None else None,
            "ask_over_network": asked is not None,
            "rows_in": "a second process" if rows_process else "a thread",
            "compute_ends_s": round(t_compute, 3),
            "render_ends_s": round(t_render, 3),
            "processor_steps_s": round(t_render - t_ask, 3),
            "next_compute_ends_s": round(t_next, 3),
            "rows_sent_by_s": round(t_rows, 3),
            "rows_wall_s": round(rows_got["wall_s"], 3),
            "uploads_end_s": round(t_all, 3) if upload_got is not None else None,
            "upload": upload_got,
            "whole_s": round(t_all, 3),
        })
        return files

    def week1_held(self, week1, mirror) -> None:
        """Week 1 if TBA held every later match: the season at its end (every match as
        recorded), with every match of Sat 2026-03-07 and after unplayed as the replay makes
        them (`replay.day_plan`, `replay.season_at`), the day's matches before the week-1 score
        played; then the cycle of that score. On 2 vCPU the cycle runs twice, first with the
        rows built in a second process (the design's Choice 5 (b)), then in a thread."""
        from src.row_store import replay

        p, fig = self.pipe, self.fig
        teams, base = p.compute(ms.SEASON_END, "season_end", ms.SEASON_END, ms.DAY_START, fresh_tba=True)
        plan = replay.day_plan(base, ms.WEEK1_DAY)
        at = base[4][ms.WEEK1_MATCH].time
        day = {k for minute in plan.minutes for k in minute}
        before = plan.masked - {k for k in day if base[4][k].time < at}
        after = before - {ms.WEEK1_MATCH}
        fig.put("week1_held_matches", {"masked_before": len(before), "masked_after": len(after),
                                       "matches": len(base[4])})

        def at_(masked, label):
            with fig.phase(f"compute_{label}"):
                objs = replay.season_at(base, masked, p.all_team_years)
            return teams, objs

        _, objs_a = at_(before, "week1_held_a")
        files, _ = p.render(objs_a, teams, "week1_held_a")
        digests = steps.digests(files)
        del files
        p.publish_rows(objs_a, teams, "week1_held_a_whole_season")
        del objs_a
        gc.collect()
        if os.environ["MEASURE_VCPU"] != "1":
            self.cycle("week1_held_2proc", lambda lb: at_(after, lb), digests, week1, mirror, rows_process=True)
            gc.collect()
        self.cycle("week1_held", lambda lb: at_(after, lb), digests, week1, mirror)

    def changed_figures(self, label: str, changed: dict, per_path: dict) -> None:
        """The changed files and their share of the render, summed from each file's share
        of its renderer's batch."""
        changed_s = sum(per_path[k] for k in changed if k in per_path)
        self.fig.put(f"changed_files_{label}", {
            "files": len(changed),
            "bytes": sum(len(v) for v in changed.values()),
            "render_s_summed": round(changed_s, 3),
        })

    def r2_sets(self, mirror, files: dict) -> None:
        fig = self.fig
        instance = os.environ["MEASURE_INSTANCE"]
        qual = select.r2_keys(ms.R2_PREFIX, instance, "qual", select.qualification_like(files))
        with fig.phase("r2_write_qual"):
            fig.put("r2_write_qual", steps.write_objects(mirror, qual))
        past = {}
        for path in sorted(self.pipe.production.rglob("*team_years.parquet*")):
            past[path.relative_to(self.pipe.production).as_posix().replace(".", "-")] = path.read_bytes()
        past_keys = select.r2_keys(ms.R2_PREFIX, instance, "past", past)
        with fig.phase("r2_write_past_team_years"):
            fig.put("r2_write_past_team_years", steps.write_objects(mirror, past_keys))
        with fig.phase("r2_read_past_team_years"):
            fig.put("r2_read_past_team_years", steps.read_objects(mirror, sorted(past_keys)))


class RowsProcess:
    """The rows' publish step in a forked process, on the instance's second vCPU (the design's
    Choice 5 (b)); `join` gives its figures or raises. The child's record of what it sent
    stays in the child: the parent's next publish still diffs against the record before."""

    def __init__(self, pipe, objs, teams, label: str) -> None:
        ctx = multiprocessing.get_context("fork")
        self.reader, writer = ctx.Pipe(duplex=False)

        def work() -> None:
            writer.send(pipe.publish_rows(objs, teams, f"{label}_process", as_phase=False))

        self.proc = ctx.Process(target=work, name=f"rows-{label}")
        self.proc.start()
        self.label = label

    def join(self):
        got = self.reader.recv() if self.reader.poll(3600) else None
        self.proc.join()
        if self.proc.exitcode != 0 or got is None:
            raise RuntimeError(f"the rows process of {self.label} ended with {self.proc.exitcode}")
        return got


class Background:
    """A step run in a thread; `join` gives its result or raises what it raised."""

    def __init__(self, name: str, work) -> None:
        self.result = None
        self.error = None

        def run() -> None:
            try:
                self.result = work()
            except BaseException as e:
                self.error = e
                raise

        self.thread = threading.Thread(target=run, daemon=True, name=name)
        self.thread.start()

    def join(self):
        self.thread.join()
        if self.error is not None:
            raise self.error
        return self.result


def serve(port: int) -> None:
    # `measure`: rebuild at once, then measure on POST /run; `hostcheck`: no rebuild, the host
    # check's digests on GET /hostcheck (`watcher_measure.hostcheck`).
    mode = os.environ["MEASURE_MODE"]
    if mode not in ("measure", "hostcheck"):
        raise ValueError(f"MEASURE_MODE is {mode!r}, not measure or hostcheck")
    run = Run()

    def rebuild() -> None:
        try:
            run.rebuild()
        except BaseException as e:
            run.failed("rebuild", e)
            raise

    def measure() -> None:
        try:
            run.measure()
        except BaseException as e:
            run.failed("measure", e)
            raise

    class Handler(BaseHTTPRequestHandler):
        def _answer(self, status: int, body: dict) -> None:
            data = json.dumps(body).encode()
            self.send_response(status)
            self.send_header("content-type", "application/json")
            self.send_header("content-length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self) -> None:  # noqa: N802
            if self.path == "/status":
                self._answer(200, run.fig.snapshot())
            elif self.path == "/hostcheck" and mode == "hostcheck":
                from watcher_measure import hostcheck

                self._answer(200, hostcheck.digests(os.environ["MEASURE_DATA"]))
            else:
                self._answer(404, {"error": "no such path"})

        def do_POST(self) -> None:  # noqa: N802
            if self.path != "/run":
                self._answer(404, {"error": "no such path"})
                return
            with run.fig.lock:
                state = run.fig.data["state"]
                if state == "ready":
                    run.fig.data["state"] = "measuring"
            if state != "ready":
                self._answer(409, {"error": f"state is {state}, not ready"})
                return
            threading.Thread(target=measure, daemon=True, name="measure").start()
            self._answer(202, {"state": "measuring"})

        def log_message(self, fmt: str, *args) -> None:  # noqa: A003
            return None

    server = ThreadingHTTPServer(("0.0.0.0", port), Handler)
    print(f"MEASURE listening on {port} after {time.time() - STARTED:.3f} s", flush=True)
    if mode == "measure":
        threading.Thread(target=rebuild, daemon=True, name="rebuild").start()
    server.serve_forever()


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m watcher_measure")
    sub = parser.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("serve")
    s.add_argument("--port", type=int, default=8080)
    r = sub.add_parser("run")
    r.add_argument("--out", required=True)
    sub.add_parser("clean")
    args = parser.parse_args()
    if args.cmd == "serve":
        serve(args.port)
    elif args.cmd == "run":
        run = Run()
        run.rebuild()
        run.measure()
        out = run.fig.snapshot()
        with open(args.out, "w") as f:
            json.dump(out, f, indent=1)
        print(f"MEASURE written {args.out}")
    else:
        mirror = steps.open_site_bucket()
        print(f"MEASURE removed {steps.remove_prefix(mirror, ms.R2_PREFIX)} objects under {ms.R2_PREFIX}")


if __name__ == "__main__":
    main()
