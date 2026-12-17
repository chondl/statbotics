// What a request's lines are counted under (interfaces 16.3 and 16.7), fixed at phase 3's
// step 0: the address the client asked, the request's size, and whether it is the
// synthetic test's. index.ts sets the three on every request's facts; the lines write
// their summaries per them.
//
// `trusted` is whether the request carries a valid copy token (a copy, a forwarded request
// or a test-forwarded one): only then are its `x-statbotics-*` headers read, so a client
// cannot choose where it is counted.
import { lastValues, percentDecode } from "./params";
import { match } from "./routes";
import type { Address, Env, Size } from "./types";

// The legacy API address, which the legacy proxy names in a copy's `x-statbotics-address`.
export const LEGACY_API_HOST = "api-statbotics.iterativerefinement.com";
// The synthetic test's user agent starts so (its runner sends `statbotics-synthetic-test/1`).
export const SYNTHETIC_AGENT_PREFIX = "statbotics-synthetic-test/";

export type RequestClass = { address: Address; size: Size; synthetic: boolean };

function addressOf(request: Request, url: URL, env: Env, trusted: boolean): Address {
  if (trusted) {
    // A copy carries the server's status; a forwarded request (and a test-forwarded one)
    // does not, and only the legacy proxy forwards.
    if (!request.headers.has("x-statbotics-server-status")) return "legacy";
    return request.headers.get("x-statbotics-address") === LEGACY_API_HOST ? "legacy" : "primary";
  }
  return url.hostname === env.TEST_ADDRESS ? "test" : "primary";
}

function sizeOf(url: URL): Size {
  const m = match(percentDecode(url.pathname));
  if (m === null || "root" in m || m.def.kind !== "list") return "ordinary";
  return lastValues(url.search).get("limit") === "1000" ? "bulk" : "ordinary";
}

function agentOf(request: Request, trusted: boolean): string {
  const header = trusted ? "x-statbotics-client-ua" : "user-agent";
  const value = request.headers.get(header);
  return value === null ? "" : value;
}

async function sha256(text: string): Promise<ArrayBuffer> {
  return crypto.subtle.digest("SHA-256", new TextEncoder().encode(text));
}

/** Whether the request carries the Worker's copy token, compared in constant time. */
export async function carriesCopyToken(request: Request, env: Pick<Env, "COPY_TOKEN">): Promise<boolean> {
  const held = env.COPY_TOKEN;
  if (held === undefined || held === "") return false;
  const given = request.headers.get("x-statbotics-copy-token");
  if (given === null) return false;
  const [a, b] = await Promise.all([sha256(given), sha256(held)]);
  return crypto.subtle.timingSafeEqual(a, b);
}

export function requestClass(request: Request, env: Env, trusted: boolean): RequestClass {
  const url = new URL(request.url);
  return {
    address: addressOf(request, url, env, trusted),
    size: sizeOf(url),
    synthetic: agentOf(request, trusted).startsWith(SYNTHETIC_AGENT_PREFIX),
  };
}
