// A list page in the row store lets the requests queued behind it go first (the burst
// findings, docs/superpowers/plans/2026-12-17-server-on-cloudflare-burst-findings.md, fault
// C): a read of more than LOOKUP_ROWS rows yields to the object's queue once before it runs,
// so a one-row lookup that arrived behind N such pages is answered after none of them.
// And the row store counts the rows each read touched, which its clock cannot time.
import { env } from "cloudflare:test";
import { beforeAll, describe, expect, it, vi } from "vitest";
import { LOOKUP_ROWS, rowStore, storeClock } from "../../src/row_store";
import { load, reset, row } from "../w1/helpers";

vi.mock("../../src/lines", () => import("../w1/fake_lines"));

const PAGES = 6;
const page = (n: number, limit = 1000) => ({ route: "matches", params: { path: [], query: `year=2026&limit=${limit}&offset=${n * 200}` } });
const lookup = { route: "match", params: { path: ["2026m00007"], query: "" } };

describe("the row store's queue under a burst", () => {
  beforeAll(async () => {
    await reset("main");
    const matches = [];
    for (let i = 0; i < 1200; i++) {
      const k = `2026m${String(i).padStart(5, "0")}`;
      matches.push(row("matches", k, `2026\t${k}`, { year: 2026, red_1: i % 300 }, JSON.stringify({ k })));
    }
    await load({ matches });
  });

  it(`a lookup behind ${PAGES} list pages is answered before any of them`, async () => {
    const stub = rowStore(env, "main");
    const order: string[] = [];
    const sent = [];
    for (let i = 0; i < PAGES; i++) sent.push(stub.read(page(i)).then(() => order.push(`page${i}`)));
    sent.push(stub.read(lookup).then(() => order.push("lookup")));
    await Promise.all(sent);
    expect(order[0]).toBe("lookup");
    // The pages keep the order they came in.
    expect(order.slice(1)).toEqual([...Array(PAGES).keys()].map((i) => `page${i}`));
  });

  it(`a list of at most ${LOOKUP_ROWS} rows does not yield`, async () => {
    const stub = rowStore(env, "main");
    const order: string[] = [];
    await Promise.all([
      stub.read(page(0, LOOKUP_ROWS)).then(() => order.push("short list")),
      stub.read(lookup).then(() => order.push("lookup")),
    ]);
    expect(order).toEqual(["short list", "lookup"]);
  });

  it("list pages sent together each count the pages that ended ahead of them and their rows", async () => {
    // Every page yields before it runs, so all arrive before any ends; the n-th to end
    // waited behind n - 1 pages' work. The clock held at a reading no other case used.
    const stub = rowStore(env, "main");
    const held = storeClock.now;
    try {
      storeClock.now = () => 7_000;
      const answers = await Promise.all([...Array(PAGES).keys()].map((i) => stub.read(page(i))));
      const timings = answers.map((a) => a.timing).sort((a, b) => a.run_reads_before - b.run_reads_before);
      expect(timings.map((t) => t.run_reads_before)).toEqual([...Array(PAGES).keys()]);
      let ahead = 0;
      for (const t of timings) {
        expect(t.run_rows_before).toBe(ahead);
        ahead += t.rows_read;
      }
    } finally {
      storeClock.now = held;
    }
  });

  it("each read says how many rows it touched", async () => {
    const stub = rowStore(env, "main");
    const one = await stub.read(lookup);
    const list = await stub.read(page(0));
    expect(one.timing.rows_read).toBeGreaterThanOrEqual(1);
    expect(list.timing.rows_read).toBeGreaterThanOrEqual(1000);
    expect(one.timing).not.toHaveProperty("query_ms");
  });
});
