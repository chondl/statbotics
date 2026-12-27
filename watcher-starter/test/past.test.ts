// Past-season runs (the plan's interface 6; the design details, "Past-season runs"): the grant
// starts one at a time from its queue, as `past-{year}-{serial}` at the nightly pass's size
// without the write right; takes its result at `/past-done`; hands the result to the watcher
// (`POST /past`) only after the nightly pass's check has ended, or at once on a day without play
// when no check runs, starting a watcher if none runs; and records a run that ended without a
// result as `past-run-ended`, running it once more, then dropping it. At Dec 28 00:00 Pacific
// it queues the trailing season's window close.
import { env } from "cloudflare:test";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import contractJson from "../../backend/tests/data/watcher_grant_contract.json";
import { PAST_RUN_LIMIT_MS } from "../src/past";
import { advance, at, cycle, event, FakePurge, FakeTba, fakeOutside, fresh, fromInstance, grant, grantSettings, Machines, putRequests, request, seen, settle } from "./fakes";

let machines: Machines;
let tba: FakeTba;
const ended = contractJson.past_runs.ended_without_result;

beforeEach(async () => {
  await fresh();
  tba = new FakeTba();
  machines = new Machines();
  fakeOutside(tba, new FakePurge());
  machines.install();
});
afterEach(() => vi.restoreAllMocks());

const done = (name: string, body: Record<string, unknown>) => machines.toStarter(name, "/past-done", body);
const result = (year: number, serial: number, epoch: number, rows: true | "whole" = true) => ({ year, serial, epoch, close: false, rows });
const pastCalls = (name: string) => machines.of(name).calls.filter((c) => c.path === "/past" && c.method === "POST");
// The watcher's answer to GET /past (the contract's `past_runs.report`).
const report = (name: string, finished: { year: number; serial: number }[], installing: { year: number; serial: number }[] = []) =>
  machines.of(name).bodies.set("GET /past", { finished, installing });

async function pastRecord(): Promise<unknown> {
  const o = await env.PRIVATE.get("failures/past-season-run.json");
  return o === null ? null : o.json();
}

