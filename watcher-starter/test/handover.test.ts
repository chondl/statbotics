// The write right: one holder at a time with a number that only grows (the wall clock in ms
// at its giving, never below a number given before, by this grant or an earlier one),
// renewed or lost by its time; and the four-step handover of a deploy (start beside, ready,
// stop, right to the new one once the old one has ended). Also a host restart: the instance
// found gone is replaced at the next cycle and its right freed.
import { env, runInDurableObject } from "cloudflare:test";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import worker from "../src/index";
import { advance, at, cycle, event, FakePurge, FakeTba, fakeOutside, fresh, grant, Machines, putRequests, request } from "./fakes";

const NEW_RELEASE = { RELEASE_COMMIT: "b".repeat(40) };
const T0 = Date.parse("2026-03-21T18:00:00Z");
let machines: Machines;

beforeEach(async () => {
  await fresh();
  const tba = new FakeTba();
  machines = new Machines();
  fakeOutside(tba, new FakePurge());
  machines.install();
  tba.set("events/2026", [event("2026casj", "2026-03-20", "2026-03-22")]);
  at("2026-03-21T18:00:00Z"); // a watch day
});
afterEach(() => vi.restoreAllMocks());

const lease = (name: string) => machines.toStarter(name, "/lease", { instance: name });
const renew = (name: string, holder: number) => machines.toStarter(name, "/lease/renew", { instance: name, holder });

describe("the write right", () => {
  it("goes to the chosen instance only, is renewed while held, and is lost by its time", async () => {
    await cycle();
    const a = (await grant().state()).watcher!.name;
    expect(await lease(a)).toEqual({ status: 200, body: { holder: T0, until_ms: T0 + 30_000 } });

    advance(10_000);
    expect(await renew(a, T0)).toEqual({ status: 200, body: { holder: T0, until_ms: T0 + 40_000 } });

    // Past its time the right is lost: renewal refused, a new lease has a higher number.
    advance(30_000);
    const lost = await renew(a, T0);
    expect(lost.status).toBe(409);
    expect(lost.body.holder).toBeNull();
    expect((await lease(a)).body.holder).toBe(T0 + 40_000);
  });

  it("gives numbers that only grow, within one millisecond and after the grant is made again", async () => {
    await cycle();
    const a = (await grant().state()).watcher!.name;
    expect((await lease(a)).body.holder).toBe(T0);
    // Lost and asked again in the same millisecond: one more.
    await machines.exit(a);
    await cycle();
    const b = (await grant().state()).watcher!.name;
    expect((await lease(b)).body.holder).toBe(T0 + 1);

    // The starter removed and deployed again: the grant's storage is gone, and its first number
    // is still above the last one given (the row store refuses any below its highest).
    advance(5_000);
    await runInDurableObject(grant(), async (_g: unknown, state: DurableObjectState) => {
      await state.storage.deleteAll();
    });
    await cycle();
    const c = (await grant().state()).watcher!.name;
    expect((await lease(c)).body.holder).toBe(T0 + 5_000);
  });

  it("refuses a request naming another instance than its own container", async () => {
    await cycle();
    const a = (await grant().state()).watcher!.name;
    const r = await machines.toStarter(a, "/lease", { instance: "watcher-other-9" });
    expect(r.status).toBe(403);
    expect((await grant().state()).lease.right).toBeNull();
  });
});

