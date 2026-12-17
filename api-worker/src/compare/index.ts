// Equal under ties: whether two answers to one request count as the same (interfaces,
// section 9.4).
//
// Equal: status, content type and bytes are the same. Equal under ties: status and content
// type are the same, both bodies are JSON lists, and either
//   (a) the request has a `metric`, the sequence of the metric's values is the same in
//       both, and each run of equal values holds the same rows; a run that reaches the
//       page's end (or, on a page with an offset, its start) may hold other rows of the
//       run's value, the rows both sides hold being equal; or
//   (b) the request has no `metric` and is `/v3/matches` with any `district`, or
//       `/v3/team_events` with `district` `norcal` or `socal`, and the lists hold the same
//       rows in any order (the server's order there depends on DuckDB's plan); or
//   (c) such a request asks for a page (`limit` or `offset`), both pages have the same
//       length, and, given both whole lists (`whole`), each page's rows are rows of the
//       other side's whole list and the whole lists hold the same rows: the plan's order
//       decides which rows the server's LIMIT keeps.
// A metric's value is read through `sortValueOf` where given (the row store's value by row
// key; the live comparison asks the API Worker, src/sort_values.ts), else from the row's
// field of the metric's name. The server's order of rows with equal values is its plan's
// (DuckDB sorts by the metric alone), so a run of them may come in any order.
// Anything else differs, named by its first differing JSON pointer and the two values
// there (JSON text; absent when that side has nothing there).
import type { Answer, Verdict } from "../types";

type Json = null | boolean | number | string | Json[] | { [k: string]: Json };

// A row's key as the row store names it (the model's `pk()`), by list route.
const KEYS: Record<string, (row: Record<string, Json>) => Json[]> = {
  "/v3/matches": (r) => [r.key],
  "/v3/events": (r) => [r.key],
  "/v3/team_events": (r) => [r.team, r.event],
  "/v3/team_years": (r) => [r.team, r.year],
  "/v3/teams": (r) => [r.team],
  "/v3/years": (r) => [r.year],
};

export function rowKey(path: string, row: unknown): string | undefined {
  const parts = KEYS[path];
  if (parts === undefined || !isObject(row)) return undefined;
  const values = parts(row);
  if (values.some((v) => typeof v !== "string" && typeof v !== "number")) return undefined;
  return values.join("_");
}

// Both sides' whole lists for a request whose order the server leaves to its plan: the
// same request with no `limit` and no `offset`, every page of it.
export type WholeLists = { a: unknown[]; b: unknown[] };

export function equalUnderTies(
  req: URL,
  a: Answer,
  b: Answer,
  sortValueOf?: (key: string) => unknown,
  whole?: WholeLists,
): Verdict {
  if (a.status !== b.status) return { kind: "differ", a: `status ${a.status}`, b: `status ${b.status}` };
  if (a.contentType !== b.contentType) {
    return { kind: "differ", a: `content-type ${a.contentType}`, b: `content-type ${b.contentType}` };
  }
  if (a.body === b.body) return { kind: "equal" };
  const ja = parse(a.body);
  const jb = parse(b.body);
  if (ja === undefined || jb === undefined) return { kind: "differ", pointer: "", a: a.body, b: b.body };

  if (Array.isArray(ja) && Array.isArray(jb)) {
    // FastAPI reads a repeated parameter's last value.
    const metric = req.searchParams.getAll("metric").at(-1);
    if (metric !== undefined) {
      const value = (row: Json): unknown => {
        if (sortValueOf !== undefined) {
          const key = rowKey(req.pathname, row);
          return key === undefined ? undefined : sortValueOf(key);
        }
        return isObject(row) ? row[metric] : undefined;
      };
      const offset = Number(req.searchParams.getAll("offset").at(-1) ?? "0");
      const verdict = metricTies(req.pathname, ja, jb, value, offset > 0);
      if (verdict !== undefined) return verdict;
    } else if (orderUndefined(req)) {
      if (sameMultiset(ja, jb)) return { kind: "ties" };
      if (whole !== undefined && isPage(req) && ja.length === jb.length) {
        return pagesOfOneList(ja, jb, whole as { a: Json[]; b: Json[] });
      }
    }
  }
  return differ(ja, jb, a.body, b.body);
}

