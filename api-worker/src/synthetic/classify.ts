// How the synthetic test's results are classified (the synthetic test document, "How
// results are classified" and "Server defects"). Each line asked of two sides gets one
// class, in this order: equal (in the legacy slice a redirect naming each side's own address
// included); equal under ties (interfaces 9.4, rules (a) and (b)); order undefined at the
// server (rule (c); for a walk, the server's pages overlapping or dropping rows, or disagreeing
// with its own whole list); server defect (a signature of the list,
// covering the whole difference); unstable (a difference that does not repeat, with its
// evidence; judgeAgain); Worker defect (everything else, any 5xx of the API Worker, a walk
// of the API Worker whose pages overlap, drop a row or disagree in length, and a header
// outside the allowed list).
import { equalUnderTies, firstDifference, orderUndefined, parseJson, rowKey, type WholeLists } from "../compare";
import { IN_FORCE_MAX_AGE_MS } from "../cache_bound";
import type { Answer } from "../types";
import type { Classification, Observed, RequestLine } from "./index";

// The headers that may differ in the HTTP part and the legacy slice, each for its reason
// (the synthetic test document, "The allowed headers").
export const ALLOWED_HEADERS: ReadonlySet<string> = new Set([
  "date",
  "server",
  "cf-ray",
  "alt-svc",
  "nel",
  "report-to",
  "server-timing",
  "cf-cache-status",
  "x-cloud-trace-context",
  "x-statbotics-release",
  "x-row-store-rows-read",
  "x-row-store-age-ms",
  "x-row-store-idle-ms",
]);

const HEADERS_COMPARED = new Set(["http", "http-legacy"]);
const ABSENT = "(absent)";
const DETAIL_CHARS = 300;

export function header(o: Observed, name: string): string | undefined {
  const values = o.headers.filter(([k]) => k.toLowerCase() === name).map(([, v]) => v);
  return values.length === 0 ? undefined : values.join(", ");
}

const decoder = new TextDecoder();
export const bodyText = (o: Observed): string => decoder.decode(o.body);

function answerOf(o: Observed): Answer {
  const contentType = header(o, "content-type");
  return { status: o.status, contentType: contentType === undefined ? ABSENT : contentType, body: bodyText(o) };
}

function sameBytes(a: Uint8Array, b: Uint8Array): boolean {
  if (a.length !== b.length) return false;
  for (let i = 0; i < a.length; i++) if (a[i] !== b[i]) return false;
  return true;
}

// A 5xx, or no answer (status 0).
const failed = (o: Observed) => o.status === 0 || o.status >= 500;

export function lineUrl(line: RequestLine): URL {
  return new URL(`https://line.invalid${line.path}${line.query === "" ? "" : `?${line.query}`}`);
}

// The server's `age` when Cloudflare's own cache answered for it (`cf-cache-status: HIT`): the
// seconds that cache has held the answer, which no answer the API Worker makes can carry
// (the synthetic test document, "The allowed headers"). The API Worker's side carries none.
function cacheAge(a: Observed, b: Observed): boolean {
  return header(a, "cf-cache-status") === "HIT" && header(b, "age") === undefined;
}

// Every header, outside the allowed list, whose value differs between the two answers.
function differingHeaders(a: Observed, b: Observed): string[] {
  const names = new Set([...a.headers, ...b.headers].map(([k]) => k.toLowerCase()));
  const excused = (n: string) => ALLOWED_HEADERS.has(n) || (n === "age" && cacheAge(a, b));
  return [...names].filter((n) => !excused(n) && header(a, n) !== header(b, n)).sort();
}

// Headers are compared in the HTTP part and the legacy slice only (the synthetic test
// document, class 1); elsewhere none is.
function comparedHeadersThatDiffer(line: RequestLine, a: Observed, b: Observed): string[] {
  if (!HEADERS_COMPARED.has(line.part)) return [];
  return differingHeaders(a, b);
}

