// The synthetic test's request lines (the synthetic test document, "The generator" and
// "The parts"). Deterministic: the inputs are the route table (routes.ts, held to the API
// Worker's), the row store's schema and the catalogue; the order is fixed (route table
// order, parameter order, value class order); no clock and no randomness. A line's id is
// its part and its position in the part, so a run file's lines match across runs.
import type { Param } from "../params";
import type { Catalogue, PartName, RequestLine, Schema, TableName } from "./index";
import { PARTS, TABLE_NAMES } from "./index";
import { isPipelinePath, PASSED_THROUGH, SYNTHETIC_ROUTES, type SyntheticRoute } from "./routes";

type Profile = "production" | "fixture";

// One value as sent in a query string or a path segment: already encoded.
type Sent = string;
const enc = (v: string | number): Sent => encodeURIComponent(String(v));

// The list route of each table.
const LIST_OF: Record<TableName, string> = {
  year: "/v3/years",
  teams: "/v3/teams",
  team_years: "/v3/team_years",
  events: "/v3/events",
  team_events: "/v3/team_events",
  matches: "/v3/matches",
};

const ROUTE = (name: string): SyntheticRoute => SYNTHETIC_ROUTES.find((r) => r.name === name) as SyntheticRoute;
const LISTS = SYNTHETIC_ROUTES.filter((r) => r.kind === "list");
const SITES = SYNTHETIC_ROUTES.filter((r) => r.kind === "site");

// The event types of backend/src/types/enums.py.
const EVENT_TYPES = ["invalid", "regional", "district", "district_cmp", "champs_div", "einstein", "offseason"];
// The parameters that are not filters.
const NOT_FILTERS = new Set(["metric", "ascending", "limit", "offset", "no_cache", "minutes"]);
// The row store's own columns and the matches table's extra columns, none a metric.
const STORE_COLUMNS = ["rid", "k", "ord", "h", "body", "cols"];

const dedupe = (values: Sent[]): Sent[] => [...new Set(values)];
const title = (v: string) => (v === "" ? v : v[0].toUpperCase() + v.slice(1).toLowerCase());

// The bounds a parameter's values are chosen around: its own, or for a path integer the
// query parameter of the same name's.
function bounds(name: string, p: Param, c: Catalogue): { lo: number; hi: number } {
  if (p.kind !== "int") throw new Error(`${name} is not an integer parameter`);
  if (p.ge === undefined) {
    if (name === "year") return { lo: 2002, hi: c.seasons.current };
    if (name === "team") return { lo: 0, hi: 99999 };
    throw new Error(`no bounds for the path integer ${name}`);
  }
  const hi = p.le === "curr_year" ? c.seasons.current : p.le !== undefined ? p.le : (p.lt as number) - 1;
  return { lo: p.ge, hi };
}

function integerValues(name: string, p: Param, c: Catalogue): Sent[] {
  const { lo, hi } = bounds(name, p, c);
  const values: Sent[] = [lo, lo + 1, lo - 1, hi, hi - 1, hi + 1, 0, -1].map(enc);
  values.push("", "abc", "1.0", "1e3", "%2B1", "%201", "0x10", "2147483648", "9223372036854775808", "%EF%BC%91");
  if (name === "limit") values.push("2", "999", "1000");
  if (name === "offset") values.push("1000000000", "1000000001");
  return dedupe(values);
}

const BOOLEANS: Sent[] = ["true", "false", "1", "0", "yes", "no", "on", "off", "TRUE", "False", "", "maybe", "2"];

function textValues(name: string, c: Catalogue, profile: Profile): Sent[] {
  // Each value in its stored case; the first ones (the filters' most and fewest rows, the
  // first event type, the busiest event) also in upper case and title case.
  let known: string[];
  let cased: string[];
  if (name === "country" || name === "state") [known, cased] = [c.filters[name], c.filters[name]];
  else if (name === "district") [known, cased] = [[...c.filters.district, ...c.districts], c.filters.district];
  else if (name === "type") [known, cased] = [EVENT_TYPES, [EVENT_TYPES[1]]];
  else if (name === "event") [known, cased] = [Object.values(c.events), [c.events.busiest]];
  else throw new Error(`no text values for ${name}`);
  const values: Sent[] = known.map(enc);
  for (const v of cased) values.push(enc(v.toUpperCase()), enc(title(v)));
  values.push("Atlantis", "", enc(c.filters.spaced), c.filters.spaced.replaceAll(" ", "+"), "T%C3%BCrkiye");
  if (name === "district") values.push("norcal", "socal", "NORCAL", "Socal");
  if (name === "type") values.push("1");
  void profile;
  return dedupe(values);
}

function literalValues(p: Param, other: string): Sent[] {
  if (p.kind !== "literal") throw new Error("not a literal");
  return dedupe([...p.values.map(enc), ...p.values.map((v) => enc(v.toUpperCase())), "", enc(other)]);
}

