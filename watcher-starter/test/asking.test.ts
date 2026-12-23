// The asking tiers as the grant runs them while no watcher runs: what is asked and how
// often, team lists without condition, digests of 200 answers only, and a changed digest
// handed to the watcher it starts.
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { sha256Hex } from "../src/asking";
import { advance, at, cycle, event, FakePurge, FakeTba, fakeOutside, fresh, grant, Machines, seen } from "./fakes";

let tba: FakeTba;
let machines: Machines;

// 2026-01-10 12:00 UTC: no event in its window, so no watch day.
const NOW = "2026-01-10T12:00:00Z";
const EVENTS = [
  event("2026near", "2026-01-15", "2026-01-17"), // starts in 4.5 days
  event("2026mid", "2026-02-10", "2026-02-12"), // in 30.5 days
  event("2026far", "2026-04-01", "2026-04-03"), // in 80.5 days
  event("2026ended", "2026-01-07", "2026-01-08"), // ended, settles 2026-01-11 12:00
  event("2026settled", "2026-01-01", "2026-01-02"),
];

function season(): void {
  tba.set("events/2026", EVENTS);
  for (const e of EVENTS) {
    tba.set(`event/${e.key}/matches`, []);
    tba.set(`event/${e.key}/teams/simple`, [{ key: "frc6238" }]);
  }
}

beforeEach(async () => {
  await fresh();
  tba = new FakeTba();
  machines = new Machines();
  fakeOutside(tba, new FakePurge());
  machines.install();
  season();
  at(NOW);
  await seen(tba, 2026);
});
afterEach(() => vi.restoreAllMocks());

describe("the tiers on a day without play", () => {
  it("asks each tier's paths at its period, team lists without condition, settled events never", async () => {
    await cycle();
    expect(tba.paths().sort()).toEqual(
      [
        "events/2026",
        "event/2026near/matches",
        "event/2026near/teams/simple",
        "event/2026mid/matches",
        "event/2026mid/teams/simple",
        "event/2026far/matches",
        "event/2026far/teams/simple",
        "event/2026ended/matches",
      ].sort(),
    );
    for (const a of tba.asked) {
      expect(a.key).toBe("tba-key-for-tests");
      expect(a.ifNoneMatch !== null).toBe(!a.path.endsWith("/teams/simple"));
    }
    expect(machines.names()).toEqual([]); // nothing changed: no watcher

    // 30 s later: the event list and the near event only.
    tba.asked = [];
    advance(30_000);
    await cycle();
    expect(tba.paths().sort()).toEqual(["events/2026", "event/2026near/matches", "event/2026near/teams/simple"].sort());

    // 300 s after the first: the mid tier and the ended event's matches too.
    tba.asked = [];
    advance(270_000);
    await cycle();
    expect(tba.paths().sort()).toEqual(
      ["events/2026", "event/2026near/matches", "event/2026near/teams/simple", "event/2026mid/matches", "event/2026mid/teams/simple", "event/2026ended/matches"].sort(),
    );

    // 1800 s after the first: the far tier as well.
    tba.asked = [];
    advance(1_500_000);
    await cycle();
    expect(tba.paths()).toContain("event/2026far/teams/simple");
  });

  it("asks an ended event's matches until it settles, then no more", async () => {
    advance(24 * 3_600_000); // 2026-01-11 12:00: settled
    await cycle();
    expect(tba.paths()).not.toContain("event/2026ended/matches");
  });
});

describe("changes", () => {
  it("starts the watcher for a team list whose body changed under the same ETag, and hands it the path with its digest", async () => {
    const etag = tba.bodies.get("event/2026near/teams/simple")!.etag;
    const list = [{ key: "frc6238" }, { key: "frc254" }];
    tba.set("event/2026near/teams/simple", list, etag);
    await cycle();
    const st = await grant().state();
    const name = st.watcher!.name;
    const m = machines.of(name);
    expect(m.spec!.entrypoint).toEqual(["python", "-m", "src.watcher"]);
    expect(m.spec!.env).toEqual({
      CURRENT_SEASON: "2026",
      TBA_URL: "https://tba.test/api/v3/",
      TBA_AUTH_KEY: "tba-key-for-tests",
      WATCHER_GRANT: "starter",
      WATCHER_INSTANCE: "watcher-aaaaaaaaaaaa-1",
      WATCHER_DATA_URL: "https://data-matchday-statbotics.popcornpenguins.com",
    });
    expect(m.spec!.instance).toEqual({ vcpu: 1, memoryMib: 2048, diskMb: 8192 });

    // Not ready yet: nothing handed. Ready: the change is handed once.
    expect(m.calledPaths()).toEqual(["/ready"]);
    m.answers.set("/ready", 200);
    m.answers.set("/changed", 200);
    advance(30_000);
    await cycle();
    const digest = await sha256Hex(new TextEncoder().encode(JSON.stringify(list)).buffer as ArrayBuffer);
    const handed = m.calls.filter((c) => c.path === "/changed");
    expect(handed).toEqual([{ path: "/changed", method: "POST", body: { paths: { "event/2026near/teams/simple": digest } } }]);
    expect((await grant().state()).pending.paths).toEqual({});

    // While the watcher runs the grant asks only the event list.
    tba.asked = [];
    advance(300_000);
    await cycle();
    expect(tba.paths()).toEqual(["events/2026"]);

    // It stops by itself once written; the grant then asks again and starts none for what it saw.
    await machines.exit(name);
    tba.asked = [];
    advance(30_000);
    await cycle();
    expect((await grant().state()).watcher).toBeNull();
    expect(tba.paths()).toContain("event/2026near/teams/simple");
  });

  it("records a refused or failed ask for the source starter, keeps no digest of it, and starts nothing", async () => {
    tba.statuses.set("event/2026near/matches", 429);
    tba.statuses.set("event/2026mid/matches", 503);
    await cycle();
    const st = await grant().state();
    expect(st.watcher).toBeNull();
    expect(Object.values(st.record).map((n) => [n.kind, n.subject]).sort()).toEqual([
      ["tba-limited", "event/2026near/matches"],
      ["tba-unavailable", "event/2026mid/matches"],
    ]);
    // Answered again: the notes clear.
    tba.statuses.clear();
    advance(300_000);
    await cycle();
    expect((await grant().state()).record).toEqual({});
  });

  it("a 304 and an unchanged 200 are no change", async () => {
    advance(300_000);
    await cycle();
    expect(machines.names()).toEqual([]);
    expect(tba.asked.filter((a) => a.path.endsWith("/matches")).length).toBeGreaterThan(0);
  });
});
