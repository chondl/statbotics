// The write right: one holder at a time with a number that only grows, renewed or lost by
// its time; and the four-step handover of a deploy (start beside, ready, stop, right to the
// new one once the old one has ended). Also a host restart: the instance found gone is
// replaced at the next cycle and its right freed.
import { env } from "cloudflare:test";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import worker from "../src/index";
import { advance, at, cycle, event, FakePurge, FakeTba, fakeOutside, fresh, grant, Machines } from "./fakes";

const NEW_RELEASE = { RELEASE_COMMIT: "b".repeat(40) };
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
const renew = (name: string, holder = 1) => machines.toStarter(name, "/lease/renew", { instance: name, holder });

describe("the write right", () => {
  it("goes to the chosen instance only, is renewed while held, and is lost by its time", async () => {
    await cycle();
    const a = (await grant().state()).watcher!.name;
    const t0 = Date.parse("2026-03-21T18:00:00Z");
    expect(await lease(a)).toEqual({ status: 200, body: { holder: 1, until_ms: t0 + 30_000 } });

    advance(10_000);
    expect(await renew(a)).toEqual({ status: 200, body: { holder: 1, until_ms: t0 + 40_000 } });

    // Past its time the right is lost: renewal refused, a new lease has a higher number.
    advance(30_000);
    const lost = await renew(a);
    expect(lost.status).toBe(409);
    expect(lost.body.holder).toBeNull();
    expect((await lease(a)).body.holder).toBe(2);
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
    expect((await lease(a)).body.holder).toBe(1);

    // 1. The new release's cycle starts B beside A; A keeps the right.
    await cycle(NEW_RELEASE);
    const st1 = await grant().state();
    const b = st1.watcher!.name;
    expect(b).toBe("watcher-bbbbbbbbbbbb-2");
    expect(st1.old!.name).toBe(a);
    expect(machines.of(a).running && machines.of(b).running).toBe(true);
    const refused = await lease(b);
    expect(refused.status).toBe(409);
    expect(refused.body.holder).toBe(1);
    expect(machines.of(a).calledPaths()).not.toContain("/stop");

    // 2. B answers ready: A is asked to stop. A may still renew while it finishes its writes;
    //    B is refused while A holds the right.
    machines.of(b).answers.set("/ready", 200);
    advance(10_000);
    await cycle(NEW_RELEASE);
    expect(machines.of(a).calledPaths()).toContain("/stop");
    expect((await renew(a)).status).toBe(200);
    expect((await lease(b)).status).toBe(409);

    // 3. A exits: the right is free and goes to B with a higher number.
    await machines.exit(a);
    const given = await lease(b);
    expect(given.status).toBe(200);
    expect(given.body.holder).toBe(2);
    // A cannot take it back.
    expect((await lease(a)).status).toBe(409);
    await cycle(NEW_RELEASE);
    const st3 = await grant().state();
    expect(st3.old).toBeNull();
    expect(st3.watcher!.name).toBe(b);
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
    expect((await lease(a)).body.holder).toBe(1);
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
    expect((await lease(st.watcher!.name)).body.holder).toBe(2);
  });

  it("answers 409 with no watcher running, and a production starter refuses the path", async () => {
    expect((await restart("rehearsal-token-for-tests")).status).toBe(409);
    const production = {
      TBA_URL: "https://www.thebluealliance.com/api/v3/",
      DATA_ADDRESS: "data-statbotics.popcornpenguins.com",
      WITHOUT_PLAY: undefined,
      STARTER_REHEARSAL_TOKEN: undefined,
    };
    expect((await restart("rehearsal-token-for-tests", production)).status).toBe(404);
  });
});

describe("a host restart", () => {
  it("replaces an instance found gone at the next cycle, its right freed", async () => {
    await cycle();
    const a = (await grant().state()).watcher!.name;
    expect((await lease(a)).body.holder).toBe(1);
    // The container is gone without its monitor reporting (as when its host restarts).
    machines.of(a).running = false;
    advance(30_000);
    await cycle();
    const st = await grant().state();
    expect(st.watcher!.name).not.toBe(a);
    expect(st.lease.right).toBeNull();
    expect(Object.values(st.record).map((n) => n.kind)).toContain("instance-ended");
    expect((await lease(st.watcher!.name)).body.holder).toBe(2);
  });
});
