// The grant's cycle where it meets the end of a watch day and its own faults: a watcher kept
// for the watch day is stopped when the calendar says the day is over (a stretch without play
// in the rehearsal, the window's end in production) and the grant asks TBA itself, starting a
// container for a posting; a change seen is not lost when the cycle fails after its asks; a
// start cut half way is finished under the same name; notes clear and the kept state stays
// bounded.
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { advance, at, cycle, event, FakeMachine, FakePurge, FakeTba, fakeOutside, fresh, grant, Machines, seen } from "./fakes";

let tba: FakeTba;
let machines: Machines;
const STRETCH = { WITHOUT_PLAY: '[["2026-03-21T19:00:00Z", "2026-03-21T21:00:00Z"]]' };
const CASJ = event("2026casj", "2026-03-20", "2026-03-22");
const NEXT = event("2026txhou", "2026-03-26", "2026-03-28"); // the next week's event

beforeEach(async () => {
  await fresh();
  tba = new FakeTba();
  machines = new Machines();
  fakeOutside(tba, new FakePurge());
  machines.install();
  FakeMachine.refuseStarts = 0;
  FakeMachine.cutStarts = 0;
  tba.set("events/2026", [CASJ, NEXT]);
  for (const e of [CASJ, NEXT]) for (const p of [`event/${e.key}/matches`, `event/${e.key}/teams/simple`]) tba.set(p, []);
});
afterEach(() => vi.restoreAllMocks());

function ready(name: string): void {
  const m = machines.of(name);
  for (const p of ["/ready", "/stop", "/changed", "/freeze", "/resync"]) m.answers.set(p, 200);
}

describe("the end of a watch day", () => {
  it("stops the watcher in a stretch without play, asks TBA itself, and starts a container for a posting", async () => {
    at("2026-03-21T18:00:00Z");
    await seen(tba, 2026);
    await cycle(STRETCH);
    const a = (await grant().state()).watcher!.name;
    ready(a);
    advance(30_000);
    await cycle(STRETCH);
    expect(machines.of(a).calledPaths()).not.toContain("/stop");

    // The stretch begins: the watcher kept for the watch day is asked to stop, once.
    at("2026-03-21T19:00:00Z");
    await cycle(STRETCH);
    expect(machines.of(a).calledPaths().filter((p) => p === "/stop")).toHaveLength(1);
    tba.asked = [];
    advance(30_000);
    await cycle(STRETCH);
    expect(machines.of(a).calledPaths().filter((p) => p === "/stop")).toHaveLength(1);
    expect(tba.paths()).toEqual(["events/2026"]); // it still runs, finishing its writes
    await machines.exit(a);

    // Stopped: the grant asks the tiers itself; a posting starts a new container.
    tba.asked = [];
    advance(30_000);
    await cycle(STRETCH);
    expect(tba.paths()).toContain("event/2026txhou/teams/simple");
    expect((await grant().state()).watcher).toBeNull();
    tba.set("event/2026txhou/teams/simple", [{ key: "frc6238" }], tba.bodies.get("event/2026txhou/teams/simple")!.etag);
    advance(30_000);
    await cycle(STRETCH);
    const b = (await grant().state()).watcher!;
    expect(b.name).not.toBe(a);
    expect(b.reason).toBe("change");
    ready(b.name);
    advance(30_000);
    await cycle(STRETCH);
    expect(machines.of(b.name).calls.filter((c) => c.path === "/changed").map((c) => Object.keys((c.body as { paths: object }).paths))).toEqual([
      ["event/2026txhou/teams/simple"],
    ]);
    // A watcher started for a change is not stopped by the grant: it stops itself.
    expect(machines.of(b.name).calledPaths()).not.toContain("/stop");

    // The stretch ends: the running watcher is kept for the watch day again.
    at("2026-03-21T21:00:00Z");
    await cycle(STRETCH);
    expect((await grant().state()).watcher!.reason).toBe("watch");
  });

  it("asks the watcher to stop when the last event's window ends", async () => {
    tba.set("events/2026", [CASJ]);
    at("2026-03-23T11:59:00Z");
    await seen(tba, 2026);
    await cycle();
    const a = (await grant().state()).watcher!.name;
    ready(a);
    advance(30_000);
    await cycle();
    expect(machines.of(a).calledPaths()).not.toContain("/stop");
    at("2026-03-23T12:00:00Z");
    await cycle();
    expect(machines.of(a).calledPaths()).toContain("/stop");
  });
});

