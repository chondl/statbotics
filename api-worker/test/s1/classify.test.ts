// How the synthetic test classifies a line asked of two sides (the synthetic test document,
// "How results are classified" and "Server defects"): hand-made vectors for each class,
// each server defect's signature and each kind of unstable evidence.
import { describe, expect, it } from "vitest";
import { IN_FORCE_MAX_AGE_MS } from "../../src/cache_bound";
import { classify, judgeAfterCommit, judgeAgain, judgeWalk, type Observed, type RequestLine } from "../../src/synthetic";
import legacyRedirectsJson from "./night-2026-12-20/legacy-redirects.json";

const encoder = new TextEncoder();
const JSON_TYPE: [string, string] = ["content-type", "application/json"];

function obs(status: number, body: unknown, headers: [string, string][] = [JSON_TYPE], host = "api-test.example"): Observed {
  const text = typeof body === "string" ? body : JSON.stringify(body);
  return { status, headers, body: encoder.encode(text), headersMs: 10, endMs: 20, host };
}

function line(path: string, query = "", part: RequestLine["part"] = "parameters", walk?: RequestLine["walk"]): RequestLine {
  const l: RequestLine = { part, id: `${part}/0`, method: "GET", path, query, headers: [], sides: "both" };
  if (walk !== undefined) l.walk = walk;
  return l;
}

// A side of a line as the run file keeps it (status, headers, the body's SHA-256), and the
// addresses the run of Sun 2026-12-20 asked: the legacy slice's side A is the legacy API
// address, its side B the test address.
type KeptSide = { status: number; headers: [string, string][]; sha256: string };
const legacyRedirects = legacyRedirectsJson as unknown as { id: string; path: string; query: string; a: KeptSide; b: KeptSide }[];
const LEGACY_HOST = "api-statbotics.iterativerefinement.com";
const TEST_HOST = "api-test-statbotics.popcornpenguins.com";
const EMPTY_SHA256 = "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855";

// A kept side replayed as an answer. The run file keeps no body; the redirects' bodies were
// empty (their hash is the empty body's), and a test that gives another body says so.
function kept(side: KeptSide, host: string, body?: string): Observed {
  if (body === undefined && side.sha256 !== EMPTY_SHA256) throw new Error("a kept side with a body needs that body given");
  return obs(side.status, body ?? "", side.headers, host);
}

const team = (n: number, epa: number) => ({ team: n, epa });
const match = (key: string, v = 0) => ({ key, time: v });

