// The route table is held to the server's (interfaces 16.3; the plan's decision 37):
// backend/tests/data/api_routes.json, made from the server's app by
// backend/scripts/make_api_routes.py, names every route of the app with its parameters.
// Each public `/v3` route and page exception is a route of `ROUTES` with exactly its path and
// query parameters, in its handler's order; every other route of the app is one the API
// Worker answers otherwise. So a route or parameter the server gains fails here.
import { describe, expect, it } from "vitest";
import routesJson from "../../../backend/tests/data/api_routes.json";
import { DOCS_PATHS, match, pipelinePath, ROUTES } from "../../src/routes";
import { SERVER_PATHS } from "../../src/server_paths";

type ServerRoute = { path: string; methods: string[]; in_schema: boolean; path_params: string[]; query_params: string[] };
const SERVER = routesJson as unknown as ServerRoute[];

// The server's routes the API Worker does not answer from the row store, and how it does.
function answeredOtherwise(r: ServerRoute): string | null {
  if (r.path === "/") return "the server's own bytes";
  if (r.path === "/v3/") return "the root";
  if (SERVER_PATHS.has(r.path)) return "passed through";
  if (pipelinePath(r.path)) return "404, the pipeline's";
  return null;
}

describe("the route table", () => {
  it("`ROUTES` names exactly the routes and query parameters of `backend/tests/data/api_routes.json`", () => {
    const fromStore = SERVER.filter((r) => answeredOtherwise(r) === null);
    expect(fromStore.map((r) => r.path).sort()).toEqual(ROUTES.map((r) => r.template).sort());
    for (const r of fromStore) {
      const def = ROUTES.find((d) => d.template === r.path);
      expect([r.path, r.methods, Object.keys(def!.path), Object.keys(def!.query)]).toEqual([
        r.path,
        ["GET"],
        r.path_params,
        r.query_params,
      ]);
    }
  });

  it("every other route of the server's is answered otherwise, and the API Worker answers no path the server has not", () => {
    const otherwise = SERVER.filter((r) => answeredOtherwise(r) !== null).map((r) => r.path);
    expect(otherwise).toEqual(expect.arrayContaining(["/", "/v3/", "/info", "/v3/data/failures", "/v3/site/update_curr_year"]));
    for (const path of SERVER_PATHS) expect(SERVER.some((r) => r.path === path)).toBe(true);
    // The roots the Worker answers are the server's.
    expect(match("/v3/")).toMatchObject({ root: expect.any(String) });
    // FastAPI's documentation pages are no API route of the app's; they are copies (16.6).
    for (const path of DOCS_PATHS) expect(SERVER.some((r) => r.path === path)).toBe(false);
  });
});
