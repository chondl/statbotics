// The starter's half of the contract with the watcher (backend/tests/data/watcher_grant_contract.json;
// the watcher's half is backend/tests/test_watcher_contract.py). What this shows that no test
// of one side can: the starter answers exactly the requests the watcher's client is held to
// send, and sends the container exactly the calls the watcher's server is held to answer, so
// a route, body, status or shape changed on either side alone fails a contained test.
import { env, runInDurableObject } from "cloudflare:test";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import contractJson from "../../backend/tests/data/watcher_grant_contract.json";
import { freezeOf } from "../src/grant";
import worker from "../src/index";
import {
  advance,
  at,
  cycle,
  event,
  FakePurge,
  FakeTba,
  fakeOutside,
  fresh,
  fromInstance,
  grant,
  grantSettings,
  Machines,
  PRODUCTION,
  putRequests,
  request,
  seen,
} from "./fakes";

type Exchange = {
  from?: string;
  advance_ms?: number;
  path: string;
  body: unknown;
  status: number;
  answer: unknown;
  indexed?: boolean;
  live_paths?: string[];
  fixed_paths?: string[];
  cloudflare?: { files: string[] }[];
  cloudflare_sizes?: number[];
};

// A purge list by the contract's rule: manifest.bin, then each live copy, then each
// fixed-name file, at the data address (the watcher's `files.purge_urls`).
function purgeUrls(x: Exchange): string[] {
  const at = `https://${env.DATA_ADDRESS}`;
  return [
    ...(x.indexed ? [`${at}/manifest.bin`] : []),
    ...(x.live_paths ?? []).map((p) => `${at}/live/${p}.bin`),
    ...(x.fixed_paths ?? []).map((p) => `${at}/${p}.bin`),
  ];
}
type Call = { method: string; path: string; body: unknown; status: number; answer?: unknown };
const contract = contractJson as unknown as {
  watcher_instance: string;
  nightly_instance: string;
  container_env: Record<string, string>;
  watcher_to_grant: { start: string; events: { key: string; start_date: string; end_date: string }[]; exchanges: Exchange[] };
  nightly_to_grant: { start: string; exchanges: Exchange[] };
  grant_to_container: Call[];
  freeze: { asked: Call; refused: Call; none: Call };
  calendar: { key: string; at: string; events: { key: string; start_date: string; end_date: string }[]; body: unknown };
  starter_record: { key: string; cloudflare_answer: { status: number; body: unknown }; body: unknown };
  past_runs: {
    instance: string;
    live_seasons: number[];
    container_env: Record<string, string>;
    command: string[];
    run_to_grant: { from: string; path: string; body: Record<string, unknown>; status: number; answer: unknown }[];
    grant_to_container: Call[];
    report: { method: string; path: string; status: number; answer: { finished: { year: number; serial: number }[]; installing: { year: number; serial: number }[] } };
  };
  rehearsal_controls: {
    token: string;
    start: string;
    without_play: string;
    events: { key: string; start_date: string; end_date: string }[];
    exchanges: { action: string; at: string; auth: boolean; status: number; answer: unknown }[];
  };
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
      const isPurgeList = x.path === "/purge" && (x.indexed !== undefined || x.live_paths !== undefined);
      // The rule gives the written list wherever one is written.
      if (isPurgeList && x.body !== null) expect((x.body as { urls: string[] }).urls).toEqual(purgeUrls(x));
      const body = isPurgeList && x.body === null ? { urls: purgeUrls(x) } : x.body;
      expect(await machines.toStarter(w, x.path, body), `${x.path} ${JSON.stringify(body).slice(0, 200)}`).toEqual({ status: x.status, body: x.answer });
      const sent = purge.requests.slice(before);
      if (x.cloudflare !== undefined) expect(sent.map((r) => ({ files: r.files }))).toEqual(x.cloudflare);
      if (x.cloudflare_sizes !== undefined) {
        expect(sent.map((r) => r.files.length)).toEqual(x.cloudflare_sizes);
        expect(sent.flatMap((r) => r.files)).toEqual((body as { urls: string[] }).urls);
      }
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
    for (const call of contract.grant_to_container) {
      m.answers.set(call.path, call.status);
      if (call.answer !== undefined) m.bodies.set(`${call.method} ${call.path}`, call.answer);
    }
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

  it("the grant reads every state of a freeze the watcher answers", () => {
    const frozen = contract.grant_to_container.find((c) => c.method === "GET" && c.path === "/freeze")!;
    const read = [contract.freeze.none, contract.freeze.asked, frozen, contract.freeze.refused].map((c) =>
      freezeOf(JSON.stringify(c.answer)),
    );
    expect(read.map((x) => x?.state)).toEqual(["none", "asked", "frozen", "refused"]);
    expect(freezeOf(JSON.stringify({ night: "2026-03-21", state: "frozen" }))).toBeNull();
  });

  it("the conductor's controls on the rehearsal's starter are answered as written", async () => {
    const c = contract.rehearsal_controls;
    const settings = { WITHOUT_PLAY: c.without_play };
    setSeason(c.events);
    at(c.start);
    await cycle(settings);
    // The grant reads its own settings, as deployed with the stretch.
    await runInDurableObject(grant(), (g: unknown) => {
      (g as { env: Cloudflare.Env }).env = { ...env, ...settings };
    });
    const first = (await grant().state()).watcher!.name;
    machines.of(first).answers.set("/stop", 200);
    for (const x of c.exchanges) {
      at(x.at);
      if (x.action === "start") await machines.exit(first);
      const r = await worker.fetch(
        new Request(`https://starter.test/rehearsal/${x.action}`, {
          method: "POST",
          headers: x.auth ? { authorization: `Bearer ${c.token}` } : {},
        }),
        { ...env, ...settings },
      );
      expect({ status: r.status, body: await r.json() }, `${x.action} at ${x.at}`).toEqual({ status: x.status, body: x.answer });
    }
    await runInDurableObject(grant(), (g: unknown) => {
      (g as { env: Cloudflare.Env }).env = env;
    });
  });

  it("a production grant's past-season runs: started, answered and handed to the watcher as written", async () => {
    const c = contract.past_runs;
    await grantSettings(PRODUCTION);
    try {
      for (const y of c.live_seasons) tba.set(`events/${y}`, []);
      for (const y of c.live_seasons) await seen(tba, y);
      at("2026-06-10T18:00:00Z"); // a day without play, the trailing window open
      // The runs of the exchanges: 2025's, then 2019's rows-only fill, which runs a second time
      // after its first container ends without a result (serials 2 and 3). A run the grant
      // started asks through its container's intercept; an instance it never started is asked
      // for as the intercept would hand its request on.
      await putRequests([request({ year: 2025 }), request({ year: 2019, rows_only: true, by: "make row-store-fill" })]);
      await cycle(PRODUCTION);
      const first = machines.of(c.instance);
      expect(first.spec!.entrypoint).toEqual(c.command);
      expect(first.spec!.instance).toEqual(JSON.parse(PRODUCTION.NIGHTLY_INSTANCE_TYPE as string));
      expect(first.spec!.env).toEqual({ ...first.spec!.env, ...c.container_env });
      const [run2025, fromWatcher, liveSeason, run2019] = c.run_to_grant;
      const expected = (x: (typeof c.run_to_grant)[number]) => ({ status: x.status, body: x.answer });
      expect(await machines.toStarter(run2025.from, run2025.path, run2025.body)).toEqual(expected(run2025));
      for (const x of [fromWatcher, liveSeason]) expect(await fromInstance(x.from, x.path, x.body), x.from).toEqual(expected(x));
      await machines.exit(c.instance);
      advance(30_000);
      await cycle(PRODUCTION);
      await machines.exit("past-2019-2", false);
      advance(30_000);
      await cycle(PRODUCTION);
      expect(await machines.toStarter(run2019.from, run2019.path, run2019.body)).toEqual(expected(run2019));
      await machines.exit(run2019.from);

      // Handed to the watcher, which the grant starts on a day without play.
      advance(30_000);
      await cycle(PRODUCTION);
      const w = (await grant().state()).watcher!.name;
      machines.of(w).answers.set("/ready", 200);
      for (const call of c.grant_to_container) machines.of(w).answers.set(call.path, call.status);
      machines.of(w).answers.set(`${c.report.method} ${c.report.path}`, c.report.status);
      machines.of(w).bodies.set(`${c.report.method} ${c.report.path}`, c.report.answer);
      advance(30_000);
      await cycle(PRODUCTION);
      expect(machines.of(w).calls.filter((x) => x.path === "/past" && x.method === "POST")).toEqual(
        c.grant_to_container.map((call) => ({ method: call.method, path: call.path, body: call.body })),
      );
      // The watcher's report: the finished result let go, the one still installing kept.
      expect(machines.of(w).calls.filter((x) => x.method === c.report.method && x.path === c.report.path)).toHaveLength(1);
      const kept = (await grant().state()).past.results.map((x) => ({ year: x.result.year, serial: x.result.serial }));
      expect(kept).toEqual(c.report.answer.installing);
    } finally {
      await grantSettings(null);
    }
  });

  it("the calendar is written in the shape written", async () => {
    const c = contract.calendar;
    setSeason(c.events);
    at(c.at);
    await cycle();
    expect(await (await env.PRIVATE.get(c.key))!.json()).toEqual(c.body);
  });
});