describe("on a day without play", () => {
  beforeEach(async () => {
    tba.set("events/2026", []);
    await seen(tba, 2026); // nothing changes at TBA: no watcher runs for a change
    at("2026-06-10T18:00:00Z");
  });

  it("one at a time: each run in a container of its own at the nightly pass's size, the next only once the last has ended", async () => {
    await putRequests([request({ year: 2025 }), request({ year: 2024, close: false, rows_only: true })]);
    await cycle();
    const st = await grant().state();
    expect(st.past.running!.name).toBe("past-2025-1");
    const m = machines.of("past-2025-1");
    expect(m.spec!.entrypoint).toEqual(["python", "-m", "src.watcher.past_run", "--year", "2025"]);
    expect(m.spec!.instance).toEqual({ vcpu: 1, memoryMib: 6144, diskMb: 8000 });
    expect(m.spec!.env).toEqual({
      CURRENT_SEASON: "2026",
      TBA_URL: "https://tba.test/api/v3/",
      TBA_AUTH_KEY: "tba-key-for-tests",
      WATCHER_GRANT: "starter",
      WATCHER_INSTANCE: "past-2025-1",
      WATCHER_DATA_URL: `https://${env.DATA_ADDRESS}`,
    });
    // Without the write right.
    expect((await machines.toStarter("past-2025-1", "/lease", { instance: "past-2025-1" })).status).toBe(409);

    // No second run while the first runs, nor after its result until its container has ended.
    advance(30_000);
    await cycle();
    expect(() => machines.of("past-2024-2")).toThrow();
    expect(await done("past-2025-1", result(2025, 1, 3))).toEqual({ status: 200, body: {} });
    advance(30_000);
    await cycle();
    expect(() => machines.of("past-2024-2")).toThrow();
    await machines.exit("past-2025-1");
    advance(30_000);
    await cycle();
    expect(machines.of("past-2024-2").spec!.entrypoint).toEqual(["python", "-m", "src.watcher.past_run", "--year", "2024", "--rows-only"]);
    expect((await grant().state()).past.queue.map((q) => q.year)).toEqual([2024]);
  });

  it("hands a result to the watcher at once when no check runs, starting a watcher, then lets it go", async () => {
    await putRequests([request({ year: 2025 })]);
    await cycle();
    expect((await grant().state()).watcher).toBeNull();
    expect(await done("past-2025-1", result(2025, 1, 3))).toEqual({ status: 200, body: {} });
    await machines.exit("past-2025-1");
    advance(30_000);
    await cycle();
    const w = (await grant().state()).watcher!;
    expect(w.reason).toBe("change");
    machines.of(w.name).answers.set("/ready", 200);
    machines.of(w.name).answers.set("/past", 200);
    report(w.name, [], [{ year: 2025, serial: 1 }]);
    advance(30_000);
    await cycle();
    expect(pastCalls(w.name)).toEqual([{ path: "/past", method: "POST", body: result(2025, 1, 3) }]);
    // Kept until the watcher reports its install finished.
    expect((await grant().state()).past.results.map((x) => x.handed)).toEqual([w.name]);
    report(w.name, [{ year: 2025, serial: 1 }]);
    advance(30_000);
    await cycle();
    expect((await grant().state()).past.results).toEqual([]);
    expect(pastCalls(w.name)).toHaveLength(1);
  });

  it("keeps a handed result until a watcher reports it finished, handing it to the next watcher when the one it was handed to ends first", async () => {
    await putRequests([request({ year: 2025 })]);
    await cycle();
    await done("past-2025-1", result(2025, 1, 3));
    await machines.exit("past-2025-1");
    advance(30_000);
    await cycle();
    const first = (await grant().state()).watcher!.name;
    machines.of(first).answers.set("/ready", 200);
    machines.of(first).answers.set("/past", 200);
    report(first, [], [{ year: 2025, serial: 1 }]);
    advance(30_000);
    await cycle();
    expect(pastCalls(first)).toHaveLength(1);
    // The watcher's container ends (a restart, or it stopped) before the install finished.
    await machines.exit(first, false);
    advance(30_000);
    await cycle();
    const second = (await grant().state()).watcher!.name;
    expect(second).not.toBe(first);
    expect((await grant().state()).past.results.map((x) => x.handed ?? null)).toEqual([null]);
    machines.of(second).answers.set("/ready", 200);
    machines.of(second).answers.set("/past", 200);
    machines.of(second).answers.set("/resync", 200);
    report(second, [{ year: 2025, serial: 1 }]);
    advance(30_000);
    await cycle();
    expect(pastCalls(second)).toEqual([{ path: "/past", method: "POST", body: result(2025, 1, 3) }]);
    expect((await grant().state()).past.results).toEqual([]);
  });

  it("a watcher that ended uncleanly is followed by a resynchronisation", async () => {
    tba.set("events/2026", [event("2026casj", "2026-06-20", "2026-06-21")]);
    tba.set("event/2026casj/matches", [1]);
    advance(60_000);
    await cycle(); // a change at TBA: a watcher starts for it
    const w = (await grant().state()).watcher!.name;
    await machines.exit(w, false);
    advance(30_000);
    await cycle();
    expect((await grant().state()).pending.resync).toBe(true);
  });

  it("a watcher that exits with a lost write right is followed by one that reads the records again, play or none", async () => {
    // The watcher exits non-zero when it lost its write right (src/watcher/__main__.py
    // LOST_EXIT): an unclean end, so a successor starts for the resync though nothing changed
    // at TBA (the review of pull request 214, H2; production had no writer on Sat 2026-12-26).
    tba.set("events/2026", [event("2026casj", "2026-06-20", "2026-06-21")]);
    tba.set("event/2026casj/matches", [1]);
    advance(60_000);
    await cycle();
    const first = (await grant().state()).watcher!.name;
    await machines.exit(first, false);
    advance(30_000);
    await cycle();
    advance(30_000);
    await cycle();
    const st = await grant().state();
    expect(st.watcher).not.toBeNull();
    expect(st.watcher!.name).not.toBe(first);
  });

  it("starts no run of a season while a result of that season is kept, and runs the queue's other seasons meanwhile", async () => {
    await putRequests([request({ year: 2025 })]);
    await cycle();
    // A second request of 2025 (the nightly recheck) while its first run works.
    await putRequests([request({ year: 2025, by: "watcher-nightly" }), request({ year: 2024 })]);
    advance(30_000);
    await cycle();
    await done("past-2025-1", result(2025, 1, 3));
    await machines.exit("past-2025-1");
    advance(30_000);
    await cycle();
    let st = await grant().state();
    expect(st.past.running!.year).toBe(2024);
    expect(st.past.queue.map((q) => q.year)).toEqual([2025, 2024]);
    const w = st.watcher!.name;
    machines.of(w).answers.set("/ready", 200);
    machines.of(w).answers.set("/past", 200);
    report(w, [], [{ year: 2025, serial: 1 }]);
    await done(st.past.running!.name, result(2024, st.past.running!.serial, 1));
    await machines.exit(st.past.running!.name);
    advance(30_000);
    await cycle();
    expect((await grant().state()).past.running).toBeNull(); // 2025's result still kept
    report(w, [{ year: 2025, serial: 1 }, { year: 2024, serial: 2 }]);
    advance(30_000);
    await cycle();
    advance(30_000);
    await cycle();
    st = await grant().state();
    expect(st.past.running!.year).toBe(2025);
  });

  it("takes and drops a request equal to one already queued and not yet running", async () => {
    await putRequests([request({ year: 2024 }), request({ year: 2025 }), request({ year: 2025, by: "watcher-nightly" })]);
    await cycle();
    expect((await grant().state()).past.queue.map((q) => q.year)).toEqual([2024, 2025]);
  });

  it("a run that passes its time limit is stopped and counts as a run ended without a result", async () => {
    await putRequests([request({ year: 2025 })]);
    await cycle();
    advance(PAST_RUN_LIMIT_MS - 30_000);
    await cycle();
    expect(machines.of("past-2025-1").running).toBe(true);
    advance(30_000);
    await cycle();
    expect(machines.of("past-2025-1").running).toBe(false);
    await settle();
    advance(30_000);
    await cycle();
    const st = await grant().state();
    expect(st.past.queue[0].ended).toBe(1);
    expect(st.past.running!.name).toBe("past-2025-2");
  });

  it("keeps a result the watcher refused, a note of the source starter, and hands it again", async () => {
    await putRequests([request({ year: 2025 })]);
    await cycle();
    await done("past-2025-1", result(2025, 1, 3));
    advance(30_000);
    await cycle();
    const w = (await grant().state()).watcher!.name;
    machines.of(w).answers.set("/ready", 200);
    machines.of(w).answers.set("/past", 503);
    advance(30_000);
    await cycle();
    let st = await grant().state();
    expect(st.past.results).toHaveLength(1);
    expect(Object.values(st.record).map((n) => n.kind)).toEqual(["past-refused"]);
    machines.of(w).answers.set("/past", 200);
    report(w, [{ year: 2025, serial: 1 }]);
    advance(30_000);
    await cycle();
    st = await grant().state();
    expect(st.past.results).toEqual([]);
    expect(st.record).toEqual({});
    expect(pastCalls(w)).toHaveLength(2);
  });

  it("ended without a result: the failure past-run-ended, the request run once more, then dropped", async () => {
    const year = Number(ended.subject);
    await putRequests([request({ year })]);
    await cycle();
    await machines.exit(`past-${year}-1`, false);
    advance(30_000);
    await cycle(); // the record written, and the request's second run started
    const record = (await pastRecord()) as { source: string; failures: { kind: string; subject: string; count: number }[] };
    expect(record.source).toBe(ended.source);
    expect(record.failures.map((f) => [f.kind, f.subject, f.count])).toEqual([[ended.kind, ended.subject, 1]]);

    for (let tries = 2; tries <= ended.tries; tries++) {
      // A clean exit without /past-done is an end without a result too.
      await machines.exit(`past-${year}-${tries}`, tries % 2 === 0);
      advance(30_000);
      await cycle();
    }
    expect((await grant().state()).past.queue).toEqual([]);
    expect((await grant().state()).past.running).toBeNull();
    expect(() => machines.of(`past-${year}-${ended.tries + 1}`)).toThrow();
    expect(await pastRecord()).toEqual({
      schema: 1,
      source: ended.source,
      last_started: null,
      last_finished: null,
      failures: [expect.objectContaining({ kind: ended.kind, subject: ended.subject, count: ended.tries })],
      notes: [],
    });

    // A new request asks again; its result clears the failure.
    await putRequests([request({ year })]);
    advance(30_000);
    await cycle();
    const serial = ended.tries + 1;
    expect(await done(`past-${year}-${serial}`, result(year, serial, 4))).toEqual({ status: 200, body: {} });
    advance(30_000);
    await cycle();
    expect(((await pastRecord()) as { failures: unknown[] }).failures).toEqual([]);
  });

  it("refuses a result that is not the running run's, or malformed, and a request for a live season", async () => {
    await putRequests([request({ year: 2025 }), request({ year: 2026 })]);
    await cycle();
    expect(await fromInstance("past-2024-9", "/past-done", result(2024, 9, 1))).toEqual({
      status: 409,
      body: { detail: "instance past-2024-9 is not the past-season run the grant started" },
    });
    expect((await done("past-2025-1", result(2025, 2, 3))).status).toBe(400);
    expect((await done("past-2025-1", { ...result(2025, 1, 3), rows: "whole" })).status).toBe(400);
    expect((await done("past-2025-1", { ...result(2025, 1, 3), more: 1 })).status).toBe(400);
    expect((await done("past-2025-1", { ...result(2025, 1, 3), epoch: -1 })).status).toBe(400);
    expect(await done("past-2025-1", result(2025, 1, 3))).toEqual({ status: 200, body: {} });
    expect((await done("past-2025-1", result(2025, 1, 3))).status).toBe(409);
    await machines.exit("past-2025-1");
    advance(30_000);
    await cycle();
    // 2026 is live: its request is refused, named, and nothing starts.
    const st = await grant().state();
    expect(st.past.queue).toEqual([]);
    expect(st.past.running).toBeNull();
    expect(Object.values(st.record).map((n) => [n.kind, n.subject])).toEqual([["request-refused", "2026"]]);
  });
});

