// The grant takes the request list (`watcher/requests.json`, the plan's interface 7) at each
// alarm: every entry into its own storage, then the list written back without them over the
// ETag it read, so an entry the rig adds meanwhile stays for the next alarm and none is taken
// twice. A list that breaks the contract is refused whole. The switch's resynchronisation
// starts a watcher on a day without play.
import { env, runInDurableObject } from "cloudflare:test";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { Grant } from "../src/grant";
import { at, cycle, FakePurge, FakeTba, fakeOutside, fresh, grant, Machines, putRequests, request, seen, storedRequests } from "./fakes";

let machines: Machines;

beforeEach(async () => {
  await fresh();
  const tba = new FakeTba();
  machines = new Machines();
  fakeOutside(tba, new FakePurge());
  machines.install();
  tba.set("events/2026", []);
  await seen(tba, 2026); // nothing changes at TBA: a watcher runs only for a request
  at("2026-06-10T18:00:00Z"); // a day without play
});
afterEach(() => vi.restoreAllMocks());

const RESYNC = request({ kind: "resync", by: "writer-switch" });
const PAST = request({ year: 2025 });

describe("the request list", () => {
  it("takes every entry into the grant's storage and writes the list back without them", async () => {
    await putRequests([RESYNC, PAST]);
    await cycle();
    expect(await storedRequests()).toEqual({ schema: 1, requests: [] });
    const st = await grant().state();
    expect(st.past.queue.map((q) => [q.id, q.year, q.close, q.rows_only])).toEqual([[PAST.id, 2025, false, false]]);
    // The switch's resynchronisation starts a watcher on a day without play.
    expect(st.pending.resync).toBe(true);
    expect(st.watcher).not.toBeNull();
  });

  it("leaves an entry added between its read and its write for the next alarm, and takes none twice", async () => {
    await putRequests([PAST]);
    const later = request({ year: 2019 });
    // The rig adds an entry while the grant holds the list it read: the grant's write over the
    // older ETag is refused, and the list keeps both.
    await runInDurableObject(grant(), (g: unknown) => {
      const real = env.PRIVATE;
      const racing = Object.create(real) as R2Bucket;
      let raced = false;
      racing.put = (async (key: string, value: string, options?: R2PutOptions) => {
        if (key === "watcher/requests.json" && !raced) {
          raced = true;
          await real.put(key, JSON.stringify({ schema: 1, requests: [PAST, later] }));
        }
        return real.put(key, value, options);
      }) as R2Bucket["put"];
      racing.get = real.get.bind(real) as R2Bucket["get"];
      (g as { env: Cloudflare.Env }).env = { ...env, PRIVATE: racing };
    });
    await cycle();
    expect(await storedRequests()).toEqual({ schema: 1, requests: [PAST, later] });
    expect((await grant().state()).past.queue.map((q) => q.id)).toEqual([PAST.id]);

    await runInDurableObject(grant(), (g: unknown) => {
      (g as { env: Cloudflare.Env }).env = env;
    });
    await cycle();
    expect(await storedRequests()).toEqual({ schema: 1, requests: [] });
    expect((await grant().state()).past.queue.map((q) => q.id)).toEqual([PAST.id, later.id]);
  });

  it("refuses a list that breaks the rules whole: nothing taken, the list left as it is, a failure of the source starter", async () => {
    const bad = { schema: 1, requests: [PAST, { ...RESYNC, year: 2026 }] };
    await env.PRIVATE.put("watcher/requests.json", JSON.stringify(bad));
    await cycle();
    let st = await grant().state();
    expect(st.past.queue).toEqual([]);
    expect(st.pending.resync).toBe(false);
    expect(await storedRequests()).toEqual(bad);
    expect(Object.values(st.record).map((n) => [n.kind, n.subject])).toEqual([["requests-refused", "watcher/requests.json"]]);
    expect(Object.values(st.record)[0].detail).toContain("a resync has no year");
    // A failure of the record, so the failure check fails while no request can be taken.
    const stored = await (await env.PRIVATE.get("failures/starter.json"))!.json<{ failures: { kind: string }[]; notes: unknown[] }>();
    expect(stored.failures.map((f) => f.kind)).toEqual(["requests-refused"]);

    // Put right, it is taken and the note clears.
    await putRequests([PAST]);
    await cycle();
    st = await grant().state();
    expect(st.past.queue.map((q) => q.id)).toEqual([PAST.id]);
    expect(st.record).toEqual({});
  });

  it("writes nothing while there is no list or the list is empty", async () => {
    await cycle();
    expect(await env.PRIVATE.head("watcher/requests.json")).toBeNull();
    await putRequests([]);
    const before = (await env.PRIVATE.head("watcher/requests.json"))!.etag;
    await cycle();
    expect((await env.PRIVATE.head("watcher/requests.json"))!.etag).toBe(before);
    await runInDurableObject(grant(), async (g: Grant) => {
      expect((await g.state()).past.queue).toEqual([]);
    });
  });
});