// The values of a query parameter, by its kind.
function queryValues(route: SyntheticRoute, name: string, c: Catalogue, profile: Profile): Sent[] {
  const p = route.query[name];
  if (name === "metric" && p.kind === "str") {
    const column = TABLE_COLUMNS_CACHE.get(route.table)?.[1] as string;
    return dedupe([enc(column), enc(column.toUpperCase()), "", "no_such_column"]);
  }
  switch (p.kind) {
    case "int":
      return integerValues(name, p, c);
    case "bool":
      return BOOLEANS;
    case "str":
      return textValues(name, c, profile);
    case "literal":
      return literalValues(p, name === "elim" ? "time" : "elim");
  }
}

// Filled by generate() with the schema's columns, so queryValues can name a real column.
const TABLE_COLUMNS_CACHE = new Map<string, string[]>();

// A path segment's values beyond the catalogue's entities.
function keyValues(example: string): Sent[] {
  return ["2026zzzz", enc(example.toUpperCase()), "", `${enc(example)}%2Fx`, "a".repeat(300), enc(`${example}'--`)];
}

function pathIntValues(name: string, c: Catalogue): Sent[] {
  return dedupe([...integerValues(name, { kind: "int" }, c), "%2F1", "1".repeat(300), enc("1'--")]);
}

class Lines {
  readonly lines: RequestLine[] = [];
  private n = new Map<PartName, number>();

  add(part: PartName, path: string, query = "", extra: Partial<RequestLine> = {}): RequestLine {
    const i = this.n.get(part) ?? 0;
    this.n.set(part, i + 1);
    const pipeline = isPipelinePath(path);
    const line: RequestLine = {
      part,
      id: `${part}/${i}`,
      method: "GET",
      path,
      query,
      headers: [],
      sides: pipeline ? "worker" : "both",
      ...extra,
    };
    if (pipeline) line.sides = "worker";
    this.lines.push(line);
    return line;
  }
}

const q = (pairs: [string, Sent][]): string => pairs.map(([k, v]) => `${k}=${v}`).join("&");

function lookups(out: Lines, c: Catalogue): void {
  const s = c.seasons;
  const yearValues: Sent[] = [];
  for (let y = s.first - 1; y <= s.next; y++) yearValues.push(String(y));
  for (const v of dedupe([...yearValues, ...pathIntValues("year", c)])) out.add("lookups", `/v3/year/${v}`);

  const teams = teamList(c);
  for (const v of dedupe([...teams.map(enc), ...pathIntValues("team", c)])) out.add("lookups", `/v3/team/${v}`);

  for (const t of teams) out.add("lookups", `/v3/team_year/${t}/${s.previous}`);
  const famous = c.teams.famous[0];
  for (const y of [s.first, s.shortened, s.absent, s.current, s.next]) out.add("lookups", `/v3/team_year/${famous}/${y}`);
  for (const v of pathIntValues("team", c)) out.add("lookups", `/v3/team_year/${v}/${s.previous}`);
  for (const v of pathIntValues("year", c)) out.add("lookups", `/v3/team_year/${famous}/${v}`);

  const events = Object.values(c.events);
  for (const v of dedupe([...events.map(enc), ...keyValues(c.events.busiest)])) out.add("lookups", `/v3/event/${v}`);

  for (const [t, e] of c.team_events) out.add("lookups", `/v3/team_event/${t}/${e}`);
  const [t0, e0] = c.team_events[0];
  for (const v of pathIntValues("team", c)) out.add("lookups", `/v3/team_event/${v}/${e0}`);
  for (const v of keyValues(e0)) out.add("lookups", `/v3/team_event/${t0}/${v}`);

  const matches = Object.values(c.matches);
  for (const v of dedupe([...matches.map(enc), ...keyValues(matches[0])])) out.add("lookups", `/v3/match/${v}`);
}

function teamList(c: Catalogue): number[] {
  const t = c.teams;
  return [...new Set([...t.famous, t.highest, t.no_events, t.offseason_only, ...t.lettered, t.israeli, t.norcal, t.socal])];
}

// The page exceptions' path: the noteworthy route at the current season.
function routePath(route: SyntheticRoute, c: Catalogue): string {
  return route.template.replace("{year}", String(c.seasons.current));
}

function parameters(out: Lines, c: Catalogue, profile: Profile): void {
  const seen = new Set<string>();
  for (const route of [...LISTS, ...SITES]) {
    for (const name of Object.keys(route.query)) {
      // Over the fixture a parameter's whole value list is asked on the first route that
      // takes it, and its first six values (its bounds, or its catalogue values) on the
      // others: the reading is one function at both sides, the server's app is slow to ask.
      const all = queryValues(route, name, c, profile);
      const values = profile === "fixture" && seen.has(name) ? all.slice(0, 6) : all;
      seen.add(name);
      for (const v of values) {
        out.add("parameters", routePath(route, c), small(route, name, q([[name, v]]), profile));
      }
    }
  }
}

// In the fixture profile a list request about one parameter also asks `limit=5` (unless the
// parameter is the limit or the offset): a whole list of the fixture's tables is megabytes of
// team years, which the server's app answers slowly, and the parameter's reading is the point.
const FIXTURE_LIMIT = "limit=5";
function small(route: SyntheticRoute, name: string | null, query: string, profile: Profile): string {
  if (profile !== "fixture" || route.kind !== "list" || name === "limit" || name === "offset") return query;
  return `${query}&${FIXTURE_LIMIT}`;
}

