// The API Worker's log lines and errors (interfaces, section 8), read from a recording
// transport: every envelope the Sentry SDK would have sent, as its serialized bytes.
import { createExecutionContext, env, waitOnExecutionContext } from "cloudflare:test";
import { beforeEach, describe, expect, it, vi } from "vitest";
import * as lines from "../../src/lines";

const DSN = "https://0123abcd@o1.ingest.us.sentry.io/4500000000000002";
const RELEASE = "0123456789ab" + "c".repeat(28);
// Wed 2026-12-16 20:00:10 UTC: ten seconds into a five-minute interval.
const T0 = Date.UTC(2026, 11, 16, 20, 0, 10);
const INTERVAL_MS = lines.API_SUMMARY_S * 1000;
// The server's bucket names (backend/src/failures/api_lines.py, BUCKETS).
const SERVER_BUCKETS = ["b_0_05", "b_0_1", "b_0_25", "b_0_5", "b_1", "b_2", "b_5", "b_10", "b_30", "b_60", "b_300", "b_inf"];

type Line = { body: string; level: string; attributes: Record<string, unknown> };
type ErrorEvent = Record<string, any>;

let clock = T0;
let bodies: string[] = [];
let answer: () => Promise<number> = async () => 200;

function decode(body: string | Uint8Array): string {
  return typeof body === "string" ? body : new TextDecoder().decode(body);
}

// Each envelope is lines of JSON: its header, then a header and a payload per item.
function items(): { header: Record<string, any>; payload: any }[] {
  const out: { header: Record<string, any>; payload: any }[] = [];
  for (const body of bodies) {
    const parts = body.split("\n").filter((l) => l !== "");
    for (let i = 1; i + 1 < parts.length; i += 2) {
      out.push({ header: JSON.parse(parts[i]), payload: JSON.parse(parts[i + 1]) });
    }
  }
  return out;
}

function sentLines(): Line[] {
  const out: Line[] = [];
  for (const { header, payload } of items()) {
    if (header.type !== "log") continue;
    for (const item of payload.items) {
      const attributes: Record<string, unknown> = {};
      for (const [k, v] of Object.entries(item.attributes as Record<string, { value: unknown }>)) {
        attributes[k] = v.value;
      }
      out.push({ body: item.body, level: item.level, attributes });
    }
  }
  return out;
}

function sentErrors(): ErrorEvent[] {
  return items().filter((i) => i.header.type === "event").map((i) => i.payload);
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
    timing: { rows_read: 3, instance_age_ms: 61_000, idle_ms: 900, first: false, steps: 0, passes: 0, walk: null, turn: false, run_reads_before: 0, run_rows_before: 0 },
    queueMs: null,
    address: "test",
    size: "ordinary",
    synthetic: false,
    ...over,
  });
}

beforeEach(() => {
  clock = T0;
  bodies = [];
  answer = async () => 200;
  lines._setForTests({
    dsn: DSN,
    release: RELEASE,
    now: () => clock,
    post: async (_url, body) => {
      bodies.push(decode(body));
      return answer();
    },
  });
});

