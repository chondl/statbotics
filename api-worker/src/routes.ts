// The route table and each route's parameters (interfaces, section 7.1), and the answer
// to a request for a public path: routing as Starlette routes the server's app (a path
// with one slash too many or too few is a 307 to the other when that one is a route; a
// route asked with another method is a 405), the CORS middleware's preflight, and the
// read from the row store through the cache. Besides the row store's routes, the paths the
// server answers otherwise (interfaces 16.3): `/`, FastAPI's documentation pages (copies,
// docs/), the passed-through paths (server_paths.ts); every other path, the pipeline's
// included, is the server's 404.
import { answerCached } from "./cache";
import type { Made } from "./cache";
import { docsAnswer } from "./docs";
import type { Param, ParamSpec } from "./params";
import { canonicalQuery, percentDecode } from "./params";
import { rowStore } from "./row_store";
import { passThrough, SERVER_PATHS } from "./server_paths";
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

// The server's own `/` (`main.py`'s `read_root`).
const HELLO = JSON.stringify({ Hello: "World" });
// FastAPI's documentation pages, answered from the copies of the server's (interfaces 16.6).
export const DOCS_PATHS: ReadonlySet<string> = new Set(["/openapi.json", "/docs", "/redoc", "/docs/oauth2-redirect"]);

/**
 * A path of the pipeline's (`/v3/data/*` but the failure check, and the gate
 * `/v3/site/update_curr_year`), with or without its last slash: the server answers it at
 * its own address only (the plan's decision 24), so the API Worker answers it 404 at every
 * address and never asks the server for it, a copy's comparison included.
 */
export function pipelinePath(path: string): boolean {
  const p = path.endsWith("/") ? path.slice(0, -1) : path;
  if (p === "/v3/site/update_curr_year") return true;
  return (p === "/v3/data" || p.startsWith("/v3/data/")) && !SERVER_PATHS.has(p);
}

/** A path whose copy is answered and not compared: a passed-through path or a pipeline path. */
export function uncompared(path: string): boolean {
  return SERVER_PATHS.has(path) || pipelinePath(path);
}

export function familyOf(path: string): string {
  if (SERVER_PATHS.has(path)) return "server_path";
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
  // The time the request waited for the publish number; null for a path that needs none.
  inForceMs: number | null;
};

export function json(status: number, body: string, extra: Record<string, string> = {}): Response {
  return new Response(body, { status, headers: { "content-type": JSON_TYPE, ...extra } });
}

// Whether a request is a CORS preflight, which the server's CORS middleware answers before
// any route, whatever the path.
export function isPreflight(request: Request): boolean {
  return request.method === "OPTIONS" && request.headers.has("origin") && request.headers.has("access-control-request-method");
}

const CORS_METHODS = ["DELETE", "GET", "HEAD", "OPTIONS", "PATCH", "POST", "PUT"];

// The CORS middleware's preflight answer (allow every origin, method and header, with
// credentials): the origin echoed, as Starlette's CORSMiddleware answers it; a method it
// does not list (its comparison is exact: `get` is not `GET`) is its 400.
function preflight(request: Request): Response {
  const headers: Record<string, string> = {
    vary: "Origin",
    "access-control-allow-methods": CORS_METHODS.join(", "),
    "access-control-max-age": "600",
    "access-control-allow-credentials": "true",
    "access-control-allow-origin": request.headers.get("origin") as string,
    "content-type": "text/plain; charset=utf-8",
  };
  const asked = request.headers.get("access-control-request-headers");
  if (asked !== null) headers["access-control-allow-headers"] = asked;
  if (!CORS_METHODS.includes(request.headers.get("access-control-request-method") as string)) {
    return new Response("Disallowed CORS method", { status: 400, headers });
  }
  return new Response("OK", { status: 200, headers });
}

/**
 * The server's 405 for a route asked with another method. A `HEAD` has no body and the
 * length of the body it would have had, as the server's answer carries it.
 */
export function notAllowed(method: string): Response {
  return jsonFor(method, 405, NOT_ALLOWED, { allow: "GET" });
}

/**
 * A JSON answer to a request of `method`: to a `HEAD`, no body and the length of the body
 * a `GET` would have had, as the server's answer carries it (the runtime has no body to
 * measure); to any other method, `json`'s.
 */
export function jsonFor(method: string, status: number, body: string, extra: Record<string, string> = {}): Response {
  if (method !== "HEAD") return json(status, body, extra);
  const length = String(new TextEncoder().encode(body).length);
  return new Response(null, { status, headers: { ...extra, "content-length": length, "content-type": JSON_TYPE } });
}

function withSlashToggled(path: string): string {
  return path.endsWith("/") ? path.slice(0, -1) : `${path}/`;
}

// A path the server answers, other than by its 404: the routes, the roots, `/`, the
// documentation pages and the passed-through paths. Its slash toggled is a 307 to it.
function served(path: string): boolean {
  return match(path) !== null || path === "/" || DOCS_PATHS.has(path) || SERVER_PATHS.has(path);
}

/**
 * The answer to a request for any public path. `host` is the address the client asked (the
 * Worker's own host, or for a forwarded request or a copy the API address it carries),
 * which a slash redirect names with `https`.
 */
export async function route(request: Request, env: Env, ctx: ExecutionContext, host: string): Promise<Answered> {
  const url = new URL(request.url);
  const path = percentDecode(url.pathname);
  const family = familyOf(path);
  const plain = (response: Response): Answered => ({ response, family, cached: false, storeMs: null, timing: null, inForceMs: null });

  if (isPreflight(request)) return plain(preflight(request));
  if (path === "/") return plain(request.method === "GET" ? json(200, HELLO) : notAllowed(request.method));
  if (DOCS_PATHS.has(path)) {
    const copy = docsAnswer(path, request.method);
    if (copy === null) throw new Error(`the documentation copies hold no ${path}`);
    return plain(copy);
  }
  if (SERVER_PATHS.has(path)) return plain(await passThrough(request, env));
  const found = match(path);
  if (found === null) {
    if (path !== "/" && served(withSlashToggled(path))) {
      // Starlette's RedirectResponse: no body, no content type.
      const location = `https://${host}${withSlashToggled(url.pathname)}${url.search}`;
      return plain(new Response(null, { status: 307, headers: { "content-length": "0", location } }));
    }
    return plain(jsonFor(request.method, 404, NOT_FOUND));
  }
  if (request.method !== "GET") return plain(notAllowed(request.method));
  if ("root" in found) return plain(json(200, found.root));

  const { def, pathValues } = found;
  const fromStore = async (): Promise<Made> => {
    const answer = await rowStore(env, "main").read({ route: def.name, params: { path: pathValues, query: url.search } });
    return {
      status: answer.status,
      body: answer.body,
      timing: answer.timing,
      headers: {
        "content-type": JSON_TYPE,
        "x-row-store-rows-read": String(answer.timing.rows_read),
        "x-row-store-age-ms": String(answer.timing.instance_age_ms),
        "x-row-store-idle-ms": answer.timing.idle_ms === null ? "first" : String(answer.timing.idle_ms),
      },
    };
  };
  // A read the row store fails, or cannot be reached for, raises: index.ts answers it 500
  // with one Sentry error (interfaces 7.1).
  const parts = { query: canonicalQuery(def.query, url.search), timed: def.name === "upcoming" };
  const got = await answerCached(request, env, ctx, fromStore, family, parts);
  return { response: got.response, family, cached: got.cached, storeMs: got.storeMs, timing: got.timing, inForceMs: got.inForceMs };
}