// The page size of the metrics and walks: 100 in production; 20 over the small fixture.
const pageOf = (profile: Profile) => (profile === "production" ? 100 : 20);

function pairs(out: Lines, c: Catalogue, profile: Profile): void {
  for (const route of [...LISTS, ...SITES]) {
    const filters = Object.keys(route.query).filter((n) => !NOT_FILTERS.has(n));
    for (let i = 0; i < filters.length; i++) {
      for (let j = i + 1; j < filters.length; j++) {
        const [x, y] = [filters[i], filters[j]];
        const value = (row: Record<string, string>, name: string) => {
          const v = row[name];
          if (v === undefined) throw new Error(`the catalogue's anchor and apart need ${name}`);
          return enc(route.kind === "site" && name === "elim" ? (v === "true" ? "elim" : "qual") : v);
        };
        out.add("pairs", routePath(route, c), small(route, null, q([[x, value(c.anchor, x)], [y, value(c.anchor, y)]]), profile));
        out.add("pairs", routePath(route, c), small(route, null, q([[x, value(c.anchor, x)], [y, value(c.apart, y)]]), profile));
      }
    }
  }
}

function columnsOf(schema: Schema, table: TableName): string[] {
  const t = schema.tables[table];
  if (t === undefined) throw new Error(`schema.json has no table ${table}`);
  return t.columns.map(([name]) => name);
}

function metrics(out: Lines, c: Catalogue, schema: Schema, profile: Profile): void {
  const directions: (string | null)[] = profile === "production" ? [null, "true", "false"] : [null];
  for (const table of TABLE_NAMES) {
    for (const column of columnsOf(schema, table)) {
      for (const d of directions) {
        const parts: [string, Sent][] = [["metric", enc(column)]];
        if (d !== null) parts.push(["ascending", d]);
        parts.push(["limit", String(pageOf(profile))]);
        out.add("metrics", LIST_OF[table], q(parts));
      }
    }
  }
  for (const table of TABLE_NAMES) {
    if (c.table_rows[table] <= 100_000) continue;
    for (const column of columnsOf(schema, table).slice(0, 3)) {
      out.add("metrics", LIST_OF[table], q([["metric", enc(column)], ["limit", "100"], ["offset", "100000"]]));
    }
  }
  const extraMatches = schema.extra.matches;
  if (extraMatches === undefined) throw new Error("schema.json has no extra columns of matches");
  const nb = extraMatches.map(([name]) => name).find((n) => n.startsWith("nb_")) as string;
  for (const table of TABLE_NAMES) {
    const columns = columnsOf(schema, table);
    const other = TABLE_NAMES.map((t) => columnsOf(schema, t)).flat().find((col) => !columns.includes(col)) as string;
    const refused = [
      "no_such_column",
      columns[1].toUpperCase(),
      other,
      ...STORE_COLUMNS,
      "order_key",
      nb,
      "board_rows",
      "",
      "epa%3B--",
      "epa%20desc",
      "%65pa",
    ];
    for (const m of refused) out.add("metrics", LIST_OF[table], q([["metric", m.startsWith("%") || m.includes("%") ? m : enc(m)]]));
  }
}

// One walk: its pages at offsets 0, limit, 2·limit, … until a page holds fewer rows than
// its limit, as many as the scope's rows say (the runner asks further pages when the last
// one is full).
function walk(out: Lines, key: string, path: string, filter: string, rows: number, limit: number, sort: [string, Sent][] = []): void {
  const pages = Math.floor(rows / limit) + 1;
  for (let page = 0; page < pages; page++) {
    const parts: string[] = [];
    if (filter !== "") parts.push(filter);
    if (sort.length > 0) parts.push(q(sort));
    parts.push(q([["limit", String(limit)], ["offset", String(page * limit)]]));
    out.add("walks", path, parts.join("&"), { walk: { key, page, limit } });
  }
}

