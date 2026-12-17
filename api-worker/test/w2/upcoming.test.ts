// The filtered Upcoming list of the Matches page, answered from the row store
// (interfaces, section 7.5): the server's answer, byte for byte.
import { describe, expect, it } from "vitest";
import { answerUpcoming, type UpcomingParams } from "../../src/site";
import { byteLength, sha256, VECTORS, withVectors } from "./vectors";

const DEFAULTS: UpcomingParams = { minutes: -1, limit: 100, metric: "predicted_time" };

type Item = { match: { key: string; time: number; pred: { red_score: number | null; blue_score: number | null } } };

const keysOf = (body: string) => (JSON.parse(body) as Item[]).map((r) => r.match.key);

// The value the server sorts by (src/db_duckdb/main.py `get_upcoming_matches`).
function sortValue(metric: UpcomingParams["metric"], item: Item): number | null {
  const { red_score: red, blue_score: blue } = item.match.pred;
  if (metric === "time") return item.match.time;
  if (metric === "max_epa") return red === null ? blue : blue === null ? red : Math.max(red, blue);
  if (metric === "sum_epa") return red === null || blue === null ? null : red + blue;
  if (metric === "diff_epa") return red === null || blue === null ? null : Math.abs(red - blue);
  throw new Error(`the server gives ${metric} no order`);
}

// The server's order among matches of equal sort value is DuckDB's and not specified:
// equal when the sort values run alike and each run holds the same rows, byte for byte.
function equalUnderTies(metric: UpcomingParams["metric"], a: string, b: string): boolean {
  if (metric === "predicted_time") return false;
  const rowsOf = (body: string) =>
    (JSON.parse(body) as Item[]).map((item) => ({ value: sortValue(metric, item), text: JSON.stringify(item) }));
  const [ra, rb] = [rowsOf(a), rowsOf(b)];
  if (ra.length !== rb.length || ra.some((r, i) => r.value !== rb[i].value)) return false;
  const runs = (rows: { value: number | null; text: string }[]) => {
    const out = new Map<number | null, string[]>();
    for (const r of rows) out.set(r.value, [...(out.get(r.value) ?? []), r.text]);
    return [...out.values()].map((texts) => texts.sort().join("\n"));
  };
  return JSON.stringify(runs(ra)) === JSON.stringify(runs(rb));
}

describe("the filtered Upcoming list", () => {
  it("each vector's answer is the server's, byte for byte", async () => {
    expect(VECTORS.upcoming.length).toBeGreaterThan(10);
    let exact = 0;
    for (const v of VECTORS.upcoming) {
      const params = v.params as UpcomingParams;
      const got = await withVectors((sql) => answerUpcoming(sql, params, VECTORS.meta, VECTORS.now_ms));
      expect(got.status, v.request).toBe(v.status);
      expect(byteLength(got.body), v.request).toBe(v.length);
      if (got.body === v.body) {
        expect(await sha256(got.body), v.request).toBe(v.sha256);
        exact += 1;
      } else {
        expect(equalUnderTies(params.metric, got.body, v.body as string), v.request).toBe(true);
      }
    }
    expect(exact).toBeGreaterThan(VECTORS.upcoming.length - 5);
  });

  it("upcoming reads only meta.upcoming_seasons", async () => {
    const all = await withVectors((sql) => answerUpcoming(sql, DEFAULTS, VECTORS.meta, VECTORS.now_ms));
    expect(keysOf(all.body).length).toBeGreaterThan(0);
    for (const seasons of [[], [VECTORS.year + 1]]) {
      const meta = { ...VECTORS.meta, upcoming_seasons: seasons };
      const got = await withVectors((sql) => answerUpcoming(sql, DEFAULTS, meta, VECTORS.now_ms));
      expect(got).toEqual({ status: 200, body: "[]" });
    }
    const both = { ...VECTORS.meta, upcoming_seasons: [VECTORS.year + 1, VECTORS.year] };
    const got = await withVectors((sql) => answerUpcoming(sql, DEFAULTS, both, VECTORS.now_ms));
    expect(got.body).toBe(all.body);
  });

  it("upcoming reads from now minus five minutes", async () => {
    const first = VECTORS.rows.matches
      .filter((r) => r.cols.status === "Upcoming" && r.cols.predicted_time !== null)
      .map((r) => ({ key: r.k, at: r.cols.predicted_time as number }))
      .sort((a, b) => a.at - b.at)[0];
    const ask = (nowS: number) =>
      withVectors((sql) => answerUpcoming(sql, DEFAULTS, VECTORS.meta, nowS * 1000 + 999)).then((a) => keysOf(a.body));
    // Strictly after now minus five minutes: a match predicted exactly then is left out.
    expect(await ask(first.at + 300)).not.toContain(first.key);
    expect(await ask(first.at + 299)).toContain(first.key);
    // Strictly before the end of the span (`minutes` from now minus five minutes).
    const window = (minutes: number, nowS: number) =>
      withVectors((sql) => answerUpcoming(sql, { ...DEFAULTS, minutes }, VECTORS.meta, nowS * 1000)).then((a) => keysOf(a.body));
    expect(await window(10, first.at - 300)).not.toContain(first.key);
    expect(await window(10, first.at - 299)).toContain(first.key);
  });
});
