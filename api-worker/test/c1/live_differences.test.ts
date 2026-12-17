// A difference the live comparison counted, run again end to end: the API Worker answers
// from rows that reproduce the case (the recorded rows' bodies and the columns the request
// filters and sorts by), the server's recorded answer stands in for the server, and
// compare-live judges the two with the Worker's sort values.
import { beforeAll, describe, expect, it, vi } from "vitest";
import { main, type Io } from "../../scripts/compare-live";
import { get, load, reset, row } from "../w1/helpers";
import liveVectors from "./live_vectors.json";

vi.mock("../../src/lines", () => import("../w1/fake_lines"));

type LiveVector = { request: string; server: string; worker: string; sort_values: Record<string, number> };
const [TEAMS_WINS] = liveVectors as LiveVector[];

// The text of each element of a JSON list of objects as written (a number keeps its
// `1967.0`, which a parse and a new serialisation would lose).
function elements(text: string): string[] {
  const out: string[] = [];
  let depth = 0;
  let start = -1;
  let inString = false;
  for (let i = 0; i < text.length; i++) {
    const ch = text[i];
    if (inString) {
      if (ch === "\\") i++;
      else if (ch === '"') inString = false;
    } else if (ch === '"') {
      inString = true;
    } else if (ch === "{") {
      if (depth === 0) start = i;
      depth++;
    } else if (ch === "}") {
      depth--;
      if (depth === 0) out.push(text.slice(start, i + 1));
    }
  }
  return out;
}

const SERVER = "https://server.invalid";
const WORKER = "https://worker.invalid";

describe("the live difference of a tie cut at the page's end", () => {
  beforeAll(async () => {
    await reset("main");
    // Every row of either answer, with its wins; the Worker's page is chosen from these.
    const bodies = new Map<number, string>();
    for (const text of [TEAMS_WINS.server, TEAMS_WINS.worker]) {
      for (const body of elements(text)) bodies.set((JSON.parse(body) as { team: number }).team, body);
    }
    const teams = [...bodies].map(([team, body]) =>
      row("teams", String(team), String(team), { team, district: "ca", wins: TEAMS_WINS.sort_values[String(team)] }, body),
    );
    await load({ teams });
  });

  it("the Worker's answer is the one recorded, and compare-live counts it equal under ties", async () => {
    const own = await get(TEAMS_WINS.request);
    expect(own.body).toBe(TEAMS_WINS.worker);

    const out: string[] = [];
    const io: Io = {
      readFile: async () => `${TEAMS_WINS.request}\n`,
      fetch: async (input) => {
        const u = new URL(input);
        if (u.origin === SERVER) return new Response(TEAMS_WINS.server, { headers: { "content-type": "application/json" } });
        const r = await get(u.pathname + u.search);
        return new Response(r.body, { status: r.status, headers: { "content-type": "application/json" } });
      },
      print: (line) => out.push(line),
    };
    expect(await main(["--a", SERVER, "--b", WORKER, "--requests", "requests.txt"], io)).toBe(0);
    expect(out).toEqual(["compare-live: 1 requests, 0 equal, 1 equal under ties, 0 differ"]);
  });
});