function walks(out: Lines, c: Catalogue, schema: Schema, profile: Profile): void {
  const page = pageOf(profile);
  for (const table of TABLE_NAMES) {
    const scope = c.walk_scopes[table];
    const columns = columnsOf(schema, table);
    const chosen = profile === "production" ? columns : columns.slice(0, 3);
    for (const column of chosen) {
      for (const d of ["true", "false"]) {
        walk(out, `${table}:${column}:${d}`, LIST_OF[table], scope.query, scope.rows, page, [["metric", enc(column)], ["ascending", d]]);
      }
    }
  }
  for (const route of LISTS) {
    const table = route.table as TableName;
    const scope = c.walk_scopes[table];
    walk(out, `${table}:scope`, route.template, scope.query, scope.rows, page);
    if (route.name === "team_events" || route.name === "matches") {
      const d = c.district_scopes[route.name];
      walk(out, `${table}:district`, route.template, d.query, d.rows, page);
    }
    if ("team" in route.query) {
      const rows = c.team_scope.rows[table as "team_years" | "team_events" | "matches"];
      walk(out, `${table}:team`, route.template, q([["team", enc(c.team_scope.team)]]), rows, page);
    }
  }
  const year = q([["year", enc(c.seasons.previous)]]);
  walk(out, "matches:bulk", "/v3/matches", year, c.bulk.matches, 1000);
  walk(out, "matches:bulk:time", "/v3/matches", year, c.bulk.matches, 1000, [["metric", "time"], ["ascending", "true"]]);
  walk(out, "matches:bulk:red_score", "/v3/matches", year, c.bulk.matches, 1000, [["metric", "red_score"], ["ascending", "false"]]);
  walk(out, "team_years:bulk", "/v3/team_years", year, c.bulk.team_years, 1000);
  walk(out, "team_years:bulk:epa", "/v3/team_years", year, c.bulk.team_years, 1000, [["metric", "epa"], ["ascending", "false"]]);
}

function seasons(out: Lines, c: Catalogue): void {
  for (let y = c.seasons.first; y <= c.seasons.next; y++) {
    out.add("seasons", "/v3/events", q([["year", enc(y)]]));
    out.add("seasons", "/v3/team_years", q([["year", enc(y)], ["metric", "epa"], ["limit", "5"]]));
    out.add("seasons", "/v3/team_events", q([["year", enc(y)], ["limit", "5"]]));
    out.add("seasons", "/v3/matches", q([["year", enc(y)], ["metric", "time"], ["limit", "5"]]));
    out.add("seasons", `/v3/site/noteworthy_matches/${y}`);
    out.add("seasons", "/v3/years", q([["metric", "year"], ["ascending", "true"], ["offset", enc(y - 2002)], ["limit", "1"]]));
  }
}

function entities(out: Lines, c: Catalogue): void {
  const t = c.teams;
  for (const team of [t.highest, t.no_events, t.offseason_only, ...t.lettered, t.israeli]) {
    out.add("entities", "/v3/team_years", q([["team", enc(team)]]));
    out.add("entities", "/v3/team_events", q([["team", enc(team)]]));
    out.add("entities", "/v3/matches", q([["team", enc(team)]]));
  }
  const e = c.events;
  for (const event of [e.no_matches, e.offseason, e.no_playoffs, e.israeli, e.champs_div, e.einstein, e.busiest]) {
    out.add("entities", "/v3/team_events", q([["event", enc(event)]]));
    out.add("entities", "/v3/matches", q([["event", enc(event)]]));
    out.add("entities", "/v3/matches", q([["event", enc(event)], ["elim", "true"]]));
  }
  // A season with no ranks yet: the current one.
  const curr = enc(c.seasons.current);
  out.add("entities", "/v3/team_events", q([["year", curr], ["metric", "rank"], ["limit", "10"]]));
  out.add("entities", "/v3/team_events", q([["year", curr], ["metric", "rank"], ["ascending", "true"], ["limit", "10"]]));
  out.add("entities", "/v3/team_years", q([["year", curr], ["metric", "epa"], ["limit", "10"]]));
  out.add("entities", "/v3/matches", q([["year", curr], ["limit", "10"]]));
  out.add("entities", "/v3/events", q([["year", curr], ["metric", "week"], ["limit", "10"]]));
  for (const [kind, key] of Object.entries(c.matches)) {
    if (kind !== "replayed" && kind !== "unplayed") continue;
    const event = key.split("_")[0];
    out.add("entities", "/v3/matches", q([["event", enc(event)]]));
  }
}

const ORIGINS: (string | null)[] = [
  null,
  "https://statbotics.popcornpenguins.com",
  "https://example.com",
  "null",
  "http://localhost:3000",
];