describe("on a watch day", () => {
  it("handed after the check: a result waits for the night's pass to have ended", async () => {
    tba.set("events/2026", [event("2026casj", "2026-03-20", "2026-03-22")]);
    for (const p of ["event/2026casj/matches", "event/2026casj/teams/simple"]) tba.set(p, []);
    await seen(tba, 2026);
    at("2026-03-20T18:00:00Z"); // 11:00 PDT on a watch day; tonight's pass has run
    await putRequests([request({ year: 2025 })]);
    await cycle();
    const w = (await grant().state()).watcher!.name;
    for (const p of ["/ready", "/freeze", "/past", "/changed", "/resync"]) machines.of(w).answers.set(p, 200);
    expect(await done("past-2025-1", result(2025, 1, 3))).toEqual({ status: 200, body: {} });
    await machines.exit("past-2025-1");

    // Through the day and evening, not handed.
    for (let i = 0; i < 4; i++) {
      advance(3 * 3_600_000);
      await cycle();
    }
    expect(pastCalls(w)).toEqual([]);

    // 03:00 PDT: the watcher freezes and the pass starts; while it runs, not handed.
    at("2026-03-21T10:00:00Z");
    await cycle();
    expect((await grant().state()).nightly.name).toBe("nightly-2026-03-21");
    advance(30_000);
    await cycle();
    expect(pastCalls(w)).toEqual([]);

    // The pass has ended: handed at the next cycle.
    await machines.exit("nightly-2026-03-21");
    advance(30_000);
    await cycle();
    expect(pastCalls(w)).toEqual([{ path: "/past", method: "POST", body: result(2025, 1, 3) }]);
  });
});

