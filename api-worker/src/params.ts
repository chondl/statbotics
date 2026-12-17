// FastAPI-compatible parsing of a route's parameters and the server's 4xx bodies
// (interfaces, section 7.1). Skeleton of step 0; unit W1 builds it.

export type ParamSpec = Record<string, { kind: "int" | "bool" | "str"; min?: number; max?: number }>;
export type Parsed =
  | { ok: true; values: Record<string, string | number | boolean | undefined> }
  | { ok: false; status: number; body: string };

export function parseQuery(spec: ParamSpec, params: URLSearchParams, currYear: number): Parsed {
  throw new Error("not built");
}