const cut = (v: string | undefined) => (v === undefined ? ABSENT : v.slice(0, DETAIL_CHARS));
const defect = (detail: string, pointer?: string): Classification =>
  pointer === undefined ? { kind: "worker_defect", detail } : { kind: "worker_defect", pointer, detail };

// `redirect-origin`: both sides answer 307 to the same path and query, the server naming
// `http://` and its own address, the API Worker `https://` and the address asked; nothing
// else differs.
function redirectOrigin(a: Observed, b: Observed, headersDiffer: string[]): boolean {
  if (a.status !== 307 || b.status !== 307) return false;
  if (headersDiffer.some((n) => n !== "location")) return false;
  const la = header(a, "location");
  const lb = header(b, "location");
  if (la === undefined || lb === undefined) return false;
  const ma = /^http:\/\/[^/]+(\/.*)$/.exec(la);
  const mb = /^https:\/\/([^/]+)(\/.*)$/.exec(lb);
  // The API Worker's side names the address it asked (the phase 3 review's finding 10).
  return ma !== null && mb !== null && mb[1] === b.host && ma[1] === mb[2] && sameBytes(a.body, b.body);
}

// The legacy slice's redirect: side A is the legacy API address (its forward to the test
// address), side B the test address asked directly; both are the API Worker, whose
// `location` names `https://` and the address its client asked. So each side's must name its
// own address (A the legacy API address, B the test address), both the request's path
// without its trailing slash and the request's query (both sides are the API Worker, so
// their agreeing proves nothing of the path), and nothing else may differ: then the line is
// equal.
function legacyRedirect(line: RequestLine, a: Observed, b: Observed, headersDiffer: string[]): boolean {
  if (line.part !== "http-legacy" || a.status !== 307 || b.status !== 307 || !line.path.endsWith("/")) return false;
  if (headersDiffer.some((n) => n !== "location")) return false;
  const target = `${line.path.slice(0, -1)}${line.query === "" ? "" : `?${line.query}`}`;
  const pa = pathAtOwnAddress(header(a, "location"), a.host);
  const pb = pathAtOwnAddress(header(b, "location"), b.host);
  return pa === target && pb === target && sameBytes(a.body, b.body);
}

// The path and query of a `location` that names `https://` and the given address.
function pathAtOwnAddress(location: string | undefined, host: string): string | undefined {
  const origin = `https://${host}`;
  if (location === undefined || !location.startsWith(`${origin}/`)) return undefined;
  return location.slice(origin.length);
}

// `path-integer-too-large`: the server answers 500 for a path number its query cannot hold
// (read-only GETs at the server's own address, Sat 2026-12-19 23:30 PT: `/v3/team/{team}` and
// `/v3/team_year/{team}/…` above 2^127 − 1; `/v3/year/{year}`, `/v3/team_year/…/{year}` and
// `/v3/team_event/{team}/…` above 2^128 − 1; each below −2^127), where it answers 404 for a
// number it holds and no row has. The signature covers the whole difference: the server's
// 500 with exactly SERVER_ERROR_BODY, the API Worker's 404 with the body the server gives for
// a not-found entity of the route, one content type, and a path number outside a signed
// 128-bit integer (the narrower of the two bounds; between them the server answers 404 and
// the line is equal).
export const SERVER_ERROR_BODY = '{"detail":"Internal Server Error"}';
const INT128_MAX = (1n << 127n) - 1n;
const INT128_MIN = -(1n << 127n);
// The one-row routes that take a path number, with the server's not-found detail.
const NOT_FOUND: [RegExp, (m: RegExpExecArray) => string, number[]][] = [
  [/^\/v3\/team\/(-?\d+)$/, (m) => `Team ${m[1]} not found`, [1]],
  [/^\/v3\/year\/(-?\d+)$/, (m) => `Year ${m[1]} not found`, [1]],
  [/^\/v3\/team_year\/(-?\d+)\/(-?\d+)$/, (m) => `Team year ${m[1]} ${m[2]} not found`, [1, 2]],
  [/^\/v3\/team_event\/(-?\d+)\/([^/]+)$/, (m) => `Team event ${m[1]} ${m[2]} not found`, [1]],
];