// A request that asks for a part of the list.
function isPage(req: URL): boolean {
  return req.searchParams.has("limit") || req.searchParams.has("offset");
}

// Two pages of a list whose order the server leaves to its plan: its LIMIT and OFFSET keep
// rows of the plan's choosing, so a page is any rows of the whole list. `whole.b` is the
// whole list of the side whose order is defined (the API Worker's, by `ord`), read page by
// page; `whole.a`, the server's read the same way, can hold a row twice and miss another,
// because the server's pages of such a list overlap (the live differences document), so
// of it only its length and that each of its rows is a row of `whole.b` are judged. Equal
// under ties when both pages' rows are rows of `whole.b`, every row of `whole.a` is too,
// and the whole lists have the same length.
function pagesOfOneList(a: Json[], b: Json[], whole: { a: Json[]; b: Json[] }): Verdict {
  const wholeB = new Set(whole.b.map(canonical));
  for (let i = 0; i < a.length; i++) {
    if (!wholeB.has(canonical(a[i]))) return { kind: "differ", pointer: `/${i}`, a: JSON.stringify(a[i]), b: undefined };
  }
  for (let i = 0; i < b.length; i++) {
    if (!wholeB.has(canonical(b[i]))) return { kind: "differ", pointer: `/${i}`, a: undefined, b: JSON.stringify(b[i]) };
  }
  const stray = whole.a.find((r) => !wholeB.has(canonical(r)));
  if (stray !== undefined || whole.a.length !== whole.b.length) {
    return {
      kind: "differ",
      pointer: "",
      a: stray === undefined ? `whole list of ${whole.a.length} rows` : `whole list holds ${JSON.stringify(stray)}`,
      b: `whole list of ${whole.b.length} rows`,
    };
  }
  return { kind: "ties" };
}

// The most keys one read of the API Worker's sort values takes (src/sort_values.ts).
export const SORT_VALUES_MAX_KEYS = 100;

// The requests whose order without a metric the server leaves to DuckDB's plan.
export function orderUndefined(req: URL): boolean {
  const district = req.searchParams.getAll("district").at(-1);
  if (district === undefined) return false;
  if (req.pathname === "/v3/matches") return true;
  return req.pathname === "/v3/team_events" && (district === "norcal" || district === "socal");
}

// Ties of a metric sort: "ties", a "differ" verdict, or undefined when the runs cannot be
// known (a row's value unreadable), which the caller reports as a plain difference.
function metricTies(
  path: string,
  a: Json[],
  b: Json[],
  value: (row: Json) => unknown,
  cutAtStart: boolean,
): Verdict | undefined {
  if (a.length !== b.length) return undefined;
  const va = a.map(value);
  const vb = b.map(value);
  if (!va.every(isSortValue) || !vb.every(isSortValue)) return undefined;
  for (let i = 0; i < va.length; i++) {
    if (va[i] !== vb[i]) return differ(a[i], b[i], undefined, undefined, `/${i}`);
  }
  let start = 0;
  while (start < a.length) {
    let end = start;
    while (end < a.length && va[end] === va[start]) end++;
    const cut = end === a.length || (start === 0 && cutAtStart);
    const verdict = sameRun(path, a, b, start, end, cut);
    if (verdict !== undefined) return verdict;
    start = end;
  }
  return { kind: "ties" };
}

// One run of equal values, a[start..end) against b[start..end). Rows are matched by key
// where the route names one, else as a multiset. A cut run passes when the rows both
// sides hold are equal.
function sameRun(path: string, a: Json[], b: Json[], start: number, end: number, cut: boolean): Verdict | undefined {
  const ra = a.slice(start, end);
  const rb = b.slice(start, end);
  const keysA = ra.map((r) => rowKey(path, r));
  const keysB = rb.map((r) => rowKey(path, r));
  if (keysA.some((k) => k === undefined) || keysB.some((k) => k === undefined)) {
    // No key to tell the rows both sides hold: the run must hold the same rows, cut or not.
    return sameMultiset(ra, rb) ? undefined : differ(a, b, undefined, undefined, "", start);
  }
  const byKey = new Map(rb.map((r, i) => [keysB[i] as string, r]));
  for (let i = 0; i < ra.length; i++) {
    const other = byKey.get(keysA[i] as string);
    if (other === undefined) {
      if (cut) continue;
      return { kind: "differ", pointer: `/${start + i}`, a: JSON.stringify(ra[i]), b: undefined };
    }
    const inner = firstDifference(ra[i], other);
    if (inner !== undefined) {
      return {
        kind: "differ",
        pointer: `/${start + i}${inner}`,
        a: textAt(ra[i], inner),
        b: textAt(other, inner),
      };
    }
  }
  return undefined;
}

