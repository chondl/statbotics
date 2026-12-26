// The synthetic test's runner against four local stand-ins (the server's own address, the
// primary API address, the legacy API address and the test address) and a clock the test
// moves: the pacing, the window, the stop rule, --resume, which side each part asks, the
// legacy slice's headers, and the summary line, the run file and the exit status.
import { describe, expect, it } from "vitest";
import schemaJson from "../../../backend/src/row_store/schema.json";
import { judgeBursts, MIN_PAUSE_MS, overLimitWaiting, run, slowness, slownessKey, summarise, type RunLine, type RunnerIo } from "../../scripts/synthetic-test";
import { IN_FORCE_MAX_AGE_MS } from "../../src/cache_bound";
import { ClientLimits, type Clock } from "../../src/limits";
import productionCatalogue from "../../scripts/synthetic/catalogue.json";
import { generate, type Catalogue, type RequestLine, type Schema } from "../../src/synthetic";
import { burstRole } from "../../src/synthetic/generate";
import { isPipelinePath } from "../../src/synthetic/routes";
import sampleCatalogue from "./sample-catalogue.json";

const nightPublish = import.meta.glob(["./night-2026-12-20/publish.jsonl"], { query: "?raw", import: "default" }) as Record<string, () => Promise<string>>;

const ORIGINS = {
  server: "https://server.invalid",
  public: "https://public.invalid",
  legacy: "https://legacy.invalid",
  worker: "https://worker.invalid",
};
type Side = keyof typeof ORIGINS;
const RELEASE = "abcdef0123456789abcdef0123456789abcdef01";
const COPY_TOKEN = "copy-token-value";
const ROW_TOKEN = "row-token-value";

// 02:00 PST on Fri 2026-12-18: inside the window 01-07.
const INSIDE = Date.UTC(2026, 11, 18, 10, 0, 0);
// 12:00 PST: outside it.
const OUTSIDE = Date.UTC(2026, 11, 18, 20, 0, 0);

type Call = { side: Side; method: string; path: string; query: string; headers: Record<string, string>; at: number; end: number };
type Answer = { status?: number; body?: string; headers?: Record<string, string>; ms?: number };
type Handler = (side: Side, path: string, query: string, n: number) => Answer | undefined;
type Meta = { in_force: number; writing: number | null };

