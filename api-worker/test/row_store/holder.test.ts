// The row store's holder check (row_store/holder.ts), through the publish protocol to the
// row store in the local runtime: with ROW_STORE_HOLDER `required` a publish carries the
// write right's holder number and an older holder is refused 409; with `none` (production's
// value until the watcher's cutover) a body carrying `holder` is refused and every other
// publish opens as before.
import { env, runInDurableObject } from "cloudflare:test";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { RowStore, rowStore } from "../../src/row_store";
import type { Env } from "../../src/types";
import { BEGIN, call, reset } from "../w1/helpers";

vi.mock("../../src/lines", () => import("../w1/fake_lines"));

const open = async (body: unknown) => {
  const r = await call("POST", "/_row-store/main/publish", { body });
  return { status: r.status, body: (await r.json()) as Record<string, unknown> };
};

// The row store's own setting, as the Worker that holds it was deployed with.
async function holders(value: string): Promise<void> {
  await runInDurableObject(rowStore(env, "main"), (instance: RowStore) => {
    (instance as unknown as { env: Env }).env = { ...env, ROW_STORE_HOLDER: value };
  });
}

beforeEach(() => reset());
afterEach(() => holders(env.ROW_STORE_HOLDER));

describe("ROW_STORE_HOLDER required", () => {
  beforeEach(() => holders("required"));

  it("opens a publish for the highest holder seen or a higher one, and refuses an older one 409", async () => {
    expect((await open({ ...BEGIN, holder: 3 })).status).toBe(200);
    expect((await open({ ...BEGIN, holder: 3 })).status).toBe(200);
    expect((await open({ ...BEGIN, holder: 4 })).status).toBe(200);
    expect(await open({ ...BEGIN, holder: 3 })).toEqual({ status: 409, body: { detail: "holder 3 is older than 4", code: "holder-older" } });
  });

  it("refuses a publish carrying no holder number, or one that is not a whole number from 1", async () => {
    for (const holder of [undefined, 0, -1, 1.5, "4", null]) {
      const body = holder === undefined ? BEGIN : { ...BEGIN, holder };
      expect(await open(body), String(holder)).toEqual({ status: 400, body: { detail: "bad field: holder" } });
    }
  });

  it("an older holder's publish already open is ended by the newer holder's opening", async () => {
    const old = (await open({ ...BEGIN, holder: 1 })).body.publish as number;
    expect((await open({ ...BEGIN, holder: 2 })).status).toBe(200);
    const rows = await call("POST", `/_row-store/main/publish/${old}/rows`, { body: { table: "teams", upserts: [], deletes: [] } });
    expect(rows.status).toBe(409);
  });
});

describe("ROW_STORE_HOLDER none", () => {
  it("refuses a publish carrying a holder, and opens one without as before", async () => {
    expect(await open({ ...BEGIN, holder: 1 })).toEqual({
      status: 400,
      body: { detail: "bad field: holder (this row store takes no holder)" },
    });
    expect((await open(BEGIN)).status).toBe(200);
  });
});

describe("the setting", () => {
  it("is a fault of the deploy when neither required nor none", async () => {
    await holders("yes");
    // The row store raises naming the setting; the Worker answers it as its own fault.
    await expect(runInDurableObject(rowStore(env, "main"), (s: RowStore) => s.publishBegin(BEGIN))).rejects.toThrow("ROW_STORE_HOLDER");
    expect((await open(BEGIN)).status).toBe(500);
  });
});