describe("a freeze is never used across past-season work that came after its ask", () => {
  // The review of pull request 207 (M1): once the freeze was asked, then confirmed, the 409 that
  // kept a pass from an install guarded only the ask; a result handed after it, or a window close
  // queued after it, left a confirmed freeze made before the install, and the pass compared the
  // two apart (a false `watcher-differs`).
  async function watcherAtThree(): Promise<string> {
    tba.set("events/2026", []);
    await seen(tba, 2026);
    at("2026-06-10T09:50:00Z"); // 02:50 PDT, a day without play
    await putRequests([request({ year: 2025 }), request({ year: 2024 })]);
    await cycle();
    await done("past-2025-1", result(2025, 1, 3));
    await machines.exit("past-2025-1");
    advance(30_000);
    await cycle(); // a watcher starts for the result; the 2024 run starts
    const w = (await grant().state()).watcher!.name;
    const m = machines.of(w);
    for (const p of ["/ready", "/past", "/freeze"]) m.answers.set(p, 200);
    m.bodies.set("GET /past", { finished: [{ year: 2025, serial: 1 }], installing: [] });
    advance(30_000);
    await cycle(); // ready
    advance(30_000);
    await cycle(); // 2025 handed and reported installed
    expect((await grant().state()).past.results).toEqual([]);
    at("2026-06-10T10:00:10Z"); // 03:00 PDT: the freeze asked, not yet done
    m.bodies.set("GET /freeze", { night: "2026-06-10", state: "asked" });
    await cycle();
    expect((await grant().state()).nightly.freeze?.night).toBe("2026-06-10");
    return w;
  }
  const posts = (w: string) => machines.of(w).calls.filter((c) => c.method === "POST" && c.path === "/freeze").length;

  it("a result handed after the ask: no pass on that freeze; asked again once the install is reported", async () => {
    const w = await watcherAtThree();
    const m = machines.of(w);
    // The watcher freezes; then the 2024 run's result arrives before the grant's next alarm.
    m.bodies.set("GET /freeze", { night: "2026-06-10", state: "frozen", written: [], freeze_s: 1 });
    await done("past-2024-2", result(2024, 2, 1));
    await machines.exit("past-2024-2");
    m.bodies.set("GET /past", { finished: [], installing: [{ year: 2024, serial: 2 }] });
    advance(30_000);
    await cycle();
    let st = await grant().state();
    expect(st.past.results.map((x) => x.handed)).toEqual([w]); // handed, installing
    expect(st.nightly.name).toBeNull();
    expect(st.nightly.freeze).toBeUndefined();
    // The install reported finished: a new freeze is asked, and the pass starts on that one.
    m.bodies.set("GET /past", { finished: [{ year: 2024, serial: 2 }], installing: [] });
    m.bodies.delete("GET /freeze");
    advance(30_000);
    await cycle();
    advance(30_000);
    await cycle();
    st = await grant().state();
    expect(st.past.results).toEqual([]);
    expect(st.nightly.name).toBe("nightly-2026-06-10");
    expect(posts(w)).toBe(2);
  });

  it("a window close queued after the ask: the ask dropped; the pass waits for the close and a new freeze", async () => {
    const w = await watcherAtThree();
    const m = machines.of(w);
    m.bodies.set("GET /freeze", { night: "2026-06-10", state: "frozen", written: [], freeze_s: 1 });
    await done("past-2024-2", result(2024, 2, 1));
    await machines.exit("past-2024-2");
    m.bodies.set("GET /past", { finished: [{ year: 2024, serial: 2 }], installing: [] });
    await putRequests([request({ year: 2023, close: true })]);
    advance(30_000);
    await cycle(); // the close queued: no pass, the ask dropped
    let st = await grant().state();
    expect(st.nightly.name).toBeNull();
    expect(st.nightly.freeze).toBeUndefined();
    const run = st.past.running!.name;
    await done(run, { ...result(2023, st.past.running!.serial, 2), close: true });
    await machines.exit(run);
    m.bodies.set("GET /past", { finished: [{ year: 2023, serial: st.past.running!.serial }], installing: [] });
    m.bodies.delete("GET /freeze");
    for (let i = 0; i < 3; i++) {
      advance(30_000);
      await cycle();
    }
    st = await grant().state();
    expect(st.past.results).toEqual([]);
    expect(st.nightly.name).toBe("nightly-2026-06-10");
    expect(posts(w)).toBe(2); // asked again after the close, never the old freeze
  });
});

