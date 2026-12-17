// The copy comparison (interfaces 8.5 and 10, the API Worker's side): a request the proxy
// copies carries the copy token and the server's status and SHA-256; the API Worker
// answers it as any request, then in the background compares its answer with the
// server's, fetching the server's again on a difference, and writes the copy lines.
//
// The server is a stand-in (`server.fetch`), the clock is the test's, and the lines are
// recorded by a stand-in sink, so nothing leaves the machine and no test waits.
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import {
  answerWithCopy,
  clock,
  COPY_LINES_PER_DAY,
  COPY_REFETCHES_IN_FLIGHT,
  COPY_REFETCHES_PER_INTERVAL,
  COPY_SUMMARY_S,
  server,
  _resetForTests,
} from "../../src/copy";
import type { CopyEnv, CopySink } from "../../src/copy";

const TOKEN = "copy-token-for-tests";
const ORIGIN = "https://server.statbotics.invalid";
const TEST_ADDRESS = "https://api-test.statbotics.invalid";
const ADDRESS = "api-statbotics.popcornpenguins.com";
const IN_FORCE = 41;

const START = Date.UTC(2026, 11, 17, 18, 0, 0);
let now = START;
let serverCalls: string[] = [];
let serverAnswers: Response[] = [];
let lineCalls: { message: string; attrs: Record<string, string | number | boolean> }[] = [];

const sink: CopySink = {
  line: (message, attrs) => {
    lineCalls.push({ message, attrs });
  },
  flush: vi.fn(),
};

// The row store's sort values by key, as `GET /_compare/sort-values` reads them.
let sortValuesInStore: Record<string, unknown> = {};
let sortValueReads: { table: string; metric: string; keys: string[] }[] = [];

function rowStore(): CopyEnv["ROW_STORE"] {
  return {
    idFromName: (n: string) => n,
    get: () => ({
      inForce: () => Promise.resolve(IN_FORCE),
      read: (req: { route: string; params: { table: string; metric: string; keys: string[] } }) => {
        if (req.route !== "sort_values") throw new Error(`unexpected read ${req.route}`);
        sortValueReads.push(req.params);
        const values = Object.fromEntries(req.params.keys.filter((k) => k in sortValuesInStore).map((k) => [k, sortValuesInStore[k]]));
        return Promise.resolve({ status: 200, body: JSON.stringify({ values }), timing: null });
      },
    }),
  } as unknown as CopyEnv["ROW_STORE"];
}

function copyEnv(over: Partial<CopyEnv> = {}): CopyEnv {
  return { COPY_TOKEN: TOKEN, SERVER_ORIGIN: ORIGIN, ROW_STORE: rowStore(), ...over };
}

async function sha256(text: string): Promise<string> {
  const d = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(text));
  return [...new Uint8Array(d)].map((b) => b.toString(16).padStart(2, "0")).join("");
}

function jsonAnswer(body: string, status = 200): Response {
  return new Response(body, { status, headers: { "content-type": "application/json" } });
}

type Sent = { path: string; serverBody: string; serverStatus?: number; token?: string | null; headers?: Record<string, string> };

// One request as the proxy sends it, answered by `workerBody`; the background work awaited.
async function copy(
  sent: Sent,
  workerBody: string,
  options: { env?: CopyEnv; workerStatus?: number } = {},
): Promise<{ response: Response; text: string; answered: boolean; settled: unknown }> {
  const headers: Record<string, string> = {
    "x-statbotics-client-ip": "192.0.2.7",
    "x-statbotics-client-ua": "a client/1.0",
    "x-statbotics-address": ADDRESS,
    "x-statbotics-server-status": String(sent.serverStatus ?? 200),
    "x-statbotics-server-sha256": await sha256(sent.serverBody),
    "x-statbotics-server-ms": "123",
    ...sent.headers,
  };
  if (sent.token !== null) headers["x-statbotics-copy-token"] = sent.token ?? TOKEN;
  const request = new Request(`${TEST_ADDRESS}${sent.path}`, { headers });
  // The invocation's background work, kept so the test sees how each piece ended.
  const background: Promise<{ reason: unknown } | null>[] = [];
  const ctx = {
    waitUntil: (p: Promise<unknown>) => void background.push(p.then(() => null, (reason: unknown) => ({ reason }))),
    passThroughOnException: () => undefined,
    props: {},
  } as unknown as ExecutionContext;
  let answered = false;
  const response = await answerWithCopy(
    request,
    options.env ?? copyEnv(),
    ctx,
    async () => {
      answered = true;
      return jsonAnswer(workerBody, options.workerStatus ?? 200);
    },
    sink,
  );
  const text = await response.text();
  let settled: unknown = null;
  for (const outcome of await Promise.all(background)) {
    if (outcome !== null) settled = outcome.reason;
  }
  return { response, text, answered, settled };
}

