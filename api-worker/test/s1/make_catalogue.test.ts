// `make synthetic-catalogue` (the synthetic test document, "The catalogue") against a local
// stand-in for the server's own address answering from the API fixture's rows: every entity
// it names is one the tables hold, each walk scope holds 200 to 400 rows or is a whole
// table smaller than that, the server is asked one request at a time with the runner's
// pacing, and an entity no rule finds fails, naming it.
/// <reference types="vite/client" />
import { describe, expect, it } from "vitest";
import { makeCatalogue } from "../../scripts/synthetic/make-catalogue";

const texts = import.meta.glob(["../../../backend/tests/data/api_fixture/rows.jsonl.gz.base64"], {
  query: "?raw",
  import: "default",
}) as Record<string, () => Promise<string>>;

type Row = { cols: Record<string, unknown>; body: Record<string, unknown> };

async function fixtureRows(): Promise<Record<string, Row[]>> {
  const base64 = (await texts["../../../backend/tests/data/api_fixture/rows.jsonl.gz.base64"]()).replaceAll("\n", "");
  const bytes = Uint8Array.from(atob(base64), (c) => c.charCodeAt(0));
  const text = await new Response(new Blob([bytes]).stream().pipeThrough(new DecompressionStream("gzip"))).text();
  const tables: Record<string, Row[]> = {};
  for (const line of text.split("\n").slice(1)) {
    if (line === "") continue;
    const batch = JSON.parse(line) as { table: string; upserts: { cols: Record<string, unknown>; body: string }[] };
    for (const u of batch.upserts) (tables[batch.table] ??= []).push({ cols: u.cols, body: JSON.parse(u.body) });
  }
  return tables;
}

// Rows the fixture lacks and production holds: a championship division and Einstein of the
// previous season, and a team of a country with a space in its name.
function withExtras(tables: Record<string, Row[]>): Record<string, Row[]> {
  const event = (key: string, type: string) => {
    const cols = { key, year: 2026, country: "USA", state: "TX", district: null, type, week: 8, num_teams: 5 };
    return { cols, body: { ...cols } };
  };
  const team = { team: 9876, country: "Chinese Taipei", state: null, district: null, active: true };
  return {
    ...tables,
    events: [...tables.events, event("2026cur", "champs_div"), event("2026cmptx", "einstein")],
    teams: [...tables.teams, { cols: team, body: { ...team } }],
  };
}

const LISTS: Record<string, string> = {
  "/v3/years": "year",
  "/v3/teams": "teams",
  "/v3/team_years": "team_years",
  "/v3/events": "events",
  "/v3/team_events": "team_events",
  "/v3/matches": "matches",
};

// The list routes' filters, as the server reads them, over the rows' columns.
function answer(tables: Record<string, Row[]>, path: string, query: URLSearchParams): { status: number; body: string } {
  const eventOf = new Map(tables.events.map((e) => [e.cols.key, e.cols]));
  const one = /^\/v3\/(team|team_year)\/(\d+)(?:\/(\d+))?$/.exec(path);
  if (one !== null) {
    const rows = one[1] === "team" ? tables.teams.filter((r) => r.cols.team === Number(one[2]))
      : tables.team_years.filter((r) => r.cols.team === Number(one[2]) && r.cols.year === Number(one[3]));
    return rows.length === 0 ? { status: 404, body: '{"detail":"not found"}' } : { status: 200, body: JSON.stringify(rows[0].body) };
  }
  const table = LISTS[path];
  if (table === undefined) return { status: 404, body: '{"detail":"Not Found"}' };
  let rows = tables[table];
  for (const [name, value] of query) {
    if (["limit", "offset", "metric", "ascending"].includes(name)) continue;
    rows = rows.filter((r) => {
      const c = r.cols;
      if (name === "district") {
        const through = table === "matches" || (table === "team_events" && (value === "norcal" || value === "socal"));
        const own = through ? eventOf.get(c.event) : c;
        if (own === undefined) return false;
        return value === "norcal" || value === "socal" ? own.district === "ca" && own.ca_half === value : own.district === value;
      }
      if (name === "team" && table === "matches") {
        return ["red_1", "red_2", "red_3", "blue_1", "blue_2", "blue_3"].some((k) => String(c[k]) === value);
      }
      if (name === "elim" || name === "active") return Boolean(c[name]) === (value === "true");
      return String(c[name]) === value;
    });
  }
  const metric = query.get("metric");
  if (metric !== null) {
    const sign = query.get("ascending") === "true" ? 1 : -1;
    rows = rows.filter((r) => r.cols[metric] !== null && r.cols[metric] !== undefined)
      .sort((a, b) => sign * ((a.cols[metric] as number) - (b.cols[metric] as number)));
  }
  const offset = Number(query.get("offset") ?? "0");
  const limit = Number(query.get("limit") ?? "1000");
  return { status: 200, body: JSON.stringify(rows.slice(offset, offset + limit).map((r) => r.body)) };
}

function standIn(tables: Record<string, Row[]>) {
  let now = 0;
  const asked: { at: number; end: number }[] = [];
  const io = {
    now: () => now,
    sleep: async (ms: number) => {
      now += ms;
    },
    print: () => undefined,
    fetch: async (input: string) => {
      const url = new URL(input);
      expect(url.origin).toBe("https://server.invalid");
      const at = now;
      now += 40;
      asked.push({ at, end: now });
      const a = answer(tables, url.pathname, url.searchParams);
      return new Response(a.body, { status: a.status, headers: { "content-type": "application/json" } });
    },
  };
  return { io, asked };
}