describe("three containers at once", () => {
  it("a watcher kept for a watch day, the night's pass and a past-season run run together: nothing serialises their starts", async () => {
    // What the observations before W2 could not show (the nightly pass never started beside a
    // watcher at full size, its freeze given up at the call bound): on a watch day, a
    // past-season request taken before 03:00 Pacific starts at once beside the watcher, and at
    // 03:00 the pass starts beside both once the freeze is read back done. The grant holds a
    // pass back only during a handover or while a window close is queued, running or not yet
    // installed (`closePending`), and runs one past-season run at a time.
    tba.set("events/2026", [event("2026casj", "2026-03-20", "2026-03-22")]);
    for (const p of ["event/2026casj/matches", "event/2026casj/teams/simple"]) tba.set(p, []);
    await seen(tba, 2026);
    at("2026-03-21T09:50:00Z"); // 02:50 PDT on a watch day
    await cycle();
    const w = (await grant().state()).watcher!.name;
    for (const p of ["/ready", "/freeze"]) machines.of(w).answers.set(p, 200);
    await putRequests([request({ year: 2025 })]);
    advance(30_000);
    await cycle();
    expect((await grant().state()).past.running!.name).toBe("past-2025-1");
    at("2026-03-21T10:00:00Z"); // 03:00 PDT
    await cycle();
    const st = await grant().state();
    expect([st.watcher!.name, st.nightly.name, st.past.running!.name]).toEqual([w, "nightly-2026-03-21", "past-2025-1"]);
    expect([w, "nightly-2026-03-21", "past-2025-1"].map((n) => machines.of(n).running)).toEqual([true, true, true]);
  });
});

