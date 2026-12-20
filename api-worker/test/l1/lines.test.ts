// The API Worker's lines from phase 3 on (interfaces 16.7): summaries per family, size,
// address and `synthetic`; the passed-through paths in their own family; the three on the
// `slow` lines; and the `refused` lines. Read from a recording transport, as test/w3/ does.
import { createExecutionContext, waitOnExecutionContext } from "cloudflare:test";
import { beforeEach, describe, expect, it } from "vitest";
import * as lines from "../../src/lines";

const DSN = "https://0123abcd@o1.ingest.us.sentry.io/4500000000000002";
const RELEASE = "0123456789ab" + "c".repeat(28);
// Thu 2026-12-17 20:00:10 UTC: ten seconds into a five-minute interval.
const T0 = Date.UTC(2026, 11, 17, 20, 0, 10);
const INTERVAL_MS = lines.API_SUMMARY_S * 1000;
const DAY_MS = 86_400_000;

type Line = { body: string; attributes: Record<string, unknown> };

let clock = T0;
let bodies: string[] = [];

function sentLines(): Line[] {
  const out: Line[] = [];
  for (const body of bodies) {
    const parts = body.split("\n").filter((l) => l !== "");
    for (let i = 1; i + 1 < parts.length; i += 2) {
      const header = JSON.parse(parts[i]);
      if (header.type !== "log") continue;
      for (const item of JSON.parse(parts[i + 1]).items) {
        const attributes: Record<string, unknown> = {};
        for (const [k, v] of Object.entries(item.attributes as Record<string, { value: unknown }>)) attributes[k] = v.value;
        out.push({ body: item.body, attributes });
      }
    }
  }
  return out;
}

function ofEvent(name: string): Line[] {
  return sentLines().filter((l) => l.attributes.event === name);
}

async function flush(): Promise<void> {
  const ctx = createExecutionContext();
  lines.flush(ctx);
  await waitOnExecutionContext(ctx);
}

function request(over: Partial<lines.RequestFacts> = {}): void {
  lines.request({
    path: "/v3/team_year/254/2026",
    family: "team_year",
    status: 200,
    durationMs: 40,
    storeMs: 12,
    inForceMs: 0,
    client: null,
    cached: false,
    colo: "SJC",
    timing: null,
    queueMs: null,
    address: "primary",
    size: "ordinary",
    synthetic: false,
    ...over,
  });
}

beforeEach(() => {
  clock = T0;
  bodies = [];
  lines._setForTests({
    dsn: DSN,
    release: RELEASE,
    now: () => clock,
    post: async (_url, body) => {
      bodies.push(typeof body === "string" ? body : new TextDecoder().decode(body));
      return 200;
    },
  });
});

describe("the summary lines from phase 3", () => {
  it("one summary line per family, size, address and `synthetic` per isolate per interval", async () => {
    request({ family: "match", path: "/v3/matches?year=2026", durationMs: 80 });
    request({ family: "match", path: "/v3/matches?year=2026&limit=1000", size: "bulk", durationMs: 2500 });
    request({ family: "match", path: "/v3/matches?year=2026&limit=1000", size: "bulk", durationMs: 3000 });
    request({ family: "match", path: "/v3/matches?year=2026", address: "legacy", durationMs: 90 });
    request({ family: "match", path: "/v3/matches?year=2026", address: "test", durationMs: 70 });
    request({ family: "match", path: "/v3/matches?year=2026", synthetic: true, durationMs: 60 });
    request({ family: "match", path: "/v3/matches?year=2025", durationMs: 100 });
    clock = T0 + INTERVAL_MS;
    await flush();
    const summaries = ofEvent("summary");
    const keys = summaries.map((l) => [l.attributes.family, l.attributes.size, l.attributes.address, l.attributes.synthetic]);
    expect(keys).toHaveLength(5);
    expect(keys).toEqual(
      expect.arrayContaining([
        ["match", "ordinary", "primary", false],
        ["match", "bulk", "primary", false],
        ["match", "ordinary", "legacy", false],
        ["match", "ordinary", "test", false],
        ["match", "ordinary", "primary", true],
      ]),
    );
    const count = (size: string, address: string, synthetic: boolean) =>
      summaries.find((l) => l.attributes.size === size && l.attributes.address === address && l.attributes.synthetic === synthetic)!
        .attributes.count;
    expect(count("ordinary", "primary", false)).toBe(2);
    expect(count("bulk", "primary", false)).toBe(2);
    expect(count("ordinary", "primary", true)).toBe(1);
    // One isolate, one interval: every line carries the same id and interval.
    expect(new Set(summaries.map((l) => l.attributes.isolate)).size).toBe(1);
    expect(new Set(summaries.map((l) => l.attributes.interval_start))).toEqual(new Set(["2026-12-17T20:00:00Z"]));
    const bulk = summaries.find((l) => l.attributes.size === "bulk")!;
    expect(bulk.body).toBe("API latency: match (bulk, primary), 2 requests in 5 min, median 2.5 s, 90% 2.9 s, max 3.0 s (API Worker)");
    const synthetic = summaries.find((l) => l.attributes.synthetic === true)!;
    expect(synthetic.body).toContain("API latency: match (ordinary, primary, synthetic), 1 request in 5 min");
  });

  it("a passed-through path is counted in its own family `server_path`", async () => {
    request({ family: "other", path: "/info", durationMs: 300, storeMs: null });
    request({ family: "other", path: "/v3/data/failures?since=2026-12-17T00:00:00Z", status: 503, durationMs: 200, storeMs: null });
    request({ family: "other", path: "/v3/data/reset_all_years", status: 404, durationMs: 3, storeMs: null });
    request({ family: "other", path: "/information", status: 404, durationMs: 3, storeMs: null });
    clock = T0 + INTERVAL_MS;
    await flush();
    const summaries = ofEvent("summary");
    const byFamily = Object.fromEntries(summaries.map((l) => [l.attributes.family, l.attributes]));
    expect(Object.keys(byFamily).sort()).toEqual(["other", "server_path"]);
    expect(byFamily.server_path).toMatchObject({ count: 2, count_5xx: 1 });
    expect(byFamily.other).toMatchObject({ count: 2, count_4xx: 2 });
  });

  it("`slow` lines carry `size`, `address` and `synthetic`", async () => {
    request({ family: "match", path: "/v3/matches?limit=1000", size: "bulk", address: "legacy", synthetic: true, durationMs: 1200 });
    request({ family: "other", path: "/info", durationMs: 1500, storeMs: null });
    await flush();
    const slow = ofEvent("slow");
    expect(slow.map((l) => l.attributes)).toEqual([
      expect.objectContaining({ family: "match", size: "bulk", address: "legacy", synthetic: true }),
      expect.objectContaining({ family: "server_path", size: "ordinary", address: "primary", synthetic: false }),
    ]);
  });
});