describe("the synthetic test's classes", () => {
  it("equal: the same status, content type and bytes", () => {
    expect(classify(line("/v3/team/254"), obs(200, { team: 254 }), obs(200, { team: 254 })).kind).toBe("equal");
    // Outside the HTTP part no header is compared.
    const b = obs(200, { team: 254 }, [JSON_TYPE, ["x-other", "1"]]);
    expect(classify(line("/v3/team/254"), obs(200, { team: 254 }), b).kind).toBe("equal");
  });

  it("equal under ties: a run of equal metric values in another order", () => {
    const l = line("/v3/teams", "metric=epa&limit=3");
    const a = obs(200, [team(1, 5), team(2, 5), team(3, 1)]);
    const b = obs(200, [team(2, 5), team(1, 5), team(3, 1)]);
    expect(classify(l, a, b).kind).toBe("ties");
    // The values read from the row store where given.
    const values: Record<string, number> = { "1": 9, "2": 9, "3": 1 };
    expect(classify(l, a, b, (k) => values[k]).kind).toBe("ties");
  });

  it("equal under ties for a list whose order the server's plan decides", () => {
    const l = line("/v3/matches", "district=ont");
    expect(classify(l, obs(200, [match("m1"), match("m2")]), obs(200, [match("m2"), match("m1")])).kind).toBe("ties");
  });

  it("order undefined at the server: a walk whose server pages hold a row twice and miss another of the same value", () => {
    const walk = (page: number) => ({ key: "teams:epa:true", page, limit: 4 });
    const lines = [line("/v3/teams", "metric=epa&ascending=true&limit=4&offset=0", "walks", walk(0)), line("/v3/teams", "metric=epa&ascending=true&limit=4&offset=4", "walks", walk(1))];
    const a = [obs(200, [team(1, 0), team(2, 1), team(2, 1), team(5, 2)]), obs(200, [team(6, 3)])];
    const b = [obs(200, [team(1, 0), team(2, 1), team(3, 1), team(5, 2)]), obs(200, [team(6, 3)])];
    expect(judgeWalk(lines, a, b).kind).toBe("order_undefined");
    // A row moved across pages within a tied run, seen in the server's own pages.
    const across = [obs(200, [team(1, 0), team(2, 1), team(3, 1), team(3, 1)]), obs(200, [team(6, 3)])];
    const worker = [obs(200, [team(1, 0), team(2, 1), team(3, 1), team(4, 1)]), obs(200, [team(6, 3)])];
    expect(judgeWalk(lines, across, worker).kind).toBe("order_undefined");
  });

  describe("order undefined at the server: a walk with no metric whose pages do not overlap", () => {
    // walks/2278 to /2284 of the run of Sun 2026-12-20, scaled down: `/v3/team_events?
    // district=norcal` with no metric, whose server query has no ORDER BY (the season files
    // read in parallel and joined to the half's events), both sides holding the same rows,
    // the server's pages putting 2027's rows first and the API Worker's 2026's, the server's
    // pages not overlapping, and the server's own whole list in yet another sequence.
    const te = (t: number, year: number, epa = 1) => ({ team: t, event: `${year}cafr`, year, epa });
    const [r1, r2, r3, r4, r5] = [te(1, 2026), te(2, 2026), te(3, 2027), te(4, 2027), te(5, 2027)];
    const walk = (page: number) => ({ key: "team_events:district", page, limit: 2 });
    const pages = (query: string) => [0, 1, 2].map((p) => line("/v3/team_events", `${query}&limit=2&offset=${p * 2}`, "walks", walk(p)));
    const worker = [obs(200, [r1, r2]), obs(200, [r3, r4]), obs(200, [r5])];
    const server = [obs(200, [r3, r4]), obs(200, [r5, r1]), obs(200, [r2])];
    const whole = { a: [r4, r3, r5, r2, r1], b: [r1, r2, r3, r4, r5] };

    it("is order undefined when the server's pages disagree with the server's own whole list", () => {
      expect(judgeWalk(pages("district=norcal"), server, worker, undefined, whole)).toMatchObject({ kind: "order_undefined" });
    });

    it("stays a Worker defect without that evidence", () => {
      const lines = pages("district=norcal");
      // No whole lists read.
      expect(judgeWalk(lines, server, worker).kind).toBe("worker_defect");
      // The server's whole list in the sequence of its pages: its order held, the API Worker's differs.
      expect(judgeWalk(lines, server, worker, undefined, { a: [r3, r4, r5, r1, r2], b: whole.b }).kind).toBe("worker_defect");
      // The API Worker's pages not in the sequence of its own whole list.
      expect(judgeWalk(lines, server, worker, undefined, { a: whole.a, b: [r2, r1, r3, r4, r5] }).kind).toBe("worker_defect");
      // The server's whole list holding another row, or one fewer.
      expect(judgeWalk(lines, server, worker, undefined, { a: [r4, r3, r5, r2, te(6, 2027)], b: whole.b }).kind).toBe("worker_defect");
      expect(judgeWalk(lines, server, worker, undefined, { a: [r4, r3, r5, r2], b: whole.b }).kind).toBe("worker_defect");
      // A row of one side's walk that the other's does not hold.
      const other = [obs(200, [r3, r4]), obs(200, [r5, te(6, 2027)]), obs(200, [r2])];
      expect(judgeWalk(lines, other, worker, undefined, whole).kind).toBe("worker_defect");
    });

    it("stays a Worker defect when a row of the API Worker has the server's key and another value", () => {
      // The review of PR 134: rows are compared whole, as a page of these lists is
      // (compare/index.ts, pagesOfOneList), not by their keys.
      const lines = pages("district=norcal");
      const wrong = te(1, 2026, 999);
      const wrongWorker = [obs(200, [wrong, r2]), obs(200, [r3, r4]), obs(200, [r5])];
      expect(judgeWalk(lines, server, wrongWorker, undefined, { a: whole.a, b: [wrong, r2, r3, r4, r5] }).kind).toBe("worker_defect");
      // Every row wrong.
      const all = [[r1, r2], [r3, r4], [r5]].map((p) => obs(200, p.map((r) => ({ ...r, epa: 999 }))));
      const allWhole = whole.b.map((r) => ({ ...r, epa: 999 }));
      expect(judgeWalk(lines, server, all, undefined, { a: whole.a, b: allWhole }).kind).toBe("worker_defect");
      // The server's whole list holding a row of the walk's key with another value.
      expect(judgeWalk(lines, server, worker, undefined, { a: [r4, r3, r5, r2, te(1, 2026, 999)], b: whole.b }).kind).toBe("worker_defect");
    });

    it("stays a Worker defect for a request whose order the server defines", () => {
      // A district the team_events table holds in its own column: no join to the events, so
      // the server's order is its scan's, which the API Worker keeps.
      expect(judgeWalk(pages("district=fim"), server, worker, undefined, whole).kind).toBe("worker_defect");
      // A metric: the server sorts by it.
      expect(judgeWalk(pages("district=norcal&metric=team"), server, worker, undefined, whole).kind).toBe("worker_defect");
    });
  });

  it("a walk whose every page is equal or equal under ties is that", () => {
    const walk = (page: number) => ({ key: "teams:epa:true", page, limit: 2 });
    const lines = [line("/v3/teams", "metric=epa&limit=2&offset=0", "walks", walk(0)), line("/v3/teams", "metric=epa&limit=2&offset=2", "walks", walk(1))];
    const a = [obs(200, [team(1, 5), team(2, 4)]), obs(200, [team(3, 3)])];
    expect(judgeWalk(lines, a, a)).toEqual({ kind: "equal" });
  });

  describe("server defects", () => {
    it("path-integer-too-large: the server's 500 for a path number past a signed 128-bit integer, the Worker's not-found 404", () => {
      const big = "170141183460469231731687303715884105728"; // 2^127
      const err = () => obs(500, '{"detail":"Internal Server Error"}');
      const cases: [string, string][] = [
        [`/v3/team/${big}`, `Team ${big} not found`],
        [`/v3/team_year/${big}/2026`, `Team year ${big} 2026 not found`],
        [`/v3/team_year/254/${"1".repeat(300)}`, `Team year 254 ${"1".repeat(300)} not found`],
        [`/v3/year/${"9".repeat(39)}`, `Year ${"9".repeat(39)} not found`],
        [`/v3/team_event/${"1".repeat(40)}/2026casj`, `Team event ${"1".repeat(40)} 2026casj not found`],
        [`/v3/team/-170141183460469231731687303715884105729`, "Team -170141183460469231731687303715884105729 not found"],
      ];
      for (const [path, detail] of cases) {
        expect(classify(line(path, "", "lookups"), err(), obs(404, { detail })), path).toMatchObject({ kind: "server_defect", signature: "path-integer-too-large" });
      }
      // Not matched: a number a signed 128-bit integer holds, another body on either side, a
      // 500 on a path with no number, the Worker's other answer, or another content type.
      const held = "170141183460469231731687303715884105727";
      // (Each is then the first ask of `transient-5xx`, which the later asks must clear.)
      const sig = (path: string, a: Observed, b: Observed) => classify(line(path, "", "lookups"), a, b).signature;
      expect(sig(`/v3/team/${held}`, err(), obs(404, { detail: `Team ${held} not found` }))).toBe("transient-5xx");
      expect(sig(`/v3/team/${big}`, obs(500, '{"detail":"boom"}'), obs(404, { detail: `Team ${big} not found` }))).toBe("transient-5xx");
      expect(sig(`/v3/team/${big}`, err(), obs(404, { detail: "Not Found" }))).toBe("transient-5xx");
      expect(sig(`/v3/team/${big}`, err(), obs(422, { detail: `Team ${big} not found` }))).toBe("transient-5xx");
      expect(sig(`/v3/team/${big}`, err(), obs(404, { detail: `Team ${big} not found` }, [["content-type", "text/plain"]]))).toBe("transient-5xx");
      // And a server defect that the later asks do not clear is a Worker defect, as before.
      const l404 = line(`/v3/team/${held}`, "", "lookups");
      const heldB = () => obs(404, { detail: `Team ${held} not found` });
      expect(judgeAgain(l404, { publishBefore: 7, a: err(), b: heldB() }, [1, 2, 3].map(() => ({ publishBefore: 7, a: err(), b: heldB() }))).kind).toBe("worker_defect");
      expect(classify(line("/v3/event/2026casj", "", "lookups"), err(), obs(404, { detail: "Event 2026casj not found" }))).toMatchObject({ signature: "transient-5xx" });
      expect(classify(line(`/v3/teams`, `team=${big}`, "parameters"), err(), obs(422, { detail: "x" }))).toMatchObject({ signature: "transient-5xx" });
      // A signature-matched line whose later asks repeat it keeps the signature.
      const l = line(`/v3/team/${big}`, "", "lookups");
      const b404 = () => obs(404, { detail: `Team ${big} not found` });
      const asks = [1, 2, 3].map(() => ({ publishBefore: 7, a: err(), b: b404() }));
      expect(judgeAgain(l, { publishBefore: 7, a: err(), b: b404() }, asks)).toMatchObject({ kind: "server_defect", signature: "path-integer-too-large" });
    });

    it("redirect-origin: the server's location names http:// and its own address", () => {
      const l = line("/v3/years/", "limit=1", "http");
      const a = obs(307, "", [["location", "http://server.run.app/v3/years?limit=1"], ["content-length", "0"]]);
      const b = obs(307, "", [["location", "https://api-test.example/v3/years?limit=1"], ["content-length", "0"]]);
      expect(classify(l, a, b)).toMatchObject({ kind: "server_defect", signature: "redirect-origin" });
      // The phase 3 review's finding 10: the API Worker's location must name the address
      // its side asked; another one is the Worker's defect, not the server's.
      const elsewhere = obs(307, "", [["location", "https://api-other.example/v3/years?limit=1"], ["content-length", "0"]]);
      expect(classify(l, a, elsewhere).kind).toBe("worker_defect");
    });

    it("the legacy slice: each side's location names the address its side asked, the legacy API address and the test address", () => {
      // The 14 slash redirects of the run of Sun 2026-12-20 (http-legacy/134 to /160, the
      // even lines), cut from its run file: equal, not a server defect (both sides are the
      // API Worker) and not a Worker defect.
      expect(legacyRedirects.length).toBe(14);
      for (const r of legacyRedirects) {
        const l = line(r.path, r.query, "http-legacy");
        expect(classify(l, kept(r.a, LEGACY_HOST), kept(r.b, TEST_HOST)), r.id).toEqual({ kind: "equal" });
      }
      const r = legacyRedirects[0];
      const l = line(r.path, r.query, "http-legacy");
      const at = (side: KeptSide, host: string, location: string) =>
        kept({ ...side, headers: side.headers.map(([k, v]) => [k, k === "location" ? location : v] as [string, string]) }, host);
      // Exact about which origin is expected at which address: the legacy side naming the
      // test address, the test address naming the legacy one, http://, another path, or a
      // third address are each a Worker defect; the first two though both sides' headers are
      // then equal.
      expect(classify(l, at(r.a, LEGACY_HOST, `https://${TEST_HOST}/v3/year/2026`), kept(r.b, TEST_HOST)).kind).toBe("worker_defect");
      expect(classify(l, kept(r.a, LEGACY_HOST), at(r.b, TEST_HOST, `https://${LEGACY_HOST}/v3/year/2026`)).kind).toBe("worker_defect");
      expect(classify(l, at(r.a, LEGACY_HOST, `http://${LEGACY_HOST}/v3/year/2026`), kept(r.b, TEST_HOST)).kind).toBe("worker_defect");
      expect(classify(l, at(r.a, LEGACY_HOST, `https://${LEGACY_HOST}/v3/year/2025`), kept(r.b, TEST_HOST)).kind).toBe("worker_defect");
      expect(classify(l, at(r.a, LEGACY_HOST, "https://api-other.example/v3/year/2026"), kept(r.b, TEST_HOST)).kind).toBe("worker_defect");
      // Both sides naming their own address but a path other than the request's without its
      // trailing slash (with the request's query) is a Worker defect too.
      const both = (path: string) => [at(r.a, LEGACY_HOST, `https://${LEGACY_HOST}${path}`), at(r.b, TEST_HOST, `https://${TEST_HOST}${path}`)] as const;
      expect(classify(l, ...both("/v3/teams")).kind).toBe("worker_defect");
      expect(classify(l, ...both("/v3/year/2026/")).kind).toBe("worker_defect");
      expect(classify(l, ...both("/v3/year/2026?x=1")).kind).toBe("worker_defect");
      expect(classify(line("/v3/years/", "limit=1", "http-legacy"), ...both("/v3/years?limit=1")).kind).toBe("equal");
      expect(classify(line("/v3/years/", "limit=1", "http-legacy"), ...both("/v3/years")).kind).toBe("worker_defect");
      // Any other differing header, or a body, still differs.
      const more = kept({ ...r.a, headers: [...r.a.headers, ["vary", "origin"]] }, LEGACY_HOST);
      expect(classify(l, more, kept(r.b, TEST_HOST)).kind).toBe("worker_defect");
      expect(classify(l, kept(r.a, LEGACY_HOST, "x"), kept(r.b, TEST_HOST)).kind).toBe("worker_defect");
      // The allowance is the legacy slice's: in the HTTP part side A is the primary API
      // address, and the same pair is a Worker defect.
      expect(classify(line(r.path, r.query, "http"), kept(r.a, LEGACY_HOST), kept(r.b, TEST_HOST)).kind).toBe("worker_defect");
    });

    it("tied-pages: a metric walk whose server pages move rows of tied values", () => {
      const walk = (page: number) => ({ key: "matches:time:true", page, limit: 2 });
      const lines = [line("/v3/matches", "metric=time&ascending=true&limit=2&offset=0", "walks", walk(0)), line("/v3/matches", "metric=time&ascending=true&limit=2&offset=2", "walks", walk(1))];
      const a = [obs(200, [match("a", 0), match("c", 1)]), obs(200, [match("c", 1), match("d", 1)])];
      const b = [obs(200, [match("a", 0), match("b", 0)]), obs(200, [match("c", 1), match("d", 1)])];
      expect(judgeWalk(lines, a, b)).toMatchObject({ kind: "server_defect", signature: "tied-pages" });
    });

    it("plan-pages: a walk with no metric of a list its plan orders, whose server pages overlap", () => {
      const walk = (page: number) => ({ key: "matches:district", page, limit: 2 });
      const lines = [line("/v3/matches", "district=ont&limit=2&offset=0", "walks", walk(0)), line("/v3/matches", "district=ont&limit=2&offset=2", "walks", walk(1))];
      const a = [obs(200, [match("m1"), match("m2")]), obs(200, [match("m2")])];
      const b = [obs(200, [match("m1"), match("m2")]), obs(200, [match("m3")])];
      expect(judgeWalk(lines, a, b)).toMatchObject({ kind: "server_defect", signature: "plan-pages" });
      // A row of the API Worker with the server's key and another value is its defect: the
      // signature covers the pages' sequence, not the rows' contents.
      const wrong = [obs(200, [match("m1", 9), match("m2")]), obs(200, [match("m3")])];
      expect(judgeWalk(lines, a, wrong).kind).toBe("worker_defect");
    });

    it("tied-pages and order undefined by overlapping server pages compare the rows whole too", () => {
      const walk = (page: number) => ({ key: "matches:time:true", page, limit: 2 });
      const lines = [line("/v3/matches", "metric=time&ascending=true&limit=2&offset=0", "walks", walk(0)), line("/v3/matches", "metric=time&ascending=true&limit=2&offset=2", "walks", walk(1))];
      const a = [obs(200, [match("a", 0), match("c", 1)]), obs(200, [match("c", 1), match("d", 1)])];
      const other = (key: string, v: number) => ({ ...match(key, v), red_score: 99 });
      const b = [obs(200, [match("a", 0), match("b", 0)]), obs(200, [other("c", 1), match("d", 1)])];
      expect(judgeWalk(lines, a, b).kind).toBe("worker_defect");
      const teamLines = [line("/v3/teams", "metric=epa&ascending=true&limit=4&offset=0", "walks", { key: "teams:epa:true", page: 0, limit: 4 }), line("/v3/teams", "metric=epa&ascending=true&limit=4&offset=4", "walks", { key: "teams:epa:true", page: 1, limit: 4 })];
      const ta = [obs(200, [team(1, 0), team(2, 1), team(2, 1), team(5, 2)]), obs(200, [team(6, 3)])];
      const tb = [obs(200, [team(1, 0), team(2, 1), team(3, 1), { ...team(5, 2), name: "x" }]), obs(200, [team(6, 3)])];
      expect(judgeWalk(teamLines, ta, tb).kind).toBe("worker_defect");
    });

    it("transient-5xx: the server's first answer a 5xx or none, its later asks the API Worker's answer", () => {
      const l = line("/v3/team/254");
      const good = obs(200, { team: 254 });
      expect(classify(l, obs(503, "busy"), good)).toMatchObject({ kind: "server_defect", signature: "transient-5xx" });
      const later = [1, 2, 3].map(() => ({ publishBefore: 7, a: good, b: good }));
      expect(judgeAgain(l, { publishBefore: 7, a: obs(0, ""), b: good }, later)).toMatchObject({ signature: "transient-5xx" });
      // Later asks that still differ make it the Worker's.
      const differ = [1, 2, 3].map(() => ({ publishBefore: 7, a: good, b: obs(200, { team: 1 }) }));
      expect(judgeAgain(l, { publishBefore: 7, a: obs(503, ""), b: good }, differ).kind).toBe("worker_defect");
    });

    it("a line with a listed server defect and another difference is a Worker defect", () => {
      const l = line("/v3/years/", "limit=1", "http");
      const a = obs(307, "", [["location", "http://server.run.app/v3/years?limit=1"], ["content-length", "0"]]);
      const b = obs(307, "", [["location", "https://api-test.example/v3/years?limit=1"], ["content-length", "4"]]);
      expect(classify(l, a, b).kind).toBe("worker_defect");
      const c = obs(307, "x", [["location", "https://api-test.example/v3/years?limit=1"], ["content-length", "0"]]);
      expect(classify(l, a, c).kind).toBe("worker_defect");
      const elsewhere = obs(307, "", [["location", "https://api-test.example/v3/years?limit=2"], ["content-length", "0"]]);
      expect(classify(l, a, elsewhere).kind).toBe("worker_defect");
    });
  });

  describe("unstable", () => {
    const l = line("/v3/team/254");
    const old = obs(200, { team: 254, epa: 1 });
    const fresh = obs(200, { team: 254, epa: 2 });

    it("with the evidence publish: the publish number in force changed before the agreeing asks", () => {
      const later = [1, 2, 3].map(() => ({ publishBefore: 8, a: fresh, b: fresh }));
      expect(judgeAgain(l, { publishBefore: 7, a: fresh, b: old }, later)).toMatchObject({ kind: "unstable", evidence: "publish" });
    });

    it("with the evidence server_varies: the server's answers differ among themselves, the API Worker's do not", () => {
      const later = [1, 2, 3].map(() => ({ publishBefore: 7, a: fresh, b: fresh }));
      expect(judgeAgain(l, { publishBefore: 7, a: old, b: fresh }, later)).toMatchObject({ kind: "unstable", evidence: "server_varies" });
    });

    it("an unstable line with no evidence is a Worker defect", () => {
      const later = [1, 2, 3].map(() => ({ publishBefore: 7, a: fresh, b: fresh }));
      expect(judgeAgain(l, { publishBefore: 7, a: fresh, b: old }, later).kind).toBe("worker_defect");
    });

    it("a difference that repeats keeps its class", () => {
      const later = [1, 2, 3].map(() => ({ publishBefore: 8, a: fresh, b: old }));
      expect(judgeAgain(l, { publishBefore: 7, a: fresh, b: old }, later).kind).toBe("worker_defect");
    });
  });

  describe("Worker defects", () => {
    it("a body that differs, named by its pointer", () => {
      const c = classify(line("/v3/team/254"), obs(200, { team: 254, epa: 1 }), obs(200, { team: 254, epa: 2 }));
      expect(c).toMatchObject({ kind: "worker_defect", pointer: "/epa" });
    });

    it("a 5xx of the API Worker is a Worker defect whatever the server answered", () => {
      expect(classify(line("/v3/team/254"), obs(500, "x"), obs(500, "x")).kind).toBe("worker_defect");
      expect(classify(line("/v3/team/254"), obs(200, "x"), obs(0, "")).kind).toBe("worker_defect");
    });

    it("a header outside the allowed list differs in the HTTP part; one inside it may", () => {
      const l = line("/v3/team/254", "", "http");
      const a = obs(200, { team: 254 }, [JSON_TYPE, ["date", "Mon"], ["server", "Google Frontend"], ["vary", "Origin"]]);
      const allowed = obs(200, { team: 254 }, [JSON_TYPE, ["date", "Tue"], ["server", "cloudflare"], ["vary", "Origin"], ["x-statbotics-release", "a".repeat(40)]]);
      expect(classify(l, a, allowed).kind).toBe("equal");
      // Cloudflare's per-request durations, different at every request (met at the
      // preparatory ship of Thu 2026-12-17 on every answer read over HTTP/1.1).
      const timed = (dur: number) =>
        obs(200, { team: 254 }, [JSON_TYPE, ["date", "Mon"], ["server", "cloudflare"], ["vary", "Origin"],
          ["server-timing", `cfEdge;dur=${dur},cfOrigin;dur=0,cfWorker;dur=${dur * 3}`]]);
      expect(classify(l, timed(12), timed(57)).kind).toBe("equal");
      const notAllowed = obs(200, { team: 254 }, [JSON_TYPE, ["date", "Mon"], ["server", "Google Frontend"]]);
      expect(classify(l, a, notAllowed)).toMatchObject({ kind: "worker_defect" });
      expect(classify(l, a, notAllowed).detail).toContain("vary");
      for (const name of ["access-control-allow-origin", "content-length", "age", "accept-ranges"]) {
        const b = obs(200, { team: 254 }, [JSON_TYPE, ["date", "Mon"], ["server", "Google Frontend"], ["vary", "Origin"], [name, "1"]]);
        expect(classify(l, a, b).kind, name).toBe("worker_defect");
      }
      // The legacy slice compares headers too.
      expect(classify({ ...l, part: "http-legacy" }, a, notAllowed).kind).toBe("worker_defect");
    });

    it("the server's `age` from Cloudflare's own cache (its `cf-cache-status` HIT) is not compared; any other `age` is", () => {
      // A `HEAD /favicon.ico` at the primary API address, Sun 2026-12-20: `cf-cache-status:
      // HIT`, `age: 107` (api-worker/test/r1/public_answers.json keeps the answer).
      const l = line("/favicon.ico", "", "http");
      const nf = { detail: "Not Found" };
      const worker = obs(404, nf, [JSON_TYPE, ["cache-control", "max-age=14400"]]);
      const hit = obs(404, nf, [JSON_TYPE, ["cache-control", "max-age=14400"], ["cf-cache-status", "HIT"], ["age", "107"]]);
      expect(classify(l, hit, worker).kind).toBe("equal");
      const dynamic = obs(404, nf, [JSON_TYPE, ["cache-control", "max-age=14400"], ["cf-cache-status", "DYNAMIC"], ["age", "107"]]);
      expect(classify(l, dynamic, worker).kind).toBe("worker_defect");
      const workerAged = obs(404, nf, [JSON_TYPE, ["cache-control", "max-age=14400"], ["age", "3"]]);
      expect(classify(l, hit, workerAged).kind).toBe("worker_defect");
    });

    // Settled at the phase 3 join: `content-length` measures the body, so two bodies equal
    // under ties may differ in it; two equal bodies may not.
    it("in the HTTP part `content-length` is compared when the bodies are the same bytes, and follows the body when they are equal under ties", () => {
      const l = line("/v3/teams", "metric=epa&limit=1", "http");
      const withLength = (rows: unknown[]) => {
        const text = JSON.stringify(rows);
        return obs(200, text, [JSON_TYPE, ["content-length", String(encoder.encode(text).length)]]);
      };
      const a = withLength([team(1, 5)]);
      const b = withLength([{ team: 22, epa: 5 }]);
      expect(classify(l, a, b).kind).toBe("ties");
      const wrong = obs(200, JSON.stringify([team(1, 5)]), [JSON_TYPE, ["content-length", "999"]]);
      expect(classify(l, a, wrong).kind).toBe("worker_defect");
      const wrongTied = obs(200, JSON.stringify([{ team: 22, epa: 5 }]), [JSON_TYPE, ["content-length", "999"]]);
      expect(classify(l, a, wrongTied).kind).toBe("worker_defect");
    });

    it("a walk of the API Worker whose pages overlap, drop a row or disagree with the whole list's length", () => {
      const walk = (page: number) => ({ key: "matches:scope", page, limit: 2 });
      const lines = [line("/v3/matches", "year=2026&limit=2&offset=0", "walks", walk(0)), line("/v3/matches", "year=2026&limit=2&offset=2", "walks", walk(1))];
      const server = [obs(200, [match("m1"), match("m2")]), obs(200, [match("m3")])];
      const overlap = [obs(200, [match("m1"), match("m2")]), obs(200, [match("m2")])];
      expect(judgeWalk(lines, server, overlap)).toMatchObject({ kind: "worker_defect" });
      expect(judgeWalk(lines, server, overlap).detail).toContain("overlap");
      const dropped = [obs(200, [match("m1")]), obs(200, [match("m3")])];
      expect(judgeWalk(lines, [obs(200, [match("m1")]), obs(200, [match("m3")])], dropped).detail).toContain("before the last");
      const shorter = [obs(200, [match("m1"), match("m2")]), obs(200, [])];
      expect(judgeWalk(lines, server, shorter).detail).toContain("length");
      const stray = [obs(200, [match("m1"), match("m2")]), obs(200, [match("m9")])];
      expect(judgeWalk(lines, stray, [obs(200, [match("m1"), match("m2")]), obs(200, [match("m3")])]).kind).toBe("worker_defect");
    });

    it("a walk ends at its first short page: the planned pages after it are empty on both sides", () => {
      // `/v3/events?year=2026&metric=district` holds 150 rows (events with no district are not
      // in a district sort), while the walk was planned from its scope's 341: pages 2 and 3
      // are empty on both sides (the synthetic test's run of Sun 2026-12-20, walks/390).
      const walk = (page: number) => ({ key: "matches:scope", page, limit: 2 });
      const lines = [0, 1, 2, 3].map((p) => line("/v3/matches", `year=2026&limit=2&offset=${2 * p}`, "walks", walk(p)));
      const pages = () => [obs(200, [match("m1"), match("m2")]), obs(200, [match("m3")]), obs(200, []), obs(200, [])];
      expect(judgeWalk(lines, pages(), pages()).kind).toBe("equal");
      // A row after the short page is a page that dropped rows before it.
      const late = [obs(200, [match("m1"), match("m2")]), obs(200, [match("m3")]), obs(200, [match("m4")]), obs(200, [])];
      expect(judgeWalk(lines, pages(), late).detail).toContain("after its short page");
    });
  });

  it("/info is compared by status, content type and its keys", () => {
    const l = line("/info");
    expect(classify(l, obs(200, { release: "a", runs: 1 }), obs(200, { runs: 2, release: "b" })).kind).toBe("equal");
    expect(classify(l, obs(200, { release: "a", runs: 1 }), obs(200, { release: "a" })).kind).toBe("worker_defect");
    expect(classify(l, obs(200, { release: "a" }), obs(200, { release: "a" }, [["content-type", "text/plain"]])).kind).toBe("worker_defect");
  });

  // The phase 3 review's finding 4: both sides of the failure check are two calls of the
  // server, and its body carries the moment it was made.
  it("/v3/data/failures is compared whole but its `checked`, the moment the server made it", () => {
    const failing = (checked: string, extra: Record<string, unknown> = {}) =>
      obs(503, { ok: false, checked, failing: [{ source: "job-team-refresh", reason: "failed" }], ...extra });
    for (const query of ["", "since=2026-12-01T00:00:00Z"]) {
      const l = line("/v3/data/failures", query, "http");
      expect(classify(l, failing("2026-12-17T19:11:40Z"), failing("2026-12-17T19:11:41Z")).kind).toBe("equal");
      // A real difference is still a Worker defect: another source failing, another status,
      // a field more or less.
      const other = obs(503, { ok: false, checked: "2026-12-17T19:11:41Z", failing: [{ source: "tick", reason: "late" }] });
      expect(classify(l, failing("2026-12-17T19:11:40Z"), other)).toMatchObject({ kind: "worker_defect", pointer: "/failing/0/source" });
      expect(classify(l, failing("2026-12-17T19:11:40Z"), obs(200, { ok: true, checked: "2026-12-17T19:11:41Z" })).kind).toBe("worker_defect");
      expect(classify(l, failing("2026-12-17T19:11:40Z"), failing("2026-12-17T19:11:41Z", { more: 1 })).kind).toBe("worker_defect");
    }
    // Headers stay compared in the HTTP part.
    const l = line("/v3/data/failures", "", "http");
    const b = obs(503, { ok: false, checked: "x", failing: [] }, [["content-type", "application/json"], ["x-other", "1"]]);
    expect(classify(l, obs(503, { ok: false, checked: "y", failing: [] }), b).kind).toBe("worker_defect");
  });
});

