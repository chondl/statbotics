// The synthetic test's runner against four local stand-ins (the server's own address, the
// primary API address, the legacy API address and the test address) and a clock the test
// moves: the pacing, the window, the stop rule, --resume, which side each part asks, the
// legacy slice's headers, and the summary line, the run file and the exit status.
import { describe, expect, it } from "vitest";
import { MIN_PAUSE_MS, run, slowness, slownessKey, type RunnerIo } from "../../scripts/synthetic-test";
import { isPipelinePath } from "../../src/synthetic/routes";
import sampleCatalogue from "./sample-catalogue.json";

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
    expect(await run([...ARGS, "--part", "bursts"], bursts.io)).toBe(0);
    expect(bursts.calls.every((c) => c.side === "worker")).toBe(true);
    expect(bursts.calls.filter((c) => c.path === "/v3/matches").length).toBe(165);
    expect(bursts.calls.filter((c) => c.headers["user-agent"] === "statbotics-synthetic-test/1 second-client").length).toBe(100);
    expect(bursts.out.at(-1)).toContain("bursts 5/5 within");

    const idle = standIns();
    const start = idle.now();
    expect(await run([...ARGS, "--part", "idle"], idle.io)).toBe(0);
    expect(idle.calls.every((c) => c.side === "worker")).toBe(true);
    const asked = idle.calls;
    expect(asked[2].at - asked[1].end).toBeGreaterThanOrEqual(10 * 60_000);
    expect(asked[4].at - asked[3].end).toBeGreaterThanOrEqual(10 * 60_000);
    expect(idle.now() - start).toBeGreaterThanOrEqual(20 * 60_000);
  });

  it("the publish part: while a publish is open 20 lookups and 5 bulk pages, and 6 s after its commit a request asked again of both sides", async () => {
    // Meta reads: two with no publish, three with publish 4 open, then 4 in force.
    const metas: Meta[] = [{ in_force: 3, writing: null }, { in_force: 3, writing: null }, { in_force: 3, writing: 4 }, { in_force: 3, writing: 4 }, { in_force: 3, writing: 4 }];
    const s = standIns({ meta: (n) => (n <= metas.length ? metas[n - 1] : { in_force: 4, writing: null }) });
    expect(await run([...ARGS, "--part", "publish"], s.io)).toBe(0);
    const records = recordsOf(s.files[runFileOf(s.files)]).filter((r) => r.class !== undefined);
    expect(records.length).toBe(26);
    expect(records.every((r) => r.publish === 4)).toBe(true);
    expect(records.slice(0, 25).every((r) => r.a === null)).toBe(true);
    const last = records[25];
    expect(last.class).toBe("equal");
    const again = s.calls.filter((c) => c.path === "/v3/team_years" && c.side === "server");
    expect(again.length).toBe(1);
    expect(s.calls.filter((c) => c.side === "server").length).toBe(1);
    expect(s.out.at(-1)).toContain("publishes 1 seen");
    expect(s.out.at(-1)).toContain("verdict pass");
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
    // least MIN_PAUSE_MS before the next request, so the slice stays under the legacy zone's
    // rate limiting rule (60 requests in 10 s from one address, which answered the unpaced
    // slice 429 on Sun 2026-12-20).
    for (let i = 1; i < legacy.length; i++) {
      const before = legacy[i - 1];
      expect(legacy[i].at - before.end).toBeGreaterThanOrEqual(Math.max(MIN_PAUSE_MS, 2 * (before.end - before.at)));
    }
    for (const c of legacy) expect(legacy.filter((d) => d.at >= c.at && d.at < c.at + 10_000).length).toBeLessThanOrEqual(60);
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
        "0 unstable (0 publish, 0 server varies), 1 Worker defect; 1 asked again; legacy 0/0 equal; bursts 0/0 within; " +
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
