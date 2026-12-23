// The purge: only the fixed addresses (manifest.bin and the live copies) of the starter's own
// data address, in one request with the purge token; anything else refused whole; a refusal
// by Cloudflare is the failure `purge-failed` of the source `starter`.
import { env } from "cloudflare:test";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { refusal } from "../src/purge";
import { BadSetting, settingsOf } from "../src/settings";
import { at, cycle, DATA, event, FakePurge, FakeTba, fakeOutside, fresh, grant, Machines } from "./fakes";

const OWN = "data-matchday-statbotics.popcornpenguins.com";

describe("which addresses may be purged", () => {
  it("allows manifest.bin and the live copies of its own data address", () => {
    expect(refusal(`https://${OWN}/manifest.bin`, OWN)).toBeNull();
    expect(refusal(`https://${OWN}/live/event/2026casj.bin`, OWN)).toBeNull();
    expect(refusal(`https://${OWN}/live/home/live.bin`, OWN)).toBeNull();
  });

  it("refuses every other address", () => {
    const refused = [
      "https://data-statbotics.popcornpenguins.com/manifest.bin", // production's
      `http://${OWN}/manifest.bin`,
      `https://${OWN}:8443/manifest.bin`,
      `https://user@${OWN}/manifest.bin`,
      `https://${OWN}/manifest.bin?x=1`,
      `https://${OWN}/team/254.json`, // a versioned file: never purged
      `https://${OWN}/live/../team/254.bin`,
      `https://${OWN}/live/event/2026casj.json`,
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

  it("purges the fixed addresses written in one request with the purge token", async () => {
    const urls = [`${DATA}/manifest.bin`, `${DATA}/live/event/2026casj.bin`];
    const r = await machines.toStarter(name, "/purge", { urls });
    expect(r).toEqual({ status: 200, body: { purged: 2 } });
    expect(purge.requests).toEqual([{ auth: "Bearer purge-token-for-tests", files: urls }]);
  });

  it("refuses a list naming any other address whole, purging nothing", async () => {
    const r = await machines.toStarter(name, "/purge", { urls: [`${DATA}/manifest.bin`, `${DATA}/team/254.json`] });
    expect(r.status).toBe(403);
    expect(String(r.body.detail)).toContain("/team/254.json");
    const many = Array.from({ length: 101 }, (_, i) => `${DATA}/live/x${i}.bin`);
    expect((await machines.toStarter(name, "/purge", { urls: many })).status).toBe(400);
    expect((await machines.toStarter(name, "/purge", { urls: [] })).status).toBe(400);
    expect(purge.requests).toEqual([]);
  });

  it("records Cloudflare's refusal as purge-failed, cleared by the next purge that succeeds", async () => {
    purge.answer = { status: 403, body: { success: false, errors: [{ code: 10000, message: "Authentication error" }] } };
    const r = await machines.toStarter(name, "/purge", { urls: [`${DATA}/manifest.bin`] });
    expect(r.status).toBe(502);
    expect(String(r.body.detail)).toContain("Authentication error");
    const notes = Object.values((await grant().state()).record);
    expect(notes.map((n) => [n.kind, n.subject])).toEqual([["purge-failed", "purge"]]);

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