function pathIntegerTooLarge(line: RequestLine, a: Observed, b: Observed): boolean {
  if (a.status !== 500 || b.status !== 404 || bodyText(a) !== SERVER_ERROR_BODY) return false;
  if (header(a, "content-type") !== header(b, "content-type")) return false;
  for (const [pattern, detail, numbers] of NOT_FOUND) {
    const m = pattern.exec(line.path);
    if (m === null) continue;
    const outside = numbers.some((i) => {
      const n = BigInt(m[i]);
      return n > INT128_MAX || n < INT128_MIN;
    });
    return outside && bodyText(b) === JSON.stringify({ detail: detail(m) });
  }
  return false;
}

// The failure check's path, passed through to the server (interfaces 16.5).
const FAILURE_CHECK = "/v3/data/failures";
// The fields of a passed-through answer that are clocks by definition: the failure check's
// `checked` (backend/src/failures/route.py), the moment its answer was made.
export const CLOCK_FIELDS: ReadonlySet<string> = new Set(["checked"]);

function withoutClock(body: unknown): unknown {
  if (body === null || typeof body !== "object" || Array.isArray(body)) return body;
  return Object.fromEntries(Object.entries(body as Record<string, unknown>).filter(([k]) => !CLOCK_FIELDS.has(k)));
}

function keysOf(o: Observed): string[] | undefined {
  const parsed = parseJson(bodyText(o));
  if (parsed === null || typeof parsed !== "object" || Array.isArray(parsed)) return undefined;
  return Object.keys(parsed).sort();
}