describe("the trailing season's window close", () => {
  const settings = { CURRENT_SEASON: "2027" };
  beforeEach(async () => {
    tba.set("events/2027", []);
    tba.set("events/2026", []);
    await seen(tba, 2027);
    await seen(tba, 2026);
  });

  it("queues a run with close at Dec 28 00:00 Pacific", async () => {
    at("2026-12-28T07:59:30Z");
    await cycle(settings);
    expect((await grant().state()).past.running).toBeNull();
    advance(30_000);
    await cycle(settings);
    const run = (await grant().state()).past.running!;
    expect(run.name).toBe("past-2026-1");
    expect(machines.of(run.name).spec!.entrypoint).toEqual(["python", "-m", "src.watcher.past_run", "--year", "2026", "--close"]);
    expect((await grant().state()).past.queue[0]).toMatchObject({ year: 2026, close: true, rows_only: false, by: "the grant" });
  });

  it("a window close dropped after its tries makes the season's next run a window close", async () => {
    at("2026-12-28T07:59:30Z");
    await cycle(settings);
    advance(30_000);
    await cycle(settings); // 2026's window close queued and started
    for (let tries = 1; tries <= ended.tries; tries++) {
      await machines.exit(`past-2026-${tries}`, false);
      advance(30_000);
      await cycle(settings);
    }
    let st = await grant().state();
    expect(st.past.queue).toEqual([]);
    expect(st.past.close_owed).toBe(2026);
    // `make reprocess-year YEAR=2026` asks again: the run retires the season as a window close
    // does (its Events order files settled after the index write), not as a plain recompute.
    await putRequests([request({ year: 2026, by: "make reprocess-year" })]);
    advance(30_000);
    await cycle(settings);
    st = await grant().state();
    const run = st.past.running!;
    expect(machines.of(run.name).spec!.entrypoint).toEqual(["python", "-m", "src.watcher.past_run", "--year", "2026", "--close"]);
    await grantSettings({ CURRENT_SEASON: "2027" });
    try {
      expect(await done(run.name, { ...result(2026, run.serial, 2), close: true })).toEqual({ status: 200, body: {} });
    } finally {
      await grantSettings(null);
    }
    expect((await grant().state()).past.close_owed).toBeNull();
  });

  it("queues none at a grant's first cycle after it: that season's window close was the tick's", async () => {
    at("2026-12-31T18:00:00Z");
    await cycle(settings);
    advance(30_000);
    await cycle(settings);
    expect((await grant().state()).past.running).toBeNull();
    expect((await grant().state()).past.queue).toEqual([]);
  });

  // A grant whose first cycle comes after Dec 28 00:00 Pacific takes the season as closed by
  // the tick. Its first watcher says what it holds (`GET /ready`'s `live_years`, from the past
  // copy): one still holding the trailing season has it unretired (an adoption over an index
  // whose close has not run, whatever the clock), so the grant queues the close; one that
  // holds only the current season confirms it closed. The answers are the contract's
  // `window_close`, which backend/tests/test_watcher_window_close.py holds the real watcher's
  // answers to, after an adoption past the instant and after the close's install.
  const windowClose = contractJson.window_close;
  async function firstWatcherReady(answer: unknown): Promise<void> {
    at(windowClose.at);
    await cycle(settings);
    expect((await grant().state()).past.closed).toBe(2026);
    await putRequests([request({ kind: "resync", by: "writer-switch" })]);
    advance(30_000);
    await cycle(settings);
    const w = (await grant().state()).watcher!.name;
    for (const p of ["/ready", "/resync"]) machines.of(w).answers.set(p, 200);
    machines.of(w).bodies.set("GET /ready", answer);
    advance(30_000);
    await cycle(settings);
    advance(30_000);
    await cycle(settings);
  }

  it("the contract's window close is this suite's season", () => {
    expect(String(windowClose.current_season)).toBe(settings.CURRENT_SEASON);
  });

  it("queues the close when the first watcher still holds the trailing season after the instant", async () => {
    await firstWatcherReady(windowClose.ready_unretired);
    const st = await grant().state();
    expect(st.past.running!.name).toBe("past-2026-1");
    expect(machines.of("past-2026-1").spec!.entrypoint).toEqual(["python", "-m", "src.watcher.past_run", "--year", "2026", "--close"]);
    expect(st.past.queue[0]).toMatchObject({ year: 2026, close: true, by: "the grant" });
  });

  it("queues none when the first watcher holds only the current season: the tick closed it", async () => {
    await firstWatcherReady(windowClose.ready_retired);
    const st = await grant().state();
    expect([st.watcher!.ready, st.past.running, st.past.queue, st.past.closed]).toEqual([true, null, [], 2026]);
  });

  it("refuses a ready answer that does not say what the watcher holds: not ready, the note ready-refused until a good one", async () => {
    at(windowClose.at);
    await putRequests([request({ kind: "resync", by: "writer-switch" })]);
    await cycle(settings);
    const w = (await grant().state()).watcher!.name;
    machines.of(w).answers.set("/ready", 200);
    machines.of(w).bodies.set("GET /ready", { ready: true });
    advance(30_000);
    await cycle(settings);
    advance(30_000);
    await cycle(settings);
    let st = await grant().state();
    expect(st.watcher!.ready).toBe(false);
    const note = st.record["ready-refused watcher"];
    expect(note).toMatchObject({ kind: "ready-refused", subject: "watcher", count: 2 });
    // Written where the failure check reads the source `starter`'s notes.
    const stored = (await (await env.PRIVATE.get("failures/starter.json"))!.json()) as { notes?: unknown };
    expect(JSON.stringify(stored)).toContain("ready-refused");
    machines.of(w).bodies.set("GET /ready", windowClose.ready_retired);
    advance(30_000);
    await cycle(settings);
    st = await grant().state();
    expect(st.watcher!.ready).toBe(true);
    expect(st.record["ready-refused watcher"]).toBeUndefined();
  });
});

