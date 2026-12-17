// Parameters read as the server's FastAPI app reads them (the plan's review focus 2).
//
// fastapi_vectors.json is the server's own app answering each form of fastapi_forms.txt,
// with the arguments its handlers were given (fastapi_vectors.py records it). Until the
// answer comparison's edge-case set joins the suite (unit C1), these forms are the
// edge-case set of this file.
import { beforeEach, describe, expect, it, vi } from "vitest";
import { parseRequest } from "../../src/params";
import { match, ROUTES_BY_NAME } from "../../src/routes";
import { SCHEMA } from "../../src/schema";
import vectors from "./fastapi_vectors.json";
import * as lines from "./fake_lines";
import { BEGIN, call, load, ORIGIN, reset } from "./helpers";

vi.mock("../../src/lines", () => import("./fake_lines"));

type Vector = {
  method: string;
  request: string;
  headers: Record<string, string>;
  status: number;
  response_headers: Record<string, string>;
  body: string;
  calls: { reader: string; args: Record<string, unknown> }[];
};
const VECTORS = vectors as unknown as Vector[];
const SERVER_ORIGIN = "http://testserver";

const pathOf = (request: string) => decodeURIComponent(request.split("?")[0]);
const searchOf = (request: string) => (request.includes("?") ? request.slice(request.indexOf("?")) : "");

// A list request whose metric is no column: the server's readers were stood in for when
// the vectors were made, so its 400 is held by routes.test.ts instead.
function unknownMetric(v: Vector): boolean {
  const found = match(pathOf(v.request));
  if (found === null || "root" in found || found.def.kind !== "list") return false;
  const metric = new URLSearchParams(searchOf(v.request)).getAll("metric").at(-1);
  return metric !== undefined && !SCHEMA.tables[found.def.table].columns.some(([c]) => c === metric);
}

// A page exception's answer is unit W2's: its parsed arguments are compared, not its body.
const siteAnswer = (v: Vector) => v.status === 200 && pathOf(v.request).startsWith("/v3/site/");

// What the server's handler was given, as this Worker's parsed values name it.
function expectedValues(v: Vector): Record<string, unknown> {
  const [first] = v.calls.filter((c) => c.reader !== "get_completed_matches");
  const out: Record<string, unknown> = {};
  for (const [k, value] of Object.entries(first.args)) if (value !== null) out[k] = value;
  return out;
}

function parsedValues(v: Vector): Record<string, unknown> {
  const found = match(pathOf(v.request.replace(/\/$/, "")));
  if (found === null || "root" in found) throw new Error(`no route for ${v.request}`);
  const parsed = parseRequest(found.def.path, found.pathValues, found.def.query, searchOf(v.request), 2027);
  if (!parsed.ok) throw new Error(`refused ${v.request}: ${parsed.body}`);
  const out: Record<string, unknown> = {};
  for (const [k, value] of Object.entries(parsed.values)) {
    if (value === undefined || k === "no_cache") continue;
    out[k] = k === "elim" && found.def.kind === "site" ? value === "elim" : value;
  }
  return out;
}

describe("parameters", () => {
  beforeEach(async () => {
    await reset("main");
    lines.clearLines();
    await load({});
  });

  it("every parameter form of the edge-case set is read as FastAPI reads it", async () => {
    let compared = 0;
    for (const v of VECTORS) {
      if (v.calls.length > 0) {
        expect([v.request, parsedValues(v)]).toEqual([v.request, expectedValues(v)]);
      }
      if (unknownMetric(v) || siteAnswer(v)) continue;
      const r = await call(v.method, v.request, { auth: "none", headers: v.headers });
      const label = `${v.method} ${v.request}`;
      expect([label, r.status, await r.text()]).toEqual([label, v.status, v.body]);
      for (const [name, value] of Object.entries(v.response_headers)) {
        const want = name === "location" ? value.replace(SERVER_ORIGIN, ORIGIN) : value;
        expect([label, name, r.headers.get(name)]).toEqual([label, name, want]);
      }
      compared += 1;
    }
    expect(compared).toBeGreaterThan(120);
  });

  // Python's int has no bound, so the server's 404 names the path's integer exactly
  // (the synthetic test's lookups part asks 2^63, settled at the phase 3 join).
  it("a path integer past 2^53 is read exactly: the 404 names it as the server does", async () => {
    const big = "9223372036854775808";
    const asked: [string, string][] = [
      [`/v3/year/${big}`, `Year ${big} not found`],
      [`/v3/team/${big}`, `Team ${big} not found`],
      [`/v3/team_year/254/${big}`, `Team year 254 ${big} not found`],
      [`/v3/team_event/${big}/2026caclv`, `Team event ${big} 2026caclv not found`],
    ];
    for (const [path, detail] of asked) {
      const r = await call("GET", path, { auth: "none" });
      expect([path, r.status, await r.text()]).toEqual([path, 404, JSON.stringify({ detail })]);
    }
  });

  it("bounds come from `meta.curr_year`", async () => {
    const at = async (curr: number) => {
      await reset("main");
      await load({}, "main", { ...BEGIN, curr_year: curr });
      return [(await call("GET", "/v3/matches?year=2027", { auth: "none" })).status, (await call("GET", "/v3/matches?year=2028&x=1", { auth: "none" })).status];
    };
    expect(await at(2027)).toEqual([200, 422]);
    expect(await at(2028)).toEqual([200, 200]);
    await reset("main");
    await load({}, "main", { ...BEGIN, curr_year: 2026 });
    const r = await call("GET", "/v3/team_years?year=2027", { auth: "none" });
    expect(JSON.parse(await r.text()).detail[0]).toMatchObject({ type: "less_than_equal", ctx: { le: 2026 } });
    // A route's other bounds are fixed.
    expect(ROUTES_BY_NAME.matches.query.limit).toMatchObject({ ge: 1, le: 1000 });
  });
});