describe("the API latency lines", () => {
  it("one summary line per family per isolate per interval, with the server's attribute names and buckets", async () => {
    request({ family: "match", path: "/v3/matches?year=2026", durationMs: 80 });
    request({ family: "match", path: "/v3/match/2026casf_qm1", status: 404, durationMs: 120, storeMs: null, cached: true, timing: null });
    request({ family: "match", path: "/v3/matches?year=2026&limit=1000", status: 500, durationMs: 2500, storeMs: 2400 });
    request({ family: "team_year", status: 429, durationMs: 30, storeMs: 5 });
    await flush();
    // The interval is still open: nothing is due.
    expect(ofEvent("summary")).toEqual([]);

    clock = T0 + INTERVAL_MS;
    request({ family: "team_year", durationMs: 45 });
    await flush();
    const summaries = ofEvent("summary");
    expect(summaries.map((l) => l.attributes.family).sort()).toEqual(["match", "team_year"]);
    const match = summaries.find((l) => l.attributes.family === "match")!.attributes;
    const buckets = Object.fromEntries(SERVER_BUCKETS.map((b) => [b, 0]));
    expect(match).toMatchObject({
      part: "api-worker",
      event: "summary",
      family: "match",
      state: "none",
      count: 3,
      count_5xx: 1,
      count_4xx: 1,
      count_429: 0,
      max_s: 2.5,
      ...buckets,
      b_0_1: 1,
      b_0_25: 1,
      b_5: 1,
      interval_start: "2026-12-16T20:00:00Z",
      interval_s: 300,
      colo: "SJC",
      cache_hits: 1,
      lines_dropped: 0,
    });
    for (const name of ["p50_s", "p90_s", "p99_s", "store_ms_p99", "isolate"]) {
      expect(match).toHaveProperty(name);
    }
    expect(match.p99_s as number).toBeLessThanOrEqual(2.5);
    expect(match.p50_s as number).toBeGreaterThan(0.05);
    expect(match.store_ms_p99 as number).toBeGreaterThan(1000);
    expect(match).not.toHaveProperty("instance");
    const teamYear = summaries.find((l) => l.attributes.family === "team_year")!.attributes;
    expect(teamYear).toMatchObject({ count: 1, count_4xx: 1, count_429: 1, b_0_05: 1 });
    // One isolate: every line carries the same id.
    expect(teamYear.isolate).toBe(match.isolate);
    expect(summaries.every((l) => l.level === "info")).toBe(true);
    expect(summaries.find((l) => l.attributes.family === "match")!.body).toBe(
      "API latency: match (ordinary, test), 3 requests in 5 min, median 0.17 s, 90% 2.4 s, max 2.5 s (API Worker)",
    );

    // The request of the new interval leaves with that interval's end, even with no
    // request after it (the hourly scheduled run flushes too).
    clock = T0 + 2 * INTERVAL_MS + 1;
    await flush();
    const later = ofEvent("summary").filter((l) => l.attributes.interval_start === "2026-12-16T20:05:00Z");
    expect(later.map((l) => [l.attributes.family, l.attributes.count])).toEqual([["team_year", 1]]);
    // An interval with no request has no line.
    clock = T0 + 4 * INTERVAL_MS;
    await flush();
    expect(ofEvent("summary")).toHaveLength(3);
  });

  it("a summary line counts its family's list reads: the most rows read, steps and passes of one, and the reads that took the turn", async () => {
    const list = { rows_read: 0, instance_age_ms: 1, idle_ms: 0, first: false, steps: 1, passes: 1, walk: "index:year", turn: false, run_reads_before: 0, run_rows_before: 0 };
    request({ family: "match", path: "/v3/matches?year=2026", timing: { ...list, rows_read: 2_000 } });
    request({ family: "match", path: "/v3/matches?metric=key", timing: { ...list, rows_read: 241_200, steps: 121, walk: "rid", turn: true } });
    request({ family: "match", path: "/v3/matches?metric=key&offset=240000", timing: { ...list, rows_read: 482_300, steps: 242, passes: 2, walk: "rid", turn: true } });
    request({ family: "match", path: "/v3/match/2026casf_qm1" });
    request({ family: "team_year" });
    clock = T0 + INTERVAL_MS;
    await flush();
    const summaries = ofEvent("summary");
    const match = summaries.find((l) => l.attributes.family === "match")!.attributes;
    expect(match).toMatchObject({ count: 4, list_reads: 3, rows_read_max: 482_300, steps_max: 242, passes_max: 2, turn_reads: 2 });
    // A family with no list read carries none of them.
    expect(summaries.find((l) => l.attributes.family === "team_year")!.attributes).not.toHaveProperty("list_reads");
  });

  it("a request of 1 s or more is a slow line, its path cut to PATH_BYTES", async () => {
    request({ durationMs: 999 });
    const long = "/v3/teams?country=" + "é".repeat(150);
    request({ family: "teams", path: long, durationMs: 1000, storeMs: 950, status: 200 });
    await flush();
    const slow = ofEvent("slow");
    expect(slow).toHaveLength(1);
    const a = slow[0].attributes;
    expect(new TextEncoder().encode(a.path as string).length).toBeLessThanOrEqual(lines.PATH_BYTES);
    expect(long.startsWith(a.path as string)).toBe(true);
    expect((a.path as string).endsWith("é")).toBe(true);
    expect(a).toMatchObject({
      part: "api-worker",
      family: "teams",
      status: 200,
      duration_s: 1,
      store_ms: 950,
      cached: false,
      colo: "SJC",
      rows_read: 3,
      instance_age_ms: 61_000,
      idle_ms: 900,
      first: false,
    });
    expect(lines.PATH_BYTES).toBe(200);
  });

  it("`error` sends one Sentry error per route family and cause a day, with the path and query and no header", async () => {
    const boom = () => new TypeError("row store did not answer");
    lines.error(boom(), { path: "/v3/matches?year=2026&limit=10", family: "match" });
    lines.error(boom(), { path: "/v3/matches?year=2025", family: "match" });
    lines.error(boom(), { path: "/v3/team/254", family: "team" });
    lines.error(new RangeError("other cause"), { path: "/v3/matches", family: "match" });
    await flush();
    let errors = sentErrors();
    expect(errors).toHaveLength(3);
    const first = errors[0];
    expect(first.request).toEqual({ url: "/v3/matches?year=2026&limit=10" });
    expect(first.tags).toMatchObject({ part: "api-worker", family: "match" });
    expect(first.fingerprint).toEqual(["api-worker-request", "match", "TypeError", expect.any(String)]);
    expect(first.exception.values[0].type).toBe("TypeError");
    expect(first.exception.values[0].value).toBe("API request failed: match (API Worker) — row store did not answer");
    expect(first.release).toBe(RELEASE);
    expect(JSON.stringify(first.request)).not.toMatch(/headers|cookie/i);

    // The next UTC day, the same cause is sent again.
    clock = Date.UTC(2026, 11, 17, 0, 0, 1);
    lines.error(boom(), { path: "/v3/matches?year=2026", family: "match" });
    await flush();
    errors = sentErrors();
    expect(errors).toHaveLength(4);
  });

  it("`sentryTest` sends one `sentry-test` line and one test error", async () => {
    lines.sentryTest();
    await flush();
    const test = ofEvent("sentry-test");
    expect(test).toHaveLength(1);
    expect(test[0].attributes).toMatchObject({ part: "api-worker", kind: "test" });
    expect(test[0].body).toBe("Test log line from the API Worker (release 0123456789ab) sentry-test");
    const errors = sentErrors();
    expect(errors).toHaveLength(1);
    expect(errors[0].tags).toMatchObject({ part: "api-worker", kind: "test" });
    expect(errors[0].fingerprint).toEqual(["api-worker test error"]);
    expect(errors[0].exception.values[0].value).toBe("Test report from the API Worker (release 0123456789ab)");
  });

  it("a line that cannot be sent is counted on the next summary and fails no answer", async () => {
    answer = async () => 503;
    request({ durationMs: 1500 });
    await flush();
    expect(ofEvent("slow")).toHaveLength(1); // offered, refused
    answer = async () => {
      throw new Error("network down");
    };
    request({ durationMs: 1500 });
    await flush();
    // A line that cannot be built is counted too and throws nothing.
    const broken = {} as lines.RequestFacts;
    Object.defineProperty(broken, "family", { get: () => { throw new Error("unreadable"); } });
    const printed = vi.spyOn(console, "error").mockImplementation(() => {});
    expect(() => lines.request(broken)).not.toThrow();
    expect(printed).toHaveBeenCalledWith("lines: not sent: request (Error)");
    printed.mockRestore();

    answer = async () => 200;
    clock = T0 + INTERVAL_MS;
    await flush();
    const [summary] = ofEvent("summary");
    expect(summary.attributes.lines_dropped).toBe(3);
  });

  it("no line holds a header, the token or an IP address", async () => {
    const token = env.ROW_STORE_TOKEN!;
    expect(token.length).toBeGreaterThan(0);
    lines.error(new Error(`refused: authorization Bearer ${token}`), { path: `/v3/teams?x=${token}`, family: "teams" });
    request({ family: "teams", path: `/v3/teams?x=${token}`, durationMs: 1200 });
    lines.sentryTest();
    clock = T0 + INTERVAL_MS;
    await flush();
    expect(sentErrors()).toHaveLength(2);
    expect(ofEvent("slow")[0].attributes.path).toBe("/v3/teams?x=[Filtered]");
    expect(sentErrors()[0].exception.values[0].value).toContain("Bearer [Filtered]");
    for (const body of bodies) {
      expect(body).not.toContain(token);
      expect(body).not.toMatch(/ip_address|"headers"|cookie|cf-connecting-ip|user-agent/i);
      expect(body).not.toMatch(/\b\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}\b/);
    }
    expect(sentErrors().every((e) => e.user === undefined)).toBe(true);
  });

  it("a request the queue held carries queue_ms on its slow line; one it did not hold carries none", async () => {
    request({ family: "teams", durationMs: 1500, queueMs: 1200 });
    request({ family: "teams", durationMs: 1500, queueMs: null });
    await flush();
    const slow = ofEvent("slow");
    expect(slow.map((l) => l.attributes.queue_ms)).toEqual([1200, undefined]);
  });

  it("the queue object's own account splits queue_ms on the slow line: the wait for a turn, the time inside the object, the time reaching it, and the object's state", async () => {
    const queue = { waitedMs: 0, objectMs: 12, ageMs: 40, first: true, readyMs: 9, syncMs: 410 };
    request({ family: "matches", durationMs: 3924, queueMs: 3840, queue });
    request({ family: "matches", durationMs: 3924, queueMs: 3840, queue: { ...queue, first: false, syncMs: null } });
    request({ family: "matches", durationMs: 3924, queueMs: 3840 });
    await flush();
    const [a, b, c] = ofEvent("slow").map((l) => l.attributes);
    expect(a).toMatchObject({ queue_ms: 3840, queue_wait_ms: 0, queue_object_ms: 12, queue_reach_ms: 3828, queue_age_ms: 40, queue_first: true, queue_ready_ms: 9, queue_sync_ms: 410 });
    expect(b).toMatchObject({ queue_first: false });
    expect(b.queue_sync_ms).toBeUndefined();
    // A queue object of the release before (during a deploy) gives no account: queue_ms alone.
    expect(Object.keys(c).filter((k) => k.startsWith("queue_"))).toEqual(["queue_ms"]);
  });

  it("copy and client-limits lines go to Sentry with their attributes, the copy token filtered from every line", async () => {
    const token = env.COPY_TOKEN!;
    expect(token.length).toBeGreaterThan(0);
    lines.copyLine(`Copy differs: /v3/teams?x=${token}`, { event: "copy-difference", address: "api.example", pointer: "/0/epa" });
    lines.clientLimits("Client limits: 0123456789abcdef, 3 requests in 5 min", {
      event: "client-limits", client: "0123456789abcdef", requests: 3,
    });
    await flush();
    expect(ofEvent("copy-difference")[0].attributes).toMatchObject({ part: "api-worker", address: "api.example", pointer: "/0/epa" });
    expect(ofEvent("copy-difference")[0].body).toBe("Copy differs: /v3/teams?x=[Filtered]");
    expect(ofEvent("client-limits")[0].attributes).toMatchObject({ part: "api-worker", client: "0123456789abcdef", requests: 3 });
    for (const body of bodies) expect(body).not.toContain(token);
  });

  it("a failure of the copy comparison or the limits is counted as observe_failed on the next summary and is one Sentry error per observer and cause a day", async () => {
    const boom = () => new TypeError("client queue did not answer");
    lines.observeFailed(boom(), { path: "/v3/teams?limit=5", what: "limits" });
    lines.observeFailed(boom(), { path: "/v3/teams", what: "limits" });
    lines.observeFailed(new RangeError("server not reached"), { path: "/v3/teams", what: "copy" });
    request({ family: "teams", durationMs: 40 });
    clock = T0 + INTERVAL_MS;
    await flush();
    const errors = sentErrors();
    expect(errors).toHaveLength(2);
    expect(errors[0].fingerprint).toEqual(["api-worker-observer", "limits", "TypeError", expect.any(String)]);
    expect(errors[0].tags).toMatchObject({ part: "api-worker", observer: "limits" });
    expect(errors[0].exception.values[0].value).toBe(
      "The limits failed, the answer unchanged (API Worker) — client queue did not answer",
    );
    expect(errors[0].request).toEqual({ url: "/v3/teams?limit=5" });
    expect(errors[1].exception.values[0].value).toBe(
      "The copy comparison failed, the answer unchanged (API Worker) — server not reached",
    );
    const [summary] = ofEvent("summary");
    expect(summary.attributes.observe_failed).toBe(3);
  });

  it("with no SENTRY_DSN nothing is sent and nothing fails", async () => {
    lines._setForTests({ dsn: "", release: RELEASE, now: () => clock, post: async (_u, b) => { bodies.push(decode(b)); return 200; } });
    request({ durationMs: 2000 });
    lines.error(new Error("x"), { path: "/v3/teams", family: "teams" });
    lines.sentryTest();
    clock = T0 + INTERVAL_MS;
    await flush();
    expect(bodies).toEqual([]);
  });
});