export function classify(
  line: RequestLine,
  a: Observed,
  b: Observed,
  sortValueOf?: (key: string) => unknown,
  whole?: WholeLists,
): Classification {
  // The failure check answers 503 when a source fails: its answer, not a fault of the side.
  const failedHere = (o: Observed) => failed(o) && !(line.path === FAILURE_CHECK && o.status === 503);
  if (failedHere(b)) return defect(`the API Worker answered ${b.status === 0 ? "nothing" : b.status}`);
  if (pathIntegerTooLarge(line, a, b)) {
    return { kind: "server_defect", signature: "path-integer-too-large", detail: "the server answered 500 for a path number past a signed 128-bit integer" };
  }
  if (failedHere(a)) {
    return { kind: "server_defect", signature: "transient-5xx", detail: `the server answered ${a.status === 0 ? "nothing" : a.status}` };
  }
  const headersDiffer = comparedHeadersThatDiffer(line, a, b);
  const ra = answerOf(a);
  const rb = answerOf(b);

  if (line.path === "/info") {
    if (ra.status !== rb.status || ra.contentType !== rb.contentType) {
      return defect(`status ${ra.status} ${ra.contentType} against ${rb.status} ${rb.contentType}`);
    }
    const ka = keysOf(a);
    const kb = keysOf(b);
    if (ka === undefined || kb === undefined || ka.join(",") !== kb.join(",")) {
      return defect(`keys ${cut(ka?.join(","))} against ${cut(kb?.join(","))}`);
    }
    return headersDiffer.length === 0 ? { kind: "equal" } : defect(`headers differ: ${headersDiffer.join(", ")}`);
  }

  if (line.path === FAILURE_CHECK) {
    // Both sides are two calls of the server (the API Worker passes the path through), and
    // its body states the moment it was made (`checked`): a clock by definition, left out;
    // every other field, the status and the content type compared whole (the phase 3
    // review's finding 4; the synthetic test document, "How results are classified").
    if (ra.status !== rb.status || ra.contentType !== rb.contentType) {
      return defect(`status ${ra.status} ${ra.contentType} against ${rb.status} ${rb.contentType}`);
    }
    const pa = withoutClock(parseJson(ra.body));
    const pb = withoutClock(parseJson(rb.body));
    const pointer = firstDifference(pa, pb);
    if (pointer !== undefined) return defect(`server ${cut(ra.body)} worker ${cut(rb.body)}`, pointer);
    return headersDiffer.length === 0 ? { kind: "equal" } : headerDefect(a, b, headersDiffer);
  }

  // In the legacy slice an answer with a `location` is judged by that rule alone: the same
  // `location` at both sides names the wrong address at one of them.
  if (line.part === "http-legacy" && (header(a, "location") !== undefined || header(b, "location") !== undefined)) {
    return legacyRedirect(line, a, b, headersDiffer)
      ? { kind: "equal" }
      : defect(`the legacy slice's redirect: status ${a.status} against ${b.status}, location ${cut(header(a, "location"))} against ${cut(header(b, "location"))}${headersDiffer.some((n) => n !== "location") ? `; headers differ: ${headersDiffer.filter((n) => n !== "location").join(", ")}` : ""}`);
  }
  if (redirectOrigin(a, b, headersDiffer) && ra.contentType === rb.contentType) {
    return headersDiffer.length === 0 && header(a, "location") === header(b, "location")
      ? { kind: "equal" }
      : { kind: "server_defect", signature: "redirect-origin", detail: `location ${cut(header(a, "location"))} against ${cut(header(b, "location"))}` };
  }

  const bodiesEqual = ra.status === rb.status && ra.contentType === rb.contentType && sameBytes(a.body, b.body);
  if (bodiesEqual) {
    return headersDiffer.length === 0 ? { kind: "equal" } : headerDefect(a, b, headersDiffer);
  }
  const verdict = equalUnderTies(lineUrl(line), ra, rb, sortValueOf, whole);
  if (verdict.kind === "ties") {
    // Bodies equal under ties may differ in length; each side's `content-length` is then
    // held to its own body instead of to the other side's.
    const still = headersDiffer.filter((n) => n !== "content-length" || !(measures(a) && measures(b)));
    return still.length === 0 ? { kind: "ties" } : headerDefect(a, b, still);
  }
  if (verdict.kind === "equal") return { kind: "equal" };
  return defect(`server ${cut(verdict.a)} worker ${cut(verdict.b)}`, verdict.pointer);
}

// Whether an answer's `content-length` is its body's length. A body sent encoded is
// compared decoded, so its length on the wire is not known here: it does not measure.
function measures(o: Observed): boolean {
  return header(o, "content-encoding") === undefined && header(o, "content-length") === String(o.body.length);
}

function headerDefect(a: Observed, b: Observed, names: string[]): Classification {
  const shown = names.map((n) => `${n}: ${cut(header(a, n))} against ${cut(header(b, n))}`).join("; ");
  return defect(`headers differ: ${shown}`);
}

// One later ask of a differing line: the row store's publish number in force read before
// it, and both sides' answers.
export type Again = { publishBefore: number; a: Observed; b: Observed };

const AGREE = new Set(["equal", "ties", "order_undefined"]);

/**
 * A differing line asked again (three times, 2 s apart): a server's first 5xx is the
 * server defect `transient-5xx` when the later asks answer what the API Worker answered; a
 * difference whose later asks agree is unstable, judged on its evidence: `publish` (the
 * publish number in force changed after the first ask) or `server_varies` (the server's
 * answers differ among themselves while the API Worker's do not); with neither it is a
 * Worker defect. A difference that repeats keeps its first class.
 */
