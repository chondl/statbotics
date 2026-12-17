// FastAPI-compatible parsing of a route's parameters and the server's 4xx bodies
// (interfaces, section 7.1).
//
// The server runs FastAPI 0.101 with pydantic 2.11. What it does with each form of a
// parameter is recorded from the server's own app in test/w1/fastapi_vectors.json
// (test/w1/fastapi_vectors.py makes it), and params.test.ts holds this module to it:
//
// - the query string is read as Starlette reads it: split on `&`, `+` as a space,
//   percent-decoded as UTF-8; a name given twice takes its last value; a name the route
//   does not take is ignored; `team` with no `=` is the empty string;
// - an integer is a decimal with optional sign and single underscores between digits,
//   optionally followed by `.` and zeros, with whitespace around it allowed;
// - a boolean is one of true/1/yes/on/t/y or false/0/no/off/f/n, in any case;
// - a value refused is a 422 whose body lists every refused parameter, path parameters
//   first, then query parameters in the route's order.

const PYDANTIC_DOCS = "https://errors.pydantic.dev/2.11/v/";

export type IntParam = {
  kind: "int";
  ge?: number;
  le?: number | "curr_year";
  lt?: number;
  default?: number;
};
export type Param =
  | IntParam
  | { kind: "bool" }
  | { kind: "str" }
  | { kind: "literal"; values: readonly string[]; default?: string };
export type ParamSpec = Record<string, Param>;
// An integer past JavaScript's safe range is a bigint, so it is named exactly as Python's
// unbounded int names it (only an unbounded path parameter can be one: every bounded
// parameter past its bound is refused).
export type Value = string | number | bigint | boolean | undefined;
export type Values = Record<string, Value>;

export type Parsed = { ok: true; values: Values } | { ok: false; status: number; body: string };

type ErrorItem = {
  type: string;
  loc: [string, string];
  msg: string;
  input: string;
  ctx?: Record<string, unknown>;
  url: string;
};

const TRUE = new Set(["true", "1", "yes", "on", "t", "y"]);
const FALSE = new Set(["false", "0", "no", "off", "f", "n"]);
const INT = /^([+-]?)([0-9](?:_?[0-9])*)(?:\.0+)?$/;

// Percent-decoding as Python's `unquote` does it: %XX sequences become bytes, read as
// UTF-8 with each malformed sequence replaced; a `%` not followed by two hex digits stays.
export function percentDecode(text: string): string {
  if (!text.includes("%")) return text;
  const bytes: number[] = [];
  const encoder = new TextEncoder();
  for (let i = 0; i < text.length; ) {
    if (text[i] === "%" && /^[0-9a-fA-F]{2}$/.test(text.slice(i + 1, i + 3))) {
      bytes.push(parseInt(text.slice(i + 1, i + 3), 16));
      i += 3;
    } else {
      const cp = text.codePointAt(i) as number;
      const ch = String.fromCodePoint(cp);
      for (const b of encoder.encode(ch)) bytes.push(b);
      i += ch.length;
    }
  }
  return new TextDecoder("utf-8").decode(new Uint8Array(bytes));
}

// The query as the route reads it: the last value of each parameter the route takes, in
// the route's order. FastAPI ignores every other parameter and reads a repeated one by
// its last value, so two queries with the same canonical query have the same answer.
export function canonicalQuery(spec: ParamSpec, query: string): string {
  const last = lastValues(query);
  const kept: [string, string][] = [];
  for (const name of Object.keys(spec)) {
    const value = last.get(name);
    if (value !== undefined) kept.push([name, value]);
  }
  return new URLSearchParams(kept).toString();
}

// The last value of each name in a query string (`?` included or not).
export function lastValues(query: string): Map<string, string> {
  const out = new Map<string, string>();
  for (const [name, value] of new URLSearchParams(query)) out.set(name, value);
  return out;
}

// One integer as pydantic reads it from text: its value as a BigInt, or null.
export function readInt(text: string): bigint | null {
  const m = INT.exec(text.trim());
  if (m === null) return null;
  const digits = BigInt(m[2].replaceAll("_", ""));
  return m[1] === "-" ? -digits : digits;
}

