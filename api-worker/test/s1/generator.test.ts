// The synthetic test's generator (the synthetic test document, "The generator", "The
// parts" and "Size and length"): deterministic lines, their counts per part, every route
// and parameter at each value class, every column as a metric three ways, and lines that
// hold only what their part names.
/// <reference types="vite/client" />
import { describe, expect, it } from "vitest";
import schemaJson from "../../../backend/src/row_store/schema.json";
import fixtureCatalogue from "../../scripts/synthetic/fixture-catalogue.json";
import { ROUTES } from "../../src/routes";
import { generate, partCounts, type Catalogue, type RequestLine, type Schema } from "../../src/synthetic";
import { isPipelinePath, SYNTHETIC_ROUTES } from "../../src/synthetic/routes";
import { appClientAgent, BUDGET_PER_MINUTE, burstRole, CLIENT_IN_FLIGHT, OVER_LIMIT_CLIENT_AGENT, QUEUE_WAIT_MS, SECOND_CLIENT_AGENT } from "../../src/synthetic/generate";
import { BUDGET_PER_MINUTE as LIMITS_BUDGET_PER_MINUTE, CAP_IN_FLIGHT, QUEUE_WAIT_MS as LIMITS_QUEUE_WAIT_MS } from "../../src/limits";
import sampleCatalogue from "./sample-catalogue.json";

const schema = schemaJson as unknown as Schema;
// A production-shaped catalogue (the real one is made by `make synthetic-catalogue` from the
// server's own address): its counts are pinned here.
const sample = sampleCatalogue as unknown as Catalogue;
const fixture = fixtureCatalogue as unknown as Catalogue;

const fixtureLinesText = import.meta.glob(["../../scripts/synthetic/fixture-lines.jsonl"], {
  query: "?raw",
  import: "default",
}) as Record<string, () => Promise<string>>;

const production = () => generate("production", sample, schema);

// The synthetic test document's "The parts" table, each figure "about".
const DOCUMENT: Record<string, number> = {
  lookups: 190,
  parameters: 750,
  pairs: 190,
  metrics: 1230,
  walks: 3500,
  seasons: 160,
  entities: 60,
  http: 270,
  "http-legacy": 260,
  bursts: 3805,
  idle: 6,
  publish: 26,
};

