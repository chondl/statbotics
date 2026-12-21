// The measured burst's script (scripts/burst-measure.ts) with a stand-in for the network:
// what it sends, at most 33 in flight, and what it prints.
import { describe, expect, it } from "vitest";
import { BURST_AGENT, MAX_IN_FLIGHT, OTHER_AGENT, plan, run, summary, type Io } from "../../scripts/burst-measure";

function seeded(): () => number {
  let s = 7;
  return () => ((s = (s * 16807) % 2147483647) - 1) / 2147483646;
}

describe("burst-measure", () => {
  it("plans bulk pages and lookups at once from one client, cached requests later from another", () => {
    const p = plan(8, 21, 4, seeded(), 5500);
    expect(p).toHaveLength(33);
    expect(p.filter((x) => x.kind === "bulk").every((x) => /limit=1000/.test(x.path) && x.delayMs === 0 && x.userAgent === BURST_AGENT)).toBe(true);
    expect(p.filter((x) => x.kind === "lookup")).toHaveLength(21);
    expect(p.filter((x) => x.kind === "cached").every((x) => x.delayMs === 5500 && x.userAgent === OTHER_AGENT)).toBe(true);
    expect(() => plan(20, 14, 0, seeded())).toThrow(`at most ${MAX_IN_FLIGHT}`);
  });

  it("asks each cached request once first, times every answer and prints each kind's figures", async () => {
    let t = 0;
    let inFlight = 0;
    let most = 0;
    const asked: string[] = [];
    const io: Io = {
      now: () => t,
      sleep: async (ms) => void (t += ms),
      random: seeded(),
      print: (line) => printed.push(line),
      fetch: async (url) => {
        asked.push(url);
        inFlight += 1;
        most = Math.max(most, inFlight);
        await Promise.resolve();
        inFlight -= 1;
        return new Response("[]", { headers: url.includes("/team/") ? {} : { "x-row-store-age-ms": "5", "x-row-store-idle-ms": "0" } });
      },
    };
    const printed: string[] = [];
    const measured = await run(io, "https://test.invalid", 2, 3, 2, 100);
    expect(asked.filter((u) => u.endsWith("/v3/team/254"))).toHaveLength(2);
    expect(measured).toHaveLength(7);
    expect(most).toBeLessThanOrEqual(MAX_IN_FLIGHT);
    expect(printed.filter((l) => l.startsWith("burst-measure: bulk n=2"))).toHaveLength(1);
    expect(printed.filter((l) => l.startsWith("burst-measure: cached n=2"))).toHaveLength(1);
    expect(printed.some((l) => l.includes("age_ms=5 idle_ms=0"))).toBe(true);
  });

  it("sends whole-table sorts at once and the lookups later, and counts the lookups answered before the last sort ended", async () => {
    const p = plan(0, 4, 0, seeded(), 5500, 2, 1500);
    const sorts = p.filter((x) => x.kind === "sort");
    expect(sorts).toHaveLength(2);
    for (const s of sorts) {
      expect(s.path).toMatch(/^\/v3\/matches\?metric=(key|time|red_score|blue_score|epa_win_prob)&ascending=(true|false)&limit=100&offset=\d+$/);
      expect(s.delayMs).toBe(0);
    }
    expect(p.filter((x) => x.kind === "lookup").every((x) => x.delayMs === 1500)).toBe(true);
    expect(() => plan(0, 30, 0, seeded(), 5500, 4)).toThrow(`at most ${MAX_IN_FLIGHT}`);

    // The fake row store answers a sort 20 s after it is asked and a lookup 200 ms after;
    // the lookups are sent 1.5 s into the burst.
    let t = 0;
    const waits: { until: number; resolve: () => void }[] = [];
    const sleep = (ms: number) => new Promise<void>((resolve) => waits.push({ until: t + ms, resolve }));
    const printed: string[] = [];
    const io: Io = {
      now: () => t,
      sleep,
      random: seeded(),
      print: (line) => printed.push(line),
      fetch: async (url) => {
        await sleep(url.includes("metric=") ? 20_000 : 200);
        return new Response("[]", { headers: { "x-row-store-age-ms": "9", "x-row-store-idle-ms": "0", "x-row-store-rows-read": "482398" } });
      },
    };
    let finished = false;
    const running = run(io, "https://test.invalid", 0, 3, 0, 5500, 1, 1500).then((m) => ((finished = true), m));
    // The clock moves to each wait's end in turn.
    while (!finished) {
      await new Promise((resolve) => setTimeout(resolve, 0));
      waits.sort((a, b) => a.until - b.until);
      const next = waits.shift();
      if (next === undefined) continue;
      t = next.until;
      next.resolve();
    }
    const measured = await running;
    expect(measured.filter((m) => m.kind === "lookup").map((m) => m.startMs + m.ms)).toEqual([1700, 1700, 1700]);
    expect(printed).toContain("burst-measure: lookups sent while a sort ran: 3 of 3; answered before the last sort ended: 3 of 3; their longest 200 ms");
    expect(printed.some((l) => l.includes(" sort ") && l.includes("rows_read=482398"))).toBe(true);
    expect(printed.some((l) => l.startsWith("burst-measure: sort n=1 median 20000 ms"))).toBe(true);
  });

  it("says nothing was measured when every lookup was sent after the sorts ended (a warm sort)", () => {
    const m = (kind: "sort" | "lookup", startMs: number, ms: number) => ({ kind, path: "/", delayMs: 0, userAgent: BURST_AGENT, startMs, ms, status: 200, bytes: 2, ageMs: null, idleMs: null, rowsRead: null });
    const lines = summary([m("sort", 0, 1200), m("lookup", 3000, 150), m("lookup", 3000, 160)]);
    expect(lines.at(-1)).toBe("burst-measure: every lookup was sent after the last sort ended (at 1200 ms): nothing measured; send them earlier (LOOKUPS_AT)");
    // A lookup sent while the sort ran, answered after it, is counted against it.
    expect(summary([m("sort", 0, 20_000), m("lookup", 3000, 17_500), m("lookup", 25_000, 100)]).at(-1)).toBe(
      "burst-measure: lookups sent while a sort ran: 1 of 2; answered before the last sort ended: 0 of 1; their longest 17500 ms",
    );
  });
});