describe("a deploy, in four steps", () => {
  it("starts the new release beside the old, stops the old once the new is ready, and gives the right to the new only after the old ended", async () => {
    await cycle();
    const a = (await grant().state()).watcher!.name;
    machines.of(a).answers.set("/ready", 200);
    machines.of(a).answers.set("/stop", 200);
    expect((await lease(a)).body.holder).toBe(T0);

    // 1. The new release's cycle starts B beside A; A keeps the right.
    await cycle(NEW_RELEASE);
    const st1 = await grant().state();
    const b = st1.watcher!.name;
    expect(b).toBe("watcher-bbbbbbbbbbbb-2");
    expect(st1.old!.name).toBe(a);
    expect(machines.of(a).running && machines.of(b).running).toBe(true);
    const refused = await lease(b);
    expect(refused.status).toBe(409);
    expect(refused.body.holder).toBe(T0);
    expect(machines.of(a).calledPaths()).not.toContain("/stop");

    // 2. B answers ready: A is asked to stop. A may still renew while it finishes its writes;
    //    B is refused while A holds the right.
    machines.of(b).answers.set("/ready", 200);
    advance(10_000);
    await cycle(NEW_RELEASE);
    expect(machines.of(a).calledPaths()).toContain("/stop");
    expect((await renew(a, T0)).status).toBe(200);
    expect((await lease(b)).status).toBe(409);

    // 3. A exits: the right is free and goes to B with a higher number.
    await machines.exit(a);
    const given = await lease(b);
    expect(given.status).toBe(200);
    expect(given.body.holder).toBe(T0 + 10_000);
    // A cannot take it back.
    expect((await lease(a)).status).toBe(409);
    await cycle(NEW_RELEASE);
    const st3 = await grant().state();
    expect(st3.old).toBeNull();
    expect(st3.watcher!.name).toBe(b);
  });

  it("hands over at once on a day without play too, from a watcher started for a change with nothing left to hand it", async () => {
    // The ship's handover-check waits for this release's watcher ready, or none (the design
    // details, "From watcher to watcher"): a watcher of the old release must not be left
    // running because nothing is pending.
    at("2026-06-10T18:00:00Z");
    await putRequests([request({ kind: "resync", by: "writer-switch" })]);
    await cycle();
    const a = (await grant().state()).watcher!;
    expect(a.reason).toBe("change");
    for (const p of ["/ready", "/resync", "/changed", "/stop"]) machines.of(a.name).answers.set(p, 200);
    advance(30_000);
    await cycle(); // ready, and the resynchronisation handed: nothing pending
    expect((await grant().state()).pending).toEqual({ paths: {}, resync: false });

    advance(30_000);
    await cycle(NEW_RELEASE);
    const st = await grant().state();
    expect(st.old!.name).toBe(a.name);
    expect(st.watcher!.release).toBe(NEW_RELEASE.RELEASE_COMMIT);
  });

  it("keeps the right with the old instance when the new one ends before it is ready", async () => {
    await cycle();
    const a = (await grant().state()).watcher!.name;
    machines.of(a).answers.set("/ready", 200);
    expect((await lease(a)).body.holder).toBe(T0);
    await cycle(NEW_RELEASE);
    const b = (await grant().state()).watcher!.name;
    await machines.exit(b, false);
    await cycle(NEW_RELEASE); // a third instance starts beside A
    const st = await grant().state();
    expect(st.old!.name).toBe(a);
    expect(st.lease.designated).toBe(a);
  });
});

describe("the rehearsal's deliberate restart", () => {
  const restart = (token: string | null, settings: Partial<Cloudflare.Env> = {}) =>
    worker.fetch(
      new Request("https://starter.test/rehearsal/restart", {
        method: "POST",
        headers: token === null ? {} : { authorization: `Bearer ${token}` },
      }),
      { ...env, ...settings },
    );

  it("stops the running watcher's container with the rehearsal token, and the next cycle starts a new one", async () => {
    await cycle();
    const a = (await grant().state()).watcher!.name;
    expect((await lease(a)).body.holder).toBe(T0);
    expect((await restart(null)).status).toBe(401);
    expect((await restart("not-the-token")).status).toBe(401);
    expect(machines.of(a).running).toBe(true);

    const r = await restart("rehearsal-token-for-tests");
    expect(r.status).toBe(200);
    expect(await r.json()).toEqual({ stopped: a });
    expect(machines.of(a).running).toBe(false);
    advance(30_000);
    await cycle();
    const st = await grant().state();
    expect(st.watcher!.name).not.toBe(a);
    expect((await lease(st.watcher!.name)).body.holder).toBe(T0 + 30_000);
  });

  it("answers 409 with no watcher running, and a production starter refuses the path", async () => {
    expect((await restart("rehearsal-token-for-tests")).status).toBe(409);
    const production = {
      TBA_URL: "https://www.thebluealliance.com/api/v3/",
      DATA_ADDRESS: "data-statbotics.popcornpenguins.com",
      WITHOUT_PLAY: undefined,
      STARTER_REHEARSAL_TOKEN: undefined,
      WATCHER_SETTING_NAMES: "TBA_AUTH_KEY",
    };
    expect((await restart("rehearsal-token-for-tests", production)).status).toBe(404);
  });
});

describe("a host restart", () => {
  it("replaces an instance found gone at the next cycle, its right freed", async () => {
    await cycle();
    const a = (await grant().state()).watcher!.name;
    expect((await lease(a)).body.holder).toBe(T0);
    // The container is gone without its monitor reporting (as when its host restarts).
    machines.of(a).running = false;
    advance(30_000);
    await cycle();
    const st = await grant().state();
    expect(st.watcher!.name).not.toBe(a);
    expect(st.lease.right).toBeNull();
    expect(Object.values(st.record).map((n) => n.kind)).toContain("instance-ended");
    expect((await lease(st.watcher!.name)).body.holder).toBe(T0 + 30_000);
  });
});