describe("the synthetic test's generator", () => {
  it("the production profile's set is the same bytes on every run", () => {
    const first = JSON.stringify(production());
    const again = JSON.stringify(generate("production", JSON.parse(JSON.stringify(sample)), schema));
    expect(again).toBe(first);
    const ids = production().map((l) => l.id);
    expect(new Set(ids).size).toBe(ids.length);
  });

  it("its size per part is the document's table", () => {
    const counts = partCounts(production());
    expect(counts).toEqual({
      lookups: 184,
      parameters: 947,
      pairs: 180,
      metrics: 1215,
      walks: 2127,
      seasons: 162,
      entities: 46,
      http: 268,
      "http-legacy": 264,
      bursts: 3805,
      idle: 6,
      publish: 26,
    });
    // Each part within its order of size in the document (the walks' pages and the
    // parameters' values depend on the catalogue's scopes and on the route table).
    for (const [part, about] of Object.entries(DOCUMENT)) {
      expect(counts[part as keyof typeof counts], part).toBeGreaterThanOrEqual(about * 0.5);
      expect(counts[part as keyof typeof counts], part).toBeLessThanOrEqual(about * 1.5);
    }
  });

  it("its route table is the API Worker's ROUTES", () => {
    const plain = (r: { name: string; template: string; kind: string; table: string; path: unknown; query: unknown }) => ({
      name: r.name,
      template: r.template,
      kind: r.kind,
      table: r.table,
      path: r.path,
      query: r.query,
    });
    expect(SYNTHETIC_ROUTES.map(plain)).toEqual(ROUTES.map(plain));
  });

  it("every route of ROUTES and every parameter of each appears with each of its value classes", () => {
    const lines = production();
    const queries = new Map<string, Set<string>>();
    for (const l of lines.filter((x) => x.part === "parameters")) {
      const [name, value] = l.query.split("=");
      const key = `${l.path.replace(/\/\d+$/, "/{year}")} ${name}`;
      queries.set(key, (queries.get(key) ?? new Set()).add(value));
    }
    // One representative of every value class, by kind.
    const classes: Record<string, string[]> = {
      int: ["", "abc", "1.0", "1e3", "%2B1", "%201", "0x10", "2147483648", "9223372036854775808", "%EF%BC%91", "-1", "0"],
      bool: ["true", "false", "1", "0", "yes", "no", "on", "off", "TRUE", "False", "", "maybe", "2"],
      str: ["", "Atlantis", "Chinese%20Taipei", "Chinese+Taipei", "T%C3%BCrkiye"],
      literal: [""],
    };
    for (const route of ROUTES.filter((r) => r.kind !== "one")) {
      for (const [name, param] of Object.entries(route.query)) {
        const got = queries.get(`${route.template} ${name}`);
        expect(got, `${route.template} ${name}`).toBeDefined();
        const want = name === "metric" && param.kind === "str" ? ["", "no_such_column"] : classes[param.kind];
        for (const v of want) expect(got!.has(v), `${route.template} ${name}=${v}`).toBe(true);
        if (param.kind === "int" && param.ge !== undefined) {
          for (const v of [param.ge, param.ge + 1, param.ge - 1]) expect(got!.has(String(v)), `${route.template} ${name}=${v}`).toBe(true);
          const hi = param.le === "curr_year" ? sample.seasons.current : param.le !== undefined ? param.le : (param.lt as number) - 1;
          for (const v of [hi, hi - 1, hi + 1]) expect(got!.has(String(v)), `${route.template} ${name}=${v}`).toBe(true);
        }
        if (param.kind === "literal") {
          for (const v of param.values) expect(got!.has(v) && got!.has(v.toUpperCase()), `${route.template} ${name}=${v}`).toBe(true);
        }
      }
    }
    expect(queries.get("/v3/team_events district")!.has("norcal")).toBe(true);
    expect(queries.get("/v3/events type")!.has("einstein")).toBe(true);
    expect(queries.get("/v3/events type")!.has("1")).toBe(true);
    expect(queries.get("/v3/matches limit")!.has("999")).toBe(true);
    expect(queries.get("/v3/matches offset")!.has("1000000001")).toBe(true);

    // Every one-row route with its path values: the catalogue's entities and each class.
    const lookups = lines.filter((l) => l.part === "lookups").map((l) => l.path);
    for (const route of ROUTES.filter((r) => r.kind === "one")) {
      const mine = lookups.filter((p) => p.startsWith(route.template.split("{")[0]));
      expect(mine.filter((p) => route.regex.test(p)).length, route.template).toBeGreaterThan(3);
      expect(mine.some((p) => p.includes("%2F")), `${route.template} with %2F`).toBe(true);
      expect(mine.some((p) => p.includes("'--")), `${route.template} with '--`).toBe(true);
      expect(mine.some((p) => /a{300}|1{300}/.test(p)), `${route.template} with 300 characters`).toBe(true);
      expect(mine.some((p) => p.endsWith("/") || p.includes("//")), `${route.template} with an empty segment`).toBe(true);
    }
    for (let y = 2001; y <= 2028; y++) expect(lookups).toContain(`/v3/year/${y}`);
    expect(lookups).toContain(`/v3/match/${sample.matches.replayed}`);
  });

  it("every column of schema.json appears as metric with ascending absent, true and false", () => {
    const metrics = new Set(production().filter((l) => l.part === "metrics").map((l) => `${l.path}?${l.query}`));
    const lists: Record<string, string> = {
      year: "/v3/years", teams: "/v3/teams", team_years: "/v3/team_years", events: "/v3/events", team_events: "/v3/team_events", matches: "/v3/matches",
    };
    let columns = 0;
    for (const [table, def] of Object.entries(schema.tables)) {
      for (const [column] of def.columns) {
        columns += 1;
        const m = encodeURIComponent(column);
        expect(metrics.has(`${lists[table]}?metric=${m}&limit=100`), `${table}.${column}`).toBe(true);
        expect(metrics.has(`${lists[table]}?metric=${m}&ascending=true&limit=100`), `${table}.${column} ascending`).toBe(true);
        expect(metrics.has(`${lists[table]}?metric=${m}&ascending=false&limit=100`), `${table}.${column} descending`).toBe(true);
      }
    }
    expect(columns).toBe(371);
    for (const refused of ["rid", "k", "ord", "h", "body", "cols", "order_key", "board_rows", "epa%3B--", "epa%20desc", "%65pa", ""]) {
      expect(metrics.has(`/v3/matches?metric=${refused}`), refused).toBe(true);
    }
    // Every column walked both ways.
    const walks = new Set(production().filter((l) => l.walk !== undefined).map((l) => l.walk!.key));
    for (const [table, def] of Object.entries(schema.tables)) {
      for (const [column] of def.columns) {
        expect(walks.has(`${table}:${column}:true`) && walks.has(`${table}:${column}:false`), `${table}.${column}`).toBe(true);
      }
    }
  });

  it("a line holds only a method, a path, a query and the headers its part names", () => {
    const allowed: Record<string, Set<string>> = {
      http: new Set(["origin", "access-control-request-method", "access-control-request-headers", "accept-encoding", "range", "if-none-match", "if-modified-since", "cookie"]),
      "http-legacy": new Set(["origin", "access-control-request-method", "access-control-request-headers", "accept-encoding", "range", "if-none-match", "if-modified-since", "cookie"]),
      bursts: new Set(["user-agent"]),
    };
    for (const l of production()) {
      // A walk's page names its walk; a line of the publish or bursts part the status it must answer.
      const keys = Object.keys(l).filter((k) => k !== "walk" && !(k === "status" && (l.part === "publish" || l.part === "bursts")));
      expect(keys.sort()).toEqual(["headers", "id", "method", "part", "path", "query", "sides"]);
      for (const [name] of l.headers) {
        expect(allowed[l.part]?.has(name), `${l.id} ${name}`).toBe(true);
        expect(name.startsWith("x-statbotics-")).toBe(false);
      }
      if (l.headers.some(([k]) => k === "user-agent")) {
        expect(l.headers.find(([k]) => k === "user-agent")![1].startsWith("statbotics-synthetic-test/")).toBe(true);
      }
    }
  });

  it("the pipeline's paths are the test address's lines only, as are the parts that ask no server", () => {
    const lines = production();
    const pipeline = lines.filter((l) => isPipelinePath(l.path));
    expect(pipeline.map((l) => l.path).sort()).toEqual(["/_row-store/main/meta", "/v3/data/", "/v3/data/update_curr_year", "/v3/site/update_curr_year"]);
    for (const l of pipeline) expect(l.sides).toBe("worker");
    for (const l of lines.filter((x) => ["http-legacy", "bursts", "idle"].includes(x.part))) expect(l.sides).toBe("worker");
    const publish = lines.filter((l) => l.part === "publish");
    expect(publish.slice(0, 25).every((l) => l.sides === "worker")).toBe(true);
    expect(publish[25].sides).toBe("both");
    expect(lines.filter((l) => l.sides === "both").every((l) => !isPipelinePath(l.path))).toBe(true);
  });

  it("each line of the publish part states the status its answer must have: 404 for a lettered team, which the catalogue holds for that reason, 200 otherwise", () => {
    const publish = production().filter((l) => l.part === "publish");
    const lettered = new Set(sample.teams.lettered.map((t) => `/v3/team/${t}`));
    expect(publish.filter((l) => lettered.has(l.path)).length).toBeGreaterThan(0);
    for (const l of publish) expect(l.status, l.id).toBe(lettered.has(l.path) ? 404 : 200);
    // No line of another part states one, but the bursts part's (below).
    expect(production().filter((l) => l.part !== "publish" && l.part !== "bursts").every((l) => l.status === undefined)).toBe(true);
  });

  it("the bursts part: five page bursts, the app burst and the over-limit burst, each with the second client's supply of lookups", () => {
    const lines = production();
    const bursts = lines.filter((l) => l.part === "bursts");
    const agent = (l: RequestLine) => l.headers.find(([k]) => k === "user-agent")?.[1];
    const count = new Map<string, number>();
    bursts.forEach((l, i) => {
      const { burst, client, app, more } = burstRole(i);
      const key = `${burst} ${client}${app === undefined ? "" : ` ${app}`}${more ? " more" : ""}`;
      count.set(key, (count.get(key) ?? 0) + 1);
      if (client === "bursting") {
        // The runner's own user agent; each page states 200.
        expect([agent(l), l.status, /(^|&)limit=1000(&|$)/.test(l.query)], l.id).toEqual([undefined, 200, true]);
      } else if (client === "app") {
        expect([agent(l), l.status], l.id).toEqual([appClientAgent(app as number), 200]);
      } else if (client === "second") {
        // A team's matches in a season: a list, 200 whatever the team.
        expect([agent(l), l.status, l.path], l.id).toEqual([SECOND_CLIENT_AGENT, 200, "/v3/matches"]);
      } else {
        // Judged by the over-limit rule (200 or 429), so no status stated.
        expect([agent(l), l.status], l.id).toEqual([OVER_LIMIT_CLIENT_AGENT, undefined]);
      }
    });
    // Each own client's fixed lines, then its supply (`more`), then the second client's supply.
    for (let n = 0; n < 5; n++) expect([count.get(`${n} bursting`), count.get(`${n} bursting more`), count.get(`${n} second`)]).toEqual([33, 60, 300]);
    for (let a = 0; a < 4; a++) expect([count.get(`5 app ${a}`), count.get(`5 app ${a} more`)]).toEqual([10, 100]);
    expect([count.get("5 second"), count.get("6 over-limit"), count.get("6 over-limit more"), count.get("6 second")]).toEqual([300, 29, 271, 800]);
    const fixed = (i: number) => burstRole(i).more === undefined;
    const app = bursts.filter((_, i) => burstRole(i).client === "app" && fixed(i));
    expect([app.filter((l) => l.path === "/v3/team_years").length, app.filter((l) => l.path === "/v3/matches").length]).toEqual([4, 36]);
    const appMore = bursts.filter((_, i) => burstRole(i).client === "app" && !fixed(i));
    expect(appMore.every((l) => l.path === "/v3/matches" && /metric=time&limit=15$/.test(l.query))).toBe(true);
    const over = bursts.filter((_, i) => burstRole(i).client === "over-limit" && fixed(i));
    expect(over.filter((l) => /limit=100&/.test(l.query) && !/year=/.test(l.query)).length).toBe(9);
    expect(over.filter((l) => /limit=1000&/.test(l.query)).length).toBe(20);
    // The over-limit client's supply: whole-table sorts (a metric, no filter), and at most half
    // its budget in all, so its budget never refuses it.
    const overMore = bursts.filter((_, i) => burstRole(i).client === "over-limit" && !fixed(i));
    expect(overMore.every((l) => /^metric=[a-z_]+&ascending=(true|false)&limit=99&offset=\d+$/.test(l.query))).toBe(true);
    expect(over.length + overMore.length).toBe(BUDGET_PER_MINUTE / 2);
    // A page burst's supply: bulk pages of the burst's own sort, within the table.
    const pagesMore = bursts.filter((_, i) => burstRole(i).client === "bursting" && !fixed(i));
    expect(pagesMore.every((l) => /(^|&)limit=1000&offset=\d+$/.test(l.query) && Number(/offset=(\d+)$/.exec(l.query)?.[1]) < sample.bulk.matches)).toBe(true);
    // No request of the bursts part is asked twice, nor by another part, so within a run the
    // cache holds none of them.
    const asked = (ls: RequestLine[]) => ls.map((l) => `${l.path}?${l.query}`);
    expect(new Set(asked(bursts)).size).toBe(bursts.length);
    const others = new Set(asked(lines.filter((l) => l.part !== "bursts")));
    expect(asked(bursts).filter((x) => others.has(x))).toEqual([]);
    expect(() => burstRole(bursts.length)).toThrow(/no line/);
  });

  it("the bursts part's requests differ from run to run, and only that part's", () => {
    const one = generate("production", sample, schema, 29_440_000);
    const next = generate("production", sample, schema, 29_440_001);
    const asked = (ls: RequestLine[]) => new Set(ls.filter((l) => l.part === "bursts").map((l) => `${l.path}?${l.query}`));
    const first = asked(one);
    expect([...asked(next)].filter((x) => first.has(x))).toEqual([]);
    expect(JSON.stringify(one.filter((l) => l.part !== "bursts"))).toBe(JSON.stringify(production().filter((l) => l.part !== "bursts")));
  });

  it("the limits the bursts part is built around are the API Worker's", () => {
    expect(CLIENT_IN_FLIGHT).toBe(CAP_IN_FLIGHT);
    expect(QUEUE_WAIT_MS).toBe(LIMITS_QUEUE_WAIT_MS);
    expect(BUDGET_PER_MINUTE).toBe(LIMITS_BUDGET_PER_MINUTE);
  });

  it("isPipelinePath sees a pipeline path however it is written", () => {
    for (const p of ["/v3/data/reset_all_years", "/v3/data/", "//v3//data/update_curr_year", "/v3/%64ata/reset_all_years", "/V3/DATA/x", "/v3/site/update_curr_year", "/_row-store/main/meta", "/v3/%2564ata/x"]) {
      expect(isPipelinePath(p), p).toBe(true);
    }
    for (const p of ["/v3/data/failures", "/v3/years", "/info", "/v3/database"]) expect(isPipelinePath(p), p).toBe(false);
  });

  it("the fixture profile asks both sides only, never a passed-through path, and fixture-lines.jsonl is its output", async () => {
    const lines = generate("fixture", fixture, schema);
    expect(lines.every((l) => l.sides === "both")).toBe(true);
    expect(lines.some((l) => l.path === "/info" || l.path === "/v3/data/failures")).toBe(false);
    expect(partCounts(lines)).toMatchObject({ "http-legacy": 0, bursts: 0, idle: 0, publish: 0 });
    const file = fixtureLinesText["../../scripts/synthetic/fixture-lines.jsonl"];
    expect(file, "fixture-lines.jsonl: run node --import tsx api-worker/scripts/synthetic-test.ts --fixture-lines").toBeDefined();
    const want = lines.map((l: RequestLine) => JSON.stringify(l)).join("\n") + "\n";
    expect((await file()) === want, "fixture-lines.jsonl is not the generator's output: run synthetic-test.ts --fixture-lines").toBe(true);
  });
});
