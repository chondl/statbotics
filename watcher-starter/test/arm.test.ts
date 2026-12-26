// The grant armed at deploy (backend/tests/data/watcher_production_contract.json,
// `resources.starter.arm`): the deploy asks POST /arm with the bearer token derived from the
// starter's name and the deploy token, and the grant's alarm is set at once, so its first cycle
// does not wait for the Worker's cron. What this shows that no faster test can: the Worker's own
// fetch handler over the real grant object in Cloudflare's local runtime.
import { env, runInDurableObject } from "cloudflare:test";
import { beforeEach, describe, expect, it } from "vitest";
import contractJson from "../../backend/tests/data/watcher_production_contract.json";
import worker, { armToken } from "../src/index";
import { fresh, grant, PRODUCTION } from "./fakes";

type Vector = { starter: string; deploy_token: string; bearer: string };
const arm = (contractJson as unknown as { resources: { starter: { arm: { path: string; vectors: Vector[] } } } }).resources.starter.arm;

const ask = (host: string, headers: Record<string, string>, method = "POST", settings: Partial<Cloudflare.Env> = {}) =>
  worker.fetch(new Request(`https://${host}${arm.path}`, { method, headers }), { ...env, ...settings });

async function alarmAt(): Promise<number | null> {
  return runInDurableObject(grant(), async (_g: unknown, state: DurableObjectState) => state.storage.getAlarm());
}

const HOST = "statbotics-watcher.sub.workers.dev";

beforeEach(async () => {
  await fresh();
});

describe("the grant armed at deploy", () => {
  it("derives the bearer token from the starter's name and the deploy token as the rig does", async () => {
    for (const v of arm.vectors) expect(await armToken(v.deploy_token, v.starter)).toBe(v.bearer);
  });

  it("sets the alarm at once when none is set, and leaves one already set", async () => {
    await runInDurableObject(grant(), async (_g: unknown, state: DurableObjectState) => state.storage.deleteAlarm());
    expect(await alarmAt()).toBeNull();
    const bearer = { authorization: `Bearer ${await armToken(env.PURGE_TOKEN, "statbotics-watcher")}` };
    const before = Date.now();
    const r = await ask(HOST, bearer);
    expect(r.status).toBe(200);
    expect(await r.json()).toEqual({ armed: true });
    const set = await alarmAt();
    expect(set).not.toBeNull();
    expect(set!).toBeGreaterThanOrEqual(before - 1000);
    expect(set!).toBeLessThanOrEqual(Date.now() + 1000);
    const again = await ask(HOST, bearer);
    expect(await again.json()).toEqual({ armed: false });
    expect(await alarmAt()).toBe(set);
  });

  it("is answered on a production starter too, and refused without its own bearer token", async () => {
    const own = `Bearer ${await armToken(env.PURGE_TOKEN, "statbotics-watcher")}`;
    expect((await ask(HOST, {}, "POST", PRODUCTION)).status).toBe(401);
    expect((await ask(HOST, { authorization: `Bearer ${env.PURGE_TOKEN}` }, "POST", PRODUCTION)).status).toBe(401);
    expect((await ask(HOST, { authorization: own }, "GET", PRODUCTION)).status).toBe(404);
    expect((await ask(HOST, { authorization: own }, "POST", PRODUCTION)).status).toBe(200);
  });

  it("the rehearsal's starter and production's do not take each other's token", async () => {
    const rehearsal = `Bearer ${await armToken(env.PURGE_TOKEN, "statbotics-watcher-matchday")}`;
    const production = `Bearer ${await armToken(env.PURGE_TOKEN, "statbotics-watcher")}`;
    expect((await ask(HOST, { authorization: rehearsal }, "POST", PRODUCTION)).status).toBe(401);
    expect((await ask("statbotics-watcher-matchday.sub.workers.dev", { authorization: production })).status).toBe(401);
    expect((await ask("statbotics-watcher-matchday.sub.workers.dev", { authorization: rehearsal })).status).toBe(200);
  });
});
