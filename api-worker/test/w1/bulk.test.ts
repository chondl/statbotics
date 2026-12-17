// Thirty-three bulk pages at once at one isolate (the plan's review focus 3): each is
// answered whole and none fails.
import { beforeAll, describe, expect, it, vi } from "vitest";
import { get, load, reset, row } from "./helpers";

vi.mock("../../src/lines", () => import("./fake_lines"));

const ROWS = 1000;
const BODY_BYTES = 6000;
// About 200 MB of answers pass through one thread: no bound on its time, so a busy
// machine slows the test and never fails it.
const NO_TIME_BOUND = 600_000;

describe("bulk pages", () => {
  beforeAll(async () => {
    await reset("main");
    const pad = "x".repeat(BODY_BYTES - 40);
    const matches = Array.from({ length: ROWS }, (_, i) => {
      const k = `2026bulk_qm${String(i).padStart(4, "0")}`;
      return row("matches", k, `2026\t${k}`, { key: k, year: 2026, event: "2026bulk" }, JSON.stringify({ k, pad }));
    });
    await load({ matches });
  }, NO_TIME_BOUND);

  it("33 bulk pages of 1,000 rows of 6 KB answered at once are each whole and none fails", async () => {
    const pages = await Promise.all(Array.from({ length: 33 }, (_, i) => get(`/v3/matches?year=2026&limit=1000&page=${i}`)));
    for (const [i, page] of pages.entries()) {
      expect([i, page.status]).toEqual([i, 200]);
      const rows = JSON.parse(page.body) as { k: string }[];
      expect([i, rows.length, rows[0].k, rows[ROWS - 1].k]).toEqual([i, ROWS, "2026bulk_qm0000", "2026bulk_qm0999"]);
      expect(page.body.length).toBeGreaterThan(ROWS * (BODY_BYTES - 100));
    }
  }, NO_TIME_BOUND);
});
