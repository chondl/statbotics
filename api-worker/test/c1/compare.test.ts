// Equal under ties: when two answers to one request count as the same (interfaces 9.4).
import { describe, expect, it } from "vitest";
import { equalUnderTies, firstDifference, rowKey } from "../../src/compare";
import type { Answer } from "../../src/types";
import liveVectors from "./live_vectors.json";

// Answers recorded from the server and the test address that the live comparison counted
// as differences, with each row's sort value (the live differences document).
type LiveVector = { note: string; request: string; server: string; worker: string; sort_values: Record<string, number> };
const LIVE_VECTORS = liveVectors as LiveVector[];

const json = "application/json";
const answer = (body: unknown, status = 200, contentType = json): Answer => ({
  status,
  contentType,
  body: JSON.stringify(body),
});
const url = (pathAndQuery: string) => new URL(`https://api.invalid${pathAndQuery}`);

// Team years whose metric is read from the row store's columns by key, as the suite's
// comparison reads it; the bodies carry the value elsewhere.
const ty = (team: number, value: number, extra: Record<string, unknown> = {}) => ({
  team,
  year: 2026,
  epa: { total_points: value },
  ...extra,
});
const values: Record<string, number> = {};
const valueOf = (key: string) => values[key];
for (const [team, value] of [[1, 9], [2, 8], [3, 8], [4, 8], [5, 7], [6, 7], [7, 7], [8, 7]] as const) {
  values[`${team}_2026`] = value;
}