function http(out: Lines, c: Catalogue): void {
  const one = `/v3/team/${c.teams.famous[0]}`;
  const list = "/v3/teams";
  const listQuery = q([["limit", "5"]]);
  const site = "/v3/site/upcoming_matches";
  const add = (path: string, query: string, method: string, headers: [string, string][] = []) =>
    out.add("http", path, query, { method, headers });

  for (const method of ["POST", "PUT", "DELETE", "PATCH"]) {
    for (const path of [one, list, site, "/", "/info", "/v3/nowhere"]) add(path, "", method);
  }
  const heads = [one, list, site, "/", "/v3/", "/v3/years", `/v3/event/${c.events.busiest}`, "/v3/nowhere", "/docs", "/openapi.json"];
  for (const path of heads) add(path, "", "HEAD");

  for (const path of [list, site]) {
    for (const origin of ORIGINS) {
      for (const method of ["GET", "POST", "DELETE"]) {
        for (const asked of [null, "content-type", "x-custom, authorization"]) {
          const headers: [string, string][] = [];
          if (origin !== null) headers.push(["origin", origin]);
          headers.push(["access-control-request-method", method]);
          if (asked !== null) headers.push(["access-control-request-headers", asked]);
          add(path, "", "OPTIONS", headers);
        }
      }
      const simple: [string, string][] = [];
      if (origin !== null) simple.push(["origin", origin]);
      add(path, "", "GET", simple);
    }
  }

  for (const route of SYNTHETIC_ROUTES) {
    const path = route.template
      .replace("{year}", String(c.seasons.previous))
      .replace("{team}", String(c.teams.famous[0]))
      .replace("{event}", c.events.busiest)
      .replace("{match}", Object.values(c.matches)[0]);
    add(`${path}/`, "", "GET");
    add(path.replace(/\/([^/]*)$/, "$1"), "", "GET");
  }
  add("//v3/years", "", "GET");
  add("/v3//years", "", "GET");

  const unknown = [
    "/v3/teamz",
    "/v3/Team/254",
    "/V3/years",
    "/v3/years.json",
    "/v3/team_year/254",
    "/v3/team_year/254/2026/x",
    "/api/v3/years",
    "/favicon.ico",
    "/robots.txt",
    "/v2/team/254",
  ];
  for (const path of unknown) add(path, "", "GET");
  for (const path of ["/v3/data/", "/v3/data/update_curr_year", "/v3/site/update_curr_year", "/_row-store/main/meta"]) {
    add(path, "", "GET");
  }

  const event = c.events.busiest;
  add(`/v3/team/%3${String(c.teams.famous[0]).slice(0, 1)}${String(c.teams.famous[0]).slice(1)}`, "", "GET");
  add(`/v3/event/${[...event].map((ch) => `%${ch.charCodeAt(0).toString(16).toUpperCase()}`).join("")}`, "", "GET");
  add("/v3/teams", q([["country", enc(c.filters.spaced).replaceAll("%20", "+")]]), "GET");
  add("/v3/teams", q([["country", enc(c.filters.spaced)]]), "GET");
  add("/v3/teams", "country=A%26B", "GET");
  add("/v3/teams", "limit=5;offset=1", "GET");
  add("/v3/teams", "limit=5&&offset=1", "GET");
  add("/v3/teams", "&limit=5", "GET");
  add("/v3/teams", "limit=5&", "GET");
  add("/v3/teams", "country=%FF", "GET");
  add("/v3/teams", "country=%C0%AF", "GET");
  add("/v3/teams", "country=%00", "GET");

  const twice: Record<string, [Sent, Sent]> = {
    limit: ["5", "7"],
    year: [enc(c.seasons.previous), enc(c.seasons.previous - 1)],
    metric: ["", ""],
    ascending: ["true", "false"],
    district: [enc(c.filters.district[0]), enc(c.filters.district[c.filters.district.length - 1])],
  };
  for (const route of LISTS) {
    for (const [name, [first, last]] of Object.entries(twice)) {
      if (!(name in route.query)) continue;
      const columns = TABLE_COLUMNS_CACHE.get(route.table) as string[];
      const pair: [Sent, Sent] = name === "metric" ? [enc(columns[1]), enc(columns[2])] : [first, last];
      const given: [string, Sent][] = [[name, pair[0]], [name, pair[1]]];
      if (name !== "limit") given.push(["limit", "5"]);
      add(route.template, q(given), "GET");
    }
  }

  const bulk = q([["year", enc(c.seasons.previous)], ["limit", "1000"]]);
  for (const ae of [null, "identity", "gzip", "br", "deflate", "zstd", "*", "gzip;q=0, identity"]) {
    for (const [path, query] of [[one, ""], ["/v3/matches", bulk], ["/v3/nowhere", ""]]) {
      const encoding: [string, string][] = [];
      if (ae !== null) encoding.push(["accept-encoding", ae]);
      add(path, query, "GET", encoding);
    }
  }
  const conditional: [string, string][] = [
    ["range", "bytes=0-99"],
    ["range", "bytes=100-"],
    ["range", "bytes=-50"],
    ["range", "bytes=x-y"],
    ["if-none-match", "*"],
    ["if-none-match", '"0123456789abcdef"'],
    ["if-modified-since", "Sat, 01 Jan 2000 00:00:00 GMT"],
    ["if-modified-since", "Fri, 01 Jan 2100 00:00:00 GMT"],
  ];
  for (const [path, query] of [[one, ""], [list, listQuery]]) {
    for (const h of conditional) add(path, query, "GET", [h]);
  }
  add("/v3/teams", `${listQuery}&x=${"a".repeat(9000 - listQuery.length - 3)}`, "GET");
  add(list, listQuery, "GET", [["cookie", `session=${"c".repeat(7 * 1024 - 8)}`]]);

  for (const path of ["/", "/docs", "/redoc", "/docs/oauth2-redirect", "/openapi.json", "/info", "/v3/data/failures"]) {
    add(path, "", "GET");
  }
  add("/v3/data/failures", "since=2026-12-01T00%3A00%3A00Z", "GET");
  add("/v3/data/failures", "since=bad", "GET");
}

// The legacy slice: the HTTP part's lines but the pipeline's paths, asked through the
// legacy API address and of the test address directly.
function httpLegacy(out: Lines, httpLines: RequestLine[]): void {
  for (const l of httpLines) {
    if (isPipelinePath(l.path)) continue;
    out.add("http-legacy", l.path, l.query, { method: l.method, headers: l.headers, sides: "worker" });
  }
}

