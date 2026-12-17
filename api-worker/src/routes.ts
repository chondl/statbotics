// The route table and each route's parameters (interfaces, section 7.1), and the answer
// to a request for a public path: routing as Starlette routes the server's app (a path
// with one slash too many or too few is a 307 to the other when that one is a route; a
// route asked with another method is a 405), the CORS middleware's preflight, and the
// read from the row store through the cache.
import { answerCached } from "./cache";
import type { Made } from "./cache";
import type { Param, ParamSpec } from "./params";
import { canonicalQuery, percentDecode } from "./params";
import { rowStore } from "./row_store";
import type { Env, StoreTiming } from "./types";

export type RouteKind = "one" | "list" | "site";
export type RouteDef = {
  name: string;
  template: string;
  kind: RouteKind;
  table: string;
  path: ParamSpec;
  query: ParamSpec;
  regex: RegExp;
};

const int = (bounds: Omit<Extract<Param, { kind: "int" }>, "kind"> = {}): Param => ({ kind: "int", ...bounds });
const str: Param = { kind: "str" };
const bool: Param = { kind: "bool" };

// src/api/query.py's bounded parameters.
const TEAM = int({ ge: 0, lt: 100000 });
const YEAR = int({ ge: 2002, le: "curr_year" });
const WEEK = int({ ge: 0, le: 8 });
const LIMIT = int({ ge: 1, le: 1000 });
const OFFSET = int({ ge: 0, le: 1_000_000_000 });
const ELIM_SITE: Param = { kind: "literal", values: ["qual", "elim"] };
const SORT = { metric: str, ascending: bool, limit: LIMIT, offset: OFFSET };

// Each route's parameters in the order its handler declares them (the order of a 422's
// list), as in src/api/*.py and src/site/match.py.
const TABLE: Omit<RouteDef, "regex">[] = [
  { name: "year", template: "/v3/year/{year}", kind: "one", table: "year", path: { year: int() }, query: {} },
  { name: "years", template: "/v3/years", kind: "list", table: "year", path: {}, query: { ...SORT } },
  { name: "team", template: "/v3/team/{team}", kind: "one", table: "teams", path: { team: int() }, query: {} },
  {
    name: "teams",
    template: "/v3/teams",
    kind: "list",
    table: "teams",
    path: {},
    query: { country: str, state: str, district: str, active: bool, ...SORT },
  },
  {
    name: "team_year",
    template: "/v3/team_year/{team}/{year}",
    kind: "one",
    table: "team_years",
    path: { team: int(), year: int() },
    query: {},
  },
  {
    name: "team_years",
    template: "/v3/team_years",
    kind: "list",
    table: "team_years",
    path: {},
    query: { team: TEAM, year: YEAR, country: str, state: str, district: str, ...SORT },
  },
  { name: "event", template: "/v3/event/{event}", kind: "one", table: "events", path: { event: str }, query: {} },
  {
    name: "events",
    template: "/v3/events",
    kind: "list",
    table: "events",
    path: {},
    query: { year: YEAR, country: str, state: str, district: str, type: str, week: WEEK, ...SORT },
  },
  {
    name: "team_event",
    template: "/v3/team_event/{team}/{event}",
    kind: "one",
    table: "team_events",
    path: { team: int(), event: str },
    query: {},
  },
  {
    name: "team_events",
    template: "/v3/team_events",
    kind: "list",
    table: "team_events",
    path: {},
    query: {
      team: TEAM,
      year: YEAR,
      event: str,
      country: str,
      state: str,
      district: str,
      type: str,
      week: WEEK,
      ...SORT,
    },
  },
  { name: "match", template: "/v3/match/{match}", kind: "one", table: "matches", path: { match: str }, query: {} },
  {
    name: "matches",
    template: "/v3/matches",
    kind: "list",
    table: "matches",
    path: {},
    query: { team: TEAM, year: YEAR, event: str, week: WEEK, elim: bool, district: str, ...SORT },
  },
  {
    name: "upcoming",
    template: "/v3/site/upcoming_matches",
    kind: "site",
    table: "matches",
    path: {},
    query: {
      country: str,
      state: str,
      district: str,
      elim: ELIM_SITE,
      minutes: int({ ge: -1, le: 60 * 24 * 366, default: -1 }),
      limit: int({ ge: 1, le: 1000, default: 100 }),
      metric: {
        kind: "literal",
        values: ["predicted_time", "max_epa", "sum_epa", "diff_epa", "time"],
        default: "predicted_time",
      },
      no_cache: bool,
    },
  },
  {
    name: "noteworthy",
    template: "/v3/site/noteworthy_matches/{year}",
    kind: "site",
    table: "matches",
    path: { year: int() },
    query: {
      country: str,
      state: str,
      district: str,
      elim: ELIM_SITE,
      week: int({ ge: 0, le: 9 }),
      no_cache: bool,
    },
  },
];

const compile = (template: string) =>
  new RegExp(`^${template.replace(/[.*+?^$()|[\]\\]/g, "\\$&").replace(/\{[a-z_]+\}/g, "([^/]+)")}$`);

