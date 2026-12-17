// The publish probe (interfaces 7.6): at each batch, a lookup and a bulk page timed
// against the same row store.
import { beforeEach, describe, expect, it, vi } from "vitest";
import { PROBE_LOOKUP, PROBE_PAGE } from "../../src/queries";
import type { Env, ReadRequest } from "../../src/types";
import * as lines from "./fake_lines";
import { FIXTURE } from "./fixture";
import { BEGIN, call, load, reset, row } from "./helpers";
import { recording } from "./probes";

vi.mock("../../src/lines", () => import("./fake_lines"));

const year = (k: string) => row("year", k, `${k}\t${k}`, { year: Number(k), cols: "{}" }, `{"k":"${k}"}`);
const teamYear = (k: string) => row("team_years", k, `2026\t${k}`, { year: 2026, team: Number(k.split("_")[0]) }, `{"k":"${k}"}`);

async function batch(store: string, binding: Env["ROW_STORE"], probe: string, body: unknown): Promise<{ n: number; status: number; answer: unknown }> {
  const opened = (await (await call("POST", `/_row-store/${store}/publish`, { body: BEGIN })).json()) as { publish: number };
  lines.clearLines();
  const r = await call("POST", `/_row-store/${store}/publish/${opened.publish}/rows`, {
    body,
    env: { ROW_STORE: binding, PUBLISH_PROBE: probe },
  });
  return { n: opened.publish, status: r.status, answer: await r.json() };
}

describe("the publish probe", () => {
  beforeEach(async () => {
    await reset("main");
    await reset("replay");
    await load(FIXTURE, "main");
    await load(FIXTURE, "replay");
  });

  it("each batch starts one lookup and one bulk page against the same row store, bypassing the cache, and one `publish-probe` fact is handed to `lines.publishProbe`", async () => {
    const { binding, calls } = recording();
    const got = await batch("replay", binding, "1", { table: "year", upserts: [year("2024"), year("2023")], deletes: ["2019"] });
    expect([got.status, got.answer]).toMatchObject([200, { upserted: 2, deleted: 1 }]);
    const reads = calls.filter((c) => c.method === "read");
    expect(reads.map((c) => [c.store, c.req])).toEqual([
      ["replay", { route: PROBE_LOOKUP, params: {} }],
      ["replay", { route: PROBE_PAGE, params: {} }],
    ]);
    // Never the cache: no publish number read, no request line for the probe reads.
    expect(calls.filter((c) => c.method === "inForce")).toEqual([]);
    expect(calls.map((c) => c.store)).toEqual(["replay", "replay", "replay"]);
    expect(lines.publishProbe).toHaveBeenCalledTimes(1);
    const fact = lines.publishProbe.mock.calls[0][0];
    expect(fact).toMatchObject({ store: "replay", publish: got.n, table: "year", batchRows: 3, probeFailed: null, colo: "none" });
    for (const name of ["writeMs", "lookupMs", "pageMs", "lookupStoreMs", "pageStoreMs"]) {
      expect([name, typeof fact[name], fact[name] >= 0]).toEqual([name, "number", true]);
    }
    // A batch of team years looks up its own first row.
    const { binding: b2, calls: c2 } = recording();
    await batch("main", b2, "1", { table: "team_years", upserts: [teamYear("971_2026"), teamYear("972_2026")], deletes: [] });
    expect(c2.filter((c) => c.method === "read").map((c) => c.req?.params)).toEqual([{ k: "971_2026" }, {}]);
  });

  it("a probe read that fails does not change the batch's answer and sets `probe_failed`", async () => {
    const body = { table: "year", upserts: [year("2024")], deletes: [] };
    for (const [fails, expected] of [
      [(r: ReadRequest) => r.route === PROBE_LOOKUP, "lookup"],
      [(r: ReadRequest) => r.route === PROBE_PAGE, "page"],
      [() => true, "both"],
    ] as const) {
      const { binding } = recording(fails);
      const got = await batch("main", binding, "1", body);
      expect([expected, got.status, got.answer]).toMatchObject([expected, 200, { upserted: 1, deleted: 0 }]);
      expect(lines.publishProbe).toHaveBeenCalledTimes(1);
      expect(lines.publishProbe.mock.calls[0][0]).toMatchObject({ probeFailed: expected });
      expect(lines.error).not.toHaveBeenCalled();
    }
  });

  it("with `PUBLISH_PROBE` 0 there is no probe", async () => {
    const { binding, calls } = recording();
    const got = await batch("main", binding, "0", { table: "year", upserts: [year("2024")], deletes: [] });
    expect(got.status).toBe(200);
    expect(calls.map((c) => c.method)).toEqual(["publishRows"]);
    expect(lines.publishProbe).not.toHaveBeenCalled();
    // A setting that is neither 0 nor 1 is a fault of the deploy, never a quiet choice.
    const odd = await batch("main", binding, "yes", { table: "year", upserts: [year("2024")], deletes: [] });
    expect(odd.status).toBe(500);
    expect(String(lines.error.mock.calls[0][0])).toContain("PUBLISH_PROBE");
  });
});