export function judgeAgain(
  line: RequestLine,
  first: { publishBefore: number; a: Observed; b: Observed },
  again: Again[],
  sortValueOf?: (key: string) => unknown,
): Classification {
  const firstClass = classify(line, first.a, first.b, sortValueOf);
  if (AGREE.has(firstClass.kind)) return firstClass;
  if (again.length === 0) throw new Error(`${line.id}: a differing line is judged again only after its later asks`);
  const later = again.map((x) => classify(line, x.a, x.b, sortValueOf));
  const agree = later.every((c) => AGREE.has(c.kind));
  if (firstClass.signature === "transient-5xx") {
    return agree ? firstClass : defect(`after the server's ${first.a.status}, the later asks still differ: ${cut(later.find((c) => !AGREE.has(c.kind))?.detail)}`);
  }
  if (!agree) return firstClass;
  if (again.some((x) => x.publishBefore !== first.publishBefore)) {
    return { kind: "unstable", evidence: "publish", detail: firstClass.detail };
  }
  const sides = (pick: (x: { a: Observed; b: Observed }) => Observed) => [pick(first), ...again.map(pick)];
  const differAmong = (list: Observed[]) => list.some((o) => o.status !== list[0].status || !sameBytes(o.body, list[0].body));
  if (differAmong(sides((x) => x.a)) && !differAmong(sides((x) => x.b))) {
    return { kind: "unstable", evidence: "server_varies", detail: firstClass.detail };
  }
  return defect(`unstable with no evidence: ${cut(firstClass.detail)}`, firstClass.pointer);
}

/**
 * The publish part's read after a commit (the synthetic test document, "The pass
 * condition", item 6), judged against the cache's bound (`IN_FORCE_MAX_AGE_MS`): an answer
 * cached under the previous publish's number may be given until the bound has passed since
 * the commit. Within the bound the new publish's answer (side A's now) and the previous
 * publish's (`previous`, the test address's answer asked when the publish was seen opening,
 * after the previous publish had been in force for the whole bound) are both equal by
 * design, the latter `unstable` with the evidence of the publish; any other answer is older
 * than the previous publish, a Worker defect. With no previous answer (the previous publish
 * not seen in force for the whole bound) a difference within the bound cannot be judged and
 * says so. Past the bound only the new publish's answer agrees; the runner judges that read
 * as every other line (`judged`), and here a difference past the bound is a Worker defect.
 */
export function judgeAfterCommit(
  line: RequestLine,
  ask: { a: Observed; b: Observed; sinceCommitMs: number; previous: Observed | null },
  sortValueOf?: (key: string) => unknown,
): Classification {
  const c = classify(line, ask.a, ask.b, sortValueOf);
  if (AGREE.has(c.kind)) return c;
  const since = `${(ask.sinceCommitMs / 1000).toFixed(1)} s after the commit`;
  const bound = `the cache's bound of ${IN_FORCE_MAX_AGE_MS / 1000} s`;
  if (ask.sinceCommitMs >= IN_FORCE_MAX_AGE_MS) return defect(`stale ${since}, past ${bound}: ${cut(c.detail)}`, c.pointer);
  if (ask.previous === null) {
    return { kind: "unstable", evidence: "publish", detail: `${since}, within ${bound}, with no previous answer to judge by: ${cut(c.detail)}` };
  }
  if (ask.b.status === ask.previous.status && sameBytes(ask.b.body, ask.previous.body)) {
    return { kind: "unstable", evidence: "publish", detail: `the previous publish's answer ${since}, within ${bound}: ${cut(c.detail)}` };
  }
  return defect(`older than the previous publish ${since}, within ${bound}: neither publish's answer: ${cut(c.detail)}`, c.pointer);
}

type Row = unknown;

function rowsOf(o: Observed): Row[] | undefined {
  if (o.status !== 200) return undefined;
  const parsed = parseJson(bodyText(o));
  return Array.isArray(parsed) ? parsed : undefined;
}