function standIns(opts: { start?: number; handler?: Handler; meta?: (n: number) => Meta; files?: Record<string, string> } = {}) {
  let now = opts.start ?? INSIDE;
  const calls: Call[] = [];
  const out: string[] = [];
  const files: Record<string, string> = { "catalogue.json": JSON.stringify(sampleCatalogue), ...opts.files };
  const counts = new Map<string, number>();
  let inFlight = 0;
  let maxInFlight = 0;
  let metaReads = 0;
  const io: RunnerIo = {
    readFile: async (name) => {
      const text = files[name];
      if (text === undefined) throw new Error(`no file ${name}`);
      return text;
    },
    appendFile: async (name, text) => {
      files[name] = (files[name] ?? "") + text;
    },
    writeFile: async (name, text) => {
      files[name] = text;
    },
    secret: async (project, name) => {
      expect(project).toBe("a-project");
      if (name === "copy-token") return `${COPY_TOKEN}\n`;
      if (name === "row-store-token") return `${ROW_TOKEN}\n`;
      throw new Error(`no secret ${name}`);
    },
    print: (line) => out.push(line),
    now: () => now,
    mono: () => now,
    sleep: async (ms) => {
      now += ms;
    },
    fetch: async (input, init) => {
      const url = new URL(String(input).replace(/^(https:\/\/[^/]+)\/\//, "$1/%2F"));
      const side = (Object.keys(ORIGINS) as Side[]).find((k) => ORIGINS[k] === url.origin) as Side;
      const raw = String(input).slice(url.origin.length);
      const path = raw.split("?")[0];
      const query = raw.includes("?") ? raw.slice(raw.indexOf("?") + 1) : "";
      const headers: Record<string, string> = {};
      new Headers(init?.headers).forEach((v, k) => (headers[k] = v));
      if (side === "worker" && path === "/_row-store/main/meta") {
        expect(headers.authorization).toBe(`Bearer ${ROW_TOKEN}`);
        metaReads += 1;
        return Response.json(opts.meta === undefined ? { in_force: 3, writing: null } : opts.meta(metaReads));
      }
      // The runner's first read, for the release the test address serves (no method given).
      if (side === "worker" && path === "/v3/" && init?.method === undefined) {
        return new Response("{}", { headers: { "x-statbotics-release": RELEASE } });
      }
      const key = `${side} ${path}?${query}`;
      const n = (counts.get(key) ?? 0) + 1;
      counts.set(key, n);
      const a = (opts.handler && opts.handler(side, path, query, n)) ?? {};
      const at = now;
      const isServer = side === "server" || side === "public";
      if (isServer) {
        inFlight += 1;
        maxInFlight = Math.max(maxInFlight, inFlight);
      }
      const ms = a.ms ?? (isServer ? 100 : 0);
      now += ms;
      if (isServer) inFlight -= 1;
      calls.push({ side, method: init?.method ?? "GET", path, query, headers, at, end: now });
      const status = a.status ?? 200;
      return new Response(status === 204 || status === 304 ? null : (a.body ?? JSON.stringify({ path, query })), {
        status,
        headers: { "content-type": "application/json", ...a.headers },
      });
    },
  };
  return { io, calls, out, files, maxInFlight: () => maxInFlight, metaReads: () => metaReads, now: () => now };
}

const ARGS = [
  "--server", ORIGINS.server, "--public", ORIGINS.public, "--legacy", ORIGINS.legacy, "--worker", ORIGINS.worker,
  "--catalogue", "catalogue.json", "--window", "01-07", "--project", "a-project",
];
const runFileOf = (files: Record<string, string>) => Object.keys(files).find((k) => k.startsWith("docs/superpowers/rig/deploy/synthetic-runs/")) as string;
const recordsOf = (text: string) => text.split("\n").filter((l) => l !== "").map((l) => JSON.parse(l));

describe("the synthetic test's runner", () => {
  it("the server side is asked one request at a time, with a pause after each answer of twice its time and at least 0.25 s", async () => {
    const s = standIns({ handler: (side, path, query) => (side === "server" ? { ms: query.includes("limit=5") ? 300 : 100 } : undefined) });
    expect(await run([...ARGS, "--part", "seasons"], s.io)).toBe(0);
    const server = s.calls.filter((c) => c.side === "server");
    expect(server.length).toBe(162);
    expect(s.maxInFlight()).toBe(1);
    for (let i = 1; i < server.length; i++) {
      const before = server[i - 1];
      const took = before.end - before.at;
      expect(server[i].at - before.end, `${server[i].path}?${server[i].query}`).toBeGreaterThanOrEqual(Math.max(250, 2 * took));
    }
    // Side B is asked at the same moment: every server line has its test-address twin.
    expect(s.calls.filter((c) => c.side === "worker").length).toBe(162);
    for (const c of s.calls) expect(c.headers["user-agent"]).toBe("statbotics-synthetic-test/1");
  });

  it("it refuses to start a part that asks the server outside the window it is given", async () => {
    const s = standIns({ start: OUTSIDE });
    expect(await run([...ARGS, "--part", "lookups"], s.io)).toBe(1);
    expect(s.calls.filter((c) => c.side === "server" || c.side === "public")).toEqual([]);
    expect(s.out.join("\n")).toContain("outside the window 01-07 PT; not started");
    // A part that asks only the test address runs at any hour.
    const t = standIns({ start: OUTSIDE });
    await run([...ARGS, "--part", "idle"], t.io);
    expect(t.calls.filter((c) => c.side === "worker").length).toBe(6);
  });

  it("it stops at the window's end, writing where", async () => {
    // Each answer moves the clock 20 minutes: the window's last hour ends within a few lines.
    const s = standIns({ start: Date.UTC(2026, 11, 18, 14, 30, 0), handler: (side) => (side === "server" ? { ms: 20 * 60_000 } : undefined) });
    expect(await run([...ARGS, "--part", "seasons"], s.io)).toBe(1);
    const stop = recordsOf(s.files[runFileOf(s.files)]).find((r) => r.stop !== undefined);
    expect(stop.reason).toContain("window 01-07 PT ended");
    expect(s.out.join("\n")).toContain(`--resume ${runFileOf(s.files)}`);
  });

  it("it stops, writing where, when the median of the server's last 20 answers is over three times its part's baseline", async () => {
    // metrics: its lines run route by route, so one route's answers come together.
    let asked = 0;
    const s = standIns({ handler: (side) => (side === "server" ? { ms: ++asked <= 20 ? 100 : 400 } : undefined) });
    expect(await run([...ARGS, "--part", "metrics"], s.io)).toBe(1);
    const records = recordsOf(s.files[runFileOf(s.files)]);
    const stop = records.find((r) => r.stop !== undefined);
    expect(stop.reason).toContain("over 3 times the part's baseline for those of 100 ms");
    // The 31st answer of the route makes 11 of its last 20 slow.
    expect(stop.at).toBe("metrics/30");
    expect(records.filter((r) => r.class !== undefined).length).toBe(31);
    expect(s.out.at(-1)).toContain("stops 1; verdict fail");
  });

  // A run of seasons stopped by three 5xx at the line asking 2004's events, for the resume tests.
  const stopAt2004: Handler = (side, path, query, n) => (side === "server" && path === "/v3/events" && query === "year=2004" ? { status: 503 } : undefined);

  it("it stops when three of the server's last 20 answers are 5xx or no answer", async () => {
    const s = standIns({ handler: (side, path, query) => (side === "server" && query.includes("year=2004") ? { status: 503 } : undefined) });
    expect(await run([...ARGS, "--part", "seasons"], s.io)).toBe(1);
    const stop = recordsOf(s.files[runFileOf(s.files)]).find((r) => r.stop !== undefined);
    expect(stop.reason).toContain("of the server's last 20 answers were 5xx or none");
  });

  it("--resume goes on from the line after the last one written", async () => {
    const s = standIns({ handler: stopAt2004 });
    await run([...ARGS, "--part", "seasons"], s.io);
    const file = runFileOf(s.files);
    const stop = recordsOf(s.files[file]).find((r) => r.stop !== undefined);
    // The line asking 2004's events is the third season's first; its re-asks make the 5xx.
    expect(stop.at).toBe("seasons/12");
    const resumed = standIns({ files: { [file]: s.files[file] } });
    await run([...ARGS, "--part", "seasons", "--resume", file], resumed.io);
    const server = resumed.calls.filter((c) => c.side === "server");
    expect(server.length).toBe(162 - 13);
    // The next line is the third season's second.
    expect(`${server[0].path}?${server[0].query}`).toBe("/v3/team_years?year=2004&metric=epa&limit=5");
    const records = recordsOf(resumed.files[file]).filter((r) => r.class !== undefined);
    expect(new Set(records.map((r) => r.id)).size).toBe(162);
    expect(resumed.out.at(-1)).toContain("synthetic-test: 162 lines, 161 equal");
  });

  it("a page of a list whose order is the server's plan's is judged against both sides' whole lists", async () => {
    // /v3/matches?district=…: the server's page holds other rows of the whole list than the
    // Worker's; both whole lists, read 1,000 a page, hold every row.
    const rows = ["m1", "m2", "m3"].map((key) => ({ key }));
    const handler: Handler = (side, path, query) => {
      if (path !== "/v3/matches" || !/(^|&)district=/.test(query) || /metric=/.test(query)) return undefined;
      if (/limit=1000&offset=0$/.test(query)) return { body: JSON.stringify(side === "server" ? rows : [...rows].reverse()) };
      if (/limit=1000&offset=/.test(query)) return { body: "[]" };
      if (/(^|&)(limit|offset)=/.test(query)) return undefined;
      return { body: JSON.stringify(side === "server" ? [rows[0], rows[1]] : [rows[2], rows[1]]) };
    };
    const s = standIns({ handler });
    await run([...ARGS, "--part", "parameters"], s.io);
    const records = recordsOf(s.files[runFileOf(s.files)]).filter((r) => r.path === "/v3/matches" && /^district=[a-z]+$/.test(r.query));
    expect(records.length).toBeGreaterThan(0);
    for (const r of records) expect(r.class, r.query).toBe("ties");
    // The server's whole list was asked through its pacing, one request at a time.
    const whole = s.calls.filter((c) => c.side === "server" && /limit=1000&offset=0$/.test(c.query) && /district=/.test(c.query));
    expect(whole.length).toBeGreaterThan(0);
    expect(s.maxInFlight()).toBe(1);
  });

  it("the slowness rule compares answers of one size band: large answers slower than small ones do not stop the run", async () => {
    // seasons: the first 40 answers small at 100 ms, then large ones (a 600 KB body) at 1,500 ms.
    let asked = 0;
    const big = JSON.stringify("x".repeat(600_000));
    const s = standIns({ handler: (side) => (side === "server" ? (++asked <= 40 ? { ms: 100 } : { ms: 1500, body: big }) : side === "worker" && asked > 40 ? { body: big } : undefined) });
    await run([...ARGS, "--part", "seasons"], s.io);
    expect(recordsOf(s.files[runFileOf(s.files)]).find((r) => r.stop !== undefined)).toBeUndefined();
    // Large answers that slow down against the first large ones still stop it.
    let n = 0;
    const t = standIns({ handler: (side) => (side === "server" ? { ms: ++n <= 20 ? 1500 : 6000, body: big } : { body: big }) });
    expect(await run([...ARGS, "--part", "metrics"], t.io)).toBe(1);
    expect(recordsOf(t.files[runFileOf(t.files)]).find((r) => r.stop !== undefined).reason).toContain("over 3 times");
  });

  it("slowness compares answers of one route and one size band", () => {
    // walks/2036-2055 on Sun 2026-12-20: /v3/years sorts of 30 KB at about 500 ms (each a
    // different metric, asked once), after /v3/events pages of the same size at about 170 ms.
    const ms = [...Array(20).fill(170), ...Array(20).fill(520)];
    const keys = [...Array(20).fill(slownessKey("/v3/events", 20_000)), ...Array(20).fill(slownessKey("/v3/years", 30_500))];
    expect(slowness(ms, keys)).toBeUndefined();
    // The same route and band slowing three times over is still a stop.
    const slower = [...Array(20).fill(170), ...Array(20).fill(600)];
    const one = Array(40).fill(slownessKey("/v3/events", 20_000));
    expect(slowness(slower, one)).toMatchObject({ baseline: 170, recent: 600 });
    // A one-row route's path holds its keys; its route is its first two segments.
    expect(slownessKey("/v3/team/254", 500)).toBe(slownessKey("/v3/team/1678", 900));
  });

  it("an answer's time is measured on a clock that never runs backwards, whatever the wall clock does", async () => {
    const s = standIns();
    let wall = s.now();
    let mono = 0;
    const io: RunnerIo = { ...s.io, now: () => wall, mono: () => mono, sleep: async (ms) => { wall += ms; mono += ms; await s.io.sleep(ms); } };
    const fetch = io.fetch;
    io.fetch = async (input, init) => {
      // The wall clock steps back a second during every answer; 50 ms pass.
      const r = await fetch(input, init);
      wall -= 1000;
      mono += 50;
      return r;
    };
    await run([...ARGS, "--part", "seasons"], io);
    const records = recordsOf(s.files[runFileOf(s.files)]).filter((r) => r.class !== undefined);
    expect(records.every((r) => r.a.end_ms >= 0 && r.b.end_ms >= 0)).toBe(true);
  });

  it("a 5xx a listed server defect explains does not count toward the stop rule; an unexplained one does", async () => {
    // The server's 500 for every path number of 40 digits or more; the Worker's not-found 404.
    const notFound = (path: string): string => {
      const [, route, x, y] = path.split("/").slice(1);
      const name = { team: "Team", year: "Year", team_year: "Team year", team_event: "Team event" }[route] ?? route;
      return JSON.stringify({ detail: [name, x, y].filter((s) => s !== undefined).join(" ") + " not found" });
    };
    const handler: Handler = (side, path) => {
      if (!/\/\d{40,}(\/|$)/.test(path)) return undefined;
      return side === "server" ? { status: 500, body: '{"detail":"Internal Server Error"}' } : { status: 404, body: notFound(path) };
    };
    const s = standIns({ handler });
    expect(await run([...ARGS, "--part", "lookups"], s.io)).toBe(0);
    const records = recordsOf(s.files[runFileOf(s.files)]);
    expect(records.find((r) => r.stop !== undefined)).toBeUndefined();
    const explained = records.filter((r) => r.signature === "path-integer-too-large");
    expect(explained.length).toBeGreaterThanOrEqual(3);
    // The same 500s with another body are explained by nothing: the run stops at the third.
    const t = standIns({ handler: (side, path) => (side === "server" && /\/\d{40,}(\/|$)/.test(path) ? { status: 500, body: "{}" } : handler(side, path, "", 1)) });
    expect(await run([...ARGS, "--part", "lookups"], t.io)).toBe(1);
    expect(recordsOf(t.files[runFileOf(t.files)]).find((r) => r.stop !== undefined).reason).toContain("of the server's last 20 answers were 5xx or none");
  });

  it("a run records its window at its start, and a resume keeps to the recorded window whatever --window says", async () => {
    const s = standIns({ handler: stopAt2004 });
    await run([...ARGS, "--part", "seasons"], s.io);
    const file = runFileOf(s.files);
    expect(recordsOf(s.files[file])[0]).toMatchObject({ window: "01-07" });
    // At 02:00 PT, inside the recorded 01-07 and outside the 12-18 a later reading gave.
    const later = ARGS.map((a) => (a === "01-07" ? "12-18" : a));
    const resumed = standIns({ files: { [file]: s.files[file] } });
    await run([...later, "--part", "seasons", "--resume", file], resumed.io);
    expect(resumed.out.join("\n")).toContain("the run's window 01-07 PT, recorded at its start, holds; --window 12-18 is not used");
    expect(resumed.calls.filter((c) => c.side === "server").length).toBe(162 - 13);
    expect(recordsOf(resumed.files[file]).filter((r) => r.window !== undefined).length).toBe(1);
    // At 12:00 PT, inside 12-18 but outside the recorded window: not started.
    const outside = standIns({ start: OUTSIDE, files: { [file]: s.files[file] } });
    expect(await run([...later, "--part", "seasons", "--resume", file], outside.io)).toBe(1);
    expect(outside.calls.filter((c) => c.side === "server")).toEqual([]);
    expect(outside.out.join("\n")).toContain("outside the window 01-07 PT; not started");
  });

  it("--window-override runs a resume outside its recorded window, writing the owner's note first, for that invocation only", async () => {
    const s = standIns({ handler: stopAt2004 });
    await run([...ARGS, "--part", "seasons"], s.io);
    const file = runFileOf(s.files);
    const before = recordsOf(s.files[file]).length;
    const note = "the owner, Fri 2026-12-25 09:50 PT: run now";
    // At 12:00 PT, outside the recorded 01-07.
    const over = standIns({ start: OUTSIDE, files: { [file]: s.files[file] } });
    await run([...ARGS, "--part", "seasons", "--resume", file, "--window-override", note], over.io);
    expect(over.out.join("\n")).not.toContain("not started");
    expect(over.calls.filter((c) => c.side === "server").length).toBe(162 - 13);
    const records = recordsOf(over.files[file]);
    // The note is the first line this invocation wrote, before any request's line.
    expect(records[before]).toEqual({ window_overridden: "01-07", note, time: new Date(OUTSIDE).toISOString() });
    expect(records.filter((r) => r.window !== undefined).length).toBe(1);
    expect(over.out.join("\n")).toContain(`the window 01-07 PT is overridden for this invocation, recorded in ${file}: ${note}`);
    // The note is no stop and no request line: the summary counts the earlier stop alone.
    expect(over.out.at(-1)).toContain("stops 1;");
    // A later resume without the option keeps to the recorded window again, and names the override.
    const after = standIns({ start: OUTSIDE, files: { [file]: s.files[file] + JSON.stringify(records[before]) + "\n" } });
    expect(await run([...ARGS, "--part", "seasons", "--resume", file], after.io)).toBe(1);
    expect(after.calls.filter((c) => c.side === "server")).toEqual([]);
    expect(after.out.join("\n")).toContain(`an earlier invocation ran outside the window 01-07 PT at ${new Date(OUTSIDE).toISOString()}: ${note}`);
    expect(after.out.join("\n")).toContain("outside the window 01-07 PT; not started");
  });

  it("a resume of a run file that records no window fails, naming it", async () => {
    const resumed = standIns({ files: { "old.jsonl": JSON.stringify({ stop: "synthetic-test", at: "lookups/0", reason: "x", time: "t" }) + "\n" } });
    await expect(run([...ARGS, "--resume", "old.jsonl"], resumed.io)).rejects.toThrow(/old.jsonl records no window/);
  });

  it("bursts, idle, publish and the pipeline's paths go to the test address only, and no pipeline path is ever sent to the server", async () => {
    const http = standIns();
    await run([...ARGS, "--part", "http"], http.io);
    const toServer = http.calls.filter((c) => c.side === "server" || c.side === "public");
    expect(toServer.length).toBeGreaterThan(200);
    expect(toServer.every((c) => !isPipelinePath(c.path))).toBe(true);
    // The HTTP part's side A is the primary API address.
    expect(http.calls.filter((c) => c.side === "server")).toEqual([]);
    const pipeline = http.calls.filter((c) => isPipelinePath(c.path) && c.path !== "/_row-store/main/meta");
    expect(pipeline.map((c) => `${c.side} ${c.path}`)).toEqual([
      "worker /v3/data/",
      "worker /v3/data/update_curr_year",
      "worker /v3/site/update_curr_year",
    ]);
    // The phase 3 review's finding 11: the guard is askServer's refusal, not a count that
    // could only be 0; the summary prints no such count.
    expect(http.out.join("\n")).not.toContain("pipeline paths sent to the server");

    const bursts = standIns();
    await run([...ARGS, "--part", "bursts"], bursts.io);
    expect(bursts.calls.every((c) => c.side === "worker")).toBe(true);

    const idle = standIns();
    const start = idle.now();
    expect(await run([...ARGS, "--part", "idle"], idle.io)).toBe(0);
    expect(idle.calls.every((c) => c.side === "worker")).toBe(true);
    const asked = idle.calls;
    expect(asked[2].at - asked[1].end).toBeGreaterThanOrEqual(10 * 60_000);
    expect(asked[4].at - asked[3].end).toBeGreaterThanOrEqual(10 * 60_000);
    expect(idle.now() - start).toBeGreaterThanOrEqual(20 * 60_000);
  });

  // The stand-ins answer at once; here each request stays in flight some turns of the event
  // loop (a burst's own requests 8, the second client's 1), so the requests sent together are
  // seen together and the second client asks several lookups during each burst, and every
  // answer of the test address carries the row store's timing headers, as one the row store
  // made does.
  const inFlightStandIns = (opts: Parameters<typeof standIns>[0] = {}) => {
    const store: Record<string, string> = { "x-row-store-rows-read": "1" };
    const s = standIns({ handler: (side, path, query, n) => ({ ...notFound(side, path, query, n), headers: side === "worker" ? store : {} }), ...opts });
    const inFlight = new Map<string, number>();
    const most = new Map<string, number>();
    let all = 0;
    let mostAll = 0;
    const answer = s.io.fetch;
    s.io.fetch = async (input, init) => {
      const agent = new Headers(init?.headers).get("user-agent") as string;
      inFlight.set(agent, (inFlight.get(agent) ?? 0) + 1);
      most.set(agent, Math.max(most.get(agent) ?? 0, inFlight.get(agent) as number));
      const app = agent.includes("app-client");
      if (app) mostAll = Math.max(mostAll, ++all);
      const turns = agent.endsWith("second-client") ? 1 : 8;
      for (let t = 0; t < turns; t++) await new Promise((resolve) => setTimeout(resolve, 0));
      try {
        return await answer(input, init);
      } finally {
        inFlight.set(agent, (inFlight.get(agent) as number) - 1);
        if (app) all -= 1;
      }
    };
    return { ...s, most, mostApps: () => mostAll };
  };

  it("the bursts part: the bursting client and each app client within their limit of 4 in flight, the over-limit client all at once, the second client one at a time throughout", async () => {
    const s = inFlightStandIns();
    expect(await run([...ARGS, "--part", "bursts"], s.io)).toBe(1);
    const by = (agent: string) => s.calls.filter((c) => c.headers["user-agent"] === agent);
    expect(by("statbotics-synthetic-test/1").length).toBe(165);
    for (let k = 1; k <= 4; k++) {
      expect(by(`statbotics-synthetic-test/1 app-client-${k}`).length).toBe(10);
      expect(s.most.get(`statbotics-synthetic-test/1 app-client-${k}`)).toBe(4);
    }
    // A test address that never refuses: the over-limit client goes on to the end of its supply,
    // half its budget, and no further.
    expect(by("statbotics-synthetic-test/1 over-limit-client").length).toBe(300);
    expect(s.most.get("statbotics-synthetic-test/1")).toBe(4);
    expect(s.most.get("statbotics-synthetic-test/1 over-limit-client")).toBeGreaterThanOrEqual(29);
    expect(s.most.get("statbotics-synthetic-test/1 second-client")).toBe(1);
    // The app burst: the four app clients' requests in flight together, 4 each.
    expect(s.mostApps()).toBe(16);
    // Every answer its stated status at once and from the row store: six bursts hold; the
    // over-limit client was refused nothing, which fails its burst.
    expect(s.out.join("\n")).toContain("synthetic-test: not passed: the over-limit burst: no request of the over-limit client was refused");
    expect(s.out.filter((l) => l.startsWith("synthetic-test: bursts: ")).length).toBe(7);
    expect(s.out.at(-1), s.out.filter((l) => l.includes("not passed")).slice(0, 8).join("\n")).toContain("bursts 6/7 hold;");
  });

  it("a run's bursts are made from its start, so two runs ask different requests and a resume asks its run's; a burst written whole is not asked again", async () => {
    const first = inFlightStandIns();
    await run([...ARGS, "--part", "bursts"], first.io);
    const later = inFlightStandIns({ start: INSIDE + 60_000 });
    await run([...ARGS, "--part", "bursts"], later.io);
    const asked = (s: { calls: Call[] }) => new Set(s.calls.filter((c) => c.path !== "/v3/").map((c) => `${c.path}?${c.query}`));
    const one = asked(first);
    expect([...asked(later)].filter((x) => one.has(x))).toEqual([]);
    // The run file cut after the first page burst, as a run that ended there leaves it.
    const file = runFileOf(first.files);
    const kept = first.files[file].split("\n").filter((t) => t !== "" && (!t.includes('"part":"bursts"') || burstRole(Number(JSON.parse(t).id.split("/")[1])).burst === 0));
    const resumed = inFlightStandIns({ files: { [file]: kept.join("\n") + "\n" } });
    await run([...ARGS, "--part", "bursts", "--resume", file], resumed.io);
    const bursting = resumed.calls.filter((c) => c.headers["user-agent"] === "statbotics-synthetic-test/1");
    expect(bursting.length).toBe(4 * 33);
    expect(bursting.every((c) => one.has(`${c.path}?${c.query}`))).toBe(true);
    const firstBurst = new Set(first.calls.filter((c) => c.headers["user-agent"] === "statbotics-synthetic-test/1").slice(0, 33).map((c) => `${c.path}?${c.query}`));
    expect(bursting.some((c) => firstBurst.has(`${c.path}?${c.query}`))).toBe(false);
  });

  // The test address modelled on a clock the test moves: every client's requests pass the API
  // Worker's own queue (`ClientLimits`, acting: 4 in flight, 30 s in the queue, 600 a minute),
  // then take the time `ms` gives them; the row store reads whole-table sorts one at a time
  // (its turn). So each burst is judged as production's limits would treat it, at any speed.
  function limitsFake(ms: (path: string, query: string) => number) {
    let now = INSIDE;
    let seq = 0;
    let moves = 0;
    let timers: { at: number; seq: number; fn: () => void }[] = [];
    const clock: Clock = {
      now: () => now,
      after: (wait, fn) => {
        moves += 1;
        const t = { at: now + wait, seq: seq++, fn };
        timers.push(t);
        return () => {
          timers = timers.filter((x) => x !== t);
        };
      },
    };
    const wait = (t: number) => new Promise<void>((resolve) => clock.after(t, resolve));
    const queues = new Map<string, ClientLimits>();
    const minutes = new Map<string, { minute: number; n: number }>();
    const refused = { budget: 0, queue: 0 };
    let turnFree = 0;
    const files: Record<string, string> = { "catalogue.json": JSON.stringify(sampleCatalogue) };
    const out: string[] = [];
    const io: RunnerIo = {
      readFile: async (name) => files[name],
      appendFile: async (name, text) => {
        files[name] = (files[name] ?? "") + text;
      },
      writeFile: async (name, text) => {
        files[name] = text;
      },
      secret: async () => "a-token",
      print: (line) => out.push(line),
      now: () => now,
      mono: () => now,
      sleep: wait,
      fetch: async (input, init) => {
        moves += 1;
        const url = new URL(String(input));
        if (url.pathname === "/v3/" && init?.method === undefined) return new Response("{}", { headers: { "x-statbotics-release": RELEASE } });
        const agent = new Headers(init?.headers).get("user-agent") as string;
        const queue = queues.get(agent) ?? new ClientLimits(clock, () => undefined);
        queues.set(agent, queue);
        const minute = Math.floor(now / 60_000);
        const m = minutes.get(agent);
        const perMinute = m !== undefined && m.minute === minute ? m.n + 1 : 1;
        minutes.set(agent, { minute, n: perMinute });
        const entered = await queue.enter({ client: agent, perMinute, acting: true, userAgent: agent, country: "US", asOrg: "none" });
        if (entered.outcome !== "go") {
          refused[entered.outcome === "refused-budget" ? "budget" : "queue"] += 1;
          return new Response('{"detail":"Too Many Requests"}', { status: 429 });
        }
        const query = url.search.slice(1);
        let took = ms(url.pathname, query);
        // A whole-table sort (a metric and no filter) waits for the row store's turn.
        if (/^metric=/.test(query)) {
          turnFree = Math.max(now, turnFree) + took;
          took = turnFree - now;
        }
        await wait(took);
        queue.leave(entered.ticket as string, { durationMs: took, storeWaitMs: took, bulk: /limit=1000(&|$)/.test(query), storeRetries: 0 });
        moves += 1;
        return new Response("[]", { status: 200, headers: { "content-type": "application/json", "x-row-store-rows-read": "1" } });
      },
    };
    // Runs `p` to its end: lets every turn of work run, then moves the clock to the next timer.
    async function drive<T>(p: Promise<T>): Promise<T> {
      let settled = false;
      p.then(
        () => (settled = true),
        () => (settled = true),
      );
      for (;;) {
        let still = 0;
        for (let turns = 0; !settled && turns < 10_000; turns++) {
          const before = moves;
          await new Promise((resolve) => setTimeout(resolve, 0));
          still = moves === before ? still + 1 : 0;
          if (still >= 3 && timers.length > 0) break;
        }
        if (settled) return p;
        timers.sort((a, b) => a.at - b.at || a.seq - b.seq);
        const due = timers[0];
        if (due === undefined) throw new Error("the run waits on nothing");
        now = Math.max(now, due.at);
        for (const t of timers.filter((x) => x.at <= now)) {
          timers = timers.filter((x) => x !== t);
          t.fn();
        }
      }
    }
    return { io, out, files, refused, drive };
  }

  const recordsOfBursts = (files: Record<string, string>) =>
    recordsOf(files[runFileOf(files)]).filter((r) => r.part === "bursts") as RunLine[];

  it("against the limits on a fast row store, every burst lasts long enough to be judged and the over-limit client is refused by the queue alone", async () => {
    // Pages 150 ms, a team's matches 60 ms, a whole-table sort 400 ms: the app burst's own
    // requests end in about 0.3 s and the over-limit burst's first 29 within 5 s, which once left
    // the second client 2 lookups and the over-limit client no refusal.
    const f = limitsFake((path, query) => (/^metric=/.test(query) ? 400 : /limit=1000/.test(query) ? 150 : 60));
    const code = await f.drive(run([...ARGS, "--part", "bursts"], f.io));
    expect(f.out.filter((l) => l.includes("not passed")), f.out.filter((l) => l.startsWith("synthetic-test: bursts: ")).join("\n")).toEqual([]);
    expect(code).toBe(0);
    expect(f.out.at(-1)).toContain("bursts 7/7 hold;");
    expect(f.refused.budget).toBe(0);
    const records = recordsOfBursts(f.files);
    const role = (r: RunLine) => burstRole(Number(r.id.split("/")[1]));
    // The app burst went on from its supply until the second client had 5 lookups.
    const appSecond = records.filter((r) => role(r).burst === 5 && role(r).client === "second");
    expect(appSecond.length).toBeGreaterThanOrEqual(5);
    expect(records.some((r) => role(r).client === "app" && role(r).more)).toBe(true);
    // The over-limit client sent more than its 29 as its answers came, and each refusal came
    // after its 30 s in the queue.
    const over = records.filter((r) => role(r).client === "over-limit");
    expect(over.length).toBeGreaterThan(29);
    expect(over.length).toBeLessThanOrEqual(300);
    const refusals = over.filter((r) => r.b.status === 429);
    expect(refusals.length).toBeGreaterThan(0);
    expect(refusals.every((r) => r.b.end_ms >= 30_000)).toBe(true);
  });

  it("against the limits on a slow row store too: the bursts hold by the same rules", async () => {
    // Pages 900 ms, a team's matches 300 ms, a whole-table sort 3 s (as on Thu 2026-12-24).
    const f = limitsFake((path, query) => (/^metric=/.test(query) ? 3_000 : /limit=1000/.test(query) ? 900 : 300));
    const code = await f.drive(run([...ARGS, "--part", "bursts"], f.io));
    expect(f.out.filter((l) => l.includes("not passed"))).toEqual([]);
    expect([code, f.refused.budget]).toEqual([0, 0]);
  });

  it("the over-limit client keeps more waiting than its queue can let through in 30 s at the rate its answers come", () => {
    expect(overLimitWaiting(2.5)).toBe(150);
    expect(overLimitWaiting(0.9)).toBe(54);
  });

  describe("the bursts part's verdict", () => {
    const allLines = generate("production", sampleCatalogue as unknown as Catalogue, schemaJson as unknown as Schema);
    const burstLines = allLines.filter((l) => l.part === "bursts");
    const role = (r: { id: string }) => burstRole(Number(r.id.split("/")[1]));
    const STORE: [string, string][] = [["x-row-store-rows-read", "1000"]];
    // One answer: its status, its time, when it was sent from its burst's start, and whether
    // the row store made it (else the cache gave it: no timing headers).
    const answered = (l: RequestLine, status: number, ms: number, startedMs: number, store = true, burstAt = "2026-12-22T19:00:00.000Z"): RunLine => ({
      id: l.id, part: "bursts", method: "GET", path: l.path, query: l.query, sides: "worker", a: null,
      b: { status, headers: store ? STORE : [], sha256: "", headers_ms: ms, end_ms: ms }, class: "asked",
      bulk: /(^|&)limit=1000(&|$)/.test(l.query), burst_at: burstAt, started_ms: startedMs,
    });
    // As the bursts would read on a Worker that keeps every line: the bursting client's pages
    // 1.2 s, sent in rounds 1.2 s apart; the app clients' pages 1.2 s and team's matches 0.4 s; the
    // over-limit client's requests alternately answered after 12 s and refused after 30.4 s;
    // the second client's first 80 lookups, one every 0.4 s, 0.3 s each, the rest not asked.
    const good = (): RunLine[] => {
      const out: RunLine[] = [];
      const seen = new Map<string, number>();
      for (const l of burstLines) {
        const { burst, client, more } = role(l);
        // The own clients' supplies not needed: not asked.
        if (more) continue;
        const j = seen.get(`${burst} ${client}`) ?? 0;
        seen.set(`${burst} ${client}`, j + 1);
        if (client === "second") {
          if (j < 80) out.push(answered(l, 200, 300, 400 * j));
        } else if (client === "over-limit") out.push(j % 2 === 1 ? answered(l, 429, 30_400, 0) : answered(l, 200, 12_000, 0));
        else out.push(answered(l, 200, /limit=1000/.test(l.query) ? 1_200 : 400, 1_200 * Math.floor(j / 16)));
      }
      return out;
    };
    // The records with the picked ones answered anew (status null: their own; ms null: their own).
    const changed = (records: RunLine[], pick: (client: string, burst: number, r: RunLine) => boolean, status: number | null, ms: number | null, store = true) =>
      records.map((r) => {
        if (!pick(role(r).client, role(r).burst, r)) return r;
        const l = burstLines.find((x) => x.id === r.id) as RequestLine;
        return answered(l, status ?? r.b.status, ms ?? r.b.end_ms, r.started_ms ?? 0, store);
      });
    const firstOf = (client: string, burst: number) => good().find((r) => role(r).client === client && role(r).burst === burst) as RunLine;
    const judge = (records: RunLine[]) => judgeBursts(records, burstLines, true);

    it("a Worker that keeps every line: all seven bursts hold, each reported, and a run of the part passes", () => {
      const v = judge(good());
      expect(v.failures).toEqual([]);
      expect(v.holds).toBe(7);
      expect(v.report.length).toBe(7);
      expect(v.report[0]).toBe(
        "bursts: page burst 1: bursting client 33 pages within its limit of 4 in flight, 33 as stated, 33 from the row store, pages median 1.20 s, max 1.20 s, 0 over 5.00 s; " +
          "second client 80 lookups, 80 from the row store, max 0.30 s, 99th 0.30 s, 0 refused, the last ending at 31.90 s of 3.60 s; holds",
      );
      expect(v.report[6]).toContain("over-limit client 29 requests (29 at once, 0 more as its answers came), 15 × 200 (median 12.00 s, max 12.00 s, not judged), 14 × 429 after 30.40 s to 30.40 s;");
      const s = summarise(good(), allLines, ["bursts"]);
      expect([s.pass, s.failures]).toEqual([true, []]);
      expect(s.line).toContain("bursts 7/7 hold;");
    });

    it("the bursting client: a page over 5 s, a page refused however fast, a page of another status, or a page not asked fails its burst", () => {
      const p = firstOf("bursting", 0);
      expect(judge(changed(good(), (_c, _b, r) => r.id === p.id, null, 5_200)).failures).toEqual(["page burst 1: 1 of the bulk pages over 5.00 s, the slowest 5.20 s"]);
      const q = firstOf("bursting", 2);
      expect(judge(changed(good(), (_c, _b, r) => r.id === q.id, 429, 50)).failures).toEqual([`page burst 3: the bursting client's ${q.id} answered 429, not 200 (refused within its limits)`]);
      const five = judge(changed(good(), (_c, _b, r) => r.id === q.id, 500, 50));
      expect([five.holds, five.failures]).toEqual([6, [`page burst 3: the bursting client's ${q.id} answered 500, not 200`]]);
      const missing = judge(good().filter((r) => r.id !== p.id));
      expect(missing.failures).toEqual(["page burst 1: 1 of its 33 own requests not asked"]);
    });

    it("an answer from the cache is judged by its time too; too few from the row store, of each kind, fails the burst", () => {
      const pages = good().filter((r) => role(r).client === "bursting" && role(r).burst === 1).map((r) => r.id);
      // Three of the 33 from the cache: the other 30 are enough. A slow one still fails.
      expect(judge(changed(good(), (_c, _b, r) => pages.slice(0, 3).includes(r.id), null, 50, false)).failures).toEqual([]);
      expect(judge(changed(good(), (_c, _b, r) => pages.slice(0, 1).includes(r.id), null, 9_000, false)).failures).toEqual(["page burst 2: 1 of the bulk pages over 5.00 s, the slowest 9.00 s"]);
      expect(judge(changed(good(), (_c, _b, r) => pages.slice(0, 4).includes(r.id), null, 50, false)).failures).toEqual([
        "page burst 2: only 29 of its 33 bulk pages came from the row store; at least 30 are needed to judge",
      ]);
      // The app burst: its 4 bulk pages all from the cache, though 36 of its 40 requests came from the row store.
      expect(judge(changed(good(), (c, _b, r) => c === "app" && r.bulk, null, 50, false)).failures).toEqual([
        "the app burst: only 0 of its 4 bulk pages came from the row store; at least 4 are needed to judge",
      ]);
      // The second client's lookups from the cache: never enough to judge.
      const cached = judge(changed(good(), (c, b) => c === "second" && b === 3, null, null, false));
      expect(cached.failures).toEqual(["page burst 4: only 0 of the second client's 80 lookups came from the row store; at least 72 are needed to judge"]);
    });

    it("the second client: one lookup over 2 s fails its burst, however many lookups the burst holds", () => {
      // 150 lookups in the over-limit burst, one of them 15 s: the 99th percentile would leave it out.
      const many = good().filter((x) => !(role(x).client === "second" && role(x).burst === 6));
      const supply = burstLines.filter((l) => role(l).client === "second" && role(l).burst === 6).slice(0, 150);
      const looked = supply.map((l, j) => answered(l, 200, j === 70 ? 15_000 : 300, 220 * j));
      expect(judge([...many, ...looked]).failures).toEqual(["the over-limit burst: the second client's slowest lookup 15.00 s, over 2.00 s (99th 0.30 s)"]);
      expect(judge([...many, ...looked.map((r) => ({ ...r, b: { ...r.b, end_ms: 300, headers_ms: 300 } }))]).failures).toEqual([]);
    });

    it("the second client: a lookup refused however fast, or of another status, a lookup over 2 s, or too few fail the burst, every burst included", () => {
      const r = firstOf("second", 1);
      expect(judge(changed(good(), (_c, _b, x) => x.id === r.id, 429, 40)).failures).toEqual([`page burst 2: the second client's ${r.id} answered 429, not 200 (refused within its limits)`]);
      const zero = firstOf("second", 5);
      expect(judge(changed(good(), (_c, _b, x) => x.id === zero.id, 0, 60_000)).failures).toEqual([`the app burst: the second client's ${zero.id} answered 0, not 200`]);
      expect(judge(changed(good(), (c, b) => c === "second" && b === 0, null, 2_500)).failures).toEqual(["page burst 1: the second client's slowest lookup 2.50 s, over 2.00 s (99th 2.50 s)"]);
      expect(judge(changed(good(), (c, b) => c === "second" && b === 6, null, 2_500)).failures).toContain("the over-limit burst: the second client's slowest lookup 2.50 s, over 2.00 s (99th 2.50 s)");
      // A page burst in which the second client asked 3 lookups: too few to judge.
      const few = good().filter((x) => !(role(x).client === "second" && role(x).burst === 2 && (x.started_ms as number) >= 3 * 400));
      expect(judge(few).failures).toContain("page burst 3: only 3 of the second client's 3 lookups came from the row store; at least 5 are needed to judge");
    });

    it("the second client must keep asking until the burst's last answer: lookups that stop early fail the burst", () => {
      // The over-limit burst's refusals end at 30.4 s; its second client stopped after 10 lookups (4.3 s).
      const short = good().filter((x) => !(role(x).client === "second" && role(x).burst === 6 && (x.started_ms as number) >= 10 * 400));
      expect(judge(short).failures).toContain("the over-limit burst: the second client's last lookup ended at 3.90 s, before the burst's last answer at 30.40 s");
    });

    it("the app burst: an app client's page over 5 s, its team's matches over 2 s at the 99th percentile, or one refused fails the burst", () => {
      const page = good().find((x) => role(x).client === "app" && x.bulk) as RunLine;
      expect(judge(changed(good(), (_c, _b, x) => x.id === page.id, null, 5_100)).failures).toEqual(["the app burst: 1 of the bulk pages over 5.00 s, the slowest 5.10 s"]);
      expect(judge(changed(good(), (c, _b, x) => c === "app" && !x.bulk, null, 2_200)).failures).toEqual(["the app burst: the ordinary requests' 99th 2.20 s, over 2.00 s"]);
      const look = good().find((x) => role(x).client === "app" && !x.bulk) as RunLine;
      expect(judge(changed(good(), (_c, _b, x) => x.id === look.id, 429, 30)).failures).toEqual([`the app burst: an app client's ${look.id} answered 429, not 200 (refused within its limits)`]);
    });

    it("the over-limit client: a refusal after its 30 s is the expected one; one sooner, none, or another status fails", () => {
      const o = firstOf("over-limit", 6);
      expect(judge(changed(good(), (_c, _b, x) => x.id === o.id, 429, 30_000)).failures).toEqual([]);
      expect(judge(changed(good(), (_c, _b, x) => x.id === o.id, 429, 29_500)).failures).toEqual([`the over-limit burst: the over-limit client's ${o.id} was refused after 29.50 s, before its 30.00 s in the limits' queue`]);
      // Every request answered, however slowly: not judged by its time, but nothing was refused.
      expect(judge(changed(good(), (c) => c === "over-limit", 200, 20_000)).failures).toEqual(["the over-limit burst: no request of the over-limit client was refused (29 sent, at most 300, half its budget)"]);
      expect(judge(changed(good(), (_c, _b, x) => x.id === o.id, 503, 1_000)).failures).toEqual([`the over-limit burst: the over-limit client's ${o.id} answered 503, neither 200 nor 429`]);
    });

    it("a burst asked again is judged by its latest start", () => {
      const older = changed(good(), (c, b) => c === "bursting" && b === 0, 429, 50).map((r) => (role(r).burst === 0 ? { ...r, burst_at: "2026-12-22T18:00:00.000Z" } : r));
      expect(judge(older).holds).toBe(6);
      expect(judge([...older, ...good().filter((r) => role(r).burst === 0)]).failures).toEqual([]);
    });

    it("an idle answer refused, however fast, is over its line", () => {
      const idle = allLines.filter((l) => l.part === "idle").map((l, i) => ({ ...answered(l, i === 3 ? 429 : 200, 30, 0), part: "idle" as const }));
      expect(summarise(idle, allLines, ["idle"]).failures).toEqual(["an idle answer over its line"]);
      expect(summarise(idle.map((r) => ({ ...r, b: { ...r.b, status: 200 } })), allLines, ["idle"]).failures).toEqual([]);
    });
  });

  // Meta reads: two with no publish, three with publish 4 open, then 4 in force.
  const onePublish = (n: number): Meta => (n <= 2 ? { in_force: 3, writing: null } : n <= 5 ? { in_force: 3, writing: 4 } : { in_force: 4, writing: null });
  // The catalogue's lettered teams are teams whose `/v3/team/{t}` the server answers 404
  // (make-catalogue.ts): the stand-ins answer them so.
  const lettered = sampleCatalogue.teams.lettered.map((t) => `/v3/team/${t}`);
  const notFound: Handler = (side, path) => (lettered.includes(path) ? { status: 404, body: '{"detail":"not found"}' } : undefined);

  it("the publish part: while a publish is open 20 lookups and 5 bulk pages; a request asked again of both sides 6 s after its commit and again at the cache's bound", async () => {
    const s = standIns({ meta: onePublish, handler: notFound });
    expect(await run([...ARGS, "--part", "publish"], s.io)).toBe(0);
    const records = recordsOf(s.files[runFileOf(s.files)]).filter((r) => r.class !== undefined);
    expect(records.length).toBe(27);
    expect(records.every((r) => r.publish === 4)).toBe(true);
    expect(records.slice(0, 25).every((r) => r.a === null)).toBe(true);
    expect(records[25]).toMatchObject({ id: "publish/25@4", class: "equal" });
    expect(records[26]).toMatchObject({ id: "publish/25@4/bound", class: "equal" });
    expect(records[25].after_commit_ms).toBeGreaterThanOrEqual(6_000);
    expect(records[25].after_commit_ms).toBeLessThan(IN_FORCE_MAX_AGE_MS);
    expect(records[26].after_commit_ms).toBeGreaterThanOrEqual(IN_FORCE_MAX_AGE_MS);
    // The check at the start asks each distinct request of the part's 26 lines once (14 over
    // the sample catalogue: its teams repeat in the 20 lookups); then the two reads.
    expect(s.calls.filter((c) => c.side === "server").length).toBe(16);
    expect(s.out.at(-1)).toContain("publishes 1 seen");
    expect(s.out.at(-1)).toContain("verdict pass");
  });

  describe("the read after a commit, against the cache's bound (the run of Fri 2026-12-25, publish/25@98)", () => {
    const row = (count: number) => JSON.stringify([{ team: 254, year: 2027, epa: { ranks: { country: { team_count: count } } } }]);
    // The answers to the request, call by call. Both sides answer publish 97's at the check
    // that starts the run; the server then answers publish 98's. The test address: the check,
    // the ask before any publish and the previous publish's answer when 98 opens (calls 1 to
    // 3), then as `later` says (call 4 is the read 6 s after the commit).
    const handler = (later: (n: number) => string): Handler => (side, path, query, n) => {
      if (path === "/_compare/sort-values") return { body: JSON.stringify({ values: { "254_2027": 30 } }) };
      if (path === "/v3/team_years") return { body: side === "server" ? (n === 1 ? row(2987) : row(2988)) : n <= 3 ? row(2987) : later(n) };
      return notFound(side, path, query, n);
    };
    // Publish 97 in force from the run's start; publish 98 opens 40.7 s in and stays open for
    // `length` ms: the previous publish's answer is asked when 98 is seen opening.
    const publishRun = (later: (n: number) => string, length = 3_000) => {
      let clock = (): number => 0;
      const open = INSIDE + 40_700;
      const meta = (): Meta => {
        const t = clock();
        return t < open ? { in_force: 97, writing: null } : t < open + length ? { in_force: 97, writing: 98 } : { in_force: 98, writing: null };
      };
      const s = standIns({ meta, handler: handler(later) });
      clock = s.now;
      return s;
    };

    it("the previous publish's answer 6 s after the commit is equal by design; the new publish's at the bound passes", async () => {
      const s = publishRun((n) => (n === 4 ? row(2987) : row(2988)));
      expect(await run([...ARGS, "--part", "publish"], s.io)).toBe(0);
      const records = recordsOf(s.files[runFileOf(s.files)]).filter((r) => r.class !== undefined);
      expect(records.find((r) => r.id === "publish/25@98/previous")).toMatchObject({ class: "asked", a: null });
      expect(records.find((r) => r.id === "publish/25@98")).toMatchObject({ class: "unstable", evidence: "publish" });
      expect(records.find((r) => r.id === "publish/25@98/bound")).toMatchObject({ class: "equal" });
      expect(s.out.join("\n")).toContain("the previous publish's answer");
      expect(s.out.at(-1)).toContain("verdict pass");
    });

    it("the previous publish's answer still given at the bound is a Worker defect", async () => {
      const s = publishRun(() => row(2987));
      expect(await run([...ARGS, "--part", "publish"], s.io)).toBe(1);
      const records = recordsOf(s.files[runFileOf(s.files)]).filter((r) => r.class !== undefined);
      expect(records.find((r) => r.id === "publish/25@98")).toMatchObject({ class: "unstable", evidence: "publish" });
      expect(records.find((r) => r.id === "publish/25@98/bound")).toMatchObject({ class: "worker_defect", again: 3 });
      expect(s.out.at(-1)).toContain("verdict fail");
    });

    it("a publish open for half a second, between two of the 2 s reads, is seen while the run waits in the publish part", async () => {
      // The publish of the current-season cycle of Fri 2026-12-25 15:44 PT: `send_s` 0.9 s,
      // open between two of the watch's reads 2 s apart, so the run never saw it.
      const s = publishRun((n) => (n === 4 ? row(2987) : row(2988)), 500);
      expect(await run([...ARGS, "--part", "publish"], s.io)).toBe(0);
      expect(s.out.at(-1)).toContain("publishes 1 seen");
    });

    it("an answer older than the previous publish's within the bound is a Worker defect", async () => {
      const s = publishRun((n) => (n === 4 ? row(2986) : row(2988)));
      expect(await run([...ARGS, "--part", "publish"], s.io)).toBe(1);
      const records = recordsOf(s.files[runFileOf(s.files)]).filter((r) => r.class !== undefined);
      expect(records.find((r) => r.id === "publish/25@98")).toMatchObject({ class: "worker_defect" });
      expect(s.out.join("\n")).toContain("older than the previous publish");
    });
  });


  it("the publish part's request asked again after the commit is judged as every other part's: the row store's sort values, then asking again", async () => {
    // publish/25@53, @54 and @56 of the run of Sun 2026-12-20: rows 47 and 48 of
    // `/v3/team_years?year=2027&metric=epa&limit=100` swapped, both of `epa` 15.53 in the row
    // store (scaled down to four rows here). A team year's `epa` is an object, so the sort
    // value is the row store's, read from the test address.
    const ty = (t: number, epa: number) => ({ team: t, year: 2027, epa: { total_points: { mean: epa } } });
    const server = [ty(1, 20), ty(4481, 15.53), ty(341, 15.53), ty(2, 3)];
    const worker = [ty(1, 20), ty(341, 15.53), ty(4481, 15.53), ty(2, 3)];
    const values: Record<string, number> = { "1_2027": 20, "4481_2027": 15.53, "341_2027": 15.53, "2_2027": 3 };
    const handler: Handler = (side, path, query) => {
      if (path === "/_compare/sort-values") {
        const keys = new URLSearchParams(query).getAll("key");
        return { body: JSON.stringify({ values: Object.fromEntries(keys.map((k) => [k, values[k]])) }) };
      }
      if (path === "/v3/team_years") return { body: JSON.stringify(side === "server" ? server : worker) };
      return notFound(side, path, query, 1);
    };
    const s = standIns({ meta: onePublish, handler });
    expect(await run([...ARGS, "--part", "publish"], s.io)).toBe(0);
    const last = recordsOf(s.files[runFileOf(s.files)]).filter((r) => r.class !== undefined).at(-1);
    expect(last).toMatchObject({ id: "publish/25@4/bound", class: "ties", publish: 4 });
    expect(s.calls.some((c) => c.path === "/_compare/sort-values")).toBe(true);
    expect(s.out.at(-1)).toContain("verdict pass");

    // A difference at the bound that does not go away is asked again three times, as in every
    // other part.
    const t = standIns({ meta: onePublish, handler: (side, path, query, n) => (path === "/v3/team_years" && side === "worker" && n > 1 ? { body: '{"x":1}' } : notFound(side, path, query, n)) });
    expect(await run([...ARGS, "--part", "publish"], t.io)).toBe(1);
    const again = recordsOf(t.files[runFileOf(t.files)]).filter((r) => r.class !== undefined).at(-1);
    expect(again).toMatchObject({ id: "publish/25@4/bound", class: "worker_defect", again: 3, publish: 4 });
    // The check at the start, the read 6 s after the commit, then the read at the bound and its
    // three asks again.
    expect(t.calls.filter((c) => c.side === "server" && c.path === "/v3/team_years").length).toBe(6);
  });

  it("the publish part's lookups of the catalogue's lettered teams answer 404, as the catalogue was made; any other status during a publish fails the verdict", async () => {
    // /v3/team/70990 and /69473 in the run of Sun 2026-12-20, each 404 at both sides in the
    // lookups part (lookups/47 and /48).
    const s = standIns({ meta: onePublish, handler: notFound });
    expect(await run([...ARGS, "--part", "publish"], s.io)).toBe(0);
    const records = recordsOf(s.files[runFileOf(s.files)]).filter((r) => r.class !== undefined);
    expect(records.filter((r) => r.b.status === 404).length).toBeGreaterThan(0);
    expect(s.out.at(-1)).toContain("verdict pass");
    // A team answering 404 during the publish, though it answered 200 when the run began,
    // fails it (the check at the start asks each line once, so the second ask is the publish's).
    const famous = standIns({ meta: onePublish, handler: (side, path, query, n) => (path === "/v3/team/254" && side === "worker" && n > 1 ? { status: 404 } : notFound(side, path, query, n)) });
    expect(await run([...ARGS, "--part", "publish"], famous.io)).toBe(1);
    expect(famous.out.join("\n")).toContain("a publish's answer not its expected status within its line");
  });

  describe("the catalogue checked against production before a run asks anything else", () => {
    // Fri 2026-12-25 16:21 PT: the catalogue's team with no events was team 0, gone from the
    // teams table since it was made; /v3/team/0 answered 404 at both sides where the publish
    // part's lines stated 200, and the run failed at its end after a recompute had been spent.
    it("a line whose answer at both sides is not the status it states: the run refuses to start, naming it", async () => {
      const stale = standIns({ meta: onePublish, handler: (side, path, query, n) => (path === "/v3/team/254" ? { status: 404 } : notFound(side, path, query, n)) });
      await expect(run([...ARGS, "--part", "publish"], stale.io)).rejects.toThrow(/the catalogue is stale.*\/v3\/team\/254.*make synthetic-catalogue/s);
      expect(stale.metaReads()).toBe(0);
    });

    it("a line the two sides answer differently: the run refuses to start", async () => {
      const differ = standIns({ meta: onePublish, handler: (side, path, query, n) => (path === "/v3/team_years" && side === "worker" ? { body: '{"x":1}' } : notFound(side, path, query, n)) });
      await expect(run([...ARGS, "--part", "publish"], differ.io)).rejects.toThrow(/the catalogue is stale.*\/v3\/team_years/s);
    });

    it("every line of the publish part is asked once of the server's own address and the test address, the server paced", async () => {
      const s = standIns({ meta: onePublish, handler: notFound });
      expect(await run([...ARGS, "--part", "publish"], s.io)).toBe(0);
      const lines = generate("production", sampleCatalogue as unknown as Catalogue, schemaJson as unknown as Schema).filter((l) => l.part === "publish");
      const server = s.calls.filter((c) => c.side === "server");
      for (const l of lines) expect(server.some((c) => c.path === l.path && c.query === l.query), `${l.path}?${l.query}`).toBe(true);
      expect(s.maxInFlight()).toBe(1);
    });
  });

  it("the verdict over the publish part of the run of Sun 2026-12-20: its lookups of lettered teams' 404s are their expected status", async () => {
    // The run's 78 publish lines (publishes 53, 54 and 56), cut from its run file, against
    // the lines generated from the checked-in catalogue that run used.
    const text = await nightPublish["./night-2026-12-20/publish.jsonl"]();
    const records = text.split("\n").filter((l) => l !== "").map((l) => JSON.parse(l) as RunLine);
    const lines = generate("production", productionCatalogue as unknown as Catalogue, schemaJson as unknown as Schema);
    expect(records.filter((r) => r.b.status === 404).map((r) => r.path).sort()).toEqual([...Array(6).fill("/v3/team/69473"), ...Array(6).fill("/v3/team/70990")]);
    const failures = (rs: RunLine[]) => summarise(rs, lines, ["publish"]).failures;
    // As recorded, the three later reads are Worker defects: the verdict names them alone.
    expect(failures(records)).toEqual(["3 Worker defects", "a publish's answer not its expected status within its line, or its read after the commit not the new publish's by the cache's bound"]);
    // With the three later reads relabelled by hand as equal under ties (what the night's
    // sort values, 15.53 for both teams 4481 and 341, show; the run file keeps no bodies, so
    // the runner's judging of them is shown by the scaled-down test above, not here), the
    // verdict passes, the lettered teams' 404s included.
    const judged = records.map((r) => (r.class === "worker_defect" ? { ...r, class: "ties" as const } : r));
    expect(failures(judged)).toEqual([]);
  });

  it("a walk with no metric of a list the server's plan orders is order undefined when the server's pages disagree with its own whole list", async () => {
    // walks/2278 to /2284 of the run of Sun 2026-12-20, `/v3/team_events?district=norcal`:
    // both sides the same rows; the server's pages 2027's rows first, not overlapping; its
    // own whole list (1,000 a page) in another sequence; the API Worker's pages its whole list.
    const rows = Array.from({ length: 250 }, (_, i) => ({ team: 1000 + i, event: i < 120 ? "2026cafr" : "2027cafr", year: i < 120 ? 2026 : 2027 }));
    const serverPages = [...rows.slice(120), ...rows.slice(0, 120)];
    const serverWhole = [...rows.slice(120).reverse(), ...rows.slice(0, 120)];
    const norcal = (serverWholeList: typeof rows, workerRows: typeof rows): Handler => (side, path, query) => {
      if (path !== "/v3/team_events" || !/^district=norcal&/.test(query) || query.includes("metric=")) return undefined;
      const p = new URLSearchParams(query);
      const offset = Number(p.get("offset"));
      const limit = Number(p.get("limit"));
      const list = side === "worker" ? workerRows : limit === 1000 ? serverWholeList : serverPages;
      return { body: JSON.stringify(list.slice(offset, offset + limit)) };
    };
    const classes = async (serverWholeList: typeof rows, workerRows = rows) => {
      const s = standIns({ handler: norcal(serverWholeList, workerRows) });
      await run([...ARGS, "--part", "walks"], s.io);
      const walk = recordsOf(s.files[runFileOf(s.files)]).filter((r) => r.path === "/v3/team_events" && /^district=norcal&limit=100&offset=\d+$/.test(r.query));
      return { s, walk };
    };
    const { s, walk } = await classes(serverWhole);
    // Four pages planned (the catalogue's 330 rows); the last, past the 250 rows, empty on
    // both sides and equal.
    expect(walk.map((r) => r.class)).toEqual(["order_undefined", "order_undefined", "order_undefined", "equal"]);
    // The server's whole list asked through its pacing, one request at a time.
    expect(s.calls.filter((c) => c.side === "server" && c.query === "district=norcal&limit=1000&offset=0").length).toBe(1);
    expect(s.maxInFlight()).toBe(1);
    // The server's whole list in the sequence of its own pages: the API Worker's other order
    // is its defect.
    const held = await classes(serverPages);
    expect(held.walk.filter((r) => r.class === "worker_defect").length).toBeGreaterThan(0);
    expect(held.walk.some((r) => r.class === "order_undefined")).toBe(false);
    // The API Worker's rows with the server's keys and another value: its defect, on every
    // page that differs (the review of PR 134).
    const wrong = await classes(serverWhole, rows.map((r) => (r.team === 1000 ? { ...r, year: 1999 } : r)));
    expect(wrong.walk.map((r) => r.class)).toEqual(["worker_defect", "worker_defect", "worker_defect", "equal"]);
  });

  it("the legacy slice's slash redirects: the legacy side's location names the legacy address, the test address's its own", async () => {
    const redirect: Handler = (side, path) => {
      if (!path.endsWith("/") || path === "/") return undefined;
      const host = side === "legacy" ? "legacy.invalid" : "worker.invalid";
      return { status: 307, body: "", headers: { location: `https://${host}${path.slice(0, -1)}`, "content-type": "text/html" } };
    };
    const s = standIns({ handler: redirect });
    expect(await run([...ARGS, "--part", "http-legacy"], s.io)).toBe(0);
    const redirects = recordsOf(s.files[runFileOf(s.files)]).filter((r) => r.b?.status === 307);
    expect(redirects.length).toBeGreaterThan(0);
    expect(redirects.every((r) => r.class === "equal")).toBe(true);
    expect(s.out.at(-1)).toContain("legacy 264/264 equal");
    // The legacy side naming the test address is a Worker defect.
    const wrong = standIns({ handler: (side, path, q, n) => {
      const a = redirect(side, path, q, n);
      return a === undefined ? a : { ...a, headers: { ...a.headers, location: `https://worker.invalid${path.slice(0, -1)}` } };
    } });
    expect(await run([...ARGS, "--part", "http-legacy"], wrong.io)).toBe(1);
  });

  it("the legacy slice goes through the legacy stand-in with the forward-test headers, paced", async () => {
    const s = standIns({ handler: (side) => (side === "legacy" ? { ms: 100 } : undefined) });
    const code = await run([...ARGS, "--part", "http-legacy"], s.io);
    expect(code, s.out.join("\n")).toBe(0);
    const legacy = s.calls.filter((c) => c.side === "legacy");
    expect(legacy.length).toBe(264);
    for (const c of legacy) {
      expect(c.headers["x-statbotics-forward-test"]).toBe(COPY_TOKEN);
      expect(c.headers["x-statbotics-forward-target"]).toBe("test");
    }
    const direct = s.calls.filter((c) => c.side === "worker");
    expect(direct.length).toBe(264);
    expect(direct.every((c) => c.headers["x-statbotics-forward-test"] === undefined)).toBe(true);
    expect(s.calls.some((c) => c.side === "server" || c.side === "public")).toBe(false);
    expect(s.out.at(-1)).toContain("legacy 264/264 equal");
    // Paced as side A is: after each answer of the legacy address, twice its time and at
    // least MIN_PAUSE_MS before the next request, so the runner's client stays within the API
    // Worker's limit of 600 requests a minute at the test address (each line asks it twice:
    // forwarded and directly).
    for (let i = 1; i < legacy.length; i++) {
      const before = legacy[i - 1];
      expect(legacy[i].at - before.end).toBeGreaterThanOrEqual(Math.max(MIN_PAUSE_MS, 2 * (before.end - before.at)));
    }
    for (const c of legacy) expect(2 * legacy.filter((d) => d.at >= c.at && d.at < c.at + 60_000).length).toBeLessThanOrEqual(600);
    // The token is in headers only: never printed, never in the run file.
    expect(s.out.join("\n")).not.toContain(COPY_TOKEN);
    expect(s.files[runFileOf(s.files)]).not.toContain(COPY_TOKEN);
  });

  it("the summary line, the run file and the exit status", async () => {
    const s = standIns({ handler: (side, path, query) => (side === "worker" && query === "year=2010" && path === "/v3/events" ? { body: '{"x":1}' } : undefined) });
    expect(await run([...ARGS, "--part", "seasons"], s.io)).toBe(1);
    const file = runFileOf(s.files);
    expect(file).toMatch(/synthetic-runs\/20261218T100000Z-abcdef012345\.jsonl$/);
    const [window, ...records] = recordsOf(s.files[file]);
    expect(window).toMatchObject({ window: "01-07" });
    expect(records.length).toBe(162);
    const bad = records.find((r) => r.query === "year=2010" && r.path === "/v3/events");
    expect(bad).toMatchObject({ class: "worker_defect", again: 3, sides: "both" });
    expect(bad.a.sha256).toMatch(/^[0-9a-f]{64}$/);
    expect(bad.b.status).toBe(200);
    expect(s.out.some((l) => l.startsWith("worker-defect seasons/"))).toBe(true);
    expect(s.out.at(-1)).toBe(
      "synthetic-test: 162 lines, 161 equal, 0 equal under ties, 0 order undefined at the server, 0 server defect, " +
        "0 unstable (0 publish, 0 server varies), 1 Worker defect; 1 asked again; legacy 0/0 equal; bursts 0/0 hold; " +
        "publishes 0 seen; stops 0; verdict fail",
    );
    // A pass exits 0.
    const ok = standIns();
    expect(await run([...ARGS, "--part", "seasons"], ok.io)).toBe(0);
    expect(ok.out.at(-1)).toMatch(/verdict pass$/);
  });

  it("an unstable line with the evidence of a publish is no Worker defect", async () => {
    let metas = 0;
    const s = standIns({
      meta: () => ({ in_force: ++metas > 20 ? 5 : 4, writing: null }),
      handler: (side, path, query, n) => (side === "worker" && path === "/v3/events" && query === "year=2005" && n === 1 ? { body: '{"old":1}' } : undefined),
    });
    expect(await run([...ARGS, "--part", "seasons"], s.io)).toBe(0);
    expect(s.out.at(-1)).toContain("1 unstable (1 publish, 0 server varies), 0 Worker defect; 1 asked again");
  });

  it("a walk is asked page by page, further while a page is full, and judged whole", async () => {
    const catalogue = { ...sampleCatalogue, walk_scopes: { ...sampleCatalogue.walk_scopes, year: { query: "", rows: 0 } } };
    const rows = (offset: number, limit: number, total: number) =>
      JSON.stringify(Array.from({ length: Math.max(0, Math.min(limit, total - offset)) }, (_, i) => ({ year: 2002 + offset + i })));
    const s = standIns({
      files: { "catalogue.json": JSON.stringify(catalogue) },
      handler: (side, path, query) => {
        if (path !== "/v3/years") return undefined;
        const p = new URLSearchParams(query);
        return { body: rows(Number(p.get("offset")), Number(p.get("limit")), 150) };
      },
    });
    const code = await run([...ARGS, "--part", "walks"], s.io);
    const years = s.calls.filter((c) => c.side === "server" && c.path === "/v3/years" && c.query.includes("metric=score_mean&ascending=true"));
    // The catalogue said 0 rows (one page); the year list held 150: two pages.
    expect(years.map((c) => new URLSearchParams(c.query).get("offset"))).toEqual(["0", "100"]);
    expect(code).toBe(0);
  });
});