// The limits on one client (api-worker/src/limits/index.ts, CAP_IN_FLIGHT, QUEUE_WAIT_MS and
// BUDGET_PER_MINUTE; test/s1/generator.test.ts holds them equal): at most 4 requests in
// flight, a request past them queued for up to 30 s and then answered 429, and past 600
// requests a minute a request answered 429 at once.
export const CLIENT_IN_FLIGHT = 4;
export const QUEUE_WAIT_MS = 30_000;
export const BUDGET_PER_MINUTE = 600;

// The bursts part (the synthetic test document, "The parts" and "The bursts and the limits"):
// seven bursts. Five page bursts: 33 bulk pages of the bursting client (the runner's own user
// agent), sent at most CLIENT_IN_FLIGHT at a time. The app burst: four app clients, each with
// its own user agent and each at most CLIENT_IN_FLIGHT at a time, together 4 bulk pages and 36
// of a team's matches, as the heaviest real burst of several clients (`Scouty/0.1`, 4 client
// ids, Fri 2026-12-18 10:18 PT: 4 bulk pages of team years and about 30 of a team's matches).
// The over-limit burst: 9 whole-table sorts and 20 bulk pages of the over-limit client at once,
// past its limit, then further whole-table sorts as its answers come, until one is refused.
// Beside every burst the second client asks one lookup at a time for as long as the burst's
// own clients are asking; its lines are a supply the runner draws on.
//
// A burst's own lines are its fixed lines, every one asked, then a supply the runner draws on
// by the burst's own measure (scripts/synthetic-test.ts, `bursts`):
// - a page burst's bursting client and each app client go on from their supply while the
//   second client has fewer than SECOND_FROM_ROW_STORE_MIN lookups from the row store, so a
//   burst the row store answers fast still lasts long enough to judge the second client by;
// - the over-limit client keeps more requests waiting than the queue can let through in its
//   30 s at the rate its answers come, until one is refused.
// The supplies' sizes: the bursting client and an app client ask at most CLIENT_IN_FLIGHT at a
// time while the second client asks one, waiting SECOND_CLIENT_EVERY_MS after each answer, so
// for each lookup of the second client one of them asks at most 4 × (1 + 100 ms / its own
// answer's time); PAGE_MORE covers bulk pages of 50 ms or more, APP_MORE lookups of 25 ms or
// more, five lookups over. The over-limit client sends at most half its budget in all
// (OVER_LIMIT_MOST), so its budget never refuses it and every refusal is the queue's.
export const PAGE_BURSTS = 5;
export const APP_BURST = 5;
export const OVER_LIMIT_BURST = 6;
export const BURSTS = 7;
export const BURST_PAGES = 33;
export const PAGE_MORE = 60;
export const APP_CLIENTS = 4;
export const APP_PAGES = 1;
export const APP_LOOKUPS = 9;
export const APP_MORE = 100;
export const OVER_LIMIT_SORTS = 9;
export const OVER_LIMIT_PAGES = 20;
export const OVER_LIMIT_MOST = BUDGET_PER_MINUTE / 2;
export const OVER_LIMIT_MORE = OVER_LIMIT_MOST - OVER_LIMIT_SORTS - OVER_LIMIT_PAGES;
// The second client's supply of lookups: one about every 0.15 s covers a page burst or the
// app burst of 45 s, and the over-limit burst of two minutes (its last request sent up to
// about 30 s in, refused 30 s later).
export const SECOND_LOOKUPS = 300;
export const SECOND_LOOKUPS_OVER_LIMIT = 800;
export const SECOND_CLIENT_AGENT = "statbotics-synthetic-test/1 second-client";
export const OVER_LIMIT_CLIENT_AGENT = "statbotics-synthetic-test/1 over-limit-client";
export const appClientAgent = (k: number): string => `statbotics-synthetic-test/1 app-client-${k + 1}`;

export type BurstClient = "bursting" | "app" | "over-limit" | "second";

// Each burst's own lines (its own clients': fixed, then supply), then the second client's supply.
const APP_BLOCK = APP_PAGES + APP_LOOKUPS + APP_MORE;
function burstSizes(n: number): { own: number; second: number } {
  if (n < PAGE_BURSTS) return { own: BURST_PAGES + PAGE_MORE, second: SECOND_LOOKUPS };
  if (n === APP_BURST) return { own: APP_CLIENTS * APP_BLOCK, second: SECOND_LOOKUPS };
  return { own: OVER_LIMIT_MOST, second: SECOND_LOOKUPS_OVER_LIMIT };
}

export type BurstRole = { burst: number; client: BurstClient; app?: number; more?: true };

/**
 * A line of the bursts part by its position in the part: its burst (0 to 4 the page bursts,
 * APP_BURST, OVER_LIMIT_BURST), its client, for an app client which one (0 to 3), and `more`
 * for a line of an own client's supply (asked by the burst's own measure, not every time).
 */
