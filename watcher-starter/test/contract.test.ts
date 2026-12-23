// The starter's half of the contract with the watcher (backend/tests/data/watcher_grant_contract.json;
// the watcher's half is backend/tests/test_watcher_contract.py). What this shows that no test
// of one side can: the starter answers exactly the requests the watcher's client is held to
// send, and sends the container exactly the calls the watcher's server is held to answer, so
// a route, body, status or shape changed on either side alone fails a contained test.
import { env } from "cloudflare:test";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import contractJson from "../../backend/tests/data/watcher_grant_contract.json";
import { advance, at, cycle, event, FakePurge, FakeTba, fakeOutside, fresh, grant, Machines } from "./fakes";

type Exchange = { from?: string; advance_ms?: number; path: string; body: unknown; status: number; answer: unknown; cloudflare?: { files: string[] } };
type Call = { method: string; path: string; body: unknown; status: number };
const contract = contractJson as unknown as {
  watcher_instance: string;
  nightly_instance: string;
  container_env: Record<string, string>;
  watcher_to_grant: { start: string; events: { key: string; start_date: string; end_date: string }[]; exchanges: Exchange[] };
  nightly_to_grant: { start: string; exchanges: Exchange[] };
  grant_to_container: Call[];
  calendar: { key: string; at: string; events: { key: string; start_date: string; end_date: string }[]; body: unknown };
  starter_record: { key: string; cloudflare_answer: { status: number; body: unknown }; body: unknown };
};

let tba: FakeTba;
let purge: FakePurge;
let machines: Machines;

beforeEach(async () => {
  await fresh();
  tba = new FakeTba();
  purge = new FakePurge();
  machines = new Machines();
  fakeOutside(tba, purge);
  machines.install();
});
afterEach(() => vi.restoreAllMocks());

function setSeason(events: { key: string; start_date: string; end_date: string }[]): void {
  tba.set("events/2026", events.map((e) => event(e.key, e.start_date, e.end_date)));
  for (const e of events) for (const p of [`event/${e.key}/matches`, `event/${e.key}/teams/simple`]) tba.set(p, []);
}

describe("the contract with the watcher", () => {
  it("the watcher's requests to the grant are answered as written, and the container starts with the grant's settings", async () => {
    const c = contract.watcher_to_grant;
    setSeason(c.events);
    at(c.start);
    await cycle();
    const w = contract.watcher_instance;
    expect((await grant().state()).watcher!.name).toBe(w);
    expect(machines.of(w).spec!.env).toEqual({ ...machines.of(w).spec!.env, ...contract.container_env });
    for (const x of c.exchanges) {
      advance(x.advance_ms ?? 0);
      const before = purge.requests.length;
      expect(await machines.toStarter(w, x.path, x.body), `${x.path} ${JSON.stringify(x.body)}`).toEqual({ status: x.status, body: x.answer });
      if (x.cloudflare !== undefined) expect(purge.requests.slice(before).map((r) => ({ files: r.files }))).toEqual([x.cloudflare]);
    }

    // The source `starter`'s record, after a purge Cloudflare refused.
    const r = contract.starter_record;
    purge.answer = r.cloudflare_answer;
    expect((await machines.toStarter(w, "/purge", { urls: [`https://${env.DATA_ADDRESS}/manifest.bin`] })).status).toBe(502);
    await cycle();
    expect(await (await env.PRIVATE.get(r.key))!.json()).toEqual(r.body);
  });

  it("the nightly pass's requests are answered as written, and the grant's calls to the container are the ones written", async () => {
    const c = contract.nightly_to_grant;
    setSeason(contract.watcher_to_grant.events);
    at(c.start);
    await cycle();
    const w = contract.watcher_instance;
    const m = machines.of(w);
    for (const call of contract.grant_to_container) m.answers.set(call.path, call.status);
    advance(30_000); // 03:00 Pacific: the watcher freezes, the pass starts
    await cycle();
    const n = contract.nightly_instance;
    for (const x of c.exchanges) {
      const name = x.from === "nightly" ? n : w;
      expect(await machines.toStarter(name, x.path, x.body), `${x.from} ${x.path}`).toEqual({ status: x.status, body: x.answer });
    }
    advance(30_000);
    await cycle(); // the pass's changes reach the watcher
    // A deploy: the new release's instance answers ready, the old one is asked to stop.
    const release = { RELEASE_COMMIT: "b".repeat(40) };
    await cycle(release);
    const b = (await grant().state()).watcher!.name;
    machines.of(b).answers.set("/ready", 200);
    advance(30_000);
    await cycle(release);
    for (const call of contract.grant_to_container) {
      expect(m.calls, `${call.method} ${call.path}`).toContainEqual({ method: call.method, path: call.path, body: call.body });
    }
    expect(new Set(m.calls.map((x) => `${x.method} ${x.path}`))).toEqual(new Set(contract.grant_to_container.map((x) => `${x.method} ${x.path}`)));
  });

  it("the calendar is written in the shape written", async () => {
    const c = contract.calendar;
    setSeason(c.events);
    at(c.at);
    await cycle();
    expect(await (await env.PRIVATE.get(c.key))!.json()).toEqual(c.body);
  });
});