export function readBool(text: string): boolean | null {
  const lower = text.toLowerCase();
  if (TRUE.has(lower)) return true;
  if (FALSE.has(lower)) return false;
  return null;
}

// One refused value, its keys in pydantic's order: type, loc, msg, input, ctx, url.
function item(type: string, where: string, name: string, msg: string, input: string, ctx?: Record<string, unknown>): ErrorItem {
  const url = `${PYDANTIC_DOCS}${type}`;
  if (ctx === undefined) return { type, loc: [where, name], msg, input, url };
  return { type, loc: [where, name], msg, input, ctx, url };
}

const INT_PARSING = "Input should be a valid integer, unable to parse string as an integer";

function readOne(
  name: string,
  param: Param,
  text: string,
  where: "path" | "query",
  currYear: number,
): { value: Value } | { error: ErrorItem } {
  switch (param.kind) {
    case "str":
      return { value: text };
    case "bool": {
      const b = readBool(text);
      if (b === null) {
        return { error: item("bool_parsing", where, name, "Input should be a valid boolean, unable to interpret input", text) };
      }
      return { value: b };
    }
    case "literal": {
      if (param.values.includes(text)) return { value: text };
      const expected = joinExpected(param.values);
      return { error: item("literal_error", where, name, `Input should be ${expected}`, text, { expected }) };
    }
    case "int": {
      const n = readInt(text);
      if (n === null) return { error: item("int_parsing", where, name, INT_PARSING, text) };
      const le = param.le === "curr_year" ? currYear : param.le;
      if (param.ge !== undefined && n < BigInt(param.ge)) {
        return {
          error: item("greater_than_equal", where, name, `Input should be greater than or equal to ${param.ge}`, text, { ge: param.ge }),
        };
      }
      if (param.lt !== undefined && n >= BigInt(param.lt)) {
        return { error: item("less_than", where, name, `Input should be less than ${param.lt}`, text, { lt: param.lt }) };
      }
      if (le !== undefined && n > BigInt(le)) {
        return { error: item("less_than_equal", where, name, `Input should be less than or equal to ${le}`, text, { le }) };
      }
      return { value: Number.isSafeInteger(Number(n)) ? Number(n) : n };
    }
  }
}

// pydantic's list of a Literal's values: 'a', 'b' or 'c'.
function joinExpected(values: readonly string[]): string {
  const quoted = values.map((v) => `'${v}'`);
  if (quoted.length === 1) return quoted[0];
  return `${quoted.slice(0, -1).join(", ")} or ${quoted[quoted.length - 1]}`;
}

export function refused(errors: ErrorItem[]): { ok: false; status: number; body: string } {
  return { ok: false, status: 422, body: JSON.stringify({ detail: errors }) };
}

// A route's path parameters (in order) and query parameters, read and bounded.
export function parseRequest(
  pathSpec: ParamSpec,
  pathValues: readonly string[],
  querySpec: ParamSpec,
  query: string,
  currYear: number,
): Parsed {
  const errors: ErrorItem[] = [];
  const values: Values = {};
  Object.entries(pathSpec).forEach(([name, param], i) => {
    const got = readOne(name, param, pathValues[i], "path", currYear);
    if ("error" in got) errors.push(got.error);
    else values[name] = got.value;
  });
  const query_ = parseQuery(querySpec, new URLSearchParams(query), currYear);
  if (!query_.ok) errors.push(...(JSON.parse(query_.body).detail as ErrorItem[]));
  else Object.assign(values, query_.values);
  if (errors.length > 0) return refused(errors);
  return { ok: true, values };
}

// The query parameters of one route, read as FastAPI reads them.
export function parseQuery(spec: ParamSpec, params: URLSearchParams, currYear: number): Parsed {
  const last = new Map<string, string>();
  for (const [name, value] of params) last.set(name, value);
  const errors: ErrorItem[] = [];
  const values: Values = {};
  for (const [name, param] of Object.entries(spec)) {
    const text = last.get(name);
    if (text === undefined) {
      values[name] = "default" in param ? param.default : undefined;
      continue;
    }
    const got = readOne(name, param, text, "query", currYear);
    if ("error" in got) errors.push(got.error);
    else values[name] = got.value;
  }
  if (errors.length > 0) return refused(errors);
  return { ok: true, values };
}