// The summary lines of every interval closed so far: a later copy closes the one before.
async function closeInterval(): Promise<void> {
  now += COPY_SUMMARY_S * 1000;
  serverAnswers.push(jsonAnswer("[]"));
  await copy({ path: "/v3/years", serverBody: "[]" }, "[]");
}

const summaries = () => lineCalls.filter((l) => l.attrs.event === "copy-summary").map((l) => l.attrs);
const differences = () => lineCalls.filter((l) => l.attrs.event === "copy-difference").map((l) => l.attrs);

beforeEach(() => {
  _resetForTests();
  now = START;
  clock.now = () => now;
  serverCalls = [];
  serverAnswers = [];
  lineCalls = [];
  sortValuesInStore = {};
  sortValueReads = [];
  server.fetch = async (url: string) => {
    serverCalls.push(url);
    const next = serverAnswers.shift();
    if (next === undefined) throw new Error(`no server answer prepared for ${url}`);
    return next;
  };
});

afterEach(() => {
  vi.restoreAllMocks();
});

describe("the copy comparison, as the live comparison judges", () => {
  it("rows tied on a sort value no answer shows are judged by the row store's sort values: equal under ties", async () => {
    // A year's foul_mean before 2016 is in no answer; both seasons hold the same value.
    const path = "/v3/team_years?year=2026&metric=foul_mean&limit=2";
    const serverBody = '[{"team":254,"year":2026},{"team":1678,"year":2026}]';
    const workerBody = '[{"team":1678,"year":2026},{"team":254,"year":2026}]';
    sortValuesInStore = { "254_2026": 5, "1678_2026": 5 };
    serverAnswers.push(jsonAnswer(serverBody));
    await copy({ path, serverBody }, workerBody);
    expect(sortValueReads).toEqual([{ table: "team_years", metric: "foul_mean", keys: ["254_2026", "1678_2026"] }]);
    expect(differences()).toEqual([]);
    await closeInterval();
    expect(summaries()[0]).toMatchObject({ copies: 1, equal_under_ties: 1, differ: 0 });
  });

  it("rows of different sort values in another order are still a difference", async () => {
    const path = "/v3/team_years?year=2026&metric=foul_mean&limit=2";
    const serverBody = '[{"team":254,"year":2026},{"team":1678,"year":2026}]';
    const workerBody = '[{"team":1678,"year":2026},{"team":254,"year":2026}]';
    sortValuesInStore = { "254_2026": 6, "1678_2026": 5 };
    serverAnswers.push(jsonAnswer(serverBody));
    await copy({ path, serverBody }, workerBody);
    expect(differences()).toHaveLength(1);
  });

  it("a page of a list whose order the server leaves to its plan, differing, is counted order_undefined and writes no difference line", async () => {
    const path = "/v3/matches?district=ont&limit=2&offset=2";
    const serverBody = '[{"key":"2026onbar_qm1"},{"key":"2026onbar_qm2"}]';
    const workerBody = '[{"key":"2026onbar_qm3"},{"key":"2026onbar_qm4"}]';
    serverAnswers.push(jsonAnswer(serverBody));
    await copy({ path, serverBody }, workerBody);
    expect(differences()).toEqual([]);
    await closeInterval();
    expect(summaries()[0]).toMatchObject({ copies: 1, order_undefined: 1, differ: 0 });
  });
});