function canonical(v: unknown): string {
  if (Array.isArray(v)) return `[${v.map(canonical).join(",")}]`;
  if (typeof v === "object" && v !== null) {
    const o = v as Record<string, unknown>;
    return `{${Object.keys(o).sort().map((k) => `${JSON.stringify(k)}:${canonical(o[k])}`).join(",")}}`;
  }
  return JSON.stringify(v);
}

/**
 * One walk judged whole: its pages at both sides, in page order. The API Worker's walk must
 * be a partition of its whole list (no row twice, every page but the last full) whose
 * length is the server's walk's, holding every row the server gave. Where the server's
 * pages overlap or drop rows the walk is `order_undefined` when the metric's values come in
 * the same sequence on both sides, else the server defect `tied-pages` (a metric walk whose
 * overlapping or dropped rows are of tied values) or `plan-pages` (a walk with no metric of
 * a list whose order the server's plan decides). A walk with no metric of such a list whose
 * server pages do not overlap is `order_undefined` only given both sides' whole lists
 * (`whole`) that show the server keeps no order (serverOrderUnheld). A walk whose every page
 * is equal or equal under ties is that.
 */
export function judgeWalk(
  lines: RequestLine[],
  a: Observed[],
  b: Observed[],
  sortValueOf?: (key: string) => unknown,
  whole?: WholeLists,
): Classification {
  if (lines.length === 0 || lines.length !== a.length || lines.length !== b.length) {
    throw new Error("judgeWalk: one answer of each side for every page");
  }
  const walk = lines[0].walk;
  if (walk === undefined) throw new Error(`judgeWalk: ${lines[0].id} is no walk's page`);
  const pages = lines.map((l, i) => classify(l, a[i], b[i], sortValueOf));
  const firstFailed = pages.find((c) => c.kind === "worker_defect" && /answered (nothing|5\d\d)/.test(c.detail ?? ""));
  if (firstFailed !== undefined && b.some(failed)) return firstFailed;

  const bPages = b.map(rowsOf);
  const aPages = a.map(rowsOf);
  if (bPages.some((p) => p === undefined) || aPages.some((p) => p === undefined)) {
    const plain = pages.find((c) => !AGREE.has(c.kind));
    return plain === undefined ? summary(pages) : plain;
  }
  const path = lines[0].path;
  const keyOf = (row: Row) => {
    const key = rowKey(path, row);
    return key === undefined ? canonical(row) : key;
  };
  const bRows = (bPages as Row[][]).flat();
  const aRows = (aPages as Row[][]).flat();
  const bKeys = bRows.map(keyOf);
  const bSet = new Set(bKeys);
  if (bSet.size !== bKeys.length) {
    const twice = bKeys.find((k, i) => bKeys.indexOf(k) !== i);
    return defect(`the API Worker's pages overlap: row ${cut(twice)} twice`);
  }
  // A walk ends at its first page holding fewer rows than its limit; the pages planned after
  // it (planned from the scope's rows, which a metric's sort can hold fewer of) are empty.
  const sizes = (bPages as Row[][]).map((p) => p.length);
  const end = sizes.findIndex((n) => n !== walk.limit);
  if (end !== -1) {
    const late = sizes.findIndex((n, i) => i > end && n > 0);
    if (late !== -1) {
      return defect(`the API Worker's page ${end} holds ${sizes[end]} rows of ${walk.limit} before the last, and page ${late} after its short page holds ${sizes[late]}`);
    }
  }
  if (aRows.length !== bRows.length) {
    return defect(`the whole list's length: the server's walk ${aRows.length} rows, the API Worker's ${bRows.length}`);
  }
  const aKeys = aRows.map(keyOf);
  const aSet = new Set(aKeys);
  const serverOverlaps = aSet.size !== aKeys.length;
  // A page judged equal under ties can still hold a row of the server's twice where another
  // of its run is missing (a run's rows are matched from the server's side): the walk shows
  // it, so the walk's class is judged from its rows, not its pages.
  if (pages.every((c) => AGREE.has(c.kind)) && !serverOverlaps) return summary(pages);

  // Rows are compared whole, as a page of a list the server's plan orders is (compare's
  // pagesOfOneList): a row of the server's walk must be a row of the API Worker's walk, every
  // field equal. No signature below covers a row's contents, only where the rows fall.
  const bWhole = new Set(bRows.map(canonical));
  const stray = aRows.find((r) => !bWhole.has(canonical(r)));
  if (stray !== undefined) {
    return defect(`the server's walk holds row ${cut(keyOf(stray))} as ${cut(canonical(stray))}, which the API Worker's walk does not hold so`);
  }
  const url = lineUrl(lines[0]);
  const metric = url.searchParams.getAll("metric").at(-1);
  if (metric !== undefined) {
    const value = (row: Row) => (sortValueOf !== undefined ? sortValueOf(keyOf(row)) : (row as Record<string, unknown>)[metric]);
    const va = aRows.map(value);
    const vb = bRows.map(value);
    const sameSequence = va.every((v, i) => v === vb[i]);
    if (serverOverlaps && sameSequence) return { kind: "order_undefined", detail: "the server's pages overlap or drop rows of tied values" };
    if (serverOverlaps) {
      const counts = new Map<unknown, number>();
      for (const v of vb) counts.set(v, (counts.get(v) ?? 0) + 1);
      const moved = bRows.filter((r) => !aSet.has(keyOf(r))).concat(aRows.filter((r, i) => aKeys.indexOf(keyOf(r)) !== i));
      if (moved.every((r) => (counts.get(value(r)) ?? 0) > 1)) {
        return { kind: "server_defect", signature: "tied-pages", detail: `${moved.length} rows of tied values moved between the server's pages` };
      }
    }
    return defect(`the walk's metric values differ: ${cut(firstDifference(va, vb))}`);
  }
  if (orderUndefined(url) && serverOverlaps) {
    return { kind: "server_defect", signature: "plan-pages", detail: "the server's pages of a list its plan orders overlap or drop rows" };
  }
  if (orderUndefined(url) && whole !== undefined && serverOrderUnheld(aRows, bRows, whole)) {
    return { kind: "order_undefined", detail: "the server's pages hold the API Worker's rows in a sequence its own whole list does not keep" };
  }
  const plain = pages.find((c) => !AGREE.has(c.kind)) as Classification;
  return plain;
}