export function burstRole(index: number): BurstRole {
  let at = index;
  for (let n = 0; n < BURSTS; n++) {
    const { own, second } = burstSizes(n);
    if (at < own) {
      if (n < PAGE_BURSTS) return at < BURST_PAGES ? { burst: n, client: "bursting" } : { burst: n, client: "bursting", more: true };
      if (n === APP_BURST) {
        const app = Math.floor(at / APP_BLOCK);
        return at % APP_BLOCK < APP_PAGES + APP_LOOKUPS ? { burst: n, client: "app", app } : { burst: n, client: "app", app, more: true };
      }
      return at < OVER_LIMIT_SORTS + OVER_LIMIT_PAGES ? { burst: n, client: "over-limit" } : { burst: n, client: "over-limit", more: true };
    }
    if (at < own + second) return { burst: n, client: "second" };
    at -= own + second;
  }
  throw new Error(`synthetic: no line ${index} in the bursts part`);
}

// `run` makes the part's requests differ from run to run (the runner gives the minute its run
// started): an answer is cached for a day under the publish number in force, so a run asking
// what an earlier run asked under the same number would be answered from the cache, not the
// row store. The runner still tells each answer from the cache from one from the row store.
function bursts(out: Lines, c: Catalogue, run: number): void {
  const rows = c.bulk.matches;
  const sorts: [string, Sent][][] = [[], [["metric", "time"]], [["metric", "time"], ["ascending", "true"]], [["metric", "red_score"]], [["metric", "blue_score"]]];
  // 1 to spacing - 1 past a page's place: never 0, so never an offset another part asks.
  const shift = (spacing: number): number => 1 + (run % Math.max(1, spacing - 1));
  const years: number[] = [];
  for (let y = c.seasons.first; y <= c.seasons.previous; y++) if (y !== c.seasons.absent) years.push(y);
  // Team numbers for the lookups, each used once in the part, starting where `run` says.
  let k = 0;
  const team = (): number => 1 + ((run * 131 + k++) % 9999);
  // The app clients' teams, each used once: a run's APP_CLIENTS × (APP_LOOKUPS + APP_MORE)
  // teams in a row, the next run's starting past them.
  const APP_TEAMS = APP_CLIENTS * (APP_LOOKUPS + APP_MORE);
  let j = 0;
  const appTeam = (): number => 1 + ((run * (APP_TEAMS + 1) + j++) % 9999);
  const second = (n: number): void => {
    for (let i = 0; i < burstSizes(n).second; i++) {
      const parts: [string, Sent][] = [["team", String(team())], ["year", String(years[i % years.length])]];
      out.add("bursts", "/v3/matches", q(parts), { sides: "worker", headers: [["user-agent", SECOND_CLIENT_AGENT]], status: 200 });
    }
  };
  // The page bursts' supplies: the season's matches by key, ascending (an order no fixed page
  // asks), the five bursts' pages interleaved on one spread so no two pages of the part, nor of
  // two runs, are one request.
  const moreSpacing = Math.floor(rows / (PAGE_BURSTS * PAGE_MORE));
  for (let b = 0; b < PAGE_BURSTS; b++) {
    for (let i = 0; i < BURST_PAGES; i++) {
      const offset = Math.floor((i * rows) / BURST_PAGES) + shift(Math.floor(rows / BURST_PAGES));
      const parts: [string, Sent][] = [["year", enc(c.seasons.previous)], ...sorts[b], ["limit", "1000"], ["offset", String(offset)]];
      out.add("bursts", "/v3/matches", q(parts), { sides: "worker", status: 200 });
    }
    for (let i = 0; i < PAGE_MORE; i++) {
      const offset = (i * PAGE_BURSTS + b) * moreSpacing + shift(moreSpacing);
      const parts: [string, Sent][] = [["year", enc(c.seasons.previous)], ["metric", "key"], ["ascending", "true"], ["limit", "1000"], ["offset", String(offset)]];
      out.add("bursts", "/v3/matches", q(parts), { sides: "worker", status: 200 });
    }
    second(b);
  }
  // The app burst: each app client's bulk page of team years, then its team's matches, then
  // its supply of further teams' matches.
  for (let a = 0; a < APP_CLIENTS; a++) {
    const agent: [string, string] = ["user-agent", appClientAgent(a)];
    for (let i = 0; i < APP_PAGES; i++) {
      const parts: [string, Sent][] = [["year", enc(c.seasons.previous)], ["metric", "epa"], ["limit", "1000"], ["offset", String(1000 * (a * APP_PAGES + i) + shift(1000))]];
      out.add("bursts", "/v3/team_years", q(parts), { sides: "worker", headers: [agent], status: 200 });
    }
    for (let i = 0; i < APP_LOOKUPS + APP_MORE; i++) {
      const parts: [string, Sent][] = [["team", String(appTeam())], ["year", enc(c.seasons.previous)], ["metric", "time"], ["limit", "15"]];
      out.add("bursts", "/v3/matches", q(parts), { sides: "worker", headers: [agent], status: 200 });
    }
  }
  second(APP_BURST);
  // The over-limit burst: whole-table sorts of the matches (each seconds long at the row
  // store, so the requests queued behind them wait past QUEUE_WAIT_MS, as `make burst-measure
  // SORTS=9 BULK=20` showed on Mon 2026-12-21: 17 and 20 refused after 30 s), at offsets no
  // other part asks, and bulk pages in an order no other part asks.
  const over: [string, string] = ["user-agent", OVER_LIMIT_CLIENT_AGENT];
  const sortBy = ["time", "red_score", "blue_score"];
  for (let i = 0; i < OVER_LIMIT_SORTS; i++) {
    const parts: [string, Sent][] = [["metric", sortBy[i % sortBy.length]], ["ascending", i % 2 === 0 ? "true" : "false"], ["limit", "100"], ["offset", String(24_000 * (i + 1) + shift(997))]];
    out.add("bursts", "/v3/matches", q(parts), { sides: "worker", headers: [over] });
  }
  for (let i = 0; i < OVER_LIMIT_PAGES; i++) {
    const offset = Math.floor((i * rows) / OVER_LIMIT_PAGES) + shift(Math.floor(rows / OVER_LIMIT_PAGES));
    const parts: [string, Sent][] = [["year", enc(c.seasons.previous)], ["metric", "key"], ["ascending", "false"], ["limit", "1000"], ["offset", String(offset)]];
    out.add("bursts", "/v3/matches", q(parts), { sides: "worker", headers: [over] });
  }
  // The supply: further whole-table sorts, each seconds long at the row store, which reads
  // such sorts one at a time (stepped.ts, `takesTurn`), so the queue lets few through in its
  // 30 s; a limit of 99 keeps them apart from the fixed sorts.
  for (let i = 0; i < OVER_LIMIT_MORE; i++) {
    const parts: [string, Sent][] = [["metric", sortBy[i % sortBy.length]], ["ascending", Math.floor(i / sortBy.length) % 2 === 0 ? "true" : "false"], ["limit", "99"], ["offset", String(1000 + ((i * 7919) % 200_000) + shift(997))]];
    out.add("bursts", "/v3/matches", q(parts), { sides: "worker", headers: [over] });
  }
  second(OVER_LIMIT_BURST);
}

