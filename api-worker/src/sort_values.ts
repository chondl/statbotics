// The sort values the live comparison reads (scripts/compare-live.ts, src/compare):
//
//   GET /_compare/sort-values?path=<list route>&metric=<column>&key=<row key>…
//
// answers `200 {"values": {key: value}}`: each key's value of the metric as the row store
// sorts the list by it (`year`'s metrics read from `cols`), a key the route's table does
// not hold left out. The server's answers do not carry every sort value (a year's
// `foul_mean` before 2016, a match's `red_foul`) and order the rows of a tie as its plan
// happens to, so the comparison judges a tie by these values. A path that is not a list
// route is 404; no `metric`, a metric that is no column (the list's own 400), no key or
// more than MAX_KEYS keys is 400; another method is 405. Read only, from the row store
// `main`, never cached.
import { SORT_VALUES_MAX_KEYS as MAX_KEYS } from "./compare";
import type { SortValuesParams } from "./queries";
import { SORT_VALUES } from "./queries";
import { json, ROUTES } from "./routes";
import { rowStore } from "./row_store";
import type { Env } from "./types";

export const SORT_VALUES_PATH = "/_compare/sort-values";

const detail = (text: string) => JSON.stringify({ detail: text });

export async function sortValues(request: Request, env: Env): Promise<Response> {
  if (request.method !== "GET") {
    return json(405, request.method === "HEAD" ? "" : detail("Method Not Allowed"), { allow: "GET" });
  }
  const url = new URL(request.url);
  const path = url.searchParams.get("path");
  const def = ROUTES.find((r) => r.kind === "list" && r.template === path);
  if (def === undefined) return json(404, detail("Not Found"));
  const metric = url.searchParams.get("metric");
  if (metric === null || metric === "") return json(400, detail("metric is required"));
  const keys = url.searchParams.getAll("key");
  if (keys.length === 0) return json(400, detail("at least one key"));
  if (keys.length > MAX_KEYS) return json(400, detail(`at most ${MAX_KEYS} keys`));
  const params: SortValuesParams = { table: def.table, metric, keys };
  const answer = await rowStore(env, "main").read({ route: SORT_VALUES, params });
  return json(answer.status, answer.body);
}