/**
 * Whether a walk with no metric of a list whose order the server leaves to its plan shows,
 * by the server's own answers, that the server keeps no order: its query has no ORDER BY,
 * and for these lists the sequence of the join to the events depends on the request (its
 * limit and offset, and the plan's parallel scan; the live differences, cause B). Called
 * once the walk's pages are known not to overlap at either side and to hold the same rows,
 * every field equal. Rows are compared whole. It
 * holds when the server's whole list (the request without its limit and offset, read 1,000
 * a page) holds the walk's rows, each once and no other, and gives them in another sequence
 * than the server's own pages did, while the API Worker's whole list is its pages in their
 * sequence. A server whose pages follow its whole list keeps an order, and the API Worker's
 * other order is the Worker's defect.
 */
function serverOrderUnheld(aRows: Row[], bRows: Row[], whole: WholeLists): boolean {
  const ca = aRows.map(canonical);
  const cb = bRows.map(canonical);
  const wa = whole.a.map(canonical);
  const wb = whole.b.map(canonical);
  const walkRows = new Set(cb);
  const sameSequence = (x: string[], y: string[]) => x.length === y.length && x.every((k, i) => k === y[i]);
  if (!sameSequence(wb, cb)) return false;
  if (wa.length !== cb.length || new Set(wa).size !== wa.length || !wa.every((k) => walkRows.has(k))) return false;
  return !sameSequence(wa, ca);
}

function summary(pages: Classification[]): Classification {
  return pages.every((c) => c.kind === "equal") ? { kind: "equal" } : { kind: "ties" };
}