// The publish part's read after a commit (the synthetic test document, "The pass condition",
// item 6): within the cache's bound (IN_FORCE_MAX_AGE_MS, the API Worker's own) the new
// publish's answer and the previous publish's are both equal by design; any other answer is
// older than the previous publish, a Worker defect. Past the bound only the new publish's.
describe("the read after a publish's commit", () => {
  const l = line("/v3/team_years", "year=2027&metric=epa&limit=100", "publish");
  // publish/25@98 of the run of Fri 2026-12-25: team_count 2988 at the server (publish 98),
  // 2987 at the API Worker from its cache (publish 97).
  const row = (count: number) => [{ team: 254, year: 2027, epa: { ranks: { country: { team_count: count } } } }];
  const fresh = obs(200, row(2988));
  const previous = obs(200, row(2987));
  const older = obs(200, row(2986));
  const values = (k: string) => (k === "254_2027" ? 30 : undefined);

  it("within the bound, the new publish's answer is what it is, equal", () => {
    expect(judgeAfterCommit(l, { a: fresh, b: obs(200, row(2988)), sinceCommitMs: 6_000, previous }, values).kind).toBe("equal");
  });

  it("within the bound, the previous publish's answer is equal by design: unstable with the evidence of the publish", () => {
    const c = judgeAfterCommit(l, { a: fresh, b: obs(200, row(2987)), sinceCommitMs: 9_000, previous }, values);
    expect(c).toMatchObject({ kind: "unstable", evidence: "publish" });
    expect(c.detail).toContain("the previous publish's answer");
    expect(c.detail).toContain(`${IN_FORCE_MAX_AGE_MS / 1000} s`);
  });

  it("within the bound, an answer older than the previous publish is a Worker defect", () => {
    const c = judgeAfterCommit(l, { a: fresh, b: older, sinceCommitMs: 9_000, previous }, values);
    expect(c.kind).toBe("worker_defect");
    expect(c.detail).toContain("older than the previous publish");
  });

  it("past the bound, the previous publish's answer is stale: a Worker defect", () => {
    const c = judgeAfterCommit(l, { a: fresh, b: obs(200, row(2987)), sinceCommitMs: IN_FORCE_MAX_AGE_MS, previous }, values);
    expect(c.kind).toBe("worker_defect");
    expect(c.detail).toContain("past the cache's bound");
    expect(judgeAfterCommit(l, { a: fresh, b: obs(200, row(2988)), sinceCommitMs: IN_FORCE_MAX_AGE_MS, previous }, values).kind).toBe("equal");
  });

  it("within the bound with no previous answer to judge by (the previous publish not yet in force for the whole bound), a difference is not judged a defect and says so", () => {
    const c = judgeAfterCommit(l, { a: fresh, b: older, sinceCommitMs: 9_000, previous: null }, values);
    expect(c).toMatchObject({ kind: "unstable", evidence: "publish" });
    expect(c.detail).toContain("no previous answer");
  });
});
