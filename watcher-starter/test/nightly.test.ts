// The nightly start: at 03:00 Pacific, once a night, after the running watcher froze its
// answers (or directly when none runs), in a container of its own without the write right;
// what the pass hands back (new answers, a resynchronisation) reaches the watcher, which the
// grant starts if it is stopped.
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { advance, at, cycle, event, FakePurge, FakeTba, fakeOutside, fresh, grant, Machines, seen } from "./fakes";

let machines: Machines;
let tba: FakeTba;
const DIGEST = "c".repeat(64);

beforeEach(async () => {
  await fresh();
  tba = new FakeTba();
  machines = new Machines();
  fakeOutside(tba, new FakePurge());
  machines.install();
});
afterEach(() => vi.restoreAllMocks());

describe("on a watch day", () => {
  beforeEach(async () => {
    tba.set("events/2026", [event("2026casj", "2026-03-20", "2026-03-22")]);
    for (const p of ["event/2026casj/matches", "event/2026casj/teams/simple"]) tba.set(p, []);
    await seen(tba, 2026);
  });

  it("freezes the running watcher, then starts the pass in its own container, once a night", async () => {
    at("2026-03-21T09:00:00Z"); // 02:00 PDT
    await cycle();
    const w = (await grant().state()).watcher!.name;
    const m = machines.of(w);
    m.answers.set("/ready", 200);
    m.answers.set("/freeze", 200);
    m.answers.set("/changed", 200);
    m.answers.set("/resync", 200);
    advance(30 * 60_000);
    await cycle();
    expect(m.calledPaths()).not.toContain("/freeze");

    advance(30 * 60_000); // 03:00 PDT
    await cycle();
    expect(m.calledPaths()).toContain("/freeze");
    const st = await grant().state();
    expect(st.nightly).toEqual({ date: "2026-03-21", name: "nightly-2026-03-21", frozen: true });
    const n = machines.of("nightly-2026-03-21");
    expect(n.spec!.entrypoint).toEqual(["python", "-m", "src.watcher", "--nightly"]);
    expect(n.spec!.instance).toEqual({ vcpu: 1, memoryMib: 6144, diskMb: 8000 });

    // Without the write right.
    const refused = await machines.toStarter("nightly-2026-03-21", "/lease", { instance: "nightly-2026-03-21" });
    expect(refused.status).toBe(409);

    // What it hands back reaches the watcher at the next cycle; only the pass may hand it.
    expect((await machines.toStarter("nightly-2026-03-21", "/changed", { paths: { "event/2026casj/matches": DIGEST } })).status).toBe(200);
    expect((await machines.toStarter("nightly-2026-03-21", "/resync", {})).status).toBe(200);
    expect((await machines.toStarter(w, "/resync", {})).status).toBe(403);
    expect((await machines.toStarter("nightly-2026-03-21", "/changed", { paths: { x: "not-a-digest" } })).status).toBe(400);
    advance(30_000);
    await cycle();
    expect(m.calls.filter((c) => c.path === "/changed")).toEqual([
      { path: "/changed", method: "POST", body: { paths: { "event/2026casj/matches": DIGEST } } },
    ]);
    expect(m.calledPaths()).toContain("/resync");

    // It ends; no second pass that night.
    await machines.exit("nightly-2026-03-21");
    advance(3 * 3_600_000);
    await cycle();
    expect((await grant().state()).nightly.name).toBeNull();
    expect(m.calledPaths().filter((p) => p === "/freeze")).toHaveLength(1);
  });

  it("waits for the freeze: a refusal is recorded and asked again next cycle", async () => {
    at("2026-03-21T09:59:30Z");
    await cycle();
    const w = (await grant().state()).watcher!.name;
    const m = machines.of(w);
    m.answers.set("/ready", 200);
    m.answers.set("/freeze", 503);
    advance(30_000);
    await cycle();
    let st = await grant().state();
    expect(st.nightly.name).toBeNull();
    expect(Object.values(st.record).map((n) => n.kind)).toEqual(["freeze-refused"]);
    m.answers.set("/freeze", 200);
    advance(30_000);
    await cycle();
    st = await grant().state();
    expect(st.nightly.name).toBe("nightly-2026-03-21");
    expect(st.record).toEqual({});
  });
});

describe("on a night with no watcher running", () => {
  it("starts the pass directly, and a resynchronisation it hands back starts the watcher", async () => {
    tba.set("events/2026", [event("2026txhou", "2026-04-01", "2026-04-03")]);
    for (const p of ["event/2026txhou/matches", "event/2026txhou/teams/simple"]) tba.set(p, []);
    at("2026-03-10T09:00:00Z"); // 02:00 PDT, no event in its window
    await seen(tba, 2026);
    await cycle();
    expect((await grant().state()).watcher).toBeNull();

    advance(3_600_000);
    await cycle();
    const st = await grant().state();
    expect(st.nightly).toEqual({ date: "2026-03-10", name: "nightly-2026-03-10", frozen: false });
    expect(st.pending).toEqual({ paths: {}, resync: false });
    expect(st.watcher).toBeNull();

    expect((await machines.toStarter("nightly-2026-03-10", "/resync", {})).status).toBe(200);
    advance(30_000);
    await cycle();
    const w = (await grant().state()).watcher!.name;
    machines.of(w).answers.set("/ready", 200);
    machines.of(w).answers.set("/resync", 200);
    advance(30_000);
    await cycle();
    expect(machines.of(w).calledPaths()).toContain("/resync");
    expect((await grant().state()).pending.resync).toBe(false);
  });

  it("starts no pass at the grant's first cycle, even after 03:00", async () => {
    tba.set("events/2026", []);
    at("2026-03-10T15:00:00Z");
    await cycle();
    expect((await grant().state()).nightly).toEqual({ date: "2026-03-10", name: null, frozen: false });
  });
});
