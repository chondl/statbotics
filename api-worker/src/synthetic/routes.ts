// The public routes as the synthetic test's generator reads them: each route's path and
// query parameters, their kinds and bounds. The same table as `ROUTES` in src/routes.ts,
// kept here because that module reaches the row store and the cache, which the runner,
// a Node script, cannot load. test/s1/generator.test.ts holds the two equal, so a
// parameter the API Worker takes cannot be missing from the generator.
import type { Param, ParamSpec } from "../params";

export type SyntheticRoute = {
  name: string;
  template: string;
  kind: "one" | "list" | "site";
  table: string;
  path: ParamSpec;
  query: ParamSpec;
};

const int = (bounds: Omit<Extract<Param, { kind: "int" }>, "kind"> = {}): Param => ({ kind: "int", ...bounds });
const str: Param = { kind: "str" };
const bool: Param = { kind: "bool" };

const TEAM = int({ ge: 0, lt: 100000 });
const YEAR = int({ ge: 2002, le: "curr_year" });
const WEEK = int({ ge: 0, le: 8 });
const LIMIT = int({ ge: 1, le: 1000 });
const OFFSET = int({ ge: 0, le: 1_000_000_000 });
const ELIM_SITE: Param = { kind: "literal", values: ["qual", "elim"] };
const SORT = { metric: str, ascending: bool, limit: LIMIT, offset: OFFSET };

export const SYNTHETIC_ROUTES: readonly SyntheticRoute[] = [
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
    query: { team: TEAM, year: YEAR, event: str, country: str, state: str, district: str, type: str, week: WEEK, ...SORT },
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
    query: { country: str, state: str, district: str, elim: ELIM_SITE, week: int({ ge: 0, le: 9 }), no_cache: bool },
  },
];

// The paths of the pipeline and of the publish protocol: asked of the test address only,
// never of the server (a `GET /v3/data/reset_all_years` there would rebuild every season).
// The path is judged as the server would route it: percent-decoded, repeated slashes as
// one, any case.
export function isPipelinePath(sent: string): boolean {
  const path = decodedPath(sent).replace(/\/{2,}/g, "/").toLowerCase();
  if (path === "/v3/data/failures") return false;
  return (
    path === "/v3/data" ||
    path.startsWith("/v3/data/") ||
    path === "/v3/site/update_curr_year" ||
    path.startsWith("/v3/site/update_curr_year/") ||
    path.startsWith("/_row-store/") ||
    path === "/_row-store"
  );
}

// Every %XX decoded, repeatedly, so `%2564ata` is judged as `data`; a malformed sequence
// stays as sent.
function decodedPath(path: string): string {
  let current = path;
  for (let i = 0; i < 4; i++) {
    const next = current.replace(/%([0-9a-fA-F]{2})/g, (_, hex: string) => String.fromCharCode(parseInt(hex, 16)));
    if (next === current) return current;
    current = next;
  }
  return current;
}

// The paths the API Worker answers with the server's own answer (interfaces 16.5).
export const PASSED_THROUGH: ReadonlySet<string> = new Set(["/info", "/v3/data/failures"]);