describe("a window close not yet handed", () => {
  beforeEach(async () => {
    tba.set("events/2026", []);
    tba.set("events/2025", []);
    await seen(tba, 2026);
    await seen(tba, 2025);
  });

  it("starts no nightly pass until the close's result is handed: the pass would read the retiring season apart", async () => {
    at("2025-12-28T07:59:30Z");
    await cycle();
    advance(30_000);
    await cycle();
    expect((await grant().state()).past.running!.name).toBe("past-2025-1");

    // Its first run ends without a result; the second starts at 02:30 PST.
    at("2025-12-28T10:30:00Z");
    await machines.exit("past-2025-1", false);
    await cycle();
    expect((await grant().state()).past.running!.name).toBe("past-2025-2");

    // 03:00 PST and after: the run still works, so no pass starts.
    at("2025-12-28T11:00:30Z");
    await cycle();
    expect((await grant().state()).nightly.name).toBeNull();

    // The result, handed as soon as a watcher is ready; the pass starts only after.
    expect(await done("past-2025-2", { ...result(2025, 2, 2), close: true })).toEqual({ status: 200, body: {} });
    await machines.exit("past-2025-2");
    advance(30_000);
    await cycle();
    const w = (await grant().state()).watcher!.name;
    expect((await grant().state()).nightly.name).toBeNull();
    for (const p of ["/ready", "/freeze", "/past"]) machines.of(w).answers.set(p, 200);
    report(w, [], [{ year: 2025, serial: 2 }]);
    advance(30_000);
    await cycle();
    expect(pastCalls(w)).toHaveLength(1);
    // Handed, not yet installed whole: still no pass.
    advance(30_000);
    await cycle();
    expect((await grant().state()).nightly.name).toBeNull();
    report(w, [{ year: 2025, serial: 2 }]);
    advance(30_000);
    await cycle(); // reported finished: let go
    advance(30_000);
    await cycle();
    expect((await grant().state()).nightly.name).toBe("nightly-2025-12-28");
  });
});