export const ROUTES: readonly RouteDef[] = TABLE.map((r) => ({ ...r, regex: compile(r.template) }));
export const ROUTES_BY_NAME: Readonly<Record<string, RouteDef>> = Object.fromEntries(ROUTES.map((r) => [r.name, r]));

// The server answers `/v3/` with the first of its entity routers' roots, the Year
// router's (each router's "/" is mounted at "/v3/"); the entities' own roots
// (`/v3/year/`, …) are no route of the server's and answer 404.
const ROOTS: Record<string, string> = { "/v3/": JSON.stringify({ name: "Year V3 Router" }) };

export type Matched = { def: RouteDef; pathValues: string[] } | { root: string };

export function match(path: string): Matched | null {
  if (path in ROOTS) return { root: ROOTS[path] };
  for (const def of ROUTES) {
    const m = def.regex.exec(path);
    if (m !== null) return { def, pathValues: m.slice(1) };
  }
  return null;
}

// api_lines.family's families, by route template.
const FAMILY: Record<string, string> = {
  year: "year",
  years: "year",
  team: "team",
  teams: "teams",
  team_year: "team_year",
  team_years: "team_year",
  event: "event",
  events: "event",
  team_event: "team_event",
  team_events: "team_event",
  match: "match",
  matches: "match",
  upcoming: "upcoming",
  noteworthy: "noteworthy",
};

export function familyOf(path: string): string {
  const m = match(path);
  if (m === null || "root" in m) return "other";
  return FAMILY[m.def.name];
}

export const JSON_TYPE = "application/json";
const NOT_FOUND = JSON.stringify({ detail: "Not Found" });
const NOT_ALLOWED = JSON.stringify({ detail: "Method Not Allowed" });
export const SERVER_ERROR = JSON.stringify({ detail: "Internal Server Error" });

// What index.ts reports of one answer in its request line.
export type Answered = {
  response: Response;
  family: string;
  cached: boolean;
  storeMs: number | null;
  timing: StoreTiming | null;
};

export function json(status: number, body: string, extra: Record<string, string> = {}): Response {
  return new Response(body, { status, headers: { "content-type": JSON_TYPE, ...extra } });
}

// The CORS middleware's preflight answer (allow every origin, method and header, with
// credentials): the origin echoed, as Starlette's CORSMiddleware answers it.
function preflight(request: Request): Response {
  const headers: Record<string, string> = {
    "access-control-allow-origin": request.headers.get("origin") as string,
    "access-control-allow-methods": "DELETE, GET, HEAD, OPTIONS, PATCH, POST, PUT",
    "access-control-max-age": "600",
    "access-control-allow-credentials": "true",
    "content-type": "text/plain; charset=utf-8",
    vary: "Origin",
  };
  const asked = request.headers.get("access-control-request-headers");
  if (asked !== null) headers["access-control-allow-headers"] = asked;
  return new Response("OK", { status: 200, headers });
}

function withSlashToggled(path: string): string {
  return path.endsWith("/") ? path.slice(0, -1) : `${path}/`;
}

// The answer to a request for any path outside /_row-store/.
export async function route(request: Request, env: Env, ctx: ExecutionContext): Promise<Answered> {
  const url = new URL(request.url);
  const path = percentDecode(url.pathname);
  const family = familyOf(path);
  const plain = (response: Response): Answered => ({ response, family, cached: false, storeMs: null, timing: null });

  if (
    request.method === "OPTIONS" &&
    request.headers.has("origin") &&
    request.headers.has("access-control-request-method")
  ) {
    return plain(preflight(request));
  }
  const found = match(path);
  if (found === null) {
    if (path !== "/" && match(withSlashToggled(path)) !== null) {
      const location = `${url.origin}${withSlashToggled(url.pathname)}${url.search}`;
      return plain(new Response(null, { status: 307, headers: { location } }));
    }
    return plain(json(404, NOT_FOUND));
  }
  if (request.method !== "GET") {
    return plain(json(405, request.method === "HEAD" ? "" : NOT_ALLOWED, { allow: "GET" }));
  }
  if ("root" in found) return plain(json(200, found.root));

  const { def, pathValues } = found;
  let storeMs: number | null = null;
  let timing: StoreTiming | null = null;
  const fromStore = async (): Promise<Made> => {
    const started = performance.now();
    const answer = await rowStore(env, "main").read({ route: def.name, params: { path: pathValues, query: url.search } });
    storeMs = performance.now() - started;
    timing = answer.timing;
    return {
      status: answer.status,
      body: answer.body,
      headers: {
        "content-type": JSON_TYPE,
        "x-row-store-query-ms": String(answer.timing.query_ms),
        "x-row-store-age-ms": String(answer.timing.instance_age_ms),
        "x-row-store-idle-ms": answer.timing.idle_ms === null ? "first" : String(answer.timing.idle_ms),
      },
    };
  };
  // A read the row store fails, or cannot be reached for, raises: index.ts answers it 500
  // with one Sentry error (interfaces 7.1).
  const parts = { query: canonicalQuery(def.query, url.search), timed: def.name === "upcoming" };
  const { response, cached } = await answerCached(request, env, ctx, fromStore, family, parts);
  return { response, family, cached, storeMs, timing };
}
