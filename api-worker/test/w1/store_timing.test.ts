// The row store's account of each read (interfaces 7.2): the rows the query read (its clock
// cannot time a query), the object's age and the time since the request before.
import { env } from "cloudflare:test";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { SORT_VALUES } from "../../src/queries";
import { storeClock, type RowStore } from "../../src/row_store";
import * as lines from "./fake_lines";
import { FIXTURE } from "./fixture";
import { get, load, reset } from "./helpers";

vi.mock("../../src/lines", () => import("./fake_lines"));

describe("the row store's account of a read", () => {
  beforeEach(async () => {
    await reset("main");
    await load(FIXTURE);
    lines.clearLines();
  });

  it("every answer from the row store carries the rows it read, the object's age and its idle time; the first after a start says so", async () => {
    // An object just started: its first request has no idle time and says it is first.
    const fresh = env.ROW_STORE.get(env.ROW_STORE.idFromName(`started-${Date.now()}`)) as unknown as DurableObjectStub<RowStore>;
    // A read that needs no publish committed: the sort values of one key.
    const read = { route: SORT_VALUES, params: { table: "team_years", metric: "epa", keys: ["254_2026"] } };
    const first = await fresh.read(read);
    expect(first.timing).toMatchObject({ idle_ms: null, first: true });
    expect(first.timing.rows_read).toBeGreaterThanOrEqual(0);
    expect(first.timing.instance_age_ms).toBeGreaterThanOrEqual(0);
    const second = await fresh.read(read);
    expect(second.timing.first).toBe(false);
    expect(second.timing.idle_ms).toBeGreaterThanOrEqual(0);
    expect(second.timing.instance_age_ms).toBeGreaterThanOrEqual(first.timing.instance_age_ms);

    // Through the Worker: the answer's headers and its request line carry the account.
    for (const path of ["/v3/team/254", "/v3/teams?limit=2", "/v3/team/1", "/v3/teams?limit=0"]) {
      const r = await get(path);
      for (const name of ["x-row-store-rows-read", "x-row-store-age-ms", "x-row-store-idle-ms"]) {
        expect([path, name, /^[0-9.]+$/.test(String(r.response.headers.get(name)))]).toEqual([path, name, true]);
      }
      const line = lines.request.mock.calls.at(-1)?.[0];
      expect(line).toMatchObject({ path, cached: false, timing: { first: false } });
      expect(line.storeMs).toBeGreaterThanOrEqual(0);
      expect(line.timing.rows_read).toBeGreaterThanOrEqual(0);
    }
  });

  it("a read counts the reads of its run that ended ahead of it and their rows; a new clock reading starts a new run", async () => {
    // The object's clock, held still as it is while the object runs, then moved.
    const store = env.ROW_STORE.get(env.ROW_STORE.idFromName(`runs-${Date.now()}`)) as unknown as DurableObjectStub<RowStore>;
    const read = { route: SORT_VALUES, params: { table: "team_years", metric: "epa", keys: ["254_2026"] } };
    const held = storeClock.now;
    try {
      storeClock.now = () => 1_000;
      const a = await store.read(read);
      const b = await store.read(read);
      const c = await store.read(read);
      expect([a.timing.run_reads_before, b.timing.run_reads_before, c.timing.run_reads_before]).toEqual([0, 1, 2]);
      expect(b.timing.run_rows_before).toBe(a.timing.rows_read);
      expect(c.timing.run_rows_before).toBe(a.timing.rows_read + b.timing.rows_read);
      storeClock.now = () => 1_001;
      const d = await store.read(read);
      expect(d.timing).toMatchObject({ run_reads_before: 0, run_rows_before: 0 });
    } finally {
      storeClock.now = held;
    }
  });
});
