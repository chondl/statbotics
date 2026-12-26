// The purge: only the fixed addresses of the starter's own data address (manifest.bin, the
// live copies and the fixed-name files, each read by pages at its own address with an edge
// copy of 60 s), sent to Cloudflare in requests of at most 100 with the purge token; any
// other address refuses the list whole; a refused list and a refusal by Cloudflare are both
// the failure `purge-failed` of the source `starter`.
import { env } from "cloudflare:test";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import contractJson from "../../backend/tests/data/watcher_grant_contract.json";
import { MOST_URLS, refusal } from "../src/purge";
import { BadSetting, settingsOf } from "../src/settings";
import { at, cycle, DATA, event, FakePurge, FakeTba, fakeOutside, fresh, grant, Machines } from "./fakes";

const OWN = "data-matchday-statbotics.popcornpenguins.com";

describe("which addresses may be purged", () => {
  it("allows manifest.bin, the live copies and the fixed-name files of its own data address", () => {
    for (const path of [
      "manifest.bin",
      "live/event/2026casj.bin",
      "live/home/live.bin",
      // The current season's top-100 file and its season parts, live copies whose names carry
      // `=` (site_store.desired_live_copies): refused, they failed the rehearsal's purges whole
      // as purge-failed (seen Sat 2026-12-26).
      "live/team_years/2026.limit=100.metric=epa.bin",
      "live/team_years/2026.part=0.bin",
      "home/live.bin",
      "home/listing.bin",
      "records/2026/holders.bin",
      "records/all/epa.bin",
      "team_to_events/2026.bin",
      "event_places/2026.bin",
    ]) {
      expect(refusal(`https://${OWN}/${path}`, OWN), path).toBeNull();
    }
  });

  it("allows every shape of key the watcher's purge lists can name (the contract's purge_paths)", () => {
    const shapes = (contractJson as unknown as { purge_paths: { paths: string[] } }).purge_paths.paths;
    expect(shapes.length).toBeGreaterThan(30);
    for (const path of shapes) expect(refusal(`https://${OWN}/${path}`, OWN), path).toBeNull();
  });

  it("refuses every other address", () => {
    const refused = [
      "https://data-statbotics.popcornpenguins.com/manifest.bin", // production's
      `http://${OWN}/manifest.bin`,
      `https://${OWN}:8443/manifest.bin`,
      `https://user@${OWN}/manifest.bin`,
      `https://${OWN}/manifest.bin?x=1`,
      `https://${OWN}/team/254.json`, // a versioned file: never purged
      `https://${OWN}/team/254.bin`,
      `https://${OWN}/live/../team/254.bin`,
      `https://${OWN}/home/../team/254.bin`,
      `https://${OWN}/live/event/2026casj.json`,
      `https://${OWN}/team_to_events/2026/x.bin`,
      `https://${OWN}/event_places/all.bin`,
      `https://${OWN}/`,
      `https://${OWN}.evil.test/manifest.bin`,
      "manifest.bin",
      42,
    ];
    for (const url of refused) expect(refusal(url, OWN), String(url)).not.toBeNull();
  });

  it("a rehearsal starter is refused production's data address", () => {
    expect(() => settingsOf({ ...env, DATA_ADDRESS: "data-statbotics.popcornpenguins.com" })).toThrow(BadSetting);
    expect(() => settingsOf({ ...env, DATA_ADDRESS: "example.com" })).toThrow(BadSetting);
  });
});

describe("the purge through the grant", () => {
  let purge: FakePurge;
  let machines: Machines;
  let name: string;

  beforeEach(async () => {
    await fresh();
    const tba = new FakeTba();
    purge = new FakePurge();
    machines = new Machines();
    fakeOutside(tba, purge);
    machines.install();
    tba.set("events/2026", [event("2026casj", "2026-03-20", "2026-03-22")]);
    at("2026-03-21T18:00:00Z");
    await cycle(); // a watch day: the watcher starts
    name = (await grant().state()).watcher!.name;
  });
  afterEach(() => vi.restoreAllMocks());

  const notes = async () => Object.values((await grant().state()).record).map((n) => [n.kind, n.subject]);

  it("purges the fixed addresses written in one request with the purge token", async () => {
    const urls = [`${DATA}/manifest.bin`, `${DATA}/live/event/2026casj.bin`, `${DATA}/home/live.bin`, `${DATA}/records/2026/holders.bin`];
    const r = await machines.toStarter(name, "/purge", { urls });
    expect(r).toEqual({ status: 200, body: { purged: 4 } });
    expect(purge.requests).toEqual([{ auth: "Bearer purge-token-for-tests", files: urls }]);
  });

  it("sends a list of more than 100 addresses in requests of at most 100, in order", async () => {
    const urls = [`${DATA}/manifest.bin`, ...Array.from({ length: 249 }, (_, i) => `${DATA}/live/event/2026e${i}.bin`)];
    const r = await machines.toStarter(name, "/purge", { urls });
    expect(r).toEqual({ status: 200, body: { purged: 250 } });
    expect(purge.requests.map((q) => q.files.length)).toEqual([MOST_URLS, MOST_URLS, 50]);
    expect(purge.requests.flatMap((q) => q.files)).toEqual(urls);
  });

  it("refuses a list naming any other address whole, purging nothing, as the failure purge-failed", async () => {
    const r = await machines.toStarter(name, "/purge", { urls: [`${DATA}/manifest.bin`, `${DATA}/team/254.json`] });
    expect(r.status).toBe(403);
    expect(String(r.body.detail)).toContain("/team/254.json");
    expect((await machines.toStarter(name, "/purge", { urls: [] })).status).toBe(400);
    expect(purge.requests).toEqual([]);
    expect(await notes()).toEqual([["purge-failed", "purge"]]);
    await cycle();
    const rec = (await (await env.PRIVATE.get("failures/starter.json"))!.json()) as { failures: { kind: string; detail: string }[] };
    expect(rec.failures.map((n) => n.kind)).toEqual(["purge-failed"]);
  });

  it("records Cloudflare's refusal as purge-failed, cleared by the next purge that succeeds", async () => {
    purge.answer = { status: 403, body: { success: false, errors: [{ code: 10000, message: "Authentication error" }] } };
    const r = await machines.toStarter(name, "/purge", { urls: [`${DATA}/manifest.bin`] });
    expect(r.status).toBe(502);
    expect(String(r.body.detail)).toContain("Authentication error");
    expect(await notes()).toEqual([["purge-failed", "purge"]]);

    // The source `starter`'s record carries the failure for the failure check.
    await cycle();
    const rec = (await (await env.PRIVATE.get("failures/starter.json"))!.json()) as { failures: { kind: string }[] };
    expect(rec.failures.map((n) => n.kind)).toEqual(["purge-failed"]);

    purge.answer = { status: 200, body: { success: true, errors: [] } };
    expect((await machines.toStarter(name, "/purge", { urls: [`${DATA}/manifest.bin`] })).status).toBe(200);
    expect((await grant().state()).record).toEqual({});
    await cycle();
    expect(((await (await env.PRIVATE.get("failures/starter.json"))!.json()) as { failures: unknown[] }).failures).toEqual([]);
  });
});
