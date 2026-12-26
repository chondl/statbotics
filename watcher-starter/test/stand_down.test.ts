// The grant's stand-down (the watcher-in-production design details, "The way back, as steps",
// step 1): before the ship removes the starter, a `stand-down` request on the request list makes
// the grant stop every instance it runs and say so in its calendar. Deleting a starter does not
// stop its containers (a watcher cycled 10.5 and 15 minutes after its container application was
// deleted, seen in the short measurement of Fri 2026-12-25), so the ship waits on this evidence,
// never on the deletion.
import { env } from "cloudflare:test";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { wall } from "../src/clock";
import { STAND_DOWN_STOP_MS } from "../src/grant";
import { parseRequests } from "../src/requests";
import { advance, at, cycle, event, FakePurge, FakeTba, fakeOutside, fresh, grant, Machines, putRequests, request, settle } from "./fakes";

let machines: Machines;
const T0 = Date.parse("2026-03-21T09:30:00Z"); // a watch day, 02:30 PDT

beforeEach(async () => {
  await fresh();
  const tba = new FakeTba();
  machines = new Machines();
  fakeOutside(tba, new FakePurge());
  machines.install();
  tba.set("events/2026", [event("2026casj", "2026-03-20", "2026-03-22")]);
  at("2026-03-21T09:30:00Z");
});
afterEach(() => vi.restoreAllMocks());

const lease = (name: string) => machines.toStarter(name, "/lease", { instance: name });
const renew = (name: string, holder: number) => machines.toStarter(name, "/lease/renew", { instance: name, holder });
const calendar = async () => (await (await env.PRIVATE.get("watcher/calendar.json"))!.json()) as Record<string, unknown>;
const standDown = (by = "writer-switch") => putRequests([request({ kind: "stand-down", year: null, by })]);

describe("a stand-down request", () => {
  it("stops the watcher, which finishes its writes under its right, gives no right to anyone, and says stood down once it ended", async () => {
    await cycle();
    const w = (await grant().state()).watcher!.name;
    machines.of(w).answers.set("/ready", 200);
    machines.of(w).answers.set("/stop", 200);
    expect((await lease(w)).body.holder).toBe(T0);
    advance(10_000);
    await cycle();
    expect((await calendar()).stood_down).toBe(false);

    await standDown();
    advance(10_000);
    await cycle();
    expect(machines.of(w).calledPaths()).toContain("/stop");
    // Still running: not stood down. It renews while it finishes its writes; nothing else is given.
    expect((await calendar()).stood_down).toBe(false);
    expect((await renew(w, T0)).status).toBe(200);

    // The watcher exits: the right is free, the next cycle writes `stood_down`.
    await machines.exit(w);
    advance(30_000);
    await cycle();
    const cal = await calendar();
    expect(cal.stood_down).toBe(true);
    expect(cal.watcher).toBeNull();
    expect(cal.holder).toBeNull();
    expect(cal.written_ms).toBe(wall.now());

    // A watch day goes on: the grant starts no watcher, and for 15 minutes the instance that was
    // removed is refused the right, as is any other; every calendar says stood down.
    for (let i = 0; i < 30; i++) {
      advance(30_000);
      await cycle();
      expect((await grant().state()).watcher).toBeNull();
      expect((await lease(w)).status).toBe(409);
      expect((await calendar()).stood_down).toBe(true);
    }
    expect(machines.names().length).toBe(1);
  });

  it("stops a nightly pass and a watcher's successor alike, and starts no pass while standing down", async () => {
    await cycle();
    const w = (await grant().state()).watcher!.name;
    for (const p of ["/ready", "/freeze", "/stop"]) machines.of(w).answers.set(p, 200);
    advance(30 * 60_000); // 03:00 PDT: the nightly pass starts
    await cycle();
    const n = (await grant().state()).nightly.name!;
    expect(machines.of(n).running).toBe(true);

    await standDown();
    advance(30_000);
    await cycle();
    expect(machines.of(n).running).toBe(false);
    await settle();
    await machines.exit(w);
    advance(30_000);
    await cycle();
    const st = await grant().state();
    expect([st.watcher, st.old, st.nightly.name, st.past.running]).toEqual([null, null, null, null]);
    expect((await calendar()).stood_down).toBe(true);
  });

  it("destroys a watcher that has not ended STAND_DOWN_STOP_MS after its stop, and one that refuses the stop", async () => {
    for (const stop of [200, 503]) {
      await fresh();
      at("2026-03-21T09:30:00Z");
      await cycle();
      const w = (await grant().state()).watcher!.name;
      machines.of(w).answers.set("/ready", 200);
      machines.of(w).answers.set("/stop", stop); // a watcher that never exits, or refuses
      await cycle();
      await standDown();
      advance(30_000);
      await cycle();
      expect(machines.of(w).running).toBe(true);
      expect((await calendar()).stood_down).toBe(false);
      advance(STAND_DOWN_STOP_MS);
      await cycle();
      expect(machines.of(w).running).toBe(false);
      await settle();
      advance(30_000);
      await cycle();
      expect((await calendar()).stood_down).toBe(true);
    }
  });

  it("is asked only by writer-switch or watcher-remove", () => {
    const list = (by: string) => JSON.stringify({ schema: 1, requests: [request({ kind: "stand-down", year: null, by })] });
    expect(() => parseRequests(list("writer-switch"))).not.toThrow();
    expect(() => parseRequests(list("watcher-remove"))).not.toThrow();
    expect(() => parseRequests(list("make reprocess-curr-year"))).toThrow(/only by writer-switch or watcher-remove/);
  });
});