describe("making the catalogue", () => {
  it("over the API fixture it names entities the tables hold and walk scopes of 200 to 400 rows", async () => {
    const tables = withExtras(await fixtureRows());
    const { io, asked } = standIn(tables);
    const c = await makeCatalogue("https://server.invalid", io);
    expect(c.seasons).toEqual({ first: 2002, shortened: 2020, absent: 2021, previous: 2026, current: 2027, next: 2028 });
    const events = new Set(tables.events.map((e) => e.cols.key));
    for (const [name, key] of Object.entries(c.events)) expect(events.has(key), name).toBe(true);
    expect(c.events).toMatchObject({ district: "2026caclv", israeli: "2026isios", no_playoffs: "2026catstd", busiest: "2026cancmp", champs_div: "2026cur" });
    expect(c.matches).toMatchObject({ qm: "2026cancmp_qm1", sf: "2026cancmp_sf10m1", f: "2026cancmp_f1m1" });
    expect(c.teams.highest).toBe(12476);
    expect(c.filters.spaced).toBe("Chinese Taipei");
    const keys = new Set(tables.matches.map((m) => m.cols.key));
    for (const key of Object.values(c.matches)) expect(keys.has(key)).toBe(true);
    for (const [table, scope] of Object.entries(c.walk_scopes)) {
      const whole = c.table_rows[table as keyof typeof c.table_rows];
      expect(whole < 200 ? scope.query === "" && scope.rows === whole : scope.rows >= 200 && scope.rows <= 400, table).toBe(true);
    }
    expect(c.walk_scopes.team_years).toEqual({ query: "year=2027", rows: 266 });
    expect(c.bulk).toEqual({ matches: 476, team_years: 200 });
    expect(c.team_scope.rows).toEqual({ team_years: 3, team_events: 3, matches: 50 });
    expect(c.anchor).toMatchObject({ event: "2026caclv", district: "ca", year: "2026" });
    expect(c.apart).toMatchObject({ event: "2019oncmp", country: "Canada" });
    // One request at a time, each answer followed by a pause of twice its time, at least 0.25 s.
    for (let i = 1; i < asked.length; i++) expect(asked[i].at - asked[i - 1].end).toBeGreaterThanOrEqual(250);
  });

  // Production lists 129 offseason events of 2026, and the one with matches and no playoffs
  // (2026catstd) is the 18th: a rule that looks at only the first few candidates misses it.
  // Here every candidate list a rule walks has more than ten that do not qualify before the
  // one that does: offseason events with no matches and no teams, inactive teams with a team
  // year in the current season, and a current-season event that has a match.
  it("finds an entity that comes after more than ten candidates that do not qualify", async () => {
    const base = withExtras(await fixtureRows());
    const pad = Array.from({ length: 12 }, (_, i) => i);
    const row = (cols: Record<string, unknown>) => ({ cols, body: { ...cols } });
    const offseason = (key: string) => row({ key, year: 2026, country: "USA", state: "CA", district: null, type: "offseason", week: 9, num_teams: 0 });
    const inactive = (team: number) => row({ team, country: "USA", state: "CA", district: null, active: false });
    const played = row({ key: "2027aaplayed", year: 2027, country: "USA", state: "CA", district: null, type: "offseason", week: 0, num_teams: 2 });
    const tables = {
      ...base,
      events: [played, ...pad.map((i) => offseason(`2026aapad${i}`)), ...base.events],
      teams: [...pad.map((i) => inactive(99000 + i)), ...base.teams],
      team_years: [...pad.map((i) => row({ team: 99000 + i, year: 2027 })), ...base.team_years],
      matches: [row({ key: "2027aaplayed_qm1", year: 2027, event: "2027aaplayed", elim: false, comp_level: "qm" }), ...base.matches],
    };
    const c = await makeCatalogue("https://server.invalid", standIn(tables).io);
    expect(c.events.no_playoffs).toBe("2026catstd");
    expect(c.teams.no_events).toBeLessThan(99000);
    expect(tables.team_years.some((r) => r.cols.team === c.teams.no_events && r.cols.year === 2027)).toBe(false);
    expect(c.teams.offseason_only).toBeDefined();
    expect(c.events.no_matches).not.toBe("2027aaplayed");
    expect(tables.matches.some((m) => m.cols.event === c.events.no_matches)).toBe(false);
  });

  // Production's first district championship of an earlier season in another country is
  // 2025iscmp, whose row has no state: the rule asks for an event whose row names every
  // filter of a row (country, state, district, week), so it goes on past it. Here an event
  // like it comes first among the fixture's 2019 district championships.
  it("the district championship apart is one whose row names every filter", async () => {
    const base = withExtras(await fixtureRows());
    const cols = { key: "2019iscmp", year: 2019, country: "Israel", state: null, district: "isr", type: "district_cmp", week: 5, num_teams: 2 };
    const tables = {
      ...base,
      events: [{ cols, body: { ...cols } }, ...base.events],
      team_events: [{ cols: { team: 1577, event: "2019iscmp", year: 2019 }, body: { team: 1577, event: "2019iscmp", year: 2019 } }, ...base.team_events],
    };
    const c = await makeCatalogue("https://server.invalid", standIn(tables).io);
    expect(c.apart).toMatchObject({ event: "2019oncmp", country: "Canada" });
  });

  it("an entity no rule finds fails, naming it", async () => {
    const tables = await fixtureRows();
    await expect(makeCatalogue("https://server.invalid", standIn(tables).io)).rejects.toThrow(/no (country with a space|champs_div event)/);
  });
});