describe("the server asked again, bounded", () => {
  it(`past ${COPY_REFETCHES_PER_INTERVAL} fetches again in an interval, a copy that differs is counted not_compared`, async () => {
    for (let i = 0; i < COPY_REFETCHES_PER_INTERVAL + 2; i++) {
      serverAnswers.push(jsonAnswer("[1]"));
      await copy({ path: `/v3/teams?offset=${i}`, serverBody: "[1]" }, "[2]");
    }
    expect(serverCalls).toHaveLength(COPY_REFETCHES_PER_INTERVAL);
    serverAnswers = [];
    await closeInterval();
    expect(summaries()[0]).toMatchObject({
      copies: COPY_REFETCHES_PER_INTERVAL + 2,
      differ: COPY_REFETCHES_PER_INTERVAL,
      not_compared: 2,
    });
  });

  it(`past ${COPY_REFETCHES_IN_FLIGHT} fetches in flight, a copy that differs is counted not_compared`, async () => {
    const held: ((r: Response) => void)[] = [];
    server.fetch = (url: string) => {
      serverCalls.push(url);
      return new Promise<Response>((resolve) => held.push(resolve));
    };
    const waiting: Promise<unknown>[] = [];
    for (let i = 0; i < COPY_REFETCHES_IN_FLIGHT + 1; i++) {
      waiting.push(copy({ path: `/v3/teams?offset=${i}`, serverBody: "[1]" }, "[2]"));
    }
    // Let every copy reach its fetch again (or its ceiling).
    for (let i = 0; i < 50 && serverCalls.length < COPY_REFETCHES_IN_FLIGHT; i++) await Promise.resolve();
    await new Promise((r) => setTimeout(r, 0));
    expect(serverCalls).toHaveLength(COPY_REFETCHES_IN_FLIGHT);
    for (const resolve of held) resolve(jsonAnswer("[1]"));
    await Promise.all(waiting);
    await closeInterval();
    expect(summaries()[0]).toMatchObject({ differ: COPY_REFETCHES_IN_FLIGHT, not_compared: 1 });
  });
});

