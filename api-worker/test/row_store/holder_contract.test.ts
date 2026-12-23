// The row store's half of the holder contract with the watcher
// (backend/tests/data/row_store_holder_contract.json; the watcher's half is
// backend/tests/test_watcher_contract.py). What this shows that no test of one side can: the
// row store answers exactly the publish openings the watcher's client is held to send, with
// the refusal the watcher reads as its write right lost, so a field or wording changed on
// either side alone fails a contained test.
import { env, runInDurableObject } from "cloudflare:test";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import contractJson from "../../../backend/tests/data/row_store_holder_contract.json";
import { RowStore, rowStore } from "../../src/row_store";
import type { Env } from "../../src/types";
import { BEGIN, call, reset } from "../w1/helpers";

vi.mock("../../src/lines", () => import("../w1/fake_lines"));

type Opening = { mode: string; body: Record<string, unknown>; status: number; answer?: unknown };
const contract = contractJson as unknown as { openings: Opening[] };

async function holders(value: string): Promise<void> {
  await runInDurableObject(rowStore(env, "main"), (instance: RowStore) => {
    (instance as unknown as { env: Env }).env = { ...env, ROW_STORE_HOLDER: value };
  });
}

beforeEach(() => reset());
afterEach(() => holders(env.ROW_STORE_HOLDER));

describe("the holder contract with the watcher", () => {
  it("answers each opening as written", async () => {
    for (const o of contract.openings) {
      await holders(o.mode);
      const r = await call("POST", "/_row-store/main/publish", { body: { ...o.body, schema: o.body.schema ?? BEGIN.schema } });
      expect(r.status, JSON.stringify(o.body)).toBe(o.status);
      if (o.answer !== undefined) expect(await r.json()).toEqual(o.answer);
    }
  });
});