describe("faults in a cycle", () => {
  it("keeps a change seen when the cycle fails after its asks, and hands it over at the next", async () => {
    at("2026-03-10T12:00:00Z"); // no watch day
    await seen(tba, 2026);
    tba.set("event/2026txhou/teams/simple", [{ key: "frc254" }], tba.bodies.get("event/2026txhou/teams/simple")!.etag);
    FakeMachine.refuseStarts = 1;
    await expect(cycle()).rejects.toThrow("could not start");
    expect(Object.keys((await grant().state()).pending.paths)).toEqual(["event/2026txhou/teams/simple"]);

    tba.asked = [];
    advance(30_000);
    await cycle(); // the path is not due again; the change is still handed over
    const w = (await grant().state()).watcher!.name;
    ready(w);
    advance(30_000);
    await cycle();
    expect(machines.of(w).calls.filter((c) => c.path === "/changed")).toHaveLength(1);
    expect((await grant().state()).pending.paths).toEqual({});
  });

  it("finishes a start cut half way under the same name, with one container", async () => {
    at("2026-03-21T18:00:00Z");
    await seen(tba, 2026);
    FakeMachine.cutStarts = 1;
    await expect(cycle()).rejects.toThrow("cut");
    const st1 = await grant().state();
    const name = st1.watcher!.name;
    expect(st1.watcher!.starting).toBe(true);
    expect(machines.of(name).running).toBe(true);

    advance(30_000);
    await cycle();
    const st2 = await grant().state();
    expect(st2.watcher!.name).toBe(name);
    expect(st2.watcher!.starting).toBeUndefined();
    expect(st2.lease.designated).toBe(name);
    expect(machines.of(name).starts).toBe(1);
    expect(machines.names()).toHaveLength(1);
  });
});

describe("notes and kept state", () => {
  it("clears an instance's unclean end once the next watcher is ready", async () => {
    at("2026-03-21T18:00:00Z");
    await seen(tba, 2026);
    await cycle();
    const a = (await grant().state()).watcher!.name;
    await machines.exit(a, false);
    expect(Object.values((await grant().state()).record).map((n) => [n.kind, n.subject])).toEqual([["instance-ended", "watcher"]]);
    advance(30_000);
    await cycle();
    const b = (await grant().state()).watcher!.name;
    ready(b);
    advance(30_000);
    await cycle();
    expect((await grant().state()).record).toEqual({});
  });

  it("drops a note not seen for a day, and what it keeps of paths no event names any more", async () => {
    at("2026-03-10T12:00:00Z");
    await seen(tba, 2026);
    tba.statuses.set("event/2026txhou/matches", 500);
    await cycle();
    expect(Object.values((await grant().state()).record).map((n) => n.kind)).toEqual(["tba-unavailable"]);

    // The event leaves the season's list: its paths are no longer asked or kept.
    tba.set("events/2026", [CASJ]);
    advance(30_000);
    await cycle(); // the list changed: a watcher is started for it; let it end
    const w = (await grant().state()).watcher!.name;
    await machines.exit(w);
    advance(30_000);
    await cycle();
    const kept = await runKept();
    expect(Object.keys(kept).filter((p) => p.includes("2026txhou"))).toEqual([]);
    expect(Object.values((await grant().state()).record).map((n) => n.kind)).toEqual(["tba-unavailable"]);
    advance(24 * 3_600_000 + 1);
    await cycle();
    expect((await grant().state()).record).toEqual({});
  });
});

async function runKept(): Promise<Record<string, unknown>> {
  const { runInDurableObject } = await import("cloudflare:test");
  return runInDurableObject(grant(), async (_g: unknown, state: DurableObjectState) => (await state.storage.get<Record<string, unknown>>("kept")) as Record<string, unknown>);
}