function differ(a: Json, b: Json, rawA?: string, rawB?: string, prefix = "", from = 0): Verdict {
  const inner = Array.isArray(a) && Array.isArray(b) && from > 0
    ? firstDifference(a.slice(from), b.slice(from), from)
    : firstDifference(a, b);
  if (inner === undefined) {
    // Equal as JSON, not as bytes (a number written another way): the bodies themselves.
    return { kind: "differ", pointer: prefix, a: rawA, b: rawB };
  }
  return { kind: "differ", pointer: prefix + inner, a: textAt(a, inner), b: textAt(b, inner) };
}

// The first JSON pointer at which two values differ, or undefined when they are equal.
// Object keys are walked in the first value's order, then the second's own keys.
export function firstDifference(a: unknown, b: unknown, indexBase = 0): string | undefined {
  if (Array.isArray(a) && Array.isArray(b)) {
    for (let i = 0; i < Math.max(a.length, b.length); i++) {
      if (i >= a.length || i >= b.length) return `/${i + indexBase}`;
      const inner = firstDifference(a[i], b[i]);
      if (inner !== undefined) return `/${i + indexBase}${inner}`;
    }
    return undefined;
  }
  if (isObject(a) && isObject(b)) {
    const keys = [...Object.keys(a), ...Object.keys(b).filter((k) => !(k in a))];
    for (const k of keys) {
      const token = "/" + k.replaceAll("~", "~0").replaceAll("/", "~1");
      if (!(k in a) || !(k in b)) return token;
      const inner = firstDifference(a[k], b[k]);
      if (inner !== undefined) return token + inner;
    }
    return undefined;
  }
  if (Array.isArray(a) || Array.isArray(b) || isObject(a) || isObject(b)) return "";
  return Object.is(a, b) || a === b ? undefined : "";
}

// The JSON text at a pointer (as firstDifference wrote it), undefined where nothing is.
function textAt(root: Json, pointer: string): string | undefined {
  let node: Json | undefined = root;
  // The root ("") has no tokens; "/a/b" has "a" and "b".
  const tokens = pointer.split("/").slice(1);
  tokens.forEach((raw) => {
    const token = raw.replaceAll("~1", "/").replaceAll("~0", "~");
    if (node === undefined || node === null || typeof node !== "object") {
      node = undefined;
    } else if (Array.isArray(node)) {
      node = node[Number(token)];
    } else {
      node = Object.prototype.hasOwnProperty.call(node, token) ? node[token] : undefined;
    }
  });
  return node === undefined ? undefined : JSON.stringify(node);
}

function sameMultiset(a: Json[], b: Json[]): boolean {
  if (a.length !== b.length) return false;
  const counts = new Map<string, number>();
  for (const r of a) counts.set(canonical(r), (counts.get(canonical(r)) ?? 0) + 1);
  for (const r of b) {
    const c = canonical(r);
    const n = counts.get(c);
    if (n === undefined || n === 0) return false;
    counts.set(c, n - 1);
  }
  return true;
}

function canonical(v: Json): string {
  if (Array.isArray(v)) return `[${v.map(canonical).join(",")}]`;
  if (isObject(v)) {
    return `{${Object.keys(v).sort().map((k) => `${JSON.stringify(k)}:${canonical(v[k])}`).join(",")}}`;
  }
  return JSON.stringify(v);
}

function isSortValue(v: unknown): boolean {
  return typeof v === "number" || typeof v === "string" || typeof v === "boolean";
}

function isObject(v: unknown): v is Record<string, Json> {
  return typeof v === "object" && v !== null && !Array.isArray(v);
}

// A body that is not JSON is undefined: the caller reports it as a difference at the root.
// A body's JSON, or undefined when it is not JSON.
export function parseJson(body: string): Json | undefined {
  return parse(body);
}

function parse(body: string): Json | undefined {
  try {
    return JSON.parse(body) as Json;
  } catch (e) {
    if (e instanceof SyntaxError) return undefined;
    throw e;
  }
}