describe("the refused lines", () => {
  it("a request answered 400, 404 or 422 writes one `refused` line per route family, status and set of query keys a day", async () => {
    request({ family: "team", path: "/v3/team/99999", status: 404 });
    request({ family: "team", path: "/v3/team/99998", status: 404 }); // the same family, status and keys
    request({ family: "teams", path: "/v3/teams?limit=1.0&offset=2", status: 422, address: "legacy" });
    request({ family: "teams", path: "/v3/teams?offset=5&limit=x&limit=y", status: 422 }); // the same keys, sorted
    request({ family: "teams", path: "/v3/teams?limit=1.0", status: 422 }); // another set of keys
    request({ family: "teams", path: "/v3/teams?limit=1.0", status: 400 }); // another status
    request({ family: "teams", path: "/v3/teams?limit=1.0", status: 500 }); // not a refusal
    request({ family: "teams", path: "/v3/teams?limit=1.0", status: 429 }); // not a refusal
    request({ family: "teams", path: "/v3/teams", status: 200 });
    await flush();
    const refused = ofEvent("refused").map((l) => l.attributes);
    expect(refused).toEqual([
      expect.objectContaining({ part: "api-worker", family: "team", status: 404, keys: "", path: "/v3/team/99999", address: "primary" }),
      expect.objectContaining({ family: "teams", status: 422, keys: "limit,offset", path: "/v3/teams?limit=1.0&offset=2", address: "legacy" }),
      expect.objectContaining({ family: "teams", status: 422, keys: "limit" }),
      expect.objectContaining({ family: "teams", status: 400, keys: "limit" }),
    ]);
    expect(ofEvent("refused")[1].body).toBe("Refused API request: teams 422, query keys limit,offset (legacy)");
    expect(ofEvent("refused")[0].body).toBe("Refused API request: team 404, no query keys (primary)");

    // The next UTC day, the same form is written again.
    clock = T0 + DAY_MS;
    request({ family: "team", path: "/v3/team/99999", status: 404 });
    await flush();
    expect(ofEvent("refused")).toHaveLength(5);
  });

  it("its path is cut to PATH_BYTES", async () => {
    const long = "/v3/teams?country=" + "é".repeat(150);
    request({ family: "teams", path: long, status: 422 });
    await flush();
    const [line] = ofEvent("refused");
    const path = line.attributes.path as string;
    expect(new TextEncoder().encode(path).length).toBeLessThanOrEqual(lines.PATH_BYTES);
    expect(long.startsWith(path)).toBe(true);
    expect(line.attributes.keys).toBe("country");
  });

  // Settled at the phase 3 join: the synthetic test asks hundreds of refused forms, which
  // must not use up the lines of the clients' own.
  it("a `refused` line carries `synthetic`, and the synthetic test's have their own 500 a day", async () => {
    for (let i = 0; i < 600; i++) request({ family: "teams", path: `/v3/teams?s${i}=1`, status: 422, synthetic: true });
    request({ family: "teams", path: "/v3/teams?s0=1", status: 422 });
    await flush();
    const refused = ofEvent("refused").map((l) => l.attributes);
    expect(refused.filter((a) => a.synthetic === true)).toHaveLength(lines.REFUSED_PER_DAY);
    expect(refused.filter((a) => a.synthetic === false)).toEqual([expect.objectContaining({ keys: "s0", synthetic: false })]);
    expect(ofEvent("refused").at(-1)!.body).toBe("Refused API request: teams 422, query keys s0 (primary)");
    expect(ofEvent("refused")[0].body).toBe("Refused API request: teams 422, query keys s0 (primary, synthetic)");
  });

  it("at most 500 `refused` lines a day per isolate", async () => {
    for (let i = 0; i < 600; i++) request({ family: "teams", path: `/v3/teams?k${i}=1`, status: 422 });
    await flush();
    expect(ofEvent("refused")).toHaveLength(lines.REFUSED_PER_DAY);
    expect(lines.REFUSED_PER_DAY).toBe(500);
    clock = T0 + DAY_MS;
    request({ family: "teams", path: "/v3/teams?k0=1", status: 422 });
    await flush();
    expect(ofEvent("refused")).toHaveLength(501);
  });
});