function idle(out: Lines, c: Catalogue): void {
  for (let i = 0; i < 3; i++) {
    out.add("idle", `/v3/team/${c.teams.famous[0]}`, "", { sides: "worker" });
    out.add("idle", "/v3/matches", q([["year", enc(c.seasons.previous)], ["limit", "1000"]]), { sides: "worker" });
  }
}

export const PUBLISH_LOOKUPS = 20;
export const PUBLISH_PAGES = 5;

// One publish's lines: 20 lookups and 5 bulk pages while it is open, then one request asked
// before the publish asked again after its commit (the last line, of both sides). Each line
// states the status its answer must have: the catalogue's lettered teams are teams whose
// `/v3/team/{t}` the server answers 404 (make-catalogue.ts), every other line 200.
function publish(out: Lines, c: Catalogue): void {
  const teams = teamList(c);
  for (let i = 0; i < PUBLISH_LOOKUPS; i++) {
    const t = teams[i % teams.length];
    out.add("publish", `/v3/team/${t}`, "", { sides: "worker", status: c.teams.lettered.includes(t) ? 404 : 200 });
  }
  for (let i = 0; i < PUBLISH_PAGES; i++) {
    out.add("publish", "/v3/matches", q([["year", enc(c.seasons.previous)], ["limit", "1000"], ["offset", String(i * 1000)]]), { sides: "worker", status: 200 });
  }
  out.add("publish", "/v3/team_years", q([["year", enc(c.seasons.current)], ["metric", "epa"], ["limit", "100"]]), { status: 200 });
}

// `run` varies the bursts part only (its `bursts` above); the same inputs give the same lines.
export function generate(profile: Profile, catalogue: Catalogue, schema: Schema, run = 0): RequestLine[] {
  for (const table of TABLE_NAMES) TABLE_COLUMNS_CACHE.set(table, columnsOf(schema, table));
  const out = new Lines();
  lookups(out, catalogue);
  parameters(out, catalogue, profile);
  pairs(out, catalogue, profile);
  metrics(out, catalogue, schema, profile);
  walks(out, catalogue, schema, profile);
  seasons(out, catalogue);
  entities(out, catalogue);
  http(out, catalogue);
  if (profile === "fixture") {
    // The parts asked of both sides, but the passed-through paths, whose answers are the
    // server's own at both sides.
    return out.lines.filter((l) => l.sides === "both" && !PASSED_THROUGH.has(l.path));
  }
  httpLegacy(out, out.lines.filter((l) => l.part === "http"));
  bursts(out, catalogue, run);
  idle(out, catalogue);
  publish(out, catalogue);
  return out.lines;
}

export function partCounts(lines: readonly RequestLine[]): Record<PartName, number> {
  const counts = Object.fromEntries(PARTS.map((p) => [p, 0])) as Record<PartName, number>;
  for (const l of lines) counts[l.part] += 1;
  return counts;
}
