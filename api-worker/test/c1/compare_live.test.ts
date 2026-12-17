// The live answer comparison (interfaces 9.3), against two local stand-ins for the server
// and the test address: the script's fetch, files and output are handed to it.
import { describe, expect, it } from "vitest";
import { main, type Io } from "../../scripts/compare-live";

type Stand = (path: string, asked: number) => { status?: number; body: string; headers?: Record<string, string> };

function standIns(files: Record<string, string>, a: Stand, b: Stand) {
  const out: string[] = [];
  const asked: string[] = [];
  const counts = new Map<string, number>();
  const io: Io = {
    readFile: async (name) => {
      const text = files[name];
      if (text === undefined) throw new Error(`no file ${name}`);
      return text;
    },
    fetch: async (input) => {
      const url = new URL(String(input));
      const side = url.origin === "https://a.invalid" ? "a" : "b";
      const path = url.pathname + url.search;
      const n = (counts.get(side + path) ?? 0) + 1;
      counts.set(side + path, n);
      asked.push(`${side} ${path}`);
      const r = (side === "a" ? a : b)(path, n);
      return new Response(r.body, {
        status: r.status ?? 200,
        headers: { "content-type": "application/json", ...r.headers },
      });
    },
    print: (line) => out.push(line),
  };
  return { io, out, asked };
}

const ARGS = ["--a", "https://a.invalid", "--b", "https://b.invalid", "--requests", "real.txt", "edge.txt"];

describe("the live comparison", () => {
  it("a difference asked again that agrees is not counted", async () => {
    const files = { "real.txt": "/v3/team/254\n/v3/year/2026\n", "edge.txt": "/v3/team/254\n" };
    const same = (path: string) => ({ body: JSON.stringify({ path }) });
    // The test address answers /v3/year/2026 from before a publish the first time.
    const b: Stand = (path, n) => (path === "/v3/year/2026" && n === 1 ? { body: '{"old":1}' } : same(path));
    const { io, out, asked } = standIns(files, same, b);
    expect(await main(ARGS, io)).toBe(0);
    expect(out).toEqual(["compare-live: 2 requests, 2 equal, 0 equal under ties, 0 differ"]);
    // Each request once to each side, one at a time; the difference asked again of both.
    expect(asked).toEqual([
      "a /v3/team/254", "b /v3/team/254",
      "a /v3/year/2026", "b /v3/year/2026", "a /v3/year/2026", "b /v3/year/2026",
    ]);
  });

  it("the summary line and exit status", async () => {
    const files = {
      "real.txt": "/v3/team/1\n/v3/matches?year=2026&metric=time&limit=2\n",
      "edge.txt": "/v3/team/2\n\n/v3/team/3\n",
    };
    const a: Stand = (path) => path.includes("metric")
      ? { body: JSON.stringify([{ key: "x", time: 1 }, { key: "y", time: 1 }]) }
      : path === "/v3/team/3" ? { status: 404, body: '{"detail":"Team 3 not found"}' } : { body: `{"p":"${path}","n":1}` };
    const b: Stand = (path) => path.includes("metric")
      ? { body: JSON.stringify([{ key: "y", time: 1 }, { key: "x", time: 1 }]) }
      : path === "/v3/team/2" ? { body: `{"p":"${path}","n":2}` } : a(path, 1);
    const { io, out } = standIns(files, a, b);
    expect(await main(ARGS, io)).toBe(1);
    expect(out).toEqual([
      "differ /v3/team/2 /n a=1 b=2",
      "compare-live: 4 requests, 2 equal, 1 equal under ties, 1 differ",
    ]);

    const all = standIns({ "real.txt": "/v3/team/1\n", "edge.txt": "" }, a, a);
    expect(await main(ARGS, all.io)).toBe(0);
    expect(all.out).toEqual(["compare-live: 1 requests, 1 equal, 0 equal under ties, 0 differ"]);
  });

  it("a status difference names both statuses", async () => {
    const files = { "real.txt": "/v3/team/1\n", "edge.txt": "" };
    const { io, out } = standIns(files, () => ({ body: "{}" }), () => ({ status: 500, body: "{}" }));
    expect(await main(ARGS, io)).toBe(1);
    expect(out[0]).toBe("differ /v3/team/1 - a=status 200 b=status 500");
  });

  it("--headers prints each differing header but the ones the Worker adds on purpose", async () => {
    const files = { "real.txt": "/v3/team/1\n/v3/team/2\n/v3/teams?limit=1\n/v3/year/2026\n", "edge.txt": "" };
    const a: Stand = () => ({ body: "{}", headers: { "x-server": "uvicorn", vary: "origin" } });
    const b: Stand = () => ({
      body: "{}",
      headers: {
        vary: "origin",
        "access-control-allow-origin": "*",
        "x-statbotics-release": "0".repeat(40),
        "x-row-store-query-ms": "1",
        "x-row-store-age-ms": "2",
        "x-row-store-idle-ms": "3",
      },
    });
    const { io, out } = standIns(files, a, b);
    expect(await main([...ARGS, "--headers"], io)).toBe(0);
    // The first request of each route family: team, teams, year.
    expect(out).toEqual([
      "header team /v3/team/1 access-control-allow-origin: a=(absent) b=*",
      "header team /v3/team/1 x-server: a=uvicorn b=(absent)",
      "header teams /v3/teams?limit=1 access-control-allow-origin: a=(absent) b=*",
      "header teams /v3/teams?limit=1 x-server: a=uvicorn b=(absent)",
      "header year /v3/year/2026 access-control-allow-origin: a=(absent) b=*",
      "header year /v3/year/2026 x-server: a=uvicorn b=(absent)",
      "compare-live: 4 requests, 4 equal, 0 equal under ties, 0 differ",
    ]);
  });

  it("a command line without both origins and a request file is refused", async () => {
    const { io } = standIns({}, () => ({ body: "" }), () => ({ body: "" }));
    await expect(main(["--a", "https://a.invalid"], io)).rejects.toThrow("usage: compare-live");
    await expect(main(["--a", "x", "--b", "y", "--requests"], io)).rejects.toThrow("usage: compare-live");
    await expect(main([...ARGS, "--nope"], io)).rejects.toThrow("unknown argument --nope");
  });
});