describe("equal under ties", () => {
  it("equal bytes are equal", () => {
    const a = answer([ty(1, 9), ty(2, 8)]);
    expect(equalUnderTies(url("/v3/team_years?year=2026"), a, { ...a })).toEqual({ kind: "equal" });
    const e = answer({ detail: "Not Found" }, 404);
    expect(equalUnderTies(url("/v3/team/1"), e, { ...e })).toEqual({ kind: "equal" });
  });

  it("a metric sort with a tie run in another order is equal under ties", () => {
    const req = url("/v3/team_years?year=2026&metric=epa&limit=5");
    const a = answer([ty(1, 9), ty(2, 8), ty(3, 8), ty(4, 8), ty(5, 7)]);
    const b = answer([ty(1, 9), ty(4, 8), ty(2, 8), ty(3, 8), ty(5, 7)]);
    expect(equalUnderTies(req, a, b, valueOf)).toEqual({ kind: "ties" });
  });

  it("a tie recorded live is equal under ties through the row store's sort values, and differs without them", () => {
    for (const v of LIVE_VECTORS) {
      const req = url(v.request);
      const server = { status: 200, contentType: json, body: v.server };
      const worker = { status: 200, contentType: json, body: v.worker };
      expect([v.request, equalUnderTies(req, server, worker, (k) => v.sort_values[k]).kind]).toEqual([v.request, "ties"]);
      expect([v.request, equalUnderTies(req, server, worker).kind]).toEqual([v.request, "differ"]);
    }
  });

  it("a metric's value may be read from the row itself when it is a field of the row", () => {
    const req = url("/v3/matches?year=2026&metric=time&limit=3");
    const m = (key: string, time: number) => ({ key, time });
    const a = answer([m("x_qm1", 5), m("x_qm2", 5), m("x_qm3", 6)]);
    const b = answer([m("x_qm2", 5), m("x_qm1", 5), m("x_qm3", 6)]);
    expect(equalUnderTies(req, a, b)).toEqual({ kind: "ties" });
  });

  it("a tie run cut at the page's end holding other rows of the run's value is equal under ties", () => {
    const req = url("/v3/team_years?year=2026&metric=epa&limit=6");
    const a = answer([ty(1, 9), ty(2, 8), ty(3, 8), ty(4, 8), ty(5, 7), ty(6, 7)]);
    const b = answer([ty(1, 9), ty(3, 8), ty(2, 8), ty(4, 8), ty(8, 7), ty(5, 7)]);
    expect(equalUnderTies(req, a, b, valueOf)).toEqual({ kind: "ties" });
  });

  it("a tie run cut at the page's start of an offset page holding other rows of the run's value is equal under ties", () => {
    const req = url("/v3/team_years?year=2026&metric=epa&limit=3&offset=2");
    const a = answer([ty(3, 8), ty(4, 8), ty(5, 7)]);
    const b = answer([ty(2, 8), ty(4, 8), ty(5, 7)]);
    expect(equalUnderTies(req, a, b, valueOf)).toEqual({ kind: "ties" });
  });

  it("a row of a cut run that both sides hold must be equal on both", () => {
    const req = url("/v3/team_years?year=2026&metric=epa&limit=6");
    const a = answer([ty(1, 9), ty(2, 8), ty(3, 8), ty(4, 8), ty(5, 7), ty(6, 7)]);
    const b = answer([ty(1, 9), ty(2, 8), ty(3, 8), ty(4, 8), ty(6, 7, { name: "x" }), ty(5, 7)]);
    // Named at the row's place in the first answer.
    expect(equalUnderTies(req, a, b, valueOf)).toEqual({ kind: "differ", pointer: "/5/name", a: undefined, b: '"x"' });
  });

  it("/v3/matches with any district and /v3/team_events with a half, without metric, in another order are equal under ties", () => {
    const rows = [{ key: "a", event: "e1" }, { key: "b", event: "e2" }, { key: "c", event: "e1" }];
    const a = answer(rows);
    const b = answer([rows[2], rows[0], rows[1]]);
    for (const q of ["/v3/matches?district=ont", "/v3/matches?district=norcal&year=2026",
                     "/v3/team_events?district=norcal", "/v3/team_events?year=2026&district=socal"]) {
      expect(equalUnderTies(url(q), a, b)).toEqual({ kind: "ties" });
    }
  });

  it("a page of such a list holding other rows of the whole list is equal under ties, given both whole lists", () => {
    // The server's order there is its plan's, so its LIMIT keeps rows of its plan's
    // choosing (the live differences document): a page is any rows of the whole list.
    const rows = ["a", "b", "c", "d", "e"].map((key) => ({ key, event: "e1" }));
    const whole = { a: rows, b: [rows[4], rows[3], rows[2], rows[1], rows[0]] };
    for (const q of ["/v3/matches?district=ont&limit=2", "/v3/team_events?district=norcal&limit=2&offset=1",
                     "/v3/team_events?district=socal&district=socal&limit=2"]) {
      expect(equalUnderTies(url(q), answer([rows[3], rows[4]]), answer([rows[0], rows[1]]), undefined, whole))
        .toEqual({ kind: "ties" });
    }
  });

  it("a request with no limit is a page too, of the route's default limit", () => {
    // `/v3/matches?district=ont` answers its first 1,000 of 7,030 rows (the synthetic test's
    // run of Sat 2026-12-19): a page of the plan's choosing, like one with `limit`.
    const rows = ["a", "b", "c", "d", "e"].map((key) => ({ key, event: "e1" }));
    const whole = { a: rows, b: [rows[4], rows[3], rows[2], rows[1], rows[0]] };
    expect(equalUnderTies(url("/v3/matches?district=ont"), answer([rows[3], rows[4]]), answer([rows[0], rows[1]]), undefined, whole))
      .toEqual({ kind: "ties" });
  });

  it("the server's whole list read page by page may hold a row twice and miss another", () => {
    // Its pages of such a list overlap: /v3/matches?district=ont read 1,000 rows a page
    // gave 7,030 rows, 6,196 of them distinct (the live differences document).
    const rows = ["a", "b", "c", "d"].map((key) => ({ key, event: "e1" }));
    const whole = { a: [rows[0], rows[1], rows[1], rows[3]], b: rows };
    expect(equalUnderTies(url("/v3/matches?district=ont&limit=2"), answer([rows[1], rows[3]]), answer([rows[0], rows[1]]), undefined, whole))
      .toEqual({ kind: "ties" });
  });

  it("a page of such a list differs when a row is no row of the other side's whole list, or the whole lists differ", () => {
    const rows = ["a", "b", "c"].map((key) => ({ key, event: "e1" }));
    const req = url("/v3/matches?district=ont&limit=2");
    const page = answer([rows[0], rows[1]]);
    // The server's page holds a row the Worker's whole list does not.
    const stray = { key: "z", event: "e1" };
    expect(equalUnderTies(req, answer([stray, rows[1]]), page, undefined, { a: [stray, ...rows], b: rows }))
      .toEqual({ kind: "differ", pointer: "/0", a: JSON.stringify(stray), b: undefined });
    // A row both whole lists hold, with another body on one side.
    const changed = { key: "c", event: "e2" };
    expect(equalUnderTies(req, answer([rows[2], rows[1]]), page, undefined, { a: rows, b: [rows[0], rows[1], changed] }))
      .toEqual({ kind: "differ", pointer: "/0", a: JSON.stringify(rows[2]), b: undefined });
    // Pages of other lengths.
    expect(equalUnderTies(req, answer([rows[2]]), page, undefined, { a: rows, b: rows }).kind).toBe("differ");
    // Whole lists of other lengths.
    expect(equalUnderTies(req, answer([rows[2], rows[1]]), page, undefined, { a: rows.slice(1), b: rows }))
      .toEqual({ kind: "differ", pointer: "", a: "whole list of 2 rows", b: "whole list of 3 rows" });
    // Without the whole lists a page that holds other rows differs.
    expect(equalUnderTies(req, answer([rows[2], rows[1]]), page).kind).toBe("differ");
    // A request whose order is the server's ord is never judged so.
    expect(equalUnderTies(url("/v3/matches?year=2026&limit=2"), answer([rows[2], rows[1]]), page, undefined, { a: rows, b: rows }).kind)
      .toBe("differ");
  });

  it("another order is a difference for any other list without metric", () => {
    const rows = [{ key: "a" }, { key: "b" }];
    const a = answer(rows);
    const b = answer([rows[1], rows[0]]);
    for (const q of ["/v3/matches?year=2026", "/v3/team_events?district=ca", "/v3/events?district=norcal"]) {
      expect(equalUnderTies(url(q), a, b)).toEqual({ kind: "differ", pointer: "/0/key", a: '"a"', b: '"b"' });
    }
  });

  it("any other difference differs, with its first JSON pointer", () => {
    const req = url("/v3/team_years?year=2026&metric=epa&limit=5");
    // The sequence of the metric's values differs.
    const a = answer([ty(1, 9), ty(2, 8), ty(3, 8), ty(5, 7), ty(6, 7)]);
    const b = answer([ty(1, 9), ty(2, 8), ty(5, 7), ty(3, 8), ty(6, 7)]);
    expect(equalUnderTies(req, a, b, valueOf)).toEqual({ kind: "differ", pointer: "/2/team", a: "3", b: "5" });
    // A row of a run not at the page's end differs in a field.
    const c = answer([ty(1, 9), ty(2, 8), ty(3, 8, { name: "a" }), ty(4, 8), ty(5, 7)]);
    const d = answer([ty(1, 9), ty(3, 8, { name: "b" }), ty(2, 8), ty(4, 8), ty(5, 7)]);
    expect(equalUnderTies(req, c, d, valueOf)).toEqual({ kind: "differ", pointer: "/2/name", a: '"a"', b: '"b"' });
    // A row of such a run that only one side holds.
    const f = answer([ty(1, 9), ty(2, 8), ty(3, 8), ty(4, 8), ty(5, 7)]);
    const g = answer([ty(1, 9), ty(2, 8), ty(7, 8), ty(4, 8), ty(5, 7)]);
    values["7_2026"] = 8;
    expect(equalUnderTies(req, f, g, valueOf)).toEqual({ kind: "differ", pointer: "/2", a: JSON.stringify(ty(3, 8)), b: undefined });
    delete values["7_2026"];
    // Lengths differ.
    expect(equalUnderTies(req, answer([ty(1, 9)]), answer([ty(1, 9), ty(2, 8)]), valueOf))
      .toEqual({ kind: "differ", pointer: "/1", a: undefined, b: '{"team":2,"year":2026,"epa":{"total_points":8}}' });
    // Status and content type.
    expect(equalUnderTies(req, answer([]), answer([], 500))).toEqual({ kind: "differ", a: "status 200", b: "status 500" });
    expect(equalUnderTies(req, answer([]), answer([], 200, "text/plain")))
      .toEqual({ kind: "differ", a: "content-type application/json", b: "content-type text/plain" });
    // A single row.
    expect(equalUnderTies(url("/v3/team/1"), answer({ team: 1, name: "a", x: [1, 2] }), answer({ team: 1, name: "a", x: [1, 3] })))
      .toEqual({ kind: "differ", pointer: "/x/1", a: "2", b: "3" });
    // A key only one side has.
    expect(equalUnderTies(url("/v3/team/1"), answer({ team: 1 }), answer({ team: 1, name: "a" })))
      .toEqual({ kind: "differ", pointer: "/name", a: undefined, b: '"a"' });
  });

  it("a metric whose value cannot be read for a row is a difference, not a pass", () => {
    // Without sortValueOf, and with no field of the metric's name in the rows (or one that
    // is no single value), the runs cannot be known.
    const a = answer([ty(1, 9), ty(2, 9)]);
    const b = answer([ty(2, 9), ty(1, 9)]);
    for (const metric of ["epa_start", "epa"]) {
      const req = url(`/v3/team_years?year=2026&metric=${metric}&limit=2`);
      expect(equalUnderTies(req, a, b)).toEqual({ kind: "differ", pointer: "/0/team", a: "1", b: "2" });
    }
  });

  it("the metric FastAPI reads is a repeated parameter's last value", () => {
    const req = url("/v3/matches?year=2026&metric=nope&metric=time&limit=2");
    const m = (key: string, time: number) => ({ key, time });
    expect(equalUnderTies(req, answer([m("a", 1), m("b", 1)]), answer([m("b", 1), m("a", 1)]))).toEqual({ kind: "ties" });
  });

  it("bodies equal as JSON but not as bytes differ at the root, naming where the bytes part", () => {
    const req = url("/v3/team/1");
    const v = equalUnderTies(req, { status: 200, contentType: json, body: '{"x":1.0}' }, { status: 200, contentType: json, body: '{"x":1}' });
    expect(v).toEqual({ kind: "differ", pointer: "", a: '{"x":1.0}', b: '{"x":1}' });
  });

  it("a body that is not JSON differs at the root", () => {
    const v = equalUnderTies(url("/v3/"), { status: 500, contentType: "text/plain", body: "oops" },
      { status: 500, contentType: "text/plain", body: "oops!" });
    expect(v).toEqual({ kind: "differ", pointer: "", a: "oops", b: "oops!" });
  });
});

describe("the pieces", () => {
  it("rowKey names a row as the row store's k for each list route", () => {
    expect(rowKey("/v3/matches", { key: "2026x_qm1" })).toBe("2026x_qm1");
    expect(rowKey("/v3/events", { key: "2026x" })).toBe("2026x");
    expect(rowKey("/v3/team_events", { team: 254, event: "2026x" })).toBe("254_2026x");
    expect(rowKey("/v3/team_years", { team: 254, year: 2026 })).toBe("254_2026");
    expect(rowKey("/v3/teams", { team: 254 })).toBe("254");
    expect(rowKey("/v3/years", { year: 2026 })).toBe("2026");
    expect(rowKey("/v3/nope", { year: 2026 })).toBeUndefined();
  });

  it("firstDifference escapes a pointer's tokens", () => {
    expect(firstDifference({ "a/b": { "~": 1 } }, { "a/b": { "~": 2 } })).toBe("/a~1b/~0");
    expect(firstDifference([1, 2], [1, 2])).toBeUndefined();
  });
});