describe("the copy comparison", () => {
  it("a copy whose answer matches the server's SHA-256 is counted equal", async () => {
    const body = '[{"team":254,"year":2026}]';
    const got = await copy({ path: "/v3/team_years?team=254", serverBody: body }, body);
    expect(got.response.status).toBe(200);
    expect(got.text).toBe(body);
    expect(got.response.headers.get("content-type")).toBe("application/json");
    expect(serverCalls).toEqual([]);
    expect(differences()).toEqual([]);
    await closeInterval();
    expect(summaries()).toEqual([
      expect.objectContaining({
        event: "copy-summary",
        address: ADDRESS,
        copies: 1,
        equal: 1,
        equal_under_ties: 0,
        differ: 0,
        server_changed: 0,
        copy_failed: 0,
      }),
    ]);
  });

  it("a differing one is fetched again from SERVER_ORIGIN and judged equal under ties or written as one copy-difference line with its pointer", async () => {
    // Without a metric, /v3/matches with a district may come in any order.
    const a = '{"key":"2026casj_qm1","epa":1}';
    const b = '{"key":"2026casj_qm2","epa":2}';
    const tiesPath = "/v3/matches?district=ca&year=2026";
    serverAnswers.push(jsonAnswer(`[${a},${b}]`));
    await copy({ path: tiesPath, serverBody: `[${a},${b}]` }, `[${b},${a}]`);
    expect(serverCalls).toEqual([`${ORIGIN}${tiesPath}`]);
    expect(differences()).toEqual([]);

    const serverBody = '[{"team":254,"epa":31.5},{"team":1678,"epa":30.25}]';
    const workerBody = '[{"team":254,"epa":31.5},{"team":1678,"epa":30.5}]';
    serverAnswers.push(jsonAnswer(serverBody));
    await copy({ path: "/v3/team_years?year=2026&limit=2", serverBody }, workerBody);
    expect(serverCalls.at(-1)).toBe(`${ORIGIN}/v3/team_years?year=2026&limit=2`);
    expect(differences()).toEqual([
      expect.objectContaining({
        event: "copy-difference",
        address: ADDRESS,
        family: "team_year",
        path: "/v3/team_years?year=2026&limit=2",
        server_status: 200,
        worker_status: 200,
        pointer: "/1/epa",
        server_value: "30.25",
        worker_value: "30.5",
        in_force: IN_FORCE,
      }),
    ]);
    expect(lineCalls.find((l) => l.attrs.event === "copy-difference")?.message).toContain("/1/epa");

    // A status that differs is a difference too.
    const missing = '{"detail":"Team 99999 not found"}';
    serverAnswers.push(jsonAnswer(missing, 404));
    await copy({ path: "/v3/team/99999", serverBody: missing, serverStatus: 404 }, '{"team":99999}', {
      workerStatus: 200,
    });
    expect(differences().at(-1)).toEqual(expect.objectContaining({ server_status: 404, worker_status: 200 }));

    await closeInterval();
    expect(summaries()).toEqual([
      expect.objectContaining({ copies: 3, equal: 0, equal_under_ties: 1, differ: 2, server_changed: 0, copy_failed: 0 }),
    ]);
  });

  it("each value on a difference line is cut to 200 bytes", async () => {
    const long = "x".repeat(500);
    const serverBody = JSON.stringify({ name: long });
    serverAnswers.push(jsonAnswer(serverBody));
    await copy({ path: "/v3/team/254", serverBody }, JSON.stringify({ name: `${long}y` }));
    const [d] = differences();
    expect(new TextEncoder().encode(String(d.server_value)).length).toBeLessThanOrEqual(200);
    expect(new TextEncoder().encode(String(d.worker_value)).length).toBeLessThanOrEqual(200);
  });

  it("a server answer that changed between the two fetches is counted server_changed, not a difference", async () => {
    serverAnswers.push(jsonAnswer('[{"team":254,"epa":32}]'));
    await copy({ path: "/v3/team_years?team=254", serverBody: '[{"team":254,"epa":31}]' }, '[{"team":254,"epa":32}]');
    expect(serverCalls.length).toBe(1);
    expect(differences()).toEqual([]);
    await closeInterval();
    expect(summaries()).toEqual([expect.objectContaining({ copies: 1, differ: 0, server_changed: 1 })]);
  });

  it("a copy with an invalid token is 401 and compared with nothing", async () => {
    const got = await copy({ path: "/v3/teams", serverBody: "[1]", token: "not-the-token" }, "[2]");
    expect(got.response.status).toBe(401);
    expect(got.text).toBe('{"detail":"Not authenticated"}');
    expect(got.answered).toBe(false);
    expect(serverCalls).toEqual([]);

    // With the Worker's own token unset or empty, every copy token is invalid.
    for (const env of [copyEnv({ COPY_TOKEN: undefined }), copyEnv({ COPY_TOKEN: "" })]) {
      const unset = await copy({ path: "/v3/teams", serverBody: "[1]", token: "" }, "[2]", { env });
      expect(unset.response.status).toBe(401);
      expect(unset.answered).toBe(false);
    }
    await closeInterval();
    // Only the closing copy was counted.
    expect(summaries()).toEqual([]);
    expect(JSON.stringify(lineCalls)).not.toContain(TOKEN);
  });

  it("a request with no copy token is answered as it is and compared with nothing", async () => {
    const got = await copy({ path: "/v3/teams", serverBody: "[1]", token: null }, "[2]");
    expect(got.response.status).toBe(200);
    expect(got.text).toBe("[2]");
    expect(got.answered).toBe(true);
    expect(serverCalls).toEqual([]);
    expect(lineCalls).toEqual([]);
  });

  it("the copy token is compared in constant time", async () => {
    const safe = vi.spyOn(crypto.subtle, "timingSafeEqual");
    // A wrong token of another length is still compared, digest against digest.
    await copy({ path: "/v3/teams", serverBody: "[1]", token: "x" }, "[1]");
    await copy({ path: "/v3/teams", serverBody: "[1]" }, "[1]");
    expect(safe).toHaveBeenCalledTimes(2);
    for (const [a, b] of safe.mock.calls) {
      expect((a as ArrayBuffer).byteLength).toBe(32);
      expect((b as ArrayBuffer).byteLength).toBe(32);
    }
  });

  it("a copy whose header names no server status or SHA-256 fails, naming the header", async () => {
    const got = copy({ path: "/v3/teams", serverBody: "[1]", headers: { "x-statbotics-server-sha256": "" } }, "[1]");
    await expect(got).rejects.toThrow("x-statbotics-server-sha256");
  });

  it("the server's SHA-256 is read as the proxy writes it, 64 lowercase hex characters, and nothing else", async () => {
    const upper = (await sha256("[1]")).toUpperCase();
    const got = copy({ path: "/v3/teams", serverBody: "[1]", headers: { "x-statbotics-server-sha256": upper } }, "[1]");
    await expect(got).rejects.toThrow("x-statbotics-server-sha256");
  });

  it("with SERVER_ORIGIN unset a copy fails, naming the setting", async () => {
    const got = copy({ path: "/v3/teams", serverBody: "[1]" }, "[1]", { env: copyEnv({ SERVER_ORIGIN: "" }) });
    await expect(got).rejects.toThrow("SERVER_ORIGIN");
  });

  it("a copy whose comparison fails is counted copy_failed and its error is not hidden", async () => {
    // No server answer prepared: the fetch again throws.
    const got = await copy({ path: "/v3/teams", serverBody: "[1]" }, "[2]");
    expect(got.response.status).toBe(200);
    expect(got.text).toBe("[2]");
    expect(String(got.settled)).toContain("no server answer prepared");
    await closeInterval();
    expect(summaries()).toEqual([expect.objectContaining({ copies: 1, copy_failed: 1, differ: 0 })]);
  });

  it(`at most COPY_LINES_PER_DAY difference lines a day`, async () => {
    expect(COPY_LINES_PER_DAY).toBe(1000);
    const serverBody = '{"team":254,"epa":1}';
    const workerBody = '{"team":254,"epa":2}';
    for (let i = 0; i < COPY_LINES_PER_DAY + 5; i++) {
      // A new summary interval every 50 copies, inside the server's ceiling an interval.
      if (i > 0 && i % 50 === 0) now += COPY_SUMMARY_S * 1000;
      serverAnswers.push(jsonAnswer(serverBody));
      await copy({ path: "/v3/team/254", serverBody }, workerBody);
    }
    expect(differences().length).toBe(COPY_LINES_PER_DAY);
    // The next UTC day writes them again.
    now = Date.UTC(2026, 11, 18, 0, 0, 1);
    serverAnswers.push(jsonAnswer(serverBody));
    await copy({ path: "/v3/team/254", serverBody }, workerBody);
    expect(differences().length).toBe(COPY_LINES_PER_DAY + 1);
    // Every difference is still counted on the summary lines.
    const differ = summaries().reduce((n, s) => n + Number(s.differ), 0);
    expect(differ).toBe(COPY_LINES_PER_DAY + 5);
  });

  it("one summary line per address and interval", async () => {
    const body = "[]";
    await copy({ path: "/v3/years", serverBody: body }, body);
    await copy({ path: "/v3/years", serverBody: body, headers: { "x-statbotics-address": "api-statbotics.legacy.invalid" } }, body);
    await copy({ path: "/v3/years", serverBody: body }, body);
    await closeInterval();
    const got = summaries().map((s) => [s.address, s.copies, s.interval_start]);
    expect(got).toEqual([
      [ADDRESS, 2, "2026-12-17T18:00:00Z"],
      ["api-statbotics.legacy.invalid", 1, "2026-12-17T18:00:00Z"],
    ]);
    expect(sink.flush).toHaveBeenCalled();
  });
});
